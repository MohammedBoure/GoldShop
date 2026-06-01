"""High-level supplier settlement orchestration."""

from __future__ import annotations

from typing import Dict, Tuple

from ..supplier_security import (
    SUPPLIER_OPERATION_CREATE,
    SUPPLIER_PAYMENT_POST,
)
from .base import _package_module


class SupplierOperationSettlementMixin:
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
            _package_module().require_supplier_permission(cursor, user_id, permission)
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
                _package_module().insert_supplier_audit(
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
            _package_module().insert_supplier_audit(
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
