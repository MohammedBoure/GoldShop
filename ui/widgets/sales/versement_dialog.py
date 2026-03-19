# ui/widgets/sales/versement_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QMessageBox, QDoubleSpinBox,
    QAbstractSpinBox, QWidget
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor
import qtawesome as qta

from ui.tools.virtual_numpad import VirtualNumpad

class VersementDialog(QDialog):
    def __init__(self, manager, client_id, session_info, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.client_id = client_id
        self.session_info = session_info
        
        self.client_data = None
        self.unpaid_items = []
        self.total_payment_received = 0.0
        
        self.setWindowTitle("Nouveau Versement (Acompte)")
        
        # --- التعديل هنا لضبط حجم الشاشة ---
        
        # الخيار الأول: فتح النافذة بحجم الشاشة (Maximized) مع إضافة زر التكبير/التصغير
        self.setWindowFlags(Qt.Dialog | Qt.WindowTitleHint | Qt.WindowCloseButtonHint | Qt.WindowMaximizeButtonHint)
        self.setWindowState(Qt.WindowMaximized) 
        
        # الخيار الثاني: وضع ملء الشاشة بالكامل (قم بإلغاء تعليق السطر التالي إذا أردت هذا الخيار)
        # self.showFullScreen() 
        
        # قم بمسح أو تعليق سطر self.resize(1000, 650) القديم
        # -----------------------------------
        
        self.setStyleSheet("""
            QDialog { background-color: #f4f7fa; border: 2px solid #2c3e50; }
            QTableWidget { font-size: 15px; background-color: white; border: 1px solid #dcdde1; border-radius: 6px; }
            QHeaderView::section { background-color: #ecf0f1; font-size: 14px; font-weight: bold; padding: 10px; color: #2c3e50; }
            QDoubleSpinBox { font-size: 16px; font-weight: bold; color: #2c3e50; border: 2px solid #bdc3c7; border-radius: 6px; padding: 5px; }
            QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: #f1f8ff; }
        """)
        
        self.init_ui()
        self.load_client_data()
        self.load_unpaid_items()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # --- Header Section ---
        header_frame = QFrame()
        header_frame.setStyleSheet("background-color: white; border-radius: 10px; border: 1px solid #bdc3c7;")
        header_layout = QHBoxLayout(header_frame)
        
        self.lbl_client_name = QLabel("Client: Chargement...")
        self.lbl_client_name.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50;")
        
        self.lbl_total_debt = QLabel("Dette Totale: 0.00 DA")
        self.lbl_total_debt.setStyleSheet("font-size: 20px; font-weight: bold; color: #c0392b;")
        
        header_layout.addWidget(self.lbl_client_name)
        header_layout.addStretch()
        header_layout.addWidget(self.lbl_total_debt)
        
        main_layout.addWidget(header_frame)

        # --- Payment Input Section ---
        payment_layout = QHBoxLayout()
        
        lbl_pay = QLabel("Montant du Versement :")
        lbl_pay.setStyleSheet("font-size: 18px; font-weight: bold;")
        
        self.btn_payment_amount = QPushButton("0.00 DA")
        self.btn_payment_amount.setFixedHeight(55)
        self.btn_payment_amount.setFixedWidth(250)
        self.btn_payment_amount.setCursor(Qt.PointingHandCursor)
        self.btn_payment_amount.setStyleSheet("""
            QPushButton {
                background-color: white; border: 2px solid #27ae60; border-radius: 8px;
                font-size: 22px; font-weight: bold; color: #27ae60; text-align: right; padding-right: 15px;
            }
            QPushButton:hover { background-color: #eafaf1; }
        """)
        self.btn_payment_amount.clicked.connect(self.open_payment_numpad)
        
        self.lbl_remaining_to_allocate = QLabel("Reste à allouer: 0.00 DA")
        self.lbl_remaining_to_allocate.setStyleSheet("font-size: 16px; font-weight: bold; color: #7f8c8d;")
        
        btn_auto_distribute = QPushButton(" 🔄 Distribution Auto")
        btn_auto_distribute.setFixedHeight(55)
        btn_auto_distribute.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 20px;")
        btn_auto_distribute.clicked.connect(self.auto_distribute)
        
        payment_layout.addWidget(lbl_pay)
        payment_layout.addWidget(self.btn_payment_amount)
        payment_layout.addSpacing(20)
        payment_layout.addWidget(self.lbl_remaining_to_allocate)
        payment_layout.addStretch()
        payment_layout.addWidget(btn_auto_distribute)
        
        main_layout.addLayout(payment_layout)

        # --- Table Section ---
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "ID Vente", "Article", "Prix Total", "Déjà Payé", "Reste à Payer", "Allouer", "Nouveau Statut"
        ])
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 150)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        
        self.table.verticalHeader().setDefaultSectionSize(60)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        
        main_layout.addWidget(self.table)

        # --- Bottom Buttons ---
        btn_layout = QHBoxLayout()
        
        btn_cancel = QPushButton("❌ Annuler")
        btn_cancel.setFixedHeight(50)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 30px;")
        btn_cancel.clicked.connect(self.reject)
        
        self.btn_validate = QPushButton("✅ Valider le Versement")
        self.btn_validate.setFixedHeight(50)
        self.btn_validate.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 30px;")
        self.btn_validate.clicked.connect(self.validate_versement)
        
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(self.btn_validate)
        
        main_layout.addLayout(btn_layout)
        
        self.spinboxes = []

    def load_client_data(self):
        try:
            user_data = self.manager.customers.get_customer_by_id(self.client_id)
            if user_data:
                self.lbl_client_name.setText(f"Client: {user_data.get('name', 'Inconnu')}")
        except Exception as e:
            print(f"Error loading client: {e}")

    def load_unpaid_items(self):
        # NOTE: You need to implement 'get_unpaid_items_for_client' in your manager classes.
        # It should return a list of dictionaries representing reserved items.
        try:
            # Example structure expected from backend:
            # self.unpaid_items = self.manager.sales.get_unpaid_items_for_client(self.client_id)
            
            # --- MOCK DATA FOR TESTING PURPOSES ---
            self.unpaid_items = [
                {'sale_id': 101, 'item_id': 1, 'name': 'Bague Or 18k', 'total_price': 50000, 'paid_amount': 20000},
                {'sale_id': 102, 'item_id': 2, 'name': 'Collier Diamant', 'total_price': 120000, 'paid_amount': 0}
            ]
            # -------------------------------------
            
            self.populate_table()
            self.calculate_total_debt()
        except Exception as e:
            print(f"Error loading unpaid items: {e}")

    def populate_table(self):
        self.table.setRowCount(len(self.unpaid_items))
        self.spinboxes = []
        
        for i, item in enumerate(self.unpaid_items):
            total_price = float(item.get('total_price', 0))
            paid_amount = float(item.get('paid_amount', 0))
            debt = total_price - paid_amount
            
            it_id = QTableWidgetItem(str(item.get('sale_id', '')))
            it_id.setTextAlignment(Qt.AlignCenter)
            
            it_name = QTableWidgetItem(item.get('name', 'Article'))
            it_name.setFont(QFont("", 11, QFont.Bold))
            
            it_total = QTableWidgetItem(f"{total_price:,.2f}")
            it_total.setTextAlignment(Qt.AlignCenter)
            
            it_paid = QTableWidgetItem(f"{paid_amount:,.2f}")
            it_paid.setTextAlignment(Qt.AlignCenter)
            it_paid.setForeground(QColor("#2980b9"))
            
            it_debt = QTableWidgetItem(f"{debt:,.2f}")
            it_debt.setTextAlignment(Qt.AlignCenter)
            it_debt.setFont(QFont("", 11, QFont.Bold))
            it_debt.setForeground(QColor("#c0392b"))
            
            # SpinBox for allocation
            spin = QDoubleSpinBox()
            spin.setRange(0, debt)
            spin.setDecimals(2)
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setAlignment(Qt.AlignCenter)
            spin.setFixedHeight(40)
            spin.valueChanged.connect(self.update_allocations)
            
            spin_cont = QWidget()
            spin_lay = QHBoxLayout(spin_cont)
            spin_lay.setContentsMargins(5, 5, 5, 5)
            spin_lay.addWidget(spin)
            self.spinboxes.append(spin)
            
            # Status label
            lbl_status = QLabel("RÉSERVÉ")
            lbl_status.setAlignment(Qt.AlignCenter)
            lbl_status.setStyleSheet("font-size: 12px; font-weight: bold; color: #e74c3c; background-color: #fadbd8; border-radius: 4px; padding: 4px;")
            
            self.table.setItem(i, 0, it_id)
            self.table.setItem(i, 1, it_name)
            self.table.setItem(i, 2, it_total)
            self.table.setItem(i, 3, it_paid)
            self.table.setItem(i, 4, it_debt)
            self.table.setCellWidget(i, 5, spin_cont)
            self.table.setCellWidget(i, 6, lbl_status)

    def calculate_total_debt(self):
        total = sum((float(item.get('total_price', 0)) - float(item.get('paid_amount', 0))) for item in self.unpaid_items)
        self.lbl_total_debt.setText(f"Dette Totale: {total:,.2f} DA")

    def open_payment_numpad(self):
        pad = VirtualNumpad("Montant Reçu", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted:
            val = pad.get_value()
            if val:
                self.total_payment_received = float(val)
                self.btn_payment_amount.setText(f"{self.total_payment_received:,.2f} DA")
                self.auto_distribute()

    def auto_distribute(self):
        remaining_payment = self.total_payment_received
        
        for i, item in enumerate(self.unpaid_items):
            total_price = float(item.get('total_price', 0))
            paid_amount = float(item.get('paid_amount', 0))
            debt = total_price - paid_amount
            
            spin = self.spinboxes[i]
            spin.blockSignals(True)
            
            if remaining_payment >= debt:
                spin.setValue(debt)
                remaining_payment -= debt
            else:
                spin.setValue(remaining_payment)
                remaining_payment = 0
                
            spin.blockSignals(False)
            
        self.update_allocations()

    def update_allocations(self):
        total_allocated = sum(spin.value() for spin in self.spinboxes)
        remaining = self.total_payment_received - total_allocated
        
        self.lbl_remaining_to_allocate.setText(f"Reste à allouer: {remaining:,.2f} DA")
        
        if abs(remaining) > 0.01:
            self.lbl_remaining_to_allocate.setStyleSheet("font-size: 16px; font-weight: bold; color: #c0392b;")
        else:
            self.lbl_remaining_to_allocate.setStyleSheet("font-size: 16px; font-weight: bold; color: #27ae60;")

        for i, item in enumerate(self.unpaid_items):
            total_price = float(item.get('total_price', 0))
            paid_amount = float(item.get('paid_amount', 0))
            debt = total_price - paid_amount
            allocated = self.spinboxes[i].value()
            
            lbl_status = self.table.cellWidget(i, 6)
            
            if abs(debt - allocated) < 0.01:
                lbl_status.setText("LIVRÉ")
                lbl_status.setStyleSheet("font-size: 12px; font-weight: bold; color: white; background-color: #27ae60; border-radius: 4px; padding: 4px;")
            else:
                lbl_status.setText("RÉSERVÉ")
                lbl_status.setStyleSheet("font-size: 12px; font-weight: bold; color: #e74c3c; background-color: #fadbd8; border-radius: 4px; padding: 4px;")

    def validate_versement(self):
        if self.total_payment_received <= 0:
            QMessageBox.warning(self, "Erreur", "Veuillez entrer un montant valide supérieur à 0.")
            return

        total_allocated = sum(spin.value() for spin in self.spinboxes)
        if abs(self.total_payment_received - total_allocated) > 0.01:
            QMessageBox.warning(self, "Erreur", "Vous devez allouer la totalité du montant reçu avant de valider.")
            return

        confirm = QMessageBox.question(self, "Confirmation", 
                                       f"Valider le versement de {self.total_payment_received:,.2f} DA ?",
                                       QMessageBox.Yes | QMessageBox.No)
        
        if confirm == QMessageBox.Yes:
            self.process_payment_in_db()

    def process_payment_in_db(self):
        # NOTE: Implement backend logic here
        try:
            for i, item in enumerate(self.unpaid_items):
                allocated_amount = self.spinboxes[i].value()
                if allocated_amount > 0:
                    # 1. Update the item's paid amount in the database
                    # 2. If fully paid, update status to 'LIVRÉ'
                    # Example:
                    # self.manager.sales.add_payment_to_item(item['sale_id'], item['item_id'], allocated_amount)
                    pass
            
            # 3. Add transaction to the cash box
            # self.manager.cash_box.add_transaction(
            #     location_id=self.session_info['location_id'], 
            #     currency_id=1, 
            #     amount=self.total_payment_received,
            #     transaction_type='VERSEMENT', 
            #     description=f"Versement Client {self.client_id}", 
            #     session_id=self.session_info['id']
            # )
            
            QMessageBox.information(self, "Succès", "Versement enregistré avec succès.")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur Base de Données", str(e))