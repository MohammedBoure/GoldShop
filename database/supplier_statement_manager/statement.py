"""Period supplier statement report generation."""

from __future__ import annotations

import logging
from collections import OrderedDict
from decimal import Decimal
from typing import Any, Dict, List, Optional

from ..supplier_security import SUPPLIER_STATEMENT_VIEW
from .permissions import require_supplier_permission


class SupplierStatementReportMixin:
    def get_supplier_statement(
        self,
        supplier_id: int,
        start_date,
        end_date,
        supplier_account_id: Optional[int] = None,
        user_id: int = None,
    ) -> Dict[str, Any]:
        """Return a period statement with operation detail and running balances."""
        start = self._date(start_date)
        end = self._date(end_date)
        if start > end:
            raise ValueError("Statement start date must not be after end date.")

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                require_supplier_permission(cursor, user_id, SUPPLIER_STATEMENT_VIEW)
                cursor.execute(
                    """
                    SELECT s.id, s.name, s.phone, s.base_metal_type_id,
                           mt.purity_value AS base_purity
                    FROM Suppliers s
                    LEFT JOIN MetalTypes mt ON mt.id = s.base_metal_type_id
                    WHERE s.id = %s
                    """,
                    (supplier_id,),
                )
                supplier = cursor.fetchone()
                if not supplier:
                    raise ValueError("Supplier was not found.")

                cursor.execute(
                    """
                    SELECT sa.id, sa.code, sa.name, sa.account_type,
                           sa.reference_metal_type_id, sa.reference_purity, sa.is_active,
                           mt.name AS reference_metal_name, mt.metal_category
                    FROM SupplierAccounts sa
                    LEFT JOIN MetalTypes mt ON mt.id = sa.reference_metal_type_id
                    WHERE sa.supplier_id = %s
                    ORDER BY sa.code, sa.id
                    """,
                    (supplier_id,),
                )
                accounts = list(cursor.fetchall() or [])
                default_account_id = next(
                    (row["id"] for row in accounts if str(row.get("code") or "").upper() == "DEFAULT"),
                    None,
                )
                if supplier_account_id is not None and not any(
                    int(row["id"]) == int(supplier_account_id) for row in accounts
                ):
                    raise ValueError("Supplier account was not found.")

                cursor.execute(
                    """
                    SELECT pib.*, mt.name AS metal_name, mt.metal_category
                    FROM PartnerInitialBalances pib
                    LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                    WHERE pib.partner_type = 'SUPPLIER' AND pib.partner_id = %s
                    """,
                    (supplier_id,),
                )
                initial_rows = list(cursor.fetchall() or [])

                cursor.execute(
                    """
                    SELECT t.*, c.code AS currency_code,
                           mt.id AS resolved_metal_type_id, mt.name AS metal_name,
                           mt.metal_category, mt.purity_value,
                           sa.code AS supplier_account_code, sa.name AS supplier_account_name,
                           so.status AS supplier_operation_status
                    FROM SupplierTransactions t
                    LEFT JOIN Currencies c ON c.id = t.currency_id
                    LEFT JOIN MetalTypes mt ON mt.id = COALESCE(t.input_metal_type_id, t.metal_type_id)
                    LEFT JOIN SupplierAccounts sa ON sa.id = t.supplier_account_id
                    LEFT JOIN SupplierOperations so ON so.id = t.operation_id
                    WHERE t.supplier_id = %s
                      AND DATE(t.transaction_date) <= %s
                      AND (t.operation_id IS NULL OR so.status = 'POSTED')
                    ORDER BY t.transaction_date, t.id
                    """,
                    (supplier_id, end),
                )
                transactions = list(cursor.fetchall() or [])

                params: List[Any] = [supplier_id, start, end]
                account_clause = ""
                if supplier_account_id is not None:
                    account_clause = " AND o.supplier_account_id = %s"
                    params.append(supplier_account_id)
                cursor.execute(
                    f"""
                    SELECT o.id AS operation_id, o.operation_date, o.operation_type,
                           o.description, o.status, o.source_kind, o.legacy_batch_id,
                           o.reversed_operation_id, sa.id AS supplier_account_id,
                           sa.code AS account_code, sa.name AS account_name,
                           sa.reference_purity, mt.name AS reference_metal_name,
                           l.id AS line_id, l.line_type, l.asset_code,
                           l.item_description, l.input_metal_type_id, l.input_purity,
                           l.raw_weight, l.accounted_weight, l.labor_price_per_gram,
                           l.fixing_price_per_gram, l.labor_amount, l.money_amount,
                           l.amount_difference, l.requires_review, l.notes,
                           l.source_row_reference
                    FROM SupplierOperations o
                    JOIN SupplierAccounts sa ON sa.id = o.supplier_account_id
                    LEFT JOIN MetalTypes mt ON mt.id = sa.reference_metal_type_id
                    LEFT JOIN SupplierOperationLines l ON l.operation_id = o.id
                    WHERE o.supplier_id = %s
                      AND DATE(o.operation_date) BETWEEN %s AND %s
                      {account_clause}
                    ORDER BY o.operation_date, o.id, l.id
                    """,
                    tuple(params),
                )
                operation_lines = list(cursor.fetchall() or [])
        except ValueError:
            raise
        except Exception as exc:
            logging.error("Unable to create supplier statement: %s", exc)
            return {}

        opening = self._empty_balance()
        for row in initial_rows:
            if self._selected_account(row, supplier_account_id, default_account_id):
                self._add_delta(opening, self._initial_delta(row))

        operation_deltas: Dict[int, Dict[str, Decimal]] = {}
        period_legacy = []
        for row in transactions:
            if not self._selected_account(row, supplier_account_id, default_account_id):
                continue
            trans_date = self._date(row.get("transaction_date"))
            delta = self._transaction_delta(row)
            if trans_date < start:
                self._add_delta(opening, delta)
            elif row.get("operation_id") is None:
                period_legacy.append((row, delta))
            else:
                op_delta = operation_deltas.setdefault(int(row["operation_id"]), self._empty_balance())
                self._add_delta(op_delta, delta)

        documents: OrderedDict[Any, Dict[str, Any]] = OrderedDict()
        for row in operation_lines:
            operation_id = int(row["operation_id"])
            document = documents.setdefault(
                operation_id,
                {
                    "operation_id": operation_id,
                    "operation_number": f"SUP-{operation_id:06d}",
                    "operation_date": row.get("operation_date"),
                    "operation_type": row.get("operation_type"),
                    "description": row.get("description") or "",
                    "status": row.get("status") or "DRAFT",
                    "source_kind": row.get("source_kind") or "MANUAL",
                    "legacy_batch_id": row.get("legacy_batch_id"),
                    "reversed_operation_id": row.get("reversed_operation_id"),
                    "supplier_account_id": row.get("supplier_account_id"),
                    "account_code": row.get("account_code") or "DEFAULT",
                    "account_name": row.get("account_name") or "Default",
                    "reference_purity": row.get("reference_purity"),
                    "reference_metal_name": row.get("reference_metal_name") or "",
                    "lines": [],
                },
            )
            if row.get("line_id") is not None:
                document["lines"].append({
                    key: row.get(key)
                    for key in (
                        "line_id", "line_type", "asset_code", "item_description",
                        "input_metal_type_id", "input_purity", "raw_weight",
                        "accounted_weight", "labor_price_per_gram",
                        "fixing_price_per_gram", "labor_amount", "money_amount",
                        "amount_difference", "requires_review", "notes",
                        "source_row_reference",
                    )
                })

        for operation_id, document in documents.items():
            document["delta"] = operation_deltas.get(operation_id, self._empty_balance())
            document["is_imported"] = document["source_kind"] == "LEGACY_IMPORT"
            document["is_supplier_credit"] = document["source_kind"] == "SUPPLIER_CREDIT"
            document["source_label"] = self._source_label(document)
            document["requires_review"] = any(
                bool(line.get("requires_review")) for line in document["lines"]
            )
            document["is_corrected"] = (
                document["status"] == "REVERSED"
                or document["operation_type"] == "REVERSAL"
                or bool(document.get("reversed_operation_id"))
            )

        for row, delta in period_legacy:
            trans_id = int(row["id"])
            mapped_account = self._mapped_account_id(row, default_account_id)
            accounts_by_id = {account["id"]: account for account in accounts}
            account = accounts_by_id.get(mapped_account, {})
            documents[f"LEGACY-{trans_id}"] = {
                "operation_id": None,
                "operation_number": f"LEG-{trans_id:06d}",
                "operation_date": row.get("transaction_date"),
                "operation_type": row.get("type") or "LEGACY_TRANSACTION",
                "description": row.get("description") or "",
                "status": "POSTED",
                "source_kind": "LEGACY_TRANSACTION",
                "source_label": "Crédit fournisseur",
                "legacy_batch_id": None,
                "supplier_account_id": mapped_account,
                "account_code": account.get("code") or "DEFAULT",
                "account_name": account.get("name") or "Default",
                "reference_purity": account.get("reference_purity") or supplier.get("base_purity"),
                "reference_metal_name": account.get("reference_metal_name") or "",
                "delta": delta,
                "is_imported": False,
                "is_supplier_credit": False,
                "requires_review": False,
                "is_corrected": False,
                "lines": [{
                    "line_id": None,
                    "line_type": "LEGACY_TRANSACTION",
                    "item_description": row.get("description") or "",
                    "input_purity": row.get("purity_value"),
                    "raw_weight": row.get("raw_weight") or row.get("amount"),
                    "accounted_weight": abs(delta["gold_weight"] + delta["silver_weight"]),
                    "labor_price_per_gram": row.get("labor_price_per_gram"),
                    "fixing_price_per_gram": row.get("fixing_price_per_gram"),
                    "labor_amount": None,
                    "money_amount": abs(delta["money_dzd"]),
                    "amount_difference": None,
                    "requires_review": False,
                    "notes": row.get("description"),
                    "source_row_reference": f"SupplierTransactions:{trans_id}",
                }],
            }

        ordered_documents = sorted(
            documents.values(),
            key=lambda row: (str(row.get("operation_date") or ""), str(row.get("operation_number") or "")),
        )
        running = self._copy_balance(opening)
        flat_rows = []
        for document in ordered_documents:
            self._add_delta(running, document["delta"])
            document["running_balance"] = self._copy_balance(running)
            lines = document["lines"] or [{}]
            for position, line in enumerate(lines):
                row = dict(document)
                row.pop("lines", None)
                row.update(line)
                row["weight_delta"] = (
                    document["delta"]["gold_weight"] + document["delta"]["silver_weight"]
                    if position == 0 else None
                )
                row["money_delta"] = document["delta"]["money_dzd"] if position == 0 else None
                row["running_gold_weight"] = running["gold_weight"]
                row["running_silver_weight"] = running["silver_weight"]
                row["running_money_dzd"] = running["money_dzd"]
                flat_rows.append(row)

        selected_account = next(
            (row for row in accounts if row["id"] == supplier_account_id), None
        )
        return {
            "supplier": supplier,
            "accounts": accounts,
            "supplier_account_id": supplier_account_id,
            "account": selected_account,
            "start_date": start,
            "end_date": end,
            "opening_balance": opening,
            "documents": ordered_documents,
            "rows": flat_rows,
            "closing_balance": self._copy_balance(running),
            "includes_legacy": any(
                row["source_kind"] in {"LEGACY_TRANSACTION", "SUPPLIER_CREDIT"}
                for row in ordered_documents
            ),
        }
