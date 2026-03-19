# ui/widgets/sales/daily_sales_dialog.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QMessageBox, QLabel, QDialog, QCheckBox,
    QDateEdit, QLineEdit, QGroupBox, QFrame, QApplication
)
from PySide6.QtCore import Qt, QDate 
from PySide6.QtGui import QFont, QColor
import qtawesome as qta
from datetime import datetime

from ui.tools.invoice_generator import generate_invoice_pdf
from ui.tools.virtual_keyboard import VirtualKeyboardDialog

class DailySalesDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("📜 Historique des Ventes & Facturation")
        self.resize(1100, 650) 
        
        self.vkb = None # Initialize virtual keyboard instance
        
        # Apply the clean white background theme
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
        """)
        
        self.init_ui()
        self.load_sales()

    # Position the dialog at the top center of the screen
    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = 0  # 0 means top of the screen
        self.move(x, y)

    # Virtual Keyboard Handlers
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

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Top Section: Search Filters
        filters_box = QGroupBox("🔍 Filtres de Recherche")
        filters_box.setStyleSheet("""
            QGroupBox { 
                font-size: 14px; 
                font-weight: bold; 
                color: #2c3e50; 
                border: 1px solid #eee; 
                border-radius: 8px; 
                margin-top: 15px; 
                background-color: #f8f9fa;
            }
            QGroupBox::title { 
                subcontrol-origin: margin; 
                left: 15px; 
                padding: 0 5px; 
                color: #7f8c8d;
            }
        """)
        
        filters_layout = QHBoxLayout(filters_box)
        filters_layout.setContentsMargins(15, 25, 15, 15)
        filters_layout.setSpacing(15)
        
        # Shared style for input fields
        input_style = """
            QDateEdit, QLineEdit { 
                font-size: 14px; 
                padding: 8px; 
                border-radius: 8px; 
                border: 1px solid #e0e0e0; 
                background-color: #ffffff; 
                color: #2c3e50; 
            }
            QDateEdit:focus, QLineEdit:focus { 
                border: 2px solid #3498db; 
            }
            QDateEdit::drop-down {
                border: none;
                width: 20px;
            }
        """
        
        # Filter: From Date
        lbl_from = QLabel("Du :")
        lbl_from.setStyleSheet("color: #7f8c8d; font-weight: bold;")
        filters_layout.addWidget(lbl_from)
        
        self.date_from = QDateEdit(QDate.currentDate().addDays(-30)) 
        self.date_from.setCalendarPopup(True)
        self.date_from.setStyleSheet(input_style)
        filters_layout.addWidget(self.date_from)
        
        # Filter: To Date
        lbl_to = QLabel("Au :")
        lbl_to.setStyleSheet("color: #7f8c8d; font-weight: bold;")
        filters_layout.addWidget(lbl_to)
        
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setStyleSheet(input_style)
        filters_layout.addWidget(self.date_to)
        
        # Filter: Client Name
        lbl_client = QLabel("Client :")
        lbl_client.setStyleSheet("color: #7f8c8d; font-weight: bold;")
        filters_layout.addWidget(lbl_client)
        
        self.search_client = QLineEdit()
        self.search_client.setPlaceholderText("Nom du client...")
        self.search_client.setStyleSheet(input_style)
        self.search_client.textChanged.connect(self.load_sales) 
        filters_layout.addWidget(self.search_client)
        
        # Search Button
        btn_search = QPushButton(" Chercher")
        btn_search.setIcon(qta.icon("fa5s.search", color="white"))
        btn_search.setCursor(Qt.PointingHandCursor)
        btn_search.setStyleSheet("""
            QPushButton {
                background-color: #3498db; 
                color: white; 
                font-weight: bold; 
                border-radius: 8px; 
                padding: 8px 20px; 
                font-size: 14px;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_search.clicked.connect(self.load_sales)
        filters_layout.addWidget(btn_search)
        
        # Option to show discount on invoice
        self.chk_show_discount = QCheckBox(" Remise sur Facture")
        self.chk_show_discount.setChecked(True)
        self.chk_show_discount.setCursor(Qt.PointingHandCursor)
        self.chk_show_discount.setStyleSheet("font-size: 14px; font-weight: bold; color: #2980b9;")
        filters_layout.addWidget(self.chk_show_discount)
        
        layout.addWidget(filters_box)
        
        # Table Section
        self.table = QTableWidget(0, 8) 
        self.table.setHorizontalHeaderLabels(["N° Vente", "Date", "Heure", "Client", "Total Brut", "Payé", "Reste", "Actions"])
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.Fixed)
        self.table.setColumnWidth(7, 160) 
        
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setShowGrid(False) 
        self.table.verticalHeader().setVisible(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        
        self.table.setStyleSheet("""
            QTableWidget { 
                border: none; 
                background-color: white; 
                selection-background-color: #f0f0f0; 
                font-size: 14px;
                color: #2c3e50;
            }
            QTableWidget::item {
                border-bottom: 1px solid #f8f9fa;
                padding: 5px;
            }
            QHeaderView::section { 
                background-color: white; 
                color: #7f8c8d; 
                border: none; 
                border-bottom: 2px solid #eee; 
                font-weight: bold; 
                padding: 12px 10px; 
            }
        """)
        layout.addWidget(self.table)
        
        # Bottom Bar Frame
        bottom_frame = QFrame()
        bottom_frame.setStyleSheet("background-color: #f8f9fa; border-top: 1px solid #eee; border-radius: 8px;")
        bottom_frame.setFixedHeight(70)
        
        bottom_layout = QHBoxLayout(bottom_frame)
        bottom_layout.setContentsMargins(20, 10, 20, 10)
        bottom_layout.setSpacing(15)
        
        # Close Button
        btn_close = QPushButton("Fermer")
        btn_close.setFixedSize(120, 45)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: white; 
                border: 1px solid #dcdde1; 
                color: #7f8c8d; 
                border-radius: 8px; 
                font-weight: bold; 
                font-size: 14px;
            }
            QPushButton:hover { background-color: #f1f2f6; }
        """)
        btn_close.clicked.connect(self.reject)
        
        # Keyboard Button
        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedSize(120, 45)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("""
            QPushButton {
                background-color: #34495e; 
                color: white; 
                border-radius: 8px; 
                font-weight: bold; 
                font-size: 15px;
            }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        bottom_layout.addWidget(btn_close)
        bottom_layout.addWidget(btn_kb)
        bottom_layout.addStretch()
        
        layout.addWidget(bottom_frame)

        # Automatically reload data when dates change
        self.date_from.dateChanged.connect(self.load_sales)
        self.date_to.dateChanged.connect(self.load_sales)

    def load_sales(self):
        self.table.setRowCount(0)
        
        # Fetch filter values
        start_date = self.date_from.date().toString("yyyy-MM-dd")
        end_date = self.date_to.date().toString("yyyy-MM-dd")
        client_filter = self.search_client.text().strip().lower()
        
        sales = self.manager.sales.get_all_sales(start_date=start_date, end_date=end_date)
        
        row_idx = 0
        for sale in sales:
            client_name = sale.get('client_name') or 'Passager'
            
            # Apply client name search filter
            if client_filter and client_filter not in client_name.lower():
                continue
                
            self.table.insertRow(row_idx)
            self.table.setRowHeight(row_idx, 55) 
            
            it_id = QTableWidgetItem(f"#{sale['id']:05d}")
            it_id.setTextAlignment(Qt.AlignCenter)
            it_id.setForeground(QColor("#7f8c8d"))
            it_id.setFont(QFont("", 11, QFont.Bold))
            
            # Split date and time safely
            if hasattr(sale['sale_date'], 'strftime'):
                date_str = sale['sale_date'].strftime('%Y-%m-%d')
                time_str = sale['sale_date'].strftime('%H:%M')
            else:
                date_str = str(sale['sale_date']).split()[0]
                time_str = str(sale['sale_date']).split()[1][:5] if len(str(sale['sale_date']).split()) > 1 else ""

            it_date = QTableWidgetItem(date_str)
            it_date.setTextAlignment(Qt.AlignCenter)
            
            it_time = QTableWidgetItem(time_str)
            it_time.setTextAlignment(Qt.AlignCenter)
            it_time.setForeground(QColor("#95a5a6"))
            
            it_client = QTableWidgetItem(client_name)
            it_client.setFont(QFont("", 11, QFont.Bold))
            
            total = float(sale.get('final_amount') or 0)
            paid = float(sale.get('paid_amount') or 0)
            reste = max(0.0, total - paid) 
            
            it_total = QTableWidgetItem(f"{total:,.2f} DA")
            it_total.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_total.setFont(QFont("", 12, QFont.Bold))
            
            it_paid = QTableWidgetItem(f"{paid:,.2f} DA")
            it_paid.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_paid.setForeground(QColor("#27ae60")) 
            it_paid.setFont(QFont("", 12, QFont.Bold))

            it_reste = QTableWidgetItem(f"{reste:,.2f} DA")
            it_reste.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if reste > 0:
                it_reste.setForeground(QColor("#e74c3c")) 
            else:
                it_reste.setForeground(QColor("#bdc3c7")) 
            it_reste.setFont(QFont("", 12, QFont.Bold))
            
            self.table.setItem(row_idx, 0, it_id)
            self.table.setItem(row_idx, 1, it_date)
            self.table.setItem(row_idx, 2, it_time)
            self.table.setItem(row_idx, 3, it_client)
            self.table.setItem(row_idx, 4, it_total)
            self.table.setItem(row_idx, 5, it_paid)
            self.table.setItem(row_idx, 6, it_reste)
            
            # Action Buttons setup
            btn_widget = QWidget()
            btn_lay = QHBoxLayout(btn_widget)
            btn_lay.setContentsMargins(5, 5, 5, 5)
            btn_lay.setSpacing(8)
            
            # Print Invoice Button
            btn_print = QPushButton()
            btn_print.setIcon(qta.icon("fa5s.file-invoice", color="white"))
            btn_print.setFixedSize(38, 38)
            btn_print.setCursor(Qt.PointingHandCursor)
            btn_print.setStyleSheet("background-color: #34495e; border-radius: 8px;")
            btn_print.setToolTip("Facture (Invoice)")
            btn_print.clicked.connect(lambda checked=False, s_id=sale['id']: self.print_sale(s_id))

            # Receipt Button
            btn_receipt = QPushButton()
            btn_receipt.setIcon(qta.icon("fa5s.receipt", color="white"))
            btn_receipt.setFixedSize(38, 38)
            btn_receipt.setCursor(Qt.PointingHandCursor)
            btn_receipt.setStyleSheet("background-color: #27ae60; border-radius: 8px;")
            btn_receipt.setToolTip("Bon de Versement (Payment Receipt)")
            btn_receipt.clicked.connect(lambda checked=False, s_id=sale['id']: self.print_versement_bon(s_id))
            
            # Cancel/Return Button
            btn_retour = QPushButton()
            btn_retour.setIcon(qta.icon("fa5s.undo", color="white"))
            btn_retour.setFixedSize(38, 38)
            btn_retour.setCursor(Qt.PointingHandCursor)
            btn_retour.setStyleSheet("background-color: #e74c3c; border-radius: 8px;")
            btn_retour.setToolTip("Annuler la vente (Cancel Sale)")
            btn_retour.clicked.connect(lambda checked=False, s_id=sale['id']: self.retour_sale(s_id))
            
            btn_lay.addWidget(btn_print)
            btn_lay.addWidget(btn_receipt)
            btn_lay.addWidget(btn_retour)
            
            self.table.setCellWidget(row_idx, 7, btn_widget)
            row_idx += 1

    def print_sale(self, sale_id):
        details = self.manager.sales.get_sale_details(sale_id)
        if not details:
            QMessageBox.warning(self, "Erreur", "Détails introuvables.")
            return
            
        client_name = details.get('client_name') or 'Passager'
        total_brut = float(details.get('total_amount') or 0)
        discount = float(details.get('discount') or 0)
        net = float(details.get('final_amount') or 0)
        paid = float(details.get('paid_amount') or 0)
        remainder = max(0.0, net - paid)
        
        items = []
        remaining_paid = paid
        
        for row in details.get('items', []):
            sold_weight = float(row.get('sold_weight') or 0)
            sold_price = float(row.get('sold_price') or 0)
            
            if remaining_paid >= sold_price:
                allocated = sold_price
                remaining_paid -= sold_price
            else:
                allocated = remaining_paid
                remaining_paid = 0
                
            items.append({
                'name': row.get('item_name') or 'Article',
                'item_type': 'WEIGHT' if sold_weight > 0 else 'PIECE', 
                'cart_sold_weight': sold_weight,
                'cart_sold_qty': 1, 
                'cart_line_total': sold_price,
                'allocated_payment': allocated
            })
        
        show_disc = self.chk_show_discount.isChecked()
        generate_invoice_pdf(
            sale_id, client_name, items, total_brut, discount, net, paid, remainder, 
            show_discount=show_disc
        )

    def print_versement_bon(self, sale_id):
        details = self.manager.sales.get_sale_details(sale_id)
        if not details: return

        client_name = details.get('client_name') or 'Passager'
        net = float(details.get('final_amount') or 0)
        paid = float(details.get('paid_amount') or 0)
        reste = max(0.0, net - paid)

        if paid == 0:
            QMessageBox.information(self, "Information", "Aucun paiement n'a été effectué pour cette vente (0 DA).")
            return

        msg = f"""
        📜 BON DE VERSEMENT
        ---------------------------
        Vente N°: {sale_id:05d}
        Client: {client_name}
        Total Facture: {net:,.2f} DA
        Montant Versé: {paid:,.2f} DA
        ---------------------------
        Reste à payer: {reste:,.2f} DA
        """
        QMessageBox.information(self, "Bon de Versement", msg)

    def retour_sale(self, sale_id):
        reply = QMessageBox.question(self, "Annuler Vente", 
                                     f"Voulez-vous vraiment annuler la vente #{sale_id:05d} et remettre TOUS les articles en stock ?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            if self.manager.sales.delete_sale(sale_id):
                QMessageBox.information(self, "Succès", "La vente a été annulée et les articles retournés au stock avec succès.")
                self.load_sales()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible d'annuler la vente.")