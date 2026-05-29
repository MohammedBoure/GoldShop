# ui/widgets/partners/suppliers_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QCheckBox,
    QMessageBox, QComboBox, QDoubleSpinBox, QTextEdit, QLabel, QAbstractItemView,
    QRadioButton, QButtonGroup, QDialog, QDialogButtonBox, QDateEdit, QFrame,
    QSizePolicy, QScrollArea
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime
import logging

from database.system_logger import active_user_id
from ui.deferred_loading import defer_initial_load
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.partners.supplier_touch_helpers import wrap_supplier_numpad

# =============================================================================
# 5. Vue principale des Fournisseurs
# =============================================================================
class SuppliersView(QWidget):
    GOLD_REFERENCE_PURITY = 750.0

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self._metal_purity_by_id = {}
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()

        summary_card = QFrame()
        summary_card.setObjectName("supplierDebtGoldSummary")
        summary_card.setStyleSheet(
            "QFrame#supplierDebtGoldSummary {"
            " background-color: #fff8e1; border: 1px solid #e6c85e;"
            " border-radius: 8px; }"
        )
        summary_layout = QHBoxLayout(summary_card)
        summary_layout.setContentsMargins(16, 10, 16, 10)
        summary_title = QLabel("Dette totale Or fournisseurs (Equiv. 750‰)")
        summary_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #6d4c41;")
        self.lbl_total_gold_debt_750 = QLabel("0.000 g")
        self.lbl_total_gold_debt_750.setStyleSheet(
            "font-size: 22px; font-weight: bold; color: #d35400;"
        )
        summary_layout.addWidget(summary_title)
        summary_layout.addStretch()
        summary_layout.addWidget(self.lbl_total_gold_debt_750)
        table_layout.addWidget(summary_card)

        filter_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Rechercher (Nom, Tél)…")
        apply_touch_input_defaults(self.search_input)
        self.search_input.textChanged.connect(self.filter_table)

        self.radio_all          = QRadioButton("Tout")
        self.radio_debt_money   = QRadioButton("Dettes DA")
        self.radio_debt_gold    = QRadioButton("Dettes Or")
        self.radio_debt_silver  = QRadioButton("Dettes Argent 🥈")
        self.radio_all.setChecked(True)

        self.bg_filter = QButtonGroup()
        for rb in (self.radio_all, self.radio_debt_money, self.radio_debt_gold, self.radio_debt_silver):
            self.bg_filter.addButton(rb)
        self.bg_filter.buttonClicked.connect(self.filter_table)

        filter_layout.addWidget(self.search_input)
        for rb in (self.radio_all, self.radio_debt_money, self.radio_debt_gold, self.radio_debt_silver):
            filter_layout.addWidget(rb)
        filter_layout.addStretch()

        table_layout.addLayout(filter_layout)

        self.table = QTableWidget()
        columns = ["ID", "Nom", "Tél", "Titre (‰)", "Solde Or (g)", "Solde Argent (g)", "Solde DA", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(50)
        apply_touch_table_defaults(self.table)
        self.table.verticalHeader().setDefaultSectionSize(50)
        self.table.clicked.connect(self.on_table_click)

        table_layout.addWidget(self.table)

        form_container = QGroupBox("Fiche Fournisseur")
        form_container.setObjectName("supplierSidebarForm")
        form_container.setMinimumWidth(390)
        form_layout = QVBoxLayout(form_container)

        form = QFormLayout()
        self.inp_name    = QLineEdit()
        self.inp_phone   = QLineEdit()
        self.inp_address = QTextEdit()
        self.inp_address.setMaximumHeight(50)
        self.combo_metal = QComboBox()

        self.lbl_bal_gold   = QLabel("0.000 g")
        self.lbl_bal_silver = QLabel("0.000 g")
        self.lbl_bal_money  = QLabel("0.00 DA")
        self.lbl_purity     = QLabel("—")
        self.lbl_account_summary = QLabel("Aucun compte structure selectionne.")
        self.lbl_account_summary.setWordWrap(True)

        for lbl, col in (
            (self.lbl_bal_gold,   "#d35400"),
            (self.lbl_bal_silver, "#7f8c8d"),
            (self.lbl_bal_money,  "#2980b9"),
            (self.lbl_purity,     "#6c3483"),
        ):
            lbl.setStyleSheet(f"font-weight: bold; color: {col}; font-size: 14px;")

        self.spin_init_gold   = QDoubleSpinBox(); self.spin_init_gold.setRange(-1e6, 1e6);  self.spin_init_gold.setSuffix(" g")
        self.spin_init_silver = QDoubleSpinBox(); self.spin_init_silver.setRange(-1e6, 1e6); self.spin_init_silver.setSuffix(" g")
        self.spin_init_money  = QDoubleSpinBox(); self.spin_init_money.setRange(-1e9, 1e9);  self.spin_init_money.setSuffix(" DA")
        for input_widget in (
            self.inp_name,
            self.inp_phone,
            self.inp_address,
            self.combo_metal,
            self.spin_init_gold,
            self.spin_init_silver,
            self.spin_init_money,
        ):
            apply_touch_input_defaults(input_widget)

        form.addRow("Nom :",             self.inp_name)
        form.addRow("Tél :",             self.inp_phone)
        form.addRow("Adresse :",         self.inp_address)
        form.addRow("Métal de Base :",   self.combo_metal)
        form.addRow(QLabel("<hr>"))
        form.addRow("Titre :",           self.lbl_purity)
        form.addRow("Solde Or actuel :", self.lbl_bal_gold)
        form.addRow("Solde Arg. actuel:", self.lbl_bal_silver)
        form.addRow("Solde DA actuel :", self.lbl_bal_money)
        form.addRow("Comptes :",         self.lbl_account_summary)
        form.addRow(QLabel("<hr>"))
        form.addRow("Dette init. Or :",  wrap_supplier_numpad(self, self.spin_init_gold, "Dette initiale or"))
        form.addRow("Dette init. Arg.:", wrap_supplier_numpad(self, self.spin_init_silver, "Dette initiale argent"))
        form.addRow("Dette init. DA :",  wrap_supplier_numpad(self, self.spin_init_money, "Dette initiale DA"))

        form_layout.addLayout(form)

        actions_layout = QHBoxLayout()
        self.btn_trans = QPushButton(" Opération")
        self.btn_trans.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        self.btn_trans.setStyleSheet("background-color: #8e44ad; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_trans.clicked.connect(self.open_transaction_dialog)
        self.btn_trans.setProperty("permission_key", "supplier_payment_post")
        self.btn_trans.setEnabled(False)

        self.btn_history = QPushButton(" Historique")
        self.btn_history.setIcon(qta.icon("fa5s.history", color="white"))
        self.btn_history.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_history.clicked.connect(self.open_history_dialog)
        self.btn_history.setProperty("permission_key", "supplier_statement_view")
        self.btn_history.setEnabled(False)

        self.btn_statement = QPushButton(" Releve / Export")
        self.btn_statement.setStyleSheet("background-color: #2471a3; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_statement.clicked.connect(self.open_statement_dialog)
        self.btn_statement.setProperty("permission_key", "supplier_statement_view")
        self.btn_statement.setEnabled(False)

        self.btn_accounts = QPushButton(" Comptes LOCAL / IMPORT")
        self.btn_accounts.clicked.connect(self.open_accounts_dialog)
        self.btn_accounts.setProperty("permission_key", "supplier_operation_create")
        self.btn_accounts.setEnabled(False)

        self.btn_receipt = QPushButton(" Bon d'achat")
        self.btn_receipt.setStyleSheet("background-color: #16a085; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_receipt.clicked.connect(self.open_structured_receipt_dialog)
        self.btn_receipt.setProperty("permission_key", "supplier_operation_create")
        self.btn_receipt.setEnabled(False)

        self.btn_legacy_import = QPushButton(" Import ancien fichier (revue)")
        self.btn_legacy_import.setProperty("permission_key", "supplier_import_stage")
        self.btn_legacy_import.setProperty("permission_label", "Importer ancien registre fournisseurs")
        self.btn_legacy_import.clicked.connect(self.open_legacy_import_dialog)
        self.btn_debt_report = QPushButton(" Rapport global dettes / Export")
        self.btn_debt_report.clicked.connect(self.open_debt_report_dialog)
        self.btn_debt_report.setProperty("permission_key", "supplier_statement_view")

        actions_layout.addWidget(self.btn_trans)
        actions_layout.addWidget(self.btn_history)
        form_layout.addLayout(actions_layout)
        form_layout.addWidget(self.btn_statement)
        form_layout.addWidget(self.btn_accounts)
        form_layout.addWidget(self.btn_receipt)
        form_layout.addWidget(self.btn_debt_report)
        form_layout.addWidget(self.btn_legacy_import)
        form_layout.addSpacing(10)

        self.btn_save   = QPushButton("Enregistrer"); self.btn_save.clicked.connect(self.save_supplier)
        self.btn_clear  = QPushButton("Nouveau");     self.btn_clear.clicked.connect(self.clear_form)
        self.btn_delete = QPushButton("Supprimer");   self.btn_delete.clicked.connect(self.delete_supplier)
        self.btn_delete.setStyleSheet("color: #c0392b;")

        for btn in (
            self.btn_trans,
            self.btn_history,
            self.btn_statement,
            self.btn_accounts,
            self.btn_receipt,
            self.btn_legacy_import,
            self.btn_debt_report,
            self.btn_save,
            self.btn_clear,
            self.btn_delete,
        ):
            apply_touch_button_defaults(btn, primary=btn in (self.btn_save, self.btn_receipt))

        for btn in (self.btn_save, self.btn_clear, self.btn_delete):
            form_layout.addWidget(btn)
        form_layout.addStretch()

        self.supplier_form_scroll = QScrollArea()
        self.supplier_form_scroll.setObjectName("supplierSidebarScroll")
        self.supplier_form_scroll.setWidgetResizable(True)
        self.supplier_form_scroll.setFrameShape(QFrame.NoFrame)
        self.supplier_form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.supplier_form_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.supplier_form_scroll.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.supplier_form_scroll.setFixedWidth(420)
        self.supplier_form_scroll.setWidget(form_container)

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(self.supplier_form_scroll)

        self.current_edit_id    = None
        self.current_supplier   = None
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.load_metal_types()
        self.load_data()

    def load_metal_types(self):
        self.combo_metal.clear()
        self._metal_purity_by_id = {}
        try:
            metals = self.manager.metal_types.get_all_metal_types()
            for m in metals:
                self._metal_purity_by_id[m['id']] = float(m.get('purity_value') or 750.0)
                self.combo_metal.addItem(f"{m['name']}  ({m['purity_value']}‰)", m['id'])
        except: pass

    def _supplier_purity(self, supplier):
        return float(self._metal_purity_by_id.get(supplier.get('base_metal_type_id'), 750.0))

    def _total_gold_debt_equivalent_750(self, suppliers):
        total_equivalent = 0.0
        for supplier in suppliers:
            gold_debt = float(supplier.get('live_gold') or 0.0)
            if gold_debt <= 0:
                continue
            purity = float(supplier.get('purity') or self._supplier_purity(supplier))
            total_equivalent += gold_debt * purity / self.GOLD_REFERENCE_PURITY
        return total_equivalent

    def load_data(self):
        self.table.setRowCount(0)
        suppliers = self.manager.suppliers.get_suppliers_with_current_balances()

        for row, sup in enumerate(suppliers):
            self.table.insertRow(row)

            total_money = float(sup.get('live_money') or 0.0)
            total_gold = float(sup.get('live_gold') or 0.0)
            total_silver = float(sup.get('live_silver') or 0.0)
            purity = self._supplier_purity(sup)
            sup['purity'] = purity

            self.table.setItem(row, 0, QTableWidgetItem(str(sup['id'])))

            name_item = QTableWidgetItem(sup['name'])
            name_item.setData(Qt.UserRole, sup)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(row, 2, QTableWidgetItem(sup.get('phone', '')))

            purity_item = QTableWidgetItem(f"{purity:.0f}‰")
            purity_item.setTextAlignment(Qt.AlignCenter)
            purity_item.setForeground(QColor("#6c3483"))
            self.table.setItem(row, 3, purity_item)

            item_gold = QTableWidgetItem(f"{total_gold:.3f}")
            item_gold.setForeground(QColor("#d35400") if total_gold > 0 else QColor("black"))
            self.table.setItem(row, 4, item_gold)

            item_silver = QTableWidgetItem(f"{total_silver:.3f}")
            item_silver.setForeground(QColor("#7f8c8d") if total_silver > 0 else QColor("black"))
            self.table.setItem(row, 5, item_silver)

            item_money = QTableWidgetItem(f"{total_money:,.2f}")
            item_money.setForeground(QColor("#2980b9") if total_money > 0 else QColor("black"))
            self.table.setItem(row, 6, item_money)

            cell_widget = QWidget()
            lay_btns = QHBoxLayout(cell_widget)
            lay_btns.setContentsMargins(0, 0, 0, 0)
            lay_btns.setAlignment(Qt.AlignCenter)

            btn_edit = QPushButton()
            btn_edit.setIcon(qta.icon("fa5s.edit", color="#546e7a"))
            btn_edit.setFixedSize(48, 48)
            apply_touch_button_defaults(btn_edit)
            btn_edit.setToolTip("Modifier les informations")
            btn_edit.clicked.connect(lambda _, r=row: self.select_supplier_for_edit(r))

            lay_btns.addWidget(btn_edit)
            self.table.setCellWidget(row, 7, cell_widget)

        total_gold_debt_750 = self._total_gold_debt_equivalent_750(suppliers)
        self.lbl_total_gold_debt_750.setText(f"{total_gold_debt_750:,.3f} g")
        self.filter_table()

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 1).data(Qt.UserRole)
        if not data: return

        self.current_edit_id = data['id']
        self.current_supplier = data

        self.inp_name.setText(data['name'])
        self.inp_phone.setText(data.get('phone', ''))
        self.inp_address.setPlainText(data.get('address', ''))

        idx = self.combo_metal.findData(data.get('base_metal_type_id'))
        if idx >= 0: self.combo_metal.setCurrentIndex(idx)

        purity = float(data.get('purity') or self._supplier_purity(data))
        self.lbl_purity.setText(f"{purity:.0f}‰")
        self.lbl_bal_gold.setText(f"{data.get('live_gold', 0):.3f} g")
        self.lbl_bal_silver.setText(f"{data.get('live_silver', 0):.3f} g")
        self.lbl_bal_money.setText(f"{data.get('live_money', 0):,.2f} DA")
        self.refresh_account_summary()

        self.spin_init_gold.setValue(float(data.get('initial_balance_gold', 0)))
        self.spin_init_silver.setValue(float(data.get('initial_balance_silver', 0)))
        self.spin_init_money.setValue(float(data.get('initial_balance_money', 0)))

        self.btn_trans.setEnabled(True)
        self.btn_history.setEnabled(True)
        self.btn_statement.setEnabled(True)
        self.btn_accounts.setEnabled(True)
        self.btn_receipt.setEnabled(True)
        self.btn_save.setText("Modifier")

    def select_supplier_for_edit(self, row: int):
        self.table.selectRow(row)
        self.table.setCurrentCell(row, 1)
        self.on_table_click()

    def clear_form(self):
        self.current_edit_id = None
        self.current_supplier = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.lbl_purity.setText("—")
        self.lbl_bal_gold.setText("0.000 g")
        self.lbl_bal_silver.setText("0.000 g")
        self.lbl_bal_money.setText("0.00 DA")
        self.lbl_account_summary.setText("Aucun compte structure selectionne.")
        self.spin_init_gold.setValue(0)
        self.spin_init_silver.setValue(0)
        self.spin_init_money.setValue(0)
        self.btn_trans.setEnabled(False)
        self.btn_history.setEnabled(False)
        self.btn_statement.setEnabled(False)
        self.btn_accounts.setEnabled(False)
        self.btn_receipt.setEnabled(False)
        self.btn_save.setText("Enregistrer")

    def refresh_account_summary(self):
        if not self.current_edit_id:
            return
        summary = self.manager.supplier_operations.get_supplier_account_summary(self.current_edit_id)
        accounts = list(summary.get("accounts") or [])
        account_parts = []
        for account in accounts:
            if not account.get("supplier_account_id"):
                continue
            state = "" if account.get("is_active", True) else " [inactif]"
            account_parts.append(
                f"{account.get('account_code')}: "
                f"{float(account.get('gold_balance_grams') or 0):.3f}g / "
                f"{float(account.get('money_balance_dzd') or 0):,.2f} DA{state}"
            )
        totals = summary.get("totals") or {}
        total_text = (
            f"TOTAL: {float(totals.get('gold_balance_grams') or 0):.3f}g / "
            f"{float(totals.get('money_balance_dzd') or 0):,.2f} DA"
        )
        self.lbl_account_summary.setText("\n".join(account_parts + [total_text]))

    def open_accounts_dialog(self):
        if not self.current_edit_id:
            return
        from .supplier_ledger_dialogs import SupplierAccountsDialog

        dlg = SupplierAccountsDialog(
            self.manager,
            self.current_edit_id,
            self.inp_name.text(),
            self.manager.metal_types.get_all_metal_types(),
            self,
        )
        dlg.exec()
        self.refresh_account_summary()

    def open_structured_receipt_dialog(self):
        if not self.current_edit_id:
            return
        summary = self.manager.supplier_operations.get_supplier_account_summary(self.current_edit_id)
        accounts = [
            account for account in summary.get("accounts") or []
            if account.get("supplier_account_id") and account.get("is_active", True)
        ]
        if not accounts:
            QMessageBox.warning(
                self,
                "Compte requis",
                "Creez un compte LOCAL ou IMPORT actif avant de saisir un bon d'achat.",
            )
            return
        currencies = [
            currency for currency in self.manager.currencies.get_all_currencies()
            if str(currency.get("code") or "").upper() in {"OR", "ARG", "OC"}
        ]
        locations = self.manager.treasury.get_all_locations(only_active=True)
        from .supplier_ledger_dialogs import SupplierReceiptDialog

        dlg = SupplierReceiptDialog(self.inp_name.text(), accounts, locations, currencies, self)
        if not dlg.exec():
            return
        user_id = active_user_id.get()
        if not user_id:
            QMessageBox.critical(
                self, "Erreur", "Une session utilisateur authentifiee est requise pour cette operation."
            )
            return
        data = dlg.get_data()
        success, message, _operation_id = self.manager.supplier_operations.post_structured_receipt(
            self.current_edit_id,
            data["supplier_account_id"],
            data["lines"],
            data["location_id"],
            data["currency_id"],
            user_id,
            data["description"],
            data["operation_date"],
        )
        if not success:
            QMessageBox.critical(self, "Erreur", f"Echec du bon d'achat : {message}")
            return
        self.load_data()
        self.refresh_account_summary()
        review_text = " Une revue est signalee." if data.get("requires_review") else ""
        QMessageBox.information(self, "Succes", f"Bon d'achat enregistre.{review_text}")

    def open_legacy_import_dialog(self):
        from .supplier_import_dialog import SupplierLegacyImportDialog

        dialog = SupplierLegacyImportDialog(self.manager, self)
        dialog.exec()

    def open_statement_dialog(self):
        if not self.current_edit_id:
            return
        from .supplier_statement_dialog import SupplierStatementDialog

        dialog = SupplierStatementDialog(
            self.manager, self.current_edit_id, self.inp_name.text(), self
        )
        dialog.exec()

    def open_debt_report_dialog(self):
        from .supplier_statement_dialog import SupplierDebtSummaryDialog

        SupplierDebtSummaryDialog(self.manager, self).exec()

    def open_transaction_dialog(self):
        if not self.current_edit_id: return

        supplier_name = self.inp_name.text()
        purity = self._supplier_purity(self.current_supplier or {})
        balances = self.manager.suppliers.get_supplier_current_balances(self.current_edit_id)

        from .supplier_dialogs import SupplierTransactionDialog

        dlg = SupplierTransactionDialog(
            supplier_name=supplier_name,
            supplier_purity=purity,
            balances=balances,
            manager=self.manager,
            parent=self,
        )

        if not dlg.exec(): return

        data = dlg.get_final_data()
        operator_id = active_user_id.get()
        if not operator_id:
            QMessageBox.critical(
                self,
                "Erreur",
                "Une session utilisateur authentifiee est requise pour cette operation.",
            )
            return
        success, msg = self.manager.supplier_operations.process_atomic_settlement(
            self.current_edit_id, data, operator_id
        )

        if success:
            self.load_data()
            QMessageBox.information(self, "Succès", "✅ Opération enregistrée avec succès.")
        else:
            QMessageBox.critical(self, "Erreur", f"❌ Échec : {msg}")

    def open_history_dialog(self):
        if not self.current_edit_id: return

        from .supplier_dialogs import SupplierHistoryDialog

        dlg = SupplierHistoryDialog(self.current_edit_id, self.inp_name.text(), self.manager, self)
        dlg.exec()
        self.load_data()

    def filter_table(self):
        text = self.search_input.text().lower()
        mode = "all"
        if self.radio_debt_money.isChecked(): mode = "money"
        elif self.radio_debt_gold.isChecked(): mode = "gold"
        elif self.radio_debt_silver.isChecked(): mode = "silver"

        for row in range(self.table.rowCount()):
            data_item = self.table.item(row, 1)
            if not data_item: continue
            data = data_item.data(Qt.UserRole) or {}
            match_text = (
                text in data.get('name', '').lower()
                or text in str(data.get('phone', '')).lower()
            )
            match_mode = True

            if mode == "money" and data.get('live_money', 0) <= 0: match_mode = False
            if mode == "gold" and data.get('live_gold', 0) <= 0: match_mode = False
            if mode == "silver" and data.get('live_silver', 0) <= 0: match_mode = False

            self.table.setRowHidden(row, not (match_text and match_mode))

    def save_supplier(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
            return

        metal_id = self.combo_metal.currentData()

        if self.current_edit_id:
            stored = getattr(self, "current_supplier", None)
            requested_opening = (
                float(self.spin_init_gold.value()),
                float(self.spin_init_money.value()),
                float(self.spin_init_silver.value()),
            )
            stored_opening = (
                float(stored.get("initial_balance_gold") or 0),
                float(stored.get("initial_balance_money") or 0),
                float(stored.get("initial_balance_silver") or 0),
            ) if stored else requested_opening
            if stored and requested_opening != stored_opening:
                QMessageBox.warning(
                    self,
                    "Soldes historiques proteges",
                    "Les soldes initiaux existants ne sont pas modifies depuis la fiche. "
                    "Utilisez un document fournisseur audite pour toute correction.",
                )
            success = self.manager.suppliers.update_supplier(
                sid=self.current_edit_id,
                name=name,
                phone=self.inp_phone.text(),
                address=self.inp_address.toPlainText(),
                base_metal_id=metal_id,
                bal_gold=self.spin_init_gold.value(),
                bal_money=self.spin_init_money.value(),
                bal_silver=self.spin_init_silver.value(),
            )
        else:
            success = bool(self.manager.suppliers.add_supplier(
                name=name,
                phone=self.inp_phone.text(),
                address=self.inp_address.toPlainText(),
                base_metal_id=metal_id,
                bal_gold=self.spin_init_gold.value(),
                bal_money=self.spin_init_money.value(),
                bal_silver=self.spin_init_silver.value(),
            ))

        if not success:
            QMessageBox.critical(self, "Erreur", "Impossible d'enregistrer le fournisseur.")
            return

        self.load_data()
        self.clear_form()

    def delete_supplier(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(
            self, "Confirmation", "Êtes-vous sûr de vouloir supprimer ce fournisseur ?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            if self.manager.suppliers.delete_supplier(self.current_edit_id):
                self.load_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer.")
