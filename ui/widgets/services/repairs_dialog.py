from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QFormLayout, QGroupBox,
    QComboBox, QDoubleSpinBox, QLabel, QDialog,QSizePolicy,
    QCheckBox, QFrame, QRadioButton, QButtonGroup, QApplication, QScrollArea
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QColor
import qtawesome as qta

# 🟢 استدعاء لوحة المفاتيح الافتراضية
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad
from ui.touch_design import (
    TOUCH_BUTTON_HEIGHT,
    apply_touch_button_defaults,
    apply_touch_input_defaults,
)
from .repair_touch_helpers import repair_status_label, wrap_repair_numpad

# ============================================================
# 🟢 الكلاس الأساسي الموحد (يتحكم في الحجم، التموضع، والكيبورد)
# ============================================================
class TopTouchDialog(QDialog):
    def __init__(self, parent=None, width=600):
        super().__init__(parent)
        self.vkb = None

        self.setStyleSheet("""
            QDialog { background-color: #f8f9fa; }
            QLabel { font-size: 15px; color: #2c3e50; font-weight: bold; }

            QLineEdit, QComboBox, QDoubleSpinBox {
                font-size: 16px;
                padding: 8px;
                border: 2px solid #bdc3c7;
                border-radius: 6px;
                background-color: white;
                min-height: 40px;
                color: #2c3e50;
            }
            QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
                border: 2px solid #3498db;
                background-color: #f1f8ff;
            }
            QComboBox::drop-down { border: none; width: 40px; }

            QGroupBox {
                font-size: 16px;
                font-weight: bold;
                color: #c0392b;
                border: 1px solid #dcdde1;
                border-radius: 6px;
                margin-top: 15px;
                padding-top: 20px;
                background-color: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
                background-color: transparent;
            }
            QRadioButton, QCheckBox {
                font-size: 15px;
                font-weight: bold;
                color: #2c3e50;
            }
            QRadioButton::indicator, QCheckBox::indicator {
                width: 24px;
                height: 24px;
            }
            QScrollArea { border: none; background-color: transparent; }
            QScrollArea > QWidget > QWidget { background-color: transparent; }
        """)

        screen = QApplication.primaryScreen().availableGeometry()
        w = min(width, int(screen.width() * 0.95))
        max_h = int(screen.height() * 0.82)
        self.setMinimumWidth(min(w, 420))
        self.resize(w, min(max_h, max(420, int(screen.height() * 0.62))))
        self.setMaximumHeight(max_h)

    def showEvent(self, event):
        super().showEvent(event)
        screen = QApplication.primaryScreen().availableGeometry()
        x = (screen.width() - self.width()) // 2
        y = (screen.height() - self.height()) // 2
        self.move(x, y)

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()


# ============================================================
# 1. Dialog: Sélection d'Artisan
# ============================================================
class SelectArtisanDialog(TopTouchDialog):
    def __init__(self, artisans, parent=None):
        super().__init__(parent, width=450)
        self.setWindowTitle("Envoyer à l'Artisan")

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(15, 15, 15, 15)

        lbl_title = QLabel("Sélectionnez l'artisan :")
        lbl_title.setStyleSheet("font-size: 18px; color: #c0392b;")
        layout.addWidget(lbl_title)

        self.combo = QComboBox()
        for art in artisans:
            self.combo.addItem(art['name'], art['id'])
        apply_touch_input_defaults(self.combo)
        layout.addWidget(self.combo)

        layout.addStretch()

        # الأزرار
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        btn_cancel.clicked.connect(self.reject)

        btn_confirm = QPushButton("Confirmer")
        apply_touch_button_defaults(btn_confirm, primary=True)
        btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        btn_confirm.clicked.connect(self.accept)

        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_confirm, stretch=1)
        layout.addLayout(btn_box)

    def get_selected_artisan(self):
        return self.combo.currentData()

    def get_selected_artisan_name(self):
        return self.combo.currentText()


class ReceiveFromArtisanDialog(TopTouchDialog):
    def __init__(self, weight_in, locations, currencies, parent=None):
        super().__init__(parent, width=720)
        self.setWindowTitle("Retour de l'Artisan")
        self.weight_in = weight_in

        # ستايل مخصص لدعم اللمس وجعل النافذة أنيقة
        self.setStyleSheet("""
            QDialog { background-color: #f8f9fa; }
            QLabel { font-size: 14px; color: #2c3e50; font-weight: bold; }
            QComboBox, QDoubleSpinBox {
                font-size: 15px; padding: 6px; border: 2px solid #bdc3c7;
                border-radius: 6px; background-color: white; min-height: 46px; color: #2c3e50;
            }
            QComboBox:focus, QDoubleSpinBox:focus { border: 2px solid #3498db; }
            QGroupBox {
                font-size: 15px; font-weight: bold; color: #2980b9;
                border: 1px solid #dcdde1; border-radius: 6px;
                margin-top: 15px; padding-top: 15px; background-color: white;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; }
            QRadioButton, QCheckBox { font-size: 14px; font-weight: bold; color: #2c3e50; }
            QRadioButton::indicator, QCheckBox::indicator { width: 26px; height: 26px; }
        """)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(15, 15, 15, 15)
        outer_layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content_widget = QWidget()
        main_layout = QVBoxLayout(content_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # --- 1. الأوزان ونوع المعدن ---
        grp_metal = QGroupBox("1. Métal, Poids & Différence")
        form_metal = QFormLayout(grp_metal)
        form_metal.setVerticalSpacing(12)

        self.combo_metal_type = QComboBox()
        self.combo_metal_type.addItem("Or (OR)", "OR")
        self.combo_metal_type.addItem("Argent (ARG)", "ARG")
        self.combo_metal_type.currentIndexChanged.connect(self.recalculate_all)
        apply_touch_input_defaults(self.combo_metal_type)

        self.lbl_weight_in = QLabel(f"{weight_in:.2f} g")
        self.lbl_weight_in.setStyleSheet("color: #7f8c8d; font-size: 16px;")

        self.spin_weight_out = QDoubleSpinBox()
        self.spin_weight_out.setRange(0, 10000); self.spin_weight_out.setDecimals(2); self.spin_weight_out.setSuffix(" g")
        self.spin_weight_out.setValue(weight_in)
        self.spin_weight_out.valueChanged.connect(self.recalculate_all)
        apply_touch_input_defaults(self.spin_weight_out)

        self.lbl_diff = QLabel("0.00 g")
        self.lbl_diff.setStyleSheet("color: #2980b9; font-size: 16px;")

        form_metal.addRow("Type de Métal :", self.combo_metal_type)
        form_metal.addRow("Poids Reçu (Entrée) :", self.lbl_weight_in)
        # استخدام دالة مساعدة لدمج حقل الرقم مع زر لوحة الأرقام
        form_metal.addRow("Poids Final (Sortie) :", self.create_numpad_input(self.spin_weight_out, "Saisir le Poids"))
        form_metal.addRow("Différence (Métal) :", self.lbl_diff)
        main_layout.addWidget(grp_metal)

        # --- 2. خيارات التعامل مع الفرق ---
        grp_action = QGroupBox("2. Traitement de la Différence")
        vbox_action = QVBoxLayout(grp_action)
        vbox_action.setSpacing(10)

        self.radio_metal_debt = QRadioButton("Enregistrer comme Dette/Crédit (Métal)")
        self.radio_convert_cash = QRadioButton("Convertir en ESPÈCES (DA)")
        self.radio_metal_debt.setChecked(True)

        self.btn_group = QButtonGroup()
        self.btn_group.addButton(self.radio_metal_debt)
        self.btn_group.addButton(self.radio_convert_cash)

        self.radio_metal_debt.toggled.connect(self.toggle_metal_mode)
        self.radio_convert_cash.toggled.connect(self.toggle_metal_mode)

        self.container_price = QWidget()
        form_price = QFormLayout(self.container_price)
        form_price.setContentsMargins(0, 0, 0, 0)

        self.spin_metal_price = QDoubleSpinBox()
        self.spin_metal_price.setRange(0, 1000000); self.spin_metal_price.setSuffix(" DA")
        self.spin_metal_price.setValue(12000)
        self.spin_metal_price.valueChanged.connect(self.recalculate_all)
        apply_touch_input_defaults(self.spin_metal_price)

        form_price.addRow("Prix du Gramme :", self.create_numpad_input(self.spin_metal_price, "Saisir le Prix"))

        vbox_action.addWidget(self.radio_metal_debt)
        vbox_action.addWidget(self.radio_convert_cash)
        vbox_action.addWidget(self.container_price)
        main_layout.addWidget(grp_action)

        # --- 3. التكاليف والدفع ---
        grp_money = QGroupBox("3. Paiement Final")
        form_money = QFormLayout(grp_money)
        form_money.setVerticalSpacing(10)

        self.spin_labor_cost = QDoubleSpinBox()
        self.spin_labor_cost.setRange(0, 1000000); self.spin_labor_cost.setSuffix(" DA")
        self.spin_labor_cost.valueChanged.connect(self.recalculate_all)
        apply_touch_input_defaults(self.spin_labor_cost)

        self.lbl_metal_value = QLabel("0.00 DA")
        self.lbl_total_due = QLabel("0.00 DA")
        self.lbl_total_due.setStyleSheet("font-size: 18px; font-weight: 900; color: #c0392b;")

        self.chk_pay_now = QCheckBox("Effectuer le paiement maintenant ?")
        self.chk_pay_now.toggled.connect(self.toggle_payment_source)

        self.combo_source = QComboBox()
        for loc in locations:
            icon = "fa5s.cash-register" if loc['type'] == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon), f"{loc['name']} ({loc['type']})", loc['id'])
        apply_touch_input_defaults(self.combo_source)

        self.combo_currency = QComboBox()
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])
        apply_touch_input_defaults(self.combo_currency)

        form_money.addRow("Coût Main d'œuvre :", self.create_numpad_input(self.spin_labor_cost, "Coût Main d'œuvre"))
        form_money.addRow("Valeur du Métal :", self.lbl_metal_value)
        form_money.addRow("TOTAL À PAYER :", self.lbl_total_due)
        form_money.addRow("", self.chk_pay_now)
        form_money.addRow("Caisse :", self.combo_source)
        form_money.addRow("Devise :", self.combo_currency)
        main_layout.addWidget(grp_money)

        # رسالة التأثير
        self.lbl_coffre_impact = QLabel()
        self.lbl_coffre_impact.setAlignment(Qt.AlignCenter)
        self.lbl_coffre_impact.setWordWrap(True)
        main_layout.addWidget(self.lbl_coffre_impact)

        self.toggle_metal_mode()
        self.toggle_payment_source()
        self.recalculate_all()

        main_layout.addStretch()
        scroll.setWidget(content_widget)
        outer_layout.addWidget(scroll, 1)

        # 🟢 الأزرار السفلية (عادية وكبيرة بدون زر الكيبورد النصي)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        self.btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(self.btn_cancel)
        self.btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; border-radius: 6px; font-size: 15px;")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = QPushButton("Valider Réception")
        apply_touch_button_defaults(self.btn_confirm, primary=True)
        self.btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 6px; font-size: 15px;")
        self.btn_confirm.clicked.connect(self.accept)

        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_confirm, stretch=1)
        outer_layout.addLayout(btn_box)

    # 🟢 دالة مساعدة لدمج حقل الإدخال الرقمي مع زر النامباد
    def create_numpad_input(self, spinbox, title):
        container = QWidget()
        lay = QHBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)

        spinbox.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(spinbox)

        btn = QPushButton("123")
        btn.setFixedSize(58, TOUCH_BUTTON_HEIGHT)
        apply_touch_button_defaults(btn)
        btn.setStyleSheet("background-color: #ecf0f1; border: 1px solid #bdc3c7; border-radius: 6px; font-size: 18px;")
        btn.clicked.connect(lambda: self.open_numpad(spinbox, title))
        lay.addWidget(btn)

        return container

    def open_numpad(self, target_widget, title):
        # استدعاء النامباد وربطها مباشرة بالودجت الهدف (SpinBox)
        pad = VirtualNumpad(title=title, mode="direct", target_widget=target_widget, allow_decimal=True, parent=self)
        pad.exec()

    def toggle_metal_mode(self):
        is_cash_mode = self.radio_convert_cash.isChecked()
        self.container_price.setVisible(is_cash_mode)

        if is_cash_mode and self.spin_metal_price.value() in [12000, 250, 0]:
            if self.combo_metal_type.currentData() == "ARG":
                self.spin_metal_price.setValue(250)
            else:
                self.spin_metal_price.setValue(12000)

        self.recalculate_all()

    def toggle_payment_source(self):
        is_paying = self.chk_pay_now.isChecked()
        self.combo_source.setEnabled(is_paying)
        self.combo_currency.setEnabled(is_paying)
        self.update_impact_label()

    def recalculate_all(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in

        sign = "+" if diff > 0 else ""
        color = "#27ae60" if diff > 0 else ("#c0392b" if diff < 0 else "#2980b9")
        self.lbl_diff.setText(f"{sign}{diff:.2f} g")
        self.lbl_diff.setStyleSheet(f"font-weight: bold; color: {color}; font-size: 16px;")

        metal_cash_value = 0.0
        if self.radio_convert_cash.isChecked():
            price = self.spin_metal_price.value()
            metal_cash_value = diff * price
            self.lbl_metal_value.setText(f"{metal_cash_value:,.2f} DA")
            if metal_cash_value > 0:
                self.lbl_metal_value.setStyleSheet("color: #c0392b; font-size: 15px;")
            else:
                self.lbl_metal_value.setStyleSheet("color: #27ae60; font-size: 15px;")
        else:
            metal_name = "Or" if self.combo_metal_type.currentData() == "OR" else "Argent"
            self.lbl_metal_value.setText(f"Enregistré en {metal_name} (0.00 DA)")
            self.lbl_metal_value.setStyleSheet("color: #7f8c8d; font-size: 14px;")

        labor = self.spin_labor_cost.value()
        total = labor + metal_cash_value
        self.lbl_total_due.setText(f"{total:,.2f} DA")
        self.update_impact_label()

    def update_impact_label(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        is_cash = self.radio_convert_cash.isChecked()
        metal_cash_value = diff * self.spin_metal_price.value() if is_cash else 0.0
        total_money = self.spin_labor_cost.value() + metal_cash_value

        metal_name = "Or" if self.combo_metal_type.currentData() == "OR" else "Argent"
        messages = []

        if self.chk_pay_now.isChecked():
            if total_money > 0:
                messages.append(f"⚠️ Espèces : {total_money:,.2f} DA seront RETIRÉS de la caisse.")
            elif total_money < 0:
                messages.append(f"🟢 Espèces : {abs(total_money):,.2f} DA seront DÉPOSÉS dans la caisse.")
        else:
            if total_money > 0:
                messages.append(f"ℹ️ Espèces : {total_money:,.2f} DA enregistrés comme DETTE (à payer).")
            elif total_money < 0:
                messages.append(f"ℹ️ Espèces : {abs(total_money):,.2f} DA enregistrés comme CRÉDIT (en votre faveur).")

        if not is_cash and diff != 0:
            if diff < 0:
                messages.append(f"⚖️ {metal_name} : {abs(diff):.2f} g enregistrés comme CRÉDIT.")
            else:
                messages.append(f"⚖️ {metal_name} : {diff:.2f} g enregistrés comme DETTE.")

        if not messages and total_money == 0:
            self.lbl_coffre_impact.setText("✅ Aucun mouvement financier ou métal.")
            self.lbl_coffre_impact.setStyleSheet("color: #27ae60; font-weight: bold; padding: 10px; font-size: 13px;")
        else:
            self.lbl_coffre_impact.setText("\n".join(messages))
            self.lbl_coffre_impact.setStyleSheet("color: #2c3e50; background-color: #ecf0f1; padding: 8px; border-radius: 5px; border: 1px solid #bdc3c7; font-size: 13px;")

    def get_data(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        is_cash_convert = self.radio_convert_cash.isChecked()
        metal_price = self.spin_metal_price.value() if is_cash_convert else 0
        metal_cash_value = diff * metal_price if is_cash_convert else 0
        labor = self.spin_labor_cost.value()
        total_money = labor + metal_cash_value

        return {
            'weight_out': w_out,
            'metal_diff': diff,
            'metal_code': self.combo_metal_type.currentData(),
            'is_cash_convert': is_cash_convert,
            'metal_cash_value': metal_cash_value,
            'labor_cost': labor,
            'total_money_due': total_money,
            'pay_now': self.chk_pay_now.isChecked(),
            'source_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData()
        }


# ============================================================
# 3. Dialog: Détails de Réparation
# ============================================================
class RepairDetailsDialog(TopTouchDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent, width=550)
        self.setWindowTitle(f"Détails de la Réparation #{data['id']}")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content_widget = QWidget()
        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        header = QLabel(f"Réparation #{data['id']} - Statut: {repair_status_label(data.get('status', 'Inconnu'))}")
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50; padding: 15px; background-color: white; border: 1px solid #dcdde1; border-radius: 8px;")
        layout.addWidget(header)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setVerticalSpacing(15)

        def add_row(label, value, color="#2c3e50", bold=False):
            val_lbl = QLabel(str(value) if value else "-")
            weight = "900" if bold else "normal"
            val_lbl.setStyleSheet(f"color: {color}; font-weight: {weight}; font-size: 16px;")
            form.addRow(QLabel(f"<span style='font-size: 15px; font-weight: bold; color:#7f8c8d;'>{label}</span>"), val_lbl)

        add_row("Client :", data.get('client_name'))
        add_row("Téléphone :", data.get('client_phone'))
        add_row("Article :", data.get('item_description'))

        line1 = QFrame(); line1.setFrameShape(QFrame.HLine); line1.setStyleSheet("color: #bdc3c7;")
        form.addRow(line1)

        add_row("Artisan :", data.get('artisan_name'))
        add_row("Date de Réception :", str(data.get('received_date', ''))[:16])
        add_row("Date Prévue :", str(data.get('delivery_date', ''))[:10])
        add_row("Emplacement :", data.get('current_location'))

        line2 = QFrame(); line2.setFrameShape(QFrame.HLine); line2.setStyleSheet("color: #bdc3c7;")
        form.addRow(line2)

        w_in = float(data.get('weight_in') or 0)
        w_out = float(data.get('weight_out') or 0)
        diff = w_out - w_in if w_out > 0 else 0

        add_row("Poids Entrée :", f"{w_in:.2f} g")
        add_row("Poids Sortie :", f"{w_out:.2f} g" if w_out > 0 else "En attente")

        if w_out > 0:
            color = "#c0392b" if diff < 0 else ("#27ae60" if diff > 0 else "#2c3e50")
            add_row("Différence :", f"{diff:+.2f} g", color=color, bold=True)

        line3 = QFrame(); line3.setFrameShape(QFrame.HLine); line3.setStyleSheet("color: #bdc3c7;")
        form.addRow(line3)

        add_row("Coût Artisan :", f"{float(data.get('labor_cost') or 0):,.2f} DA", bold=True)
        add_row("Prix Client :", f"{float(data.get('client_price') or 0):,.2f} DA", color="#2980b9", bold=True)

        layout.addLayout(form)
        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)

        # أزرار (نافذة قراءة فقط، لذا لا يوجد زر كيبورد)
        btn_box = QHBoxLayout()
        btn_close = QPushButton("Fermer")
        apply_touch_button_defaults(btn_close)
        btn_close.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        btn_close.clicked.connect(self.accept)
        btn_box.addWidget(btn_close)

        main_layout.addLayout(btn_box)


# ============================================================
# 4. Dialog: Edit Repair
# ============================================================
class EditRepairDialog(TopTouchDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent, width=550)
        self.setWindowTitle(f"Modifier Réparation #{data['id']}")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content_widget = QWidget()
        form = QFormLayout(content_widget)
        form.setVerticalSpacing(15)
        form.setContentsMargins(15, 15, 15, 15)
        form.setLabelAlignment(Qt.AlignRight)

        self.inp_client = QLineEdit(data.get('client_name', ''))
        self.inp_phone = QLineEdit(data.get('client_phone', ''))
        self.inp_desc = QLineEdit(data.get('item_description', ''))
        self.combo_task_type = QComboBox()
        self.combo_task_type.addItems(['Reparation', 'Nettoyage', 'Soudage', 'Other'])
        current_task_type = data.get('task_type', 'Reparation')
        index = self.combo_task_type.findText(current_task_type)
        if index >= 0:
            self.combo_task_type.setCurrentIndex(index)
        self.inp_task_desc = QLineEdit(data.get('task_description', ''))
        self.inp_task_desc.setPlaceholderText("Details de l'intervention")

        self.spin_w_in = QDoubleSpinBox()
        self.spin_w_in.setRange(0, 10000); self.spin_w_in.setDecimals(2); self.spin_w_in.setSuffix(" g")
        self.spin_w_in.setValue(float(data.get('weight_in', 0)))

        self.spin_w_out = QDoubleSpinBox()
        self.spin_w_out.setRange(0, 10000); self.spin_w_out.setDecimals(2); self.spin_w_out.setSuffix(" g")
        self.spin_w_out.setValue(float(data.get('weight_out', 0) or 0))

        self.spin_labor = QDoubleSpinBox()
        self.spin_labor.setRange(0, 1000000); self.spin_labor.setSuffix(" DA")
        self.spin_labor.setValue(float(data.get('labor_cost', 0) or 0))

        self.spin_price = QDoubleSpinBox()
        self.spin_price.setRange(0, 1000000); self.spin_price.setSuffix(" DA")
        self.spin_price.setValue(float(data.get('client_price', 0)))

        for widget in (
            self.inp_client,
            self.inp_phone,
            self.inp_desc,
            self.combo_task_type,
            self.inp_task_desc,
            self.spin_w_in,
            self.spin_w_out,
            self.spin_labor,
            self.spin_price,
        ):
            apply_touch_input_defaults(widget)

        def add_styled_row(label_text, widget):
            lbl = QLabel(label_text)
            lbl.setStyleSheet("color: #7f8c8d; font-size: 15px;")
            form.addRow(lbl, widget)

        add_styled_row("Client :", self.inp_client)
        add_styled_row("Téléphone :", self.inp_phone)
        add_styled_row("Description :", self.inp_desc)
        add_styled_row("Type Tâche :", self.combo_task_type)
        add_styled_row("Details Tâche :", self.inp_task_desc)
        add_styled_row("Poids Entrée :", wrap_repair_numpad(self, self.spin_w_in, "Poids entree"))
        add_styled_row("Poids Sortie :", wrap_repair_numpad(self, self.spin_w_out, "Poids sortie"))
        add_styled_row("Coût Artisan :", wrap_repair_numpad(self, self.spin_labor, "Cout artisan"))
        add_styled_row("Prix Client :", wrap_repair_numpad(self, self.spin_price, "Prix client"))

        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)

        # 🟢 الأزرار السفلية (زر الكيبورد موجود هنا لأننا نحتاج إدخال نصوص)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        self.btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(self.btn_cancel)
        self.btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_kb = QPushButton("Clavier")
        apply_touch_button_defaults(self.btn_kb)
        self.btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_kb.clicked.connect(self.show_virtual_keyboard)

        self.btn_save = QPushButton("Enregistrer")
        apply_touch_button_defaults(self.btn_save, primary=True)
        self.btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_save.clicked.connect(self.accept)

        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_kb)
        btn_box.addWidget(self.btn_save, stretch=1)
        main_layout.addLayout(btn_box)

    def get_data(self):
        return (
            self.inp_client.text(), self.inp_phone.text(), self.inp_desc.text(),
            self.combo_task_type.currentText(), self.inp_task_desc.text(),
            self.spin_w_in.value(), self.spin_w_out.value(),
            self.spin_labor.value(), self.spin_price.value()
        )


# ============================================================
# Dialog: Livraison au Client (تسليم الإصلاح للزبون)
# ============================================================
class DeliverToClientDialog(TopTouchDialog):
    def __init__(self, repair_id, client_name, initial_price, locations, currencies, parent=None):
        # عرض مريح للمس (450)
        super().__init__(parent, width=560)
        self.setWindowTitle(f"Livraison Réparation #{repair_id}")
        self.initial_price = float(initial_price or 0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # 🟢 إبراز اسم الزبون ليكون واضحاً
        lbl_info = QLabel(f"<b>Client :</b> {client_name}")
        lbl_info.setStyleSheet("""
            font-weight: bold;
            color: #2980b9;
            font-size: 16px;
            background-color: white;
            padding: 15px;
            border: 1px solid #dcdde1;
            border-radius: 8px;
        """)
        lbl_info.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_info)

        form = QFormLayout()
        form.setVerticalSpacing(15)
        form.setLabelAlignment(Qt.AlignRight)

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 10000000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setValue(self.initial_price)
        # ستايل مخصص للسعر ليكون مميزاً بخط كبير ولون أخضر
        self.spin_amount.setStyleSheet("font-size: 18px; font-weight: bold; color: #27ae60;")
        self.spin_amount.valueChanged.connect(self.update_delivery_summary)
        apply_touch_input_defaults(self.spin_amount)

        self.combo_currency = QComboBox()
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])

        self.combo_currency.currentIndexChanged.connect(self.update_suffix)
        self.combo_currency.currentIndexChanged.connect(self.update_delivery_summary)
        apply_touch_input_defaults(self.combo_currency)

        self.combo_source = QComboBox()
        import qtawesome as qta
        for loc in locations:
            icon = "fa5s.cash-register" if loc.get('type') == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon), f"{loc['name']}", loc['id'])
        self.combo_source.currentIndexChanged.connect(self.update_delivery_summary)
        apply_touch_input_defaults(self.combo_source)

        # 🟢 تحسين شكل خانة الاختيار (التحصيل الفوري)
        self.chk_pay = QCheckBox("Encaisser le paiement dans la caisse")
        self.chk_pay.setChecked(True)
        self.chk_pay.setStyleSheet("font-weight: bold; color: #2c3e50; font-size: 15px; margin-top: 10px;")
        self.chk_pay.toggled.connect(self.toggle_payment)
        self.chk_pay.toggled.connect(self.update_delivery_summary)

        def add_styled_row(label_text, widget):
            lbl = QLabel(label_text)
            lbl.setStyleSheet("font-weight: bold; color: #7f8c8d; font-size: 15px;")
            form.addRow(lbl, widget)

        add_styled_row("Montant Final :", wrap_repair_numpad(self, self.spin_amount, "Montant client"))
        add_styled_row("Devise :", self.combo_currency)
        add_styled_row("Caisse :", self.combo_source)

        layout.addLayout(form)
        layout.addWidget(self.chk_pay)

        self.lbl_payment_summary = QLabel()
        self.lbl_payment_summary.setWordWrap(True)
        self.lbl_payment_summary.setStyleSheet(
            "font-size: 15px; color: #2c3e50; background-color: white; "
            "padding: 12px; border: 1px solid #dcdde1; border-radius: 8px;"
        )
        layout.addWidget(self.lbl_payment_summary)
        layout.addStretch()

        # 🟢 الأزرار السفلية الكبيرة (إلغاء و تأكيد)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        self.btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(self.btn_cancel)
        self.btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = QPushButton("Confirmer Livraison")
        apply_touch_button_defaults(self.btn_confirm, primary=True)
        self.btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_confirm.clicked.connect(self.accept)

        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_confirm, stretch=1)
        layout.addLayout(btn_box)

        self.update_suffix()
        self.update_delivery_summary()

    def update_suffix(self):
        curr_code = self.combo_currency.currentText()
        if curr_code in ['OR', 'ARG']:
            self.spin_amount.setSuffix(" g")
            self.spin_amount.setDecimals(3) # 3 فواصل للذهب/الفضة
        else:
            self.spin_amount.setSuffix(" DA")
            self.spin_amount.setDecimals(2)

    def toggle_payment(self):
        is_checked = self.chk_pay.isChecked()
        self.spin_amount.setEnabled(is_checked)
        self.combo_currency.setEnabled(is_checked)
        self.combo_source.setEnabled(is_checked)
        if hasattr(self, "update_delivery_summary"):
            self.update_delivery_summary()

    def update_delivery_summary(self):
        paid = self.spin_amount.value() if self.chk_pay.isChecked() else 0.0
        remaining = self.initial_price - paid
        self.lbl_payment_summary.setText(
            "\n".join(
                [
                    f"Montant attendu : {self.initial_price:,.2f} DA",
                    f"Montant encaisse : {paid:,.2f} {self.spin_amount.suffix().strip() or 'DA'}",
                    f"Reste indicatif : {remaining:,.2f} DA",
                ]
            )
        )

    def get_data(self):
        return {
            'pay_now': self.chk_pay.isChecked(),
            'amount': self.spin_amount.value(),
            'location_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData(),
            'currency_code': self.combo_currency.currentText(),
            'location_name': self.combo_source.currentText(),
        }
