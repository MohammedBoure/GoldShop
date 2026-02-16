# ui/widgets/services/artisans_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QSplitter, QLabel, QFrame, QDialog, QComboBox, QDoubleSpinBox, QDialogButtonBox
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor
import qtawesome as qta
import datetime

# ============================================================
# نافذة الدفع للحرفي (جديدة)
# ============================================================
class ArtisanPaymentDialog(QDialog):
    def __init__(self, artisan_name, balance_due, locations, currencies, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Payer Artisan: {artisan_name}")
        self.setFixedWidth(350)
        
        layout = QVBoxLayout(self)
        
        # عرض المبلغ المستحق حالياً
        lbl_info = QLabel(f"Dette Actuelle: {balance_due:,.2f} DA")
        lbl_info.setStyleSheet("font-weight: bold; color: #c0392b; font-size: 14px; margin-bottom: 10px;")
        lbl_info.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_info)

        form = QFormLayout()
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 10000000)
        self.spin_amount.setSuffix(" DA")
        self.spin_amount.setValue(balance_due if balance_due > 0 else 0) # اقتراح دفع كامل الدين
        
        self.combo_source = QComboBox()
        for loc in locations:
            self.combo_source.addItem(f"{loc['name']} ({loc['type']})", loc['id'])
            
        self.combo_currency = QComboBox()
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])
            
        self.inp_note = QLineEdit()
        self.inp_note.setPlaceholderText("Notes (optionnel)")

        form.addRow("Montant à Payer:", self.spin_amount)
        form.addRow("Source (Caisse):", self.combo_source)
        form.addRow("Devise:", self.combo_currency)
        form.addRow("Note:", self.inp_note)
        
        layout.addLayout(form)
        
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def get_data(self):
        return {
            'amount': self.spin_amount.value(),
            'source_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData(),
            'note': self.inp_note.text()
        }

# ============================================================
# الواجهة الرئيسية
# ============================================================
class ArtisansTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.selected_artisan_id = None
        self.selected_artisan_name = ""
        self.current_balance_money = 0.0 # لتخزين الدين الحالي
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        splitter = QSplitter(Qt.Horizontal)

        # ----------------------
        # 1. القائمة اليسرى
        # ----------------------
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self.table_artisans = QTableWidget()
        self.table_artisans.setColumnCount(3)
        self.table_artisans.setHorizontalHeaderLabels(["Nom", "Dette Or", "Dette Argent"])
        self.table_artisans.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_artisans.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_artisans.clicked.connect(self.on_artisan_click)
        
        left_layout.addWidget(QLabel("<b>Liste des Artisans</b>"))
        left_layout.addWidget(self.table_artisans)

        # فورم الإضافة السريعة
        grp_add = QGroupBox("Nouveau Artisan")
        form_layout = QFormLayout(grp_add)
        self.inp_name = QLineEdit(); self.inp_name.setPlaceholderText("Nom")
        self.inp_phone = QLineEdit(); self.inp_phone.setPlaceholderText("Tél")
        self.inp_spec = QLineEdit(); self.inp_spec.setPlaceholderText("Spécialité")
        btn_save = QPushButton("Ajouter")
        btn_save.setIcon(qta.icon("fa5s.plus", color="white"))
        btn_save.setStyleSheet("background-color: #27ae60; color: white;")
        btn_save.clicked.connect(self.save_artisan)
        
        form_layout.addRow("Nom:", self.inp_name)
        form_layout.addRow("Tél:", self.inp_phone)
        form_layout.addRow("Spécialité:", self.inp_spec)
        form_layout.addRow(btn_save)
        left_layout.addWidget(grp_add)

        # ----------------------
        # 2. القائمة اليمنى (التفاصيل)
        # ----------------------
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        
        self.lbl_history_title = QLabel("Sélectionnez un artisan")
        self.lbl_history_title.setStyleSheet("font-size: 14px; font-weight: bold; padding: 5px;")
        self.lbl_history_title.setAlignment(Qt.AlignCenter)
        
        self.table_history = QTableWidget()
        cols = ["Date", "Type", "Description", "Payé (Débit)", "Dû (Crédit)", "Mvmt Or"]
        self.table_history.setColumnCount(len(cols))
        self.table_history.setHorizontalHeaderLabels(cols)
        self.table_history.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table_history.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        
        # --- أزرار العمليات (الدفع) ---
        actions_layout = QHBoxLayout()
        self.btn_pay = QPushButton("Effectuer un Paiement (Argent)")
        self.btn_pay.setIcon(qta.icon("fa5s.money-bill-wave", color="white"))
        self.btn_pay.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; padding: 8px;")
        self.btn_pay.clicked.connect(self.action_pay_artisan)
        self.btn_pay.setEnabled(False) # معطل حتى يتم اختيار حرفي

        actions_layout.addStretch()
        actions_layout.addWidget(self.btn_pay)

        right_layout.addWidget(self.lbl_history_title)
        right_layout.addWidget(self.table_history)
        right_layout.addLayout(actions_layout)

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        main_layout.addWidget(splitter)
        self.load_artisans_list()

    # ==========================================
    # المنطق
    # ==========================================
    def load_artisans_list(self):
        self.table_artisans.setRowCount(0)
        # جلب الحرفيين
        all_suppliers = self.manager.suppliers.get_all_suppliers()
        artisans = [s for s in all_suppliers if s.get('supplier_type') in ['ARTISAN', 'BOTH']]
        
        for row, art in enumerate(artisans):
            self.table_artisans.insertRow(row)
            self.table_artisans.setItem(row, 0, QTableWidgetItem(art['name']))
            
            # --- التصحيح هنا: جلب الرصيد الحقيقي من View ---
            # نقوم بطلب الرصيد المحدث لهذا الحرفي تحديداً
            balance_info = self.manager.suppliers.get_supplier_current_balance(art['id'])
            
            if balance_info:
                gold_bal = float(balance_info.get('gold_balance_grams', 0))
                money_bal = float(balance_info.get('money_balance_dzd', 0))
            else:
                gold_bal = 0.0
                money_bal = 0.0
            
            # عرض الذهب
            item_gold = QTableWidgetItem(f"{gold_bal:.2f} g")
            if gold_bal > 0.001: item_gold.setForeground(QColor("#c0392b")) # أحمر (دين علينا)
            elif gold_bal < -0.001: item_gold.setForeground(QColor("#27ae60")) # أخضر (دين لنا)
            self.table_artisans.setItem(row, 1, item_gold)
            
            # عرض المال
            item_money = QTableWidgetItem(f"{money_bal:,.2f} DA")
            if money_bal > 0.01: item_money.setForeground(QColor("#c0392b")) # أحمر (دين علينا)
            elif money_bal < -0.01: item_money.setForeground(QColor("#27ae60")) # أخضر (دين لنا)
            self.table_artisans.setItem(row, 2, item_money)
            
            # تخزين البيانات وتحديثها بالقيم الجديدة
            art['real_money_balance'] = money_bal 
            self.table_artisans.item(row, 0).setData(Qt.UserRole, art)

    def on_artisan_click(self):
        row = self.table_artisans.currentRow()
        if row < 0: return
        
        data = self.table_artisans.item(row, 0).data(Qt.UserRole)
        self.selected_artisan_id = data['id']
        self.selected_artisan_name = data['name']
        self.current_balance_money = data.get('real_money_balance', 0)
        
        self.lbl_history_title.setText(f"Historique: {self.selected_artisan_name}")
        self.btn_pay.setEnabled(True) # تفعيل زر الدفع
        self.load_artisan_history(self.selected_artisan_id)

    def load_artisan_history(self, artisan_id):
        self.table_history.setRowCount(0)
        history = self.manager.suppliers.get_supplier_history(artisan_id)
        
        for row, trans in enumerate(history):
            self.table_history.insertRow(row)
            # التاريخ
            d = trans['transaction_date']
            if isinstance(d, datetime.datetime): d = d.strftime("%Y-%m-%d %H:%M")
            self.table_history.setItem(row, 0, QTableWidgetItem(str(d)))
            # النوع والوصف
            self.table_history.setItem(row, 1, QTableWidgetItem(trans['type']))
            self.table_history.setItem(row, 2, QTableWidgetItem(trans.get('description', '')))
            
            # المبالغ (Debit = دفعنا له / Credit = استحقاق له)
            debit = float(trans.get('amount_debit', 0))
            credit = float(trans.get('amount_credit', 0))
            
            item_deb = QTableWidgetItem(f"{debit:,.2f}" if debit > 0 else "-")
            if debit > 0: item_deb.setForeground(QColor("#c0392b"))
            self.table_history.setItem(row, 3, item_deb)
            
            item_cred = QTableWidgetItem(f"{credit:,.2f}" if credit > 0 else "-")
            if credit > 0: item_cred.setForeground(QColor("#27ae60"))
            self.table_history.setItem(row, 4, item_cred)
            
            # الذهب
            w_cred = float(trans.get('accounted_weight_credit', 0))
            w_deb = float(trans.get('accounted_weight_debit', 0))
            net = w_cred - w_deb
            item_gold = QTableWidgetItem(f"{net:+.2f}" if net != 0 else "-")
            self.table_history.setItem(row, 5, item_gold)

    def action_pay_artisan(self):
        """فتح نافذة الدفع للحرفي المحدد"""
        if not self.selected_artisan_id: return
        
        # تجهيز البيانات للقائمة المنسدلة
        locs = self.manager.treasury.get_all_locations(only_active=True)
        currs = self.manager.currencies.get_all_currencies()
        
        dlg = ArtisanPaymentDialog(self.selected_artisan_name, self.current_balance_money, locs, currs, self)
        
        if dlg.exec():
            data = dlg.get_data()
            amount = data['amount']
            
            if amount <= 0:
                QMessageBox.warning(self, "Erreur", "Le montant doit être supérieur à 0.")
                return

            try:
                # 1. خصم من الصندوق (Money Transaction)
                self.manager.cash_box.add_transaction(
                    location_id=data['source_id'],
                    currency_id=data['currency_id'],
                    amount=-amount, # سالب للخروج
                    transaction_type='SUPPLIER_PAYMENT',
                    description=f"Paiement Artisan: {self.selected_artisan_name} ({data['note']})"
                )
                
                # 2. تسجيل العملية في حساب الحرفي (Supplier Transaction) -> DEBIT
                self.manager.suppliers.add_flexible_transaction(
                    self.selected_artisan_id, 
                    action="DEBIT", 
                    method="MONEY", 
                    money=amount, 
                    gold=0, 
                    desc=f"Paiement Espèce/Virement. {data['note']}"
                )
                
                QMessageBox.information(self, "Succès", "Paiement enregistré avec succès.")
                
                # تحديث الجداول
                self.load_artisans_list() 
                self.load_artisan_history(self.selected_artisan_id)
                
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors du paiement: {e}")

    def save_artisan(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Attention", "Nom obligatoire")
            return
        
        # حفظ الحرفي كنوع ARTISAN
        try:
            # نستدعي الدالة العادية ثم نحدث النوع يدوياً إذا لم يكن مدعوماً في المعاملات
            sid = self.manager.suppliers.add_supplier(name, self.inp_phone.text(), "", 1, 0, 0)
            if sid:
                with self.manager.db.get_db_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("UPDATE Suppliers SET supplier_type='ARTISAN', specialization=%s WHERE id=%s", 
                                   (self.inp_spec.text(), sid))
                    conn.commit()
                
                self.inp_name.clear(); self.inp_phone.clear(); self.inp_spec.clear()
                self.load_artisans_list()
                QMessageBox.information(self, "Succès", "Artisan ajouté.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))