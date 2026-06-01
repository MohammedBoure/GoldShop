"""Supplier payable summary generation."""

from __future__ import annotations

import datetime as dt
import logging
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from ..supplier_security import SUPPLIER_STATEMENT_VIEW
from .permissions import require_supplier_permission


class SupplierDebtSummaryMixin:
    def get_supplier_debt_summary(self, user_id: int = None) -> Dict[str, Any]:
        """Return balances by supplier/account with a 750-per-mille gold equivalent."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                require_supplier_permission(cursor, user_id, SUPPLIER_STATEMENT_VIEW)
                cursor.execute(
                    """
                    SELECT s.id, s.name, s.base_metal_type_id, mt.purity_value AS base_purity
                    FROM Suppliers s
                    LEFT JOIN MetalTypes mt ON mt.id = s.base_metal_type_id
                    WHERE s.is_active = TRUE
                      AND s.supplier_type IN ('SUPPLIER', 'BOTH')
                    ORDER BY s.name, s.id
                    """
                )
                suppliers = list(cursor.fetchall() or [])
                cursor.execute(
                    """
                    SELECT sa.id, sa.supplier_id, sa.code, sa.name, sa.reference_purity,
                           mt.metal_category
                    FROM SupplierAccounts sa
                    LEFT JOIN MetalTypes mt ON mt.id = sa.reference_metal_type_id
                    WHERE sa.supplier_id IN (
                        SELECT id FROM Suppliers
                        WHERE is_active = TRUE AND supplier_type IN ('SUPPLIER', 'BOTH')
                    )
                    ORDER BY sa.supplier_id, sa.code, sa.id
                    """
                )
                accounts = list(cursor.fetchall() or [])
                cursor.execute(
                    """
                    SELECT pib.*, mt.name AS metal_name, mt.metal_category
                    FROM PartnerInitialBalances pib
                    LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                    WHERE pib.partner_type = 'SUPPLIER'
                    """
                )
                initial_rows = list(cursor.fetchall() or [])
                cursor.execute(
                    """
                    SELECT t.*, mt.id AS resolved_metal_type_id, mt.name AS metal_name,
                           mt.metal_category, sa.code AS supplier_account_code,
                           so.status AS supplier_operation_status
                    FROM SupplierTransactions t
                    LEFT JOIN MetalTypes mt ON mt.id = COALESCE(t.input_metal_type_id, t.metal_type_id)
                    LEFT JOIN SupplierAccounts sa ON sa.id = t.supplier_account_id
                    LEFT JOIN SupplierOperations so ON so.id = t.operation_id
                    WHERE t.operation_id IS NULL OR so.status = 'POSTED'
                    """
                )
                transactions = list(cursor.fetchall() or [])
        except Exception as exc:
            logging.error("Unable to create supplier debt summary: %s", exc)
            return {"rows": [], "totals": self._empty_balance()}

        supplier_by_id = {int(row["id"]): row for row in suppliers}
        accounts_by_supplier: Dict[int, List[Dict[str, Any]]] = {}
        buckets: OrderedDict[Any, Dict[str, Any]] = OrderedDict()
        for account in accounts:
            supplier_id = int(account["supplier_id"])
            accounts_by_supplier.setdefault(supplier_id, []).append(account)
            supplier = supplier_by_id.get(supplier_id)
            if supplier:
                buckets[(supplier_id, account["id"])] = self._new_summary_bucket(supplier, account)

        def bucket_for(supplier_id: int, account_id):
            supplier = supplier_by_id.get(int(supplier_id))
            if not supplier:
                return None
            if account_id is None:
                default = next(
                    (
                        account for account in accounts_by_supplier.get(int(supplier_id), [])
                        if str(account.get("code") or "").upper() == "DEFAULT"
                    ),
                    None,
                )
                account_id = default.get("id") if default else None
                account = default
            else:
                account = next(
                    (
                        item for item in accounts_by_supplier.get(int(supplier_id), [])
                        if item.get("id") == account_id
                    ),
                    None,
                )
            key = (int(supplier_id), account_id)
            if key not in buckets:
                buckets[key] = self._new_summary_bucket(supplier, account)
            return buckets[key]

        for row in initial_rows:
            target = bucket_for(row["partner_id"], row.get("supplier_account_id"))
            if target:
                self._add_delta(target, self._initial_delta(row))
        for row in transactions:
            target = bucket_for(row["supplier_id"], row.get("supplier_account_id"))
            if target:
                self._add_delta(target, self._transaction_delta(row))

        rows = []
        totals = self._empty_balance()
        totals["gold_equivalent_750"] = self._weight(0)
        for target in buckets.values():
            purity = self._decimal(target.get("reference_purity") or 750)
            target["gold_equivalent_750"] = self._weight(
                target["gold_weight"] * purity / self.GOLD_REFERENCE_PURITY
            )
            rows.append(target)
            self._add_delta(totals, target)
            totals["gold_equivalent_750"] = self._weight(
                totals["gold_equivalent_750"] + target["gold_equivalent_750"]
            )
        return {
            "reference_purity": self.GOLD_REFERENCE_PURITY,
            "generated_at": dt.datetime.now(),
            "rows": rows,
            "totals": totals,
        }

    def _new_summary_bucket(self, supplier: Dict[str, Any], account: Optional[Dict[str, Any]]):
        account = account or {}
        bucket = self._empty_balance()
        bucket.update({
            "supplier_id": supplier.get("id"),
            "supplier_name": supplier.get("name") or "",
            "supplier_account_id": account.get("id"),
            "account_code": account.get("code") or "DEFAULT",
            "account_name": account.get("name") or "Default",
            "reference_purity": account.get("reference_purity") or supplier.get("base_purity") or 750,
        })
        return bucket
