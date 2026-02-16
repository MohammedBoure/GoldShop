# ui/widgets/finance/treasury_page.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QDialog, QFormLayout, 
    QComboBox, QDoubleSpinBox, QTextEdit, QMessageBox, QGroupBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

# --- نافذة التحويل (Transfer Dialog) ---
class TransferDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Transfert de Fonds (تحويل أموال)")
        self.setFixedWidth(400)
        self.setStyleSheet("background-color: white;")
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        
        self.combo_from = QComboBox() # من
        self.combo_to = QComboBox()   # إلى
        self.combo_currency = QComboBox() # العملة
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1000000000)
        self.spin_amount.setDecimals(2)
        
        self.txt_desc = QTextEdit()
        self.txt_desc.setPlaceholderText("Motif du transfert...")
        self.txt_desc.setMaximumHeight(50)
        
        # تعبئة البيانات
        self._load_data()
        
        form.addRow("De (Source):", self.combo_from)
        form.addRow("Vers (Destination):", self.combo_to)
        form.addRow("Devise:", self.combo_currency)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Note:", self.txt_desc)
        
        layout.addLayout(form)
        
        btn_ok = QPushButton("Valider")
        btn_ok.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px;")
        btn_ok.clicked.connect(self.validate)
        layout.addWidget(btn_ok)

    def _load_data(self):
        # المواقع
        locs = self.manager.treasury.get_all_locations()
        for loc in locs:
            item_text = f"{loc['name']} ({loc['type']})"
            self.combo_from.addItem(item_text, loc['id'])
            self.combo_to.addItem(item_text, loc['id'])
        
        # العملات
        currs = self.manager.currencies.get_all_currencies()
        for c in currs:
            self.combo_currency.addItem(c['code'], c['id'])

    def validate(self):
        if self.combo_from.currentData() == self.combo_to.currentData():
            QMessageBox.warning(self, "Erreur", "La source et la destination doivent être différentes.")
            return
        if self.spin_amount.value() <= 0:
            QMessageBox.warning(self, "Erreur", "Montant invalide.")
            return
        
        self.accept()

    def get_data(self):
        return {
            'from_id': self.combo_from.currentData(),
            'to_id': self.combo_to.currentData(),
            'curr_id': self.combo_currency.currentData(),
            'amount': self.spin_amount.value(),
            'desc': self.txt_desc.toPlainText()
        }

# --- نافذة الإضافة/السحب المباشر (Direct Operation) ---
class DirectOpDialog(QDialog):
    def __init__(self, manager, op_type='IN', parent=None):
        super().__init__(parent)
        self.manager = manager
        self.op_type = op_type # 'IN' (Alimentation) or 'OUT' (Retrait)
        title = "Alimentation Caisse/Coffre" if op_type == 'IN' else "Retrait Exceptionnel"
        self.setWindowTitle(title)
        self.setFixedWidth(400)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        
        self.combo_loc = QComboBox() # أي صندوق؟
        self.combo_curr = QComboBox()
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1000000000); self.spin_amount.setDecimals(2)
        self.txt_desc = QTextEdit(); self.txt_desc.setMaximumHeight(50)
        
        # Load
        locs = self.manager.treasury.get_all_locations()
        for l in locs: self.combo_loc.addItem(l['name'], l['id'])
        currs = self.manager.currencies.get_all_currencies()
        for c in currs: self.combo_curr.addItem(c['code'], c['id'])
        
        form.addRow("Emplacement:", self.combo_loc)
        form.addRow("Devise:", self.combo_curr)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Motif:", self.txt_desc)
        
        layout.addLayout(form)
        btn = QPushButton("Confirmer")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn)

    def get_data(self):
        return {
            'loc_id': self.combo_loc.currentData(),
            'curr_id': self.combo_curr.currentData(),
            'amount': self.spin_amount.value(),
            'desc': self.txt_desc.toPlainText()
        }

# --- الواجهة الرئيسية (Main View) ---
class TreasuryPageView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        
        # 1. Header & Actions
        header_layout = QHBoxLayout()
        title = QLabel("Gestion Globale de la Trésorerie")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50;")
        
        btn_transfer = QPushButton("Nouveau Transfert (تحويل)")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setStyleSheet("background-color: #2980b9; color: white; padding: 8px 15px; font-weight: bold;")
        btn_transfer.clicked.connect(self.open_transfer)
        
        btn_add = QPushButton("Alimentation (إضافة مال)")
        btn_add.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        btn_add.setStyleSheet("background-color: #27ae60; color: white; padding: 8px 15px; font-weight: bold;")
        btn_add.clicked.connect(lambda: self.open_direct_op('IN'))

        btn_sub = QPushButton("Retrait (إنقاص مال)")
        btn_sub.setIcon(qta.icon("fa5s.minus-circle", color="white"))
        btn_sub.setStyleSheet("background-color: #c0392b; color: white; padding: 8px 15px; font-weight: bold;")
        btn_sub.clicked.connect(lambda: self.open_direct_op('OUT'))
        
        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(btn_transfer)
        header_layout.addWidget(btn_add)
        header_layout.addWidget(btn_sub)
        
        layout.addLayout(header_layout)
        
        # 2. Table of Balances (مصفوفة الأرصدة)
        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setStyleSheet("QTableWidget { font-size: 14px; }")
        
        layout.addWidget(self.table)
        
        # 3. Refresh Button
        btn_refresh = QPushButton("Actualiser les soldes")
        btn_refresh.clicked.connect(self.load_data)
        layout.addWidget(btn_refresh)
        
        self.load_data()

    def load_data(self):
        # 1. جلب حالة الخزينة (كل المواقع وكل العملات)
        data = self.manager.cash_box.get_treasury_status()
        if not data: return
        
        # تحديد الأعمدة ديناميكياً بناءً على العملات الموجودة
        # نجمع كل رموز العملات
        all_currencies = set()
        for loc in data:
            all_currencies.update(loc['balances'].keys())
        sorted_currencies = sorted(list(all_currencies)) # ['DZD', 'EUR', 'USD'...]
        
        # إعداد الجدول
        cols = ["Emplacement", "Type"] + sorted_currencies
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        
        self.table.setRowCount(0)
        
        for row_idx, loc in enumerate(data):
            self.table.insertRow(row_idx)
            
            # Name
            name_item = QTableWidgetItem(loc['name'])
            name_item.setFont(QFont("Segoe UI", 10, QFont.Bold))
            self.table.setItem(row_idx, 0, name_item)
            
            # Type
            type_item = QTableWidgetItem("COFFRE" if loc['type'] == 'SAFE' else "CAISSE")
            if loc['type'] == 'SAFE': type_item.setForeground(QColor("#e67e22"))
            else: type_item.setForeground(QColor("#2980b9"))
            self.table.setItem(row_idx, 1, type_item)
            
            # Balances columns
            for i, curr_code in enumerate(sorted_currencies):
                bal = loc['balances'].get(curr_code, 0.0)
                bal_item = QTableWidgetItem(f"{bal:,.2f}")
                bal_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                
                if bal < 0: bal_item.setForeground(QColor("red"))
                elif bal > 0: bal_item.setForeground(QColor("green"))
                
                self.table.setItem(row_idx, 2 + i, bal_item)

    def open_transfer(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            d = dlg.get_data()
            success = self.manager.cash_box.transfer_funds(
                d['from_id'], d['to_id'], d['curr_id'], d['amount'], d['desc'], 1 # User ID 1 for now
            )
            if success:
                QMessageBox.information(self, "Succès", "Transfert effectué.")
                self.load_data()
            else:
                QMessageBox.critical(self, "Erreur", "Echec du transfert.")

    def open_direct_op(self, op_type):
        dlg = DirectOpDialog(self.manager, op_type, self)
        if dlg.exec():
            d = dlg.get_data()
            # مبلغ موجب للدخول، سالب للخروج
            amount = d['amount'] if op_type == 'IN' else -d['amount']
            trans_type = 'DEPOSIT' if op_type == 'IN' else 'WITHDRAWAL'
            
            self.manager.cash_box.add_transaction(
                location_id=d['loc_id'],
                currency_id=d['curr_id'],
                amount=amount,
                transaction_type=trans_type,
                description=d['desc']
            )
            self.load_data()
            QMessageBox.information(self, "Succès", "Opération enregistrée.")