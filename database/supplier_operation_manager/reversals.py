"""Supplier operation reversal workflows."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from ..supplier_security import SUPPLIER_OPERATION_REVERSE
from .base import _package_module


class SupplierOperationReversalMixin:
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
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_REVERSE)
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
            _package_module().insert_supplier_audit(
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
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_REVERSE)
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
            _package_module().insert_supplier_audit(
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
