# ui/dialogs/quick_add_droduct_dialog.py

import os
import json
import datetime
import random

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, QSpinBox,
    QMessageBox, QLabel, QGridLayout, QDialog, QAbstractItemView, QScrollArea,
    QDoubleSpinBox, QComboBox, QScroller, QAbstractSpinBox
)
from PySide6.QtCore import Qt
import qtawesome as qta

from ui.tools.responsive_dialog import apply_responsive_dialog
from ui.tools.touch_choice_popup import TouchChoicePopup

class QuickAddProductDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.added_item_id = None
        self.vkb = None

        # تخزين القيم المختارة من النوافذ المنبثقة
        self.selected_item_name = ""
        self.selected_category_id = None
        self._choice_popup = None
        self._active_choice_kind = None
        self._product_name_choices = []
        self._category_choices = []

        self.setWindowTitle("Ajout Rapide & Vente")
        apply_responsive_dialog(self, min_width=1000, min_height=650)
        self.setStyleSheet("QDialog { background-color: #f4f7fa; }")
        
        self.init_ui()
        self.load_combos()
        # 🟢 تحميل آخر إعدادات محفوظة
        self.load_last_state()
        self.toggle_type_fields()

    # إجبار النافذة على التموضع في أعلى الشاشة تماماً لترك مساحة للكيبورد
    def showEvent(self, event):
        super().showEvent(event)

    def show_virtual_keyboard(self):
        from ui.tools.virtual_keyboard import VirtualKeyboardDialog
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        
        header_lbl = QLabel("🛍️ Ajouter un Nouvel Article pour Vente Directe")
        header_lbl.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50; margin-bottom: 5px;")
        header_lbl.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(header_lbl)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        
        scroll_content = QWidget()
        grid = QGridLayout(scroll_content)
        grid.setVerticalSpacing(15)
        grid.setHorizontalSpacing(20) 

        scroll_content.setStyleSheet("""
            QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {
                font-size: 16px; font-weight: bold; padding: 5px 10px; 
                border: 2px solid #bdc3c7; border-radius: 8px; background-color: #f9f9f9;
            }
            QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus { 
                border: 2px solid #3498db; background-color: white; 
            }
        """)

        display_style = "font-size: 16px; font-weight: bold; padding: 5px 10px; border: 2px solid #bdc3c7; border-radius: 8px; background-color: #ecf0f1; color: #2c3e50;"
        self._selected_display_style = "font-size: 16px; font-weight: bold; padding: 5px 10px; border: 2px solid #27ae60; border-radius: 8px; background-color: #eafaf1; color: #2c3e50;"
        button_select_style = "QPushButton { background-color: #34495e; color: white; border-radius: 8px; font-weight: bold; font-size: 14px; } QPushButton:pressed { background-color: #2c3e50; }"

        def create_vbox(label_text, widget):
            vlay = QVBoxLayout()
            vlay.setSpacing(3)
            lbl = QLabel(label_text)
            lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #34495e;")
            vlay.addWidget(lbl)
            vlay.addWidget(widget)
            return vlay

        # --- Code-barres ---
        self.inp_barcode = QLineEdit()
        self.inp_barcode.setFixedHeight(45)
        
        self.btn_gen_barcode = QPushButton()
        self.btn_gen_barcode.setIcon(qta.icon("fa5s.magic", color="#d4af37"))
        self.btn_gen_barcode.setFixedSize(50, 45)
        self.btn_gen_barcode.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        self.btn_gen_barcode.clicked.connect(self.generate_barcode)
        
        bc_lay = QHBoxLayout()
        bc_lay.setContentsMargins(0,0,0,0)
        bc_lay.addWidget(self.inp_barcode)
        bc_lay.addWidget(self.btn_gen_barcode)
        bc_widget = QWidget()
        bc_widget.setLayout(bc_lay)

        # --- Désignation (Selector) ---
        self.inp_name_display = QLineEdit()
        self.inp_name_display.setReadOnly(True)
        self.inp_name_display.setFixedHeight(45)
        self.inp_name_display.setPlaceholderText("Choisir un nom...")
        self.inp_name_display.setStyleSheet(display_style)
        self.inp_name_display.mousePressEvent = lambda event: self.open_name_selector()
        
        self.btn_select_name = QPushButton(" Choisir")
        self.btn_select_name.setIcon(qta.icon("fa5s.search", color="white"))
        self.btn_select_name.setFixedSize(100, 45)
        self.btn_select_name.setStyleSheet(button_select_style)
        self.btn_select_name.clicked.connect(self.open_name_selector)
        
        name_lay = QHBoxLayout()
        name_lay.setContentsMargins(0,0,0,0)
        name_lay.addWidget(self.inp_name_display)
        name_lay.addWidget(self.btn_select_name)
        self.name_choice_anchor = QWidget()
        self.name_choice_anchor.setLayout(name_lay)

        # --- Type ---
        self.combo_item_type = QComboBox()
        self.combo_item_type.setFixedHeight(45)
        self.combo_item_type.addItem("Au Poids (Or/Argent)", "WEIGHT")
        self.combo_item_type.addItem("À la Pièce (Accessoires)", "PIECE")
        self.combo_item_type.currentIndexChanged.connect(self.toggle_type_fields)

        # --- Catégorie (Selector) ---
        self.inp_category_display = QLineEdit() 
        self.inp_category_display.setReadOnly(True)
        self.inp_category_display.setFixedHeight(45)
        self.inp_category_display.setPlaceholderText("Choisir une catégorie...")
        self.inp_category_display.setStyleSheet(display_style)
        self.inp_category_display.mousePressEvent = lambda event: self.open_category_selector()
        
        self.btn_select_category = QPushButton(" Choisir")
        self.btn_select_category.setIcon(qta.icon("fa5s.list", color="white"))
        self.btn_select_category.setFixedSize(100, 45)
        self.btn_select_category.setStyleSheet(button_select_style)
        self.btn_select_category.clicked.connect(self.open_category_selector)
        
        cat_lay = QHBoxLayout()
        cat_lay.setContentsMargins(0,0,0,0)
        cat_lay.addWidget(self.inp_category_display)
        cat_lay.addWidget(self.btn_select_category)
        self.category_choice_anchor = QWidget()
        self.category_choice_anchor.setLayout(cat_lay)

        # --- القوائم الإضافية ---
        self.combo_metal = QComboBox()
        self.combo_metal.setFixedHeight(45)

        self.combo_location = QComboBox()
        self.combo_location.setFixedHeight(45)

        self.combo_supplier = QComboBox()
        self.combo_supplier.setFixedHeight(45)

        # --- Spinboxes ---
        self.spin_qty = QSpinBox()
        self.spin_qty.setFixedHeight(45)
        self.spin_qty.setRange(1, 10000)
        self.spin_qty.setSuffix(" pcs")
        self.spin_qty.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setFixedHeight(45)
        self.spin_weight.setRange(0, 10000)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")
        self.spin_weight.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_metal_cost = QDoubleSpinBox()
        self.spin_metal_cost.setFixedHeight(45)
        self.spin_metal_cost.setRange(0, 1000000)
        self.spin_metal_cost.setSuffix(" DA/g")
        self.spin_metal_cost.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.spin_labor_cost = QDoubleSpinBox()
        self.spin_labor_cost.setFixedHeight(45)
        self.spin_labor_cost.setRange(0, 1000000)
        self.spin_labor_cost.setSuffix(" DA/g")
        self.spin_labor_cost.setButtonSymbols(QAbstractSpinBox.NoButtons)

        self.combo_margin_type = QComboBox()
        self.combo_margin_type.setFixedHeight(45)
        self.combo_margin_type.addItem("Fixe (DA)", "FIXED")
        self.combo_margin_type.addItem("Pourcentage (%)", "PERCENTAGE")

        self.spin_profit_margin = QDoubleSpinBox()
        self.spin_profit_margin.setFixedHeight(45)
        self.spin_profit_margin.setRange(0, 1000000)
        self.spin_profit_margin.setButtonSymbols(QAbstractSpinBox.NoButtons)

        margin_lay = QHBoxLayout()
        margin_lay.setContentsMargins(0,0,0,0)
        margin_lay.addWidget(self.combo_margin_type, 1)
        margin_lay.addWidget(self.spin_profit_margin, 2)
        margin_widget = QWidget()
        margin_widget.setLayout(margin_lay)

        # Signals
        self.spin_weight.valueChanged.connect(self.calculate_totals)
        self.spin_metal_cost.valueChanged.connect(self.calculate_totals)
        self.spin_labor_cost.valueChanged.connect(self.calculate_totals)
        self.spin_profit_margin.valueChanged.connect(self.calculate_totals)
        self.combo_margin_type.currentIndexChanged.connect(self.calculate_totals)

        for combo in (
            self.combo_item_type, self.combo_metal, self.combo_location,
            self.combo_supplier, self.combo_margin_type,
        ):
            self._configure_touch_combo(combo)

        # Grid 
        grid.addLayout(create_vbox("Code-barres:", bc_widget), 0, 0)
        grid.addLayout(create_vbox("Désignation:", self.name_choice_anchor), 0, 1)
        grid.addLayout(create_vbox("Type d'Article:", self.combo_item_type), 0, 2)
        
        grid.addLayout(create_vbox("Catégorie:", self.category_choice_anchor), 1, 0)
        grid.addLayout(create_vbox("Métal:", self.combo_metal), 1, 1)
        grid.addLayout(create_vbox("Emplacement:", self.combo_location), 1, 2)
        
        grid.addLayout(create_vbox("Fournisseur:", self.combo_supplier), 2, 0)
        grid.addLayout(create_vbox("Poids (g):", self.spin_weight), 2, 1)
        grid.addLayout(create_vbox("Quantité (pcs):", self.spin_qty), 2, 2)
        
        grid.addLayout(create_vbox("Coût Métal (par g):", self.spin_metal_cost), 3, 0)
        grid.addLayout(create_vbox("Coût Façon (par g):", self.spin_labor_cost), 3, 1)
        grid.addLayout(create_vbox("Marge Bénéfice:", margin_widget), 3, 2)

        scroll_area.setWidget(scroll_content)
        main_layout.addWidget(scroll_area)

        # --- Buttons ---
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setIcon(qta.icon("fa5s.times", color="white"))
        btn_cancel.setFixedHeight(55)
        btn_cancel.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_cancel.clicked.connect(self.reject)

        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setFixedHeight(55)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        btn_save = QPushButton(" Ajouter & Vendre")
        btn_save.setIcon(qta.icon("fa5s.cart-plus", color="white"))
        btn_save.setFixedHeight(55)
        btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_save.clicked.connect(self.save_and_sell)

        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(btn_save, stretch=1)

        main_layout.addLayout(btn_box)

    def _configure_touch_combo(self, combo):
        combo.setMaxVisibleItems(10)
        view = combo.view()
        view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        view.setStyleSheet(
            "QListView::item { min-height: 44px; padding: 8px 12px; font-size: 16px; }"
        )
        QScroller.grabGesture(view.viewport(), QScroller.TouchGesture)

    def _ensure_choice_popup(self):
        if self._choice_popup is None:
            self._choice_popup = TouchChoicePopup(self)
            self._choice_popup.picked.connect(self._apply_choice)
        return self._choice_popup

    def _show_choice_popup(self, kind, anchor, title, choices, current_value=None):
        self._active_choice_kind = kind
        self._ensure_choice_popup().show_for(
            anchor,
            title,
            choices,
            current_value=current_value,
        )

    def _set_selected_name(self, name):
        self.selected_item_name = str(name)
        self.inp_name_display.setText(self.selected_item_name)
        self.inp_name_display.setStyleSheet(self._selected_display_style)

    def _set_selected_category(self, category_id, category_name):
        self.selected_category_id = category_id
        self.inp_category_display.setText(str(category_name))
        self.inp_category_display.setStyleSheet(self._selected_display_style)

    def _apply_choice(self, value):
        kind = self._active_choice_kind
        self._active_choice_kind = None

        if kind == "product_name":
            self._set_selected_name(value)
            self.combo_item_type.setFocus()
            return

        if kind == "category":
            for label, category_id in self._category_choices:
                if category_id == value:
                    self._set_selected_category(category_id, label)
                    self.combo_metal.setFocus()
                    return

    def open_name_selector(self):
        self._show_choice_popup(
            "product_name",
            self.name_choice_anchor,
            "Designations",
            self._product_name_choices,
            current_value=self.selected_item_name,
        )

    def open_category_selector(self):
        self._show_choice_popup(
            "category",
            self.category_choice_anchor,
            "Categories",
            self._category_choices,
            current_value=self.selected_category_id,
        )

    def generate_barcode(self):
        now = datetime.datetime.now()
        code_12 = f"21{now.strftime('%y%j%H%M%S')}{random.randint(10, 99)}"[-12:]
        check = (10 - ((sum(int(code_12[i]) for i in range(12) if i%2==0) + sum(int(code_12[i]) for i in range(12) if i%2!=0)*3) % 10)) % 10
        self.inp_barcode.setText(f"{code_12}{check}")

    def load_combos(self):
        try:
            self._product_name_choices = []
            for item in self.manager.product_names.get_all_product_names():
                name = str(item.get("name", "")).strip()
                if name:
                    self._product_name_choices.append((name, name))

            self._category_choices = []
            for c in self.manager.categories.get_all_categories():
                name = str(c.get("name", "")).strip()
                cid = c.get("id")
                if name:
                    self._category_choices.append((name, cid))
        except Exception:
            self._product_name_choices = []
            self._category_choices = []

        try:
            self.combo_metal.clear()
            for m in self.manager.metal_types.get_all_metal_types(): 
                self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])

            self.combo_location.clear()
            for l in self.manager.storage_locations.get_all_locations(): 
                self.combo_location.addItem(l['name'], l['id'])
                
            self.combo_supplier.clear()
            for s in self.manager.suppliers.get_all_suppliers(): 
                self.combo_supplier.addItem(s['name'], s['id'])
        except Exception as e:
            print(f"Error loading combos: {e}")

        if self._choice_popup:
            self._choice_popup.hide()

    # 🟢 1. دالة حفظ الحالة
    def save_last_state(self):
        state = {
            "name": self.selected_item_name,
            "category_id": self.selected_category_id,
            "metal_type_id": self.combo_metal.currentData(),
            "metal_cost": self.spin_metal_cost.value(),
            "labor_cost": self.spin_labor_cost.value(),
            "margin": self.spin_profit_margin.value(),
            "margin_type": self.combo_margin_type.currentData(),
            "location_id": self.combo_location.currentData(),
            "supplier_id": self.combo_supplier.currentData(),
            "item_type": self.combo_item_type.currentData()
        }
        try:
            with open("inventory_last_state.json", "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=4)
        except Exception as e:
            pass # Ignore errors on save

    # 🟢 2. دالة استرجاع الحالة
    def load_last_state(self):
        if not os.path.exists("inventory_last_state.json"):
            return
        try:
            with open("inventory_last_state.json", "r", encoding="utf-8") as f:
                state = json.load(f)
            
            # 1. استعادة الاسم
            saved_name = state.get("name", "")
            if saved_name:
                self._set_selected_name(saved_name)

            # 2. استعادة الفئة والبحث عن اسمها لعرضه
            saved_cat_id = state.get("category_id")
            if saved_cat_id is not None:
                for label, category_id in self._category_choices:
                    if category_id == saved_cat_id:
                        self._set_selected_category(category_id, label)
                        break

            # 3. الأرقام
            self.spin_metal_cost.setValue(state.get("metal_cost", 0))
            self.spin_labor_cost.setValue(state.get("labor_cost", 0))
            self.spin_profit_margin.setValue(state.get("margin", 0))

            # 4. القوائم
            idx_metal = self.combo_metal.findData(state.get("metal_type_id"))
            if idx_metal >= 0: self.combo_metal.setCurrentIndex(idx_metal)

            idx_supp = self.combo_supplier.findData(state.get("supplier_id"))
            if idx_supp >= 0: self.combo_supplier.setCurrentIndex(idx_supp)
            
            idx_loc = self.combo_location.findData(state.get("location_id"))
            if idx_loc >= 0: self.combo_location.setCurrentIndex(idx_loc)

            idx_type = self.combo_item_type.findData(state.get("item_type"))
            if idx_type >= 0: self.combo_item_type.setCurrentIndex(idx_type)

            idx_margin = self.combo_margin_type.findData(state.get("margin_type"))
            if idx_margin >= 0: self.combo_margin_type.setCurrentIndex(idx_margin)

        except Exception as e:
            print(f"Error loading state: {e}")

    def toggle_type_fields(self):
        is_weight = self.combo_item_type.currentData() == "WEIGHT"
        self.spin_weight.setEnabled(is_weight)
        self.spin_metal_cost.setEnabled(is_weight)
        self.spin_labor_cost.setEnabled(is_weight)
        self.spin_profit_margin.setEnabled(is_weight)
        self.combo_margin_type.setEnabled(is_weight)

    def calculate_totals(self):
        if self.combo_margin_type.currentData() == "PERCENTAGE":
            self.spin_profit_margin.setSuffix(" %")
        else:
            self.spin_profit_margin.setSuffix(" DA")

    def save_and_sell(self):
        if not self.selected_item_name:
            QMessageBox.warning(self, "Erreur", "Veuillez choisir une désignation (Nom).")
            return
        
        if not self.selected_category_id:
            QMessageBox.warning(self, "Erreur", "Veuillez choisir une catégorie.")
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

        data = {
            "barcode": self.inp_barcode.text().strip() or None,
            "name": self.selected_item_name, 
            "item_type": self.combo_item_type.currentData(),
            "category_id": self.selected_category_id, 
            "metal_type_id": self.combo_metal.currentData(),
            "weight": w,
            "quantity": self.spin_qty.value(),
            "metal_cost_per_gram": mc,
            "labor_cost_per_gram": lc,
            "profit_margin": margin,
            "margin_type": margin_type,
            "total_cost": total_cost,
            "selling_price": selling_price,
            "location_id": self.combo_location.currentData(), 
            "supplier_id": self.combo_supplier.currentData()
        }

        try:
            new_id = self.manager.inventory.add_item(**data)
            if new_id:
                # 🟢 3. حفظ الحالة قبل الإغلاق مباشرة
                self.save_last_state()
                self.added_item_id = new_id
                self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ajouter : {e}")
