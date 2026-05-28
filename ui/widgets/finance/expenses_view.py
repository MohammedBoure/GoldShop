# ui/widgets/finance/expenses_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QComboBox, QMessageBox, QAbstractItemView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime
import calendar

from ui.deferred_loading import defer_initial_load
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from .expense_dialogs import ExpenseDialog

class ExpensesView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        self.batch_size = 30
        self.current_offset = 0
        self.is_loading = False
        self.all_loaded = False
        self.total_displayed_dzd = 0.0 # المجموع الإجمالي المعروض بالدينار
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        
        self.setStyleSheet("""
            QWidget { font-family: 'Segoe UI', Arial, sans-serif; }
            QLabel { font-size: 14px; font-weight: bold; color: #34495e; }
            QComboBox { font-size: 14px; font-weight: bold; padding: 4px 10px; border: 2px solid #e0e0e0; border-radius: 6px; background-color: #f9f9f9; }
            QComboBox:focus { border: 2px solid #3498db; background-color: white; }
        """)

        # ============================================================
        # 1. شريط الفلترة والأزرار (Header)
        # ============================================================
        header_layout = QHBoxLayout()
        
        lbl_title = QLabel("Gestion des Dépenses")
        lbl_title.setStyleSheet("font-size: 20px; font-weight: 900; color: #2c3e50;")
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()

        btn_add = QPushButton(" ➕ Nouvelle Dépense")
        btn_add.setFixedHeight(40)
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 15px; border-radius: 6px; padding: 0 15px;")
        btn_add.clicked.connect(self.open_add_dialog)
        apply_touch_button_defaults(btn_add, primary=True)
        header_layout.addWidget(btn_add)
        
        layout.addLayout(header_layout)

        filter_frame = QFrame()
        filter_frame.setStyleSheet("background-color: #f8f9fa; border: 1px solid #dcdde1; border-radius: 6px;")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(10, 10, 10, 10)
        filter_layout.setSpacing(10)

        self.filter_month = QComboBox()
        self.filter_month.setFixedHeight(35)
        months = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]
        for i, m in enumerate(months):
            self.filter_month.addItem(m, i + 1)
        self.filter_month.setCurrentIndex(datetime.datetime.now().month - 1)
        apply_touch_input_defaults(self.filter_month)

        self.filter_year = QComboBox()
        self.filter_year.setFixedHeight(35)
        current_year = datetime.datetime.now().year
        for y in range(current_year - 5, current_year + 2):
            self.filter_year.addItem(str(y), y)
        self.filter_year.setCurrentText(str(current_year))
        apply_touch_input_defaults(self.filter_year)

        self.filter_type = QComboBox()
        self.filter_type.setFixedHeight(35)
        self.filter_type.addItems(["All", "OPERATIONAL", "PERSONAL_DRAWING", "ZAKAT"])
        apply_touch_input_defaults(self.filter_type)

        self.filter_location = QComboBox()
        self.filter_location.setFixedHeight(35)
        apply_touch_input_defaults(self.filter_location)

        self.filter_currency = QComboBox()
        self.filter_currency.setFixedHeight(35)
        apply_touch_input_defaults(self.filter_currency)

        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        btn_refresh.setFixedHeight(35)
        btn_refresh.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; font-size: 14px; border-radius: 6px; padding: 0 15px;")
        btn_refresh.clicked.connect(self.refresh_data) # 🟢 ربط بدالة التحديث الكامل
        apply_touch_button_defaults(btn_refresh)

        filter_layout.addWidget(QLabel("Mois:"))
        filter_layout.addWidget(self.filter_month)
        filter_layout.addWidget(QLabel("Année:"))
        filter_layout.addWidget(self.filter_year)
        filter_layout.addWidget(QLabel("Type:"))
        filter_layout.addWidget(self.filter_type)
        filter_layout.addWidget(QLabel("Caisse:"))
        filter_layout.addWidget(self.filter_location)
        filter_layout.addWidget(QLabel("Devise:"))
        filter_layout.addWidget(self.filter_currency)
        filter_layout.addWidget(btn_refresh)
        filter_layout.addStretch()

        layout.addWidget(filter_frame)

        # ============================================================
        # 2. جدول المصاريف (بكامل الشاشة مع عمود المقابل بالدينار)
        # ============================================================
        self.table = QTableWidget()
        cols = ["ID", "Date", "Type", "Catégorie", "Bénéficiaire", "Montant", "Devise", "Équiv (DA)", "Caisse", "Actions"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents) # ID
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents) # Date
        hh.setSectionResizeMode(5, QHeaderView.ResizeToContents) # Montant
        hh.setSectionResizeMode(6, QHeaderView.ResizeToContents) # Devise
        hh.setSectionResizeMode(7, QHeaderView.ResizeToContents) # Equiv DA
        hh.setSectionResizeMode(9, QHeaderView.ResizeToContents) # Actions
        
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setDefaultSectionSize(50) 
        apply_touch_table_defaults(self.table)
        self.table.setStyleSheet("""
            QTableWidget { font-size: 14px; border: 1px solid #dcdde1; border-radius: 6px; background-color: white; }
            QHeaderView::section { background-color: #ecf0f1; font-weight: bold; padding: 10px; border-bottom: 2px solid #2980b9; color: #2c3e50; font-size: 13px;}
            QTableWidget::item { padding: 5px; }
        """)
        
        # 🟢 تفعيل حدث الـ Scroll للـ Lazy Loading
        self.table.verticalScrollBar().valueChanged.connect(self.on_scroll)

        layout.addWidget(self.table, stretch=1)

        # ============================================================
        # 3. شريط الإجمالي بالأسفل (Footer)
        # ============================================================
        self.footer_frame = QFrame()
        self.footer_frame.setStyleSheet("background-color: #fef9e7; border: 1px solid #f1c40f; border-radius: 8px;")
        footer_layout = QHBoxLayout(self.footer_frame)
        footer_layout.setContentsMargins(15, 10, 15, 10)
        
        lbl_total_text = QLabel("💰 Total des dépenses affichées (Équivalent DA) :")
        lbl_total_text.setStyleSheet("font-size: 16px; font-weight: bold; color: #d35400;")
        
        self.lbl_total_value = QLabel("0.00 DA")
        self.lbl_total_value.setStyleSheet("font-size: 22px; font-weight: 900; color: #c0392b;")
        
        footer_layout.addStretch()
        footer_layout.addWidget(lbl_total_text)
        footer_layout.addWidget(self.lbl_total_value)
        
        layout.addWidget(self.footer_frame)

        defer_initial_load(self, self.load_filters)

    def load_filters(self):
        self.filter_location.blockSignals(True)
        self.filter_location.clear()
        self.filter_location.addItem("Toutes les caisses", None)
        try:
            for location in self.manager.treasury.get_all_locations(only_active=True):
                self.filter_location.addItem(location['name'], location['id'])
        except Exception:
            pass
        self.filter_location.blockSignals(False)

        self.filter_currency.blockSignals(True)
        self.filter_currency.clear()
        self.filter_currency.addItem("Toutes les devises", None)
        try:
            for currency in self.manager.currencies.get_all_currencies():
                self.filter_currency.addItem(currency['code'], currency['id'])
        except Exception:
            pass
        self.filter_currency.blockSignals(False)

        self.refresh_data()

    def refresh_data(self):
        """ 🟢 تصفير المتغيرات وإعادة تحميل البيانات من الصفر """
        self.load_data(reset=True)

    def on_scroll(self, value):
        """ 🟢 حدث السكرول: إذا وصل المستخدم للأسفل، نقوم بتحميل الدفعة التالية """
        if value == self.table.verticalScrollBar().maximum():
            if not self.is_loading and not self.all_loaded:
                self.load_data(reset=False)

    def load_data(self, reset=True):
        """ 🟢 دالة جلب البيانات مع دعم الـ Lazy Loading """
        if reset:
            self.current_offset = 0
            self.all_loaded = False
            self.total_displayed_dzd = 0.0
            self.table.setRowCount(0)
            self.lbl_total_value.setText("0.00 DA")
            
        if self.is_loading or self.all_loaded:
            return
            
        self.is_loading = True
        
        month = self.filter_month.currentData()
        year = int(self.filter_year.currentText())
        exp_type = self.filter_type.currentText()
        location_id = self.filter_location.currentData()
        currency_id = self.filter_currency.currentData()
        
        last_day = calendar.monthrange(year, month)[1]
        start_date = f"{year}-{month:02d}-01"
        end_date = f"{year}-{month:02d}-{last_day}"
        
        try:
            expenses = self.manager.expenses.get_expenses_history(
                start_date, end_date, exp_type, location_id, currency_id,
                limit=self.batch_size, offset=self.current_offset
            )
            
            # إذا لم يتم إرجاع بيانات أو كانت أقل من الحد، فهذا يعني أننا وصلنا للنهاية
            if not expenses or len(expenses) < self.batch_size:
                self.all_loaded = True
                
            for exp in expenses:
                row = self.table.rowCount()
                self.table.insertRow(row)
                
                self.table.setItem(row, 0, QTableWidgetItem(str(exp['id'])))
                self.table.setItem(row, 1, QTableWidgetItem(str(exp['expense_date'])[:16]))
                
                type_item = QTableWidgetItem(exp['expense_type'])
                if exp['expense_type'] == 'PERSONAL_DRAWING': type_item.setForeground(QColor("purple"))
                elif exp['expense_type'] == 'ZAKAT': type_item.setForeground(QColor("green"))
                type_item.setFont(QFont("", -1, QFont.Bold))
                self.table.setItem(row, 2, type_item)
                
                self.table.setItem(row, 3, QTableWidgetItem(exp.get('category_name', 'N/A')))
                self.table.setItem(row, 4, QTableWidgetItem(exp.get('beneficiary_name', '')))
                
                curr_code = exp.get('currency_code', 'DZD')
                amt = float(exp['amount'])
                if curr_code in ['OR', 'ARG']:
                    amt_str = f"{amt:,.3f}"
                else:
                    amt_str = f"{amt:,.2f}"

                amt_item = QTableWidgetItem(amt_str)
                amt_item.setFont(QFont("Arial", 12, QFont.Bold))
                amt_item.setForeground(QColor("#c0392b"))
                amt_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, 5, amt_item)
                
                curr_item = QTableWidgetItem(curr_code)
                curr_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, 6, curr_item)
                
                # 🟢 حساب الإجمالي بالدينار
                rate = float(exp.get('exchange_rate_at_time', 1.0))
                equiv_dzd = amt * rate
                self.total_displayed_dzd += equiv_dzd # تحديث إجمالي الواجهة
                
                equiv_item = QTableWidgetItem(f"{equiv_dzd:,.2f} DA")
                equiv_item.setFont(QFont("Arial", 11, QFont.Bold))
                equiv_item.setForeground(QColor("#8e44ad"))
                equiv_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, 7, equiv_item)
                
                self.table.setItem(row, 8, QTableWidgetItem(exp.get('location_name', 'N/A')))
                
                cell_widget = QWidget()
                lay_btns = QHBoxLayout(cell_widget)
                lay_btns.setContentsMargins(4, 4, 4, 4)
                lay_btns.setSpacing(8)
                
                btn_edit = QPushButton()
                btn_edit.setIcon(qta.icon("fa5s.pen", color="white"))
                btn_edit.setFixedSize(48, 48) 
                btn_edit.setCursor(Qt.PointingHandCursor)
                btn_edit.setStyleSheet("background-color: #2980b9; border-radius: 6px;")
                btn_edit.clicked.connect(lambda _, d=exp: self.open_edit_dialog(d))
                apply_touch_button_defaults(btn_edit)
                
                btn_del = QPushButton()
                btn_del.setIcon(qta.icon("fa5s.trash", color="white"))
                btn_del.setFixedSize(48, 48) 
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.setStyleSheet("background-color: #e74c3c; border-radius: 6px;")
                btn_del.clicked.connect(lambda _, eid=exp['id']: self.delete_expense(eid))
                apply_touch_button_defaults(btn_del, danger=True)

                lay_btns.addWidget(btn_edit)
                lay_btns.addWidget(btn_del)
                self.table.setCellWidget(row, 9, cell_widget)
                
            # 🟢 تحديث نص الإجمالي بعد كل دفعة
            self.lbl_total_value.setText(f"{self.total_displayed_dzd:,.2f} DA")
            self.current_offset += len(expenses)
                
        except Exception as e:
            print(f"Erreur chargement dépenses: {e}")
        finally:
            self.is_loading = False

    def open_add_dialog(self):
        dlg = ExpenseDialog(self.manager, parent=self)
        if dlg.exec():
            data = dlg.get_data()
            try:
                exp_id = self.manager.expenses.add_expense(
                    data['amount'], data['category_id'], data['desc'], 
                    data['type'], data['beneficiary'], data['location_id'], data['currency_id']
                )
                if exp_id:
                    if data['deduct_cash'] and data['location_id']:
                        if data.get('is_metal'):
                            # 🟢 سحب القطع الفيزيائية المختارة من الخزنة
                            for m_id in data.get('metal_ids', []):
                                self.manager.treasury_metals.consume_metal(m_id)
                        else:
                            # خصم الأموال النقدية
                            cash_desc = f"Paiement Dépense: {data['category_name']} | {data['desc']}"
                            self.manager.cash_box.add_transaction(
                                location_id=data['location_id'],
                                currency_id=data['currency_id'],
                                amount=-data['amount'],
                                transaction_type='EXPENSE',
                                description=cash_desc,
                                related_expense_id=exp_id
                            )
                    self.refresh_data() 
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors de l'enregistrement: {e}")
                
    def open_edit_dialog(self, exp_data):
        dlg = ExpenseDialog(self.manager, edit_data=exp_data, parent=self)
        if dlg.exec():
            data = dlg.get_data()
            try:
                success = self.manager.expenses.update_expense(
                    exp_data['id'], data['amount'], data['category_id'], data['desc'], 
                    data['type'], data['beneficiary'], data['location_id'], data['currency_id']
                )
                if success:
                    self.refresh_data()
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors de la modification: {e}")

    def delete_expense(self, exp_id):
        reply = QMessageBox.question(self, "Confirmation", 
            "Voulez-vous vraiment supprimer cette dépense ?\n(Ceci ne restaurera pas l'argent dans la caisse)",
            QMessageBox.Yes | QMessageBox.No)
            
        if reply == QMessageBox.Yes:
            success = self.manager.expenses.delete_expense(exp_id)
            if success:
                self.refresh_data()
            else:
                QMessageBox.critical(self, "Erreur", "Impossible de supprimer la dépense.")
