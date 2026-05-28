# ui/dialogs/close_session_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QHBoxLayout,
    QMessageBox, QDoubleSpinBox, QLabel, QFrame, QAbstractSpinBox,
    QApplication
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

# 🟢 استدعاء لوحة المفاتيح الافتراضية
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.finance.finance_touch_helpers import (
    build_close_session_summary,
    confirm_finance_summary,
)

class CloseSessionDialog(QDialog):
    def __init__(self, manager, session_id, current_user_role, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Clôture de Session (Remise de Caisse)")

        self.manager = manager
        self.session_id = session_id
        self.current_user_role = current_user_role
        self.vkb = None # متغير لحفظ نسخة الكيبورد

        # 🟢 جعل الحجم متجاوباً مع الشاشات الصغيرة (لا يتجاوز 50% من الارتفاع)
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(700, int(screen.width() * 0.95))
        h = min(650, int(screen.height() * 0.75))
        self.resize(w, h)

        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")

        # استخراج رقم الصندوق (Location ID) من الواجهة الأم (POS)
        self.location_id = 1
        if hasattr(parent, 'session_info'):
            self.location_id = parent.session_info.get('location_id', 1)

        self.currencies = self.manager.currencies.get_all_currencies()

        # جلب الرصيد الفعلي للصندوق من قسم المالية لكل عملة
        self.expected_totals = {}
        for c in self.currencies:
            try:
                bal = self.manager.cash_box.get_balance(location_id=self.location_id, currency_id=c['id'])
                self.expected_totals[c['id']] = float(bal)
            except:
                self.expected_totals[c['id']] = 0.0

        self.init_ui()

    # 🟢 إجبار النافذة على التموضع في أعلى الشاشة تماماً
    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = (screen_geom.height() - self.height()) // 2
        self.move(x, y)

    # 🟢 دوال التحكم في الكيبورد
    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def open_count_numpad(self):
        row = self.table.currentRow()
        if row < 0 and self.table.rowCount() > 0:
            row = 0
            self.table.selectRow(row)
        spin = self.table.cellWidget(row, 2) if row >= 0 else None
        if spin is None:
            QMessageBox.information(
                self,
                "Pavé numérique",
                "Selectionnez une ligne de devise, puis touchez le bouton du pavé numérique.",
            )
            return
        self.close_keyboard()
        pad = VirtualNumpad(
            "Montant compte",
            mode="direct",
            target_widget=spin,
            parent=self,
        )
        pad.exec()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # --- Titre ---
        lbl_title = QLabel("Journal de Caisse - Fermeture")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #c0392b; margin-bottom: 5px;")
        lbl_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_title)

        # --- Tableau des Devises ---
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Devise", "Théorique", "Réel (Compté)", "Écart"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)

        # ارتفاع متناسب لتسهيل اللمس دون أخذ مساحة كبيرة جداً
        self.table.verticalHeader().setDefaultSectionSize(55)
        self.table.setAlternatingRowColors(True)
        apply_touch_table_defaults(self.table)

        self.table.setStyleSheet("""
            QTableWidget { border: 1px solid #dcdde1; font-size: 15px; background-color: white; border-radius: 5px; }
            QHeaderView::section { background-color: #ecf0f1; font-weight: bold; padding: 8px; border-bottom: 2px solid #c0392b; color: #2c3e50; }
        """)
        layout.addWidget(self.table)

        self.load_currencies()

        # --- Notes ---
        note_layout = QHBoxLayout()
        note_lbl = QLabel("Note :")
        note_lbl.setStyleSheet("font-weight: bold; color: #2c3e50; font-size: 14px;")

        self.txt_notes = QLineEdit()
        self.txt_notes.setPlaceholderText("Justification des écarts...")
        self.txt_notes.setFixedHeight(40)
        self.txt_notes.setStyleSheet("border: 1px solid #bdc3c7; border-radius: 4px; padding: 5px; font-size: 14px; background-color: white;")

        apply_touch_input_defaults(self.txt_notes)

        note_layout.addWidget(note_lbl)
        note_layout.addWidget(self.txt_notes)
        layout.addLayout(note_layout)

        # --- Boutons de contrôle ---
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        self.btn_cancel = QPushButton("Annuler")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(45)
        self.btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_cancel.clicked.connect(self.reject)
        apply_touch_button_defaults(self.btn_cancel)

        # 🟢 زر فتح الكيبورد
        self.btn_kb = QPushButton("⌨️ Clavier")
        self.btn_kb.setCursor(Qt.PointingHandCursor)
        self.btn_kb.setFixedHeight(45)
        self.btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_kb.clicked.connect(self.show_virtual_keyboard)
        apply_touch_button_defaults(self.btn_kb)

        self.btn_numpad = QPushButton("Pavé numérique")
        self.btn_numpad.setCursor(Qt.PointingHandCursor)
        self.btn_numpad.setFixedHeight(45)
        self.btn_numpad.setStyleSheet("background-color: #2c3e50; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_numpad.clicked.connect(self.open_count_numpad)
        apply_touch_button_defaults(self.btn_numpad)

        self.btn_confirm = QPushButton("Valider Clôture")
        self.btn_confirm.setIcon(qta.icon("fa5s.check-circle", color="white"))
        self.btn_confirm.setCursor(Qt.PointingHandCursor)
        self.btn_confirm.setFixedHeight(45)
        self.btn_confirm.setStyleSheet("""
            QPushButton { background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px; }
            QPushButton:hover { background-color: #219150; }
        """)
        self.btn_confirm.clicked.connect(self.validate_and_accept)
        apply_touch_button_defaults(self.btn_confirm, primary=True)

        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_kb)
        btn_box.addWidget(self.btn_numpad)
        btn_box.addWidget(self.btn_confirm, stretch=1)
        layout.addLayout(btn_box)

    def load_currencies(self):
        self.table.setRowCount(len(self.currencies))
        for i, curr in enumerate(self.currencies):
            c_id = curr['id']
            expected = self.expected_totals.get(c_id, 0.0)

            # 1. Devise (Code)
            item_code = QTableWidgetItem(f"{curr['code']}")
            item_code.setTextAlignment(Qt.AlignCenter)
            item_code.setFlags(Qt.ItemIsEnabled)
            font = QFont(); font.setBold(True); item_code.setFont(font)
            self.table.setItem(i, 0, item_code)

            # 2. Théorique (Lecture seule)
            item_exp = QTableWidgetItem(f"{expected:,.2f}")
            item_exp.setTextAlignment(Qt.AlignCenter)
            item_exp.setFlags(Qt.ItemIsEnabled)
            item_exp.setBackground(QColor("#f1f3f4"))
            self.table.setItem(i, 1, item_exp)

            # 3. Réel (SpinBox)
            spin = QDoubleSpinBox()
            spin.setRange(-1e9, 1e9)
            spin.setDecimals(2)
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setValue(expected)
            spin.setAlignment(Qt.AlignCenter)

            spin.setStyleSheet("""
                QDoubleSpinBox {
                    font-weight: bold; font-size: 16px; color: #2c3e50;
                    background-color: white; border: 2px solid #bdc3c7;
                    border-radius: 6px; margin: 4px;
                }
                QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: #f1f8ff; }
            """)

            spin.setProperty("expected", expected)
            spin.setProperty("curr_id", c_id)
            apply_touch_input_defaults(spin)
            spin.valueChanged.connect(self.update_diff)
            self.table.setCellWidget(i, 2, spin)

            # 4. Écart (Label)
            lbl_diff = QLabel("0.00")
            lbl_diff.setAlignment(Qt.AlignCenter)
            lbl_diff.setStyleSheet("color: #27ae60; font-weight: bold; font-size: 15px;")
            self.table.setCellWidget(i, 3, lbl_diff)

    def update_diff(self):
        has_alert = False
        for i in range(self.table.rowCount()):
            spin = self.table.cellWidget(i, 2)
            expected = spin.property("expected")
            val = spin.value()
            diff = val - expected

            lbl = self.table.cellWidget(i, 3)
            lbl.setText(f"{diff:+,.2f}")

            if abs(diff) > 0.01:
                color = "#c0392b" if diff < 0 else "#2980b9"
                lbl.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 15px;")
                if abs(diff) > 100:
                    has_alert = True
            else:
                lbl.setStyleSheet("color: #27ae60; font-weight: bold; font-size: 15px;")

        if has_alert:
            self.btn_confirm.setText("Clôturer avec Écart (Signaler)")
            self.btn_confirm.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        else:
            self.btn_confirm.setText("Valider Clôture")
            self.btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")

    def validate_and_accept(self):
        has_diff = False
        msg_details = ""

        for i in range(self.table.rowCount()):
            spin = self.table.cellWidget(i, 2)
            expected = spin.property("expected")
            val = spin.value()
            if abs(val - expected) > 10.0:
                curr_code = self.table.item(i, 0).text()
                diff = val - expected
                has_diff = True
                msg_details += f"- {curr_code} : {diff:+,.2f}\n"

        if has_diff:
            # إخفاء الكيبورد قبل ظهور رسالة التحذير لكي لا تغطي عليها
            self.close_keyboard()
            reply = QMessageBox.warning(self, "Confirmer l'écart",
                f"Attention ! Des écarts ont été détectés :\n{msg_details}\n"
                "Ces écarts seront enregistrés sous votre responsabilité.\n"
                "Voulez-vous continuer ?",
                QMessageBox.Yes | QMessageBox.No)

            if reply == QMessageBox.No:
                return

        if not confirm_finance_summary(
            self,
            "Confirmer la cloture",
            build_close_session_summary(self),
        ):
            return

        self.accept()

    def get_data(self):
        counts = {}
        for i in range(self.table.rowCount()):
            spin = self.table.cellWidget(i, 2)
            curr_id = spin.property("curr_id")
            counts[curr_id] = spin.value()

        return counts, self.txt_notes.text()
