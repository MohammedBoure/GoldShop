"""Supplier statement and payable summary reporting dialogs."""

from __future__ import annotations

import datetime as dt
import json

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from database.system_logger import active_user_id
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)


class SupplierStatementDialog(QDialog):
    """Display operation lines and running balances as an Excel replacement."""

    def __init__(self, manager, supplier_id: int, supplier_name: str, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.supplier_id = supplier_id
        self.supplier_name = supplier_name
        self.statement = None
        self.setWindowTitle(f"Releve fournisseur - {supplier_name}")
        self.resize(1500, 800)
        self._build_ui()
        self._load_accounts()
        self.load_statement()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        filters = QGroupBox("Periode et compte")
        form = QFormLayout(filters)
        self.combo_account = QComboBox()
        self.date_from = QDateEdit(QDate.currentDate().addMonths(-1))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_from.setCalendarPopup(True)
        self.date_to.setCalendarPopup(True)
        actions = QHBoxLayout()
        self.btn_load = QPushButton("Afficher")
        self.btn_export = QPushButton("Exporter XLSX")
        self.btn_export.setProperty("permission_key", "supplier_statement_export")
        self.btn_close = QPushButton("Fermer")
        self.btn_load.clicked.connect(self.load_statement)
        self.btn_export.clicked.connect(self.export_statement)
        self.btn_close.clicked.connect(self.accept)
        for input_widget in (self.combo_account, self.date_from, self.date_to):
            apply_touch_input_defaults(input_widget)
        for button in (self.btn_load, self.btn_export, self.btn_close):
            apply_touch_button_defaults(button, primary=button is self.btn_load)
        actions.addWidget(self.btn_load)
        actions.addWidget(self.btn_export)
        actions.addStretch()
        actions.addWidget(self.btn_close)
        form.addRow("Compte :", self.combo_account)
        form.addRow("Du :", self.date_from)
        form.addRow("Au :", self.date_to)
        form.addRow("", actions)
        layout.addWidget(filters)

        self.lbl_opening = QLabel("Ouverture: -")
        self.lbl_closing = QLabel("Cloture: -")
        self.lbl_opening.setStyleSheet("font-weight: bold; color: #6c3483;")
        self.lbl_closing.setStyleSheet("font-weight: bold; color: #1f618d;")
        balances = QHBoxLayout()
        balances.addWidget(self.lbl_opening)
        balances.addStretch()
        balances.addWidget(self.lbl_closing)
        layout.addLayout(balances)

        self.table = QTableWidget(0, 18)
        self.table.setHorizontalHeaderLabels([
            "Date", "Document", "État", "Source", "Marques", "Compte", "Type", "Description",
            "Poids brut", "Titre", "Poids compte", "Afacon", "Main oeuvre",
            "Montant", "Delta poids", "Delta DA", "Solde poids", "Solde DA",
        ])
        apply_touch_table_defaults(self.table)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.cellClicked.connect(self.select_row)
        layout.addWidget(self.table, stretch=1)

        self.txt_detail = QPlainTextEdit()
        self.txt_detail.setReadOnly(True)
        self.txt_detail.setMaximumHeight(125)
        self.txt_detail.setPlaceholderText("Selectionnez une ligne pour lire la source et les details.")
        apply_touch_input_defaults(self.txt_detail)
        layout.addWidget(self.txt_detail)

    def _load_accounts(self):
        self.combo_account.clear()
        self.combo_account.addItem("Tous les comptes", None)
        summary = self.manager.supplier_operations.get_supplier_account_summary(self.supplier_id)
        for account in summary.get("accounts") or []:
            account_id = account.get("supplier_account_id")
            if account_id:
                self.combo_account.addItem(
                    f"{account.get('account_code')} - {account.get('account_name') or ''}",
                    account_id,
                )

    @staticmethod
    def _balances_text(balance):
        return (
            f"Or {float(balance.get('gold_weight') or 0):,.3f} g | "
            f"Arg {float(balance.get('silver_weight') or 0):,.3f} g | "
            f"DA {float(balance.get('money_dzd') or 0):,.2f}"
        )

    def load_statement(self):
        try:
            self.statement = self.manager.supplier_statements.get_supplier_statement(
                self.supplier_id,
                self.date_from.date().toPython(),
                self.date_to.date().toPython(),
                self.combo_account.currentData(),
                user_id=active_user_id.get(),
            )
        except (PermissionError, ValueError) as exc:
            QMessageBox.warning(self, "Acces au releve", str(exc))
            return
        if not self.statement:
            QMessageBox.critical(self, "Erreur", "Impossible de produire le releve fournisseur.")
            return
        self.lbl_opening.setText(
            f"Ouverture: {self._balances_text(self.statement['opening_balance'])}"
        )
        self.lbl_closing.setText(
            f"Cloture: {self._balances_text(self.statement['closing_balance'])}"
        )
        self.table.setRowCount(0)
        for record in self.statement.get("rows") or []:
            row = self.table.rowCount()
            self.table.insertRow(row)
            running_weight = (
                float(record.get("running_gold_weight") or 0)
                + float(record.get("running_silver_weight") or 0)
            )
            flags = [self._source_badge(record)]
            if record.get("requires_review"):
                flags.append("À vérifier")
            if record.get("is_corrected"):
                flags.append("Corrigé")
            cells = [
                str(record.get("operation_date") or "")[:10],
                record.get("operation_number") or "",
                record.get("status") or "",
                self._source_badge(record),
                " / ".join(flags),
                record.get("account_code") or "DEFAULT",
                record.get("operation_type") or "",
                record.get("item_description") or record.get("description") or "",
                self._format(record.get("raw_weight"), 3),
                self._format(record.get("input_purity"), 2),
                self._format(record.get("accounted_weight"), 3),
                self._format(record.get("labor_price_per_gram"), 2),
                self._format(record.get("labor_amount"), 2),
                self._format(record.get("money_amount"), 2),
                self._format(record.get("weight_delta"), 3),
                self._format(record.get("money_delta"), 2),
                f"{running_weight:,.3f}",
                self._format(record.get("running_money_dzd"), 2),
            ]
            for column, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, record)
                if record.get("requires_review"):
                    item.setBackground(QColor("#fff3cd"))
                elif record.get("is_corrected"):
                    item.setBackground(QColor("#f8d7da"))
                elif record.get("source_kind") == "SUPPLIER_CREDIT":
                    item.setBackground(QColor("#fff4db"))
                elif record.get("is_imported"):
                    item.setBackground(QColor("#d9edf7"))
                self.table.setItem(row, column, item)

    @staticmethod
    def _source_badge(record) -> str:
        label = str(record.get("source_label") or "").strip()
        if label:
            return label
        source_kind = str(record.get("source_kind") or "MANUAL").upper()
        operation_type = str(record.get("operation_type") or "").upper()
        if source_kind == "SUPPLIER_CREDIT" and operation_type == "OPENING_BALANCE":
            return "Balance initiale"
        if source_kind in {"SUPPLIER_CREDIT", "LEGACY_IMPORT", "LEGACY_TRANSACTION"}:
            return "Crédit fournisseur"
        return "Normal"

    @staticmethod
    def _display_reference(value) -> str:
        reference = str(value or "").strip()
        if reference.startswith("LegacyImportRows:"):
            return "Archive #" + reference.split(":", 1)[1]
        if reference.startswith("SupplierCreditRows:"):
            return "Crédit fournisseur #" + reference.split(":", 1)[1]
        return reference

    @staticmethod
    def _format(value, decimals: int) -> str:
        return "" if value is None else f"{float(value):,.{decimals}f}"

    def select_row(self, row: int, _column: int):
        item = self.table.item(row, 0)
        record = item.data(Qt.UserRole) if item else None
        if not record:
            return
        details = {
            "document": record.get("operation_number"),
            "status": record.get("status"),
            "source": self._source_badge(record),
            "lot_interne": record.get("legacy_batch_id"),
            "reference": self._display_reference(record.get("source_row_reference")),
            "notes": record.get("notes"),
            "requires_review": bool(record.get("requires_review")),
            "corrected_or_reversed": bool(record.get("is_corrected")),
        }
        self.txt_detail.setPlainText(json.dumps(details, ensure_ascii=False, indent=2, default=str))

    def export_statement(self):
        if not self.statement:
            self.load_statement()
        if not self.statement:
            return
        default_name = (
            f"Supplier_Statement_{self.supplier_name}_{self.statement['start_date']}_"
            f"{self.statement['end_date']}.xlsx"
        ).replace(" ", "_")
        path, _selected = QFileDialog.getSaveFileName(
            self, "Exporter le releve fournisseur", default_name, "Excel Workbook (*.xlsx)"
        )
        if not path:
            return
        try:
            self.manager.supplier_statements.export_statement_xlsx(
                self.statement, path, user_id=active_user_id.get()
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export", f"Echec export XLSX: {exc}")
            return
        QMessageBox.information(self, "Export", "Releve fournisseur exporte.")


class SupplierDebtSummaryDialog(QDialog):
    """Display supplier debt by account and export an auditable workbook."""

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.report = None
        self.setWindowTitle("Rapport global des dettes fournisseurs")
        self.resize(1080, 650)
        layout = QVBoxLayout(self)
        self.lbl_totals = QLabel()
        self.lbl_totals.setStyleSheet("font-weight: bold; color: #6d4c41;")
        layout.addWidget(self.lbl_totals)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "Fournisseur", "Compte", "Titre", "Or original", "Or equiv. 750", "Argent", "DA"
        ])
        apply_touch_table_defaults(self.table)
        self.table.verticalHeader().setDefaultSectionSize(44)
        layout.addWidget(self.table)
        actions = QHBoxLayout()
        refresh = QPushButton("Actualiser")
        export = QPushButton("Exporter XLSX")
        export.setProperty("permission_key", "supplier_statement_export")
        close = QPushButton("Fermer")
        refresh.clicked.connect(self.load_report)
        export.clicked.connect(self.export_report)
        close.clicked.connect(self.accept)
        for button in (refresh, export, close):
            apply_touch_button_defaults(button, primary=button is refresh)
        actions.addWidget(refresh)
        actions.addWidget(export)
        actions.addStretch()
        actions.addWidget(close)
        layout.addLayout(actions)
        self.load_report()

    def load_report(self):
        try:
            self.report = self.manager.supplier_statements.get_supplier_debt_summary(
                user_id=active_user_id.get()
            )
        except PermissionError as exc:
            QMessageBox.warning(self, "Acces au rapport", str(exc))
            self.report = {"rows": [], "totals": {}}
        self.table.setRowCount(0)
        for record in self.report.get("rows") or []:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                record.get("supplier_name") or "",
                record.get("account_code") or "DEFAULT",
                f"{float(record.get('reference_purity') or 0):.2f}",
                f"{float(record.get('gold_weight') or 0):,.3f}",
                f"{float(record.get('gold_equivalent_750') or 0):,.3f}",
                f"{float(record.get('silver_weight') or 0):,.3f}",
                f"{float(record.get('money_dzd') or 0):,.2f}",
            ]
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        totals = self.report.get("totals") or {}
        self.lbl_totals.setText(
            f"TOTAL: Or {float(totals.get('gold_weight') or 0):,.3f} g | "
            f"Equivalent 750 {float(totals.get('gold_equivalent_750') or 0):,.3f} g | "
            f"Arg {float(totals.get('silver_weight') or 0):,.3f} g | "
            f"DA {float(totals.get('money_dzd') or 0):,.2f}"
        )

    def export_report(self):
        if not self.report:
            self.load_report()
        default_name = f"Supplier_Payables_{dt.date.today().isoformat()}.xlsx"
        path, _selected = QFileDialog.getSaveFileName(
            self, "Exporter le rapport fournisseurs", default_name, "Excel Workbook (*.xlsx)"
        )
        if not path:
            return
        try:
            self.manager.supplier_statements.export_debt_summary_xlsx(
                self.report, path, user_id=active_user_id.get()
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export", f"Echec export XLSX: {exc}")
            return
        QMessageBox.information(self, "Export", "Rapport fournisseurs exporte.")
