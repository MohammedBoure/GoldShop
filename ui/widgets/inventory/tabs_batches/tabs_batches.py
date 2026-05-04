import os
import json
import random
import datetime

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QGroupBox, QDialog,
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QSpinBox,
    QScrollArea, QSplitter, QGridLayout, QSizePolicy, QAbstractSpinBox,
    QApplication
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.dialogs.supplier_selection import SupplierSelectionDialog
from ui.dialogs.product_name_selection import ProductNameSelectionDialog
from ui.dialogs.price_update import PriceUpdateDialog
from ui.dialogs.printer_label import LabelPrintPreviewDialog
from ui.dialogs.Product_edit import ProductEditDialog
from ui.dialogs.category_selection import CategorySelectionDialog

from .state_manager import StateManager
from .session_table_section import SessionTableSection
from .formInput_section import FormInputSection
from .price_calculator import PriceCalculator



# ============================================================
# 5. InventoryFormTab — الكلاس الرئيسي (يجمع كل شيء)
# ============================================================
class InventoryFormTab(QWidget):
    """
    الواجهة الرئيسية لإضافة المنتجات.
    يتفوض على الكلاسات الفرعية ويُنسق بينها.
    """

    item_saved = Signal()

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self._vkb = None
        self._keyboard_active = False
        self._init_ui()

    # ----------------------------------------------------------
    # بناء الواجهة
    # ----------------------------------------------------------
    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)

        # --- القسم العلوي: نموذج الإدخال ---
        form_box = QGroupBox("📝 Ajouter un Nouvel Article (Saisie Rapide)")
        form_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        form_box.setStyleSheet(
            "QGroupBox { font-weight: bold; font-size: 16px; color: #2980b9;"
            " border: 2px solid #bdc3c7; border-radius: 8px;"
            " margin-top: 10px; padding-top: 20px; background-color: white; }"
        )
        form_layout = QVBoxLayout(form_box)
        form_layout.setContentsMargins(10, 10, 10, 10)
        form_layout.setSpacing(8)

        self.form = FormInputSection(self.manager)
        self.form.recalculate_requested.connect(self._recalculate)
        self.form.combo_item_type.currentIndexChanged.connect(self._on_type_changed)
        form_layout.addWidget(self.form)
        form_layout.addLayout(self._build_action_buttons())

        # --- القسم السفلي: جدول الجلسة ---
        self.session_table = SessionTableSection(self.manager)
        self.session_table._items = []   # تهيئة القائمة
        self.session_table.item_edited.connect(lambda _: self.item_saved.emit())
        self.session_table.item_deleted.connect(lambda _: self.item_saved.emit())

        splitter.addWidget(form_box)
        splitter.addWidget(self.session_table)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([550, 450])

        layout.addWidget(splitter)
        self._splitter = splitter

        # تحميل البيانات الأولية
        self.form.load_combos()
        self.form.restore_state(StateManager.load())
        self._on_type_changed()
        self._apply_splitter_profile()

    def _build_action_buttons(self) -> QGridLayout:
        box = QGridLayout()
        self._action_button_layout = box
        box.setSpacing(10)

        btn_clear = QPushButton(" Vider")
        btn_clear.setIcon(qta.icon("fa5s.eraser", color="#2c3e50"))
        btn_clear.setMinimumHeight(50)
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.setStyleSheet(
            "background-color: #ecf0f1; color: #2c3e50; font-weight: bold;"
            " font-size: 15px; border-radius: 8px;"
        )
        btn_clear.clicked.connect(lambda: self.form.clear(full=True))

        btn_price = QPushButton(" Maj Cours Or")
        btn_price.setMinimumHeight(50)
        btn_price.setIcon(qta.icon("fa5s.chart-line", color="#d35400"))
        btn_price.setCursor(Qt.PointingHandCursor)
        btn_price.setStyleSheet(
            "background-color: #fdf2e9; color: #d35400; font-weight: bold;"
            " font-size: 15px; border: 2px solid #d35400; border-radius: 8px;"
        )
        btn_price.clicked.connect(self._open_price_dialog)

        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setMinimumHeight(50)
        btn_kb.setMinimumWidth(120)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet(
            "background-color: #34495e; color: white; font-size: 15px;"
            " font-weight: bold; border-radius: 8px;"
        )
        btn_kb.clicked.connect(self._show_virtual_keyboard)

        btn_save = QPushButton(" Ajouter le Produit")
        btn_save.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        btn_save.setMinimumHeight(50)
        btn_save.setMinimumWidth(180)
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setStyleSheet(
            "background-color: #27ae60; color: white; font-weight: bold;"
            " font-size: 17px; border-radius: 8px;"
        )
        btn_save.clicked.connect(self._save_item)

        self._action_buttons = [btn_clear, btn_price, btn_kb, btn_save]
        self._arrange_action_buttons()
        return box

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange_action_buttons()
        if self._keyboard_active:
            self._apply_keyboard_layout()
        else:
            self._apply_splitter_profile()

    def _arrange_action_buttons(self):
        if not hasattr(self, "_action_button_layout") or not hasattr(self, "_action_buttons"):
            return

        layout = self._action_button_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

        width = max(1, self.width())
        buttons = self._action_buttons
        if width < 560:
            for row, button in enumerate(buttons):
                layout.addWidget(button, row, 0)
            layout.setColumnStretch(0, 1)
            return

        if width < 820:
            layout.addWidget(buttons[0], 0, 0)
            layout.addWidget(buttons[1], 0, 1)
            layout.addWidget(buttons[2], 1, 0)
            layout.addWidget(buttons[3], 1, 1)
            layout.setColumnStretch(0, 1)
            layout.setColumnStretch(1, 1)
            return

        for col, button in enumerate(buttons):
            layout.addWidget(button, 0, col)
            layout.setColumnStretch(col, 1 if col == len(buttons) - 1 else 0)

    def _apply_splitter_profile(self):
        if not hasattr(self, "_splitter") or self._keyboard_active:
            return

        height = max(1, self.height())
        if height < 720:
            self._splitter.setSizes([int(height * 0.64), int(height * 0.36)])
        else:
            self._splitter.setSizes([int(height * 0.56), int(height * 0.44)])

    def _apply_keyboard_layout(self):
        if not self._vkb or not self._vkb.isVisible():
            self._restore_layout()
            return

        keyboard_height = max(self._vkb.height(), self._vkb.sizeHint().height(), 260)
        window_space_reserved = self._keyboard_reserves_window_space()
        self.form.set_compact_mode(True)
        self.session_table.hide()

        bottom_margin = 10 if window_space_reserved else min(keyboard_height + 16, max(140, int(self.height() * 0.48)))
        self.layout().setContentsMargins(10, 10, 10, bottom_margin)
        self._splitter.setSizes([max(260, self.height() - bottom_margin - 20), 0])
        QTimer.singleShot(0, self.form.ensure_current_field_visible)

    def _keyboard_reserves_window_space(self):
        try:
            if self.window().property("_goldshop_keyboard_space_reserved"):
                return True
            token = getattr(self._vkb, "_space_token", None)
            return bool(token and token.valid and token.target == self.window())
        except RuntimeError:
            return False

    # ----------------------------------------------------------
    # Slots
    # ----------------------------------------------------------
    def _on_type_changed(self):
        is_weight = self.form.combo_item_type.currentData() == "WEIGHT"
        self.form.toggle_weight_fields(is_weight)
        if is_weight:
            self._recalculate()

    def _recalculate(self):
        if self.form.combo_item_type.currentData() != "WEIGHT":
            return
        tc, sp = PriceCalculator.compute(
            weight      = self.form.spin_weight.value(),
            metal_cost  = self.form.spin_metal_cost.value(),
            labor_cost  = self.form.spin_labor_cost.value(),
            margin      = self.form.spin_profit_margin.value(),
            margin_type = self.form.combo_margin_type.currentData(),
        )
        self.form.spin_total_cost.setValue(tc)
        self.form.spin_selling_price.setValue(sp)

    def _save_item(self):
        data = self.form.get_form_data()
        if not data["name"]:
            QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
            return

        new_id = self.manager.inventory.add_item(**data)
        if not new_id:
            return

        self.item_saved.emit()

        new_item = self.manager.inventory.get_item_by_id(new_id) or {
            "id": new_id, **data,
            "barcode": data["barcode"] or "-",
        }

        self.session_table.prepend(new_item)
        StateManager.save(self.form.build_state())
        self.form.clear(full=False)
        self.form.inp_barcode.setFocus()

    def _open_price_dialog(self):
        dialog = PriceUpdateDialog(self.manager, self)
        if dialog.exec():
            self.refresh_data()
            self.item_saved.emit()

    def _show_virtual_keyboard(self):
        if not self._vkb:
            self._vkb = VirtualKeyboardDialog(self)
            self._vkb.finished.connect(self._restore_layout)

        self._keyboard_active = True
        self._vkb.show()
        self._vkb.raise_()
        QTimer.singleShot(30, self._apply_keyboard_layout)
        QTimer.singleShot(120, self._apply_keyboard_layout)

    def _restore_layout(self):
        self._keyboard_active = False
        self.form.set_compact_mode(False)
        self.layout().setContentsMargins(10, 10, 10, 10)
        self.session_table.show()
        self._apply_splitter_profile()

    # ----------------------------------------------------------
    # API عام
    # ----------------------------------------------------------
    def refresh_data(self):
        self.form.load_combos()
