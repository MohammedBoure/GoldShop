from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton,
    QMessageBox, QLabel, QDialog,
    QDoubleSpinBox, QAbstractSpinBox,
    QSizePolicy, QApplication
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QColor

from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)


class PaymentDistributionDialog(QDialog):
    @staticmethod
    def requires_distribution(cart_items, total_paid, tolerance: float = 0.05) -> bool:
        total_paid = float(total_paid or 0)
        payable_items = [
            item for item in (cart_items or [])
            if float(item.get('cart_line_total', 0)) > tolerance
        ]
        if len(payable_items) <= 1:
            return False
        total_cart_price = sum(float(item.get('cart_line_total', 0)) for item in payable_items)
        if total_paid <= tolerance:
            return False
        return total_paid < (total_cart_price - tolerance)

    def __init__(self, cart_items, total_paid, parent=None):
        super().__init__(parent)
        self.cart_items = cart_items
        self.total_paid = float(total_paid)
        self.vkb = None

        self.total_cart_price = sum(float(item.get('cart_line_total', 0)) for item in self.cart_items)
        self.total_weight = sum(float(item.get('cart_sold_weight', 0)) for item in self.cart_items)
        self.global_rate = (self.total_cart_price / self.total_weight) if self.total_weight > 0 else 1.0

        self.unpaid_amount = self.total_cart_price - self.total_paid
        self.unpaid_weight = (self.unpaid_amount / self.global_rate) if self.global_rate > 0 else 0.0

        self.setWindowTitle("Repartition de l'acompte produit")
        self.resize(950, 550)

        self.setWindowFlags(Qt.Dialog | Qt.WindowTitleHint | Qt.CustomizeWindowHint)

        self.setStyleSheet("""
            QDialog { background-color: white; border: 2px solid #2c3e50; }
            QTableWidget { font-size: 15px; border: 1px solid #dcdde1; }
            QHeaderView::section { background-color: #f8f9fa; font-size: 14px; font-weight: bold; padding: 10px; color: #2c3e50; }
            QDoubleSpinBox { font-size: 18px; font-weight: bold; color: #2c3e50; border: 2px solid #bdc3c7; border-radius: 6px; padding: 5px; }
            QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: #f1f8ff; }
        """)
        self.init_ui()
        self.auto_distribute()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(10, self.move_to_top)

    def move_to_top(self):
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        self.move(x, 10)

    def show_virtual_keyboard(self):
        from ui.tools.virtual_keyboard import VirtualKeyboardDialog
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

    def open_numpad_for_spinbox(self, spinbox, title="Acompte produit"):
        from ui.tools.virtual_numpad import VirtualNumpad

        pad = VirtualNumpad(
            title,
            mode="direct",
            target_widget=spinbox,
            allow_decimal=True,
            parent=self,
        )
        return pad.exec()

    def create_numpad_button(self, spinbox, title="Acompte produit"):
        button = QPushButton("123")
        button.setToolTip("Pavé numérique")
        apply_touch_button_defaults(button)
        button.clicked.connect(lambda: self.open_numpad_for_spinbox(spinbox, title))
        return button

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(15, 15, 15, 15)

        # --- معلومات علوية ---
        info_layout = QHBoxLayout()
        self.lbl_info = QLabel(f"Acompte produit a repartir: {self.total_paid:,.2f} DA")
        self.lbl_info.setStyleSheet("font-size: 18px; font-weight: bold; color: #2980b9; padding: 5px;")

        self.lbl_debt = QLabel()
        if self.total_weight > 0:
            self.lbl_debt.setText(f"Reste versement apres paiement: {self.unpaid_weight:,.2f} g")
        else:
            self.lbl_debt.setText(f"Reste versement apres paiement: {self.unpaid_amount:,.2f} DA")
        self.lbl_debt.setStyleSheet("font-size: 18px; font-weight: bold; color: #8e44ad; background-color: #f4ecf8; border-radius: 6px; padding: 8px;")

        self.lbl_remaining = QLabel("Reste a repartir: 0.00 DA")
        self.lbl_remaining.setStyleSheet("font-size: 18px; font-weight: bold; color: #c0392b; padding: 5px;")

        info_layout.addWidget(self.lbl_info)
        info_layout.addStretch()
        info_layout.addWidget(self.lbl_debt)
        info_layout.addStretch()
        info_layout.addWidget(self.lbl_remaining)
        layout.addLayout(info_layout)

        # --- الجدول ---
        self.table = QTableWidget(len(self.cart_items), 5)
        apply_touch_table_defaults(self.table)
        self.table.setHorizontalHeaderLabels(["Article (Poids)", "Prix total", "Acompte produit", "Reste produit", "Statut"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)

        self.table.verticalHeader().setDefaultSectionSize(65)
        self.table.verticalHeader().setVisible(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.table)

        self.spinboxes = []
        for i, item in enumerate(self.cart_items):
            name = item.get('name', 'Article')
            price = float(item.get('cart_line_total', 0))
            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            weight = float(item.get('cart_sold_weight', 0)) if is_weight else 0

            # عمود 0: الاسم
            name_display = f"{name} ({weight:.2f}g)" if is_weight else f"{name}"
            it_name = QTableWidgetItem(name_display)
            it_name.setFont(QFont("", 11, QFont.Bold))
            self.table.setItem(i, 0, it_name)

            # عمود 1: السعر الكلي للمنتج
            it_price = QTableWidgetItem(f"{price:,.2f}")
            it_price.setTextAlignment(Qt.AlignCenter)
            it_price.setFont(QFont("", 12, QFont.Bold))
            self.table.setItem(i, 1, it_price)

            # عمود 2: الإدخال مع الأزرار السريعة
            spin = QDoubleSpinBox()
            spin.setRange(0, price)
            spin.setDecimals(2)
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setAlignment(Qt.AlignCenter)
            apply_touch_input_defaults(spin)
            spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            spin.valueChanged.connect(self.calculate_remaining)
            self.spinboxes.append(spin)

            # زر إدراج الباقي
            btn_fill_rest = QPushButton("⏬ Reste")
            btn_fill_rest.setCursor(Qt.PointingHandCursor)
            btn_fill_rest.setToolTip("Repartir ici tout le montant restant de l'acompte produit")
            apply_touch_button_defaults(btn_fill_rest, primary=True)
            btn_fill_rest.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; border-radius: 4px; padding: 0 10px;")
            btn_fill_rest.clicked.connect(lambda checked=False, idx=i: self.fill_remaining_for_item(idx))

            btn_numpad = self.create_numpad_button(spin, f"Acompte produit - {name}")

            # زر التصفير
            btn_clear_row = QPushButton("❌")
            btn_clear_row.setCursor(Qt.PointingHandCursor)
            btn_clear_row.setToolTip("Remettre l'acompte produit a zero")
            apply_touch_button_defaults(btn_clear_row, danger=True)
            btn_clear_row.setFixedWidth(48)
            btn_clear_row.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold; border-radius: 4px;")
            btn_clear_row.clicked.connect(lambda checked=False, idx=i: self.clear_item_allocation(idx))

            spin_cont = QWidget()
            spin_lay = QHBoxLayout(spin_cont)
            spin_lay.setContentsMargins(5, 2, 5, 2)
            spin_lay.setSpacing(8)
            spin_lay.addWidget(spin)
            spin_lay.addWidget(btn_numpad)
            spin_lay.addWidget(btn_fill_rest)
            spin_lay.addWidget(btn_clear_row)
            self.table.setCellWidget(i, 2, spin_cont)

            # عمود 3: المتبقي ديناً (وزن أو مبلغ)
            lbl_reste = QLabel("0.00 g")
            lbl_reste.setAlignment(Qt.AlignCenter)
            lbl_reste.setStyleSheet("font-size: 14px; font-weight: bold; color: #e74c3c;")
            self.table.setCellWidget(i, 3, lbl_reste)

            # عمود 4: الحالة
            it_status = QTableWidgetItem("RÉSERVÉ")
            it_status.setTextAlignment(Qt.AlignCenter)
            it_status.setFont(QFont("", 11, QFont.Bold))
            self.table.setItem(i, 4, it_status)

        # --- أزرار التحكم السفلية ---
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        btn_kb = QPushButton("⌨️ Clavier")
        apply_touch_button_defaults(btn_kb)
        btn_kb.setStyleSheet("background-color: #7f8c8d; color: white; font-weight: bold; border-radius: 8px; font-size: 15px; padding: 0 15px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        btn_clear_all = QPushButton("Vider repartition")
        apply_touch_button_defaults(btn_clear_all, danger=True)
        btn_clear_all.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold; border-radius: 8px; font-size: 15px; padding: 0 15px;")
        btn_clear_all.clicked.connect(self.clear_all)

        btn_auto = QPushButton("Auto repartition")
        apply_touch_button_defaults(btn_auto)
        btn_auto.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; border-radius: 8px; font-size: 15px; padding: 0 15px;")
        btn_auto.clicked.connect(self.auto_distribute)

        btn_cancel = QPushButton("❌ Annuler")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.setStyleSheet("background-color: white; color: #c0392b; border: 2px solid #c0392b; font-weight: bold; border-radius: 8px; font-size: 15px; padding: 0 20px;")
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("Creer un versement")
        apply_touch_button_defaults(btn_ok, primary=True)
        btn_ok.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 20px;")
        btn_ok.clicked.connect(self.validate)

        btn_layout.addWidget(btn_kb)
        btn_layout.addWidget(btn_clear_all)
        btn_layout.addWidget(btn_auto)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

    # ==========================
    # دوال التحكم المضافة
    # ==========================
    def fill_remaining_for_item(self, idx):
        """ إعطاء كل المبلغ المتبقي غير الموزع لهذا المنتج المحدد """
        spin = self.spinboxes[idx]
        current_val = spin.value()
        price = float(self.cart_items[idx].get('cart_line_total', 0))

        allocated = sum(s.value() for s in self.spinboxes)
        rem = self.total_paid - allocated

        if rem > 0.01:
            space_left_for_item = price - current_val
            to_add = min(rem, space_left_for_item)
            spin.setValue(current_val + to_add)

    def clear_item_allocation(self, idx):
        """ تصفير سطر واحد """
        self.spinboxes[idx].setValue(0.0)

    def clear_all(self):
        """ تصفير كل السطور """
        for spin in self.spinboxes:
            spin.blockSignals(True)
            spin.setValue(0.0)
            spin.blockSignals(False)
        self.calculate_remaining()

    # ==========================

    def auto_distribute(self):
        self.clear_all() # تصفير قبل التوزيع الآلي لتفادي الأخطاء
        remaining = self.total_paid
        for i, item in enumerate(self.cart_items):
            price = float(item.get('cart_line_total', 0))
            spin = self.spinboxes[i]
            spin.blockSignals(True)
            if remaining >= price:
                spin.setValue(price)
                remaining -= price
            else:
                spin.setValue(remaining)
                remaining = 0
            spin.blockSignals(False)
        self.calculate_remaining()

    def calculate_remaining(self):
        allocated = sum(spin.value() for spin in self.spinboxes)
        rem = self.total_paid - allocated
        self.lbl_remaining.setText(f"Reste a repartir: {rem:,.2f} DA")

        if abs(rem) > 0.01:
            self.lbl_remaining.setStyleSheet("font-size: 18px; font-weight: bold; color: #c0392b; padding: 5px;")
        else:
            self.lbl_remaining.setStyleSheet("font-size: 18px; font-weight: bold; color: #27ae60; padding: 5px;")

        for i, item in enumerate(self.cart_items):
            price = float(item.get('cart_line_total', 0))
            allocated_val = self.spinboxes[i].value()

            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            unpaid_amt = price - allocated_val
            lbl_reste = self.table.cellWidget(i, 3)

            if is_weight:
                weight = float(item.get('cart_sold_weight', 0))
                item_rate = (price / weight) if weight > 0 else 1.0
                rem_weight = (unpaid_amt / item_rate) if item_rate > 0 else 0.0
                lbl_reste.setText(f"{rem_weight:.3f} g")
            else:
                lbl_reste.setText(f"{unpaid_amt:,.0f} DA")

            status_item = self.table.item(i, 4)

            if unpaid_amt <= 0.01:
                status_item.setText("LIVRÉ")
                status_item.setForeground(QColor("#27ae60"))
                lbl_reste.setStyleSheet("font-size: 14px; font-weight: bold; color: #bdc3c7;")
            else:
                status_item.setText("RÉSERVÉ")
                status_item.setForeground(QColor("#c0392b"))
                lbl_reste.setStyleSheet("font-size: 15px; font-weight: bold; color: #e74c3c;")

    def validate(self):
        allocated = sum(spin.value() for spin in self.spinboxes)
        # السماح بتجاوز طفيف جداً بسبب الفواصل العشرية
        if abs(self.total_paid - allocated) > 0.05:
            QMessageBox.warning(
                self,
                "Acompte produit incomplet",
                f"Veuillez repartir la totalite de l'acompte produit "
                f"({self.total_paid:,.2f} DA) avant de valider.\n"
                f"Il reste {self.total_paid - allocated:,.2f} DA a repartir.",
            )
            return

        for i, item in enumerate(self.cart_items):
            payment_amount = self.spinboxes[i].value()
            item['allocated_payment'] = payment_amount
            price = float(item.get('cart_line_total', 0))

            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')

            # 🟢 حساب الوزن المدفوع (Paid Weight) لتخزينه لاحقاً في قاعدة البيانات
            if is_weight:
                weight = float(item.get('cart_sold_weight', 0))
                item_rate = (price / weight) if weight > 0 else 1.0
                paid_weight = (payment_amount / item_rate) if item_rate > 0 else 0.0
                item['allocated_paid_weight'] = paid_weight
                item['remaining_weight'] = max(0.0, weight - paid_weight)
            else:
                item['allocated_paid_weight'] = 0.0
                item['remaining_weight'] = 0.0

            # تحديد حالة القطعة (مُسلمة أو محجوزة كدين)
            item['item_status'] = "LIVRÉ" if (price - payment_amount) <= 0.01 else "RÉSERVÉ"

        self.accept()
