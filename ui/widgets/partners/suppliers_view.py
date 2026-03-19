# ui/widgets/partners/suppliers_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QCheckBox,
    QMessageBox, QComboBox, QDoubleSpinBox, QTextEdit, QLabel, QAbstractItemView,
    QRadioButton, QButtonGroup, QDialog, QDialogButtonBox, QDateEdit, QFrame,
    QSizePolicy
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime
import logging

# 🟢 استدعاء نافذة اختيار القطع من ملف التحويلات
from ui.widgets.finance.transfer_dialog import MetalSelectionDialog
from .supplier_dialogs import (
    SupplierTransactionDialog, 
    SupplierHistoryDialog, 
    _get_supplier_purity
)

# =============================================================================
# 1. نافذة تعديل المعاملة
# =============================================================================
class SupplierEditTransactionDialog(QDialog):
    def __init__(self, trans_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Modifier Opération #{trans_data['id']}")
        self.setFixedSize(420, 260)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.asset_type = trans_data.get('asset_type', 'CURRENCY')

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1_000_000_000)

        if self.asset_type == 'METAL':
            self.spin_amount.setSuffix(" g")
            self.spin_amount.setDecimals(3)
        else:
            self.spin_amount.setSuffix(" DA")
            self.spin_amount.setDecimals(2)

        self.spin_amount.setValue(float(trans_data.get('amount', 0)))

        self.inp_notes = QTextEdit()
        self.inp_notes.setPlainText(str(trans_data.get('description', "")))

        label_text = "Poids (Métal) :" if self.asset_type == 'METAL' else "Montant :"
        form.addRow(label_text, self.spin_amount)
        form.addRow("Notes :", self.inp_notes)

        layout.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("Enregistrer")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def get_data(self):
        return {
            "amount": self.spin_amount.value(),
            "notes": self.inp_notes.toPlainText()
        }

# =============================================================================
# 5. Vue principale des Fournisseurs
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
        self.search_input.setPlaceholderText("🔍 Rechercher (Nom, Tél)…")
        self.search_input.textChanged.connect(self.filter_table)

        self.radio_all          = QRadioButton("Tout")
        self.radio_debt_money   = QRadioButton("Dettes DA")
        self.radio_debt_gold    = QRadioButton("Dettes Or")
        self.radio_debt_silver  = QRadioButton("Dettes Argent 🥈")
        self.radio_all.setChecked(True)

        self.bg_filter = QButtonGroup()
        for rb in (self.radio_all, self.radio_debt_money, self.radio_debt_gold, self.radio_debt_silver):
            self.bg_filter.addButton(rb)
        self.bg_filter.buttonClicked.connect(self.filter_table)

        filter_layout.addWidget(self.search_input)
        for rb in (self.radio_all, self.radio_debt_money, self.radio_debt_gold, self.radio_debt_silver):
            filter_layout.addWidget(rb)
        filter_layout.addStretch()

        table_layout.addLayout(filter_layout)

        self.table = QTableWidget()
        columns = ["ID", "Nom", "Tél", "Titre (‰)", "Solde Or (g)", "Solde Argent (g)", "Solde DA", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(50)
        self.table.clicked.connect(self.on_table_click)

        table_layout.addWidget(self.table)

        form_container = QGroupBox("Fiche Fournisseur")
        form_container.setFixedWidth(400)
        form_layout = QVBoxLayout(form_container)

        form = QFormLayout()
        self.inp_name    = QLineEdit()
        self.inp_phone   = QLineEdit()
        self.inp_address = QTextEdit()
        self.inp_address.setMaximumHeight(50)
        self.combo_metal = QComboBox()

        self.lbl_bal_gold   = QLabel("0.000 g")
        self.lbl_bal_silver = QLabel("0.000 g")
        self.lbl_bal_money  = QLabel("0.00 DA")
        self.lbl_purity     = QLabel("—")

        for lbl, col in (
            (self.lbl_bal_gold,   "#d35400"),
            (self.lbl_bal_silver, "#7f8c8d"),
            (self.lbl_bal_money,  "#2980b9"),
            (self.lbl_purity,     "#6c3483"),
        ):
            lbl.setStyleSheet(f"font-weight: bold; color: {col}; font-size: 14px;")

        self.spin_init_gold   = QDoubleSpinBox(); self.spin_init_gold.setRange(-1e6, 1e6);  self.spin_init_gold.setSuffix(" g")
        self.spin_init_silver = QDoubleSpinBox(); self.spin_init_silver.setRange(-1e6, 1e6); self.spin_init_silver.setSuffix(" g")
        self.spin_init_money  = QDoubleSpinBox(); self.spin_init_money.setRange(-1e9, 1e9);  self.spin_init_money.setSuffix(" DA")

        form.addRow("Nom :",             self.inp_name)
        form.addRow("Tél :",             self.inp_phone)
        form.addRow("Adresse :",         self.inp_address)
        form.addRow("Métal de Base :",   self.combo_metal)
        form.addRow(QLabel("<hr>"))
        form.addRow("Titre :",           self.lbl_purity)
        form.addRow("Solde Or actuel :", self.lbl_bal_gold)
        form.addRow("Solde Arg. actuel:", self.lbl_bal_silver)
        form.addRow("Solde DA actuel :", self.lbl_bal_money)
        form.addRow(QLabel("<hr>"))
        form.addRow("Dette init. Or :",  self.spin_init_gold)
        form.addRow("Dette init. Arg.:", self.spin_init_silver)
        form.addRow("Dette init. DA :",  self.spin_init_money)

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
        form_layout.addSpacing(10)

        self.btn_save   = QPushButton("Enregistrer"); self.btn_save.clicked.connect(self.save_supplier)
        self.btn_clear  = QPushButton("Nouveau");     self.btn_clear.clicked.connect(self.clear_form)
        self.btn_delete = QPushButton("Supprimer");   self.btn_delete.clicked.connect(self.delete_supplier)
        self.btn_delete.setStyleSheet("color: #c0392b;")

        for btn in (self.btn_save, self.btn_clear, self.btn_delete):
            form_layout.addWidget(btn)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_container)

        self.current_edit_id    = None
        self.current_supplier   = None
        self.load_metal_types()
        self.load_data()

    def load_metal_types(self):
        self.combo_metal.clear()
        try:
            metals = self.manager.metal_types.get_all_metal_types()
            for m in metals:
                self.combo_metal.addItem(f"{m['name']}  ({m['purity_value']}‰)", m['id'])
        except: pass

    def load_data(self):
        self.table.setRowCount(0)
        suppliers = self.manager.suppliers.get_all_suppliers()

        for row, sup in enumerate(suppliers):
            self.table.insertRow(row)

            balances = self.manager.suppliers.get_supplier_current_balances(sup['id'])
            total_money, total_gold, total_silver = 0.0, 0.0, 0.0

            for b in balances:
                code = b.get('code', b.get('name', '')).upper()
                if b['type'] == 'METAL':
                    if 'ARG' in code: total_silver += float(b['balance'])
                    else: total_gold += float(b['balance'])
                else:
                    total_money += float(b['balance'])

            sup['live_money'], sup['live_gold'], sup['live_silver'] = total_money, total_gold, total_silver
            purity = _get_supplier_purity(sup, self.manager)
            sup['purity'] = purity

            self.table.setItem(row, 0, QTableWidgetItem(str(sup['id'])))

            name_item = QTableWidgetItem(sup['name'])
            name_item.setData(Qt.UserRole, sup)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(row, 2, QTableWidgetItem(sup.get('phone', '')))

            purity_item = QTableWidgetItem(f"{purity:.0f}‰")
            purity_item.setTextAlignment(Qt.AlignCenter)
            purity_item.setForeground(QColor("#6c3483"))
            self.table.setItem(row, 3, purity_item)

            item_gold = QTableWidgetItem(f"{total_gold:.3f}")
            item_gold.setForeground(QColor("#d35400") if total_gold > 0 else QColor("black"))
            self.table.setItem(row, 4, item_gold)

            item_silver = QTableWidgetItem(f"{total_silver:.3f}")
            item_silver.setForeground(QColor("#7f8c8d") if total_silver > 0 else QColor("black"))
            self.table.setItem(row, 5, item_silver)

            item_money = QTableWidgetItem(f"{total_money:,.2f}")
            item_money.setForeground(QColor("#2980b9") if total_money > 0 else QColor("black"))
            self.table.setItem(row, 6, item_money)

            cell_widget = QWidget()
            lay_btns = QHBoxLayout(cell_widget)
            lay_btns.setContentsMargins(0, 0, 0, 0)
            lay_btns.setAlignment(Qt.AlignCenter)

            btn_edit = QPushButton()
            btn_edit.setIcon(qta.icon("fa5s.edit", color="#546e7a"))
            btn_edit.setFixedSize(32, 32)
            btn_edit.clicked.connect(lambda _, r=row: self.select_and_open_trans(r))

            lay_btns.addWidget(btn_edit)
            self.table.setCellWidget(row, 7, cell_widget)

        self.filter_table()

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 1).data(Qt.UserRole)
        if not data: return

        self.current_edit_id = data['id']
        self.current_supplier = data

        self.inp_name.setText(data['name'])
        self.inp_phone.setText(data.get('phone', ''))
        self.inp_address.setPlainText(data.get('address', ''))

        idx = self.combo_metal.findData(data.get('base_metal_type_id'))
        if idx >= 0: self.combo_metal.setCurrentIndex(idx)

        purity = data.get('purity', _get_supplier_purity(data, self.manager))
        self.lbl_purity.setText(f"{purity:.0f}‰")
        self.lbl_bal_gold.setText(f"{data.get('live_gold', 0):.3f} g")
        self.lbl_bal_silver.setText(f"{data.get('live_silver', 0):.3f} g")
        self.lbl_bal_money.setText(f"{data.get('live_money', 0):,.2f} DA")

        self.spin_init_gold.setValue(float(data.get('initial_balance_gold', 0)))
        self.spin_init_silver.setValue(float(data.get('initial_balance_silver', 0)))
        self.spin_init_money.setValue(float(data.get('initial_balance_money', 0)))

        self.btn_trans.setEnabled(True)
        self.btn_history.setEnabled(True)
        self.btn_save.setText("Modifier")

    def select_and_open_trans(self, row: int):
        self.table.selectRow(row)
        self.on_table_click()
        self.open_transaction_dialog()

    def clear_form(self):
        self.current_edit_id = None
        self.current_supplier = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.lbl_purity.setText("—")
        self.lbl_bal_gold.setText("0.000 g")
        self.lbl_bal_silver.setText("0.000 g")
        self.lbl_bal_money.setText("0.00 DA")
        self.spin_init_gold.setValue(0)
        self.spin_init_silver.setValue(0)
        self.spin_init_money.setValue(0)
        self.btn_trans.setEnabled(False)
        self.btn_history.setEnabled(False)
        self.btn_save.setText("Enregistrer")

    def open_transaction_dialog(self):
        if not self.current_edit_id: return

        supplier_name = self.inp_name.text()
        purity = _get_supplier_purity(self.current_supplier or {}, self.manager)
        balances = self.manager.suppliers.get_supplier_current_balances(self.current_edit_id)

        dlg = SupplierTransactionDialog(
            supplier_name=supplier_name,
            supplier_purity=purity,
            balances=balances,
            manager=self.manager,
            parent=self,
        )

        if not dlg.exec(): return

        data = dlg.get_final_data()
        success, msg = self.manager.suppliers.process_multi_mode_settlement(
            self.current_edit_id, data, 1
        )

        if success:
            if data['apply_to_coffre']:
                for item in data['items']:
                    # 🟢 1. التعامل مع القطع الفيزيائية (تحديث المخزون)
                    if item['mode'] == 'METAL':
                        if data['is_purchase']:
                            # شراء (دخول للخزنة): إضافة قطعة جديدة
                            self.manager.treasury_metals.add_metal(
                                location_id=data['coffre_id'],
                                currency_id=item['source_id'],
                                gross_weight=item['paid_value'],
                                loss_weight=0.0,
                                purity=item['titre_paye'],
                                is_assayed=item.get('is_assayed', False),
                                description=f"Achat fournisseur: {supplier_name} | {item['note']}",
                                user_id=1
                            )
                        else:
                            # دفع (خروج من الخزنة): سحب القطع المحددة
                            for m_id in item.get('metal_ids', []):
                                self.manager.treasury_metals.consume_metal(m_id)

                    # 🟢 2. المعالجة المحاسبية لفارق العيار (الخسارة/الربح في التحويل)
                    if item.get('is_casse') and item.get('perte', 0) != 0 and not data['is_purchase']:
                        self.manager.cash_box.add_transaction(
                            location_id=data['coffre_id'],
                            currency_id=item['source_id'],
                            amount=-item['perte'],
                            transaction_type='WITHDRAWAL',
                            description=(
                                f"Ajustement titre (Fournisseur: {supplier_name}) : "
                                f"payé {item['paid_value']:.3f}g @{item['titre_paye']:.0f}‰ "
                                f"→ compte {item['value']:.3f}g @{data['supplier_purity']:.0f}‰"
                            ),
                        )
            self.load_data()
            QMessageBox.information(self, "Succès", "✅ Opération enregistrée avec succès.")
        else:
            QMessageBox.critical(self, "Erreur", f"❌ Échec : {msg}")

    def open_history_dialog(self):
        if not self.current_edit_id: return
        dlg = SupplierHistoryDialog(self.current_edit_id, self.inp_name.text(), self.manager, self)
        dlg.exec()
        self.load_data()

    def filter_table(self):
        text = self.search_input.text().lower()
        mode = "all"
        if self.radio_debt_money.isChecked(): mode = "money"
        elif self.radio_debt_gold.isChecked(): mode = "gold"
        elif self.radio_debt_silver.isChecked(): mode = "silver"

        for row in range(self.table.rowCount()):
            data_item = self.table.item(row, 1)
            if not data_item: continue
            data = data_item.data(Qt.UserRole) or {}
            match_text = text in data.get('name', '').lower()
            match_mode = True

            if mode == "money" and data.get('live_money', 0) <= 0: match_mode = False
            if mode == "gold" and data.get('live_gold', 0) <= 0: match_mode = False
            if mode == "silver" and data.get('live_silver', 0) <= 0: match_mode = False

            self.table.setRowHidden(row, not (match_text and match_mode))

    def save_supplier(self):
        name = self.inp_name.text().strip()
        if not name: return
        metal_id = self.combo_metal.currentData()

        if self.current_edit_id:
            self.manager.suppliers.update_supplier(
                self.current_edit_id, name, self.inp_phone.text(),
                self.inp_address.toPlainText(), metal_id,
                self.spin_init_gold.value(), self.spin_init_money.value(), self.spin_init_silver.value()
            )
        else:
            self.manager.suppliers.add_supplier(
                name, self.inp_phone.text(), self.inp_address.toPlainText(),
                metal_id, self.spin_init_gold.value(), self.spin_init_money.value(), self.spin_init_silver.value()
            )
        self.load_data()
        self.clear_form()

    def delete_supplier(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(
            self, "Confirmation", "Êtes-vous sûr de vouloir supprimer ce fournisseur ?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            if self.manager.suppliers.delete_supplier(self.current_edit_id):
                self.load_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer.")