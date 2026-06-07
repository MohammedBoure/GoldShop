# ui/widgets/payment/clients.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QLabel, QAbstractItemView, QMessageBox, QScroller, QMenu, QComboBox, QDateEdit
)
from PySide6.QtGui import QFont, QColor
from PySide6.QtCore import Qt, QTimer, QDate

from datetime import datetime
import qtawesome as qta
from ui.deferred_loading import defer_initial_load

SORT_VALUE_ROLE = Qt.UserRole + 1000
CREDIT_CLIENT_MARKERS = {
    "CREDIT_CLIENT",
    "LEGACY_CLIENT_CREDIT",
    "LEGACY_OPENING_BALANCE",
}
FREE_VERSEMENT_MARKERS = {
    "LIBRE",
    "VERSEMENT_LIBRE",
}
PRODUCT_VERSEMENT_MARKERS = {
    "FACTURE",
    "PAIEMENT_VERSEMENT",
    "POIDS",
    "PRODUIT",
    "PRODUCT",
    "VERSEMENT_POIDS",
    "VERSEMENT_PRODUIT",
    "WEIGHT",
    "ACOMPTE_PRODUIT",
    "PAIEMENT_FACTURE",
}
WEIGHT_VERSEMENT_MARKERS = {"POIDS", "VERSEMENT_POIDS", "WEIGHT"}


def _code(value):
    return str(value or "").strip().upper()


class SortableTableWidgetItem(QTableWidgetItem):
    def __lt__(self, other):
        left = self.data(SORT_VALUE_ROLE)
        right = other.data(SORT_VALUE_ROLE) if other is not None else None
        if left is not None and right is not None:
            try:
                return left < right
            except TypeError:
                return str(left).casefold() < str(right).casefold()
        return super().__lt__(other)


def _text_sort_value(value):
    return str(value or "").casefold()


def _date_sort_value(value):
    if hasattr(value, "timestamp"):
        try:
            return float(value.timestamp())
        except (TypeError, ValueError, OSError):
            pass
    text = str(value or "").strip()
    for date_format in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, date_format).timestamp()
        except ValueError:
            continue
    return _text_sort_value(text)


def _register_item(text, sort_value=None):
    item = SortableTableWidgetItem(str(text))
    item.setData(SORT_VALUE_ROLE, _text_sort_value(text) if sort_value is None else sort_value)
    return item


def _first_present(mapping, *keys, default=None):
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return default


class ClientExcelTab(QWidget):
    ROLE_CLIENT_ID = Qt.UserRole
    ROLE_SALE_ID = Qt.UserRole + 1
    ROLE_PAYMENT_ID = Qt.UserRole + 2
    ROLE_RECORD_TYPE = Qt.UserRole + 3
    ROLE_IS_LEGACY_CREDIT = Qt.UserRole + 4
    ROLE_LEGACY_SOURCE_REF = Qt.UserRole + 5
    ROLE_LEGACY_BATCH_ID = Qt.UserRole + 6
    ROLE_LEGACY_DESCRIPTION = Qt.UserRole + 7
    ROLE_VERSEMENT_ID = Qt.UserRole + 8
    COLUMN_MIN_WIDTHS = {
        0: 130,
        1: 145,
        2: 125,
        3: 180,
        4: 165,
        5: 320,
        6: 100,
        7: 145,
        8: 145,
        9: 125,
        10: 125,
        11: 110,
        12: 130,
        13: 360,
    }

    def __init__(self, manager, current_user=None, can_correct_sales=False):
        super().__init__()
        self.manager = manager
        self.current_user = current_user or {}
        self.can_correct_sales = bool(can_correct_sales)
        
        self.current_offset = 0
        self.page_limit = 50
        self.is_loading = False
        self.has_more_data = True
        self.loaded_documents = []
        self.loaded_document_keys = set()
        
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(400)
        self.search_timer.timeout.connect(lambda: self.load_excel_data(reset=True))
        
        self._init_ui()

    def _init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(15)

        # ── Top Bar (Search and Combos) ──
        top_bar = QHBoxLayout()
        
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 Rechercher par client, N° facture, N° versement ou N° crédit...")
        self.search_bar.setFixedHeight(45)
        self.search_bar.setStyleSheet("font-size: 15px; padding: 5px 10px; border: 1px solid #bdc3c7; border-radius: 6px;")
        self.search_bar.textChanged.connect(lambda: self.search_timer.start())
        top_bar.addWidget(self.search_bar)

        self.combo_debt = QComboBox()
        self.combo_debt.setFixedHeight(45)
        self.combo_debt.addItems([
            "Tous les états",
            "Factures avec dette",
            "Factures soldées",
            "Solde libre disponible",
            "Solde libre utilisé",
        ])
        self.combo_debt.setStyleSheet("font-size: 14px; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 6px; padding: 5px;")
        self.combo_debt.currentIndexChanged.connect(lambda: self.load_excel_data(reset=True))
        top_bar.addWidget(self.combo_debt)
        
        self.combo_type = QComboBox()
        self.combo_type.setFixedHeight(45)
        self.combo_type.addItems([
            "Tous les documents",
            "Factures",
            "Versements VL/VP",
            "Versements produit/poids",
            "Versements poids",
            "Versements libres",
            "Crédit client",
        ])
        self.combo_type.setStyleSheet("font-size: 14px; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 6px; padding: 5px;")
        self.combo_type.currentIndexChanged.connect(lambda: self.load_excel_data(reset=True))
        top_bar.addWidget(self.combo_type)

        self.combo_source = QComboBox()
        self.combo_source.setFixedHeight(45)
        self.combo_source.addItems([
            "Toutes les origines",
            "Documents normaux",
            "Origine crédit client",
        ])
        self.combo_source.setStyleSheet("font-size: 14px; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 6px; padding: 5px;")
        self.combo_source.currentIndexChanged.connect(lambda: self.load_excel_data(reset=True))
        top_bar.addWidget(self.combo_source)

        self.btn_details = QPushButton(" 👤 Ouvrir les Détails")
        self.btn_details.setFixedHeight(45)
        self.btn_details.setStyleSheet("""
            QPushButton { background-color: #27ae60; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px; font-size: 14px;}
            QPushButton:hover { background-color: #2ecc71; }
            QPushButton:disabled { background-color: #95a5a6; }
        """)
        self.btn_details.setCursor(Qt.PointingHandCursor)
        self.btn_details.setEnabled(False) 
        self.btn_details.clicked.connect(self._open_selected_client_details)
        top_bar.addWidget(self.btn_details)

        self.btn_sale_payments = QPushButton(" Facture / Paiements")
        self.btn_sale_payments.setFixedHeight(45)
        self.btn_sale_payments.setStyleSheet("""
            QPushButton { background-color: #0f8f83; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px; font-size: 14px;}
            QPushButton:hover { background-color: #0a7c72; }
            QPushButton:disabled { background-color: #95a5a6; }
        """)
        self.btn_sale_payments.setCursor(Qt.PointingHandCursor)
        self.btn_sale_payments.setEnabled(False)
        self.btn_sale_payments.clicked.connect(self._open_selected_sale_payments)
        top_bar.addWidget(self.btn_sale_payments)

        btn_refresh = QPushButton()
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.setFixedSize(45, 45)
        btn_refresh.setStyleSheet("background-color: white; border: 1px solid #bdc3c7; border-radius: 6px;")
        btn_refresh.clicked.connect(lambda: self.load_excel_data(reset=True))
        top_bar.addWidget(btn_refresh)

        root.addLayout(top_bar)

        # ── Date Filter Bar (Always Active) ──
        date_bar = QHBoxLayout()
        
        lbl_date_filter = QLabel("Période du :")
        lbl_date_filter.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
        
        self.date_start = QDateEdit(QDate.currentDate().addMonths(-1))
        self.date_start.setCalendarPopup(True)
        self.date_start.setFixedHeight(40)
        self.date_start.setStyleSheet("font-size: 14px;")
        self.date_start.dateChanged.connect(lambda: self.load_excel_data(reset=True))
        
        self.date_end = QDateEdit(QDate.currentDate())
        self.date_end.setCalendarPopup(True)
        self.date_end.setFixedHeight(40)
        self.date_end.setStyleSheet("font-size: 14px;")
        self.date_end.dateChanged.connect(lambda: self.load_excel_data(reset=True))

        btn_current_month = QPushButton("Ce mois")
        btn_current_month.setFixedHeight(40)
        btn_current_month.setCursor(Qt.PointingHandCursor)
        btn_current_month.clicked.connect(self._show_current_month)

        btn_all_dates = QPushButton("Toute période")
        btn_all_dates.setFixedHeight(40)
        btn_all_dates.setCursor(Qt.PointingHandCursor)
        btn_all_dates.clicked.connect(self._show_all_dates)

        for period_button in (btn_current_month, btn_all_dates):
            period_button.setStyleSheet(
                "background-color:white;border:1px solid #bdc3c7;border-radius:6px;"
                "padding:0 12px;font-weight:bold;"
            )

        date_bar.addWidget(lbl_date_filter)
        date_bar.addWidget(self.date_start)
        date_bar.addWidget(QLabel(" au "))
        date_bar.addWidget(self.date_end)
        date_bar.addWidget(btn_current_month)
        date_bar.addWidget(btn_all_dates)
        date_bar.addStretch()
        
        root.addLayout(date_bar)

        self.lbl_summary = QLabel()
        self.lbl_summary.setStyleSheet(
            "background-color:#eef7f5;border:1px solid #d7ebe6;border-radius:6px;"
            "padding:10px;color:#2c3e50;font-size:13px;font-weight:bold;"
        )
        root.addWidget(self.lbl_summary)
        self._update_loaded_summary()

        # ── Document Register ──
        self.tbl = QTableWidget(0, 14)
        self.tbl.setHorizontalHeaderLabels([
            "N° Document", "Nature", "Facture liée", "Client", "Date / Heure",
            "Objet", "Poids (g)", "Montant facture", "Montant versé",
            "Solde libre", "Dette (DA)", "Dette (g)", "État", "Observation"
        ])
        
        self._configure_register_table_widths()

        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers) 
        
        self.tbl.setStyleSheet("""
            QTableWidget { font-size: 14px; background-color: white; border: 1px solid #dcdde1; }
            QHeaderView::section { font-size: 13px; font-weight: bold; background-color: #ecf0f1; padding: 8px; border: 1px solid #dcdde1; }
            QTableWidget::item:selected { background-color: #aee5da; color: #17202a; }
        """)

        self.tbl.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tbl.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        QScroller.grabGesture(self.tbl.viewport(), QScroller.LeftMouseButtonGesture)
        
        self.tbl.verticalScrollBar().valueChanged.connect(self._on_table_scroll)
        self.tbl.itemSelectionChanged.connect(self._on_selection_changed)
        self.tbl.cellDoubleClicked.connect(self._open_selected_document)

        self.tbl.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tbl.customContextMenuRequested.connect(self._show_context_menu)
        self._enable_register_sorting()
        
        root.addWidget(self.tbl, stretch=1)
        
        defer_initial_load(self, self.refresh_data)

    def _configure_register_table_widths(self):
        header = self.tbl.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(80)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        for column in range(self.tbl.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.Interactive)

        self.tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl.setTextElideMode(Qt.ElideNone)
        self.tbl.setWordWrap(False)
        self._resize_register_columns_to_contents()

    def _enable_register_sorting(self):
        header = self.tbl.horizontalHeader()
        header.setSortIndicator(4, Qt.DescendingOrder)
        self.tbl.setSortingEnabled(True)
        self.tbl.sortItems(4, Qt.DescendingOrder)

    def _apply_register_sort(self):
        if not self.tbl.isSortingEnabled():
            return
        header = self.tbl.horizontalHeader()
        section = header.sortIndicatorSection()
        if section < 0:
            section = 4
            header.setSortIndicator(section, Qt.DescendingOrder)
        self.tbl.sortItems(section, header.sortIndicatorOrder())

    def _resize_register_columns_to_contents(self):
        self.tbl.resizeColumnsToContents()
        for column, minimum_width in self.COLUMN_MIN_WIDTHS.items():
            if column < self.tbl.columnCount() and self.tbl.columnWidth(column) < minimum_width:
                self.tbl.setColumnWidth(column, minimum_width)

    def refresh_data(self):
        self.load_excel_data(reset=True)

    def _show_all_dates(self):
        self.date_start.blockSignals(True)
        self.date_end.blockSignals(True)
        self.date_start.setDate(QDate(1900, 1, 1))
        self.date_end.setDate(QDate.currentDate())
        self.date_start.blockSignals(False)
        self.date_end.blockSignals(False)
        self.load_excel_data(reset=True)

    def _show_current_month(self):
        today = QDate.currentDate()
        self.date_start.blockSignals(True)
        self.date_end.blockSignals(True)
        self.date_start.setDate(QDate(today.year(), today.month(), 1))
        self.date_end.setDate(today)
        self.date_start.blockSignals(False)
        self.date_end.blockSignals(False)
        self.load_excel_data(reset=True)

    def _show_context_menu(self, pos):
        item = self.tbl.itemAt(pos)
        if not item: return
        
        row = item.row()
        self.tbl.selectRow(row)
        no_item = self.tbl.item(row, 0)
        if not no_item:
            return
        sale_id = no_item.data(self.ROLE_SALE_ID)
        versement_id = no_item.data(self.ROLE_VERSEMENT_ID)
        is_legacy_credit = bool(no_item.data(self.ROLE_IS_LEGACY_CREDIT))
        
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { font-size: 14px; background-color: white; border: 1px solid #bdc3c7; }
            QMenu::item { padding: 8px 25px; }
            QMenu::item:selected { background-color: #3498db; color: white; }
        """)
        
        action_details = menu.addAction(qta.icon("fa5s.folder-open", color="#2980b9"), "Ouvrir les Détails Client")
        action_source_info = None
        if is_legacy_credit:
            action_source_info = menu.addAction(qta.icon("fa5s.archive", color="#8e44ad"), "Voir origine crédit")
        action_sale_payments = None
        if sale_id:
            action_sale_payments = menu.addAction(
                qta.icon("fa5s.list-ul", color="#0f8f83"),
                "Voir facture et paiements",
            )
        elif versement_id:
            action_sale_payments = menu.addAction(
                qta.icon("fa5s.list-ul", color="#0f8f83"),
                "Voir versement et paiements",
            )
        action_correct = None
        if self.can_correct_sales and sale_id and not is_legacy_credit:
            menu.addSeparator()
            action_correct = menu.addAction(qta.icon("fa5s.wrench", color="#e74c3c"), "Correction Avancée (Admin)")
        
        action = menu.exec(self.tbl.viewport().mapToGlobal(pos))
        
        if action == action_details:
            self._open_selected_client_details()
        elif action_source_info and action == action_source_info:
            self._show_legacy_source_info(no_item)
        elif action_sale_payments and action == action_sale_payments:
            if sale_id:
                self._open_sale_payments(sale_id)
            else:
                self._open_versement_payments(versement_id)
        elif action_correct and action == action_correct:
            self._open_correction_dialog(sale_id)

    def _open_correction_dialog(self, sale_id):
        if self._selected_is_legacy_credit():
            QMessageBox.warning(
                self,
                "Correction refusée",
                "Ce Crédit client doit être corrigé par une contre-écriture ou une correction dédiée.",
            )
            return
        if not self.can_correct_sales:
            QMessageBox.warning(self, "Accès refusé", "Cette correction est réservée à l'administration.")
            return
        if not sale_id:
            QMessageBox.warning(self, "Erreur", "Aucune facture liée à cette ligne.")
            return
        from .correction_dialog import SaleCorrectionDialog

        dlg = SaleCorrectionDialog(sale_id, self.manager, self, current_user=self.current_user)
        if dlg.exec():
            self.load_excel_data(reset=True)

    def _on_table_scroll(self, value):
        scroll_bar = self.tbl.verticalScrollBar()
        max_val = scroll_bar.maximum()
        if max_val > 0 and value >= (max_val - 50):
            if self.has_more_data and not self.is_loading:
                self.load_excel_data(reset=False)

    def load_excel_data(self, reset=False):
        if reset:
            self.current_offset = 0
            self.has_more_data = True
            self.tbl.setRowCount(0)
            self.loaded_documents = []
            self.loaded_document_keys = set()
            self._update_loaded_summary()
            
        if not self.has_more_data or self.is_loading:
            return

        self.is_loading = True
        search_term = self.search_bar.text().strip()
        
        debt_status_map = {
            0: "ALL",
            1: "WITH_DEBT",
            2: "PAID",
            3: "AVAILABLE",
            4: "CONSUMED",
        }
        type_map = {
            0: "ALL",
            1: "INVOICE",
            2: "VERSEMENT",
            3: "PRODUCT",
            4: "WEIGHT",
            5: "FREE",
            6: "CREDIT_CLIENT",
        }
        source_map = {
            0: "ALL",
            1: "NORMAL",
            2: "LEGACY_CLIENT_CREDIT",
        }
        
        d_status = debt_status_map.get(self.combo_debt.currentIndex(), "ALL")
        p_type = type_map.get(self.combo_type.currentIndex(), "ALL")
        source_filter = source_map.get(self.combo_source.currentIndex(), "ALL")
        
        # Date Filter Logic (Always Active)
        s_date = self.date_start.date().toString("yyyy-MM-dd")
        e_date = self.date_end.date().toString("yyyy-MM-dd")
        
        try:
            transactions = self.manager.sales.get_excel_style_transactions_paginated(
                search_text=search_term,
                debt_status=d_status,
                payment_type=p_type,
                start_date=s_date,
                end_date=e_date,
                limit=self.page_limit,
                offset=self.current_offset,
                source_filter=source_filter,
            )
            
            if not transactions:
                self.has_more_data = False
            else:
                raw_count = len(transactions)
                unique_transactions = []
                for transaction in transactions:
                    document_key = self._document_key(transaction)
                    if document_key in self.loaded_document_keys:
                        continue
                    self.loaded_document_keys.add(document_key)
                    unique_transactions.append(transaction)

                if unique_transactions:
                    self.tbl.setUpdatesEnabled(False)
                    try:
                        self._append_data_to_table(unique_transactions)
                    finally:
                        self.tbl.setUpdatesEnabled(True)
                    self.loaded_documents.extend(unique_transactions)
                    self._update_loaded_summary()
                self.current_offset += self.page_limit
                if raw_count < self.page_limit:
                    self.has_more_data = False

        except Exception as e:
            import logging
            logging.error(f"Error loading lazy data: {e}")
        finally:
            self.is_loading = False

    @staticmethod
    def _document_key(transaction):
        transaction = ClientExcelTab._normalize_register_transaction(transaction)
        document_type = transaction.get('document_type') or transaction.get('record_type') or ''
        document_number = transaction.get('NO')
        if document_number:
            return document_type, str(document_number)
        return (
            document_type,
            transaction.get('payment_id'),
            transaction.get('sale_id'),
            transaction.get('Dates'),
        )

    @staticmethod
    def _normalize_register_transaction(transaction):
        row = dict(transaction or {})
        document_type = _code(row.get('document_type'))
        versement_type = _code(row.get('versement_type') or row.get('client_document_type'))

        if document_type in {"VERSEMENT_LIBRE", "VERSEMENT_PRODUIT", "VERSEMENT_POIDS"}:
            row.setdefault('client_document_type', document_type)
            row['document_type'] = 'VERSEMENT'
            document_type = 'VERSEMENT'
        elif not document_type and versement_type in {
            "VERSEMENT_LIBRE",
            "VERSEMENT_PRODUIT",
            "VERSEMENT_POIDS",
        }:
            row['document_type'] = 'VERSEMENT'
            document_type = 'VERSEMENT'

        if document_type == 'VERSEMENT':
            row.setdefault('record_type', 'PAYMENT')
            if versement_type and not row.get('client_document_type'):
                row['client_document_type'] = versement_type

        number = _first_present(
            row,
            'NO',
            'display_number',
            'document_number',
            'versement_number',
            'operation_number',
            'receipt_number',
        )
        if number is None and document_type == 'VERSEMENT' and row.get('id'):
            try:
                number = f"V-{int(row.get('id')):06d}"
            except (TypeError, ValueError):
                number = row.get('id')
        if number is not None:
            row['NO'] = number

        row['Nom'] = _first_present(row, 'Nom', 'client_name', 'name', default=row.get('Nom'))
        row['Dates'] = _first_present(
            row,
            'Dates',
            'document_date',
            'opened_at',
            'payment_date',
            'created_at',
            'updated_at',
            default=row.get('Dates'),
        )
        row['Objets'] = _first_present(
            row,
            'Objets',
            'object_description',
            'description',
            'item_name',
            'inventory_name',
            'product_label',
            'product_name',
            'notes',
            default=row.get('Objets'),
        )
        if not row.get('Objets') and isinstance(row.get('items'), list):
            labels = []
            for item in row.get('items') or []:
                if not isinstance(item, dict):
                    continue
                label = _first_present(
                    item,
                    'description',
                    'item_name',
                    'inventory_name',
                    'product_name',
                    'name',
                )
                if label:
                    labels.append(str(label))
            if labels:
                row['Objets'] = " + ".join(labels)
        row['Poids'] = _first_present(
            row,
            'Poids',
            'total_weight',
            'paid_weight',
            'weight',
            'poids',
            'poids_g',
            'poids_verse',
            default=row.get('Poids'),
        )
        row['Prix'] = _first_present(
            row,
            'Prix',
            'total_amount',
            'final_amount',
            'amount_total',
            default=row.get('Prix'),
        )
        row['Vers'] = _first_present(
            row,
            'Vers',
            'paid_amount',
            'amount_base',
            'amount',
            default=row.get('Vers'),
        )
        if ClientExcelTab._is_free_versement(row):
            row['Disponible'] = _first_present(
                row,
                'Disponible',
                'available_amount',
                'remaining_amount',
                default=row.get('Disponible'),
            )
        row['Reste_DA'] = _first_present(
            row,
            'Reste_DA',
            'reste_da',
            'remaining_amount',
            default=row.get('Reste_DA'),
        )
        row['Reste_g'] = _first_present(
            row,
            'Reste_g',
            'reste_g',
            'remaining_weight',
            default=row.get('Reste_g'),
        )
        row['Etat'] = _first_present(
            row,
            'Etat',
            'document_status',
            'status',
            'payment_state',
            'payment_status',
            default=row.get('Etat'),
        )
        row['Observation'] = _first_present(
            row,
            'Observation',
            'observation',
            'notes',
            default=row.get('Observation'),
        )
        return row

    @staticmethod
    def _is_credit_document(transaction):
        if _code(transaction.get('client_document_type')) == "CREDIT_CLIENT":
            return True
        if _code(transaction.get('document_type')) == "CREDIT_CLIENT":
            return True
        if _code(transaction.get('payment_type')) in CREDIT_CLIENT_MARKERS:
            return True
        if _code(transaction.get('source_type')) == "LEGACY_CLIENT_CREDIT":
            return True

        raw_flag = transaction.get('is_legacy_credit')
        if isinstance(raw_flag, str):
            return raw_flag.strip().lower() in {'1', 'true', 'yes', 'y'}
        return bool(raw_flag)

    @staticmethod
    def _is_free_versement(transaction):
        if ClientExcelTab._is_credit_document(transaction):
            return False
        document_type = _code(transaction.get('document_type'))
        client_document_type = _code(transaction.get('client_document_type'))
        versement_type = _code(transaction.get('versement_type'))
        payment_type = _code(transaction.get('payment_type'))
        if document_type == "VERSEMENT_LIBRE":
            return True
        return (
            document_type == "VERSEMENT"
            and (
                client_document_type == "VERSEMENT_LIBRE"
                or versement_type in FREE_VERSEMENT_MARKERS
                or payment_type == "VERSEMENT_LIBRE"
            )
        )

    @staticmethod
    def _is_product_versement(transaction):
        if ClientExcelTab._is_credit_document(transaction):
            return False
        document_type = _code(transaction.get('document_type'))
        client_document_type = _code(transaction.get('client_document_type'))
        versement_type = _code(transaction.get('versement_type'))
        payment_type = _code(transaction.get('payment_type'))
        if document_type in {"VERSEMENT_PRODUIT", "VERSEMENT_POIDS"}:
            return True
        return (
            document_type == "VERSEMENT"
            and (
                client_document_type in PRODUCT_VERSEMENT_MARKERS
                or versement_type in PRODUCT_VERSEMENT_MARKERS
                or payment_type in PRODUCT_VERSEMENT_MARKERS
            )
        )

    @staticmethod
    def _is_weight_versement(transaction):
        if ClientExcelTab._is_credit_document(transaction):
            return False
        document_type = _code(transaction.get('document_type'))
        client_document_type = _code(transaction.get('client_document_type'))
        versement_type = _code(transaction.get('versement_type'))
        payment_type = _code(transaction.get('payment_type'))
        return (
            document_type in WEIGHT_VERSEMENT_MARKERS
            or client_document_type in WEIGHT_VERSEMENT_MARKERS
            or versement_type in WEIGHT_VERSEMENT_MARKERS
            or payment_type in WEIGHT_VERSEMENT_MARKERS
        )

    @staticmethod
    def _is_legacy_credit(transaction):
        return ClientExcelTab._is_credit_document(transaction)

    @staticmethod
    def _legacy_observation(transaction):
        observation = str(transaction.get('Observation') or '').strip()
        legacy_source_ref = str(transaction.get('legacy_source_ref') or '').strip()
        legacy_description = str(transaction.get('legacy_description') or '').strip()

        prefix_parts = ["Crédit client"]
        if legacy_source_ref:
            prefix_parts.append(legacy_source_ref)

        details = []
        if legacy_description:
            details.append(legacy_description)
        if observation:
            details.append(observation)

        return " | ".join([" - ".join(prefix_parts)] + details)

    @staticmethod
    def _source_badge(transaction):
        source_type = str(transaction.get('source_type') or '').upper()
        if source_type == 'LEGACY_CLIENT_CREDIT':
            return "Crédit client"
        if source_type == 'LEGACY_OPENING_BALANCE':
            return "Balance initiale"
        if source_type:
            return "Normal"
        return ""

    def _append_data_to_table(self, data):
        sorting_enabled = self.tbl.isSortingEnabled()
        if sorting_enabled:
            self.tbl.setSortingEnabled(False)

        start_row = self.tbl.rowCount()
        self.tbl.setRowCount(start_row + len(data))
        
        for i, t in enumerate(data):
            t = self._normalize_register_transaction(t)
            row = start_row + i
            
            record_type = t.get('record_type') or 'SALE'
            document_type = _code(t.get('document_type'))
            versement_type = _code(t.get('versement_type'))
            is_credit_document = self._is_credit_document(t)
            is_free_versement = self._is_free_versement(t)
            is_product_versement = self._is_product_versement(t)
            is_weight_versement = self._is_weight_versement(t)
            is_legacy_credit = is_credit_document
            source_badge = self._source_badge(t)
            is_opening_balance = str(t.get('source_type') or '').upper() == 'LEGACY_OPENING_BALANCE'
            sale_id = t.get('sale_id')
            if record_type == 'SALE' and not sale_id and not is_credit_document:
                sale_id = t.get('NO')
            versement_id = t.get('versement_id') or t.get('source_versement_id') or t.get('source_id')
            if not versement_id and document_type == 'VERSEMENT':
                versement_id = t.get('id')

            it_no = _register_item(t.get('NO', ''))
            it_no.setData(self.ROLE_CLIENT_ID, t.get('client_id'))
            it_no.setData(self.ROLE_SALE_ID, sale_id)
            it_no.setData(self.ROLE_PAYMENT_ID, t.get('payment_id'))
            it_no.setData(self.ROLE_RECORD_TYPE, record_type)
            it_no.setData(self.ROLE_IS_LEGACY_CREDIT, is_legacy_credit)
            it_no.setData(self.ROLE_LEGACY_SOURCE_REF, t.get('legacy_source_ref'))
            it_no.setData(self.ROLE_LEGACY_BATCH_ID, t.get('legacy_import_batch_id'))
            it_no.setData(self.ROLE_LEGACY_DESCRIPTION, t.get('legacy_description'))
            it_no.setData(self.ROLE_VERSEMENT_ID, versement_id)
            self.tbl.setItem(row, 0, it_no)

            payment_count = int(t.get('payment_count') or 0)
            if is_credit_document:
                type_text = "Règlement crédit client" if record_type != 'SALE' else "Crédit client"
                if is_opening_balance:
                    type_text += "\nBalance initiale"
            elif record_type == 'SALE' or document_type == 'FACTURE':
                type_text = "Facture"
            elif is_weight_versement:
                type_text = "Versement poids"
            elif is_free_versement:
                type_text = "Versement libre"
            elif is_product_versement:
                type_text = "Versement sur produit"
            else:
                type_text = "Versement"
            if record_type != 'SALE' and payment_count > 1:
                type_text += f"\n{payment_count} paiements"
            if not is_credit_document and is_opening_balance:
                type_text = "Balance initiale" if record_type == 'SALE' else f"{type_text}\nBalance initiale"
            it_type = _register_item(type_text)
            it_type.setTextAlignment(Qt.AlignCenter)
            it_type.setFont(QFont("", -1, QFont.Bold))
            if is_credit_document:
                nature_color = "#8e44ad"
            elif is_opening_balance:
                nature_color = "#b9770e"
            elif is_weight_versement:
                nature_color = "#a66f00"
            elif is_product_versement:
                nature_color = "#d35400"
            elif is_free_versement:
                nature_color = "#0f8f83"
            else:
                nature_color = "#2980b9" if record_type == 'SALE' else "#0f8f83"
            it_type.setForeground(QColor(nature_color))
            self.tbl.setItem(row, 1, it_type)
            
            facture_ref = t.get('facture_number') if record_type != 'SALE' else "-"
            self.tbl.setItem(row, 2, _register_item(facture_ref or "-"))
            self.tbl.setItem(row, 3, _register_item(t.get('Nom') or 'Inconnu'))
            
            date_val = t.get('Dates')
            date_str = date_val.strftime("%Y-%m-%d %H:%M") if hasattr(date_val, 'strftime') else str(date_val or '')
            self.tbl.setItem(row, 4, _register_item(date_str, _date_sort_value(date_val or date_str)))
            
            self.tbl.setItem(row, 5, _register_item(t.get('Objets') or ''))
            
            poids_val = t.get('Poids') or t.get('poids') or t.get('poids_g') or t.get('poids_verse') or 0
            poids = float(poids_val)
            
            it_poids = _register_item(f"{poids:.2f}", poids)
            it_poids.setTextAlignment(Qt.AlignCenter)
            self.tbl.setItem(row, 6, it_poids)
            
            prix = float(t.get('Prix') or 0)
            show_price = record_type == 'SALE' or is_product_versement or is_free_versement
            price_text = f"{prix:,.2f}" if show_price else "-"
            it_prix = _register_item(price_text, prix if show_price else -1.0)
            it_prix.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tbl.setItem(row, 7, it_prix)
            
            vers = float(t.get('Vers') or 0)
            it_vers = _register_item(f"{vers:,.2f}", vers)
            it_vers.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_vers.setForeground(QColor("#27ae60"))
            self.tbl.setItem(row, 8, it_vers)

            available = float(t.get('Disponible') or 0.0)
            available_text = f"{available:,.2f}" if is_free_versement else "-"
            it_available = _register_item(available_text, available if is_free_versement else -1.0)
            it_available.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_available.setForeground(QColor("#27ae60") if available > 0.05 else QColor("#7f8c8d"))
            it_available.setFont(QFont("", -1, QFont.Bold))
            self.tbl.setItem(row, 9, it_available)

            reste_da = float(t.get('Reste_DA') or t.get('reste_da') or 0.0)
            show_debt = bool(t.get('facture_number')) or is_product_versement
            debt_text = f"{reste_da:,.2f}" if show_debt else "-"
            it_reste_da = _register_item(debt_text, reste_da if show_debt else -1.0)
            it_reste_da.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_reste_da.setForeground(QColor("#c0392b") if reste_da > 0.05 else QColor("#7f8c8d"))
            it_reste_da.setFont(QFont("", -1, QFont.Bold))
            self.tbl.setItem(row, 10, it_reste_da)
            
            reste_g = float(t.get('Reste_g') or t.get('reste_g') or 0.0)
            debt_weight_text = f"{reste_g:.2f}" if show_debt else "-"
            it_reste = _register_item(debt_weight_text, reste_g if show_debt else -1.0)
            it_reste.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_reste.setForeground(QColor("#c0392b") if reste_g > 0.005 else QColor("#7f8c8d"))
            it_reste.setFont(QFont("", -1, QFont.Bold))
            self.tbl.setItem(row, 11, it_reste)
            
            etat = str(t.get('Etat') or '')
            state_key = _code(etat)
            state_labels = {
                "Paid": "Soldée",
                "Partial": "Partielle",
                "Unpaid": "Impayée",
                "UNUSED": "Solde libre",
                "PARTIALLY_USED": "Solde partiellement utilisé",
                "FULLY_USED": "Solde utilisé",
                "PAID": "Payé",
                "OPEN": "Ouvert",
                "INVOICED": "Facturé",
                "CANCELLED": "Annulé",
                "ABANDONED": "Abandonné",
            }
            it_state = _register_item(state_labels.get(etat, state_labels.get(state_key, etat)))
            it_state.setTextAlignment(Qt.AlignCenter)
            it_state.setFont(QFont("", -1, QFont.Bold))
            if state_key in {"OPEN", "PARTIAL", "UNPAID", "PARTIALLY_USED"}:
                state_color = "#c0392b"
            elif state_key in {"CANCELLED", "ABANDONED"}:
                state_color = "#7f8c8d"
            else:
                state_color = "#27ae60"
            it_state.setForeground(QColor(state_color))
            self.tbl.setItem(row, 12, it_state)

            if is_credit_document:
                observation = self._legacy_observation(t)
            else:
                raw_observation = str(t.get('Observation') or '').strip()
                if source_badge:
                    observation = (
                        f"{source_badge} | {raw_observation}"
                        if raw_observation else source_badge
                    )
                else:
                    observation = raw_observation
            self.tbl.setItem(row, 13, _register_item(observation))

            if is_credit_document or is_opening_balance:
                tooltip = (
                    "Crédit client"
                    if is_credit_document else "Balance initiale publiée"
                )
                background = "#f7f0fb" if is_credit_document else "#fff8e1"
                for column in range(self.tbl.columnCount()):
                    item = self.tbl.item(row, column)
                    if item is not None:
                        item.setBackground(QColor(background))
                        item.setToolTip(tooltip)

            self._refresh_row_tooltips(row)

        self._resize_register_columns_to_contents()
        if sorting_enabled:
            self.tbl.setSortingEnabled(True)
            self._apply_register_sort()

    def _refresh_row_tooltips(self, row):
        for column in range(self.tbl.columnCount()):
            item = self.tbl.item(row, column)
            if item is None:
                continue
            text = item.text()
            existing = item.toolTip()
            if not text:
                continue
            if existing and existing != text:
                item.setToolTip(f"{existing}\n{text}")
            else:
                item.setToolTip(text)

    def _update_loaded_summary(self):
        unique_documents = []
        seen_keys = set()
        for row in self.loaded_documents:
            row = self._normalize_register_transaction(row)
            key = self._document_key(row)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            unique_documents.append(row)

        factures = sum(
            1
            for row in unique_documents
            if _code(row.get('document_type')) == 'FACTURE' and not self._is_credit_document(row)
        )
        free_versements = sum(1 for row in unique_documents if self._is_free_versement(row))
        weight_versements = sum(1 for row in unique_documents if self._is_weight_versement(row))
        product_versements = sum(
            1
            for row in unique_documents
            if self._is_product_versement(row) and not self._is_weight_versement(row)
        )
        available = sum(
            float(row.get('Disponible') or 0)
            for row in unique_documents
            if self._is_free_versement(row)
        )
        debt = sum(
            float(row.get('Reste_DA') or 0)
            for row in unique_documents
            if _code(row.get('document_type')) == 'FACTURE' and not self._is_credit_document(row)
        )
        credit_documents = [
            row for row in unique_documents
            if self._is_credit_document(row)
            and _code(row.get('record_type')) == 'SALE'
        ]
        credit_count = len(credit_documents)
        credit_debt = sum(float(row.get('Reste_DA') or row.get('reste_da') or 0) for row in credit_documents)
        credit_weight = sum(float(row.get('Reste_g') or row.get('reste_g') or 0) for row in credit_documents)
        summary = (
            f"Résultats chargés : {len(unique_documents)} document(s)  |  "
            f"Factures : {factures}  |  VL libres : {free_versements}  |  "
            f"VP produits : {product_versements}  |  "
            f"V poids : {weight_versements}  |  "
            f"Solde libre disponible : {available:,.2f} DA  |  Dette factures : {debt:,.2f} DA"
        )
        if credit_count:
            summary += (
                f"  |  Crédit client : {credit_count}"
                f"  |  Solde Crédit client : {credit_debt:,.2f} DA"
            )
            if credit_weight > 0.005:
                summary += f"  |  Poids Crédit client : {credit_weight:.2f} g"
        self.lbl_summary.setText(summary)

    def _on_selection_changed(self):
        has_selection = len(self.tbl.selectedItems()) > 0
        self.btn_details.setEnabled(has_selection)
        self.btn_sale_payments.setEnabled(
            bool(self._selected_sale_id() or self._selected_versement_id())
        )

    def _selected_no_item(self):
        current_row = self.tbl.currentRow()
        if current_row < 0:
            selected_items = self.tbl.selectedItems()
            if selected_items:
                current_row = selected_items[0].row()
            elif self.tbl.rowCount() == 1:
                current_row = 0
            else:
                return None
        return self.tbl.item(current_row, 0)

    def _selected_sale_id(self):
        no_item = self._selected_no_item()
        return no_item.data(self.ROLE_SALE_ID) if no_item is not None else None

    def _selected_versement_id(self):
        no_item = self._selected_no_item()
        return no_item.data(self.ROLE_VERSEMENT_ID) if no_item is not None else None

    def _selected_is_legacy_credit(self):
        no_item = self._selected_no_item()
        if no_item is not None and no_item.data(self.ROLE_IS_LEGACY_CREDIT):
            return True
        current_row = self.tbl.currentRow()
        if current_row < 0 and self.tbl.selectedItems():
            current_row = self.tbl.selectedItems()[0].row()
        type_item = self.tbl.item(current_row, 1) if current_row >= 0 else None
        type_text = type_item.text().lower() if type_item is not None else ""
        return "cr" in type_text and ("ancien" in type_text or "client" in type_text)

    def _show_legacy_source_info(self, no_item=None):
        no_item = self._selected_no_item() if no_item is None else no_item
        if no_item is None:
            return

        source_ref = str(no_item.data(self.ROLE_LEGACY_SOURCE_REF) or "").strip()
        batch_id = no_item.data(self.ROLE_LEGACY_BATCH_ID)
        description = str(no_item.data(self.ROLE_LEGACY_DESCRIPTION) or "").strip()

        lines = ["Origine : Crédit client"]
        if source_ref:
            lines.append(f"Référence : {source_ref}")
        if batch_id:
            lines.append(f"Lot interne : {batch_id}")
        if description:
            lines.append(f"Description : {description}")
        if len(lines) == 1:
            lines.append("Aucune information de source n'est disponible pour cette ligne.")

        QMessageBox.information(self, "Origine crédit", "\n".join(lines))

    def _open_selected_sale_payments(self):
        sale_id = self._selected_sale_id()
        if not sale_id:
            versement_id = self._selected_versement_id()
            if versement_id:
                self._open_versement_payments(versement_id)
                return
            if self._selected_is_legacy_credit():
                QMessageBox.information(
                    self,
                    "Crédit client",
                    "Ce Crédit client n'est pas lié à une facture. Ouvrez les détails du client pour le consulter.",
                )
                return
            QMessageBox.information(self, "Info", "Cette ligne n'est pas liÃ©e Ã  une facture.")
            return
        self._open_sale_payments(sale_id)

    def _open_selected_document(self, _row=None, _column=None):
        if self._selected_sale_id() or self._selected_versement_id():
            self._open_selected_sale_payments()
        else:
            self._open_selected_client_details()

    def _open_sale_payments(self, sale_id):
        from ui.widgets.sales.sales.payment_history_dialog import PaymentHistoryDialog
        PaymentHistoryDialog(int(sale_id), self.manager, parent=self).exec()

    def _open_versement_payments(self, versement_id):
        from ui.widgets.sales.sales.payment_history_dialog import PaymentHistoryDialog
        PaymentHistoryDialog(None, self.manager, parent=self, versement_id=int(versement_id)).exec()

    def _open_selected_client_details(self):
        no_item = self._selected_no_item()
        if no_item is None:
            return

        client_id = no_item.data(self.ROLE_CLIENT_ID)
        
        if not client_id:
            QMessageBox.warning(self, "Erreur", "Données du client introuvables.")
            return

        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Clients WHERE id = %s", (client_id,))
                client_data = cursor.fetchone()
                
            if client_data:
                from ui.dialogs.customer_detail_dialog import CustomerDetailDialog

                dlg = CustomerDetailDialog(
                    client_data,
                    self.manager,
                    parent=self,
                    can_correct_sales=self.can_correct_sales,
                )
                dlg.showMaximized()
                dlg.exec()
                self.load_excel_data(reset=True) 
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ouvrir les détails: {e}")
