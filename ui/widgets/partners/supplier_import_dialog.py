"""Administrative preview and mapping dialog for legacy supplier staging."""

from __future__ import annotations

import json

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database.system_logger import active_user_id
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.widgets.partners.supplier_touch_helpers import (
    friendly_import_status,
    wrap_supplier_numpad,
)


class SupplierLegacyImportDialog(QDialog):
    """Stage, reconcile, publish, and export legacy supplier review results."""

    WIZARD_STAGES = [
        (
            "1. Choisir le fichier",
            "Selectionnez le classeur Excel historique. Aucune donnee n'est ecrite avant l'analyse.",
        ),
        (
            "2. Analyser",
            "L'analyse lit le fichier, calcule le checksum et construit un preview de revue.",
        ),
        (
            "3. Portee",
            "Verifiez les feuilles detectees et les lignes retenues ou hors scope.",
        ),
        (
            "4. Mapping",
            "Associez les lignes a un fournisseur, un compte, un metal et un type d'operation.",
        ),
        (
            "5. Erreurs a revoir",
            "Corrigez les lignes NEEDS_REVIEW/NEEDS_MAPPING avant toute publication.",
        ),
        (
            "6. Reconciliation",
            "Calculez le rapport de reconciliation pour voir les soldes et ecarts.",
        ),
        (
            "7. Publication",
            "Publiez uniquement un batch rapproche, sans lignes en revue.",
        ),
        (
            "8. Export rapport",
            "Exportez le rapport XLSX de reconciliation pour archive et controle.",
        ),
    ]

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.batch_id = None
        self.selected_row = None
        self.current_stage = 0
        self.preview_status_counts = {}
        self.manually_included_sheets = set()
        self.metals = []
        self.reconciliation_report = None
        self.vkb = None
        self.setWindowTitle("Import ancien registre fournisseurs - revue et publication rapprochee")
        self.resize(1280, 760)
        self._build_ui()
        self._load_suppliers()

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def _build_ui(self):
        root_layout = QVBoxLayout(self)

        self.lbl_step = QLabel()
        self.lbl_step.setStyleSheet("font-size: 20px; font-weight: 900; color: #2c3e50;")
        self.lbl_step_help = QLabel()
        self.lbl_step_help.setWordWrap(True)
        self.lbl_step_help.setStyleSheet(
            "background-color: #eef7ff; border: 1px solid #b8d7f3; "
            "border-radius: 8px; padding: 10px; color: #1f4e79; font-weight: bold;"
        )
        root_layout.addWidget(self.lbl_step)
        root_layout.addWidget(self.lbl_step_help)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(12)
        scroll.setWidget(content)
        root_layout.addWidget(scroll, stretch=1)

        self.source_panel = QGroupBox("Fichier et analyse")
        source_panel_layout = QVBoxLayout(self.source_panel)
        source = QHBoxLayout()
        self.inp_path = QLineEdit()
        self.inp_path.setReadOnly(True)
        self.btn_choose = QPushButton("Choisir fichier .xls")
        self.btn_choose.clicked.connect(self.choose_file)
        self.btn_stage = QPushButton("Analyser et mettre en attente")
        self.btn_stage.setProperty("permission_key", "supplier_import_stage")
        self.btn_stage.clicked.connect(self.stage_selected_file)
        self.lbl_batch = QLabel("Aucun batch")
        apply_touch_input_defaults(self.inp_path)
        for button in (self.btn_choose, self.btn_stage):
            apply_touch_button_defaults(button, primary=button is self.btn_stage)
        source.addWidget(self.inp_path, stretch=1)
        source.addWidget(self.btn_choose)
        source.addWidget(self.btn_stage)
        source.addWidget(self.lbl_batch)
        source_panel_layout.addLayout(source)
        layout.addWidget(self.source_panel)

        self.lbl_notice = QLabel(
            "Aucune operation n'est creee avant l'action Publier, apres reconciliation confirmee."
        )
        self.lbl_notice.setStyleSheet("color: #8e44ad; font-weight: bold;")
        layout.addWidget(self.lbl_notice)

        self.preview_panel = QGroupBox("Portee, preview et lignes a revoir")
        preview_layout = QVBoxLayout(self.preview_panel)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["Feuille", "Section", "Ligne", "Date", "Poids", "Afacon", "Montant", "Etat", "Message"]
        )
        apply_touch_table_defaults(self.table)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.cellClicked.connect(self.select_row)
        preview_layout.addWidget(self.table)
        layout.addWidget(self.preview_panel, stretch=1)

        self.mapping_panel = QGroupBox("Mapping et revue")
        detail_layout = QHBoxLayout(self.mapping_panel)
        self.txt_values = QPlainTextEdit()
        self.txt_values.setReadOnly(True)
        self.txt_values.setPlaceholderText("Valeurs normalisees et originales de la ligne selectionnee")
        apply_touch_input_defaults(self.txt_values)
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
        self.combo_reference_metal = QComboBox()
        self.spin_reference_purity = QDoubleSpinBox()
        self.spin_reference_purity.setRange(0.01, 999.99)
        self.spin_reference_purity.setDecimals(2)
        self.spin_reference_purity.setSuffix(" /1000")
        self.combo_type = QComboBox()
        for label, operation_type in (
            ("Reception / achat", "GOODS_RECEIPT"),
            ("Solde initial", "OPENING_BALANCE"),
            ("Charge facon", "LABOR_CHARGE"),
            ("Paiement especes historique", "CASH_PAYMENT"),
            ("Paiement metal historique", "METAL_PAYMENT"),
            ("Fixing metal historique", "METAL_FIXING_PAYMENT"),
            ("Retour fournisseur historique", "RETURN_TO_SUPPLIER"),
        ):
            self.combo_type.addItem(label, operation_type)
        self.inp_review_message = QLineEdit()
        self.inp_review_message.setPlaceholderText("Note de revue")
        self.chk_section = QCheckBox("Appliquer a toute la section de cette feuille")
        self.chk_accept_difference = QCheckBox("Ecart Montant verifie et accepte")
        self.btn_include_sheet = QPushButton("Inclure cette feuille NEEDS_MAPPING")
        self.btn_include_sheet.setProperty("permission_key", "supplier_import_stage")
        self.btn_include_sheet.clicked.connect(self.include_selected_sheet)
        self.btn_map = QPushButton("Enregistrer l'affectation de revue")
        self.btn_map.setProperty("permission_key", "supplier_import_stage")
        self.btn_map.clicked.connect(self.save_mapping)
        for input_widget in (
            self.combo_supplier,
            self.inp_new_supplier,
            self.combo_account,
            self.inp_account_code,
            self.combo_reference_metal,
            self.spin_reference_purity,
            self.combo_type,
            self.inp_review_message,
        ):
            apply_touch_input_defaults(input_widget)
        for button in (self.btn_include_sheet, self.btn_map):
            apply_touch_button_defaults(button, primary=button is self.btn_map)
        mapping_form.addRow("Fournisseur existant :", self.combo_supplier)
        mapping_form.addRow("Ou nouveau fournisseur :", self.inp_new_supplier)
        mapping_form.addRow("Compte existant :", self.combo_account)
        mapping_form.addRow("Ou code compte :", self.inp_account_code)
        mapping_form.addRow("Metal reference :", self.combo_reference_metal)
        mapping_form.addRow("Titre reference :", wrap_supplier_numpad(self, self.spin_reference_purity, "Titre reference"))
        mapping_form.addRow("Type propose :", self.combo_type)
        mapping_form.addRow("Message :", self.inp_review_message)
        mapping_form.addRow("", self.chk_section)
        mapping_form.addRow("", self.chk_accept_difference)
        mapping_form.addRow("", self.btn_include_sheet)
        mapping_form.addRow("", self.btn_map)
        detail_layout.addWidget(mapping, stretch=1)
        layout.addWidget(self.mapping_panel)

        self.publication_panel = QGroupBox("Reconciliation, publication et export")
        publication_form = QFormLayout(self.publication_panel)
        self.combo_publication_mode = QComboBox()
        self.combo_publication_mode.addItem("Mouvements historiques detailles", "HISTORICAL_ROWS")
        self.combo_publication_mode.addItem("Solde d'ouverture a date de coupure", "OPENING_BALANCE")
        self.date_cutoff = QDateEdit(QDate.currentDate())
        self.date_cutoff.setCalendarPopup(True)
        self.chk_override = QCheckBox("Autoriser ecart hors tolerance (permission speciale)")
        self.chk_override.setProperty("permission_key", "supplier_reconciliation_override")
        self.inp_override_reason = QLineEdit()
        self.inp_override_reason.setPlaceholderText("Motif obligatoire en cas d'override")
        self.txt_reconciliation = QPlainTextEdit()
        self.txt_reconciliation.setReadOnly(True)
        self.txt_reconciliation.setMaximumHeight(135)
        publish_actions = QHBoxLayout()
        self.btn_reconcile = QPushButton("Calculer la reconciliation")
        self.btn_reconcile.setProperty("permission_key", "supplier_import_publish")
        self.btn_reconcile.clicked.connect(self.preview_reconciliation)
        self.btn_publish = QPushButton("Publier le batch rapproche")
        self.btn_publish.setProperty("permission_key", "supplier_import_publish")
        self.btn_publish.clicked.connect(self.publish_batch)
        self.btn_export_report = QPushButton("Exporter rapport XLSX")
        self.btn_export_report.setProperty("permission_key", "supplier_statement_export")
        self.btn_export_report.setEnabled(False)
        self.btn_export_report.clicked.connect(self.export_reconciliation_report)
        for input_widget in (
            self.combo_publication_mode,
            self.date_cutoff,
            self.inp_override_reason,
            self.txt_reconciliation,
        ):
            apply_touch_input_defaults(input_widget)
        for button in (self.btn_reconcile, self.btn_publish, self.btn_export_report):
            apply_touch_button_defaults(button, primary=button is self.btn_reconcile)
        publish_actions.addWidget(self.btn_reconcile)
        publish_actions.addWidget(self.btn_publish)
        publish_actions.addWidget(self.btn_export_report)
        publication_form.addRow("Mode :", self.combo_publication_mode)
        publication_form.addRow("Date de coupure :", self.date_cutoff)
        publication_form.addRow("", self.chk_override)
        publication_form.addRow("Motif override :", self.inp_override_reason)
        publication_form.addRow("Rapport :", self.txt_reconciliation)
        publication_form.addRow("", publish_actions)
        layout.addWidget(self.publication_panel)

        close_layout = QHBoxLayout()
        self.btn_back = QPushButton("Retour")
        self.btn_back.clicked.connect(self.previous_stage)
        self.btn_next = QPushButton("Suivant")
        self.btn_next.clicked.connect(self.next_stage)
        for button in (self.btn_back, self.btn_next):
            apply_touch_button_defaults(button, primary=button is self.btn_next)
        close_layout.addWidget(self.btn_back)
        close_layout.addWidget(self.btn_next)
        close_layout.addStretch()
        keyboard = QPushButton("Clavier")
        keyboard.clicked.connect(self.show_virtual_keyboard)
        apply_touch_button_defaults(keyboard)
        close_layout.addWidget(keyboard)
        close = QPushButton("Fermer")
        close.clicked.connect(self.accept)
        apply_touch_button_defaults(close)
        close_layout.addWidget(close)
        root_layout.addLayout(close_layout)
        self._set_stage(0)

    def _stage_help(self, index: int) -> str:
        title, base = self.WIZARD_STAGES[index]
        status_bits = []
        if self.batch_id:
            status_bits.append(f"Batch courant: {self.batch_id}.")
        if self.preview_status_counts:
            status_bits.append(
                "Etat preview: "
                + ", ".join(
                    f"{status}={count}"
                    for status, count in sorted(self.preview_status_counts.items())
                    if count
                )
                + "."
            )
        if index == 4 and not self._has_unresolved_preview():
            status_bits.append("Aucune ligne bloquante visible; vous pouvez passer a la reconciliation.")
        if index == 6:
            status_bits.append("Une publication cree des soldes fournisseurs et demande confirmation.")
        return "\n".join([base, *status_bits])

    def _set_stage(self, index: int):
        self.current_stage = max(0, min(index, len(self.WIZARD_STAGES) - 1))
        title, _base = self.WIZARD_STAGES[self.current_stage]
        self.lbl_step.setText(title)
        self.lbl_step_help.setText(self._stage_help(self.current_stage))
        self.btn_back.setEnabled(self.current_stage > 0)
        self.btn_next.setEnabled(self.current_stage < len(self.WIZARD_STAGES) - 1)
        self.source_panel.setVisible(self.current_stage <= 1)
        self.preview_panel.setVisible(self.current_stage in {2, 3, 4})
        self.mapping_panel.setVisible(self.current_stage in {3, 4})
        self.publication_panel.setVisible(self.current_stage >= 5)

    def next_stage(self):
        self._set_stage(self.current_stage + 1)

    def previous_stage(self):
        self._set_stage(self.current_stage - 1)

    def _preview_status_from_table(self):
        counts = {}
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 7)
            status = (item.text() if item else "").strip().upper()
            if status:
                counts[status] = counts.get(status, 0) + 1
        return counts

    def _has_unresolved_preview(self) -> bool:
        blocking = {"NEEDS_REVIEW", "NEEDS_MAPPING", "INVALID", "ERROR"}
        counts = self.preview_status_counts or self._preview_status_from_table()
        return any(counts.get(status, 0) > 0 for status in blocking)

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
            self._set_stage(1)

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
        self._set_stage(2)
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
        self.preview_status_counts = {}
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
                friendly_import_status(
                    row_data.get("validation_status", ""),
                    row_data.get("validation_message", ""),
                    row_data.get("sheet_classification", ""),
                ),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, row_data)
                self.table.setItem(row, column, item)
            status = (row_data.get("validation_status") or "").strip().upper()
            if status:
                self.preview_status_counts[status] = self.preview_status_counts.get(status, 0) + 1
        self._set_stage(self.current_stage)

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
        if self.current_stage < 3:
            self._set_stage(3)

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
        self._set_stage(4)
        QMessageBox.information(self, "Inclusion", "Feuille incluse pour revue; aucune operation publiee.")

    def _load_suppliers(self):
        self.metals = list(self.manager.metal_types.get_all_metal_types())
        self.combo_reference_metal.clear()
        for metal in self.metals:
            self.combo_reference_metal.addItem(
                f"{metal.get('name', '')} ({float(metal.get('purity_value') or 0):.2f})",
                metal.get("id"),
            )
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
                self.combo_account.addItem(account.get("account_code") or "DEFAULT", account)

    def _selected_account_mapping(self):
        account = self.combo_account.currentData() or {}
        metal_id = account.get("reference_metal_type_id") or self.combo_reference_metal.currentData()
        purity = account.get("reference_purity") or self.spin_reference_purity.value()
        return account.get("supplier_account_id"), metal_id, purity

    def save_mapping(self):
        if not self.selected_row:
            QMessageBox.warning(self, "Ligne requise", "Selectionnez une ligne a affecter.")
            return
        user_id = self._operator_id()
        if not user_id:
            QMessageBox.critical(self, "Autorisation", "Une session utilisateur est requise.")
            return
        account_id, reference_metal_id, reference_purity = self._selected_account_mapping()
        success, message = self.manager.legacy_supplier_imports.update_row_mapping(
            self.selected_row["id"],
            user_id,
            supplier_id=self.combo_supplier.currentData(),
            supplier_account_id=account_id,
            proposed_supplier_name=self.inp_new_supplier.text(),
            proposed_account_code=self.inp_account_code.text(),
            proposed_reference_metal_type_id=reference_metal_id,
            proposed_reference_purity=reference_purity,
            proposed_operation_type=self.combo_type.currentData(),
            validation_message=self.inp_review_message.text(),
            apply_to_section=self.chk_section.isChecked(),
            accept_calculation_warning=self.chk_accept_difference.isChecked(),
        )
        if not success:
            QMessageBox.critical(self, "Affectation impossible", message)
            return
        self.load_preview()
        self._set_stage(4 if self._has_unresolved_preview() else 5)
        QMessageBox.information(self, "Affectation", message)

    def _publication_request(self):
        mode = self.combo_publication_mode.currentData()
        cutoff_date = self.date_cutoff.date().toPython() if mode == "OPENING_BALANCE" else None
        return mode, cutoff_date

    def preview_reconciliation(self):
        if not self.batch_id:
            QMessageBox.warning(self, "Batch requis", "Analysez ou chargez un batch avant reconciliation.")
            return
        user_id = self._operator_id()
        if not user_id:
            QMessageBox.critical(self, "Autorisation", "Une session utilisateur est requise.")
            return
        mode, cutoff_date = self._publication_request()
        success, message, report = self.manager.legacy_supplier_publish.get_reconciliation_report(
            self.batch_id, user_id, mode, cutoff_date
        )
        if not success:
            QMessageBox.critical(self, "Reconciliation impossible", message)
            return
        self.reconciliation_report = report
        self.btn_export_report.setEnabled(True)
        self.txt_reconciliation.setPlainText(json.dumps(report, ensure_ascii=False, default=str, indent=2))
        self._set_stage(5)

    def publish_batch(self):
        if not self.batch_id:
            QMessageBox.warning(self, "Batch requis", "Analysez ou chargez un batch avant publication.")
            return
        user_id = self._operator_id()
        if not user_id:
            QMessageBox.critical(self, "Autorisation", "Une session utilisateur est requise.")
            return
        self.preview_status_counts = self._preview_status_from_table()
        if self.preview_status_counts and self._has_unresolved_preview():
            self._set_stage(4)
            QMessageBox.warning(
                self,
                "Publication bloquee",
                "Des lignes NEEDS_REVIEW, NEEDS_MAPPING ou INVALID restent visibles. "
                "Corrigez-les dans Mapping et Erreurs a revoir avant de publier.",
            )
            return
        if self.chk_override.isChecked() and not self.inp_override_reason.text().strip():
            QMessageBox.warning(
                self,
                "Motif override requis",
                "Expliquez pourquoi l'ecart doit etre accepte avant de continuer.",
            )
            self.inp_override_reason.setFocus()
            return
        if self.chk_override.isChecked():
            if (
                QMessageBox.question(
                    self,
                    "Confirmer override",
                    "Vous allez publier avec un override d'ecart. Verifiez la permission, le motif et le rapport.",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        if (
            QMessageBox.question(
                self,
                "Confirmer publication",
                "Publier ce batch apres reconciliation ? Cette action cree les soldes fournisseurs.",
                QMessageBox.Yes | QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        mode, cutoff_date = self._publication_request()
        override_reason = self.inp_override_reason.text() if self.chk_override.isChecked() else ""
        success, message, report = self.manager.legacy_supplier_publish.publish_batch(
            self.batch_id,
            user_id,
            mode,
            cutoff_date=cutoff_date,
            override_reason=override_reason,
        )
        if not success:
            QMessageBox.critical(self, "Publication impossible", message)
            return
        self.reconciliation_report = report
        self.btn_export_report.setEnabled(True)
        self.txt_reconciliation.setPlainText(json.dumps(report, ensure_ascii=False, default=str, indent=2))
        self.load_preview()
        self._set_stage(6)
        QMessageBox.information(self, "Publication", message)

    def export_reconciliation_report(self):
        if not self.reconciliation_report:
            QMessageBox.warning(self, "Rapport requis", "Calculez la reconciliation avant export.")
            return
        default_name = f"Supplier_Reconciliation_Batch_{self.batch_id or 'preview'}.xlsx"
        path, _selected = QFileDialog.getSaveFileName(
            self, "Exporter la reconciliation", default_name, "Excel Workbook (*.xlsx)"
        )
        if not path:
            return
        try:
            self.manager.supplier_statements.export_reconciliation_xlsx(
                self.reconciliation_report, path, user_id=self._operator_id()
            )
        except Exception as exc:
            QMessageBox.critical(self, "Export", f"Echec export XLSX: {exc}")
            return
        self._set_stage(7)
        QMessageBox.information(self, "Export", "Rapport de reconciliation exporte.")
