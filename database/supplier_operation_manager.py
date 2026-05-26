"""Structured supplier operations and atomic treasury-backed settlements."""

from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Iterable, List, Optional, Tuple

from .inventory_manager import InventoryManager
from .supplier_security import (
    SUPPLIER_OPERATION_CREATE,
    SUPPLIER_OPERATION_REVERSE,
    SUPPLIER_PAYMENT_POST,
    insert_supplier_audit,
    require_supplier_permission,
)
from .system_logger import log_methods


OperationResult = Tuple[bool, str, Optional[int]]
StockedReceiptResult = Tuple[bool, str, Optional[int], Optional[int]]


@log_methods("SupplierOperationManager")
class SupplierOperationManager:
    """Creates supplier documents and posts treasury-backed settlements atomically."""

    VALID_OPERATION_TYPES = {
        "OPENING_BALANCE",
        "GOODS_RECEIPT",
        "LABOR_CHARGE",
        "CASH_PAYMENT",
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
        "ASSAY_ADJUSTMENT",
        "REVERSAL",
        "SETTLEMENT",
    }
    WEIGHT_QUANTUM = Decimal("0.001")
    MONEY_QUANTUM = Decimal("0.01")
    PURITY_QUANTUM = Decimal("0.01")
    ZERO = Decimal("0")
    BASE_CURRENCY_ID = 1
    ACCOUNT_TYPES = {"DEFAULT", "LOCAL", "IMPORT", "LABOR", "OTHER"}

    def __init__(self, db_instance):
        self.db = db_instance

    @staticmethod
    def _decimal(value, field_name: str, default: Optional[Decimal] = None) -> Decimal:
        if value is None or str(value).strip() == "":
            if default is not None:
                return default
            raise ValueError(f"{field_name} is required.")
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"{field_name} must be numeric.") from exc

    @classmethod
    def _weight(cls, value, field_name: str = "raw_weight") -> Decimal:
        amount = cls._decimal(value, field_name, cls.ZERO)
        if amount < cls.ZERO:
            raise ValueError(f"{field_name} cannot be negative.")
        return amount.quantize(cls.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP)

    @classmethod
    def _money(cls, value, field_name: str) -> Decimal:
        amount = cls._decimal(value, field_name, cls.ZERO)
        if amount < cls.ZERO:
            raise ValueError(f"{field_name} cannot be negative.")
        return amount.quantize(cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP)

    @staticmethod
    def _row_value(row, key: str, position: int = 0):
        if isinstance(row, dict):
            return row.get(key)
        return row[position] if row else None

    @staticmethod
    def _is_silver_asset(metal_id=None, name: str = "", category: str = "") -> bool:
        return (
            str(category or "").upper() == "SILVER"
            or "ARG" in str(name or "").upper()
            or "SILVER" in str(name or "").upper()
            or "ARGENT" in str(name or "").upper()
            or metal_id in (6, 7, 8, 9)
        )

    def _load_account(self, cursor, supplier_id: int, supplier_account_id: int) -> Dict:
        if not supplier_account_id:
            raise ValueError("supplier_account_id is required.")
        cursor.execute(
            """
            SELECT id, supplier_id, code, name, account_type,
                   reference_metal_type_id, reference_purity, is_active
            FROM SupplierAccounts
            WHERE id = %s AND supplier_id = %s
            LIMIT 1
            """,
            (supplier_account_id, supplier_id),
        )
        account = cursor.fetchone()
        if not account:
            raise ValueError("Supplier account was not found.")
        if isinstance(account, dict):
            resolved = account
        else:
            resolved = {
                "id": account[0],
                "supplier_id": account[1],
                "code": account[2],
                "name": account[3],
                "account_type": account[4],
                "reference_metal_type_id": account[5],
                "reference_purity": account[6],
                "is_active": account[7],
            }
        if not resolved.get("is_active", True):
            raise ValueError("Supplier account is inactive.")
        return resolved

    def _resolve_settlement_account(self, cursor, supplier_id: int, data: Dict) -> Dict:
        account_id = data.get("supplier_account_id")
        if account_id:
            return self._load_account(cursor, supplier_id, account_id)

        cursor.execute(
            """
            SELECT id, supplier_id, code, name, account_type,
                   reference_metal_type_id, reference_purity, is_active
            FROM SupplierAccounts
            WHERE supplier_id = %s AND code = 'DEFAULT'
            LIMIT 1
            FOR UPDATE
            """,
            (supplier_id,),
        )
        account = cursor.fetchone()
        if account:
            if isinstance(account, dict):
                if not account.get("is_active", True):
                    raise ValueError("Supplier account is inactive.")
                return account
            return self._load_account(cursor, supplier_id, account[0])

        cursor.execute(
            """
            SELECT s.base_metal_type_id, mt.purity_value
            FROM Suppliers s
            LEFT JOIN MetalTypes mt ON mt.id = s.base_metal_type_id
            WHERE s.id = %s
            LIMIT 1
            FOR UPDATE
            """,
            (supplier_id,),
        )
        supplier = cursor.fetchone()
        if not supplier:
            raise ValueError("Supplier was not found.")
        reference_metal_type_id = self._row_value(supplier, "base_metal_type_id", 0)
        reference_purity = data.get("supplier_purity") or self._row_value(
            supplier, "purity_value", 1
        )
        cursor.execute(
            """
            INSERT INTO SupplierAccounts
            (
                supplier_id, code, name, account_type,
                reference_metal_type_id, reference_purity, is_active
            )
            VALUES (%s, 'DEFAULT', 'Default', 'DEFAULT', %s, %s, TRUE)
            """,
            (supplier_id, reference_metal_type_id, reference_purity),
        )
        return {
            "id": int(cursor.lastrowid),
            "supplier_id": supplier_id,
            "code": "DEFAULT",
            "name": "Default",
            "account_type": "DEFAULT",
            "reference_metal_type_id": reference_metal_type_id,
            "reference_purity": reference_purity,
            "is_active": True,
        }

    def _prepare_line(self, line: Dict, account: Dict, line_type: str) -> Dict:
        raw_weight = self._weight(line.get("raw_weight"))
        labor_price = self._money(line.get("labor_price_per_gram"), "labor_price_per_gram")
        input_purity = self._decimal(line.get("input_purity"), "input_purity", self.ZERO)
        reference_purity = self._decimal(account.get("reference_purity"), "account_reference_purity", self.ZERO)

        if raw_weight > self.ZERO:
            if input_purity <= self.ZERO or reference_purity <= self.ZERO:
                raise ValueError("Positive weight requires input and account reference purities.")
            if not account.get("reference_metal_type_id"):
                raise ValueError("Positive weight requires an account reference metal type.")
            accounted_weight = (
                raw_weight * input_purity / reference_purity
            ).quantize(self.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP)
        else:
            accounted_weight = self.ZERO.quantize(self.WEIGHT_QUANTUM)

        calculated_labor = (raw_weight * labor_price).quantize(
            self.MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        explicit_money = "money_amount" in line or "montant" in line
        source_money = line.get("money_amount", line.get("montant"))
        money_amount = (
            self._money(source_money, "money_amount")
            if explicit_money
            else calculated_labor
        )
        amount_difference = (
            money_amount - calculated_labor
            if explicit_money
            else self.ZERO.quantize(self.MONEY_QUANTUM)
        )
        currency_id = line.get("currency_id")
        if money_amount != self.ZERO:
            try:
                currency_id = int(currency_id or self.BASE_CURRENCY_ID)
            except (TypeError, ValueError) as exc:
                raise ValueError("currency_id must identify DZD.") from exc
            if currency_id != self.BASE_CURRENCY_ID:
                raise ValueError("Structured supplier money amounts must be recorded in DZD.")

        return {
            "line_type": str(line.get("line_type") or line_type).upper(),
            "asset_code": line.get("asset_code"),
            "item_description": line.get("item_description"),
            "input_metal_type_id": line.get("input_metal_type_id"),
            "input_purity": input_purity.quantize(self.PURITY_QUANTUM, rounding=ROUND_HALF_UP),
            "raw_weight": raw_weight,
            "accounted_weight": accounted_weight,
            "labor_price_per_gram": labor_price,
            "fixing_price_per_gram": self._money(
                line.get("fixing_price_per_gram"), "fixing_price_per_gram"
            ),
            "labor_amount": calculated_labor,
            "money_amount": money_amount,
            "amount_difference": amount_difference,
            "requires_review": bool(explicit_money and amount_difference != self.ZERO),
            "currency_id": currency_id,
            "notes": line.get("notes"),
            "source_row_reference": line.get("source_row_reference"),
        }

    @staticmethod
    def _stored_line(row: Dict) -> Dict:
        return dict(row)

    def _validate_request(self, operation_type: str, user_id: int, lines: Optional[Iterable[Dict]]) -> List[Dict]:
        if operation_type not in self.VALID_OPERATION_TYPES:
            raise ValueError("Unsupported supplier operation type.")
        if not user_id:
            raise ValueError("A real creating user is required.")
        values = list(lines or [])
        if not values:
            raise ValueError("At least one supplier operation line is required.")
        return values

    @staticmethod
    def _insert_operation(
        cursor,
        supplier_id: int,
        supplier_account_id: int,
        operation_type: str,
        status: str,
        user_id: int,
        operation_date,
        description: str,
        source_kind: str,
        legacy_batch_id,
    ) -> int:
        cursor.execute(
            """
            INSERT INTO SupplierOperations
            (
                supplier_id, supplier_account_id, operation_type, operation_date,
                description, status, source_kind, legacy_batch_id, created_by_user_id,
                posted_by_user_id, posted_at
            )
            VALUES (%s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s, %s, %s, %s,
                    CASE WHEN %s IS NULL THEN NULL ELSE CURRENT_TIMESTAMP END)
            """,
            (
                supplier_id,
                supplier_account_id,
                operation_type,
                operation_date,
                description,
                status,
                source_kind,
                legacy_batch_id,
                user_id,
                user_id if status == "POSTED" else None,
                user_id if status == "POSTED" else None,
            ),
        )
        return int(cursor.lastrowid)

    @staticmethod
    def _insert_line(cursor, operation_id: int, line: Dict) -> None:
        cursor.execute(
            """
            INSERT INTO SupplierOperationLines
            (
                operation_id, line_type, asset_code, item_description,
                input_metal_type_id, input_purity, raw_weight, accounted_weight,
                labor_price_per_gram, fixing_price_per_gram, labor_amount,
                money_amount, amount_difference, requires_review, currency_id,
                notes, source_row_reference, inventory_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                operation_id,
                line["line_type"],
                line["asset_code"],
                line["item_description"],
                line["input_metal_type_id"],
                line["input_purity"],
                line["raw_weight"],
                line["accounted_weight"],
                line["labor_price_per_gram"],
                line["fixing_price_per_gram"],
                line["labor_amount"],
                line["money_amount"],
                line["amount_difference"],
                line["requires_review"],
                line["currency_id"],
                line["notes"],
                line["source_row_reference"],
                line.get("inventory_id"),
            ),
        )

    @staticmethod
    def _insert_metal_credit(
        cursor, operation: Dict, account: Dict, line: Dict, transaction_type: str
    ) -> None:
        cursor.execute(
            """
            INSERT INTO SupplierTransactions
            (
                supplier_id, supplier_account_id, operation_id, transaction_date,
                type, metal_type_id, amount, amount_debit, amount_credit,
                accounted_weight_debit, accounted_weight_credit,
                labor_price_per_gram, fixing_price_per_gram, input_metal_type_id,
                raw_weight, description
            )
            VALUES (%s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s, 0, 0, 0, %s, %s, %s, %s, %s, %s)
            """,
            (
                operation["supplier_id"],
                operation["supplier_account_id"],
                operation["id"],
                operation.get("operation_date"),
                transaction_type,
                account.get("reference_metal_type_id"),
                line["accounted_weight"],
                line["accounted_weight"],
                line["labor_price_per_gram"],
                line["fixing_price_per_gram"],
                line["input_metal_type_id"],
                line["raw_weight"],
                operation.get("description"),
            ),
        )

    @staticmethod
    def _insert_money_credit(
        cursor, operation: Dict, line: Dict, transaction_type: str
    ) -> None:
        cursor.execute(
            """
            INSERT INTO SupplierTransactions
            (
                supplier_id, supplier_account_id, operation_id, transaction_date,
                type, currency_id, amount, amount_debit, amount_credit,
                accounted_weight_debit, accounted_weight_credit,
                labor_price_per_gram, fixing_price_per_gram, input_metal_type_id,
                raw_weight, description
            )
            VALUES (%s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s, 0, %s, 0, 0, %s, %s, %s, %s, %s)
            """,
            (
                operation["supplier_id"],
                operation["supplier_account_id"],
                operation["id"],
                operation.get("operation_date"),
                transaction_type,
                line["currency_id"] or SupplierOperationManager.BASE_CURRENCY_ID,
                line["money_amount"],
                line["money_amount"],
                line["labor_price_per_gram"],
                line["fixing_price_per_gram"],
                line["input_metal_type_id"],
                line["raw_weight"],
                operation.get("description"),
            ),
        )

    @classmethod
    def _payment_line(
        cls,
        line_type: str,
        *,
        item_description: str = "",
        raw_weight=0,
        accounted_weight=0,
        input_purity=0,
        fixing_price=0,
        money_amount=0,
        currency_id=None,
        notes: str = "",
        source_reference: str = None,
    ) -> Dict:
        return {
            "line_type": line_type,
            "asset_code": None,
            "item_description": item_description,
            "input_metal_type_id": None,
            "input_purity": cls._decimal(input_purity, "input_purity", cls.ZERO).quantize(
                cls.PURITY_QUANTUM, rounding=ROUND_HALF_UP
            ),
            "raw_weight": cls._weight(raw_weight),
            "accounted_weight": cls._weight(accounted_weight, "accounted_weight"),
            "labor_price_per_gram": cls.ZERO.quantize(cls.MONEY_QUANTUM),
            "fixing_price_per_gram": cls._money(fixing_price, "fixing_price_per_gram"),
            "labor_amount": cls.ZERO.quantize(cls.MONEY_QUANTUM),
            "money_amount": cls._money(money_amount, "money_amount"),
            "amount_difference": cls.ZERO.quantize(cls.MONEY_QUANTUM),
            "requires_review": False,
            "currency_id": currency_id,
            "notes": notes,
            "source_row_reference": source_reference,
        }

    @staticmethod
    def _insert_metal_debit(
        cursor, operation: Dict, account: Dict, line: Dict, transaction_type: str
    ) -> int:
        cursor.execute(
            """
            INSERT INTO SupplierTransactions
            (
                supplier_id, supplier_account_id, operation_id, transaction_date,
                type, metal_type_id, amount, amount_debit, amount_credit,
                accounted_weight_debit, accounted_weight_credit,
                labor_price_per_gram, fixing_price_per_gram, input_metal_type_id,
                raw_weight, description
            )
            VALUES (%s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s, 0, 0, %s, 0, %s, %s, %s, %s, %s)
            """,
            (
                operation["supplier_id"],
                operation["supplier_account_id"],
                operation["id"],
                operation.get("operation_date"),
                transaction_type,
                account.get("reference_metal_type_id"),
                line["accounted_weight"],
                line["accounted_weight"],
                line["labor_price_per_gram"],
                line["fixing_price_per_gram"],
                line["input_metal_type_id"],
                line["raw_weight"],
                operation.get("description"),
            ),
        )
        return int(cursor.lastrowid)

    @staticmethod
    def _insert_money_debit(cursor, operation: Dict, line: Dict, transaction_type: str) -> int:
        cursor.execute(
            """
            INSERT INTO SupplierTransactions
            (
                supplier_id, supplier_account_id, operation_id, transaction_date,
                type, currency_id, amount, amount_debit, amount_credit,
                accounted_weight_debit, accounted_weight_credit,
                labor_price_per_gram, fixing_price_per_gram, input_metal_type_id,
                raw_weight, description
            )
            VALUES (%s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s, %s, 0, 0, 0, 0, 0, NULL, 0, %s)
            """,
            (
                operation["supplier_id"],
                operation["supplier_account_id"],
                operation["id"],
                operation.get("operation_date"),
                transaction_type,
                line["currency_id"] or SupplierOperationManager.BASE_CURRENCY_ID,
                line["money_amount"],
                line["money_amount"],
                operation.get("description"),
            ),
        )
        return int(cursor.lastrowid)

    @staticmethod
    def _insert_cash_movement(
        cursor,
        operation: Dict,
        location_id: int,
        amount: Decimal,
        transaction_type: str,
        user_id: int,
        supplier_transaction_id: int,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO MoneyTransactions
            (
                location_id, currency_id, amount, transaction_type, description,
                related_supplier_transaction_id, supplier_operation_id, user_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                location_id,
                SupplierOperationManager.BASE_CURRENCY_ID,
                -amount,
                transaction_type,
                operation.get("description"),
                supplier_transaction_id,
                operation["id"],
                user_id,
            ),
        )

    def _new_posted_operation(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        operation_type: str,
        user_id: int,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
    ) -> Dict:
        operation_id = self._insert_operation(
            cursor,
            supplier_id,
            account["id"],
            operation_type,
            "POSTED",
            user_id,
            operation_date,
            description,
            source_kind,
            None,
        )
        return {
            "id": operation_id,
            "supplier_id": supplier_id,
            "supplier_account_id": account["id"],
            "operation_type": operation_type,
            "operation_date": operation_date,
            "description": description,
        }

    def _post_lines(self, cursor, operation: Dict, account: Dict, lines: List[Dict]) -> None:
        operation_type = operation["operation_type"]
        for line in lines:
            if operation_type in {"GOODS_RECEIPT", "OPENING_BALANCE"} and line["accounted_weight"] > self.ZERO:
                self._insert_metal_credit(
                    cursor, operation, account, line, f"PURCHASE_{operation_type}_METAL"
                )
            if line["money_amount"] > self.ZERO:
                self._insert_money_credit(
                    cursor, operation, line, f"PURCHASE_{operation_type}_MONEY"
                )

    def _run_atomic_settlement(self, action) -> OperationResult:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            operation_id = action(cursor)
            conn.commit()
            return True, "Supplier settlement posted.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to post atomic supplier settlement: %s", exc)
            return False, str(exc), None
        finally:
            if conn:
                conn.close()

    @staticmethod
    def _require_financial_user(user_id: int) -> None:
        if not user_id:
            raise ValueError("An authenticated user is required for a financial settlement.")

    def _post_cash_payment_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        amount,
        location_id: int,
        user_id: int,
        description: str = "",
    ) -> int:
        if not location_id:
            raise ValueError("A treasury location is required for a cash payment.")
        money = self._money(amount, "amount")
        if money <= self.ZERO:
            raise ValueError("Cash payment amount must be positive.")
        operation = self._new_posted_operation(
            cursor, supplier_id, account, "CASH_PAYMENT", user_id, description
        )
        line = self._payment_line(
            "CASH_PAYMENT",
            item_description="Cash settlement of supplier DZD debt",
            money_amount=money,
            currency_id=self.BASE_CURRENCY_ID,
            notes=description,
        )
        self._insert_line(cursor, operation["id"], line)
        transaction_id = self._insert_money_debit(
            cursor, operation, line, "PAYMENT_CASH"
        )
        self._insert_cash_movement(
            cursor, operation, location_id, money, "SUPPLIER_PAYMENT", user_id, transaction_id
        )
        return operation["id"]

    def _post_fixing_payment_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        accounted_weight,
        fixing_price,
        location_id: int,
        user_id: int,
        description: str = "",
    ) -> int:
        if not location_id:
            raise ValueError("A treasury location is required for a fixing payment.")
        weight = self._weight(accounted_weight, "accounted_weight")
        price = self._money(fixing_price, "fixing_price_per_gram")
        if weight <= self.ZERO or price <= self.ZERO:
            raise ValueError("Fixing weight and fixing price must be positive.")
        cash_amount = (weight * price).quantize(self.MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        operation = self._new_posted_operation(
            cursor, supplier_id, account, "METAL_FIXING_PAYMENT", user_id, description
        )
        line = self._payment_line(
            "METAL_FIXING_PAYMENT",
            item_description="Cash settlement of metal debt at fixing price",
            raw_weight=weight,
            accounted_weight=weight,
            input_purity=account.get("reference_purity") or 0,
            fixing_price=price,
            money_amount=cash_amount,
            currency_id=self.BASE_CURRENCY_ID,
            notes=description,
        )
        self._insert_line(cursor, operation["id"], line)
        transaction_id = self._insert_metal_debit(
            cursor, operation, account, line, "PAYMENT_FIXING"
        )
        self._insert_cash_movement(
            cursor,
            operation,
            location_id,
            cash_amount,
            "SUPPLIER_FIXING",
            user_id,
            transaction_id,
        )
        return operation["id"]

    @staticmethod
    def _piece_value(piece: Dict, key: str):
        return piece.get(key) if isinstance(piece, dict) else None

    def _lock_metal_pieces(self, cursor, metal_ids: Iterable[int]) -> List[Dict]:
        ids = [int(metal_id) for metal_id in metal_ids or []]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("At least one unique treasury metal piece is required.")
        placeholders = ", ".join(["%s"] * len(ids))
        cursor.execute(
            f"""
            SELECT id, location_id, currency_id, gross_weight, loss_weight,
                   net_weight, purity, status
            FROM TreasuryMetals
            WHERE id IN ({placeholders})
            FOR UPDATE
            """,
            tuple(ids),
        )
        pieces = list(cursor.fetchall() or [])
        if len(pieces) != len(ids):
            raise ValueError("A selected treasury metal piece was not found.")
        return pieces

    def _post_metal_payment_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        metal_ids: Iterable[int],
        location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
        operation_type: str = "METAL_PAYMENT",
    ) -> int:
        if not location_id or not currency_id:
            raise ValueError("Treasury location and metal currency are required.")
        if not account.get("reference_metal_type_id") or not account.get("reference_purity"):
            raise ValueError("A metal payment requires a metal-referenced supplier account.")
        operation = self._new_posted_operation(
            cursor, supplier_id, account, operation_type, user_id, description
        )
        pieces = self._lock_metal_pieces(cursor, metal_ids)
        reference_purity = self._decimal(
            account.get("reference_purity"), "account_reference_purity"
        )
        for piece in pieces:
            piece_id = int(self._piece_value(piece, "id"))
            if self._piece_value(piece, "status") != "AVAILABLE":
                raise ValueError(f"Treasury metal piece {piece_id} is not available.")
            if int(self._piece_value(piece, "location_id")) != int(location_id):
                raise ValueError(f"Treasury metal piece {piece_id} is in another location.")
            if int(self._piece_value(piece, "currency_id")) != int(currency_id):
                raise ValueError(f"Treasury metal piece {piece_id} has another currency.")
            raw_weight = self._piece_value(piece, "net_weight")
            input_purity = self._piece_value(piece, "purity")
            line = self._prepare_line(
                {
                    "line_type": operation_type,
                    "raw_weight": raw_weight,
                    "input_purity": input_purity,
                    "item_description": f"Treasury metal piece {piece_id}",
                    "notes": description,
                    "source_row_reference": f"TreasuryMetals:{piece_id}",
                },
                account,
                operation_type,
            )
            self._insert_line(cursor, operation["id"], line)
            ledger_type = (
                "RETURN_TO_SUPPLIER"
                if operation_type == "RETURN_TO_SUPPLIER"
                else "PAYMENT_METAL"
            )
            self._insert_metal_debit(cursor, operation, account, line, ledger_type)
            assay_difference = (line["accounted_weight"] - line["raw_weight"]).quantize(
                self.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP
            )
            if assay_difference != self.ZERO:
                adjustment = self._payment_line(
                    "ASSAY_ADJUSTMENT",
                    item_description="Purity conversion adjustment for physical payment",
                    raw_weight=line["raw_weight"],
                    input_purity=input_purity,
                    notes=(
                        f"Piece {piece_id}: {line['raw_weight']} g at {input_purity} "
                        f"converted to {line['accounted_weight']} g at {reference_purity}."
                    ),
                    source_reference=f"TreasuryMetals:{piece_id}",
                )
                adjustment["accounted_weight"] = assay_difference
                self._insert_line(cursor, operation["id"], adjustment)
            cursor.execute(
                """
                UPDATE TreasuryMetals
                SET status = 'CONSUMED', consumed_at = CURRENT_TIMESTAMP,
                    consumed_by_supplier_operation_id = %s
                WHERE id = %s AND status = 'AVAILABLE'
                  AND location_id = %s AND currency_id = %s
                """,
                (operation["id"], piece_id, location_id, currency_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Treasury metal piece {piece_id} could not be consumed.")
        return operation["id"]

    def _post_received_metals_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        lines: Iterable[Dict],
        location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
    ) -> int:
        if not location_id or not currency_id:
            raise ValueError("Received supplier metal requires a treasury location and currency.")
        source_lines = list(lines or [])
        if not source_lines:
            raise ValueError("At least one received metal line is required.")
        operation = self._new_posted_operation(
            cursor,
            supplier_id,
            account,
            "GOODS_RECEIPT",
            user_id,
            description,
            operation_date,
            source_kind,
        )
        for source_line in source_lines:
            prepared = self._prepare_line(source_line, account, "GOODS_RECEIPT")
            if prepared["raw_weight"] <= self.ZERO:
                raise ValueError("Received metal weight must be positive.")
            self._insert_line(cursor, operation["id"], prepared)
            self._insert_metal_credit(cursor, operation, account, prepared, "PURCHASE_GOODS_RECEIPT_METAL")
            if prepared["money_amount"] > self.ZERO:
                self._insert_money_credit(
                    cursor, operation, prepared, "PURCHASE_GOODS_RECEIPT_MONEY"
                )
            cursor.execute(
                """
                INSERT INTO TreasuryMetals
                (
                    location_id, currency_id, gross_weight, loss_weight,
                    purity, is_assayed, description, status, added_by_user_id,
                    received_supplier_operation_id
                )
                VALUES (%s, %s, %s, 0, %s, %s, %s, 'AVAILABLE', %s, %s)
                """,
                (
                    location_id,
                    currency_id,
                    prepared["raw_weight"],
                    prepared["input_purity"],
                    bool(source_line.get("is_assayed", False)),
                    description,
                    user_id,
                    operation["id"],
                ),
            )
        return operation["id"]

    def get_supplier_accounts(self, supplier_id: int, include_inactive: bool = True) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT sa.*, mt.name AS reference_metal_name
                    FROM SupplierAccounts sa
                    LEFT JOIN MetalTypes mt ON mt.id = sa.reference_metal_type_id
                    WHERE sa.supplier_id = %s
                """
                params = [supplier_id]
                if not include_inactive:
                    query += " AND sa.is_active = TRUE"
                query += " ORDER BY sa.is_active DESC, sa.code, sa.id"
                cursor.execute(query, tuple(params))
                return list(cursor.fetchall() or [])
        except Exception as exc:
            logging.error("Unable to get supplier accounts: %s", exc)
            return []

    def save_supplier_account(
        self,
        supplier_id: int,
        code: str,
        name: str,
        account_type: str,
        reference_metal_type_id: int,
        reference_purity,
        user_id: int,
        account_id: Optional[int] = None,
    ) -> OperationResult:
        conn = None
        try:
            self._require_financial_user(user_id)
            code = str(code or "").strip().upper()
            name = str(name or "").strip()
            account_type = str(account_type or "").strip().upper()
            if not re.fullmatch(r"[A-Z0-9_-]{1,30}", code):
                raise ValueError("Account code must contain letters, numbers, '-' or '_'.")
            if not name:
                raise ValueError("Account name is required.")
            if account_type not in self.ACCOUNT_TYPES:
                raise ValueError("Unsupported supplier account type.")
            if not reference_metal_type_id:
                raise ValueError("A reference metal is required.")
            purity = self._decimal(reference_purity, "reference_purity")
            if purity <= self.ZERO:
                raise ValueError("Reference purity must be positive.")
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                if account_id:
                    cursor.execute(
                        """
                        UPDATE SupplierAccounts
                        SET code = %s, name = %s, account_type = %s,
                            reference_metal_type_id = %s, reference_purity = %s
                        WHERE id = %s AND supplier_id = %s
                        """,
                        (
                            code,
                            name,
                            account_type,
                            reference_metal_type_id,
                            purity.quantize(self.PURITY_QUANTUM, rounding=ROUND_HALF_UP),
                            account_id,
                            supplier_id,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise ValueError("Supplier account was not found.")
                    saved_id = int(account_id)
                else:
                    cursor.execute(
                        """
                        INSERT INTO SupplierAccounts
                        (
                            supplier_id, code, name, account_type,
                            reference_metal_type_id, reference_purity, is_active
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                        """,
                        (
                            supplier_id,
                            code,
                            name,
                            account_type,
                            reference_metal_type_id,
                            purity.quantize(self.PURITY_QUANTUM, rounding=ROUND_HALF_UP),
                        ),
                    )
                    saved_id = int(cursor.lastrowid)
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[UPDATE] SUPPLIER_ACCOUNT" if account_id else "[CREATE] SUPPLIER_ACCOUNT",
                    {"supplier_id": supplier_id, "supplier_account_id": saved_id, "code": code},
                )
                conn.commit()
                return True, "Supplier account saved.", saved_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to save supplier account: %s", exc)
            return False, str(exc), None

    def set_supplier_account_active(
        self, supplier_id: int, account_id: int, is_active: bool, user_id: int
    ) -> Tuple[bool, str]:
        conn = None
        try:
            self._require_financial_user(user_id)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                cursor.execute(
                    """
                    UPDATE SupplierAccounts
                    SET is_active = %s
                    WHERE id = %s AND supplier_id = %s
                    """,
                    (bool(is_active), account_id, supplier_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError("Supplier account was not found.")
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[UPDATE] SUPPLIER_ACCOUNT_STATUS",
                    {
                        "supplier_id": supplier_id,
                        "supplier_account_id": account_id,
                        "is_active": bool(is_active),
                    },
                )
                conn.commit()
                return True, "Supplier account status updated."
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to update supplier account status: %s", exc)
            return False, str(exc)

    def create_draft_operation(
        self,
        supplier_id: int,
        supplier_account_id: int,
        operation_type: str,
        lines: Iterable[Dict],
        user_id: int,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
    ) -> OperationResult:
        conn = None
        try:
            source_lines = self._validate_request(operation_type, user_id, lines)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                account = self._load_account(cursor, supplier_id, supplier_account_id)
                prepared = [self._prepare_line(line, account, operation_type) for line in source_lines]
                operation_id = self._insert_operation(
                    cursor, supplier_id, supplier_account_id, operation_type, "DRAFT",
                    user_id, operation_date, description, source_kind, legacy_batch_id,
                )
                for line in prepared:
                    self._insert_line(cursor, operation_id, line)
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[CREATE] SUPPLIER_OPERATION_DRAFT",
                    {
                        "supplier_id": supplier_id,
                        "supplier_account_id": supplier_account_id,
                        "operation_id": operation_id,
                        "operation_type": operation_type,
                    },
                )
                conn.commit()
                return True, "Supplier draft created.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to create supplier draft: %s", exc)
            return False, str(exc), None

    def _post_operation(
        self,
        operation_type: str,
        supplier_id: int,
        supplier_account_id: Optional[int],
        lines: Optional[Iterable[Dict]],
        user_id: int,
        description: str,
        operation_date,
        source_kind: str,
        legacy_batch_id,
        operation_id: Optional[int],
    ) -> OperationResult:
        conn = None
        try:
            if not user_id:
                raise ValueError("A real creating user is required.")
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                if operation_id:
                    cursor.execute(
                        """
                        SELECT o.*, sa.reference_metal_type_id, sa.reference_purity,
                               sa.is_active, sa.code, sa.name, sa.account_type
                        FROM SupplierOperations o
                        JOIN SupplierAccounts sa ON sa.id = o.supplier_account_id
                        WHERE o.id = %s AND o.supplier_id = %s
                        FOR UPDATE
                        """,
                        (operation_id, supplier_id),
                    )
                    stored_operation = cursor.fetchone()
                    if not stored_operation:
                        raise ValueError("Supplier draft was not found.")
                    if stored_operation.get("operation_type") != operation_type:
                        raise ValueError("Supplier draft operation type does not match.")
                    if stored_operation.get("status") != "DRAFT":
                        raise ValueError("Only a DRAFT supplier operation can be posted.")
                    if not stored_operation.get("is_active", True):
                        raise ValueError("Supplier account is inactive.")
                    account = stored_operation
                    cursor.execute(
                        "SELECT * FROM SupplierOperationLines WHERE operation_id = %s ORDER BY id",
                        (operation_id,),
                    )
                    prepared = [self._stored_line(row) for row in cursor.fetchall()]
                    if not prepared:
                        raise ValueError("Supplier draft has no lines.")
                    operation = dict(stored_operation)
                    cursor.execute(
                        """
                        UPDATE SupplierOperations
                        SET status = 'POSTED', posted_by_user_id = %s,
                            posted_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                        WHERE id = %s AND status = 'DRAFT'
                        """,
                        (user_id, operation_id),
                    )
                    if cursor.rowcount != 1:
                        raise ValueError("Supplier operation was already posted.")
                else:
                    source_lines = self._validate_request(operation_type, user_id, lines)
                    account = self._load_account(cursor, supplier_id, supplier_account_id)
                    prepared = [self._prepare_line(line, account, operation_type) for line in source_lines]
                    operation_id = self._insert_operation(
                        cursor, supplier_id, supplier_account_id, operation_type, "POSTED",
                        user_id, operation_date, description, source_kind, legacy_batch_id,
                    )
                    operation = {
                        "id": operation_id,
                        "supplier_id": supplier_id,
                        "supplier_account_id": supplier_account_id,
                        "operation_type": operation_type,
                        "operation_date": operation_date,
                        "description": description,
                    }
                    for line in prepared:
                        self._insert_line(cursor, operation_id, line)
                self._post_lines(cursor, operation, account, prepared)
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[POST] SUPPLIER_OPERATION",
                    {
                        "supplier_id": supplier_id,
                        "supplier_account_id": operation["supplier_account_id"],
                        "operation_id": operation_id,
                        "operation_type": operation_type,
                        "source_kind": source_kind,
                    },
                )
                conn.commit()
                return True, "Supplier operation posted.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to post supplier operation: %s", exc)
            return False, str(exc), None

    def post_goods_receipt(
        self,
        supplier_id: int,
        supplier_account_id: Optional[int] = None,
        lines: Optional[Iterable[Dict]] = None,
        user_id: int = None,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
        operation_id: Optional[int] = None,
    ) -> OperationResult:
        return self._post_operation(
            "GOODS_RECEIPT", supplier_id, supplier_account_id, lines, user_id,
            description, operation_date, source_kind, legacy_batch_id, operation_id,
        )

    def post_structured_receipt(
        self,
        supplier_id: int,
        supplier_account_id: int,
        lines: Iterable[Dict],
        treasury_location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
        operation_date=None,
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_received_metals_in_transaction(
                cursor,
                supplier_id,
                account,
                lines,
                treasury_location_id,
                currency_id,
                user_id,
                description,
                operation_date,
                "UI_STRUCTURED",
            )
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_GOODS_RECEIPT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_stocked_goods_receipt(
        self,
        supplier_id: int,
        supplier_account_id: int,
        item_data: Dict,
        user_id: int,
        description: str = "",
        operation_date=None,
    ) -> StockedReceiptResult:
        """Post one stocked weighted item and its supplier debt in one transaction."""
        conn = None
        try:
            self._require_financial_user(user_id)
            if not supplier_id or not supplier_account_id:
                raise ValueError("A supplier and supplier account are required for receipt posting.")
            if str(item_data.get("item_type") or "").upper() != "WEIGHT":
                raise ValueError("Supplier receipt posting currently requires a weighted inventory item.")
            if not item_data.get("metal_type_id"):
                raise ValueError("A source metal is required for supplier receipt posting.")
            if item_data.get("supplier_id") != supplier_id:
                raise ValueError("Inventory supplier must match the posted supplier receipt.")

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            cursor.execute(
                "SELECT purity_value FROM MetalTypes WHERE id = %s LIMIT 1",
                (item_data["metal_type_id"],),
            )
            metal = cursor.fetchone()
            input_purity = self._row_value(metal, "purity_value", 0)
            if input_purity is None:
                raise ValueError("Inventory metal purity was not found.")

            inventory_id = InventoryManager(self.db)._insert_item_in_transaction(
                cursor, **item_data
            )
            operation = self._new_posted_operation(
                cursor,
                supplier_id,
                account,
                "GOODS_RECEIPT",
                user_id,
                description or item_data.get("name", ""),
                operation_date,
                "INVENTORY_RECEIPT",
            )
            line = self._prepare_line(
                {
                    "item_description": item_data.get("name"),
                    "input_metal_type_id": item_data.get("metal_type_id"),
                    "input_purity": input_purity,
                    "raw_weight": item_data.get("weight"),
                    "labor_price_per_gram": item_data.get("labor_cost_per_gram", 0),
                    "notes": description,
                    "source_row_reference": f"Inventory:{inventory_id}",
                },
                account,
                "GOODS_RECEIPT",
            )
            line["inventory_id"] = inventory_id
            self._insert_line(cursor, operation["id"], line)
            self._insert_metal_credit(
                cursor, operation, account, line, "PURCHASE_GOODS_RECEIPT_METAL"
            )
            if line["money_amount"] > self.ZERO:
                self._insert_money_credit(
                    cursor, operation, line, "PURCHASE_GOODS_RECEIPT_MONEY"
                )
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_INVENTORY_RECEIPT",
                {
                    "supplier_id": supplier_id,
                    "supplier_account_id": supplier_account_id,
                    "operation_id": operation["id"],
                    "inventory_id": inventory_id,
                },
            )
            conn.commit()
            return True, "Stocked supplier receipt posted.", operation["id"], inventory_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to post stocked supplier receipt: %s", exc)
            return False, str(exc), None, None
        finally:
            if conn:
                conn.close()

    def post_labor_charge(
        self,
        supplier_id: int,
        supplier_account_id: Optional[int] = None,
        lines: Optional[Iterable[Dict]] = None,
        user_id: int = None,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
        operation_id: Optional[int] = None,
    ) -> OperationResult:
        return self._post_operation(
            "LABOR_CHARGE", supplier_id, supplier_account_id, lines, user_id,
            description, operation_date, source_kind, legacy_batch_id, operation_id,
        )

    def post_opening_balance(
        self,
        supplier_id: int,
        supplier_account_id: Optional[int] = None,
        lines: Optional[Iterable[Dict]] = None,
        user_id: int = None,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
        operation_id: Optional[int] = None,
    ) -> OperationResult:
        return self._post_operation(
            "OPENING_BALANCE", supplier_id, supplier_account_id, lines, user_id,
            description, operation_date, source_kind, legacy_batch_id, operation_id,
        )

    def post_cash_payment(
        self,
        supplier_id: int,
        supplier_account_id: int,
        amount,
        treasury_location_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_cash_payment_in_transaction(
                cursor, supplier_id, account, amount, treasury_location_id, user_id, description
            )
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_CASH_PAYMENT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_metal_fixing_payment(
        self,
        supplier_id: int,
        supplier_account_id: int,
        accounted_weight,
        fixing_price_per_gram,
        treasury_location_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_fixing_payment_in_transaction(
                cursor,
                supplier_id,
                account,
                accounted_weight,
                fixing_price_per_gram,
                treasury_location_id,
                user_id,
                description,
            )
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_FIXING_PAYMENT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_metal_payment(
        self,
        supplier_id: int,
        supplier_account_id: int,
        metal_ids: Iterable[int],
        treasury_location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_metal_payment_in_transaction(
                cursor,
                supplier_id,
                account,
                metal_ids,
                treasury_location_id,
                currency_id,
                user_id,
                description,
            )
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_METAL_PAYMENT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_return_to_supplier(
        self,
        supplier_id: int,
        supplier_account_id: int,
        metal_ids: Iterable[int],
        treasury_location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_metal_payment_in_transaction(
                cursor,
                supplier_id,
                account,
                metal_ids,
                treasury_location_id,
                currency_id,
                user_id,
                description,
                operation_type="RETURN_TO_SUPPLIER",
            )
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_RETURN",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def create_reversal_draft(
        self,
        supplier_id: int,
        supplier_account_id: int,
        reversed_operation_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_REVERSE)
            self._load_account(cursor, supplier_id, supplier_account_id)
            cursor.execute(
                """
                SELECT id, status
                FROM SupplierOperations
                WHERE id = %s AND supplier_id = %s
                FOR UPDATE
                """,
                (reversed_operation_id, supplier_id),
            )
            existing = cursor.fetchone()
            if not existing or self._row_value(existing, "status", 1) != "POSTED":
                raise ValueError("Only a posted supplier operation can be reversed.")
            operation_id = self._insert_operation(
                cursor,
                supplier_id,
                supplier_account_id,
                "REVERSAL",
                "DRAFT",
                user_id,
                None,
                description,
                "MANUAL",
                None,
            )
            cursor.execute(
                "UPDATE SupplierOperations SET reversed_operation_id = %s WHERE id = %s",
                (reversed_operation_id, operation_id),
            )
            insert_supplier_audit(
                cursor,
                user_id,
                "[CREATE] SUPPLIER_REVERSAL_DRAFT",
                {
                    "supplier_id": supplier_id,
                    "supplier_account_id": supplier_account_id,
                    "operation_id": operation_id,
                    "reversed_operation_id": reversed_operation_id,
                    "reason": description,
                },
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_reversal(
        self,
        reversed_operation_id: int,
        user_id: int,
        reason: str,
    ) -> OperationResult:
        """Post a ledger reversal when no external treasury/inventory effect exists."""
        try:
            self._require_financial_user(user_id)
            reason = str(reason or "").strip()
            if not reason:
                raise ValueError("A reversal reason is required.")
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_REVERSE)
            cursor.execute(
                """
                SELECT o.*, sa.reference_metal_type_id, sa.reference_purity,
                       sa.is_active, sa.code, sa.name, sa.account_type
                FROM SupplierOperations o
                JOIN SupplierAccounts sa ON sa.id = o.supplier_account_id
                WHERE o.id = %s
                FOR UPDATE
                """,
                (reversed_operation_id,),
            )
            original = cursor.fetchone()
            if not original or self._row_value(original, "status", 5) != "POSTED":
                raise ValueError("Only a posted supplier operation can be reversed.")
            if self._row_value(original, "operation_type", 3) == "REVERSAL":
                raise ValueError("A reversal operation cannot itself be reversed here.")
            cursor.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM MoneyTransactions
                     WHERE supplier_operation_id = %s) AS money_count,
                    (SELECT COUNT(*) FROM TreasuryMetals
                     WHERE received_supplier_operation_id = %s
                        OR consumed_by_supplier_operation_id = %s) AS metal_count,
                    (SELECT COUNT(*) FROM SupplierOperationLines
                     WHERE operation_id = %s AND inventory_id IS NOT NULL) AS inventory_count
                """,
                (
                    reversed_operation_id,
                    reversed_operation_id,
                    reversed_operation_id,
                    reversed_operation_id,
                ),
            )
            linkage = cursor.fetchone() or {}
            if any(
                int(self._row_value(linkage, field, position) or 0) > 0
                for position, field in enumerate(("money_count", "metal_count", "inventory_count"))
            ):
                raise ValueError(
                    "This operation has treasury or inventory effects and requires an atomic physical correction."
                )
            cursor.execute(
                """
                SELECT id
                FROM SupplierOperations
                WHERE reversed_operation_id = %s
                  AND operation_type = 'REVERSAL' AND status = 'POSTED'
                LIMIT 1
                FOR UPDATE
                """,
                (reversed_operation_id,),
            )
            if cursor.fetchone():
                raise ValueError("This supplier operation already has a posted reversal.")
            cursor.execute(
                """
                SELECT *
                FROM SupplierTransactions
                WHERE operation_id = %s
                ORDER BY id
                FOR UPDATE
                """,
                (reversed_operation_id,),
            )
            transactions = list(cursor.fetchall() or [])
            if not transactions:
                raise ValueError("The posted supplier operation has no reversible ledger entries.")

            supplier_id = int(self._row_value(original, "supplier_id", 1))
            supplier_account_id = int(self._row_value(original, "supplier_account_id", 2))
            reversal_id = self._insert_operation(
                cursor,
                supplier_id,
                supplier_account_id,
                "REVERSAL",
                "POSTED",
                user_id,
                None,
                reason,
                "CORRECTION",
                None,
            )
            cursor.execute(
                "UPDATE SupplierOperations SET reversed_operation_id = %s WHERE id = %s",
                (reversed_operation_id, reversal_id),
            )
            for transaction in transactions:
                amount_debit = self._money(
                    self._row_value(transaction, "amount_credit") or 0, "amount_debit"
                )
                amount_credit = self._money(
                    self._row_value(transaction, "amount_debit") or 0, "amount_credit"
                )
                weight_debit = self._weight(
                    self._row_value(transaction, "accounted_weight_credit") or 0,
                    "accounted_weight_debit",
                )
                weight_credit = self._weight(
                    self._row_value(transaction, "accounted_weight_debit") or 0,
                    "accounted_weight_credit",
                )
                line = self._payment_line(
                    "REVERSAL",
                    item_description=f"Reversal of supplier operation {reversed_operation_id}",
                    raw_weight=self._row_value(transaction, "raw_weight") or 0,
                    accounted_weight=weight_debit or weight_credit,
                    fixing_price=self._row_value(transaction, "fixing_price_per_gram") or 0,
                    money_amount=amount_debit or amount_credit,
                    currency_id=self._row_value(transaction, "currency_id"),
                    notes=reason,
                    source_reference=f"SupplierOperations:{reversed_operation_id}",
                )
                self._insert_line(cursor, reversal_id, line)
                cursor.execute(
                    """
                    INSERT INTO SupplierTransactions
                    (
                        supplier_id, supplier_account_id, operation_id, transaction_date,
                        type, currency_id, metal_type_id, amount, amount_debit, amount_credit,
                        accounted_weight_debit, accounted_weight_credit,
                        labor_price_per_gram, fixing_price_per_gram, input_metal_type_id,
                        raw_weight, description
                    )
                    VALUES (%s, %s, %s, NOW(), %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s)
                    """,
                    (
                        supplier_id,
                        supplier_account_id,
                        reversal_id,
                        f"REVERSAL_{self._row_value(transaction, 'type') or 'ENTRY'}",
                        self._row_value(transaction, "currency_id"),
                        self._row_value(transaction, "metal_type_id"),
                        self._row_value(transaction, "amount") or 0,
                        amount_debit,
                        amount_credit,
                        weight_debit,
                        weight_credit,
                        self._row_value(transaction, "labor_price_per_gram") or 0,
                        self._row_value(transaction, "fixing_price_per_gram") or 0,
                        self._row_value(transaction, "input_metal_type_id"),
                        self._row_value(transaction, "raw_weight") or 0,
                        reason,
                    ),
                )
            insert_supplier_audit(
                cursor,
                user_id,
                "[REVERSE] SUPPLIER_OPERATION",
                {
                    "supplier_id": supplier_id,
                    "supplier_account_id": supplier_account_id,
                    "operation_id": reversal_id,
                    "reversed_operation_id": reversed_operation_id,
                    "reason": reason,
                },
            )
            return reversal_id

        return self._run_atomic_settlement(action)

    def process_atomic_settlement(
        self,
        supplier_id: int,
        data: Dict,
        user_id: int,
        *,
        artisan_compatibility: bool = False,
    ) -> Tuple[bool, str]:
        try:
            self._require_financial_user(user_id)
            items = list(data.get("items") or [])
            if not items:
                raise ValueError("At least one settlement item is required.")
            if not data.get("apply_to_coffre") or not data.get("coffre_id"):
                raise ValueError("A real treasury movement is required for supplier settlement.")
        except ValueError as exc:
            return False, str(exc)

        def action(cursor):
            permission = "act_artisan_pay" if artisan_compatibility else (
                SUPPLIER_OPERATION_CREATE if data.get("is_purchase") else SUPPLIER_PAYMENT_POST
            )
            require_supplier_permission(cursor, user_id, permission)
            account = self._resolve_settlement_account(cursor, supplier_id, data)
            description = str(data.get("description") or "Supplier settlement")
            if data.get("is_purchase"):
                receipt_lines = []
                source_currency = None
                for item in items:
                    if str(item.get("mode") or "").upper() != "METAL":
                        raise ValueError("A supplier receipt must identify received physical metal.")
                    if source_currency not in (None, item.get("source_id")):
                        raise ValueError("Received pieces with different currencies require separate receipts.")
                    source_currency = item.get("source_id")
                    receipt_lines.append(
                        {
                            "raw_weight": item.get("paid_value", item.get("value")),
                            "input_purity": item.get("titre_paye") or data.get("supplier_purity"),
                            "notes": item.get("note"),
                            "is_assayed": item.get("is_assayed", False),
                        }
                    )
                operation_id = self._post_received_metals_in_transaction(
                    cursor,
                    supplier_id,
                    account,
                    receipt_lines,
                    data["coffre_id"],
                    source_currency,
                    user_id,
                    description,
                )
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[POST] SUPPLIER_RECEIPT_SETTLEMENT",
                    {"supplier_id": supplier_id, "supplier_account_id": account["id"], "operation_id": operation_id},
                )
                return operation_id

            first_operation_id = None
            operation_ids = []
            for item in items:
                mode = str(item.get("mode") or "").upper()
                item_description = str(item.get("note") or description)
                if mode == "MONEY":
                    if int(item.get("source_id") or self.BASE_CURRENCY_ID) != self.BASE_CURRENCY_ID:
                        raise ValueError("Cash supplier settlement must be posted in DZD.")
                    operation_id = self._post_cash_payment_in_transaction(
                        cursor,
                        supplier_id,
                        account,
                        item.get("paid_value", item.get("value")),
                        data["coffre_id"],
                        user_id,
                        item_description,
                    )
                elif mode == "METAL" and item.get("is_fixing"):
                    operation_id = self._post_fixing_payment_in_transaction(
                        cursor,
                        supplier_id,
                        account,
                        item.get("value"),
                        item.get("fixing_price"),
                        data["coffre_id"],
                        user_id,
                        item_description,
                    )
                elif mode == "METAL":
                    operation_id = self._post_metal_payment_in_transaction(
                        cursor,
                        supplier_id,
                        account,
                        item.get("metal_ids"),
                        data["coffre_id"],
                        item.get("source_id"),
                        user_id,
                        item_description,
                    )
                else:
                    raise ValueError("Unsupported supplier settlement item.")
                operation_ids.append(operation_id)
                first_operation_id = first_operation_id or operation_id
            insert_supplier_audit(
                cursor,
                user_id,
                "[POST] ARTISAN_PAYMENT_SETTLEMENT"
                if artisan_compatibility
                else "[POST] SUPPLIER_PAYMENT_SETTLEMENT",
                {
                    "supplier_id": supplier_id,
                    "supplier_account_id": account["id"],
                    "operation_ids": operation_ids,
                },
            )
            return first_operation_id

        success, message, _operation_id = self._run_atomic_settlement(action)
        return success, message

    @staticmethod
    def _add_initial_balance(bucket: Dict, row: Dict) -> None:
        amount = float(row.get("initial_amount") or 0)
        if row.get("currency_id") is not None:
            bucket["money_balance_dzd"] += amount
        elif SupplierOperationManager._is_silver_asset(
            row.get("metal_type_id"), row.get("metal_name", ""), row.get("metal_category", "")
        ):
            bucket["silver_balance_grams"] += amount
        else:
            bucket["gold_balance_grams"] += amount

    @staticmethod
    def _add_transaction_balance(bucket: Dict, row: Dict) -> None:
        transaction_type = str(row.get("type") or "").upper()
        sign = 1 if transaction_type.startswith("PURCHASE") else (
            -1 if transaction_type.startswith("PAYMENT") or transaction_type.startswith("RETURN") else 0
        )
        amount_debit = float(row.get("amount_debit") or 0)
        amount_credit = float(row.get("amount_credit") or 0)
        weight_debit = float(row.get("accounted_weight_debit") or 0)
        weight_credit = float(row.get("accounted_weight_credit") or 0)
        money_delta = amount_credit - amount_debit
        weight_delta = weight_credit - weight_debit
        if money_delta == 0 and row.get("currency_id") is not None:
            money_delta = float(row.get("amount") or 0) * sign
        if weight_delta == 0 and row.get("metal_type_id") is not None:
            weight_delta = float(row.get("amount") or 0) * sign
        bucket["money_balance_dzd"] += money_delta
        if SupplierOperationManager._is_silver_asset(
            row.get("metal_type_id"), row.get("metal_name", ""), row.get("metal_category", "")
        ):
            bucket["silver_balance_grams"] += weight_delta
        else:
            bucket["gold_balance_grams"] += weight_delta

    @staticmethod
    def _new_balance_bucket(account: Optional[Dict] = None) -> Dict:
        account = account or {}
        return {
            "supplier_account_id": account.get("id"),
            "account_code": account.get("code") or "DEFAULT",
            "account_name": account.get("name") or "Default",
            "account_type": account.get("account_type") or "DEFAULT",
            "is_active": account.get("is_active", True),
            "reference_metal_type_id": account.get("reference_metal_type_id"),
            "reference_purity": account.get("reference_purity"),
            "money_balance_dzd": 0.0,
            "gold_balance_grams": 0.0,
            "silver_balance_grams": 0.0,
        }

    def get_account_balances(self, supplier_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(
                    """
                    SELECT id, code, name, account_type,
                           reference_metal_type_id, reference_purity, is_active
                    FROM SupplierAccounts
                    WHERE supplier_id = %s
                    ORDER BY code, id
                    """,
                    (supplier_id,),
                )
                accounts = cursor.fetchall()
                buckets = {row["id"]: self._new_balance_bucket(row) for row in accounts}
                default_id = next(
                    (row["id"] for row in accounts if str(row.get("code") or "").upper() == "DEFAULT"),
                    None,
                )

                def bucket(account_id):
                    key = account_id if account_id in buckets else default_id
                    if key not in buckets:
                        buckets[key] = self._new_balance_bucket()
                    return buckets[key]

                cursor.execute(
                    """
                    SELECT pib.*, mt.name AS metal_name, mt.metal_category
                    FROM PartnerInitialBalances pib
                    LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                    WHERE pib.partner_id = %s AND pib.partner_type = 'SUPPLIER'
                    """,
                    (supplier_id,),
                )
                for row in cursor.fetchall():
                    self._add_initial_balance(bucket(row.get("supplier_account_id")), row)

                cursor.execute(
                    """
                    SELECT t.*, mt.name AS metal_name, mt.metal_category
                    FROM SupplierTransactions t
                    LEFT JOIN MetalTypes mt ON mt.id = t.metal_type_id
                    LEFT JOIN SupplierOperations o ON o.id = t.operation_id
                    WHERE t.supplier_id = %s
                      AND (t.operation_id IS NULL OR o.status = 'POSTED')
                    """,
                    (supplier_id,),
                )
                for row in cursor.fetchall():
                    self._add_transaction_balance(bucket(row.get("supplier_account_id")), row)

            result = list(buckets.values())
            for row in result:
                row["metal_balance_grams"] = row["gold_balance_grams"] + row["silver_balance_grams"]
            return result
        except Exception as exc:
            logging.error("Unable to get supplier account balances: %s", exc)
            return []

    def get_supplier_account_summary(self, supplier_id: int) -> Dict:
        accounts = self.get_account_balances(supplier_id)
        totals = {
            "money_balance_dzd": sum(row["money_balance_dzd"] for row in accounts),
            "gold_balance_grams": sum(row["gold_balance_grams"] for row in accounts),
            "silver_balance_grams": sum(row["silver_balance_grams"] for row in accounts),
        }
        totals["metal_balance_grams"] = (
            totals["gold_balance_grams"] + totals["silver_balance_grams"]
        )
        return {"supplier_id": supplier_id, "accounts": accounts, "totals": totals}
