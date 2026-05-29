# ui/widgets/partners/suppliers_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QCheckBox,
    QMessageBox, QComboBox, QDoubleSpinBox, QTextEdit, QLabel, QAbstractItemView,
    QRadioButton, QButtonGroup, QDialog, QDialogButtonBox, QDateEdit, QFrame,
    QSizePolicy, QScrollArea, QTabWidget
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
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self.suppliers_page = QWidget()
        layout = QHBoxLayout(self.suppliers_page)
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

        self.btn_legacy_import = QPushButton(" Archive Excel (optionnel)")
        self.btn_legacy_import.setToolTip("Option d'archive historique; non requise pour la gestion quotidienne.")
        self.btn_legacy_import.setProperty("permission_key", "supplier_import_stage")
        self.btn_legacy_import.setProperty("permission_label", "Ouvrir archive Excel fournisseurs")
        self.btn_legacy_import.clicked.connect(self.open_legacy_import_dialog)
        self.btn_debt_report = QPushButton(" Rapport global crédits / Export")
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
        self.tabs.addTab(self.suppliers_page, "Fournisseurs")
        self.credit_page = self._create_credit_tab()
        self.tabs.addTab(self.credit_page, "Crédit fournisseur")
        self.tabs.currentChanged.connect(self._on_main_tab_changed)

        self.current_edit_id    = None
        self.current_supplier   = None
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.load_metal_types()
        self.load_data()
        if getattr(self, "tabs", None) is not None and self.tabs.currentWidget() is getattr(self, "credit_page", None):
            self.load_supplier_credit_rows()

    def _create_credit_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        filters = QHBoxLayout()
        self.combo_credit_supplier = QComboBox()
        self.combo_credit_supplier.addItem("Tous les fournisseurs", None)
        self.inp_credit_account = QLineEdit()
        self.inp_credit_account.setPlaceholderText("Compte")
        self.combo_credit_status = QComboBox()
        self.combo_credit_status.addItem("Tous les états", None)
        for status, label in (
            ("NEEDS_REVIEW", "Brouillon"),
            ("READY", "À vérifier"),
            ("PUBLISHED", "Publié"),
            ("INVALID", "À vérifier"),
        ):
            self.combo_credit_status.addItem(label, status)
        self.combo_credit_domain = QComboBox()
        self.combo_credit_domain.addItem("Tous les domaines", None)
        for domain in ("SUPPLIER", "MERCHANDISE", "SCRAP_GOLD", "TPE", "ASSET", "GENERAL", "UNKNOWN"):
            self.combo_credit_domain.addItem(domain, domain)
        self.date_credit_from = QDateEdit(QDate.currentDate().addMonths(-1))
        self.date_credit_to = QDateEdit(QDate.currentDate())
        self.date_credit_from.setCalendarPopup(True)
        self.date_credit_to.setCalendarPopup(True)
        for widget in (
            self.combo_credit_supplier,
            self.inp_credit_account,
            self.combo_credit_status,
            self.combo_credit_domain,
            self.date_credit_from,
            self.date_credit_to,
        ):
            apply_touch_input_defaults(widget)
        for widget in (
            self.combo_credit_supplier,
            self.combo_credit_status,
            self.combo_credit_domain,
            self.date_credit_from,
            self.date_credit_to,
        ):
            if hasattr(widget, "currentIndexChanged"):
                widget.currentIndexChanged.connect(self.load_supplier_credit_rows)
            if hasattr(widget, "dateChanged"):
                widget.dateChanged.connect(self.load_supplier_credit_rows)
        self.inp_credit_account.textChanged.connect(lambda *_args: self.load_supplier_credit_rows())
        filters.addWidget(self.combo_credit_supplier)
        filters.addWidget(self.inp_credit_account)
        filters.addWidget(self.combo_credit_status)
        filters.addWidget(self.combo_credit_domain)
        filters.addWidget(QLabel("Du"))
        filters.addWidget(self.date_credit_from)
        filters.addWidget(QLabel("au"))
        filters.addWidget(self.date_credit_to)
        layout.addLayout(filters)

        actions = QHBoxLayout()
        self.btn_credit_new = QPushButton("Nouveau Crédit fournisseur")
        self.btn_credit_edit = QPushButton("Modifier")
        self.btn_credit_ready = QPushButton("Marquer À vérifier")
        self.btn_credit_publish = QPushButton("Publier")
        self.btn_credit_view_supplier = QPushButton("Voir fournisseur")
        self.btn_credit_view_operation = QPushButton("Voir opération")
        self.btn_credit_refresh = QPushButton("Actualiser")
        self.btn_credit_new.setProperty("permission_key", "supplier_credit_create")
        self.btn_credit_edit.setProperty("permission_key", "supplier_credit_update")
        self.btn_credit_ready.setProperty("permission_key", "supplier_credit_update")
        self.btn_credit_publish.setProperty("permission_key", "supplier_credit_publish")
        for button, primary in (
            (self.btn_credit_new, True),
            (self.btn_credit_edit, False),
            (self.btn_credit_ready, False),
            (self.btn_credit_publish, True),
            (self.btn_credit_view_supplier, False),
            (self.btn_credit_view_operation, False),
            (self.btn_credit_refresh, False),
        ):
            apply_touch_button_defaults(button, primary=primary)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)

        self.lbl_credit_empty = QLabel("Aucun Crédit fournisseur. Utilisez Nouveau Crédit fournisseur pour commencer.")
        self.lbl_credit_empty.setStyleSheet(
            "background-color:#f8fbff;border:1px solid #d6e4f0;border-radius:6px;"
            "padding:10px;color:#34495e;font-weight:bold;"
        )
        layout.addWidget(self.lbl_credit_empty)

        self.tbl_supplier_credit = QTableWidget(0, 12)
        self.tbl_supplier_credit.setHorizontalHeaderLabels([
            "Fournisseur", "Compte", "Date", "Domaine", "Article",
            "Poids brut", "Titre", "Poids compte", "Façon", "Montant",
            "État", "Opération",
        ])
        self.tbl_supplier_credit.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_supplier_credit.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_supplier_credit.setAlternatingRowColors(True)
        self.tbl_supplier_credit.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tbl_supplier_credit.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        apply_touch_table_defaults(self.tbl_supplier_credit)
        self.tbl_supplier_credit.itemSelectionChanged.connect(self._on_credit_selection_changed)
        self.tbl_supplier_credit.cellDoubleClicked.connect(lambda *_args: self.edit_selected_supplier_credit())
        layout.addWidget(self.tbl_supplier_credit, 1)

        self.btn_credit_new.clicked.connect(self.new_supplier_credit)
        self.btn_credit_edit.clicked.connect(self.edit_selected_supplier_credit)
        self.btn_credit_ready.clicked.connect(self.mark_selected_supplier_credit_ready)
        self.btn_credit_publish.clicked.connect(self.publish_selected_supplier_credit)
        self.btn_credit_view_supplier.clicked.connect(self.view_selected_credit_supplier)
        self.btn_credit_view_operation.clicked.connect(self.view_selected_credit_operation)
        self.btn_credit_refresh.clicked.connect(self.load_supplier_credit_rows)
        self._on_credit_selection_changed()
        return page

    def _on_main_tab_changed(self, index):
        if self.tabs.widget(index) is getattr(self, "credit_page", None):
            self._reload_credit_supplier_filter()
            self.load_supplier_credit_rows()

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
        self._reload_credit_supplier_filter(suppliers)

    def _reload_credit_supplier_filter(self, suppliers=None):
        if not hasattr(self, "combo_credit_supplier"):
            return
        current = self.combo_credit_supplier.currentData()
        self.combo_credit_supplier.blockSignals(True)
        self.combo_credit_supplier.clear()
        self.combo_credit_supplier.addItem("Tous les fournisseurs", None)
        if suppliers is None:
            try:
                suppliers = self.manager.suppliers.get_suppliers_with_current_balances()
            except Exception:
                suppliers = []
        for supplier in suppliers or []:
            self.combo_credit_supplier.addItem(supplier.get("name") or "", supplier)
        if current:
            for index in range(self.combo_credit_supplier.count()):
                data = self.combo_credit_supplier.itemData(index) or {}
                if int(data.get("id") or 0) == int(current.get("id") or 0):
                    self.combo_credit_supplier.setCurrentIndex(index)
                    break
        self.combo_credit_supplier.blockSignals(False)

    @staticmethod
    def _credit_status_label(status):
        return {
            "NEEDS_REVIEW": "Brouillon",
            "READY": "À vérifier",
            "PUBLISHED": "Publié",
            "INVALID": "À vérifier",
        }.get(str(status or ""), str(status or "Brouillon"))

    def load_supplier_credit_rows(self, *_args):
        if not hasattr(self, "tbl_supplier_credit"):
            return
        service = getattr(self.manager, "supplier_credits", None)
        self.tbl_supplier_credit.setRowCount(0)
        if service is None:
            self.lbl_credit_empty.setText("Le service Crédit fournisseur n'est pas disponible.")
            self.lbl_credit_empty.setVisible(True)
            self._on_credit_selection_changed()
            return
        supplier = self.combo_credit_supplier.currentData() or {}
        account_code = self.inp_credit_account.text().strip().upper() or None
        try:
            rows = service.list_supplier_credit_rows(
                supplier_id=supplier.get("id"),
                account_code=account_code,
                status=self.combo_credit_status.currentData(),
                ledger_domain=self.combo_credit_domain.currentData(),
                start_date=self.date_credit_from.date().toPython(),
                end_date=self.date_credit_to.date().toPython(),
                limit=1000,
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Crédit fournisseur",
                f"Impossible de charger les crédits fournisseur. Vérifiez les filtres puis réessayez.\n\nDétail: {exc}",
            )
            rows = []
        self.lbl_credit_empty.setVisible(not bool(rows))
        for credit in rows or []:
            row = self.tbl_supplier_credit.rowCount()
            self.tbl_supplier_credit.insertRow(row)
            values = [
                credit.get("supplier_name") or "",
                credit.get("account_code") or "",
                str(credit.get("operation_date") or "")[:10],
                credit.get("ledger_domain") or "",
                credit.get("article_description") or "",
                f"{float(credit.get('raw_weight') or 0):,.3f}",
                f"{float(credit.get('input_purity') or 0):,.2f}",
                f"{float(credit.get('accounted_weight') or 0):,.3f}",
                f"{float(credit.get('labor_amount') or 0):,.2f}",
                f"{float(credit.get('money_amount') or 0):,.2f}",
                self._credit_status_label(credit.get("validation_status")),
                str(credit.get("published_operation_id") or ""),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, credit)
                if credit.get("validation_status") == "PUBLISHED":
                    item.setBackground(QColor("#eaf7ef"))
                elif credit.get("validation_status") == "READY":
                    item.setBackground(QColor("#f4ecf7"))
                self.tbl_supplier_credit.setItem(row, column, item)
        self._on_credit_selection_changed()

    def _selected_supplier_credit(self):
        row = self.tbl_supplier_credit.currentRow()
        if row < 0 and self.tbl_supplier_credit.selectedItems():
            row = self.tbl_supplier_credit.selectedItems()[0].row()
        if row < 0:
            return None
        item = self.tbl_supplier_credit.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def _on_credit_selection_changed(self):
        credit = self._selected_supplier_credit() if hasattr(self, "tbl_supplier_credit") else None
        has_credit = bool(credit)
        is_published = bool(credit and credit.get("published_operation_id"))
        for button in (
            getattr(self, "btn_credit_edit", None),
            getattr(self, "btn_credit_ready", None),
            getattr(self, "btn_credit_publish", None),
            getattr(self, "btn_credit_view_supplier", None),
            getattr(self, "btn_credit_view_operation", None),
        ):
            if button is not None:
                button.setEnabled(has_credit and self._permission_allows(button))
        if has_credit:
            self.btn_credit_edit.setEnabled(not is_published and self._permission_allows(self.btn_credit_edit))
            self.btn_credit_ready.setEnabled(not is_published and self._permission_allows(self.btn_credit_ready))
            self.btn_credit_publish.setEnabled(not is_published and self._permission_allows(self.btn_credit_publish))
            self.btn_credit_view_operation.setEnabled(is_published)

    @staticmethod
    def _permission_allows(button):
        return not bool(button.property("_auto_permission_denied_state"))

    def _selected_supplier_from_table(self):
        row = self.table.currentRow()
        if row >= 0 and self.table.item(row, 1):
            return self.table.item(row, 1).data(Qt.UserRole)
        return None

    def new_supplier_credit(self):
        from .supplier_ledger_dialogs import SupplierCreditDialog

        dialog = SupplierCreditDialog(
            self.manager,
            self,
            selected_supplier=self._selected_supplier_from_table(),
        )
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self.manager.supplier_credits.create_supplier_credit_row(
                user_id=active_user_id.get(),
                **dialog.get_payload(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Crédit fournisseur", str(exc))
            return
        self.load_supplier_credit_rows()

    def edit_selected_supplier_credit(self):
        credit = self._selected_supplier_credit()
        if not credit:
            return
        if credit.get("published_operation_id") or credit.get("validation_status") == "PUBLISHED":
            QMessageBox.information(
                self,
                "Crédit fournisseur",
                "Un crédit publié ne peut pas être modifié directement. Utilisez une correction ou une contre-écriture.",
            )
            return
        from .supplier_ledger_dialogs import SupplierCreditDialog

        dialog = SupplierCreditDialog(self.manager, self, credit=credit)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self.manager.supplier_credits.update_supplier_credit_row(
                credit["id"],
                user_id=active_user_id.get(),
                validation_status=credit.get("validation_status") or "NEEDS_REVIEW",
                **dialog.get_payload(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Crédit fournisseur", str(exc))
            return
        self.load_supplier_credit_rows()

    def mark_selected_supplier_credit_ready(self):
        credit = self._selected_supplier_credit()
        if not credit:
            return
        try:
            if not self.manager.supplier_credits.mark_supplier_credit_ready(credit["id"], user_id=active_user_id.get()):
                QMessageBox.warning(self, "Crédit fournisseur", "Impossible de marquer ce crédit À vérifier.")
                return
        except Exception as exc:
            QMessageBox.critical(self, "Crédit fournisseur", str(exc))
            return
        self.load_supplier_credit_rows()

    def publish_selected_supplier_credit(self):
        credit = self._selected_supplier_credit()
        if not credit:
            return
        if credit.get("validation_status") != "READY":
            QMessageBox.warning(self, "Crédit fournisseur", "Marquez ce crédit À vérifier avant publication.")
            return
        reply = QMessageBox.question(
            self,
            "Publier Crédit fournisseur",
            "Publier ce Crédit fournisseur dans les opérations fournisseur ? Cette action crée l'opération officielle et ne pourra pas être supprimée directement.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        success, message, _operation_id = self.manager.supplier_credits.publish_supplier_credit_row(
            credit["id"], user_id=active_user_id.get()
        )
        if not success:
            QMessageBox.critical(self, "Crédit fournisseur", message)
            return
        self.load_supplier_credit_rows()
        self.load_data()
        QMessageBox.information(self, "Crédit fournisseur", "Crédit fournisseur publié.")

    def view_selected_credit_supplier(self):
        credit = self._selected_supplier_credit()
        supplier_id = credit.get("supplier_id") if credit else None
        if not supplier_id:
            QMessageBox.information(self, "Crédit fournisseur", "Ce crédit n'est pas encore lié à un fournisseur existant.")
            return
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and int(item.text()) == int(supplier_id):
                self.tabs.setCurrentWidget(self.suppliers_page)
                self.select_supplier_for_edit(row)
                return
        QMessageBox.information(self, "Crédit fournisseur", "Fournisseur non visible dans la liste actuelle.")

    def view_selected_credit_operation(self):
        credit = self._selected_supplier_credit()
        if not credit:
            return
        if not credit.get("published_operation_id"):
            QMessageBox.information(self, "Crédit fournisseur", "Publiez ce crédit avant d'ouvrir son opération.")
            return
        supplier_id = credit.get("supplier_id")
        if not supplier_id:
            QMessageBox.information(self, "Crédit fournisseur", "Fournisseur introuvable pour cette opération.")
            return
        from .supplier_statement_dialog import SupplierStatementDialog

        SupplierStatementDialog(
            self.manager,
            int(supplier_id),
            credit.get("supplier_name") or "Fournisseur",
            self,
        ).exec()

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
