# ui/widgets/finance/cashbox_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QDateEdit,
    QDialog, QDialogButtonBox, QTextEdit, QSizePolicy  # <--- تمت إضافة QSizePolicy هنا
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

# ============================================================
# 1. بطاقات الإحصائيات (KPI Cards)
# ============================================================
class CompactStatCard(QFrame):
    def __init__(self, title, value, icon_char, color="#007572"):
        super().__init__()
        self.setFixedSize(300, 100) 
        
        # --- تصحيح الخطأ هنا ---
        # استخدام QSizePolicy.Fixed عمودياً و QSizePolicy.Expanding أفقياً (أو العكس حسب الرغبة)
        # القيمة 2 تعني Minimum (أو Expanding حسب السياق القديم) و 0 تعني Fixed
        # هنا سنجعلها ثابتة عمودياً وتتمدد أفقياً لتملأ المكان
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        self.setStyleSheet(f"""
            QFrame {{ background-color: white; border-radius: 10px; border: 1px solid #eef2f5; }}
            QFrame:hover {{ border: 1px solid {color}; background-color: #fcfdfd; }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        
        text_side = QVBoxLayout()
        lbl_title = QLabel(title.upper())
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 10px; font-weight: 700; border:none;")
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 800; border:none;")
        text_side.addWidget(lbl_title)
        text_side.addWidget(self.lbl_value)
        text_side.addStretch()
        
        icon_circle = QLabel(icon_char)
        icon_circle.setFixedSize(45, 45)
        icon_circle.setAlignment(Qt.AlignCenter)
        icon_circle.setStyleSheet(f"background-color: {color}15; border-radius: 22px; font-size: 20px; color: {color}; border:none;")
        
        layout.addLayout(text_side)
        layout.addWidget(icon_circle)

# ============================================================
# 2. نافذة التحويل (Transfer Dialog)
# ============================================================
class TransferDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Transfert de Fonds")
        self.setFixedWidth(400)
        self.setStyleSheet("background-color: white;")
        
        layout = QVBoxLayout(self)
        form = QFormLayout()
        
        self.combo_source = QComboBox()
        self.combo_dest = QComboBox()
        self._load_locations()
        
        self.combo_currency = QComboBox()
        self._load_currencies()
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setStyleSheet("font-size: 14px; font-weight: bold; color: #e67e22;")
        
        self.txt_desc = QTextEdit()
        self.txt_desc.setPlaceholderText("Motif (ex: Versement fin de journée)")
        self.txt_desc.setMaximumHeight(50)

        form.addRow("De (Source):", self.combo_source)
        form.addRow("Vers (Destination):", self.combo_dest)
        form.addRow("Devise:", self.combo_currency)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Note:", self.txt_desc)
        
        layout.addLayout(form)
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _load_locations(self):
        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
            for l in locs:
                icon = "🔒" if l['type'] == 'SAFE' else "📦"
                item_text = f"{icon} {l['name']}"
                self.combo_source.addItem(item_text, l['id'])
                self.combo_dest.addItem(item_text, l['id'])
            
            if self.combo_dest.count() > 1:
                self.combo_dest.setCurrentIndex(1)
        except: pass

    def _load_currencies(self):
        try:
            currs = self.manager.currencies.get_all_currencies()
            for c in currs:
                self.combo_currency.addItem(c['code'], c['id'])
        except: pass

    def validate(self):
        if self.spin_amount.value() <= 0:
            QMessageBox.warning(self, "Erreur", "Montant invalide.")
            return
        if self.combo_source.currentData() == self.combo_dest.currentData():
            QMessageBox.warning(self, "Erreur", "Source et Destination identiques.")
            return
        self.accept()

    def get_data(self):
        return {
            'src_id': self.combo_source.currentData(),
            'dest_id': self.combo_dest.currentData(),
            'currency_id': self.combo_currency.currentData(),
            'amount': self.spin_amount.value(),
            'desc': self.txt_desc.toPlainText().strip()
        }

# ============================================================
# 3. نافذة العمليات اليدوية (Encaissement/Décaissement)
# ============================================================
class TransactionDialog(QDialog):
    def __init__(self, manager, t_type='IN', default_loc_id=None, default_curr_id=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        title = "Encaissement (Entrée)" if t_type == 'IN' else "Décaissement (Sortie)"
        self.setWindowTitle(title)
        self.setFixedWidth(350)
        self.setStyleSheet("background-color: white;")
        
        layout = QVBoxLayout(self)
        form = QFormLayout()
        
        self.combo_loc = QComboBox()
        self._load_locations(default_loc_id)
        
        self.combo_currency = QComboBox()
        self._load_currencies(default_curr_id)
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(2)
        color = '#27ae60' if t_type=='IN' else '#c0392b'
        self.spin_amount.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {color};")
        self.spin_amount.setFocus()
        
        self.txt_desc = QTextEdit()
        self.txt_desc.setPlaceholderText("Motif...")
        self.txt_desc.setMaximumHeight(60)
        
        form.addRow("Emplacement:", self.combo_loc)
        form.addRow("Devise:", self.combo_currency)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Description:", self.txt_desc)
        
        layout.addLayout(form)
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _load_locations(self, default_id):
        self.combo_loc.clear()
        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
            for l in locs:
                icon = "🔒" if l['type'] == 'SAFE' else "🖥️"
                self.combo_loc.addItem(f"{icon} {l['name']}", l['id'])
            
            if default_id:
                idx = self.combo_loc.findData(default_id)
                if idx >= 0: self.combo_loc.setCurrentIndex(idx)
        except: pass

    def _load_currencies(self, default_id):
        self.combo_currency.clear()
        try:
            currs = self.manager.currencies.get_all_currencies()
            for c in currs: 
                self.combo_currency.addItem(c['code'], c['id'])
            
            if default_id:
                idx = self.combo_currency.findData(default_id)
                if idx >= 0: self.combo_currency.setCurrentIndex(idx)
        except: pass

    def get_data(self):
        return {
            'amount': self.spin_amount.value(),
            'desc': self.txt_desc.toPlainText().strip(),
            'currency_id': self.combo_currency.currentData(),
            'location_id': self.combo_loc.currentData()
        }

# ============================================================
# 4. الواجهة الرئيسية (CashBoxView)
# ============================================================
class CashBoxView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        # أ. شريط الفلترة
        filter_frame = QFrame()
        filter_frame.setStyleSheet("background-color: #f8f9fa; border: 1px solid #dcdde1; border-radius: 6px;")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(10, 5, 10, 5)

        filter_layout.addWidget(QLabel("<b>Afficher pour :</b>"))
        
        self.combo_filter_loc = QComboBox()
        self.combo_filter_loc.setMinimumWidth(150)
        self.combo_filter_loc.currentIndexChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.combo_filter_loc)

        self.combo_filter_curr = QComboBox()
        self.combo_filter_curr.setMinimumWidth(100)
        self.combo_filter_curr.currentIndexChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.combo_filter_curr)

        filter_layout.addStretch()
        
        filter_layout.addWidget(QLabel("Période:"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_from.dateChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.date_from)
        
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.date_to)

        btn_refresh = QPushButton()
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.clicked.connect(self.refresh_all_data)
        filter_layout.addWidget(btn_refresh)

        layout.addWidget(filter_frame)

        # ب. بطاقات KPIs
        stats_container = QWidget(); stats_container.setFixedHeight(110)
        stats_layout = QHBoxLayout(stats_container); stats_layout.setContentsMargins(0,0,0,0)
        
        self.card_balance = CompactStatCard("SOLDE ACTUEL", "---", "💰", "#2980b9")
        self.card_in = CompactStatCard("TOTAL ENTRÉES", "---", "📥", "#27ae60")
        self.card_out = CompactStatCard("TOTAL SORTIES", "---", "📤", "#c0392b")
        
        stats_layout.addWidget(self.card_balance)
        stats_layout.addWidget(self.card_in)
        stats_layout.addWidget(self.card_out)
        layout.addWidget(stats_container)

        # ج. أزرار الإجراءات
        action_layout = QHBoxLayout()
        
        btn_in = QPushButton("Encaissement (Entrée)")
        btn_in.setIcon(qta.icon("fa5s.plus", color="white"))
        btn_in.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px;")
        btn_in.clicked.connect(lambda: self.add_manual_transaction('IN'))
        
        btn_out = QPushButton("Décaissement (Sortie)")
        btn_out.setIcon(qta.icon("fa5s.minus", color="white"))
        btn_out.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px;")
        btn_out.clicked.connect(lambda: self.add_manual_transaction('OUT'))
        
        btn_transfer = QPushButton("Transfert Interne")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px;")
        btn_transfer.clicked.connect(self.open_transfer_dialog)

        action_layout.addWidget(btn_in)
        action_layout.addWidget(btn_out)
        action_layout.addWidget(btn_transfer)
        action_layout.addStretch()
        
        layout.addLayout(action_layout)

        # د. الجدول
        self.table = QTableWidget()
        cols = ["ID", "Date", "Type", "Emplacement", "Devise", "Montant", "Description"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)
        
        self.load_combos()

    def load_combos(self):
        self.combo_filter_loc.blockSignals(True)
        self.combo_filter_loc.clear()
        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
            for l in locs:
                icon = "🔒" if l['type'] == 'SAFE' else "🖥️"
                self.combo_filter_loc.addItem(f"{icon} {l['name']}", l['id'])
        except: pass
        self.combo_filter_loc.blockSignals(False)

        self.combo_filter_curr.blockSignals(True)
        self.combo_filter_curr.clear()
        try:
            currs = self.manager.currencies.get_all_currencies()
            for c in currs:
                self.combo_filter_curr.addItem(c['code'], c)
        except: pass
        self.combo_filter_curr.blockSignals(False)
        
        self.refresh_all_data()

    def refresh_all_data(self):
        loc_id = self.combo_filter_loc.currentData()
        curr_data = self.combo_filter_curr.currentData()
        
        if not loc_id or not curr_data: return
        
        curr_id = curr_data['id']
        curr_symbol = curr_data['symbol'] or curr_data['code']
        
        balance = self.manager.cash_box.get_balance(location_id=loc_id, currency_id=curr_id)
        self.card_balance.lbl_value.setText(f"{balance:,.2f} {curr_symbol}")
        
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        
        try:
            trans = self.manager.cash_box.get_history(location_id=loc_id, start_date=d_from, end_date=d_to)
            
            self.table.setRowCount(0)
            total_in = 0.0
            total_out = 0.0
            
            for row, t in enumerate(trans):
                if t['currency_id'] != curr_id:
                    continue
                    
                self.table.insertRow(self.table.rowCount())
                curr_row = self.table.rowCount() - 1
                
                self.table.setItem(curr_row, 0, QTableWidgetItem(str(t['id'])))
                self.table.setItem(curr_row, 1, QTableWidgetItem(str(t['transaction_date'])))
                
                t_type = t['transaction_type']
                typ_item = QTableWidgetItem(t_type)
                amt = float(t['amount'])
                
                # تلوين وحساب
                if 'IN' in t_type or 'SALE' in t_type or 'DEPOSIT' in t_type:
                    typ_item.setForeground(QColor("green"))
                    if amt > 0: total_in += amt
                elif 'OUT' in t_type or 'WITHDRAWAL' in t_type or 'EXPENSE' in t_type:
                    typ_item.setForeground(QColor("red"))
                    if amt < 0: total_out += abs(amt)
                
                self.table.setItem(curr_row, 2, typ_item)
                
                loc_name = self.combo_filter_loc.currentText()
                self.table.setItem(curr_row, 3, QTableWidgetItem(loc_name))
                self.table.setItem(curr_row, 4, QTableWidgetItem(t['currency_code']))
                
                amt_item = QTableWidgetItem(f"{amt:,.2f}")
                amt_item.setFont(QFont("Arial", 10, QFont.Bold))
                self.table.setItem(curr_row, 5, amt_item)
                
                self.table.setItem(curr_row, 6, QTableWidgetItem(t['description']))

            self.card_in.lbl_value.setText(f"{total_in:,.2f} {curr_symbol}")
            self.card_out.lbl_value.setText(f"{total_out:,.2f} {curr_symbol}")
            
        except Exception as e:
            print(f"Error refreshing cashbox view: {e}")

    def add_manual_transaction(self, t_type):
        def_loc = self.combo_filter_loc.currentData()
        def_curr = self.combo_filter_curr.currentData()
        def_curr_id = def_curr['id'] if def_curr else None
        
        dlg = TransactionDialog(self.manager, t_type, def_loc, def_curr_id, self)
        if dlg.exec():
            data = dlg.get_data()
            
            raw_amount = data['amount']
            final_amount = raw_amount if t_type == 'IN' else -raw_amount
            trans_type = 'DEPOSIT' if t_type == 'IN' else 'WITHDRAWAL'
            
            self.manager.cash_box.add_transaction(
                location_id=data['location_id'],
                currency_id=data['currency_id'],
                amount=final_amount,
                transaction_type=trans_type,
                description=data['desc']
            )
            
            QMessageBox.information(self, "Succès", "Opération enregistrée.")
            self.refresh_all_data()

    def open_transfer_dialog(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            data = dlg.get_data()
            # استخدام from_loc_id لتطابق مع Manager
            success = self.manager.cash_box.transfer_funds(
                from_loc_id=data['src_id'],
                to_loc_id=data['dest_id'],
                currency_id=data['currency_id'],
                amount=data['amount'],
                user_id=1,
                description=data['desc']
            )
            
            if success:
                QMessageBox.information(self, "Succès", "Transfert effectué avec succès.")
                self.refresh_all_data()
            else:
                QMessageBox.critical(self, "Erreur", "Echec du transfert.")