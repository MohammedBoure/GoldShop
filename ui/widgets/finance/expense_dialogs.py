# ui/widgets/finance/expense_dialogs.py

import math

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QFormLayout,
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame,
    QTextEdit, QCheckBox, QApplication, QWidget, QAbstractSpinBox,
    QLineEdit
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
import qtawesome as qta

# Virtual Keyboards
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad

# Physical Metal Selection
from ui.widgets.finance.transfer_dialog import MetalSelectionDialog
from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults
from ui.widgets.finance.finance_touch_helpers import (
    build_expense_summary,
    confirm_finance_summary,
)

class ExpenseDialog(QDialog):
    def __init__(self, manager, edit_data=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.edit_data = edit_data
        self.vkb = None

        # Metal physical tracking variables
        self.selected_metal_ids = []
        self.selected_metal_weight = 0.0
        self.selected_equiv_weight = 0.0
        self.is_metal = False

        self._load_defaults()

        mode_title = "MODIFIER DÉPENSE" if edit_data else "NOUVELLE DÉPENSE"
        self.setWindowTitle(mode_title)

        # 🟢 تقليص الارتفاع الكلي لتوفير مساحة للوحة المفاتيح
        self.setFixedSize(800, 580)

        # Global Background
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")

        self.init_ui(mode_title)
        self.load_combos()

        if self.edit_data:
            self.populate_data()

    def _load_defaults(self):
        """Load default purities for accounting equivalency"""
        self.default_gold_purity = 750.0
        self.default_silver_purity = 925.0
        try:
            import json, os
            if os.path.exists("config.json"):
                with open("config.json", "r", encoding="utf-8") as f:
                    config = json.load(f)
                    if config.get("default_gold_purity"):
                        self.default_gold_purity = float(config["default_gold_purity"])
                    if config.get("default_silver_purity"):
                        self.default_silver_purity = float(config["default_silver_purity"])
        except: pass

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        # 🟢 التصاق النافذة بأعلى الشاشة لترك مساحة سفلية للوحة المفاتيح
        y = 10
        self.move(x, y)

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def open_numpad(self, target_widget, title="Saisie"):
        self.close_keyboard()
        pad = VirtualNumpad(title, mode="direct", target_widget=target_widget, parent=self)
        pad.exec()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def accept_dialog(self):
        if self.is_metal and not self.selected_metal_ids and not self.edit_data:
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins une pièce physique.")
            return
        amount = float(self.spin_amount.value() or 0)
        if not self.is_metal and (not math.isfinite(amount) or amount <= 0):
            QMessageBox.warning(self, "Erreur", "Le montant doit être supérieur à zéro.")
            return
        if not self.combo_location.currentData():
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner une caisse ou un coffre.")
            return
        if not self.combo_category.currentData():
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner une catégorie.")
            return
        if isinstance(self, QWidget) and not confirm_finance_summary(
            self,
            "Confirmer la depense",
            build_expense_summary(self),
        ):
            return

        self.close_keyboard()
        self.accept()

    def init_ui(self, title_text):
        main_layout = QVBoxLayout(self)
        # 🟢 تقليل الهوامش الخارجية
        main_layout.setContentsMargins(15, 10, 15, 10)

        # 1. Header
        lbl_title = QLabel(f"📝 {title_text}")
        lbl_title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50;")
        main_layout.addWidget(lbl_title)

        # 2. Form Content (White Card with Spacing)
        form_frame = QFrame()
        # 🟢 تقليل الحشو الداخلي (padding) للإطار
        form_frame.setStyleSheet("background-color: white; border-radius: 8px; padding: 10px;")
        self.form = QFormLayout(form_frame)
        # 🟢 تقليل المسافة بين الأسطر لحشرها بذكاء دون إفساد اللمس
        self.form.setVerticalSpacing(12)

        # Reusable styles (حجم خط و padding معدل لتوفير المساحة)
        input_style = """
            font-size: 16px; padding: 5px 10px; border: 2px solid #bdc3c7;
            border-radius: 6px; background-color: #f9f9f9; color: #2c3e50;
        """
        lbl_style = "font-size: 15px; font-weight: bold; color: #34495e;"

        # --- Amount Layout ---
        self.amount_container = QWidget()
        amt_lay = QVBoxLayout(self.amount_container)
        amt_lay.setContentsMargins(0, 0, 0, 0)
        amt_lay.setSpacing(5)

        self.numpad_widget = QWidget()
        n_lay = QHBoxLayout(self.numpad_widget)
        n_lay.setContentsMargins(0, 0, 0, 0)
        n_lay.setSpacing(10)

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(3)
        self.spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
        # 🟢 ارتفاع معدل (45px بدلاً من 50px)
        self.spin_amount.setFixedHeight(45)
        self.spin_amount.setStyleSheet(input_style + " font-weight: bold; color: #c0392b;")
        apply_touch_input_defaults(self.spin_amount)
        n_lay.addWidget(self.spin_amount)

        btn_num = QPushButton("🔢")
        btn_num.setObjectName("btn_finance_expense_numpad")
        btn_num.setToolTip("Pavé numérique")
        btn_num.setFixedSize(60, 45)
        btn_num.setCursor(Qt.PointingHandCursor)
        btn_num.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-size: 20px;")
        btn_num.clicked.connect(lambda: self.open_numpad(self.spin_amount, "Montant"))
        apply_touch_button_defaults(btn_num)
        n_lay.addWidget(btn_num)

        self.btn_select_metals = QPushButton(" Sélect. Pièces")
        self.btn_select_metals.setIcon(qta.icon("fa5s.tasks", color="white"))
        self.btn_select_metals.setFixedHeight(45)
        self.btn_select_metals.setCursor(Qt.PointingHandCursor)
        self.btn_select_metals.setStyleSheet("background-color: #d35400; color: white; font-weight: bold; font-size: 15px; border-radius: 6px;")
        self.btn_select_metals.clicked.connect(self.open_metal_selection)
        self.btn_select_metals.setVisible(False)
        apply_touch_button_defaults(self.btn_select_metals)

        amt_lay.addWidget(self.numpad_widget)
        amt_lay.addWidget(self.btn_select_metals)

        # --- Other Inputs (كلها بارتفاع 45px للحفاظ على المساحة العمودية) ---
        self.combo_currency = QComboBox()
        self.combo_currency.setFixedHeight(45)
        self.combo_currency.setStyleSheet(input_style)

        self.combo_location = QComboBox()
        self.combo_location.setFixedHeight(45)
        self.combo_location.setStyleSheet(input_style)

        self.combo_type = QComboBox()
        self.combo_type.setFixedHeight(45)
        self.combo_type.setStyleSheet(input_style)
        self.combo_type.addItems(["OPERATIONAL", "PERSONAL_DRAWING", "ZAKAT"])

        self.combo_category = QComboBox()
        self.combo_category.setFixedHeight(45)
        self.combo_category.setStyleSheet(input_style)

        self.inp_beneficiary = QLineEdit()
        self.inp_beneficiary.setFixedHeight(45)
        self.inp_beneficiary.setStyleSheet(input_style)
        self.inp_beneficiary.setPlaceholderText("Ex: Sonelgaz, Employé X...")

        self.txt_desc = QTextEdit()
        # 🟢 تقليل ارتفاع مربع النص
        self.txt_desc.setFixedHeight(55)
        self.txt_desc.setStyleSheet(input_style)
        self.txt_desc.setPlaceholderText("Détails supplémentaires...")

        for widget in (
            self.combo_currency,
            self.combo_location,
            self.combo_type,
            self.combo_category,
            self.inp_beneficiary,
            self.txt_desc,
        ):
            apply_touch_input_defaults(widget)

        self.chk_deduct_cash = QCheckBox(" Déduire automatiquement de la caisse/coffre")
        self.chk_deduct_cash.setChecked(True)
        self.chk_deduct_cash.setStyleSheet("font-size: 15px; font-weight: bold; color: #d35400; margin-top: 5px;")

        # --- Form Assembly ---
        def create_label(text):
            lbl = QLabel(text)
            lbl.setStyleSheet(lbl_style)
            return lbl

        self.form.addRow(create_label("Montant/Poids :"), self.amount_container)
        self.form.addRow(create_label("Devise :"), self.combo_currency)
        self.form.addRow(create_label("Caisse/Coffre :"), self.combo_location)
        self.form.addRow(create_label("Type :"), self.combo_type)
        self.form.addRow(create_label("Catégorie :"), self.combo_category)
        self.form.addRow(create_label("Bénéficiaire :"), self.inp_beneficiary)
        self.form.addRow(create_label("Motif :"), self.txt_desc)

        main_layout.addWidget(form_frame)
        main_layout.addWidget(self.chk_deduct_cash)
        main_layout.addStretch()

        # 3. Footer (Action Buttons)
        bottom_layout = QHBoxLayout()

        # 🟢 تقليل ارتفاع الأزرار السفلية إلى 50px
        btn_cancel = QPushButton("Retour")
        btn_cancel.setFixedHeight(50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        btn_cancel.clicked.connect(self.reject)
        apply_touch_button_defaults(btn_cancel)

        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        apply_touch_button_defaults(btn_kb)

        btn_confirm = QPushButton("✔ Enregistrer la Dépense")
        btn_confirm.setFixedHeight(50)
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-size: 16px; font-weight: bold; border-radius: 6px;")
        btn_confirm.clicked.connect(self.accept_dialog)
        apply_touch_button_defaults(btn_confirm, primary=True)

        bottom_layout.addWidget(btn_cancel, 1)
        bottom_layout.addWidget(btn_kb, 1)
        bottom_layout.addWidget(btn_confirm, 2)

        main_layout.addLayout(bottom_layout)

        self.combo_currency.currentIndexChanged.connect(self.on_currency_changed)

    def load_combos(self):
        self.combo_currency.clear()
        try:
            for c in self.manager.currencies.get_all_currencies():
                self.combo_currency.addItem(c['code'], c['id'])
        except: pass

        self.combo_location.clear()
        try:
            for loc in self.manager.treasury.get_all_locations(only_active=True):
                icon = "🔒" if loc['type'] == 'SAFE' else "🖥️"
                self.combo_location.addItem(f"{icon} {loc['name']}", loc['id'])
        except: pass

        self.combo_category.clear()
        try:
            cats = self.manager.expense_categories.get_all()
            for c in cats:
                self.combo_category.addItem(c['name'], c['id'])
        except: pass

        self.on_currency_changed()

    def on_currency_changed(self):
        curr_text = self.combo_currency.currentText()
        if not curr_text: return

        curr_code = curr_text.split('-')[0].strip()
        self.is_metal = curr_code in ['OR', 'ARG', 'OC']

        if self.is_metal:
            self.numpad_widget.setVisible(False)
            self.btn_select_metals.setVisible(True)
            self.btn_select_metals.setText(" Sélect. Pièces")
            self.selected_metal_ids = []
            self.spin_amount.setValue(0)
            self.spin_amount.setReadOnly(True)
        else:
            self.numpad_widget.setVisible(True)
            self.btn_select_metals.setVisible(False)
            self.spin_amount.setReadOnly(False)

    def open_metal_selection(self):
        loc_id = self.combo_location.currentData()
        curr_id = self.combo_currency.currentData()
        curr_code = self.combo_currency.currentText()

        if not loc_id:
            QMessageBox.warning(self, "Erreur", "Veuillez d'abord sélectionner une caisse ou un coffre.")
            return

        dlg = MetalSelectionDialog(self.manager, loc_id, curr_id, curr_code, self)
        if dlg.exec():
            self.selected_metal_ids = dlg.selected_ids

            items = self.manager.treasury_metals.get_available_metals(loc_id, curr_id)
            selected_items = [it for it in items if it['id'] in self.selected_metal_ids]

            total_physical = 0.0
            total_equiv = 0.0

            base_purity = self.default_gold_purity if 'OR' in curr_code.upper() else self.default_silver_purity

            for it in selected_items:
                w = float(it['net_weight'])
                p = float(it['purity'])
                total_physical += w
                total_equiv += (w * p) / base_purity

            self.selected_metal_weight = total_physical
            self.selected_equiv_weight = total_equiv

            self.btn_select_metals.setText(f" {len(self.selected_metal_ids)} Pièce(s) | Poids: {total_physical:.2f}g | Équiv: {total_equiv:.3f}g")

            self.spin_amount.blockSignals(True)
            self.spin_amount.setValue(total_equiv)
            self.spin_amount.blockSignals(False)

    def populate_data(self):
        amount = float(self.edit_data['amount'])

        idx_type = self.combo_type.findText(self.edit_data['expense_type'])
        if idx_type >= 0: self.combo_type.setCurrentIndex(idx_type)

        idx_cat = self.combo_category.findData(self.edit_data.get('expense_category_id'))
        if idx_cat >= 0: self.combo_category.setCurrentIndex(idx_cat)

        idx_loc = self.combo_location.findData(self.edit_data.get('location_id'))
        if idx_loc >= 0: self.combo_location.setCurrentIndex(idx_loc)

        idx_curr = self.combo_currency.findData(self.edit_data.get('currency_id'))
        if idx_curr >= 0: self.combo_currency.setCurrentIndex(idx_curr)

        self.spin_amount.setValue(amount)

        self.inp_beneficiary.setText(self.edit_data.get('beneficiary_name', ''))
        self.txt_desc.setPlainText(self.edit_data.get('description', ''))

        self.chk_deduct_cash.setChecked(False)
        self.chk_deduct_cash.setEnabled(False)

        if self.is_metal:
            self.btn_select_metals.setText(f" Équiv: {self.edit_data['amount']}g (Déjà consommé)")
            self.btn_select_metals.setEnabled(False)

    def get_data(self):
        return {
            'amount': self.spin_amount.value(),
            'currency_id': self.combo_currency.currentData(),
            'location_id': self.combo_location.currentData(),
            'type': self.combo_type.currentText(),
            'category_id': self.combo_category.currentData(),
            'category_name': self.combo_category.currentText(),
            'beneficiary': self.inp_beneficiary.text().strip(),
            'desc': self.txt_desc.toPlainText().strip(),
            'deduct_cash': self.chk_deduct_cash.isChecked(),
            'is_metal': self.is_metal,
            'metal_ids': self.selected_metal_ids
        }
