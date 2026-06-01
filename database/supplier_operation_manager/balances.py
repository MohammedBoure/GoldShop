"""Supplier account balance queries."""

from __future__ import annotations

import logging
from typing import Dict, List, Optional


class SupplierOperationBalancesMixin:
    @classmethod
    def _add_initial_balance(cls, bucket: Dict, row: Dict) -> None:
        amount = float(row.get("initial_amount") or 0)
        if row.get("currency_id") is not None:
            bucket["money_balance_dzd"] += amount
        elif cls._is_silver_asset(
            row.get("metal_type_id"), row.get("metal_name", ""), row.get("metal_category", "")
        ):
            bucket["silver_balance_grams"] += amount
        else:
            bucket["gold_balance_grams"] += amount

    @classmethod
    def _add_transaction_balance(cls, bucket: Dict, row: Dict) -> None:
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
        if cls._is_silver_asset(
            row.get("metal_type_id"), row.get("metal_name", ""), row.get("metal_category", "")
        ):
            bucket["silver_balance_grams"] += weight_delta
        else:
            bucket["gold_balance_grams"] += weight_delta

    @classmethod
    def _new_balance_bucket(cls, account: Optional[Dict] = None) -> Dict:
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
