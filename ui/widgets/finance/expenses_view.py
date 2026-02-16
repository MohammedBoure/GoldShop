# ui/widgets/finance/expenses_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QDateEdit,
    QTextEdit, QCheckBox
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

class ExpensesView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        self.current_edit_id = None 
        
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # ============================================================
        # 1. القسم الأيمن: جدول المصاريف
        # ============================================================
        table_container = QVBoxLayout()

        # --- شريط الفلترة ---
        filter_frame = QFrame()
        filter_frame.setStyleSheet("background-color: #f8f9fa; border: 1px solid #dcdde1; border-radius: 6px;")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(5, 5, 5, 5)
        
        filter_layout.addWidget(QLabel("Du:"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-30))
        filter_layout.addWidget(self.date_from)

        filter_layout.addWidget(QLabel("Au:"))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        filter_layout.addWidget(self.date_to)

        self.filter_type = QComboBox()
        self.filter_type.addItem("Tous les types", "All")
        self.filter_type.addItem("Frais Opérationnels", "OPERATIONAL")
        self.filter_type.addItem("Retrait Personnel", "PERSONAL_DRAWING")
        self.filter_type.addItem("Zakat", "ZAKAT")
        filter_layout.addWidget(self.filter_type)

        self.filter_loc = QComboBox()
        self.filter_loc.setMinimumWidth(120)
        filter_layout.addWidget(self.filter_loc)

        self.filter_curr = QComboBox()
        self.filter_curr.setMinimumWidth(80)
        filter_layout.addWidget(self.filter_curr)

        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(qta.icon("fa5s.filter", color="#2c3e50"))
        self.btn_refresh.setToolTip("Filtrer")
        self.btn_refresh.clicked.connect(self.load_data)
        filter_layout.addWidget(self.btn_refresh)
        
        self.btn_delete = QPushButton()
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        self.btn_delete.setToolTip("Supprimer")
        self.btn_delete.clicked.connect(self.delete_expense)
        filter_layout.addWidget(self.btn_delete)

        table_container.addWidget(filter_frame)

        # --- الجدول ---
        self.table = QTableWidget()
        cols = ["ID", "Date", "Type", "Source", "Catégorie", "Bénéficiaire", "Montant", "Devise", "Note"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        
        table_container.addWidget(self.table)

        self.lbl_total = QLabel("Total Période: 0.00 DA")
        self.lbl_total.setStyleSheet("font-size: 16px; font-weight: bold; color: #c0392b; margin-top: 5px;")
        self.lbl_total.setAlignment(Qt.AlignRight)
        table_container.addWidget(self.lbl_total)

        # ============================================================
        # 2. القسم الأيسر: نموذج الإضافة
        # ============================================================
        form_wrapper = QGroupBox("Nouvelle Dépense")
        form_wrapper.setFixedWidth(360)
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        form.setVerticalSpacing(10)
        
        self.combo_type = QComboBox()
        self.combo_type.addItem("Frais Opérationnels", "OPERATIONAL")
        self.combo_type.addItem("Retrait Personnel", "PERSONAL_DRAWING")
        self.combo_type.addItem("Zakat", "ZAKAT")
        self.combo_type.currentIndexChanged.connect(self.on_type_changed)

        self.combo_location = QComboBox() 
        self.combo_currency = QComboBox() 

        self.combo_category = QComboBox()
        self.combo_category.setEditable(False) 
        
        # [تعديل] حفظ المرجع للتحكم في الظهور والاخفاء
        self.lbl_category = QLabel("Catégorie:")

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setStyleSheet("font-size: 14px; font-weight: bold; color: #c0392b;")
        
        self.inp_beneficiary = QLineEdit()
        self.inp_beneficiary.setPlaceholderText("Nom du bénéficiaire")
        self.lbl_beneficiary = QLabel("Bénéficiaire:")
        
        self.txt_desc = QTextEdit()
        self.txt_desc.setPlaceholderText("Notes...")
        self.txt_desc.setMaximumHeight(50)

        self.chk_deduct_cash = QCheckBox("Déduire de la Source (Auto)")
        self.chk_deduct_cash.setChecked(True)
        self.chk_deduct_cash.setStyleSheet("color: #27ae60; font-weight: bold;")
        self.chk_deduct_cash.setToolTip("يخصم المبلغ تلقائياً من الخزنة أو الصندوق المختار")

        form.addRow("Type:", self.combo_type)
        form.addRow("Source:", self.combo_location)
        form.addRow("Devise:", self.combo_currency)
        form.addRow(self.lbl_category, self.combo_category) # [تعديل] استخدام المتغير
        form.addRow("Montant:", self.spin_amount)
        form.addRow(self.lbl_beneficiary, self.inp_beneficiary)
        form.addRow("Note:", self.txt_desc)
        form.addRow("", self.chk_deduct_cash)
        
        form_layout.addLayout(form)
        
        # أزرار
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; padding: 8px;")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_expense)
        
        self.btn_clear = QPushButton("Nouveau")
        self.btn_clear.setIcon(qta.icon("fa5s.plus", color="#2c3e50"))
        self.btn_clear.clicked.connect(self.clear_form)
        
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_clear)
        
        form_layout.addSpacing(10)
        form_layout.addLayout(btn_layout)
        form_layout.addStretch()

        layout.addLayout(table_container, stretch=1)
        layout.addWidget(form_wrapper)

        self.populate_combos()
        self.populate_categories()
        self.on_type_changed()
        self.load_data()

    def populate_categories(self):
        self.combo_category.clear()
        try:
            cats = self.manager.expense_categories.get_all()
            for c in cats:
                self.combo_category.addItem(c['name'], c['id'])
        except Exception as e:
            print(f"Error loading expense categories: {e}")

    def populate_combos(self):
        self.combo_location.clear()
        self.filter_loc.clear()
        self.filter_loc.addItem("Toutes Sources", None)
        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
            for l in locs:
                icon = "🔒" if l['type'] == 'SAFE' else "📦"
                txt = f"{icon} {l['name']}"
                self.combo_location.addItem(txt, l['id'])
                self.filter_loc.addItem(txt, l['id'])
        except: pass

        self.combo_currency.clear()
        self.filter_curr.clear()
        self.filter_curr.addItem("Toutes", None)
        try:
            currs = self.manager.currencies.get_all_currencies()
            for c in currs:
                self.combo_currency.addItem(c['code'], c['id'])
                self.filter_curr.addItem(c['code'], c['id'])
        except: pass

    def on_type_changed(self):
        """تحديث الحقول بناءً على نوع المصروف"""
        code = self.combo_type.currentData()
        
        # 1. المستفيد (Beneficiary)
        if code == "OPERATIONAL":
            self.inp_beneficiary.setVisible(False)
            self.lbl_beneficiary.setVisible(False)
        else:
            self.inp_beneficiary.setVisible(True)
            self.lbl_beneficiary.setVisible(True)

        # 2. التصنيف (Category) - [تعديل] إخفاء التصنيف للزكاة
        if code == "ZAKAT":
            self.lbl_category.setVisible(False)
            self.combo_category.setVisible(False)
            # اختيار تصنيف "Zakat" تلقائياً في الخلفية لتجنب خطأ الحفظ
            idx = self.combo_category.findText("Zakat", Qt.MatchContains)
            if idx >= 0:
                self.combo_category.setCurrentIndex(idx)
        else:
            self.lbl_category.setVisible(True)
            self.combo_category.setVisible(True)

    def load_data(self):
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        f_type = self.filter_type.currentData()
        f_loc = self.filter_loc.currentData()
        f_curr = self.filter_curr.currentData()
        
        expenses = self.manager.expenses.get_expenses_history(
            start_date=d_from, end_date=d_to, 
            expense_type=f_type, location_id=f_loc, currency_id=f_curr
        )
        
        self.table.setRowCount(0)
        total_period = 0.0
        
        for row, exp in enumerate(expenses):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(exp['id'])))
            
            dt = exp['expense_date']
            dt_str = dt.strftime("%Y-%m-%d %H:%M") if isinstance(dt, (datetime.date, datetime.datetime)) else str(dt)
            self.table.setItem(row, 1, QTableWidgetItem(dt_str))
            
            t_map = {'OPERATIONAL': 'Opérationnel', 'PERSONAL_DRAWING': 'Personnel', 'ZAKAT': 'Zakat'}
            t_str = t_map.get(exp['expense_type'], exp['expense_type'])
            type_item = QTableWidgetItem(t_str)
            if exp['expense_type'] == 'PERSONAL_DRAWING': type_item.setForeground(QColor("#2980b9"))
            elif exp['expense_type'] == 'ZAKAT': type_item.setForeground(QColor("#8e44ad"))
            self.table.setItem(row, 2, type_item)
            
            self.table.setItem(row, 3, QTableWidgetItem(exp.get('location_name', '-') or '-'))
            
            cat_name = exp.get('category_name') or "Inconnu"
            self.table.setItem(row, 4, QTableWidgetItem(cat_name))
            
            self.table.setItem(row, 5, QTableWidgetItem(exp.get('beneficiary_name', '') or '-'))
            
            amount = float(exp['amount'])
            if not f_curr or f_curr == 1: 
                 total_period += amount

            amt_item = QTableWidgetItem(f"{amount:,.2f}")
            amt_item.setForeground(QColor("#c0392b"))
            amt_item.setFont(QFont("Arial", 10, QFont.Bold))
            self.table.setItem(row, 6, amt_item)
            
            self.table.setItem(row, 7, QTableWidgetItem(exp.get('currency_code', '')))
            self.table.setItem(row, 8, QTableWidgetItem(exp.get('description', '')))
            
            self.table.item(row, 0).setData(Qt.UserRole, exp)

        suffix = "DA" if (not f_curr or f_curr == 1) else "Unités"
        self.lbl_total.setText(f"Total: {total_period:,.2f} {suffix}")

    def save_expense(self):
        amount = self.spin_amount.value()
        category_id = self.combo_category.currentData()
        exp_type = self.combo_type.currentData()
        loc_id = self.combo_location.currentData()
        curr_id = self.combo_currency.currentData()
        beneficiary = self.inp_beneficiary.text().strip()
        desc = self.txt_desc.toPlainText().strip()
        
        if amount <= 0:
            QMessageBox.warning(self, "Erreur", "Montant invalide.")
            return
        if not category_id:
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner une catégorie.")
            return

        try:
            if self.current_edit_id:
                success = self.manager.expenses.update_expense(
                    self.current_edit_id, amount, category_id, desc, exp_type, 
                    beneficiary, loc_id, curr_id
                )
                if success:
                    QMessageBox.information(self, "Succès", "Dépense mise à jour.")
            else:
                new_id = self.manager.expenses.add_expense(
                    amount, category_id, desc, exp_type, beneficiary, 
                    loc_id, curr_id
                )
                
                if new_id:
                    if self.chk_deduct_cash.isChecked() and loc_id:
                        cat_text = self.combo_category.currentText()
                        self.manager.cash_box.add_transaction(
                            location_id=loc_id,
                            currency_id=curr_id,
                            amount=-amount,
                            transaction_type='EXPENSE',
                            description=f"Dépense: {cat_text} ({exp_type})",
                            related_expense_id=new_id
                        )
                    QMessageBox.information(self, "Succès", "Dépense enregistrée.")
                    self.clear_form()
            
            self.load_data()

        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur:\n{str(e)}")

    def delete_expense(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        if QMessageBox.question(self, "Supprimer", "Confirmer la suppression ?", QMessageBox.Yes|QMessageBox.No) == QMessageBox.Yes:
            if self.manager.expenses.delete_expense(data['id']):
                self.load_data()
                self.clear_form()

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.spin_amount.setValue(float(data['amount']))
            
            idx_cat = self.combo_category.findData(data.get('expense_category_id'))
            if idx_cat >= 0: self.combo_category.setCurrentIndex(idx_cat)
            
            idx = self.combo_type.findData(data['expense_type'])
            if idx >= 0: self.combo_type.setCurrentIndex(idx)
            
            idx_loc = self.combo_location.findData(data.get('location_id'))
            if idx_loc >= 0: self.combo_location.setCurrentIndex(idx_loc)

            idx_curr = self.combo_currency.findData(data.get('currency_id'))
            if idx_curr >= 0: self.combo_currency.setCurrentIndex(idx_curr)
            
            self.inp_beneficiary.setText(data.get('beneficiary_name', ''))
            self.txt_desc.setPlainText(data.get('description', ''))
            
            self.chk_deduct_cash.setChecked(False) 
            self.btn_save.setText("Modifier")

    def clear_form(self):
        self.current_edit_id = None
        self.spin_amount.setValue(0)
        
        # إعادة النوع إلى الافتراضي
        idx_op = self.combo_type.findData("OPERATIONAL")
        if idx_op >= 0: self.combo_type.setCurrentIndex(idx_op)
        
        self.combo_category.setCurrentIndex(-1)
        self.inp_beneficiary.clear()
        self.txt_desc.clear()
        self.chk_deduct_cash.setChecked(True)
        self.btn_save.setText("Enregistrer")