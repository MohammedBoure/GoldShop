"""Administrative preview and mapping dialog for legacy supplier staging."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from database.system_logger import active_user_id


class SupplierLegacyImportDialog(QDialog):
    """Stage and review legacy rows; it deliberately exposes no publish action."""

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.batch_id = None
        self.selected_row = None
        self.manually_included_sheets = set()
        self.setWindowTitle("Import ancien registre fournisseurs - revue uniquement")
        self.resize(1280, 760)
        self._build_ui()
        self._load_suppliers()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        source = QHBoxLayout()
        self.inp_path = QLineEdit()
        self.inp_path.setReadOnly(True)
        self.btn_choose = QPushButton("Choisir fichier .xls")
        self.btn_choose.clicked.connect(self.choose_file)
        self.btn_stage = QPushButton("Analyser et mettre en attente")
        self.btn_stage.clicked.connect(self.stage_selected_file)
        self.lbl_batch = QLabel("Aucun batch")
        source.addWidget(self.inp_path, stretch=1)
        source.addWidget(self.btn_choose)
        source.addWidget(self.btn_stage)
        source.addWidget(self.lbl_batch)
        layout.addLayout(source)

        self.lbl_notice = QLabel(
            "Revue uniquement : cette fenetre ne cree aucune operation ni aucun solde fournisseur."
        )
        self.lbl_notice.setStyleSheet("color: #8e44ad; font-weight: bold;")
        layout.addWidget(self.lbl_notice)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["Feuille", "Section", "Ligne", "Date", "Poids", "Afacon", "Montant", "Etat", "Message"]
        )
        self.table.cellClicked.connect(self.select_row)
        layout.addWidget(self.table, stretch=1)

        detail_layout = QHBoxLayout()
        self.txt_values = QPlainTextEdit()
        self.txt_values.setReadOnly(True)
        self.txt_values.setPlaceholderText("Valeurs normalisees et originales de la ligne selectionnee")
        detail_layout.addWidget(self.txt_values, stretch=1)

        mapping = QGroupBox("Affectation proposee (staging)")
        mapping_form = QFormLayout(mapping)
        self.combo_supplier = QComboBox()
        self.combo_supplier.currentIndexChanged.connect(self._load_accounts)
        self.inp_new_supplier = QLineEdit()
        self.inp_new_supplier.setPlaceholderText("Nom propose pour un nouveau fournisseur")
        self.combo_account = QComboBox()
        self.inp_account_code = QLineEdit()
        self.inp_account_code.setPlaceholderText("LOCAL / IMPORT si nouveau compte")
        self.combo_type = QComboBox()
        for label, operation_type in (
            ("Reception / achat", "GOODS_RECEIPT"),
            ("Solde initial", "OPENING_BALANCE"),
            ("Charge facon", "LABOR_CHARGE"),
        ):
            self.combo_type.addItem(label, operation_type)
        self.inp_review_message = QLineEdit()
        self.inp_review_message.setPlaceholderText("Note de revue")
        self.chk_section = QCheckBox("Appliquer a toute la section de cette feuille")
        self.chk_accept_difference = QCheckBox("Ecart Montant verifie et accepte")
        self.btn_include_sheet = QPushButton("Inclure cette feuille NEEDS_MAPPING")
        self.btn_include_sheet.clicked.connect(self.include_selected_sheet)
        self.btn_map = QPushButton("Enregistrer l'affectation de revue")
        self.btn_map.clicked.connect(self.save_mapping)
        mapping_form.addRow("Fournisseur existant :", self.combo_supplier)
        mapping_form.addRow("Ou nouveau fournisseur :", self.inp_new_supplier)
        mapping_form.addRow("Compte existant :", self.combo_account)
        mapping_form.addRow("Ou code compte :", self.inp_account_code)
        mapping_form.addRow("Type propose :", self.combo_type)
        mapping_form.addRow("Message :", self.inp_review_message)
        mapping_form.addRow("", self.chk_section)
        mapping_form.addRow("", self.chk_accept_difference)
        mapping_form.addRow("", self.btn_include_sheet)
        mapping_form.addRow("", self.btn_map)
        detail_layout.addWidget(mapping, stretch=1)
        layout.addLayout(detail_layout)

        close_layout = QHBoxLayout()
        close_layout.addStretch()
        close = QPushButton("Fermer")
        close.clicked.connect(self.accept)
        close_layout.addWidget(close)
        layout.addLayout(close_layout)

    @staticmethod
    def _operator_id():
        return active_user_id.get()

    def choose_file(self):
        path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Choisir le classeur historique",
            "",
            "Excel 97-2003 (*.xls)",
        )
        if path:
            self.inp_path.setText(path)
            self.manually_included_sheets.clear()

    def stage_selected_file(self):
        path = self.inp_path.text().strip()
        if not path:
            QMessageBox.warning(self, "Fichier requis", "Selectionnez un fichier .xls.")
            return
        user_id = self._operator_id()
        if not user_id:
            QMessageBox.critical(self, "Autorisation", "Une session utilisateur est requise.")
            return
        options = {}
        if self.manually_included_sheets:
            options["manually_included_sheets"] = sorted(self.manually_included_sheets)
        success, message, batch_id = self.manager.legacy_supplier_imports.stage_workbook_path(
            path, user_id, **options
        )
        if not success and batch_id:
            answer = QMessageBox.question(
                self,
                "Fichier deja analyse",
                f"{message}\nReconstruire le preview existant ?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if answer == QMessageBox.Yes:
                success, message, batch_id = self.manager.legacy_supplier_imports.stage_workbook_path(
                    path, user_id, confirm_duplicate=True, **options
                )
        if not success:
            QMessageBox.critical(self, "Echec import", message)
            return
        self.batch_id = batch_id
        self.load_preview()
        QMessageBox.information(self, "Staging", message)

    @staticmethod
    def _decode_json(value):
        if isinstance(value, dict):
            return value
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    def load_preview(self):
        if not self.batch_id:
            return
        user_id = self._operator_id()
        if not user_id:
            return
        batch, rows = self.manager.legacy_supplier_imports.get_batch_preview(self.batch_id, user_id)
        if not batch:
            return
        self.lbl_batch.setText(
            f"Batch {self.batch_id} - {batch.get('status', '')} - erreurs: {batch.get('error_rows', 0)}"
        )
        self.table.setRowCount(0)
        for row_data in rows:
            normalized = self._decode_json(row_data.get("normalized_values_json"))
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                row_data.get("sheet_name", ""),
                "{}{}".format(
                    row_data.get("section_hint", ""),
                    f" [C{row_data.get('segment_start_column')}]"
                    if row_data.get("segment_start_column") else "",
                ),
                str(row_data.get("row_number", "")),
                str(normalized.get("operation_date") or ""),
                str(normalized.get("raw_weight") or ""),
                str(normalized.get("labor_price_per_gram") or ""),
                str(normalized.get("money_amount") or ""),
                row_data.get("validation_status", ""),
                row_data.get("validation_message", ""),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, row_data)
                self.table.setItem(row, column, item)

    def select_row(self, row: int, _column: int):
        item = self.table.item(row, 0)
        self.selected_row = item.data(Qt.UserRole) if item else None
        if not self.selected_row:
            return
        payload = {
            "raw": self._decode_json(self.selected_row.get("raw_values_json")),
            "normalized": self._decode_json(self.selected_row.get("normalized_values_json")),
            "message": self.selected_row.get("validation_message"),
        }
        self.txt_values.setPlainText(json.dumps(payload, ensure_ascii=False, indent=2))

    def include_selected_sheet(self):
        if not self.selected_row:
            QMessageBox.warning(self, "Feuille requise", "Selectionnez une feuille a inclure.")
            return
        if self.selected_row.get("sheet_classification") != "NEEDS_MAPPING":
            QMessageBox.warning(
                self, "Inclusion inutile", "Seules les feuilles NEEDS_MAPPING exigent cette action."
            )
            return
        user_id = self._operator_id()
        path = self.inp_path.text().strip()
        if not user_id or not path or not self.batch_id:
            QMessageBox.critical(self, "Staging", "Analysez d'abord le fichier avec une session active.")
            return
        sheet_name = self.selected_row.get("sheet_name")
        answer = QMessageBox.question(
            self,
            "Inclure feuille",
            "Inclure cette feuille reconstruit le preview et remplace les affectations en attente. Continuer ?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.manually_included_sheets.add(sheet_name)
        success, message, batch_id = self.manager.legacy_supplier_imports.stage_workbook_path(
            path,
            user_id,
            confirm_duplicate=True,
            manually_included_sheets=sorted(self.manually_included_sheets),
        )
        if not success:
            self.manually_included_sheets.discard(sheet_name)
            QMessageBox.critical(self, "Inclusion impossible", message)
            return
        self.batch_id = batch_id
        self.load_preview()
        QMessageBox.information(self, "Inclusion", "Feuille incluse pour revue; aucune operation publiee.")

    def _load_suppliers(self):
        self.combo_supplier.clear()
        self.combo_supplier.addItem("-- nouveau / non affecte --", None)
        for supplier in self.manager.suppliers.get_all_suppliers():
            self.combo_supplier.addItem(supplier.get("name", ""), supplier.get("id"))
        self._load_accounts()

    def _load_accounts(self):
        self.combo_account.clear()
        self.combo_account.addItem("-- nouveau / non affecte --", None)
        supplier_id = self.combo_supplier.currentData()
        if not supplier_id:
            return
        summary = self.manager.supplier_operations.get_supplier_account_summary(supplier_id)
        for account in summary.get("accounts") or []:
            account_id = account.get("supplier_account_id")
            if account_id and account.get("is_active", True):
                self.combo_account.addItem(account.get("account_code") or "DEFAULT", account_id)

    def save_mapping(self):
        if not self.selected_row:
            QMessageBox.warning(self, "Ligne requise", "Selectionnez une ligne a affecter.")
            return
        user_id = self._operator_id()
        if not user_id:
            QMessageBox.critical(self, "Autorisation", "Une session utilisateur est requise.")
            return
        success, message = self.manager.legacy_supplier_imports.update_row_mapping(
            self.selected_row["id"],
            user_id,
            supplier_id=self.combo_supplier.currentData(),
            supplier_account_id=self.combo_account.currentData(),
            proposed_supplier_name=self.inp_new_supplier.text(),
            proposed_account_code=self.inp_account_code.text(),
            proposed_operation_type=self.combo_type.currentData(),
            validation_message=self.inp_review_message.text(),
            apply_to_section=self.chk_section.isChecked(),
            accept_calculation_warning=self.chk_accept_difference.isChecked(),
        )
        if not success:
            QMessageBox.critical(self, "Affectation impossible", message)
            return
        self.load_preview()
        QMessageBox.information(self, "Affectation", message)
