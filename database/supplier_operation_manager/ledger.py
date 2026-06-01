"""Ledger line and transaction helpers for supplier operations."""

from __future__ import annotations

from decimal import ROUND_HALF_UP
from typing import Dict, Iterable, List, Optional


class SupplierOperationLedgerMixin:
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

    @classmethod
    def _insert_money_credit(cls, 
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
                line["currency_id"] or cls.BASE_CURRENCY_ID,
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

    @classmethod
    def _insert_money_debit(cls, cursor, operation: Dict, line: Dict, transaction_type: str) -> int:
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
                line["currency_id"] or cls.BASE_CURRENCY_ID,
                line["money_amount"],
                line["money_amount"],
                operation.get("description"),
            ),
        )
        return int(cursor.lastrowid)

    @classmethod
    def _insert_cash_movement(cls, 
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
                cls.BASE_CURRENCY_ID,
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
