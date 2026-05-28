# ui/widgets/partners/supplier_dialogs.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QCheckBox,
    QMessageBox, QComboBox, QDoubleSpinBox, QTextEdit, QLabel, QAbstractItemView,
    QRadioButton, QButtonGroup, QDialog, QDialogButtonBox, QDateEdit, QFrame,
    QApplication, QScrollArea, QInputDialog
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

from database.system_logger import active_user_id

# استدعاء نافذة اختيار القطع الفيزيائية ولوحات المفاتيح
from ui.widgets.finance.transfer_dialog import MetalSelectionDialog
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.partners.supplier_touch_helpers import confirm_settlement

# =============================================================================
# 1. نافذة تعديل المعاملة
# =============================================================================
class SupplierEditTransactionDialog(QDialog):
    def __init__(self, trans_data, parent=None):
        super().__init__(parent)
        self.trans_data = trans_data
        mode_title = f"Modifier Opération #{trans_data['id']}"
        self.setWindowTitle(mode_title)

        self.setFixedSize(650, 420)
        self.vkb = None

        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        self.init_ui(mode_title)

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = 10
        self.move(x, y)

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def open_numpad(self, target_widget, title):
        self.close_keyboard()
        pad = VirtualNumpad(title, mode="direct", target_widget=target_widget, parent=self)
        pad.exec()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def init_ui(self, title_text):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(15, 10, 15, 10)

        lbl_title = QLabel(f"📝 {title_text}")
        lbl_title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50;")
        main_layout.addWidget(lbl_title)

        form_frame = QFrame()
        form_frame.setStyleSheet("background-color: white; border-radius: 8px; padding: 10px;")
        form = QFormLayout(form_frame)
        form.setVerticalSpacing(15)

        input_style = """
            font-size: 16px; padding: 5px 10px; border: 2px solid #bdc3c7;
            border-radius: 6px; background-color: #f9f9f9; color: #2c3e50;
        """
        lbl_style = "font-size: 15px; font-weight: bold; color: #34495e;"

        self.asset_type = self.trans_data.get('asset_type', 'CURRENCY')
        money_amount = float(self.trans_data.get('money_amount') or 0)
        weight_amount = float(self.trans_data.get('weight_amount') or 0)
        self.show_money = self.asset_type in ('CURRENCY', 'MIXED') or money_amount > 0
        self.show_weight = self.asset_type in ('METAL', 'MIXED') or weight_amount > 0

        self.spin_money = QDoubleSpinBox()
        self.spin_money.setRange(0, 1_000_000_000)
        self.spin_money.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin_money.setFixedHeight(45)
        self.spin_money.setDecimals(2)
        self.spin_money.setSuffix(" DA")
        self.spin_money.setValue(money_amount)
        self.spin_money.setStyleSheet(input_style + " font-weight: bold; color: #2980b9;")

        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 1_000_000)
        self.spin_weight.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin_weight.setFixedHeight(45)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")
        self.spin_weight.setValue(weight_amount)
        self.spin_weight.setStyleSheet(input_style + " font-weight: bold; color: #c0392b;")
        self.spin_amount = self.spin_weight if self.show_weight and not self.show_money else self.spin_money

        self.inp_notes = QTextEdit()
        self.inp_notes.setPlainText(str(self.trans_data.get('description', "")))
        self.inp_notes.setFixedHeight(60)
        self.inp_notes.setStyleSheet(input_style)

        amt_lay = QHBoxLayout()
        amt_lay.setContentsMargins(0, 0, 0, 0)
        amt_lay.addWidget(self.spin_amount)
        btn_num = QPushButton("🔢")
        btn_num.setFixedSize(60, 45)
        btn_num.setCursor(Qt.PointingHandCursor)
        btn_num.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-size: 20px;")
        btn_num.clicked.connect(lambda: self.open_numpad(self.spin_amount, "Montant"))
        amt_lay.addWidget(btn_num)

        lbl_amt = QLabel("Poids (Métal) :" if self.asset_type == 'METAL' else "Montant :")
        lbl_amt.setStyleSheet(lbl_style)
        lbl_notes = QLabel("Notes :")
        lbl_notes.setStyleSheet(lbl_style)

        form.addRow(lbl_amt, amt_lay)
        form.addRow(lbl_notes, self.inp_notes)

        main_layout.addWidget(form_frame)
        main_layout.addStretch()

        btn_box = QHBoxLayout()

        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedHeight(50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.clicked.connect(self.reject)

        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        apply_touch_button_defaults(btn_kb)
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        btn_save = QPushButton("✔ Enregistrer")
        btn_save.setFixedHeight(50)
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        btn_save.clicked.connect(self.accept)

        btn_box.addWidget(btn_cancel, 1)
        btn_box.addWidget(btn_kb, 1)
        btn_box.addWidget(btn_save, 2)

        main_layout.addLayout(btn_box)

    def get_data(self):
        return {
            "amount": self.spin_amount.value(),
            "money": self.spin_money.value() if self.show_money else None,
            "weight": self.spin_weight.value() if self.show_weight else None,
            "notes": self.inp_notes.toPlainText()
        }


# =============================================================================
# 2. نافذة السجل (History Dialog)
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

        filter_group = QGroupBox("Filtre & Période")
        filter_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 16px; color: #2980b9; }")
        filter_layout = QHBoxLayout(filter_group)
        filter_layout.setContentsMargins(15, 15, 15, 15)

        current_year = datetime.date.today().year
        date_style = "font-size: 16px; font-weight: bold; padding: 5px 10px; border: 2px solid #bdc3c7; border-radius: 6px; min-height: 45px; background-color: #f9f9f9;"

        lbl_du = QLabel("Du :")
        lbl_du.setStyleSheet("font-size: 16px; font-weight: bold;")
        filter_layout.addWidget(lbl_du)

        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate(current_year, 1, 1))
        self.date_from.setStyleSheet(date_style)
        filter_layout.addWidget(self.date_from)

        lbl_au = QLabel("Au :")
        lbl_au.setStyleSheet("font-size: 16px; font-weight: bold;")
        filter_layout.addWidget(lbl_au)

        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate(current_year, 12, 31))
        self.date_to.setStyleSheet(date_style)
        filter_layout.addWidget(self.date_to)

        btn_filter = QPushButton(" Appliquer")
        btn_filter.setFixedHeight(45)
        btn_filter.setIcon(qta.icon("fa5s.filter", color="white"))
        btn_filter.setStyleSheet("background-color: #2980b9; color: white; font-size: 16px; font-weight: bold; padding: 0 20px; border-radius: 6px;")
        btn_filter.clicked.connect(self.load_history)
        filter_layout.addWidget(btn_filter)

        filter_layout.addStretch()

        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setFixedHeight(45)
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.setStyleSheet("background-color: #f1f2f6; color: #2c3e50; font-weight: bold; font-size: 16px; padding: 0 20px; border-radius: 6px; border: 1px solid #dcdde1;")
        btn_refresh.clicked.connect(self.load_history)
        filter_layout.addWidget(btn_refresh)

        layout.addWidget(filter_group)

        self.table = QTableWidget()
        columns = ["ID", "Date", "Bon", "Compte", "Type", "Poids / Equiv. (g)", "Montant (DA)", "Solde compte", "Notes", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(9, QHeaderView.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(65)
        self.table.setStyleSheet("""
            QTableWidget { font-size: 15px; border: 1px solid #dcdde1; border-radius: 8px; background-color: white; }
            QHeaderView::section { background-color: #ecf0f1; font-weight: bold; padding: 12px; border-bottom: 2px solid #2980b9; color: #2c3e50; font-size: 14px;}
            QTableWidget::item { padding: 5px; }
        """)

        layout.addWidget(self.table)

        btn_close = QPushButton("Fermer")
        btn_close.setFixedHeight(55)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 18px; border-radius: 6px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

        self.load_history()

    @staticmethod
    def _with_running_account_balances(history):
        running = {}
        for item in reversed(history):
            code = item.get("supplier_account_code") or "DEFAULT"
            balance = running.setdefault(code, {"weight": 0.0, "money": 0.0})
            balance["weight"] += float(item.get("weight_delta") or 0)
            balance["money"] += float(item.get("money_delta") or 0)
            item["_running_weight"] = balance["weight"]
            item["_running_money"] = balance["money"]
        return history

    def load_history(self):
        self.table.setRowCount(0)
        d_start = self.date_from.date().toPython()
        d_end   = self.date_to.date().toPython()

        history = self._with_running_account_balances(self.manager.suppliers.get_supplier_history(
            self.supplier_id, d_start, d_end
        ))

        bold_font   = QFont("Segoe UI", 12, QFont.Bold)
        normal_font = QFont("Segoe UI", 12)
        shown_reversal_operations = set()

        for row_idx, item in enumerate(history):
            self.table.insertRow(row_idx)

            id_item = QTableWidgetItem(str(item['id']))
            id_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 0, id_item)

            date_str = (item['transaction_date'].strftime("%Y-%m-%d %H:%M")
                        if item.get('transaction_date') else "-")
            date_item = QTableWidgetItem(date_str)
            date_item.setFont(normal_font)
            date_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 1, date_item)

            operation_id = item.get("operation_id")
            operation_type = item.get("supplier_operation_type") or ""
            document_text = f"#{operation_id} {operation_type}" if operation_id else "LEGACY"
            self.table.setItem(row_idx, 2, QTableWidgetItem(document_text))
            self.table.setItem(
                row_idx, 3, QTableWidgetItem(item.get("supplier_account_code") or "DEFAULT")
            )

            t_type       = str(item.get('type', ''))
            display_type = t_type
            color        = QColor("black")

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
            self.table.setItem(row_idx, 4, type_item)

            weight_delta = float(item.get('weight_delta') or 0)
            money_delta = float(item.get('money_delta') or 0)
            asset_name = item.get('asset_name', 'DA')

            w_item = QTableWidgetItem("-")
            m_item = QTableWidgetItem("-")
            w_item.setFont(bold_font); w_item.setTextAlignment(Qt.AlignCenter)
            m_item.setFont(bold_font); m_item.setTextAlignment(Qt.AlignCenter)

            if abs(weight_delta) > 0.000001:
                metal_code = f" ({asset_name})" if asset_name in ['ARG', 'OR'] else ""
                w_item.setText(f"{weight_delta:+.3f} g{metal_code}")
                w_item.setForeground(QColor("#d35400") if weight_delta > 0 else QColor("#27ae60"))
            if abs(money_delta) > 0.000001:
                m_item.setText(f"{money_delta:+,.2f} DA".replace(",", " "))
                m_item.setForeground(QColor("#d35400") if money_delta > 0 else QColor("#27ae60"))

            self.table.setItem(row_idx, 5, w_item)
            self.table.setItem(row_idx, 6, m_item)

            running_text = (
                f"{float(item.get('_running_weight') or 0):+.3f} g / "
                f"{float(item.get('_running_money') or 0):+,.2f} DA"
            )
            self.table.setItem(row_idx, 7, QTableWidgetItem(running_text))

            note_item = QTableWidgetItem(str(item.get('description', "")))
            note_item.setFont(normal_font)
            self.table.setItem(row_idx, 8, note_item)

            cell_widget  = QWidget()
            layout_btns  = QHBoxLayout(cell_widget)
            layout_btns.setContentsMargins(4, 4, 4, 4)
            layout_btns.setSpacing(10)
            layout_btns.setAlignment(Qt.AlignCenter)

            if operation_id and operation_id not in shown_reversal_operations:
                btn_reverse = QPushButton()
                btn_reverse.setIcon(qta.icon("fa5s.undo", color="white"))
                btn_reverse.setFixedSize(45, 45)
                btn_reverse.setProperty("permission_key", "supplier_operation_reverse")
                btn_reverse.setToolTip("Contrepasser le document en conservant son origine.")
                btn_reverse.setStyleSheet(
                    "QPushButton { background-color: #c0392b; border-radius: 6px; } "
                    "QPushButton:hover { background-color: #e74c3c; }"
                )
                btn_reverse.clicked.connect(
                    lambda _, op_id=operation_id: self.reverse_operation(op_id)
                )
                layout_btns.addWidget(btn_reverse)
                shown_reversal_operations.add(operation_id)
            else:
                immutable = QLabel("Archive")
                immutable.setToolTip(
                    "Les mouvements financiers publies ne se modifient ni ne se suppriment directement."
                )
                layout_btns.addWidget(immutable)
            self.table.setCellWidget(row_idx, 9, cell_widget)

    def open_edit_dialog(self, item_data):
        QMessageBox.warning(
            self,
            "Ecriture protegee",
            "Une ligne financiere publiee ne se modifie pas directement. "
            "Utilisez une contrepassation documentee.",
        )

    def delete_record(self, trans_id):
        QMessageBox.warning(
            self,
            "Ecriture protegee",
            "La suppression directe d'un mouvement fournisseur est interdite. "
            "Utilisez une contrepassation documentee.",
        )

    def reverse_operation(self, operation_id):
        user_id = active_user_id.get()
        if not user_id:
            QMessageBox.critical(self, "Autorisation", "Une session utilisateur est requise.")
            return
        reason, accepted = QInputDialog.getText(
            self, "Contrepassation", "Motif obligatoire de la contrepassation :"
        )
        if not accepted or not reason.strip():
            return
        success, message, _new_id = self.manager.supplier_operations.post_reversal(
            operation_id, user_id, reason.strip()
        )
        if not success:
            QMessageBox.critical(self, "Contrepassation impossible", message)
            return
        self.load_history()
        QMessageBox.information(
            self, "Contrepassation", "Document contrepasse et origine conservee."
        )


# =============================================================================
# 3. نافذة الدفع/الشراء للموردين (متضمنة ميزة التسوية النقدية للذهب - Fixage)
# =============================================================================
class SupplierTransactionDialog(QDialog):
    def __init__(self, supplier_name, supplier_purity, balances, manager, parent=None):
        super().__init__(parent)
        self.manager         = manager
        self.supplier_name   = supplier_name
        self.supplier_purity = float(supplier_purity) if supplier_purity else 750.0
        self.balances        = balances
        self.payment_items   = []
        self.currencies      = self.manager.currencies.get_all_currencies()
        self.vkb = None

        self.selected_metal_ids = []
        self.selected_physical_weight = 0.0
        self.selected_equiv_weight = 0.0

        self.setWindowTitle(f"Règlement : {supplier_name}")

        screen = QApplication.primaryScreen().availableGeometry()
        w = min(1000, int(screen.width() * 0.95))
        h = min(680, int(screen.height() * 0.95))
        self.setFixedSize(w, h)

        self.setStyleSheet("""
            QDialog { background-color: #f8f9fa; }
            QGroupBox { font-size: 15px; font-weight: bold; color: #2c3e50; margin-top: 15px; border: 1px solid #dcdde1; border-radius: 8px; background-color: white;}
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #2980b9; }
            QComboBox, QDoubleSpinBox, QLineEdit {
                font-size: 16px; font-weight: bold; min-height: 45px;
                padding: 5px 10px; border: 2px solid #e0e0e0;
                border-radius: 6px; background-color: #f9f9f9; color: #2c3e50;
            }
            QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
                border: 2px solid #3498db; background-color: white;
            }
            QRadioButton { font-size: 15px; font-weight: bold; color: #2c3e50; padding: 5px; }
            QRadioButton::indicator { width: 22px; height: 22px; }
            QCheckBox { font-size: 15px; font-weight: bold; color: #2c3e50; padding: 5px; }
            QCheckBox::indicator { width: 22px; height: 22px; }

            QScrollArea { border: none; background-color: transparent; }
            QScrollBar:vertical { border: none; background: #f1f1f1; width: 15px; margin: 0px; border-radius: 7px; }
            QScrollBar::handle:vertical { background: #bdc3c7; min-height: 30px; border-radius: 7px; }
            QScrollBar::handle:vertical:hover { background: #95a5a6; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

        self.init_ui()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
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

    def create_numpad_row(self, widget, title):
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(widget)
        btn = QPushButton("🔢")
        btn.setFixedSize(55, 45)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("Pave numerique")
        apply_touch_button_defaults(btn)
        btn.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-size: 20px;")
        btn.clicked.connect(lambda: self.open_numpad(widget, title))
        if not hasattr(self, "numpad_btn"):
            self.numpad_btn = btn
        lay.addWidget(btn)
        return lay

    def reject(self):
        self.close_keyboard()
        super().reject()

    def accept(self):
        if not self.payment_items:
            QMessageBox.warning(
                self,
                "Reglement vide",
                "Ajoutez au moins une ligne de paiement, achat, fixing ou retour avant validation.",
            )
            return
        if not confirm_settlement(self):
            return
        self.close_keyboard()
        super().accept()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 1. HEADER
        header_frame = QFrame()
        header_frame.setFixedHeight(75)
        header_frame.setStyleSheet("background-color: #2c3e50;")

        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(25, 5, 25, 5)

        lbl_title = QLabel(f"RÈGLEMENT FOURNISSEUR : {self.supplier_name.upper()}")
        lbl_title.setStyleSheet("color: white; font-size: 18px; font-weight: bold;")

        right_vbox = QVBoxLayout()
        right_vbox.setSpacing(0)

        self.lbl_display_purity = QLabel(f"{self.supplier_purity:.0f} ‰")
        self.lbl_display_purity.setStyleSheet("color: #f39c12; font-size: 28px; font-weight: 900; border: none;")
        self.lbl_display_purity.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        lbl_sub = QLabel("Titre de Base (Référence)")
        lbl_sub.setStyleSheet("color: #bdc3c7; font-size: 13px; font-weight: bold; border: none;")
        lbl_sub.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        right_vbox.addWidget(self.lbl_display_purity)
        right_vbox.addWidget(lbl_sub)

        h_layout.addWidget(lbl_title, alignment=Qt.AlignVCenter)
        h_layout.addStretch()
        h_layout.addLayout(right_vbox)
        layout.addWidget(header_frame)

        # 2. CONTENT (QScrollArea)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)

        content_widget = QWidget()
        content_widget.setStyleSheet("background-color: transparent;")
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(20, 10, 20, 10)
        content_layout.setSpacing(10)

        # ── Nature de l'opération
        type_group  = QGroupBox("Nature de l'Opération")
        type_layout = QHBoxLayout(type_group)
        self.btn_purchase = QRadioButton("📥 AUGMENTER DETTE (Achat / Comptable)")
        self.btn_payment  = QRadioButton("📤 DIMINUER DETTE (Paiement / Règlement)")
        self.btn_payment.setChecked(True)
        self.btn_purchase.toggled.connect(self._on_op_type_changed)
        self.btn_payment.toggled.connect(self._on_op_type_changed)
        type_layout.addWidget(self.btn_purchase)
        type_layout.addWidget(self.btn_payment)
        content_layout.addWidget(type_group)

        # ── Coffre
        self.coffre_frame = QFrame()
        self.coffre_frame.setStyleSheet("background-color: white; border-radius: 8px; border: 1px solid #dcdde1;")
        coffre_lay = QHBoxLayout(self.coffre_frame)
        coffre_lay.setContentsMargins(10, 10, 10, 10)

        self.chk_real_move = QCheckBox("Répercuter sur le Coffre/Caisse")
        self.chk_real_move.setChecked(True)

        self.combo_coffre = QComboBox()
        self.combo_coffre.setFixedHeight(45)
        self.combo_coffre.setMinimumWidth(250)
        self._load_coffres()

        coffre_lay.addWidget(self.chk_real_move)
        coffre_lay.addSpacing(20)
        coffre_lay.addWidget(self.combo_coffre)
        coffre_lay.addStretch()
        content_layout.addWidget(self.coffre_frame)

        # ── Ajout d'un versement
        add_frame  = QGroupBox("Ajouter une Opération (Panier)")
        add_layout = QVBoxLayout(add_frame)

        row1 = QHBoxLayout()
        lbl_dev = QLabel("Devise / Métal :")
        self.combo_currency = QComboBox()
        self.combo_currency.setFixedHeight(45)
        self.combo_currency.setMinimumWidth(180)
        for c in self.currencies:
            self.combo_currency.addItem(f"{c['name']}  ({c['code']})", c)
        self.combo_currency.currentIndexChanged.connect(self._on_currency_changed)

        self.lbl_val = QLabel("Quantité / Montant :")

        self.spin_val = QDoubleSpinBox()
        self.spin_val.setRange(0, 999_999_999)
        self.spin_val.setDecimals(3)
        self.spin_val.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin_val.setFixedHeight(45)
        self.spin_val.valueChanged.connect(self._update_fixing_total) # 🟢 مراقبة التغيير للفيساج
        self.numpad_lay = self.create_numpad_row(self.spin_val, "Saisie")

        self.btn_select_metals = QPushButton(" Sélect. Pièces (Physique)")
        self.btn_select_metals.setIcon(qta.icon("fa5s.tasks", color="white"))
        self.btn_select_metals.setFixedHeight(45)
        self.btn_select_metals.setStyleSheet("background-color: #d35400; color: white; padding: 0 15px; font-weight: bold; font-size: 15px; border-radius: 6px;")
        self.btn_select_metals.clicked.connect(self.open_metal_selection)
        self.btn_select_metals.setVisible(False)

        row1.addWidget(lbl_dev)
        row1.addWidget(self.combo_currency)
        row1.addSpacing(20)
        row1.addWidget(self.lbl_val)
        row1.addLayout(self.numpad_lay)
        row1.addWidget(self.btn_select_metals)
        row1.addStretch()
        add_layout.addLayout(row1)

        # 🟢 ── قسم التسوية بالدينار (Fixing Frame) ──
        self.fixing_frame = QFrame()
        self.fixing_frame.setStyleSheet("background-color: #e8f8f5; border: 1px dashed #1abc9c; border-radius: 8px;")
        fix_lay = QVBoxLayout(self.fixing_frame)
        fix_lay.setContentsMargins(15, 10, 15, 10)

        self.chk_fixing = QCheckBox("💱 التسوية نقداً (Fixage) : دفع دين المعدن بالدينار")
        self.chk_fixing.setStyleSheet("color: #16a085; font-size: 16px; font-weight: bold;")
        self.chk_fixing.toggled.connect(self._on_fixing_toggled)

        self.fixing_inputs = QWidget()
        f_inp_lay = QHBoxLayout(self.fixing_inputs)
        f_inp_lay.setContentsMargins(0, 10, 0, 0)

        self.spin_fix_price = QDoubleSpinBox()
        self.spin_fix_price.setRange(0, 1000000)
        self.spin_fix_price.setDecimals(2)
        self.spin_fix_price.setSuffix(" DA/g")
        self.spin_fix_price.setFixedHeight(45)
        self.spin_fix_price.valueChanged.connect(self._update_fixing_total)
        self.numpad_fix_price = self.create_numpad_row(self.spin_fix_price, "Prix / g")

        for input_widget in (
            self.combo_coffre,
            self.combo_currency,
            self.spin_val,
            self.spin_fix_price,
        ):
            apply_touch_input_defaults(input_widget)

        self.lbl_fix_total = QLabel("Total: 0.00 DA")
        self.lbl_fix_total.setStyleSheet("font-weight: bold; color: #c0392b; font-size: 18px; padding-left: 15px;")

        f_inp_lay.addWidget(QLabel("Prix unitaire :"))
        f_inp_lay.addLayout(self.numpad_fix_price)
        f_inp_lay.addWidget(self.lbl_fix_total)
        f_inp_lay.addStretch()

        self.fixing_inputs.setVisible(False)
        fix_lay.addWidget(self.chk_fixing)
        fix_lay.addWidget(self.fixing_inputs)
        add_layout.addWidget(self.fixing_frame)
        self.fixing_frame.setVisible(False)

        # ── الأزرار ──
        row_btns = QHBoxLayout()
        btn_append = QPushButton("  Ajouter à la liste")
        btn_append.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        btn_append.setFixedHeight(45)
        btn_append.setStyleSheet("background-color: #27ae60; color: white; padding: 0 20px; font-weight: bold; font-size: 14px; border-radius: 6px;")
        apply_touch_button_defaults(btn_append, primary=True)
        btn_append.clicked.connect(self._add_item)

        self.btn_solder = QPushButton("  Solder Dettes (Argent Uniquement)")
        self.btn_solder.setIcon(qta.icon("fa5s.check-double", color="white"))
        self.btn_solder.setFixedHeight(45)
        self.btn_solder.setStyleSheet("background-color: #8e44ad; color: white; padding: 0 20px; font-weight: bold; font-size: 14px; border-radius: 6px;")
        apply_touch_button_defaults(self.btn_solder)
        self.btn_solder.clicked.connect(self._solder_dette)

        row_btns.addStretch()
        row_btns.addWidget(btn_append)
        row_btns.addWidget(self.btn_solder)
        add_layout.addLayout(row_btns)
        content_layout.addWidget(add_frame)

        # ── Panier
        self.pay_table = QTableWidget(0, 5)
        self.pay_table.setHorizontalHeaderLabels(["Devise", "Quantité / Montant", f"Équiv. Dette ({self.supplier_purity:.0f}‰)", "Notes / Détails", "⛔"])
        hh = self.pay_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.pay_table.verticalHeader().setDefaultSectionSize(55)
        apply_touch_table_defaults(self.pay_table)
        self.pay_table.verticalHeader().setDefaultSectionSize(55)
        self.pay_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.pay_table.setFocusPolicy(Qt.NoFocus)
        self.pay_table.setAlternatingRowColors(True)
        self.pay_table.setMinimumHeight(150)
        self.pay_table.setStyleSheet("""
            QTableWidget { font-size: 14px; border: 2px solid #e0e0e0; border-radius: 6px; background-color: white;}
            QHeaderView::section { background-color: #ecf0f1; font-weight: bold; padding: 10px; border-bottom: 2px solid #2980b9; color: #2c3e50; font-size: 13px;}
        """)
        content_layout.addWidget(self.pay_table)

        self.inp_note = QLineEdit()
        self.inp_note.setFixedHeight(45)
        self.inp_note.setStyleSheet("background-color: white; border: 2px solid #bdc3c7; border-radius: 6px; padding: 5px; font-size: 15px;")
        self.inp_note.setPlaceholderText("Saisissez une note globale (facultatif)…")
        apply_touch_input_defaults(self.inp_note)
        content_layout.addWidget(self.inp_note)

        self.scroll_area.setWidget(content_widget)
        layout.addWidget(self.scroll_area, stretch=1)

        # 3. FOOTER
        bottom_frame = QFrame()
        bottom_frame.setStyleSheet("background-color: #f8f9fa; border-top: 1px solid #eee;")
        bottom_frame.setFixedHeight(80)

        bottom_layout = QHBoxLayout(bottom_frame)
        bottom_layout.setContentsMargins(20, 15, 20, 15)
        bottom_layout.setSpacing(15)

        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedHeight(50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("background-color: white; border: 2px solid #bdc3c7; color: #7f8c8d; border-radius: 6px; font-weight: bold; font-size: 15px; padding: 0 20px;")
        btn_cancel.clicked.connect(self.reject)

        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-weight: bold; font-size: 15px; padding: 0 20px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        self.lbl_totals = QLabel("Total : —")
        self.lbl_totals.setStyleSheet("font-weight: bold; color: #c0392b; font-size: 14px; background-color: #fef9e7; padding: 8px; border-radius: 6px;")

        self.btn_validate = QPushButton("✔ Valider")
        self.btn_validate.setFixedHeight(50)
        self.btn_validate.setCursor(Qt.PointingHandCursor)
        self.btn_validate.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; font-size: 15px; border-radius: 6px; padding: 0 20px;")
        apply_touch_button_defaults(self.btn_validate, primary=True)
        self.btn_validate.clicked.connect(self.accept)

        bottom_layout.addWidget(btn_cancel)
        bottom_layout.addWidget(btn_kb)
        bottom_layout.addStretch()
        bottom_layout.addWidget(self.lbl_totals)
        bottom_layout.addWidget(self.btn_validate)

        layout.addWidget(bottom_frame)

        self._on_currency_changed()

    def _load_coffres(self):
        try:
            for loc in self.manager.treasury.get_all_locations(only_active=True):
                icon = "🔒" if loc['type'] == 'SAFE' else "🖥️"
                self.combo_coffre.addItem(f"{icon} {loc['name']}", loc['id'])
        except Exception as e:
            print(f"Error loading coffres: {e}")

    def _is_metal_currency(self, curr: dict) -> bool:
        return curr.get('code', '') in ('OR', 'ARG', 'OC')

    def _on_op_type_changed(self):
        self._on_currency_changed()

    def _on_fixing_toggled(self, checked: bool):
        self.fixing_inputs.setVisible(checked)
        if checked:
            # الدفع بالدينار: نطلب إدخال الوزن لتسويته
            self.btn_select_metals.setVisible(False)
            self.spin_val.setVisible(True)
            self.numpad_btn.setVisible(True)
            self.spin_val.setSuffix(" g (Poids)")
            self.lbl_val.setText("Poids d'Or à solder :")
        else:
            # الدفع بقطع معدنية حقيقية
            self.btn_select_metals.setVisible(True)
            self.spin_val.setVisible(False)
            self.numpad_btn.setVisible(False)
            self.lbl_val.setText("Sélection des Pièces :")
        self._update_fixing_total()

    def _update_fixing_total(self):
        if not self.chk_fixing.isChecked() or not self.fixing_frame.isVisible(): return
        weight = self.spin_val.value()
        price = self.spin_fix_price.value()
        total_da = weight * price
        self.lbl_fix_total.setText(f"Total à déduire de la caisse : {total_da:,.2f} DA")

    def _on_currency_changed(self):
        curr = self.combo_currency.currentData()
        if not curr: return

        is_metal = self._is_metal_currency(curr)
        is_purchase = self.btn_purchase.isChecked()
        is_payment = self.btn_payment.isChecked()

        self.chk_real_move.setChecked(True)

        self.selected_metal_ids = []
        self.selected_physical_weight = 0.0
        self.selected_equiv_weight = 0.0
        self.btn_select_metals.setText(" Sélect. Pièces (Physique)")
        self.chk_fixing.setChecked(False)

        # A received metal debt is valid only with the matching physical receipt.
        if is_metal and is_purchase:
            self.coffre_frame.setVisible(True)
            self.btn_solder.setVisible(False)
            self.fixing_frame.setVisible(False)
        else:
            self.coffre_frame.setVisible(True)
            self.btn_solder.setVisible(True)

        if is_metal:
            if is_payment:
                # إظهار خيار التسوية (Fixage)
                self.fixing_frame.setVisible(True)
                self._on_fixing_toggled(self.chk_fixing.isChecked())
            else:
                self.spin_val.setVisible(True)
                self.numpad_btn.setVisible(True)
                self.spin_val.setSuffix(" g")
                self.spin_val.setDecimals(3)
                self.btn_select_metals.setVisible(False)
                self.lbl_val.setText(f"Poids à ajouter (Titre: {self.supplier_purity:.0f}‰) :")
        else:
            self.fixing_frame.setVisible(False)
            self.spin_val.setVisible(True)
            self.numpad_btn.setVisible(True)
            self.spin_val.setSuffix(f"  {curr.get('symbol', curr['code'])}")
            self.spin_val.setDecimals(2)
            self.btn_select_metals.setVisible(False)
            self.lbl_val.setText("Montant :")

    def open_metal_selection(self):
        loc_id = self.combo_coffre.currentData()
        curr = self.combo_currency.currentData()

        if not loc_id or not curr:
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner un coffre et une devise d'abord.")
            return

        dlg = MetalSelectionDialog(self.manager, loc_id, curr['id'], curr['code'], self)
        if dlg.exec():
            self.selected_metal_ids = dlg.selected_ids

            items = self.manager.treasury_metals.get_available_metals(loc_id, curr['id'])
            selected_items = [it for it in items if it['id'] in self.selected_metal_ids]

            total_physical = 0.0
            total_equiv = 0.0

            for it in selected_items:
                w = float(it['net_weight'])
                p = float(it['purity'])
                total_physical += w
                total_equiv += (w * p) / self.supplier_purity

            self.selected_physical_weight = total_physical
            self.selected_equiv_weight = total_equiv
            self.btn_select_metals.setText(f" {len(self.selected_metal_ids)} Pièce(s) | {total_physical:.2f}g")

            self.spin_val.blockSignals(True)
            self.spin_val.setValue(total_physical)
            self.spin_val.blockSignals(False)

    def _make_del_btn(self) -> QPushButton:
        btn = QPushButton()
        btn.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(48, 48)
        apply_touch_button_defaults(btn)
        btn.setStyleSheet("QPushButton { background-color: transparent; border: none; } QPushButton:hover { background-color: #fadbd8; border-radius: 6px; }")
        return btn

    def _remove_row(self, btn: QPushButton):
        idx = self.pay_table.indexAt(btn.parent().pos())
        if idx.isValid():
            row = idx.row()
            self.pay_table.removeRow(row)
            del self.payment_items[row]
            self._refresh_summary()

    def _solder_dette(self):
        if not self.balances:
            QMessageBox.information(self, "Info", "Ce fournisseur n'a pas de dette enregistrée.")
            return

        self.btn_payment.setChecked(True)
        added = False

        for b in self.balances:
            val = float(b.get('balance', 0))
            if val <= 0: continue

            code = b.get('code', b.get('name', '')).upper()
            curr = next((c for c in self.currencies if c['code'] == code), None)
            if not curr: continue

            if any(it['source_id'] == curr['id'] for it in self.payment_items): continue

            is_metal = self._is_metal_currency(curr)
            if is_metal:
                QMessageBox.warning(self, "Attention", "Les dettes en métal nécessitent la sélection manuelle des pièces ou un fixage.")
                continue

            self._add_row(
                mode="MONEY", src_id=curr['id'], src_code=curr['code'], src_name=curr['name'],
                paid_val=val, equiv_val=val, note=f"Solde automatique : {val:,.2f}",
                curr=curr, metal_ids=[], titre_paye=0, is_fixing=False
            )
            added = True

        if not added:
            QMessageBox.information(self, "Info", "Aucune dette en argent à solder (ou déjà dans la liste).")

    def _add_item(self):
        curr = self.combo_currency.currentData()
        if not curr: return

        is_metal = self._is_metal_currency(curr)
        is_payment = self.btn_payment.isChecked()
        is_fixing = self.chk_fixing.isChecked() and self.fixing_frame.isVisible()
        mode = "METAL" if is_metal else "MONEY"

        paid_val = 0.0
        equiv_val = 0.0
        note = ""
        metal_ids = []
        titre_paye = 0.0
        fixing_price = 0.0

        if is_metal:
            if is_payment:
                if is_fixing:
                    weight = self.spin_val.value()
                    price = self.spin_fix_price.value()
                    if weight <= 0 or price <= 0:
                        QMessageBox.warning(self, "Erreur", "Veuillez saisir un poids et un prix valides pour le fixage.")
                        return
                    cash_total = weight * price
                    paid_val = cash_total # القيمة المسحوبة من الصندوق بالدينار
                    equiv_val = weight    # الوزن المنقوص من دين الذهب
                    fixing_price = price
                    titre_paye = self.supplier_purity
                    note = f"FIXAGE (Paiement Espèces) : {weight:.3f}g d'or soldé à {price:,.2f} DA/g | Déduit: {cash_total:,.2f} DA"
                else:
                    if not self.selected_metal_ids:
                        QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins une pièce de la caisse.")
                        return
                    paid_val = self.selected_physical_weight
                    equiv_val = self.selected_equiv_weight
                    metal_ids = self.selected_metal_ids
                    note = f"Paiement Physique ({len(metal_ids)} pièces) | Poids: {paid_val:.3f}g | Equiv: {equiv_val:.3f}g à {self.supplier_purity:.0f}‰"
            else:
                paid_val = self.spin_val.value()
                if paid_val <= 0: return
                equiv_val = paid_val
                titre_paye = self.supplier_purity
                note = f"Augmentation dette (Achat): {paid_val:.3f}g comptabilisé à {self.supplier_purity:.0f}‰"
        else:
            paid_val = self.spin_val.value()
            if paid_val <= 0: return
            equiv_val = paid_val
            note = f"Opération financière (Espèces)."

        self._add_row(mode, curr['id'], curr['code'], curr['name'], paid_val, equiv_val, note, curr, metal_ids, titre_paye, is_fixing, fixing_price)

        self.spin_val.setValue(0)
        self.spin_fix_price.setValue(0)
        self.selected_metal_ids = []
        self.btn_select_metals.setText(" Sélect. Pièces (Physique)")

    def _add_row(self, mode, src_id, src_code, src_name, paid_val, equiv_val, note, curr, metal_ids, titre_paye, is_fixing=False, fixing_price=0.0):
        row = self.pay_table.rowCount()
        self.pay_table.insertRow(row)

        is_metal = (mode == "METAL")
        suffix = "g" if is_metal else curr.get('symbol', src_code)

        if is_fixing:
            item_dev = QTableWidgetItem(f"{src_name} (FIXAGE)")
            item_dev.setForeground(QColor("#16a085"))
            paid_txt = f"{paid_val:,.2f} DA"
            equiv_txt = f"{equiv_val:.3f} g  [{self.supplier_purity:.0f}‰]"
            color_equiv = QColor("#16a085")
        else:
            item_dev = QTableWidgetItem(f"{src_name} ({src_code})")
            paid_txt = (f"{paid_val:.3f} {suffix}" if is_metal else f"{paid_val:,.2f} {suffix}")
            if is_metal:
                equiv_txt = f"{equiv_val:.3f} g  [{self.supplier_purity:.0f}‰]"
                color_equiv = QColor("#8e44ad") if metal_ids else QColor("#2c3e50")
            else:
                equiv_txt = "—"
                color_equiv = QColor("#7f8c8d")

        item_dev.setTextAlignment(Qt.AlignCenter)
        self.pay_table.setItem(row, 0, item_dev)

        item_paid = QTableWidgetItem(paid_txt)
        item_paid.setTextAlignment(Qt.AlignCenter)
        item_paid.setFont(QFont("", -1, QFont.Bold))
        self.pay_table.setItem(row, 1, item_paid)

        item_equiv = QTableWidgetItem(equiv_txt)
        item_equiv.setTextAlignment(Qt.AlignCenter)
        item_equiv.setForeground(color_equiv)
        item_equiv.setFont(QFont("", -1, QFont.Bold))
        self.pay_table.setItem(row, 2, item_equiv)

        item_note = QTableWidgetItem(note)
        self.pay_table.setItem(row, 3, item_note)

        del_btn = self._make_del_btn()
        container = QWidget()
        lay = QHBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setAlignment(Qt.AlignCenter)
        lay.addWidget(del_btn)
        del_btn.clicked.connect(lambda _, b=del_btn: self._remove_row(b))
        self.pay_table.setCellWidget(row, 4, container)

        self.payment_items.append({
            "mode"        : mode,
            "is_fixing"   : is_fixing,
            "fixing_price": fixing_price,
            "source_id"   : src_id,
            "source_name" : src_code,
            "value"       : equiv_val,
            "paid_value"  : paid_val,
            "titre_paye"  : titre_paye,
            "note"        : note,
            "metal_ids"   : metal_ids
        })

        self._refresh_summary()

    def _refresh_summary(self):
        # حساب الديون المعدنية (الذهب والفضة)
        gold = sum(i['value'] for i in self.payment_items if i['source_name'] in ('OR', 'OC'))
        silver = sum(i['value'] for i in self.payment_items if i['source_name'] == 'ARG')

        # حساب الأموال المسحوبة من الدرج (تشمل الدفع النقدي المباشر + أموال الفيساج)
        money = sum(i['paid_value'] for i in self.payment_items if i['mode'] == 'MONEY')
        money += sum(i['paid_value'] for i in self.payment_items if i.get('is_fixing', False))

        parts = []
        if money > 0: parts.append(f"{money:,.2f} DA (Caisse)")
        if gold > 0: parts.append(f"{gold:.3f} g Or  [{self.supplier_purity:.0f}‰]")
        if silver > 0: parts.append(f"{silver:.3f} g Arg")

        self.lbl_totals.setText("Total : " + ("  |  ".join(parts) if parts else "—"))

    def get_final_data(self):
        global_note = self.inp_note.text().strip()
        for item in self.payment_items:
            if global_note:
                item['note'] = (f"{item['note']} | {global_note}" if item['note'] else global_note)

        return {
            "is_purchase"   : self.btn_purchase.isChecked(),
            "items"         : self.payment_items,
            "coffre_id"     : self.combo_coffre.currentData(),
            "apply_to_coffre": self.chk_real_move.isChecked() if self.coffre_frame.isVisible() else False,
            "supplier_purity": self.supplier_purity,
        }

# =============================================================================
# 4. Fonction utilitaire pour récupérer l'étalonnage
# =============================================================================
def _get_supplier_purity(supplier_data: dict, manager) -> float:
    metal_id = supplier_data.get('base_metal_type_id')
    if metal_id:
        try:
            metals = manager.metal_types.get_all_metal_types()
            mt = next((m for m in metals if m['id'] == metal_id), None)
            if mt and mt.get('purity_value'):
                return float(mt['purity_value'])
        except: pass
    return 750.0
