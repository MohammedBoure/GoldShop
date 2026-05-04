import random
import datetime

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QComboBox, QDoubleSpinBox, QLabel, QSpinBox, QScrollArea,
    QGridLayout, QSizePolicy, QAbstractSpinBox, QScroller, QApplication,
    QAbstractItemView
)
from PySide6.QtCore import QEvent, Qt, Signal, QTimer
import qtawesome as qta

from ui.tools.touch_choice_popup import TouchChoicePopup



# ============================================================
# 3. FormInputSection — قسم حقول الإدخال
# ============================================================
class FormInputSection(QWidget):
    """
    يحتوي على جميع حقول الإدخال (باركود، اسم، نوع، مورد…)
    والـ QScrollArea الخاص بها.
    يُصدر إشارة recalculate_requested عند تغيير أي قيمة مؤثرة.
    """

    recalculate_requested = Signal()

    _INPUT_STYLE = (
        "QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {"
        " font-size: 16px; font-weight: bold; padding: 5px 10px;"
        " border: 2px solid #bdc3c7; border-radius: 8px; background-color: #f9f9f9;"
        "}"
    )
    _FOCUS_STYLE = (
        "QLineEdit:focus, QDoubleSpinBox:focus,"
        " QSpinBox:focus, QComboBox:focus"
        " { border: 2px solid #3498db; background-color: white; }"
    )

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._compact_mode = False
        self._field_labels = []
        self._field_layouts = []
        self._focus_field_map = {}
        self._choice_popup = None
        self._active_choice_kind = None
        self._product_name_choices = []
        self._category_choices = []
        self._supplier_choices = []
        self._build_ui()

    # ----------------------------------------------------------
    # بناء الواجهة
    # ----------------------------------------------------------
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        scroll = self.scroll
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        QScroller.grabGesture(scroll.viewport(), QScroller.TouchGesture)

        self.content_shell = QWidget()
        shell_layout = QHBoxLayout(self.content_shell)
        shell_layout.setContentsMargins(8, 4, 8, 4)
        shell_layout.setSpacing(0)

        self.content = QWidget()
        content = self.content
        content.setMaximumWidth(1480)
        content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.grid = QGridLayout(content)
        grid = self.grid
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(15)
        grid.setHorizontalSpacing(25)

        shell_layout.addStretch(1)
        shell_layout.addWidget(content, 100)
        shell_layout.addStretch(1)

        s = self._INPUT_STYLE + self._FOCUS_STYLE

        # --- Barcode ---
        self.inp_barcode = QLineEdit()
        self.inp_barcode.setFixedHeight(45)
        self.inp_barcode.setStyleSheet(s)

        btn_gen = QPushButton()
        btn_gen.setIcon(qta.icon("fa5s.magic", color="#d4af37"))
        btn_gen.setFixedSize(50, 45)
        btn_gen.setCursor(Qt.PointingHandCursor)
        btn_gen.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        btn_gen.clicked.connect(self._generate_barcode)
        bc_widget = self._hbox(self.inp_barcode, btn_gen)

        # --- Name ---
        self.inp_name = QLineEdit()
        self.inp_name.setFixedHeight(45)
        self.inp_name.setPlaceholderText("Saisir manuellement ou choisir...")
        self.inp_name.setStyleSheet(s)

        btn_name = QPushButton()
        btn_name.setIcon(qta.icon("fa5s.list-ul", color="#2980b9"))
        btn_name.setFixedSize(50, 45)
        btn_name.setCursor(Qt.PointingHandCursor)
        btn_name.setToolTip("Choisir depuis la liste pré-définie")
        btn_name.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        btn_name.clicked.connect(self._open_name_dialog)
        self.name_choice_anchor = self._hbox(self.inp_name, btn_name)

        # --- Item type ---
        self.combo_item_type = QComboBox()
        self.combo_item_type.setFixedHeight(45)
        self.combo_item_type.setStyleSheet(s)
        self.combo_item_type.addItem("Au Poids (Or/Argent)", "WEIGHT")
        self.combo_item_type.addItem("À la Pièce (Montres, Accessoires)", "PIECE")

        # --- Category ---
        self.combo_category = QComboBox()
        self.combo_category.setFixedHeight(45)
        self.combo_category.setStyleSheet(s)

        btn_cat = QPushButton()
        btn_cat.setIcon(qta.icon("fa5s.list-ul", color="#2980b9"))
        btn_cat.setFixedSize(50, 45)
        btn_cat.setCursor(Qt.PointingHandCursor)
        btn_cat.setToolTip("Choisir une catégorie")
        btn_cat.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        btn_cat.clicked.connect(self._open_category_dialog)
        self.category_choice_anchor = self._hbox(self.combo_category, btn_cat)

        # --- Metal / Location ---
        self.combo_metal = QComboBox()
        self.combo_metal.setFixedHeight(45)
        self.combo_metal.setStyleSheet(s)

        self.combo_location = QComboBox()
        self.combo_location.setFixedHeight(45)
        self.combo_location.setStyleSheet(s)

        # --- Supplier ---
        self.combo_supplier = QComboBox()
        self.combo_supplier.setFixedHeight(45)
        self.combo_supplier.setStyleSheet(s)

        btn_supp = QPushButton()
        btn_supp.setIcon(qta.icon("fa5s.list-ul", color="#2980b9"))
        btn_supp.setFixedSize(50, 45)
        btn_supp.setCursor(Qt.PointingHandCursor)
        btn_supp.setToolTip("Choisir un fournisseur")
        btn_supp.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        btn_supp.clicked.connect(self._open_supplier_dialog)
        self.supplier_choice_anchor = self._hbox(self.combo_supplier, btn_supp)

        # --- Spinboxes ---
        self.spin_weight      = self._dspin(suffix=" g",     max_val=10000,     decimals=3)
        self.spin_qty         = self._spin(suffix=" pcs",    max_val=10000,     default=1)
        self.spin_metal_cost  = self._dspin(suffix=" DA/g",  max_val=1_000_000)
        self.spin_labor_cost  = self._dspin(suffix=" DA/g",  max_val=1_000_000)
        self.spin_total_cost  = self._dspin(suffix=" DA",    max_val=100_000_000)
        self.spin_selling_price = self._dspin(suffix=" DA",  max_val=100_000_000)

        # --- Margin ---
        self.combo_margin_type = QComboBox()
        self.combo_margin_type.setFixedHeight(45)
        self.combo_margin_type.setStyleSheet(s)
        self.combo_margin_type.addItem("Fixe (DA)", "FIXED")
        self.combo_margin_type.addItem("Pourcentage (%)", "PERCENTAGE")

        self.spin_profit_margin = self._dspin(suffix=" DA/g", max_val=100_000_000)

        margin_row = QHBoxLayout()
        margin_row.setSpacing(5)
        margin_row.setContentsMargins(0, 0, 0, 0)
        margin_row.addWidget(self.combo_margin_type, 1)
        margin_row.addWidget(self.spin_profit_margin, 2)
        margin_widget = QWidget()
        margin_widget.setLayout(margin_row)

        # --- Connect signals for recalculation ---
        for w in (self.spin_weight, self.spin_metal_cost,
                  self.spin_labor_cost, self.spin_profit_margin):
            w.valueChanged.connect(self.recalculate_requested)
        self.combo_margin_type.currentIndexChanged.connect(self._on_margin_type_changed)
        self.inp_name.textEdited.connect(self._show_name_suggestions)

        for combo in (
            self.combo_item_type, self.combo_category, self.combo_metal,
            self.combo_location, self.combo_supplier, self.combo_margin_type,
        ):
            self._configure_touch_combo(combo)

        self._field_widgets = [
            self._field_widget("Code-barres:", bc_widget),
            self._field_widget("Désignation:", self.name_choice_anchor),
            self._field_widget("Type d'Article:", self.combo_item_type),
            self._field_widget("Catégorie:", self.category_choice_anchor),
            self._field_widget("Métal:", self.combo_metal),
            self._field_widget("Emplacement:", self.combo_location),
            self._field_widget("Fournisseur:", self.supplier_choice_anchor),
            self._field_widget("Poids (g):", self.spin_weight),
            self._field_widget("Quantité (pcs):", self.spin_qty),
            self._field_widget("Coût Métal (par g):", self.spin_metal_cost),
            self._field_widget("Coût Façon (par g):", self.spin_labor_cost),
            self._field_widget("Marge Bénéfice:", margin_widget),
            self._field_widget("Coût Total / Achat:", self.spin_total_cost),
            self._field_widget("Prix Vente Fixe / Auto:", self.spin_selling_price),
        ]

        scroll.setWidget(self.content_shell)
        outer.addWidget(scroll)
        self._arrange_fields()
        QTimer.singleShot(0, self._arrange_fields)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange_fields()
        QTimer.singleShot(0, self._arrange_fields)
        if self._choice_popup:
            self._choice_popup.reposition()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.FocusIn:
            self.ensure_widget_visible(obj)
        return super().eventFilter(obj, event)

    def _field_widget(self, label, widget):
        container = QWidget()
        container.setMinimumWidth(220)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)

        lbl = QLabel(label)
        lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #34495e;")
        lbl.setWordWrap(True)
        layout.addWidget(lbl)
        layout.addWidget(widget)
        self._field_labels.append(lbl)
        self._field_layouts.append(layout)
        self._register_focus_targets(widget, container)
        return container

    def _arrange_fields(self):
        if not hasattr(self, "grid") or not hasattr(self, "_field_widgets"):
            return

        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

        width = self.scroll.viewport().width() if hasattr(self, "scroll") else self.width()
        if self._compact_mode:
            columns = 4 if width >= 1180 else 3 if width >= 720 else 2 if width >= 500 else 1
        elif width < 620:
            columns = 1
        elif width < 900:
            columns = 2
        elif width >= 1500:
            columns = 4
        else:
            columns = 3

        min_width = 180 if self._compact_mode or columns == 4 else 220
        for field in self._field_widgets:
            field.setMinimumWidth(min_width)

        content_width = 1480 if columns == 4 else 1260
        self.content.setMaximumWidth(content_width)

        self.grid.setHorizontalSpacing(8 if self._compact_mode else 12 if columns == 1 else 18 if columns == 4 else 20)
        self.grid.setVerticalSpacing(6 if self._compact_mode else 10 if columns == 1 else 15)
        for index, field in enumerate(self._field_widgets):
            row, col = divmod(index, columns)
            self.grid.addWidget(field, row, col)

        for col in range(4):
            self.grid.setColumnStretch(col, 1 if col < columns else 0)

    def set_compact_mode(self, enabled: bool):
        if self._compact_mode == enabled:
            return
        self._compact_mode = enabled
        label_size = 12 if enabled else 14
        field_spacing = 1 if enabled else 3
        for label in self._field_labels:
            label.setStyleSheet(f"font-size: {label_size}px; font-weight: bold; color: #34495e;")
        for layout in self._field_layouts:
            layout.setSpacing(field_spacing)
        self._apply_control_density()
        self._arrange_fields()
        self.ensure_current_field_visible()

    def ensure_current_field_visible(self):
        self.ensure_widget_visible(QApplication.focusWidget())

    def ensure_widget_visible(self, widget):
        container = self._field_container_for(widget)
        if not container:
            return
        QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(container, 16, 16))

    def _register_focus_targets(self, widget, container):
        candidates = []
        input_types = (QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox)
        if any(isinstance(widget, input_type) for input_type in input_types):
            candidates.append(widget)
        for input_type in input_types:
            candidates.extend(widget.findChildren(input_type))

        for target in candidates:
            self._focus_field_map[id(target)] = container
            target.installEventFilter(self)

    def _field_container_for(self, widget):
        cursor = widget
        while cursor is not None:
            container = self._focus_field_map.get(id(cursor))
            if container:
                return container
            cursor = cursor.parentWidget() if hasattr(cursor, "parentWidget") else None
        return None

    def _apply_control_density(self):
        height = 40 if self._compact_mode else 45
        button_width = 44 if self._compact_mode else 50
        for input_type in (QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox):
            for widget in self.content.findChildren(input_type):
                widget.setFixedHeight(height)
        for button in self.content.findChildren(QPushButton):
            button.setFixedSize(button_width, height)

    def _configure_touch_combo(self, combo):
        combo.setMaxVisibleItems(10)
        view = combo.view()
        view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        view.setStyleSheet(
            "QListView::item { min-height: 44px; padding: 8px 12px; font-size: 16px; }"
        )
        QScroller.grabGesture(view.viewport(), QScroller.TouchGesture)

    # ----------------------------------------------------------
    # Helpers
    # ----------------------------------------------------------
    @staticmethod
    def _hbox(*widgets):
        lay = QHBoxLayout()
        lay.setSpacing(5)
        lay.setContentsMargins(0, 0, 0, 0)
        for w in widgets:
            lay.addWidget(w)
        container = QWidget()
        container.setLayout(lay)
        return container

    def _dspin(self, suffix="", max_val=10000, decimals=2):
        sp = QDoubleSpinBox()
        sp.setFixedHeight(45)
        sp.setRange(0, max_val)
        sp.setDecimals(decimals)
        sp.setSuffix(suffix)
        sp.setButtonSymbols(QAbstractSpinBox.NoButtons)
        sp.setStyleSheet(
            self._INPUT_STYLE + self._FOCUS_STYLE
        )
        return sp

    def _spin(self, suffix="", max_val=10000, default=0):
        sp = QSpinBox()
        sp.setFixedHeight(45)
        sp.setRange(0, max_val)
        sp.setValue(default)
        sp.setSuffix(suffix)
        sp.setButtonSymbols(QAbstractSpinBox.NoButtons)
        sp.setStyleSheet(
            self._INPUT_STYLE + self._FOCUS_STYLE
        )
        return sp

    # ----------------------------------------------------------
    # Slots — نوافذ الاختيار
    # ----------------------------------------------------------
    def _ensure_choice_popup(self):
        if self._choice_popup is None:
            self._choice_popup = TouchChoicePopup(self)
            self._choice_popup.picked.connect(self._apply_choice)
        return self._choice_popup

    def _show_choice_popup(self, kind, anchor, title, choices, current_value=None, filter_text=""):
        self._active_choice_kind = kind
        self._ensure_choice_popup().show_for(
            anchor,
            title,
            choices,
            current_value=current_value,
            filter_text=filter_text,
        )

    def _apply_choice(self, value):
        kind = self._active_choice_kind
        self._active_choice_kind = None

        if kind == "product_name":
            self.inp_name.setText(str(value))
            self.combo_item_type.setFocus()
            return

        if kind == "category":
            idx = self.combo_category.findData(value)
            if idx >= 0:
                self.combo_category.setCurrentIndex(idx)
                self.combo_metal.setFocus()
            return

        if kind == "supplier":
            idx = self.combo_supplier.findData(value)
            if idx >= 0:
                self.combo_supplier.setCurrentIndex(idx)
                self.spin_weight.setFocus()

    def _show_name_suggestions(self, text):
        text = text.strip()
        if len(text) < 2:
            if self._choice_popup and self._active_choice_kind == "product_name":
                self._choice_popup.hide()
            return

        needle = text.lower()
        if any(needle in label.lower() for label, _ in self._product_name_choices):
            self._show_choice_popup(
                "product_name",
                self.name_choice_anchor,
                "Designations",
                self._product_name_choices,
                current_value=self.inp_name.text().strip(),
                filter_text=text,
            )
        elif self._choice_popup and self._active_choice_kind == "product_name":
            self._choice_popup.hide()

    def _open_name_dialog(self):
        self._show_choice_popup(
            "product_name",
            self.name_choice_anchor,
            "Designations",
            self._product_name_choices,
            current_value=self.inp_name.text().strip(),
            filter_text=self.inp_name.text().strip(),
        )

    def _open_category_dialog(self):
        self._show_choice_popup(
            "category",
            self.category_choice_anchor,
            "Categories",
            self._category_choices,
            current_value=self.combo_category.currentData(),
        )

    def _open_supplier_dialog(self):
        self._show_choice_popup(
            "supplier",
            self.supplier_choice_anchor,
            "Fournisseurs",
            self._supplier_choices,
            current_value=self.combo_supplier.currentData(),
        )

    def _generate_barcode(self):
        now = datetime.datetime.now()
        code12 = f"21{now.strftime('%y%j%H%M%S')}{random.randint(10, 99)}"[-12:]
        check = (10 - (
            (sum(int(code12[i]) for i in range(12) if i % 2 == 0) +
             sum(int(code12[i]) for i in range(12) if i % 2 != 0) * 3) % 10
        )) % 10
        self.inp_barcode.setText(f"{code12}{check}")

    def _on_margin_type_changed(self):
        if self.combo_margin_type.currentData() == "PERCENTAGE":
            self.spin_profit_margin.setSuffix(" %")
        else:
            self.spin_profit_margin.setSuffix(" DA/g")
        self.recalculate_requested.emit()

    # ----------------------------------------------------------
    # API عام
    # ----------------------------------------------------------
    def load_combos(self):
        try:
            self._product_name_choices = []
            for item in self.manager.product_names.get_all_product_names():
                name = str(item.get("name", "")).strip()
                if name:
                    self._product_name_choices.append((name, name))
        except Exception:
            self._product_name_choices = []

        try:
            self.combo_category.clear()
            self._category_choices = []
            for c in self.manager.categories.get_all_categories():
                name = str(c.get("name", "")).strip()
                cid = c.get("id")
                if name:
                    self.combo_category.addItem(name, cid)
                    self._category_choices.append((name, cid))

            self.combo_metal.clear()
            for m in self.manager.metal_types.get_all_metal_types():
                self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m["id"])

            self.combo_location.clear()
            for loc in self.manager.storage_locations.get_all_locations():
                self.combo_location.addItem(loc["name"], loc["id"])

            self.combo_supplier.clear()
            self._supplier_choices = []
            for s in self.manager.suppliers.get_all_suppliers():
                name = str(s.get("name", "")).strip()
                sid = s.get("id")
                if name:
                    self.combo_supplier.addItem(name, sid)
                    self._supplier_choices.append((name, sid))
        except Exception:
            pass

        if self._choice_popup:
            self._choice_popup.hide()

    def toggle_weight_fields(self, is_weight: bool):
        """تفعيل/تعطيل الحقول المرتبطة بالوزن حسب نوع المنتج."""
        for w in (self.spin_weight, self.spin_metal_cost,
                  self.spin_labor_cost, self.spin_profit_margin,
                  self.combo_margin_type):
            w.setEnabled(is_weight)

        self.spin_total_cost.setReadOnly(is_weight)
        self.spin_selling_price.setReadOnly(is_weight)

        base = "font-size: 16px; font-weight: bold; padding: 5px; border-radius: 8px; border: 2px solid #bdc3c7;"
        if is_weight:
            self.spin_total_cost.setStyleSheet(base + "background-color: #ecf0f1; color: #7f8c8d;")
            self.spin_selling_price.setStyleSheet(base + "background-color: #d4efdf; color: #1e8449;")
        else:
            self.spin_total_cost.setStyleSheet(base + "background-color: #ffffff; color: #2c3e50;")
            self.spin_selling_price.setStyleSheet(base + "background-color: #ffffff; color: #27ae60;")

    def get_form_data(self) -> dict:
        """يُعيد dict بجميع قيم النموذج."""
        return {
            "barcode":            self.inp_barcode.text().strip() or None,
            "name":               self.inp_name.text().strip(),
            "item_type":          self.combo_item_type.currentData(),
            "category_id":        self.combo_category.currentData(),
            "metal_type_id":      self.combo_metal.currentData(),
            "weight":             self.spin_weight.value(),
            "quantity":           self.spin_qty.value(),
            "metal_cost_per_gram":self.spin_metal_cost.value(),
            "labor_cost_per_gram":self.spin_labor_cost.value(),
            "profit_margin":      self.spin_profit_margin.value(),
            "margin_type":        self.combo_margin_type.currentData(),
            "total_cost":         self.spin_total_cost.value(),
            "selling_price":      self.spin_selling_price.value(),
            "location_id":        self.combo_location.currentData(),
            "supplier_id":        self.combo_supplier.currentData(),
        }

    def clear(self, full: bool = True):
        self.inp_barcode.clear()
        self.spin_weight.setValue(0)
        self.spin_qty.setValue(1)
        if full:
            self.inp_name.clear()
            self.spin_metal_cost.setValue(0)
            self.spin_labor_cost.setValue(0)
            self.spin_profit_margin.setValue(0)
            self.combo_metal.setCurrentIndex(0)
            self.combo_category.setCurrentIndex(0)

    def restore_state(self, state: dict):
        self.inp_name.setText(state.get("name", ""))
        self.spin_metal_cost.setValue(state.get("metal_cost", 0))
        self.spin_labor_cost.setValue(state.get("labor_cost", 0))
        self.spin_profit_margin.setValue(state.get("margin", 0))

        for combo, key in (
            (self.combo_metal,        "metal_type_id"),
            (self.combo_category,     "category_id"),
            (self.combo_supplier,     "supplier_id"),
            (self.combo_location,     "location_id"),
            (self.combo_item_type,    "item_type"),
            (self.combo_margin_type,  "margin_type"),
        ):
            idx = combo.findData(state.get(key))
            if idx >= 0:
                combo.setCurrentIndex(idx)

    def build_state(self) -> dict:
        return {
            "name":         self.inp_name.text(),
            "category_id":  self.combo_category.currentData(),
            "metal_type_id":self.combo_metal.currentData(),
            "metal_cost":   self.spin_metal_cost.value(),
            "labor_cost":   self.spin_labor_cost.value(),
            "margin":       self.spin_profit_margin.value(),
            "margin_type":  self.combo_margin_type.currentData(),
            "location_id":  self.combo_location.currentData(),
            "supplier_id":  self.combo_supplier.currentData(),
            "item_type":    self.combo_item_type.currentData(),
        }
