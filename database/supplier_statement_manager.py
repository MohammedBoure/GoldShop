"""Supplier statements, payable summaries, and reviewable XLSX reports."""

from __future__ import annotations

import datetime as dt
import logging
from collections import OrderedDict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .supplier_manager import SupplierManager
from .supplier_security import (
    SUPPLIER_STATEMENT_EXPORT,
    SUPPLIER_STATEMENT_VIEW,
    require_supplier_permission,
)


class SupplierStatementManager:
    """Read-only reporting service for the structured and legacy supplier ledger."""

    GOLD_REFERENCE_PURITY = Decimal("750")
    WEIGHT_QUANTUM = Decimal("0.001")
    MONEY_QUANTUM = Decimal("0.01")
    ZERO = Decimal("0")

    def __init__(self, db_instance):
        self.db = db_instance
        self.suppliers = SupplierManager(db_instance)

    @classmethod
    def _decimal(cls, value, quantum: Optional[Decimal] = None) -> Decimal:
        try:
            result = Decimal(str(value or 0))
        except (InvalidOperation, TypeError, ValueError):
            result = cls.ZERO
        return result.quantize(quantum, rounding=ROUND_HALF_UP) if quantum else result

    @classmethod
    def _weight(cls, value) -> Decimal:
        return cls._decimal(value, cls.WEIGHT_QUANTUM)

    @classmethod
    def _money(cls, value) -> Decimal:
        return cls._decimal(value, cls.MONEY_QUANTUM)

    @staticmethod
    def _date(value) -> dt.date:
        if isinstance(value, dt.datetime):
            return value.date()
        if isinstance(value, dt.date):
            return value
        return dt.date.fromisoformat(str(value)[:10])

    @classmethod
    def _empty_balance(cls) -> Dict[str, Decimal]:
        return {
            "gold_weight": cls._weight(0),
            "silver_weight": cls._weight(0),
            "money_dzd": cls._money(0),
        }

    @classmethod
    def _copy_balance(cls, value: Dict[str, Decimal]) -> Dict[str, Decimal]:
        return {
            "gold_weight": cls._weight(value.get("gold_weight")),
            "silver_weight": cls._weight(value.get("silver_weight")),
            "money_dzd": cls._money(value.get("money_dzd")),
        }

    @classmethod
    def _add_delta(cls, balance: Dict[str, Decimal], delta: Dict[str, Decimal]) -> None:
        balance["gold_weight"] = cls._weight(balance["gold_weight"] + delta["gold_weight"])
        balance["silver_weight"] = cls._weight(balance["silver_weight"] + delta["silver_weight"])
        balance["money_dzd"] = cls._money(balance["money_dzd"] + delta["money_dzd"])

    @classmethod
    def _initial_delta(cls, row: Dict[str, Any]) -> Dict[str, Decimal]:
        delta = cls._empty_balance()
        amount = cls._decimal(row.get("initial_amount"))
        if row.get("currency_id") is not None:
            delta["money_dzd"] = cls._money(amount)
        elif SupplierManager._is_silver_asset(
            row.get("metal_type_id"), row.get("metal_name", ""), row.get("metal_category", "")
        ):
            delta["silver_weight"] = cls._weight(amount)
        else:
            delta["gold_weight"] = cls._weight(amount)
        return delta

    def _transaction_delta(self, row: Dict[str, Any]) -> Dict[str, Decimal]:
        normalized = self.suppliers._normalize_transaction_row(row)
        delta = self._empty_balance()
        delta["money_dzd"] = self._money(normalized.get("money_delta"))
        if normalized.get("is_silver"):
            delta["silver_weight"] = self._weight(normalized.get("weight_delta"))
        else:
            delta["gold_weight"] = self._weight(normalized.get("weight_delta"))
        return delta

    @staticmethod
    def _mapped_account_id(row: Dict[str, Any], default_account_id: Optional[int]):
        return row.get("supplier_account_id") or default_account_id

    @classmethod
    def _selected_account(
        cls, row: Dict[str, Any], selected_account_id: Optional[int], default_account_id: Optional[int]
    ) -> bool:
        if selected_account_id is None:
            return True
        return cls._mapped_account_id(row, default_account_id) == selected_account_id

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

    @staticmethod
    def _source_label(document: Dict[str, Any]) -> str:
        source_kind = str(document.get("source_kind") or "MANUAL").upper()
        operation_type = str(document.get("operation_type") or "").upper()
        if source_kind == "SUPPLIER_CREDIT" and operation_type == "OPENING_BALANCE":
            return "Balance initiale"
        if source_kind in {"SUPPLIER_CREDIT", "LEGACY_IMPORT", "LEGACY_TRANSACTION"}:
            return "Crédit fournisseur"
        return "Normal"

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

    @staticmethod
    def _load_workbook():
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        return Workbook, Font, PatternFill

    @staticmethod
    def _fit_columns(sheet) -> None:
        for column in sheet.columns:
            values = [len(str(cell.value or "")) for cell in column]
            sheet.column_dimensions[column[0].column_letter].width = min(max(values + [10]) + 2, 48)

    def _require_export_permission(self, user_id: int) -> None:
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            require_supplier_permission(cursor, user_id, SUPPLIER_STATEMENT_EXPORT)

    def export_statement_xlsx(self, statement: Dict[str, Any], output_path, user_id: int = None) -> str:
        self._require_export_permission(user_id)
        Workbook, Font, PatternFill = self._load_workbook()
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Supplier Statement"
        supplier = statement["supplier"]
        account = statement.get("account")
        sheet.append(["Supplier statement", supplier.get("name", "")])
        sheet.append(["Generated at", dt.datetime.now().isoformat(timespec="minutes")])
        sheet.append(["Period", f"{statement['start_date']} - {statement['end_date']}"])
        sheet.append(["Account", account.get("code") if account else "ALL"])
        sheet.append(["Reference purity", account.get("reference_purity") if account else "Mixed / by account"])
        opening = statement["opening_balance"]
        closing = statement["closing_balance"]
        sheet.append(["Opening", opening["gold_weight"], opening["silver_weight"], opening["money_dzd"]])
        sheet.append(["Closing", closing["gold_weight"], closing["silver_weight"], closing["money_dzd"]])
        headers = [
            "Date", "Document", "Status", "Source", "Account", "Type", "Description",
            "Item", "Raw weight", "Input purity", "Accounted weight", "Afacon / g",
            "Labor amount", "Montant", "Difference", "Review", "Weight delta",
            "DA delta", "Running gold", "Running silver", "Running DA", "Source row",
        ]
        sheet.append([])
        header_row = sheet.max_row + 1
        sheet.append(headers)
        for cell in sheet[header_row]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="D9EAD3")
        for row in statement.get("rows") or []:
            sheet.append([
                row.get("operation_date"),
                row.get("operation_number"),
                row.get("status"),
                row.get("source_kind"),
                row.get("account_code"),
                row.get("operation_type"),
                row.get("description"),
                row.get("item_description"),
                row.get("raw_weight"),
                row.get("input_purity"),
                row.get("accounted_weight"),
                row.get("labor_price_per_gram"),
                row.get("labor_amount"),
                row.get("money_amount"),
                row.get("amount_difference"),
                "YES" if row.get("requires_review") else "",
                row.get("weight_delta"),
                row.get("money_delta"),
                row.get("running_gold_weight"),
                row.get("running_silver_weight"),
                row.get("running_money_dzd"),
                row.get("source_row_reference"),
            ])
        self._fit_columns(sheet)
        path = str(Path(output_path))
        workbook.save(path)
        return path

    def export_debt_summary_xlsx(self, report: Dict[str, Any], output_path, user_id: int = None) -> str:
        self._require_export_permission(user_id)
        Workbook, Font, PatternFill = self._load_workbook()
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Supplier Payables"
        sheet.append(["Supplier payable report", "Gold equivalent at 750/1000"])
        sheet.append(["Generated at", report.get("generated_at")])
        headers = [
            "Supplier", "Account", "Reference purity", "Gold original (g)",
            "Gold equivalent 750 (g)", "Silver (g)", "DA",
        ]
        sheet.append([])
        sheet.append(headers)
        for cell in sheet[sheet.max_row]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="FFF2CC")
        for row in report.get("rows") or []:
            sheet.append([
                row.get("supplier_name"), row.get("account_code"), row.get("reference_purity"),
                row.get("gold_weight"), row.get("gold_equivalent_750"),
                row.get("silver_weight"), row.get("money_dzd"),
            ])
        totals = report.get("totals") or {}
        sheet.append([
            "TOTAL", "", "", totals.get("gold_weight"), totals.get("gold_equivalent_750"),
            totals.get("silver_weight"), totals.get("money_dzd"),
        ])
        self._fit_columns(sheet)
        path = str(Path(output_path))
        workbook.save(path)
        return path

    def export_reconciliation_xlsx(self, report: Dict[str, Any], output_path, user_id: int = None) -> str:
        self._require_export_permission(user_id)
        Workbook, Font, PatternFill = self._load_workbook()
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Reconciliation"
        passed = not report.get("rejected_rows") and not report.get("tolerance_violations")
        result = "PASS" if passed else "FAIL"
        sheet.append(["Legacy supplier reconciliation", result])
        sheet.append(["Batch", report.get("batch_id")])
        sheet.append(["Publication mode", report.get("publication_mode")])
        sheet.append(["Weight tolerance (g)", report.get("weight_tolerance")])
        sheet.append(["Money tolerance (DA)", report.get("money_tolerance")])
        sheet.append(["Accepted rows", report.get("accepted_row_count")])
        sheet.append(["Rejected rows", report.get("rejected_row_count")])
        sheet.append(["Out of scope rows", report.get("out_of_scope_row_count")])
        sheet.append([])
        sheet.append([
            "Account", "Raw weight", "Accounted weight", "Source accounted weight",
            "Weight difference", "Weight ledger delta", "Money amount", "Labor amount",
            "Fixing amount", "Money difference", "Money ledger delta",
        ])
        for cell in sheet[sheet.max_row]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="D9EAD3" if passed else "F4CCCC")
        for group in report.get("groups") or []:
            sheet.append([
                group.get("account_code"), group.get("raw_weight"),
                group.get("accounted_weight"), group.get("source_accounted_weight"),
                group.get("weight_difference"), group.get("weight_balance_delta"),
                group.get("money_amount"), group.get("labor_amount"),
                group.get("fixing_amount"), group.get("money_difference"),
                group.get("money_balance_delta"),
            ])
        sheet.append([])
        sheet.append(["Violations"])
        for violation in report.get("tolerance_violations") or []:
            sheet.append([violation])
        for rejected in report.get("rejected_rows") or []:
            sheet.append([f"Row {rejected.get('id')}: {rejected.get('reason')}"])
        self._fit_columns(sheet)
        path = str(Path(output_path))
        workbook.save(path)
        return path
