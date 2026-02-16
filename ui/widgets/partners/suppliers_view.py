# ui/widgets/partners/suppliers_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QTextEdit, QLabel, 
    QRadioButton, QButtonGroup, QDialog, QDialogButtonBox, QDateEdit
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

# =============================================================================
# 1. نافذة تعديل المعاملة
# =============================================================================
class SupplierEditTransactionDialog(QDialog):
    def __init__(self, trans_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Modifier Opération #{trans_data['id']}")
        self.setFixedSize(400, 350)
        
        layout = QVBoxLayout(self)
        
        form = QFormLayout()
        
        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 100000)
        self.spin_weight.setSuffix(" g")
        
        current_weight = float(trans_data['accounted_weight_credit']) + float(trans_data['accounted_weight_debit'])
        if current_weight == 0: current_weight = float(trans_data['raw_weight'] or 0)
        self.spin_weight.setValue(current_weight)
        
        self.spin_money = QDoubleSpinBox()
        self.spin_money.setRange(0, 1000000000)
        self.spin_money.setSuffix(" DA")
        current_money = float(trans_data['amount_credit']) + float(trans_data['amount_debit'])
        self.spin_money.setValue(current_money)
        
        self.inp_notes = QTextEdit()
        self.inp_notes.setPlainText(str(trans_data['description'] or ""))
        
        form.addRow("Poids (Or) :", self.spin_weight)
        form.addRow("Montant (Argent) :", self.spin_money)
        form.addRow("Notes :", self.inp_notes)
        
        layout.addLayout(form)
        
        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("Enregistrer")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def get_data(self):
        return {
            "weight": self.spin_weight.value(),
            "money": self.spin_money.value(),
            "notes": self.inp_notes.toPlainText()
        }

# =============================================================================
# 2. نافذة السجل (History Dialog) - تحسين الأزرار
# =============================================================================
class SupplierHistoryDialog(QDialog):
    def __init__(self, supplier_id, supplier_name, manager, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window) 
        self.setWindowTitle(f"Historique Détaillé : {supplier_name}")
        self.resize(1200, 800)
        self.showMaximized()
        
        self.manager = manager
        self.supplier_id = supplier_id
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # الفلتر
        filter_group = QGroupBox("Filtre & Période")
        filter_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 14px; }")
        filter_layout = QHBoxLayout(filter_group)
        filter_layout.setContentsMargins(15, 15, 15, 15)
        
        current_year = datetime.date.today().year
        date_style = "font-size: 14px; padding: 5px;"
        
        filter_layout.addWidget(QLabel("Du :"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate(current_year, 1, 1))
        self.date_from.setStyleSheet(date_style)
        filter_layout.addWidget(self.date_from)
        
        filter_layout.addWidget(QLabel("Au :"))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate(current_year, 12, 31))
        self.date_to.setStyleSheet(date_style)
        filter_layout.addWidget(self.date_to)
        
        btn_filter = QPushButton(" Appliquer")
        btn_filter.setIcon(qta.icon("fa5s.filter", color="white"))
        btn_filter.setStyleSheet("background-color: #2980b9; color: white; font-size: 14px; padding: 8px;")
        btn_filter.clicked.connect(self.load_history)
        filter_layout.addWidget(btn_filter)
        
        filter_layout.addStretch()
        
        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.setStyleSheet("font-size: 14px; padding: 8px;")
        btn_refresh.clicked.connect(self.load_history)
        filter_layout.addWidget(btn_refresh)
        
        layout.addWidget(filter_group)

        # الجدول
        self.table = QTableWidget()
        columns = ["ID", "Date", "Type", "Poids (g)", "Montant (DA)", "Notes", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        
        # --- تحسين توزيع الأعمدة ---
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch) 
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents) # ID صغير
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents) # التاريخ مناسب
        # العمود الأخير (Actions) يأخذ مساحته حسب الأزرار بالضبط لتجنب القص
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents) 

        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        
        self.table.verticalHeader().setDefaultSectionSize(55) # ارتفاع مناسب للأسطر
        
        self.table.setStyleSheet("""
            QTableWidget { font-size: 14px; }
            QTableWidget::item { padding: 0px; } /* إزالة حشو الخلية لتوسيع الأزرار */
        """)
        
        layout.addWidget(self.table)
        self.load_history()

    def load_history(self):
        self.table.setRowCount(0)
        d_start = self.date_from.date().toPython()
        d_end = self.date_to.date().toPython()
        
        history = self.manager.supplier_transactions.get_supplier_history(
            self.supplier_id, d_start, d_end
        )
        
        bold_font = QFont("Segoe UI", 11, QFont.Bold)
        normal_font = QFont("Segoe UI", 11)

        for row_idx, item in enumerate(history):
            self.table.insertRow(row_idx)
            
            # 1. ID
            id_item = QTableWidgetItem(str(item['id']))
            id_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 0, id_item)
            
            # 2. Date
            date_str = item['transaction_date'].strftime("%Y-%m-%d  %H:%M") if item['transaction_date'] else "-"
            date_item = QTableWidgetItem(date_str)
            date_item.setFont(normal_font)
            date_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 1, date_item)
            
            # 3. Type
            t_type = str(item['type'])
            display_type = t_type
            color = QColor("black")
            
            if "PURCHASE" in t_type:
                display_type = "📥 ACHAT"
                color = QColor("#d35400")
            elif "PAYMENT" in t_type:
                display_type = "📤 PAIEMENT"
                color = QColor("#27ae60")
            elif "RETURN" in t_type:
                display_type = "↩️ RETOUR"
                color = QColor("#c0392b")

            type_item = QTableWidgetItem(display_type)
            type_item.setForeground(color)
            type_item.setFont(bold_font)
            type_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 2, type_item)
            
            # 4. Poids
            credit_w = float(item['accounted_weight_credit'] or 0)
            debit_w = float(item['accounted_weight_debit'] or 0)
            net_weight = credit_w - debit_w
            if net_weight == 0 and float(item['raw_weight'] or 0) > 0:
                net_weight = float(item['raw_weight'])
                if "PAYMENT" in t_type or "RETURN" in t_type: net_weight *= -1

            weight_str = f"{net_weight:+.2f} g" if net_weight != 0 else "-"
            w_item = QTableWidgetItem(weight_str)
            w_item.setFont(bold_font)
            w_item.setTextAlignment(Qt.AlignCenter)
            if net_weight > 0: w_item.setForeground(QColor("#d35400"))
            elif net_weight < 0: w_item.setForeground(QColor("#27ae60"))
            self.table.setItem(row_idx, 3, w_item)

            # 5. Montant
            credit_m = float(item['amount_credit'] or 0)
            debit_m = float(item['amount_debit'] or 0)
            net_money = credit_m - debit_m
            
            money_str = f"{net_money:+,.2f}".replace(",", " ") if net_money != 0 else "-"
            m_item = QTableWidgetItem(money_str)
            m_item.setFont(bold_font)
            m_item.setTextAlignment(Qt.AlignCenter)
            if net_money > 0: m_item.setForeground(QColor("#d35400"))
            elif net_money < 0: m_item.setForeground(QColor("#27ae60"))
            self.table.setItem(row_idx, 4, m_item)

            # 6. Notes
            note_item = QTableWidgetItem(str(item['description'] or ""))
            note_item.setFont(normal_font)
            self.table.setItem(row_idx, 5, note_item)

            # 7. Actions (تصحيح الشكل باستخدام الأيقونات فقط)
            cell_widget = QWidget()
            # هوامش صفرية تماماً لتجنب خروج الأزرار
            layout_btns = QHBoxLayout(cell_widget)
            layout_btns.setContentsMargins(4, 4, 4, 4) 
            layout_btns.setSpacing(5)
            layout_btns.setAlignment(Qt.AlignCenter) # توسيط الأزرار
            
            # زر التعديل (أيقونة فقط)
            btn_edit = QPushButton()
            btn_edit.setIcon(qta.icon("fa5s.pen", color="white"))
            btn_edit.setToolTip("Modifier cette opération") # تلميح عند المرور
            btn_edit.setFixedSize(35, 35) # حجم مربع ثابت وأنيق
            btn_edit.setStyleSheet("""
                QPushButton {
                    background-color: #2980b9; 
                    border-radius: 4px;
                }
                QPushButton:hover { background-color: #3498db; }
            """)
            btn_edit.clicked.connect(lambda _, d=item: self.open_edit_dialog(d))
            
            # زر الحذف (أيقونة فقط)
            btn_del = QPushButton()
            btn_del.setIcon(qta.icon("fa5s.trash", color="white"))
            btn_del.setToolTip("Supprimer cette opération") # تلميح
            btn_del.setFixedSize(35, 35)
            btn_del.setStyleSheet("""
                QPushButton {
                    background-color: #c0392b; 
                    border-radius: 4px;
                }
                QPushButton:hover { background-color: #e74c3c; }
            """)
            btn_del.clicked.connect(lambda _, rid=item['id']: self.delete_record(rid))
            
            layout_btns.addWidget(btn_edit)
            layout_btns.addWidget(btn_del)
            self.table.setCellWidget(row_idx, 6, cell_widget)

    def open_edit_dialog(self, item_data):
        dlg = SupplierEditTransactionDialog(item_data, self)
        if dlg.exec():
            new_data = dlg.get_data()
            success = self.manager.supplier_transactions.update_transaction(
                item_data['id'],
                new_data['weight'],
                new_data['money'],
                new_data['notes']
            )
            if success:
                QMessageBox.information(self, "Succès", "Opération modifiée.")
                self.load_history()
            else:
                QMessageBox.critical(self, "Erreur", "Erreur lors de la modification.")

    def delete_record(self, trans_id):
        confirm = QMessageBox.question(self, "Confirmation", 
                                     "⚠️ Supprimer cette opération ?\nLe solde sera recalculé.",
                                     QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.supplier_transactions.delete_transaction(trans_id):
                QMessageBox.information(self, "Succès", "Opération supprimée.")
                self.load_history()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer.")

# =============================================================================
# 3. Transaction Dialog
# =============================================================================
class SupplierTransactionDialog(QDialog):
    def __init__(self, supplier_name, metal_types, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Opération : {supplier_name}")
        self.resize(500, 480)
        self.metal_types = metal_types
        
        layout = QVBoxLayout(self)
        
        grp_type = QGroupBox("Type d'Opération")
        type_layout = QHBoxLayout(grp_type)
        
        self.btn_purchase = QRadioButton("📥 ACHAT (Dette)")
        self.btn_payment = QRadioButton("📤 PAIEMENT (Règlement)")
        self.btn_return = QRadioButton("↩️ RETOUR (Marchandise)")
        
        self.btn_purchase.setChecked(True)
        self.btn_purchase.setStyleSheet("color: #d35400; font-weight: bold;")
        self.btn_payment.setStyleSheet("color: #27ae60; font-weight: bold;")
        self.btn_return.setStyleSheet("color: #c0392b; font-weight: bold;")

        type_layout.addWidget(self.btn_purchase)
        type_layout.addWidget(self.btn_payment)
        type_layout.addWidget(self.btn_return)
        layout.addWidget(grp_type)

        form = QFormLayout()
        
        self.combo_metal = QComboBox()
        for m in self.metal_types:
            self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])
        
        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 10000)
        self.spin_weight.setSuffix(" g")
        
        self.spin_labor_price = QDoubleSpinBox()
        self.spin_labor_price.setRange(0, 1000000)
        self.spin_labor_price.setSuffix(" DA/g")
        
        self.spin_money = QDoubleSpinBox()
        self.spin_money.setRange(0, 1000000000)
        self.spin_money.setSuffix(" DA")
        self.spin_money.setGroupSeparatorShown(True)
        
        self.inp_notes = QLineEdit()
        self.inp_notes.setPlaceholderText("Observation / Remarque...")

        form.addRow("Type de Métal (Titre) :", self.combo_metal)
        form.addRow("Poids (g) :", self.spin_weight)
        form.addRow("Prix Façon (DA/g) :", self.spin_labor_price)
        form.addRow("Montant (DA) :", self.spin_money)
        form.addRow("Observation :", self.inp_notes)
        
        layout.addLayout(form)

        self.lbl_summary = QLabel("Total : 0.00 DA")
        self.lbl_summary.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50; padding: 10px; background: #ecf0f1; border-radius: 5px;")
        self.lbl_summary.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_summary)
        
        self.spin_weight.valueChanged.connect(self.calculate_total)
        self.spin_labor_price.valueChanged.connect(self.calculate_total)
        self.spin_money.valueChanged.connect(self.calculate_total)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("Valider")
        btns.button(QDialogButtonBox.Cancel).setText("Annuler")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def calculate_total(self):
        w = self.spin_weight.value()
        labor = self.spin_labor_price.value()
        money = self.spin_money.value()
        total_labor = w * labor
        total_money = total_labor + money
        self.lbl_summary.setText(f"Coût Façon : {total_labor:,.2f} DA | Total Argent : {total_money:,.2f} DA")

    def get_data(self):
        t_type = "PURCHASE"
        if self.btn_payment.isChecked(): 
            t_type = "PAYMENT"
        elif self.btn_return.isChecked(): 
            t_type = "RETURN"

        return {
            "type": t_type,
            "weight": self.spin_weight.value(),
            "metal_id": self.combo_metal.currentData(),
            "labor_price": self.spin_labor_price.value(),
            "money": self.spin_money.value(),
            "notes": self.inp_notes.text()
        }

# =============================================================================
# 4. واجهة الموردين الرئيسية (SuppliersView)
# =============================================================================
class SuppliersView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()
        
        filter_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Rechercher (Nom, Tél)...")
        self.search_input.textChanged.connect(self.filter_table)
        
        self.radio_all = QRadioButton("Tout")
        self.radio_debt_money = QRadioButton("Dettes Argent")
        self.radio_debt_gold = QRadioButton("Dettes Or")
        self.radio_all.setChecked(True)
        
        self.bg_filter = QButtonGroup()
        self.bg_filter.addButton(self.radio_all)
        self.bg_filter.addButton(self.radio_debt_money)
        self.bg_filter.addButton(self.radio_debt_gold)
        self.bg_filter.buttonClicked.connect(self.filter_table)
        
        filter_layout.addWidget(self.search_input)
        filter_layout.addWidget(self.radio_all)
        filter_layout.addWidget(self.radio_debt_money)
        filter_layout.addWidget(self.radio_debt_gold)
        
        table_layout.addLayout(filter_layout)

        self.table = QTableWidget()
        columns = ["ID", "Nom", "Tél", "Solde Or (g)", "Solde Argent (DA)", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        
        # --- تنسيق الجدول الرئيسي ---
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents) # عمود الأزرار
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(50) # ارتفاع مريح
        
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        form_container = QGroupBox("Fiche Fournisseur")
        form_container.setFixedWidth(380)
        form_layout = QVBoxLayout(form_container)
        
        form = QFormLayout()
        self.inp_name = QLineEdit()
        self.inp_phone = QLineEdit()
        self.inp_address = QTextEdit(); self.inp_address.setMaximumHeight(50)
        self.combo_metal = QComboBox()
        
        self.lbl_bal_gold = QLabel("0.00 g")
        self.lbl_bal_money = QLabel("0.00 DA")
        self.lbl_bal_gold.setStyleSheet("font-weight: bold; color: #d35400; font-size: 14px;")
        self.lbl_bal_money.setStyleSheet("font-weight: bold; color: #2980b9; font-size: 14px;")

        self.spin_init_gold = QDoubleSpinBox(); self.spin_init_gold.setRange(-1e6, 1e6); self.spin_init_gold.setSuffix(" g")
        self.spin_init_money = QDoubleSpinBox(); self.spin_init_money.setRange(-1e9, 1e9); self.spin_init_money.setSuffix(" DA")

        form.addRow("Nom :", self.inp_name)
        form.addRow("Tél :", self.inp_phone)
        form.addRow("Adresse :", self.inp_address)
        form.addRow("Métal de Base :", self.combo_metal)
        form.addRow("Solde Or Actuel :", self.lbl_bal_gold)
        form.addRow("Solde Argent Actuel :", self.lbl_bal_money)
        form.addRow("Dette Initiale (Or) :", self.spin_init_gold)
        form.addRow("Dette Initiale (DA) :", self.spin_init_money)
        
        form_layout.addLayout(form)
        
        actions_layout = QHBoxLayout()
        self.btn_trans = QPushButton(" Opération")
        self.btn_trans.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        self.btn_trans.setStyleSheet("background-color: #8e44ad; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_trans.clicked.connect(self.open_transaction_dialog) 
        self.btn_trans.setEnabled(False)
        
        self.btn_history = QPushButton(" Historique")
        self.btn_history.setIcon(qta.icon("fa5s.history", color="white"))
        self.btn_history.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_history.clicked.connect(self.open_history_dialog)
        self.btn_history.setEnabled(False)

        actions_layout.addWidget(self.btn_trans)
        actions_layout.addWidget(self.btn_history)
        
        form_layout.addLayout(actions_layout)
        form_layout.addSpacing(10)
        
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.clicked.connect(self.save_supplier)
        
        self.btn_clear = QPushButton("Nouveau")
        self.btn_clear.clicked.connect(self.clear_form)
        
        self.btn_delete = QPushButton("Supprimer")
        self.btn_delete.clicked.connect(self.delete_supplier)
        self.btn_delete.setStyleSheet("color: #c0392b;")

        form_layout.addWidget(self.btn_save)
        form_layout.addWidget(self.btn_clear)
        form_layout.addWidget(self.btn_delete)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_container)
        
        self.current_edit_id = None
        self.load_metal_types()
        self.load_data()

    def open_history_dialog(self):
        if not self.current_edit_id: return
        supplier_name = self.inp_name.text()
        dlg = SupplierHistoryDialog(self.current_edit_id, supplier_name, self.manager, self)
        dlg.exec()
        self.load_data()

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 1).data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.inp_name.setText(data['name'])
            self.inp_phone.setText(data.get('phone', ''))
            self.inp_address.setPlainText(data.get('address', ''))
            
            idx = self.combo_metal.findData(data['base_metal_type_id'])
            if idx >= 0: self.combo_metal.setCurrentIndex(idx)
            
            self.lbl_bal_gold.setText(f"{data['live_gold']:.2f} g")
            self.lbl_bal_money.setText(f"{data['live_money']:,.2f} DA")
            
            self.spin_init_gold.setValue(float(data['initial_balance_gold']))
            self.spin_init_money.setValue(float(data['initial_balance_money']))
            
            self.btn_trans.setEnabled(True)
            self.btn_history.setEnabled(True)
            self.btn_save.setText("Modifier")

    def select_and_open_trans(self, row):
        self.table.selectRow(row)
        self.on_table_click()
        self.open_transaction_dialog()

    def clear_form(self):
        self.current_edit_id = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.lbl_bal_gold.setText("0.00 g")
        self.lbl_bal_money.setText("0.00 DA")
        self.spin_init_gold.setValue(0)
        self.spin_init_money.setValue(0)
        self.btn_trans.setEnabled(False)
        self.btn_history.setEnabled(False) 
        self.btn_save.setText("Enregistrer")

    def open_transaction_dialog(self):
        if not self.current_edit_id:
            QMessageBox.warning(self, "Sélection", "Veuillez sélectionner un fournisseur.")
            return

        supplier_name = self.inp_name.text()
        metals = self.manager.metal_types.get_all_metal_types()
        
        dlg = SupplierTransactionDialog(supplier_name, metals, self)
        if dlg.exec():
            data = dlg.get_data()
            success = self.manager.supplier_transactions.add_transaction(
                supplier_id=self.current_edit_id,
                trans_type=data['type'],
                amount_money=data['money'],
                weight_gold=data['weight'],
                metal_id=data['metal_id'],
                labor_price=data['labor_price'],
                notes=data['notes']
            )
            if success:
                self.load_data()
                QMessageBox.information(self, "Succès", "Transaction enregistrée.")
            else:
                QMessageBox.warning(self, "Erreur", "Erreur lors de l'enregistrement.")

    def filter_table(self):
        text = self.search_input.text().lower()
        mode = "all"
        if self.radio_debt_money.isChecked(): mode = "money"
        elif self.radio_debt_gold.isChecked(): mode = "gold"
        
        for row in range(self.table.rowCount()):
            data = self.table.item(row, 1).data(Qt.UserRole)
            name = data['name'].lower()
            
            match_text = text in name
            match_mode = True
            
            if mode == "money" and data['live_money'] <= 0: match_mode = False
            if mode == "gold" and data['live_gold'] <= 0: match_mode = False
            
            self.table.setRowHidden(row, not (match_text and match_mode))

    def load_metal_types(self):
        self.combo_metal.clear()
        try:
            metals = self.manager.metal_types.get_all_metal_types()
            for m in metals:
                self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])
        except: pass

    def load_data(self):
        self.table.setRowCount(0)
        suppliers = self.manager.suppliers.get_all_suppliers()
        
        for row, sup in enumerate(suppliers):
            self.table.insertRow(row)
            
            bal = self.manager.suppliers.get_supplier_current_balance(sup['id'])
            money = float(bal['money_balance_dzd'] or 0)
            gold = float(bal['gold_balance_grams'] or 0)
            
            sup['live_money'] = money
            sup['live_gold'] = gold
            
            self.table.setItem(row, 0, QTableWidgetItem(str(sup['id'])))
            self.table.setItem(row, 1, QTableWidgetItem(sup['name']))
            self.table.setItem(row, 2, QTableWidgetItem(sup.get('phone', '')))
            
            item_gold = QTableWidgetItem(f"{gold:.2f}")
            item_gold.setForeground(QColor("#d35400") if gold > 0 else QColor("black"))
            self.table.setItem(row, 3, item_gold)
            
            item_money = QTableWidgetItem(f"{money:,.2f}")
            item_money.setForeground(QColor("#2980b9") if money > 0 else QColor("black"))
            self.table.setItem(row, 4, item_money)
            
            # --- الأزرار في الجدول الرئيسي (أيقونة فقط لتوفير المساحة) ---
            cell_widget = QWidget()
            layout_btns = QHBoxLayout(cell_widget)
            layout_btns.setContentsMargins(0, 0, 0, 0)
            layout_btns.setAlignment(Qt.AlignCenter)
            
            btn_edit = QPushButton()
            btn_edit.setIcon(qta.icon("fa5s.edit", color="#546e7a"))
            btn_edit.setToolTip("Gérer / Modifier")
            btn_edit.setFixedSize(30, 30)
            btn_edit.clicked.connect(lambda _, r=row: self.select_and_open_trans(r))
            
            layout_btns.addWidget(btn_edit)
            self.table.setCellWidget(row, 5, cell_widget)
            
            self.table.item(row, 1).setData(Qt.UserRole, sup)
            
        self.filter_table()

    def save_supplier(self):
        name = self.inp_name.text().strip()
        if not name: return
        metal_id = self.combo_metal.currentData()
        
        if self.current_edit_id:
            self.manager.suppliers.update_supplier(
                self.current_edit_id, name, self.inp_phone.text(), 
                self.inp_address.toPlainText(), metal_id,
                self.spin_init_gold.value(), self.spin_init_money.value()
            )
        else:
            self.manager.suppliers.add_supplier(
                name, self.inp_phone.text(), self.inp_address.toPlainText(), 
                metal_id, self.spin_init_gold.value(), self.spin_init_money.value()
            )
        self.load_data()
        self.clear_form()

    def delete_supplier(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(self, "Confirmation", 
                                       "Êtes-vous sûr de vouloir supprimer ce fournisseur ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.suppliers.delete_supplier(self.current_edit_id):
                self.load_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer.")