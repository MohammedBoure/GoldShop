from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, 
    QPushButton, QLineEdit, QFormLayout, QDialog,
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QSpinBox,
    QScrollArea, QApplication,
)
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog

class ProductEditDialog(QDialog):
    def __init__(self, manager, item_data, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.item_data = item_data
        self.current_edit_id = item_data.get('id')
        self.vkb = None 
        
        self.setWindowTitle(f"📝 Modifier Produit: {item_data.get('name', '')}")
        
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(650, int(screen.width() * 0.95))
        h = min(650, int(screen.height() * 0.55)) 
        self.setFixedSize(w, h)
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        
        self.init_ui()
        self.load_combos()
        self.populate_data()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = 0 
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

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: 1px solid #dcdde1; background-color: white; border-radius: 8px; }")
        
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background-color: white;")
        form = QFormLayout(scroll_content)
        form.setVerticalSpacing(15)
        form.setContentsMargins(15, 15, 15, 15)
        
        input_style = "font-size: 16px; font-weight: bold; padding: 5px; border: 1px solid #bdc3c7; border-radius: 6px; background-color: #fdfdfd;"
        focus_style = "QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus { border: 2px solid #3498db; background-color: white; }"
        lbl_style = "font-size: 14px; font-weight: bold; color: #2c3e50;"
        
        self.inp_barcode = QLineEdit(); self.inp_barcode.setFixedHeight(45); self.inp_barcode.setStyleSheet(input_style + focus_style)
        self.inp_name = QLineEdit(); self.inp_name.setFixedHeight(45); self.inp_name.setStyleSheet(input_style + focus_style)
        
        self.combo_item_type = QComboBox(); self.combo_item_type.setFixedHeight(45); self.combo_item_type.setStyleSheet(input_style + focus_style)
        self.combo_item_type.addItem("Au Poids (Or/Argent)", "WEIGHT")
        self.combo_item_type.addItem("À la Pièce (Montres, Accessoires)", "PIECE")
        self.combo_item_type.currentIndexChanged.connect(self.toggle_type_fields)

        self.combo_category = QComboBox(); self.combo_category.setFixedHeight(45); self.combo_category.setStyleSheet(input_style + focus_style)
        self.combo_metal = QComboBox(); self.combo_metal.setFixedHeight(45); self.combo_metal.setStyleSheet(input_style + focus_style)
        self.combo_location = QComboBox(); self.combo_location.setFixedHeight(45); self.combo_location.setStyleSheet(input_style + focus_style)
        self.combo_supplier = QComboBox(); self.combo_supplier.setFixedHeight(45); self.combo_supplier.setStyleSheet(input_style + focus_style)

        self.spin_weight = QDoubleSpinBox(); self.spin_weight.setFixedHeight(45); self.spin_weight.setStyleSheet(input_style + focus_style)
        self.spin_weight.setRange(0, 10000); self.spin_weight.setDecimals(3); self.spin_weight.setSuffix(" g")
        
        self.spin_qty = QSpinBox(); self.spin_qty.setFixedHeight(45); self.spin_qty.setStyleSheet(input_style + focus_style)
        self.spin_qty.setRange(0, 10000); self.spin_qty.setSuffix(" pcs")
        
        self.spin_metal_cost = QDoubleSpinBox(); self.spin_metal_cost.setFixedHeight(45); self.spin_metal_cost.setStyleSheet(input_style + focus_style)
        self.spin_metal_cost.setRange(0, 1000000); self.spin_metal_cost.setSuffix(" DA/g")

        self.spin_labor_cost = QDoubleSpinBox(); self.spin_labor_cost.setFixedHeight(45); self.spin_labor_cost.setStyleSheet(input_style + focus_style)
        self.spin_labor_cost.setRange(0, 1000000); self.spin_labor_cost.setSuffix(" DA/g")

        # 🟢 إضافة قائمة اختيار نوع الفائدة
        self.combo_margin_type = QComboBox(); self.combo_margin_type.setFixedHeight(45); self.combo_margin_type.setStyleSheet(input_style + focus_style)
        self.combo_margin_type.addItem("Fixe (DA)", "FIXED")
        self.combo_margin_type.addItem("Pourcentage (%)", "PERCENTAGE")

        self.spin_profit_margin = QDoubleSpinBox(); self.spin_profit_margin.setFixedHeight(45); self.spin_profit_margin.setStyleSheet(input_style + focus_style)
        self.spin_profit_margin.setRange(0, 100000000); self.spin_profit_margin.setSuffix(" DA/g")

        self.spin_initial_cost = QDoubleSpinBox(); self.spin_initial_cost.setFixedHeight(45)
        self.spin_initial_cost.setRange(0, 100000000); self.spin_initial_cost.setSuffix(" DA"); self.spin_initial_cost.setReadOnly(True)
        self.spin_initial_cost.setStyleSheet("font-size: 16px; font-weight: bold; background-color: #fcf3cf; color: #7d6608; border: 1px solid #f1c40f; border-radius: 6px;") 

        self.spin_total_cost = QDoubleSpinBox(); self.spin_total_cost.setFixedHeight(45); self.spin_total_cost.setStyleSheet(input_style + focus_style)
        self.spin_total_cost.setRange(0, 100000000); self.spin_total_cost.setSuffix(" DA")
        
        self.spin_selling_price = QDoubleSpinBox(); self.spin_selling_price.setFixedHeight(45); self.spin_selling_price.setStyleSheet(input_style + focus_style)
        self.spin_selling_price.setRange(0, 100000000); self.spin_selling_price.setSuffix(" DA")

        self.spin_weight.valueChanged.connect(self.calculate_totals)
        self.spin_metal_cost.valueChanged.connect(self.calculate_totals)
        self.spin_labor_cost.valueChanged.connect(self.calculate_totals)
        self.spin_profit_margin.valueChanged.connect(self.calculate_totals)
        self.combo_margin_type.currentIndexChanged.connect(self.update_margin_suffix)

        def add_row_styled(label_text, widget):
            lbl = QLabel(label_text); lbl.setStyleSheet(lbl_style)
            form.addRow(lbl, widget)

        add_row_styled("Code-barres:", self.inp_barcode)
        add_row_styled("Désignation:", self.inp_name)
        add_row_styled("Type d'Article:", self.combo_item_type)
        add_row_styled("Catégorie:", self.combo_category)
        add_row_styled("Métal:", self.combo_metal)
        add_row_styled("Poids (g):", self.spin_weight)
        add_row_styled("Quantité:", self.spin_qty)
        add_row_styled("Coût Métal (par g):", self.spin_metal_cost)
        add_row_styled("Coût Façon (par g):", self.spin_labor_cost)
        
        # 🟢 تجميع حقل المارجن مع نوعه
        margin_lay = QHBoxLayout()
        margin_lay.setSpacing(5); margin_lay.setContentsMargins(0,0,0,0)
        margin_lay.addWidget(self.combo_margin_type, 1)
        margin_lay.addWidget(self.spin_profit_margin, 2)
        margin_widget = QWidget(); margin_widget.setLayout(margin_lay)
        add_row_styled("Marge Bénéfice:", margin_widget)
        
        add_row_styled("Coût Initial (Achat):", self.spin_initial_cost) 
        add_row_styled("Coût Actuel / Global:", self.spin_total_cost)
        add_row_styled("Prix Vente:", self.spin_selling_price)
        add_row_styled("Emplacement:", self.combo_location)
        add_row_styled("Fournisseur:", self.combo_supplier)

        self.scroll_area.setWidget(scroll_content)
        main_layout.addWidget(self.scroll_area)
        
        actions_box = QHBoxLayout()
        self.btn_history = QPushButton(" Historique")
        self.btn_history.setIcon(qta.icon("fa5s.history", color="#34495e"))
        self.btn_history.setFixedHeight(45)
        self.btn_history.setStyleSheet("font-weight: bold; border-radius: 6px; border: 1px solid #bdc3c7; background-color: white;")
        self.btn_history.clicked.connect(self.show_product_history)
        actions_box.addWidget(self.btn_history)
        
        self.btn_delete = QPushButton(" Supprimer")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
        self.btn_delete.setFixedHeight(45)
        self.btn_delete.setStyleSheet("color: #c0392b; border: 1px solid #c0392b; border-radius: 6px; font-weight: bold; background-color: white;")
        self.btn_delete.clicked.connect(self.delete_item)
        actions_box.addWidget(self.btn_delete)
        main_layout.addLayout(actions_box)

        btn_box = QHBoxLayout()
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setFixedHeight(50)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; border-radius: 6px; font-size: 15px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; border-radius: 6px; font-size: 15px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        btn_save = QPushButton(" Enregistrer")
        btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        btn_save.setFixedHeight(50)
        btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 6px; font-size: 15px;")
        btn_save.clicked.connect(self.save_changes)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(btn_save)
        main_layout.addLayout(btn_box)

    def update_margin_suffix(self):
        if self.combo_margin_type.currentData() == "PERCENTAGE":
            self.spin_profit_margin.setSuffix(" %")
        else:
            self.spin_profit_margin.setSuffix(" DA/g")
        self.calculate_totals()

    def toggle_type_fields(self):
        is_weight = self.combo_item_type.currentData() == "WEIGHT"
        
        self.spin_weight.setEnabled(is_weight)
        self.spin_metal_cost.setEnabled(is_weight)
        self.spin_labor_cost.setEnabled(is_weight)
        self.spin_profit_margin.setEnabled(is_weight)
        self.combo_margin_type.setEnabled(is_weight)
        
        self.spin_total_cost.setReadOnly(is_weight)
        self.spin_selling_price.setReadOnly(is_weight)
        
        base_style = "font-size: 16px; font-weight: bold; padding: 5px; border-radius: 6px; border: 1px solid #bdc3c7;"
        
        if is_weight:
            self.spin_total_cost.setStyleSheet(base_style + "background-color: #ecf0f1; color: #7f8c8d;")
            self.spin_selling_price.setStyleSheet(base_style + "background-color: #d4efdf; color: #1e8449;")
            self.calculate_totals()
        else:
            self.spin_total_cost.setStyleSheet(base_style + "background-color: #ffffff; color: #2c3e50;")
            self.spin_selling_price.setStyleSheet(base_style + "background-color: #ffffff; color: #27ae60;")

    def calculate_totals(self):
        if not hasattr(self, 'combo_item_type') or self.combo_item_type.currentData() == "PIECE":
            return 
            
        w = self.spin_weight.value()
        mc = self.spin_metal_cost.value()
        lc = self.spin_labor_cost.value()
        margin = self.spin_profit_margin.value()
        margin_type = self.combo_margin_type.currentData()
        
        total_cost = (mc + lc) * w
        
        # 🟢 حساب الفائدة بناءً على اختيار المستخدم
        if margin_type == 'PERCENTAGE':
            profit_per_gram = (mc + lc) * (margin / 100.0)
        else:
            profit_per_gram = margin
            
        selling_price = total_cost + (profit_per_gram * w)
        
        self.spin_total_cost.setValue(total_cost)
        self.spin_selling_price.setValue(selling_price)

    def load_combos(self):
        try:
            for c in self.manager.categories.get_all_categories(): self.combo_category.addItem(c['name'], c['id'])
            for m in self.manager.metal_types.get_all_metal_types(): self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])
            for l in self.manager.storage_locations.get_all_locations(): self.combo_location.addItem(l['name'], l['id'])
            for s in self.manager.suppliers.get_all_suppliers(): self.combo_supplier.addItem(s['name'], s['id'])
        except: pass

    def populate_data(self):
        self.inp_barcode.setText(str(self.item_data.get('barcode') or ''))
        self.inp_name.setText(str(self.item_data.get('name') or ''))
        
        i_type = self.item_data.get('item_type', 'WEIGHT')
        idx = self.combo_item_type.findData(i_type)
        if idx >= 0: self.combo_item_type.setCurrentIndex(idx)
        self.toggle_type_fields()

        self.set_combo(self.combo_category, self.item_data.get('category_id'))
        self.set_combo(self.combo_metal, self.item_data.get('metal_type_id'))
        self.set_combo(self.combo_location, self.item_data.get('location_id'))
        self.set_combo(self.combo_supplier, self.item_data.get('supplier_id'))
        
        # 🟢 تعبئة نوع الفائدة
        m_type = self.item_data.get('margin_type', 'FIXED')
        m_idx = self.combo_margin_type.findData(m_type)
        if m_idx >= 0: self.combo_margin_type.setCurrentIndex(m_idx)
        self.update_margin_suffix()

        self.spin_weight.setValue(float(self.item_data.get('weight') or 0))
        self.spin_qty.setValue(int(self.item_data.get('quantity') or 1))
        
        self.spin_initial_cost.setValue(float(self.item_data.get('initial_cost') or 0))
        self.spin_metal_cost.setValue(float(self.item_data.get('metal_cost_per_gram') or 0))
        self.spin_labor_cost.setValue(float(self.item_data.get('labor_cost_per_gram') or 0))
        self.spin_profit_margin.setValue(float(self.item_data.get('profit_margin') or 0))
        
        if i_type == 'PIECE':
            self.spin_total_cost.setValue(float(self.item_data.get('total_cost') or 0))
            self.spin_selling_price.setValue(float(self.item_data.get('selling_price') or 0))
        else:
            self.calculate_totals() 

    def set_combo(self, combo, val):
        if val is None: return
        idx = combo.findData(val)
        if idx >= 0: combo.setCurrentIndex(idx)

    def save_changes(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
            return
            
        if self.manager.inventory.update_item(
            item_id=self.current_edit_id,
            barcode=self.inp_barcode.text().strip() or None,
            name=name,
            item_type=self.combo_item_type.currentData(),
            category_id=self.combo_category.currentData(),
            metal_type_id=self.combo_metal.currentData(),
            weight=self.spin_weight.value(),
            quantity=self.spin_qty.value(),
            metal_cost_per_gram=self.spin_metal_cost.value(),
            labor_cost_per_gram=self.spin_labor_cost.value(),
            profit_margin=self.spin_profit_margin.value(),
            margin_type=self.combo_margin_type.currentData(), # 🟢 تمرير نوع الفائدة
            total_cost=self.spin_total_cost.value(),
            selling_price=self.spin_selling_price.value(),
            location_id=self.combo_location.currentData(),
            supplier_id=self.combo_supplier.currentData()
        ):
            self.accept()

    def delete_item(self):
        if QMessageBox.question(self, "Confirmation", "Supprimer cet article ?", QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            if self.manager.inventory.delete_item(self.current_edit_id):
                self.accept()

    def show_product_history(self):
        if hasattr(self.parent(), 'request_history'):
            self.parent().request_history.emit(str(self.current_edit_id))
            self.accept()