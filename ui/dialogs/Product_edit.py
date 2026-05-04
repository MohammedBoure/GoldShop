# ui/widgets/inventory/Product_edit.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, 
    QDialog, QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QSpinBox,
    QScrollArea, QGridLayout, QAbstractSpinBox,
    QFrame, QSizePolicy, QScroller
)
from PySide6.QtCore import Qt
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.responsive_dialog import apply_responsive_dialog

# استيراد نوافذ الاختيار
try:
    from ui.dialogs.product_name_selection import ProductNameSelectionDialog
except ImportError:
    pass
try:
    from ui.dialogs.category_selection import CategorySelectionDialog
except ImportError:
    pass
try:
    from ui.dialogs.supplier_selection import SupplierSelectionDialog
except ImportError:
    pass
try:
    from ui.dialogs.client_selection import ClientSelectionDialog
except ImportError:
    pass

class ProductEditDialog(QDialog):
    def __init__(self, manager, item_data, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.item_data = item_data
        self.current_edit_id = item_data.get('id')
        self.vkb = None 
        
        self.selected_item_name = ""
        self.selected_category_id = None
        self.selected_supplier_id = None
        self.selected_client_id = None
        
        self.setWindowTitle(f"📝 Modifier Produit: {item_data.get('name', '')}")
        
        # 🟢 العرض عريض والارتفاع مدروس لترك مساحة للكيبورد
        apply_responsive_dialog(
            self,
            min_width=980,
            min_height=620,
            width_fraction=0.92,
            height_fraction=0.88,
            maximized=False,
        )
        self.setStyleSheet("QDialog { background-color: #f4f7fa; }")
        
        self.init_ui()
        self.load_combos()
        self.populate_data()

    def showEvent(self, event):
        super().showEvent(event)
        self._arrange_fields()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange_fields()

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

    def init_ui(self):
        self._control_height = 48
        self._display_style = (
            "font-size: 15px; font-weight: 700; padding: 0px 12px;"
            " border: 1px solid #c7d0d8; border-radius: 8px;"
            " background-color: #f3f6f8; color: #22313f;"
        )
        self._selected_display_style = (
            "font-size: 15px; font-weight: 800; padding: 0px 12px;"
            " border: 2px solid #27ae60; border-radius: 8px;"
            " background-color: #eafaf1; color: #1e6f43;"
        )
        self._reserved_display_style = (
            "font-size: 15px; font-weight: 800; padding: 0px 12px;"
            " border: 2px solid #8e44ad; border-radius: 8px;"
            " background-color: #f4ecf7; color: #7d3c98;"
        )
        self._total_style = (
            "font-size: 15px; font-weight: 800; padding: 0px 12px;"
            " border: 1px solid #c7d0d8; border-radius: 8px;"
            " background-color: #edf1f4; color: #6c7a86;"
        )
        self._price_style = (
            "font-size: 15px; font-weight: 900; padding: 0px 12px;"
            " border: 2px solid #27ae60; border-radius: 8px;"
            " background-color: #eafaf1; color: #1e8449;"
        )

        self.setStyleSheet("""
            QDialog { background-color: #eef3f6; }
            QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {
                min-height: 0px;
                font-size: 15px;
                font-weight: 700;
                padding: 0px 12px;
                border: 1px solid #c7d0d8;
                border-radius: 8px;
                background-color: #ffffff;
                color: #0f2435;
            }
            QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {
                border: 2px solid #0f8f83;
                background-color: #ffffff;
            }
            QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled {
                background-color: #edf1f4;
                color: #7a8790;
            }
            QComboBox {
                padding-right: 34px;
            }
            QComboBox::drop-down {
                border: none;
                border-left: 1px solid #dde5ec;
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #536472;
                margin-right: 10px;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 12, 16, 12)
        main_layout.setSpacing(6)

        header = QFrame()
        header.setObjectName("editHeader")
        header.setStyleSheet("""
            QFrame#editHeader {
                background-color: #ffffff;
                border: 1px solid #d7e0e8;
                border-radius: 8px;
            }
        """)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 6, 14, 6)
        header_layout.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(qta.icon("fa5s.pen", color="#0f8f83").pixmap(24, 24))
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Modifier le produit")
        title.setStyleSheet("font-size: 18px; font-weight: 900; color: #203244;")
        subtitle = QLabel(f"Code: {self.item_data.get('barcode', '-') or '-'}")
        subtitle.setStyleSheet("font-size: 13px; font-weight: 700; color: #6c7a86;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header_layout.addWidget(icon_lbl)
        header_layout.addLayout(title_box)
        header_layout.addStretch()
        main_layout.addWidget(header)

        scroll_area = QScrollArea()
        self._form_scroll = scroll_area
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        QScroller.grabGesture(scroll_area.viewport(), QScroller.TouchGesture)
        QScroller.grabGesture(scroll_area.viewport(), QScroller.LeftMouseButtonGesture)

        shell = QWidget()
        shell_layout = QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        panel = QWidget()
        self._form_panel = panel
        panel.setMaximumWidth(1480)
        panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        form_grid = QGridLayout(panel)
        self._form_grid = form_grid
        form_grid.setContentsMargins(0, 0, 0, 0)
        form_grid.setHorizontalSpacing(12)
        form_grid.setVerticalSpacing(3)

        shell_layout.addStretch(1)
        shell_layout.addWidget(panel, 100)
        shell_layout.addStretch(1)

        self.inp_barcode = QLineEdit()
        self.inp_barcode.setFixedHeight(self._control_height)

        self.inp_name_display = QLineEdit()
        self.inp_name_display.setReadOnly(True)
        self.inp_name_display.setFixedHeight(self._control_height)
        self.inp_name_display.setStyleSheet(self._display_style)
        self.btn_select_name = self._icon_button("fa5s.search", "Choisir une designation")
        self.btn_select_name.clicked.connect(self.open_name_selector)
        name_widget = self._inline_widgets(self.inp_name_display, self.btn_select_name)

        self.combo_item_type = QComboBox()
        self.combo_item_type.setFixedHeight(self._control_height)
        self.combo_item_type.addItem("Au Poids (Or/Argent)", "WEIGHT")
        self.combo_item_type.addItem("A la Piece", "PIECE")
        self.combo_item_type.currentIndexChanged.connect(self.toggle_type_fields)

        self.inp_category_display = QLineEdit()
        self.inp_category_display.setReadOnly(True)
        self.inp_category_display.setFixedHeight(self._control_height)
        self.inp_category_display.setStyleSheet(self._display_style)
        self.btn_select_category = self._icon_button("fa5s.list", "Choisir une categorie")
        self.btn_select_category.clicked.connect(self.open_category_selector)
        cat_widget = self._inline_widgets(self.inp_category_display, self.btn_select_category)

        self.inp_supplier_display = QLineEdit()
        self.inp_supplier_display.setReadOnly(True)
        self.inp_supplier_display.setFixedHeight(self._control_height)
        self.inp_supplier_display.setStyleSheet(self._display_style)
        self.btn_select_supplier = self._icon_button("fa5s.truck", "Choisir un fournisseur")
        self.btn_select_supplier.clicked.connect(self.open_supplier_selector)
        supp_widget = self._inline_widgets(self.inp_supplier_display, self.btn_select_supplier)

        self.inp_client_display = QLineEdit()
        self.inp_client_display.setReadOnly(True)
        self.inp_client_display.setFixedHeight(self._control_height)
        self.inp_client_display.setPlaceholderText("Libre")
        self.inp_client_display.setStyleSheet(self._display_style)
        self.btn_select_client = self._icon_button("fa5s.user-plus", "Choisir un client")
        self.btn_select_client.clicked.connect(self.open_client_selector)
        self.btn_clear_client = self._icon_button("fa5s.times", "Liberer le client", bg="#e74c3c")
        self.btn_clear_client.clicked.connect(self.clear_client_selection)
        client_widget = self._inline_widgets(self.inp_client_display, self.btn_select_client, self.btn_clear_client)

        self.combo_metal = QComboBox()
        self.combo_metal.setFixedHeight(self._control_height)
        self.combo_location = QComboBox()
        self.combo_location.setFixedHeight(self._control_height)
        self.combo_status = QComboBox()
        self.combo_status.setFixedHeight(self._control_height)
        for label, val in [
            ("Disponible", "Available"),
            ("Vendu (Totalement)", "Sold"),
            ("Partiellement Vendu", "Partially_Sold"),
            ("Reserve", "Reserved"),
            ("Casse / Debris", "Scrap"),
            ("En Reparation", "Repair"),
            ("Perdu", "Lost"),
        ]:
            self.combo_status.addItem(label, val)

        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setFixedHeight(self._control_height)
        self.spin_weight.setRange(0, 10000)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")
        self.spin_weight.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_remaining_weight = QDoubleSpinBox()
        self.spin_remaining_weight.setFixedHeight(self._control_height)
        self.spin_remaining_weight.setRange(0, 10000)
        self.spin_remaining_weight.setDecimals(3)
        self.spin_remaining_weight.setSuffix(" g")
        self.spin_remaining_weight.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_remaining_weight.setStyleSheet(
            "font-size: 15px; font-weight: 800; border: 2px solid #e67e22;"
            " border-radius: 8px; color: #d35400; background-color: #fef9e7;"
        )

        self.spin_qty = QSpinBox()
        self.spin_qty.setFixedHeight(self._control_height)
        self.spin_qty.setRange(0, 10000)
        self.spin_qty.setSuffix(" pcs")
        self.spin_qty.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_remaining_qty = QSpinBox()
        self.spin_remaining_qty.setFixedHeight(self._control_height)
        self.spin_remaining_qty.setRange(0, 10000)
        self.spin_remaining_qty.setSuffix(" pcs")
        self.spin_remaining_qty.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_metal_cost = QDoubleSpinBox()
        self.spin_metal_cost.setFixedHeight(self._control_height)
        self.spin_metal_cost.setRange(0, 1000000)
        self.spin_metal_cost.setSuffix(" DA/g")
        self.spin_metal_cost.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_labor_cost = QDoubleSpinBox()
        self.spin_labor_cost.setFixedHeight(self._control_height)
        self.spin_labor_cost.setRange(0, 1000000)
        self.spin_labor_cost.setSuffix(" DA/g")
        self.spin_labor_cost.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.combo_margin_type = QComboBox()
        self.combo_margin_type.setFixedHeight(self._control_height)
        self.combo_margin_type.addItem("Fixe", "FIXED")
        self.combo_margin_type.addItem("En %", "PERCENTAGE")
        self.spin_profit_margin = QDoubleSpinBox()
        self.spin_profit_margin.setFixedHeight(self._control_height)
        self.spin_profit_margin.setRange(0, 100000000)
        self.spin_profit_margin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        margin_widget = self._inline_widgets(self.combo_margin_type, self.spin_profit_margin, stretch_first=False)

        self.spin_total_cost = QDoubleSpinBox()
        self.spin_total_cost.setFixedHeight(self._control_height)
        self.spin_total_cost.setRange(0, 100000000)
        self.spin_total_cost.setSuffix(" DA")
        self.spin_total_cost.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_selling_price = QDoubleSpinBox()
        self.spin_selling_price.setFixedHeight(self._control_height)
        self.spin_selling_price.setRange(0, 100000000)
        self.spin_selling_price.setSuffix(" DA")
        self.spin_selling_price.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_selling_price.setStyleSheet(self._price_style)

        self.spin_weight.valueChanged.connect(self.calculate_totals)
        self.spin_metal_cost.valueChanged.connect(self.calculate_totals)
        self.spin_labor_cost.valueChanged.connect(self.calculate_totals)
        self.spin_profit_margin.valueChanged.connect(self.calculate_totals)
        self.combo_margin_type.currentIndexChanged.connect(self.update_margin_suffix)

        fields = [
            ("Code-barres", self.inp_barcode),
            ("Designation", name_widget),
            ("Type article", self.combo_item_type),
            ("Categorie", cat_widget),
            ("Metal", self.combo_metal),
            ("Emplacement", self.combo_location),
            ("Fournisseur", supp_widget),
            ("Statut", self.combo_status),
            ("Reserve pour", client_widget),
            ("Poids total", self.spin_weight),
            ("Poids restant", self.spin_remaining_weight),
            ("Cout metal", self.spin_metal_cost),
            ("Qte totale", self.spin_qty),
            ("Qte restante", self.spin_remaining_qty),
            ("Cout facon", self.spin_labor_cost),
            ("Marge benefice", margin_widget),
            ("Cout global", self.spin_total_cost),
            ("Prix de vente", self.spin_selling_price),
        ]
        self._form_fields = [self._field(label, widget) for label, widget in fields]
        self._arrange_fields()

        scroll_area.setWidget(shell)
        main_layout.addWidget(scroll_area)

        footer = QFrame()
        footer.setObjectName("editFooter")
        footer.setStyleSheet("QFrame#editFooter { background-color: #ffffff; border: 1px solid #d7e0e8; border-radius: 8px; }")
        btn_box = QHBoxLayout(footer)
        btn_box.setContentsMargins(10, 6, 10, 6)
        btn_box.setSpacing(10)

        self.btn_delete = self._footer_button("Supprimer", "fa5s.trash", "#c0392b")
        self.btn_delete.clicked.connect(self.delete_item)

        btn_cancel = self._footer_button("Annuler", "fa5s.times", "#95a5a6")
        btn_cancel.clicked.connect(self.reject)

        btn_kb = self._footer_button("Clavier", "fa5s.keyboard", "#34495e")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        btn_save = self._footer_button("Enregistrer les modifications", "fa5s.save", "#27ae60")
        btn_save.clicked.connect(self.save_changes)

        btn_box.addWidget(self.btn_delete)
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(btn_save, stretch=1)
        main_layout.addWidget(footer)

    def _field(self, label_text, widget):
        field = QWidget()
        field.setMinimumWidth(220)
        layout = QVBoxLayout(field)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)

        label = QLabel(label_text)
        label.setFixedHeight(16)
        label.setStyleSheet("font-size: 12px; font-weight: 800; color: #405261;")
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addWidget(widget)
        return field

    def _arrange_fields(self):
        if not all(hasattr(self, attr) for attr in ("_form_grid", "_form_fields", "_form_scroll")):
            return

        while self._form_grid.count():
            item = self._form_grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

        width = self._form_scroll.viewport().width()
        if width >= 1360:
            columns = 4
        elif width >= 820:
            columns = 3
        elif width >= 560:
            columns = 2
        else:
            columns = 1

        self._form_panel.setMaximumWidth(1480 if columns == 4 else 1260)
        field_min_width = 200 if columns == 4 else 220
        for field in self._form_fields:
            field.setMinimumWidth(field_min_width)

        self._form_grid.setHorizontalSpacing(10 if columns == 4 else 12)
        self._form_grid.setVerticalSpacing(3)
        for index, field in enumerate(self._form_fields):
            row, col = divmod(index, columns)
            self._form_grid.addWidget(field, row, col)

        for col in range(4):
            self._form_grid.setColumnStretch(col, 1 if col < columns else 0)

    def _inline_widgets(self, *widgets, stretch_first=True):
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for index, widget in enumerate(widgets):
            if widget in (getattr(self, "combo_margin_type", None), getattr(self, "spin_profit_margin", None)):
                stretch = 1 if index == 0 else 2
            else:
                stretch = 1 if (index == 0 and stretch_first) else 0
            layout.addWidget(widget, stretch)
        return container

    def _icon_button(self, icon_name, tooltip, bg="#34495e"):
        button = QPushButton()
        button.setIcon(qta.icon(icon_name, color="white"))
        button.setToolTip(tooltip)
        button.setFixedSize(52, self._control_height)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            f"QPushButton {{ background-color: {bg}; border: none; border-radius: 8px; }}"
            "QPushButton:pressed { background-color: #22313f; }"
        )
        return button

    def _footer_button(self, text, icon_name, bg):
        button = QPushButton(f" {text}")
        button.setIcon(qta.icon(icon_name, color="white"))
        button.setMinimumHeight(46)
        button.setMinimumWidth(130)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            f"QPushButton {{ background-color: {bg}; color: white; font-weight: 800;"
            " font-size: 14px; border: none; border-radius: 8px; padding: 0 16px; }}"
            "QPushButton:pressed { background-color: #22313f; }"
        )
        return button

    # ---------------------------------------------------------
    # Dialog Selectors Methods
    # ---------------------------------------------------------
    def open_name_selector(self):
        try:
            dlg = ProductNameSelectionDialog(self.manager, self)
            if dlg.exec() == QDialog.Accepted:
                selected_name = dlg.get_selected_name() 
                if selected_name:
                    self.selected_item_name = selected_name
                    self.inp_name_display.setText(self.selected_item_name)
                    self.inp_name_display.setStyleSheet(self._selected_display_style)
        except NameError: pass

    def open_category_selector(self):
        try:
            dlg = CategorySelectionDialog(self.manager, self)
            if dlg.exec() == QDialog.Accepted:
                selected_item = dlg.list_widget.currentItem()
                if selected_item:
                    self.selected_category_id = selected_item.data(Qt.UserRole)
                    self.inp_category_display.setText(selected_item.text())
                    self.inp_category_display.setStyleSheet(self._selected_display_style)
        except NameError: pass

    def open_supplier_selector(self):
        try:
            dlg = SupplierSelectionDialog(self.manager, self)
            if dlg.exec() == QDialog.Accepted:
                selected_item = dlg.list_widget.currentItem()
                if selected_item:
                    self.selected_supplier_id = selected_item.data(Qt.UserRole)
                    self.inp_supplier_display.setText(selected_item.text())
                    self.inp_supplier_display.setStyleSheet(self._selected_display_style)
        except NameError: pass

    def open_client_selector(self):
        try:
            dlg = ClientSelectionDialog(self.manager, self)
            if dlg.exec() == QDialog.Accepted:
                if dlg.selected_client_id:
                    self.selected_client_id = dlg.selected_client_id
                    client_info = self.manager.customers.get_customer_by_id(self.selected_client_id)
                    if client_info:
                        self.inp_client_display.setText(client_info['name'])
                        self.inp_client_display.setStyleSheet(self._reserved_display_style)
        except NameError: pass

    def clear_client_selection(self):
        self.selected_client_id = None
        self.inp_client_display.clear()
        self.inp_client_display.setStyleSheet(self._display_style)

    # ---------------------------------------------------------
    # Core Logic
    # ---------------------------------------------------------
    def load_combos(self):
        try:
            for m in self.manager.metal_types.get_all_metal_types(): 
                self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])
            for l in self.manager.storage_locations.get_all_locations(): 
                self.combo_location.addItem(l['name'], l['id'])
        except: pass

    def populate_data(self):
        self.inp_barcode.setText(str(self.item_data.get('barcode') or ''))
        
        self.selected_item_name = str(self.item_data.get('name') or '')
        if self.selected_item_name:
            self.inp_name_display.setText(self.selected_item_name)
            self.inp_name_display.setStyleSheet(self._selected_display_style)
            
        cat_id = self.item_data.get('category_id')
        if cat_id:
            self.selected_category_id = cat_id
            self.inp_category_display.setStyleSheet(self._selected_display_style)
            self.inp_category_display.setText(str(self.item_data.get('category_name') or 'Sélectionné'))
            
        sup_id = self.item_data.get('supplier_id')
        if sup_id:
            self.selected_supplier_id = sup_id
            self.inp_supplier_display.setStyleSheet(self._selected_display_style)
            self.inp_supplier_display.setText(str(self.item_data.get('supplier_name') or 'Sélectionné'))

        cl_id = self.item_data.get('reserved_for_client_id')
        if cl_id:
            self.selected_client_id = cl_id
            self.inp_client_display.setText(str(self.item_data.get('reserved_client_name') or 'Client Réservé'))
            self.inp_client_display.setStyleSheet(self._reserved_display_style)

        i_type = self.item_data.get('item_type', 'WEIGHT')
        idx = self.combo_item_type.findData(i_type)
        if idx >= 0: self.combo_item_type.setCurrentIndex(idx)

        self.set_combo(self.combo_metal, self.item_data.get('metal_type_id'))
        self.set_combo(self.combo_location, self.item_data.get('location_id'))
        self.set_combo(self.combo_status, self.item_data.get('status'))

        m_type = self.item_data.get('margin_type', 'FIXED')
        m_idx = self.combo_margin_type.findData(m_type)
        if m_idx >= 0: self.combo_margin_type.setCurrentIndex(m_idx)
        self.update_margin_suffix()

        self.spin_weight.setValue(float(self.item_data.get('weight') or 0))
        self.spin_remaining_weight.setValue(float(self.item_data.get('remaining_weight') or self.item_data.get('weight') or 0))
        self.spin_qty.setValue(int(self.item_data.get('quantity') or 1))
        self.spin_remaining_qty.setValue(int(self.item_data.get('remaining_quantity') or self.item_data.get('quantity') or 1))
        
        self.spin_metal_cost.setValue(float(self.item_data.get('metal_cost_per_gram') or 0))
        self.spin_labor_cost.setValue(float(self.item_data.get('labor_cost_per_gram') or 0))
        self.spin_profit_margin.setValue(float(self.item_data.get('profit_margin') or 0))
        
        if i_type == 'PIECE':
            self.spin_total_cost.setValue(float(self.item_data.get('total_cost') or 0))
            self.spin_selling_price.setValue(float(self.item_data.get('selling_price') or 0))
        else:
            self.calculate_totals() 

        self.toggle_type_fields()

    def set_combo(self, combo, val):
        if val is None: return
        idx = combo.findData(val)
        if idx >= 0: combo.setCurrentIndex(idx)

    def update_margin_suffix(self):
        if self.combo_margin_type.currentData() == "PERCENTAGE":
            self.spin_profit_margin.setSuffix(" %")
        else:
            self.spin_profit_margin.setSuffix(" DA/g")
        self.calculate_totals()

    def toggle_type_fields(self):
        is_weight = self.combo_item_type.currentData() == "WEIGHT"
        self.spin_weight.setEnabled(is_weight)
        self.spin_remaining_weight.setEnabled(is_weight)
        self.spin_metal_cost.setEnabled(is_weight)
        self.spin_labor_cost.setEnabled(is_weight)
        self.spin_profit_margin.setEnabled(is_weight)
        self.combo_margin_type.setEnabled(is_weight)
        
        if is_weight:
            self.spin_total_cost.setReadOnly(True)
            self.spin_selling_price.setReadOnly(True)
            self.spin_total_cost.setStyleSheet(self._total_style)
            self.spin_selling_price.setStyleSheet(self._price_style)
            self.calculate_totals()
        else:
            self.spin_total_cost.setReadOnly(False)
            self.spin_selling_price.setReadOnly(False)
            self.spin_total_cost.setStyleSheet("")
            self.spin_selling_price.setStyleSheet(self._price_style)

    def calculate_totals(self):
        if not hasattr(self, 'combo_item_type') or self.combo_item_type.currentData() == "PIECE":
            return 
            
        w = self.spin_weight.value()
        mc = self.spin_metal_cost.value()
        lc = self.spin_labor_cost.value()
        margin = self.spin_profit_margin.value()
        margin_type = self.combo_margin_type.currentData()
        
        total_cost = (mc + lc) * w
        
        if margin_type == 'PERCENTAGE':
            profit_per_gram = (mc + lc) * (margin / 100.0)
        else:
            profit_per_gram = margin
            
        selling_price = total_cost + (profit_per_gram * w)
        
        self.spin_total_cost.setValue(total_cost)
        self.spin_selling_price.setValue(selling_price)

    def save_changes(self):
        if not self.selected_item_name:
            QMessageBox.warning(self, "Erreur", "Veuillez choisir un nom d'article.")
            return
            
        # 🟢 استدعاء الدالة المدمجة الجديدة من الـ Backend
        ok = self.manager.inventory.update_item_extended(
            item_id=self.current_edit_id,
            barcode=self.inp_barcode.text().strip() or None,
            name=self.selected_item_name,
            item_type=self.combo_item_type.currentData(),
            category_id=self.selected_category_id,
            metal_type_id=self.combo_metal.currentData(),
            weight=self.spin_weight.value(),
            quantity=self.spin_qty.value(),
            metal_cost_per_gram=self.spin_metal_cost.value(),
            labor_cost_per_gram=self.spin_labor_cost.value(),
            profit_margin=self.spin_profit_margin.value(),
            margin_type=self.combo_margin_type.currentData(),
            total_cost=self.spin_total_cost.value(),
            selling_price=self.spin_selling_price.value(),
            location_id=self.combo_location.currentData(),
            supplier_id=self.selected_supplier_id,
            remaining_weight=self.spin_remaining_weight.value(),
            remaining_quantity=self.spin_remaining_qty.value(),
            status=self.combo_status.currentData(),
            reserved_for_client_id=self.selected_client_id
        )

        if ok:
            self.accept()
        else:
            QMessageBox.critical(self, "Erreur", "Impossible de sauvegarder les modifications.")

    def delete_item(self):
        if QMessageBox.question(self, "Confirmation", "Supprimer définitivement cet article ?", QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            if self.manager.inventory.delete_item(self.current_edit_id):
                self.accept()
