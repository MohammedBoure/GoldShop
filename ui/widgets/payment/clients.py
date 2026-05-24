# ui/widgets/payment/clients.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QLabel, QAbstractItemView, QMessageBox, QScroller, QMenu, QComboBox, QDateEdit
)
from PySide6.QtGui import QFont, QColor
from PySide6.QtCore import Qt, QTimer, QDate

import qtawesome as qta
from ui.deferred_loading import defer_initial_load

class ClientExcelTab(QWidget):
    ROLE_CLIENT_ID = Qt.UserRole
    ROLE_SALE_ID = Qt.UserRole + 1
    ROLE_PAYMENT_ID = Qt.UserRole + 2
    ROLE_RECORD_TYPE = Qt.UserRole + 3

    def __init__(self, manager, current_user=None, can_correct_sales=False):
        super().__init__()
        self.manager = manager
        self.current_user = current_user or {}
        self.can_correct_sales = bool(can_correct_sales)
        
        self.current_offset = 0
        self.page_limit = 50
        self.is_loading = False
        self.has_more_data = True
        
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
        self.search_bar.setPlaceholderText("🔍 Rechercher par nom, facture ou VRS...")
        self.search_bar.setFixedHeight(45)
        self.search_bar.setStyleSheet("font-size: 15px; padding: 5px 10px; border: 1px solid #bdc3c7; border-radius: 6px;")
        self.search_bar.textChanged.connect(lambda: self.search_timer.start())
        top_bar.addWidget(self.search_bar)

        self.combo_debt = QComboBox()
        self.combo_debt.setFixedHeight(45)
        self.combo_debt.addItems(["Toutes les opérations", "Avec Reste (Dettes)", "Soldé (Payé)"])
        self.combo_debt.setStyleSheet("font-size: 14px; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 6px; padding: 5px;")
        self.combo_debt.currentIndexChanged.connect(lambda: self.load_excel_data(reset=True))
        top_bar.addWidget(self.combo_debt)
        
        self.combo_type = QComboBox()
        self.combo_type.setFixedHeight(45)
        self.combo_type.addItems(["Tous les types", "Achats Produits", "Versements Libres"])
        self.combo_type.setStyleSheet("font-size: 14px; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 6px; padding: 5px;")
        self.combo_type.currentIndexChanged.connect(lambda: self.load_excel_data(reset=True))
        top_bar.addWidget(self.combo_type)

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

        self.btn_sale_payments = QPushButton(" Versements Facture")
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

        date_bar.addWidget(lbl_date_filter)
        date_bar.addWidget(self.date_start)
        date_bar.addWidget(QLabel(" au "))
        date_bar.addWidget(self.date_end)
        date_bar.addStretch()
        
        root.addLayout(date_bar)

        # ── Excel Table ──
        self.tbl = QTableWidget(0, 11)
        self.tbl.setHorizontalHeaderLabels([
            "N° Document", "Type", "Nom", "Dates", "Objets", "Poids (g)",
            "Prix (DA)", "Vers (DA)", "Reste (DA)", "Reste (g)", "Observation"
        ])
        
        header = self.tbl.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(9, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(10, QHeaderView.Stretch)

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
        self.tbl.cellDoubleClicked.connect(self._open_selected_client_details)

        self.tbl.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tbl.customContextMenuRequested.connect(self._show_context_menu)
        
        root.addWidget(self.tbl, stretch=1)
        
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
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
        
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { font-size: 14px; background-color: white; border: 1px solid #bdc3c7; }
            QMenu::item { padding: 8px 25px; }
            QMenu::item:selected { background-color: #3498db; color: white; }
        """)
        
        action_details = menu.addAction(qta.icon("fa5s.folder-open", color="#2980b9"), "Ouvrir les Détails Client")
        action_sale_payments = None
        if sale_id:
            action_sale_payments = menu.addAction(qta.icon("fa5s.list-ul", color="#0f8f83"), "Voir Versements Facture")
        action_correct = None
        if self.can_correct_sales and sale_id:
            menu.addSeparator()
            action_correct = menu.addAction(qta.icon("fa5s.wrench", color="#e74c3c"), "Correction Avancée (Admin)")
        
        action = menu.exec(self.tbl.viewport().mapToGlobal(pos))
        
        if action == action_details:
            self._open_selected_client_details()
        elif action_sale_payments and action == action_sale_payments:
            self._open_sale_payments(sale_id)
        elif action_correct and action == action_correct:
            self._open_correction_dialog(sale_id)

    def _open_correction_dialog(self, sale_id):
        if not self.can_correct_sales:
            QMessageBox.warning(self, "Accès refusé", "Cette correction est réservée à l'administration.")
            return
        if not sale_id:
            QMessageBox.warning(self, "Erreur", "Aucune facture liée à cette ligne.")
            return
        from .correction_dialog import SaleCorrectionDialog

        dlg = SaleCorrectionDialog(sale_id, self.manager, self)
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
            
        if not self.has_more_data or self.is_loading:
            return

        self.is_loading = True
        search_term = self.search_bar.text().strip()
        
        debt_status_map = {0: "ALL", 1: "WITH_DEBT", 2: "PAID"}
        type_map = {0: "ALL", 1: "PRODUCT", 2: "FREE"}
        
        d_status = debt_status_map.get(self.combo_debt.currentIndex(), "ALL")
        p_type = type_map.get(self.combo_type.currentIndex(), "ALL")
        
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
                offset=self.current_offset
            )
            
            if not transactions:
                self.has_more_data = False
            else:
                self.tbl.setUpdatesEnabled(False)
                try:
                    self._append_data_to_table(transactions)
                finally:
                    self.tbl.setUpdatesEnabled(True)
                self.current_offset += self.page_limit
                if len(transactions) < self.page_limit:
                    self.has_more_data = False

        except Exception as e:
            import logging
            logging.error(f"Error loading lazy data: {e}")
        finally:
            self.is_loading = False

    def _append_data_to_table(self, data):
        start_row = self.tbl.rowCount()
        self.tbl.setRowCount(start_row + len(data))
        
        for i, t in enumerate(data):
            row = start_row + i
            
            record_type = t.get('record_type') or 'SALE'
            sale_id = t.get('sale_id')
            if record_type == 'SALE' and not sale_id:
                sale_id = t.get('NO')

            it_no = QTableWidgetItem(str(t.get('NO', '')))
            it_no.setData(self.ROLE_CLIENT_ID, t.get('client_id'))
            it_no.setData(self.ROLE_SALE_ID, sale_id)
            it_no.setData(self.ROLE_PAYMENT_ID, t.get('payment_id'))
            it_no.setData(self.ROLE_RECORD_TYPE, record_type)
            self.tbl.setItem(row, 0, it_no)

            type_text = "Vente" if record_type == 'SALE' else "Versement"
            it_type = QTableWidgetItem(type_text)
            it_type.setTextAlignment(Qt.AlignCenter)
            it_type.setFont(QFont("", -1, QFont.Bold))
            it_type.setForeground(QColor("#2980b9") if record_type == 'SALE' else QColor("#0f8f83"))
            self.tbl.setItem(row, 1, it_type)
            
            self.tbl.setItem(row, 2, QTableWidgetItem(t.get('Nom') or 'Inconnu'))
            
            date_val = t.get('Dates')
            date_str = date_val.strftime("%Y-%m-%d") if hasattr(date_val, 'strftime') else str(date_val or '')
            self.tbl.setItem(row, 3, QTableWidgetItem(date_str))
            
            self.tbl.setItem(row, 4, QTableWidgetItem(t.get('Objets') or ''))
            
            poids_val = t.get('Poids') or t.get('poids') or t.get('poids_g') or t.get('poids_verse') or 0
            poids = float(poids_val)
            
            it_poids = QTableWidgetItem(f"{poids:.2f}")
            it_poids.setTextAlignment(Qt.AlignCenter)
            self.tbl.setItem(row, 5, it_poids)
            
            prix = float(t.get('Prix') or 0)
            it_prix = QTableWidgetItem(f"{prix:,.2f}")
            it_prix.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tbl.setItem(row, 6, it_prix)
            
            vers = float(t.get('Vers') or 0)
            it_vers = QTableWidgetItem(f"{vers:,.2f}")
            it_vers.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_vers.setForeground(QColor("#27ae60"))
            self.tbl.setItem(row, 7, it_vers)

            reste_da = float(t.get('Reste_DA') or t.get('reste_da') or 0.0)
            it_reste_da = QTableWidgetItem(f"{reste_da:,.2f}")
            it_reste_da.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_reste_da.setForeground(QColor("#c0392b") if reste_da > 0.05 else QColor("#7f8c8d"))
            it_reste_da.setFont(QFont("", -1, QFont.Bold))
            self.tbl.setItem(row, 8, it_reste_da)
            
            reste_g = float(t.get('Reste_g') or t.get('reste_g') or 0.0)
            it_reste = QTableWidgetItem(f"{reste_g:.2f}")
            it_reste.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_reste.setForeground(QColor("#c0392b") if reste_g > 0.005 else QColor("#7f8c8d"))
            it_reste.setFont(QFont("", -1, QFont.Bold))
            self.tbl.setItem(row, 9, it_reste)
            
            etat = str(t.get('Etat') or '')
            observation = str(t.get('Observation') or '')
            status_prefix = f"[{etat}] " if etat else ""
            self.tbl.setItem(row, 10, QTableWidgetItem(status_prefix + observation))

    def _on_selection_changed(self):
        has_selection = len(self.tbl.selectedItems()) > 0
        self.btn_details.setEnabled(has_selection)
        self.btn_sale_payments.setEnabled(bool(self._selected_sale_id()))

    def _selected_sale_id(self):
        current_row = self.tbl.currentRow()
        if current_row < 0:
            return None
        no_item = self.tbl.item(current_row, 0)
        return no_item.data(self.ROLE_SALE_ID) if no_item else None

    def _open_selected_sale_payments(self):
        sale_id = self._selected_sale_id()
        if not sale_id:
            QMessageBox.information(self, "Info", "Cette ligne n'est pas liÃ©e Ã  une facture.")
            return
        self._open_sale_payments(sale_id)

    def _open_sale_payments(self, sale_id):
        from ui.widgets.sales.sales.payment_history_dialog import PaymentHistoryDialog
        PaymentHistoryDialog(int(sale_id), self.manager, parent=self).exec()

    def _open_selected_client_details(self):
        current_row = self.tbl.currentRow()
        if current_row < 0: return
        
        client_id = self.tbl.item(current_row, 0).data(self.ROLE_CLIENT_ID)
        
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

                dlg = CustomerDetailDialog(client_data, self.manager, parent=self)
                dlg.showMaximized()
                dlg.exec()
                self.load_excel_data(reset=True) 
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ouvrir les détails: {e}")
