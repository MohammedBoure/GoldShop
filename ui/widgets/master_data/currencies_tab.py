# ui/widgets/master_data/currencies_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QMessageBox,
    QDoubleSpinBox, QCheckBox
)
from PySide6.QtCore import Qt
import qtawesome as qta

class CurrenciesTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # --- Tableau (Gauche) ---
        table_layout = QVBoxLayout()
        
        btn_layout = QHBoxLayout()
        self.btn_refresh = QPushButton("Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_data)
        
        # العملات لا تحذف عادة بسهولة لأنها مرتبطة بحسابات، لذا يمكننا تعطيل زر الحذف أو تركه للمطور
        # self.btn_delete = QPushButton("Supprimer") ... 

        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addStretch()
        
        table_layout.addLayout(btn_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Code", "Nom", "Symbole", "Taux (Change)", "Principal?"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        # --- Formulaire (Droite) ---
        form_container = QGroupBox("Gestion des Devises")
        form_container.setFixedWidth(350)
        form_layout = QVBoxLayout(form_container)
        
        form = QFormLayout()
        form.setVerticalSpacing(15)
        
        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("Ex: USD, EUR, DZD")
        self.inp_code.setMaxLength(5)
        
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Ex: Dollar Américain")
        
        self.inp_symbol = QLineEdit()
        self.inp_symbol.setPlaceholderText("Ex: $, €")
        self.inp_symbol.setMaxLength(5)
        
        self.inp_rate = QDoubleSpinBox()
        self.inp_rate.setRange(0, 1000000)
        self.inp_rate.setDecimals(4)
        self.inp_rate.setValue(1.0000)
        self.inp_rate.setToolTip("Combien vaut 1 unité de cette devise en devise de base ?")
        
        self.chk_base = QCheckBox("Définir comme devise principale")
        self.chk_base.setToolTip("Cocher ceci rendra cette devise la référence (Taux = 1.0)")

        form.addRow("Code (ISO):", self.inp_code)
        form.addRow("Nom:", self.inp_name)
        form.addRow("Symbole:", self.inp_symbol)
        form.addRow("Taux de Change:", self.inp_rate)
        form.addRow("", self.chk_base)
        
        form_layout.addLayout(form)
        
        self.btn_save = QPushButton("Enregistrer / Mettre à jour")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setProperty("class", "btn_primary")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_currency)
        
        self.btn_clear = QPushButton("Nouveau / Annuler")
        self.btn_clear.clicked.connect(self.clear_form)
        
        self.current_edit_id = None 

        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_save)
        form_layout.addWidget(self.btn_clear)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_container)
        
        self.load_data()

    def load_data(self):
        self.table.setRowCount(0)
        currencies = self.manager.currencies.get_all_currencies()
        
        for row_idx, curr in enumerate(currencies):
            self.table.insertRow(row_idx)
            
            # Code
            self.table.setItem(row_idx, 0, QTableWidgetItem(str(curr['code'])))
            # Name
            self.table.setItem(row_idx, 1, QTableWidgetItem(str(curr['name'])))
            # Symbol
            self.table.setItem(row_idx, 2, QTableWidgetItem(str(curr['symbol'])))
            # Rate
            rate_item = QTableWidgetItem(f"{curr['exchange_rate']:.4f}")
            rate_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 3, rate_item)
            
            # Is Base
            is_base = "OUI" if curr['is_base'] else "-"
            base_item = QTableWidgetItem(is_base)
            base_item.setTextAlignment(Qt.AlignCenter)
            if curr['is_base']:
                base_item.setBackground(Qt.yellow)
                base_item.setForeground(Qt.black)
            
            # Stocker les données complètes
            base_item.setData(Qt.UserRole, curr)
            self.table.setItem(row_idx, 4, base_item)

    def save_currency(self):
        code = self.inp_code.text().strip().upper()
        name = self.inp_name.text().strip()
        symbol = self.inp_symbol.text().strip()
        rate = self.inp_rate.value()
        is_base = self.chk_base.isChecked()
        
        if not code or not name:
            QMessageBox.warning(self, "Attention", "Code et Nom sont obligatoires.")
            return

        try:
            if self.current_edit_id:
                # Mise à jour (Update) - ملاحظة: Backend يحتاج لدالة update شاملة، 
                # هنا سنستخدم update_exchange_rate كحل مبدئي أو نفترض وجود update_currency
                # في الوقت الحالي، سنركز على تحديث السعر، لأن الكود في currency_manager يركز على إضافة أو تحديث السعر
                
                self.manager.currencies.update_exchange_rate(self.current_edit_id, rate)
                # إذا أردت تحديث الباقي، يجب إضافة دالة في Manager، لكن السعر هو الأهم
                
                if is_base:
                     # إعادة تعيين العملة الأساسية تتطلب منطقاً خاصاً (إضافة العملة من جديد مع is_base=True ستتكفل بالأمر في add_currency لكن هنا تحديث)
                     # للتبسيط، سنعتمد على add_currency للجديد فقط
                     pass 

                QMessageBox.information(self, "Succès", "Taux de change mis à jour.")
                
            else:
                # إضافة جديد
                if self.manager.currencies.add_currency(code, name, symbol, rate, is_base):
                    QMessageBox.information(self, "Succès", "Devise ajoutée avec succès.")
                else:
                    QMessageBox.warning(self, "Erreur", "Erreur lors de l'ajout (Code existe peut-être déjà).")
            
            self.clear_form()
            self.load_data()
            
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur:\n{e}")

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        item = self.table.item(row, 4) # العمود الأخير يحمل البيانات
        data = item.data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.inp_code.setText(data['code'])
            self.inp_code.setReadOnly(True) # لا نغير الكود بعد الإنشاء
            self.inp_name.setText(data['name'])
            self.inp_symbol.setText(data['symbol'])
            self.inp_rate.setValue(float(data['exchange_rate']))
            self.chk_base.setChecked(bool(data['is_base']))
            
            if bool(data['is_base']):
                self.inp_rate.setEnabled(False) # العملة الأساسية دائما 1
            else:
                self.inp_rate.setEnabled(True)

            self.btn_save.setText("Mettre à jour le Taux")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_code.clear()
        self.inp_code.setReadOnly(False)
        self.inp_name.clear()
        self.inp_symbol.clear()
        self.inp_rate.setValue(1.0)
        self.inp_rate.setEnabled(True)
        self.chk_base.setChecked(False)
        self.btn_save.setText("Enregistrer")
    
    def refresh_data(self):
        self.load_data()