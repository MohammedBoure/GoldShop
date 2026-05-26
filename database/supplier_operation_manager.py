"""Structured supplier operation posting without treasury or inventory effects."""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Iterable, List, Optional, Tuple

from .system_logger import log_methods


OperationResult = Tuple[bool, str, Optional[int]]


@log_methods("SupplierOperationManager")
class SupplierOperationManager:
    """Creates supplier documents and posts only their supplier-ledger effects."""

    VALID_OPERATION_TYPES = {"OPENING_BALANCE", "GOODS_RECEIPT", "LABOR_CHARGE"}
    WEIGHT_QUANTUM = Decimal("0.001")
    MONEY_QUANTUM = Decimal("0.01")
    PURITY_QUANTUM = Decimal("0.01")
    ZERO = Decimal("0")
    BASE_CURRENCY_ID = 1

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
                notes, source_row_reference
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                account = self._load_account(cursor, supplier_id, supplier_account_id)
                prepared = [self._prepare_line(line, account, operation_type) for line in source_lines]
                operation_id = self._insert_operation(
                    cursor, supplier_id, supplier_account_id, operation_type, "DRAFT",
                    user_id, operation_date, description, source_kind, legacy_batch_id,
                )
                for line in prepared:
                    self._insert_line(cursor, operation_id, line)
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
                           reference_metal_type_id, reference_purity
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
