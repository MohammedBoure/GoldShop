"""XLSX exports for supplier reports."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Dict

from ..supplier_security import SUPPLIER_STATEMENT_EXPORT
from .permissions import require_supplier_permission


class SupplierStatementExportMixin:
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
