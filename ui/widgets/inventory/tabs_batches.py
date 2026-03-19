# ui/widgets/inventory/tabs_batches.py

import os
import json
import random
import datetime
import io

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QGroupBox, QDialog,
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QSpinBox,
    QScrollArea, QSplitter, QGridLayout, QSizePolicy, QAbstractSpinBox,
    QApplication, QListWidget, QListWidgetItem
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from .Product_edit_dialog import ProductEditDialog
from .printer_label import LocalLabelPrinter,LabelPrintPreviewDialog

class ProductNameSelectionDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.vkb = None

        self.setWindowTitle("Sélectionner une Désignation")
        self.setFixedSize(450, 550) 
        self.setStyleSheet("QDialog { background-color: #f4f7fa; }")
        self.init_ui()
        self.load_names()

    # 🟢 إجبار النافذة على التموضع في أعلى الشاشة تماماً
    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = 0  # الحافة العلوية تماماً
        self.move(x, y)

    # 🟢 دوال التحكم في الكيبورد الافتراضي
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
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        
        # --- شريط البحث ---
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 Rechercher une désignation...")
        self.search_bar.setFixedHeight(50) # 🟢 تكبير الحقل ليناسب اللمس
        self.search_bar.setStyleSheet("""
            font-size: 16px; font-weight: bold; padding: 5px 15px; 
            border: 2px solid #bdc3c7; border-radius: 8px; background-color: white;
        """)
        self.search_bar.textChanged.connect(self.filter_names)
        layout.addWidget(self.search_bar)
        
        # --- قائمة الأسماء ---
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget { 
                font-size: 18px; font-weight: bold; border: 2px solid #bdc3c7; 
                border-radius: 8px; background-color: white; 
            }
            QListWidget::item { 
                padding: 15px; border-bottom: 1px solid #ecf0f1; /* 🟢 مساحة نصوص أكبر للمس */
            }
            QListWidget::item:selected { background-color: #3498db; color: white; }
            QListWidget::item:hover { background-color: #ecf0f1; color: #2c3e50; }
        """)
        self.list_widget.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.list_widget)
        
        # --- أزرار التحكم ---
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setIcon(qta.icon("fa5s.times", color="#c0392b"))
        btn_cancel.setFixedHeight(50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("background-color: #ecf0f1; color: #2c3e50; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_cancel.clicked.connect(self.reject)
        
        # 🟢 زر فتح الكيبورد
        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        btn_select = QPushButton(" Sélectionner")
        btn_select.setIcon(qta.icon("fa5s.check", color="white"))
        btn_select.setFixedHeight(50)
        btn_select.setCursor(Qt.PointingHandCursor)
        btn_select.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_select.clicked.connect(self.accept)
        
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_kb) # 🟢 وضع الزر في المنتصف
        btn_layout.addWidget(btn_select)
        
        layout.addLayout(btn_layout)

    def load_names(self):
        self.list_widget.clear()
        try:
            names = self.manager.product_names.get_all_product_names()
            for item in names:
                list_item = QListWidgetItem(item['name'])
                self.list_widget.addItem(list_item)
        except Exception as e:
            pass

    def filter_names(self, text):
        search_text = text.lower()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            item.setHidden(search_text not in item.text().lower())

    def get_selected_name(self):
        current_item = self.list_widget.currentItem()
        if current_item:
            return current_item.text()
        return None
    
class CategorySelectionDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.vkb = None

        self.setWindowTitle("Sélectionner une Catégorie")
        self.setFixedSize(450, 550)
        self.setStyleSheet("QDialog { background-color: #f4f7fa; }")
        self.init_ui()
        self.load_categories()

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
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 Rechercher une catégorie...")
        self.search_bar.setFixedHeight(50)
        self.search_bar.setStyleSheet("""
            font-size: 16px; font-weight: bold; padding: 5px 15px; 
            border: 2px solid #bdc3c7; border-radius: 8px; background-color: white;
        """)
        self.search_bar.textChanged.connect(self.filter_categories)
        layout.addWidget(self.search_bar)
        
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget { font-size: 18px; font-weight: bold; border: 2px solid #bdc3c7; border-radius: 8px; background-color: white; }
            QListWidget::item { padding: 15px; border-bottom: 1px solid #ecf0f1; }
            QListWidget::item:selected { background-color: #3498db; color: white; }
            QListWidget::item:hover { background-color: #ecf0f1; color: #2c3e50; }
        """)
        self.list_widget.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.list_widget)
        
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setIcon(qta.icon("fa5s.times", color="#c0392b"))
        btn_cancel.setFixedHeight(50)
        btn_cancel.setStyleSheet("background-color: #ecf0f1; color: #2c3e50; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        btn_select = QPushButton(" Sélectionner")
        btn_select.setIcon(qta.icon("fa5s.check", color="white"))
        btn_select.setFixedHeight(50)
        btn_select.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_select.clicked.connect(self.accept)
        
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_kb)
        btn_layout.addWidget(btn_select)
        
        layout.addLayout(btn_layout)

    def load_categories(self):
        self.list_widget.clear()
        try:
            cats = self.manager.categories.get_all_categories()
            for c in cats:
                item = QListWidgetItem(c['name'])
                # 🟢 تخزين ID الخاص بالصنف في العنصر لكي نتمكن من اختياره في الواجهة الأصلية
                item.setData(Qt.UserRole, c['id']) 
                self.list_widget.addItem(item)
        except Exception as e:
            pass

    def filter_categories(self, text):
        search_text = text.lower()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            item.setHidden(search_text not in item.text().lower())

    def get_selected_category_id(self):
        current_item = self.list_widget.currentItem()
        if current_item:
            return current_item.data(Qt.UserRole)
        return None


class InventoryFormTab(QWidget):
    item_saved = Signal() 

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.session_added_items = [] 
        self.vkb = None 
        self.init_ui()

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self.window())
            self.vkb.finished.connect(self.restore_layout)
        
        self.recent_wrapper.hide()
        self.vkb.show()
        self.vkb.raise_()

        screen_geom = QApplication.primaryScreen().availableGeometry()
        kb_width = self.vkb.width()
        kb_height = self.vkb.height() if self.vkb.height() > 100 else 450 

        x = (screen_geom.width() - kb_width) // 2
        y = screen_geom.height() - kb_height
        self.vkb.move(x, y)
        self.layout().setContentsMargins(10, 10, 10, kb_height + 20)

    def restore_layout(self):
        self.layout().setContentsMargins(10, 10, 10, 10)
        self.recent_wrapper.show()

    # 🟢 الدالة الخاصة بفتح قائمة الأسماء
    def open_name_selection_dialog(self):
        dialog = ProductNameSelectionDialog(self.manager, self)
        if dialog.exec() == QDialog.Accepted:
            selected_name = dialog.get_selected_name()
            if selected_name:
                self.inp_name.setText(selected_name)
                # نقل التركيز إلى الحقل التالي لتسريع الإدخال
                self.combo_item_type.setFocus()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        self.splitter = QSplitter(Qt.Vertical) 
        
        # ==========================================
        # 1. القسم العلوي: نموذج الإدخال
        # ==========================================
        form_wrapper = QGroupBox("📝 Ajouter un Nouvel Article (Saisie Rapide)")
        form_wrapper.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        form_wrapper.setStyleSheet("""
            QGroupBox { font-weight: bold; font-size: 16px; color: #2980b9; 
            border: 2px solid #bdc3c7; border-radius: 8px; margin-top: 10px; padding-top: 20px; background-color: white; }
        """)
        
        form_wrapper_layout = QVBoxLayout(form_wrapper)
        form_wrapper_layout.setContentsMargins(10, 10, 10, 10)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        
        scroll_content = QWidget()
        grid = QGridLayout(scroll_content)
        grid.setVerticalSpacing(15)
        grid.setHorizontalSpacing(25) 
        
        input_style = "font-size: 16px; font-weight: bold; padding: 5px 10px; border: 2px solid #bdc3c7; border-radius: 8px; background-color: #f9f9f9;"
        focus_style = "QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus { border: 2px solid #3498db; background-color: white; }"

        def create_vbox(label_text, widget):
            vlay = QVBoxLayout()
            vlay.setSpacing(3)
            lbl = QLabel(label_text)
            lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #34495e;")
            vlay.addWidget(lbl)
            vlay.addWidget(widget)
            return vlay

        self.inp_barcode = QLineEdit(); self.inp_barcode.setFixedHeight(45); self.inp_barcode.setStyleSheet(input_style + focus_style)
        self.btn_gen_barcode = QPushButton()
        self.btn_gen_barcode.setIcon(qta.icon("fa5s.magic", color="#d4af37"))
        self.btn_gen_barcode.setFixedSize(50, 45)
        self.btn_gen_barcode.setCursor(Qt.PointingHandCursor)
        self.btn_gen_barcode.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        self.btn_gen_barcode.clicked.connect(self.generate_barcode)
        
        bc_lay = QHBoxLayout()
        bc_lay.setSpacing(5); bc_lay.setContentsMargins(0,0,0,0)
        bc_lay.addWidget(self.inp_barcode)
        bc_lay.addWidget(self.btn_gen_barcode)
        bc_widget = QWidget(); bc_widget.setLayout(bc_lay)

        # 🟢 تعديل حقل الاسم ليحتوي على زر الاختيار من القائمة
        self.inp_name = QLineEdit()
        self.inp_name.setFixedHeight(45)
        self.inp_name.setPlaceholderText("Saisir manuellement ou choisir...")
        self.inp_name.setStyleSheet(input_style + focus_style)
        
        self.btn_choose_name = QPushButton()
        self.btn_choose_name.setIcon(qta.icon("fa5s.list-ul", color="#2980b9"))
        self.btn_choose_name.setFixedSize(50, 45)
        self.btn_choose_name.setCursor(Qt.PointingHandCursor)
        self.btn_choose_name.setToolTip("Choisir depuis la liste pré-définie")
        self.btn_choose_name.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        self.btn_choose_name.clicked.connect(self.open_name_selection_dialog) # ربط الزر بالدالة
        
        name_lay = QHBoxLayout()
        name_lay.setSpacing(5); name_lay.setContentsMargins(0,0,0,0)
        name_lay.addWidget(self.inp_name)
        name_lay.addWidget(self.btn_choose_name)
        name_widget = QWidget(); name_widget.setLayout(name_lay)

        self.combo_item_type = QComboBox(); self.combo_item_type.setFixedHeight(45); self.combo_item_type.setStyleSheet(input_style + focus_style)
        self.combo_item_type.addItem("Au Poids (Or/Argent)", "WEIGHT")
        self.combo_item_type.addItem("À la Pièce (Montres, Accessoires)", "PIECE")
        self.combo_item_type.currentIndexChanged.connect(self.toggle_type_fields)

        # --- تعديل حقل الصنف (Catégorie) ليحتوي على زر ---
        self.combo_category = QComboBox()
        self.combo_category.setFixedHeight(45)
        self.combo_category.setStyleSheet(input_style + focus_style)
        
        self.btn_choose_category = QPushButton()
        self.btn_choose_category.setIcon(qta.icon("fa5s.list-ul", color="#2980b9"))
        self.btn_choose_category.setFixedSize(50, 45)
        self.btn_choose_category.setCursor(Qt.PointingHandCursor)
        self.btn_choose_category.setToolTip("Choisir une catégorie")
        self.btn_choose_category.setStyleSheet("background-color: #ecf0f1; border: 2px solid #bdc3c7; border-radius: 8px;")
        self.btn_choose_category.clicked.connect(self.open_category_selection_dialog)
        
        cat_lay = QHBoxLayout()
        cat_lay.setSpacing(5); cat_lay.setContentsMargins(0,0,0,0)
        cat_lay.addWidget(self.combo_category)
        cat_lay.addWidget(self.btn_choose_category)
        cat_widget = QWidget(); cat_widget.setLayout(cat_lay)
        self.combo_metal = QComboBox(); self.combo_metal.setFixedHeight(45); self.combo_metal.setStyleSheet(input_style + focus_style)
        self.combo_location = QComboBox(); self.combo_location.setFixedHeight(45); self.combo_location.setStyleSheet(input_style + focus_style)
        self.combo_supplier = QComboBox(); self.combo_supplier.setFixedHeight(45); self.combo_supplier.setStyleSheet(input_style + focus_style)

        self.spin_weight = QDoubleSpinBox(); self.spin_weight.setFixedHeight(45); self.spin_weight.setRange(0, 10000); self.spin_weight.setDecimals(3); self.spin_weight.setSuffix(" g")
        self.spin_weight.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_weight.setStyleSheet(input_style + focus_style)

        self.spin_qty = QSpinBox(); self.spin_qty.setFixedHeight(45); self.spin_qty.setRange(0, 10000); self.spin_qty.setValue(1); self.spin_qty.setSuffix(" pcs")
        self.spin_qty.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_qty.setStyleSheet(input_style + focus_style)
        
        self.spin_metal_cost = QDoubleSpinBox(); self.spin_metal_cost.setFixedHeight(45); self.spin_metal_cost.setRange(0, 1000000); self.spin_metal_cost.setSuffix(" DA/g")
        self.spin_metal_cost.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_metal_cost.setStyleSheet(input_style + focus_style)

        self.spin_labor_cost = QDoubleSpinBox(); self.spin_labor_cost.setFixedHeight(45); self.spin_labor_cost.setRange(0, 1000000); self.spin_labor_cost.setSuffix(" DA/g")
        self.spin_labor_cost.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_labor_cost.setStyleSheet(input_style + focus_style)

        self.combo_margin_type = QComboBox(); self.combo_margin_type.setFixedHeight(45); self.combo_margin_type.setStyleSheet(input_style + focus_style)
        self.combo_margin_type.addItem("Fixe (DA)", "FIXED")
        self.combo_margin_type.addItem("Pourcentage (%)", "PERCENTAGE")

        self.spin_profit_margin = QDoubleSpinBox(); self.spin_profit_margin.setFixedHeight(45); self.spin_profit_margin.setRange(0, 100000000); self.spin_profit_margin.setSuffix(" DA/g")
        self.spin_profit_margin.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_profit_margin.setStyleSheet(input_style + focus_style)

        self.spin_total_cost = QDoubleSpinBox(); self.spin_total_cost.setFixedHeight(45); self.spin_total_cost.setRange(0, 100000000); self.spin_total_cost.setSuffix(" DA")
        self.spin_total_cost.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_total_cost.setStyleSheet(input_style + focus_style)
        
        self.spin_selling_price = QDoubleSpinBox(); self.spin_selling_price.setFixedHeight(45); self.spin_selling_price.setRange(0, 100000000); self.spin_selling_price.setSuffix(" DA")
        self.spin_selling_price.setButtonSymbols(QAbstractSpinBox.NoButtons); self.spin_selling_price.setStyleSheet(input_style + focus_style)

        self.spin_weight.valueChanged.connect(self.calculate_totals)
        self.spin_metal_cost.valueChanged.connect(self.calculate_totals)
        self.spin_labor_cost.valueChanged.connect(self.calculate_totals)
        self.spin_profit_margin.valueChanged.connect(self.calculate_totals)
        self.combo_margin_type.currentIndexChanged.connect(self.update_margin_suffix)

        margin_lay = QHBoxLayout()
        margin_lay.setSpacing(5); margin_lay.setContentsMargins(0,0,0,0)
        margin_lay.addWidget(self.combo_margin_type, 1)
        margin_lay.addWidget(self.spin_profit_margin, 2)
        margin_widget = QWidget(); margin_widget.setLayout(margin_lay)

        # توزيع الحقول (🟢 تم وضع name_widget هنا بدلاً من inp_name)
        grid.addLayout(create_vbox("Code-barres:", bc_widget), 0, 0)
        grid.addLayout(create_vbox("Désignation:", name_widget), 0, 1)
        grid.addLayout(create_vbox("Type d'Article:", self.combo_item_type), 0, 2)

        grid.addLayout(create_vbox("Catégorie:", cat_widget), 1, 0)
        grid.addLayout(create_vbox("Métal:", self.combo_metal), 1, 1)
        grid.addLayout(create_vbox("Emplacement:", self.combo_location), 1, 2)

        grid.addLayout(create_vbox("Fournisseur:", self.combo_supplier), 2, 0)
        grid.addLayout(create_vbox("Poids (g):", self.spin_weight), 2, 1)
        grid.addLayout(create_vbox("Quantité (pcs):", self.spin_qty), 2, 2)

        grid.addLayout(create_vbox("Coût Métal (par g):", self.spin_metal_cost), 3, 0)
        grid.addLayout(create_vbox("Coût Façon (par g):", self.spin_labor_cost), 3, 1)
        grid.addLayout(create_vbox("Marge Bénéfice:", margin_widget), 3, 2) 

        grid.addLayout(create_vbox("Coût Total / Achat:", self.spin_total_cost), 4, 0)
        grid.addLayout(create_vbox("Prix Vente Fixe / Auto:", self.spin_selling_price), 4, 1)

        self.scroll_area.setWidget(scroll_content)
        form_wrapper_layout.addWidget(self.scroll_area)
        
        # --- الأزرار السفلية ---
        btn_box = QHBoxLayout()
        btn_box.setSpacing(15)
        
        self.btn_clear = QPushButton(" Vider")
        self.btn_clear.setIcon(qta.icon("fa5s.eraser", color="#2c3e50"))
        self.btn_clear.setFixedHeight(55)
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.setStyleSheet("background-color: #ecf0f1; color: #2c3e50; font-weight: bold; font-size: 16px; border-radius: 8px;")
        self.btn_clear.clicked.connect(lambda: self.clear_form(full_clear=True))
        
        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setFixedSize(140, 55)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-size: 16px; font-weight: bold; border-radius: 8px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        self.btn_save = QPushButton(" Ajouter le Produit")
        self.btn_save.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        self.btn_save.setFixedHeight(55)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 18px; border-radius: 8px;")
        self.btn_save.clicked.connect(self.save_item)
        
        btn_box.addWidget(self.btn_clear)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(self.btn_save, stretch=1)
        
        form_wrapper_layout.addLayout(btn_box)
        self.splitter.addWidget(form_wrapper)
        
        # ==========================================
        # 2. القسم السفلي: جدول المنتجات
        # ==========================================
        self.recent_wrapper = QGroupBox("📦 Articles ajoutés lors de cette session")
        self.recent_wrapper.setStyleSheet("QGroupBox { font-weight: bold; font-size: 16px; color: #2c3e50; border: 2px solid #bdc3c7; border-radius: 8px; margin-top: 10px; background-color: white; }")
        recent_layout = QVBoxLayout(self.recent_wrapper)
        
        self.table_recent = QTableWidget()
        cols = ["Code", "Article", "Type", "Poids/Qté", "P.Vente", "Actions"]
        self.table_recent.setColumnCount(len(cols))
        self.table_recent.setHorizontalHeaderLabels(cols)
        
        header = self.table_recent.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Fixed) 
        self.table_recent.setColumnWidth(5, 140) 
        
        self.table_recent.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_recent.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_recent.setAlternatingRowColors(True)
        self.table_recent.verticalHeader().setVisible(False)
        self.table_recent.verticalHeader().setDefaultSectionSize(55)
        self.table_recent.setStyleSheet("""
            QTableWidget { font-size: 15px; background-color: white; border: none; }
            QHeaderView::section { font-weight: bold; background-color: #ecf0f1; padding: 10px; border-bottom: 2px solid #bdc3c7; color: #2c3e50; font-size: 14px;}
        """)

        recent_layout.addWidget(self.table_recent)
        self.splitter.addWidget(self.recent_wrapper)
        
        self.splitter.setSizes([700, 300])
        main_layout.addWidget(self.splitter)

        self.load_combos()
        self.load_last_state() 
        self.toggle_type_fields()


    def open_category_selection_dialog(self):
        dialog = CategorySelectionDialog(self.manager, self)
        if dialog.exec() == QDialog.Accepted:
            selected_id = dialog.get_selected_category_id()
            if selected_id is not None:
                idx = self.combo_category.findData(selected_id)
                if idx >= 0:
                    self.combo_category.setCurrentIndex(idx)
                    self.combo_metal.setFocus()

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
        
        base_style = "font-size: 16px; font-weight: bold; padding: 5px; border-radius: 8px; border: 2px solid #bdc3c7;"
        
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
        
        if margin_type == 'PERCENTAGE':
            profit_per_gram = (mc + lc) * (margin / 100.0)
        else:
            profit_per_gram = margin
            
        selling_price = total_cost + (profit_per_gram * w)
        
        self.spin_total_cost.setValue(total_cost)
        self.spin_selling_price.setValue(selling_price)

    def load_combos(self):
        try:
            self.combo_category.clear()
            for c in self.manager.categories.get_all_categories(): self.combo_category.addItem(c['name'], c['id'])
                
            self.combo_metal.clear()
            for m in self.manager.metal_types.get_all_metal_types(): self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])
                
            self.combo_location.clear()
            for l in self.manager.storage_locations.get_all_locations(): self.combo_location.addItem(l['name'], l['id'])
                
            self.combo_supplier.clear()
            for s in self.manager.suppliers.get_all_suppliers(): self.combo_supplier.addItem(s['name'], s['id'])
        except Exception: pass

    def save_last_state(self):
        """حفظ القيم الحالية في ملف json"""
        state = {
            "name": self.inp_name.text(),
            "category_id": self.combo_category.currentData(),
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
            print(f"Error saving state: {e}")

    def load_last_state(self):
        """تحميل القيم واستعادتها"""
        if not os.path.exists("inventory_last_state.json"):
            return
        try:
            with open("inventory_last_state.json", "r", encoding="utf-8") as f:
                state = json.load(f)
            
            # 1. استعادة النصوص والأرقام
            self.inp_name.setText(state.get("name", ""))
            self.spin_metal_cost.setValue(state.get("metal_cost", 0))
            self.spin_labor_cost.setValue(state.get("labor_cost", 0))
            self.spin_profit_margin.setValue(state.get("margin", 0))
            
            # 2. استعادة نوع المعدن (Metal) - مهم جداً
            metal_id = state.get("metal_type_id")
            if metal_id is not None:
                idx = self.combo_metal.findData(metal_id)
                if idx >= 0: self.combo_metal.setCurrentIndex(idx)

            # 3. استعادة بقية القوائم
            idx_cat = self.combo_category.findData(state.get("category_id"))
            if idx_cat >= 0: self.combo_category.setCurrentIndex(idx_cat)
            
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

    def save_item(self):
        # 1. جمع البيانات من الواجهة
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
            return
            
        barcode = self.inp_barcode.text().strip() or None
        item_type = self.combo_item_type.currentData()
        category_id = self.combo_category.currentData()
        metal_type_id = self.combo_metal.currentData()
        weight = self.spin_weight.value()
        quantity = self.spin_qty.value() 
        metal_cost = self.spin_metal_cost.value()
        labor_cost = self.spin_labor_cost.value()
        profit_margin = self.spin_profit_margin.value()
        margin_type = self.combo_margin_type.currentData()
        total_cost = self.spin_total_cost.value()
        selling_price = self.spin_selling_price.value()
        location_id = self.combo_location.currentData()
        supplier_id = self.combo_supplier.currentData()

        # 2. البحث عن منتج مطابق في قاعدة البيانات لمنع التكرار أو عرض خيار الدمج
        existing_item = None
        try:
            with self.manager.inventory.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT * FROM Inventory
                    WHERE 
                        (barcode = %s AND barcode IS NOT NULL AND barcode != '')
                        OR (
                            name = %s
                            AND item_type = %s
                            AND category_id <=> %s
                            AND metal_type_id <=> %s
                            AND ABS(weight - %s) < 0.001
                            AND ABS(metal_cost_per_gram - %s) < 0.01
                            AND ABS(selling_price - %s) < 0.01
                        )
                    LIMIT 1
                """
                params = (barcode, name, item_type, category_id, metal_type_id, weight, metal_cost, selling_price)
                cursor.execute(query, params)
                existing_item = cursor.fetchone()
        except Exception as e:
            print(f"Erreur de recherche : {e}")

        # 3. معالجة حالة المنتج المطابق (الدمج)
        if existing_item:
            msg = QMessageBox(self)
            msg.setWindowTitle("Produit Identique Détecté")
            msg.setIcon(QMessageBox.Question)
            msg.setText(f"L'article '{name}' existe déjà (Poids: {weight}g).\nStock actuel : {int(existing_item.get('remaining_quantity') or 0)} pcs\n\nVoulez-vous AJOUTER (+{quantity} pcs) au lot existant ?")

            btn_merge = msg.addButton(" Fusionner (Ajouter)", QMessageBox.AcceptRole)
            btn_merge.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; padding: 5px;")
            btn_new = msg.addButton(" Créer un nouveau", QMessageBox.DestructiveRole)
            btn_new.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 5px;")
            btn_cancel = msg.addButton(" Annuler", QMessageBox.RejectRole)

            msg.exec()
            clicked_btn = msg.clickedButton()

            if clicked_btn == btn_cancel:
                return
            elif clicked_btn == btn_merge:
                try:
                    with self.manager.inventory.db.get_db_connection() as conn:
                        cursor = conn.cursor()
                        old_id = existing_item['id']
                        cursor.execute("""
                            UPDATE Inventory
                            SET quantity = quantity + %s,
                                remaining_quantity = remaining_quantity + %s,
                                status = IF(status = 'Sold', 'Available', status)
                            WHERE id = %s
                        """, (quantity, quantity, old_id))
                        conn.commit()

                    self.item_saved.emit()
                    updated_item = self.manager.inventory.get_item_by_id(old_id)
                    if updated_item:
                        self.session_added_items = [it for it in self.session_added_items if it['id'] != old_id]
                        self.session_added_items.insert(0, updated_item)
                        self.update_recent_table()

                    # تصحيح: مسح جزئي للبقاء على البيانات المشتركة
                    self.clear_form(full_clear=False)
                    self.inp_barcode.setFocus()
                    return
                except Exception as e:
                    QMessageBox.critical(self, "Erreur", f"Erreur lors de la fusion : {e}")
                    return

        # 4. إضافة منتج جديد (في حال عدم وجود تطابق أو اختيار "إنشاء جديد")
        data = {
            "barcode": barcode, "name": name, "item_type": item_type,
            "category_id": category_id, "metal_type_id": metal_type_id,
            "weight": weight, "quantity": quantity,
            "metal_cost_per_gram": metal_cost, "labor_cost_per_gram": labor_cost, 
            "profit_margin": profit_margin, "margin_type": margin_type, 
            "total_cost": total_cost, "selling_price": selling_price,
            "location_id": location_id, "supplier_id": supplier_id
        }
        
        new_id = self.manager.inventory.add_item(**data)
        if new_id:
            self.item_saved.emit() 
            new_item_data = self.manager.inventory.get_item_by_id(new_id)
            
            # ضمان وجود بيانات للعرض في الجدول في حال تأخر الاستعلام
            if not new_item_data:
                new_item_data = {
                    'id': new_id, 'barcode': barcode or "-", 'name': name, 'item_type': item_type,
                    'weight': weight, 'quantity': quantity, 'selling_price': selling_price
                }
                
            self.session_added_items.insert(0, new_item_data)
            self.update_recent_table()

            self.save_last_state()  
            self.clear_form(full_clear=False)
            self.inp_barcode.setFocus()
            
    def update_recent_table(self):
        self.table_recent.setRowCount(len(self.session_added_items))
        
        for row, item in enumerate(self.session_added_items):
            it_code = QTableWidgetItem(str(item.get('barcode') or "-"))
            it_code.setFont(QFont("", 11, QFont.Bold))
            self.table_recent.setItem(row, 0, it_code)
            
            name_item = QTableWidgetItem(str(item.get('name') or ""))
            name_item.setData(Qt.UserRole, item) 
            self.table_recent.setItem(row, 1, name_item)
            
            i_type = item.get('item_type', 'WEIGHT')
            type_str = "Poids" if i_type == 'WEIGHT' else "Pièce"
            self.table_recent.setItem(row, 2, QTableWidgetItem(type_str))
            
            if i_type == 'WEIGHT':
                qty_str = f"{float(item.get('weight') or 0):.2f} g"
            else:
                qty_str = f"{int(item.get('quantity') or 0)} pcs"
                
            qty_item = QTableWidgetItem(qty_str)
            qty_item.setTextAlignment(Qt.AlignCenter)
            self.table_recent.setItem(row, 3, qty_item)
            
            price_item = QTableWidgetItem(f"{float(item.get('selling_price') or 0):,.2f} DA")
            price_item.setForeground(QColor("#27ae60"))
            price_item.setFont(QFont("", 12, QFont.Bold))
            price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table_recent.setItem(row, 4, price_item)
            
            btn_container = QWidget()
            btn_layout = QHBoxLayout(btn_container)
            btn_layout.setContentsMargins(2, 2, 2, 2)
            btn_layout.setSpacing(8)
            
            btn_print = QPushButton()
            btn_print.setIcon(qta.icon("fa5s.print", color="#34495e"))
            btn_print.setFixedSize(35, 35)
            btn_print.setStyleSheet("background-color: #ecf0f1; border-radius: 6px;")
            btn_print.clicked.connect(lambda _, d=item: self.print_recent_item(d))
            
            btn_edit = QPushButton()
            btn_edit.setIcon(qta.icon("fa5s.edit", color="#f39c12"))
            btn_edit.setFixedSize(35, 35)
            btn_edit.setStyleSheet("background-color: #fdf2e9; border-radius: 6px;")
            btn_edit.clicked.connect(lambda _, d=item: self.edit_recent_item(d))
            
            btn_delete = QPushButton()
            btn_delete.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
            btn_delete.setFixedSize(35, 35)
            btn_delete.setStyleSheet("background-color: #fadbd8; border-radius: 6px;")
            btn_delete.clicked.connect(lambda _, d=item: self.delete_recent_item(d))
            
            btn_layout.addWidget(btn_print)
            btn_layout.addWidget(btn_edit)
            btn_layout.addWidget(btn_delete)
            
            self.table_recent.setCellWidget(row, 5, btn_container)

    def print_recent_item(self, item_data):
        if not item_data: return
        config_file = "config.json"
        if not os.path.exists(config_file): return

        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception: return

        label_config = config.get("label_config", {})
        printer_name = label_config.get("printer_name", "")

        if not printer_name:
            QMessageBox.warning(self, "Erreur", "Aucune imprimante sélectionnée.")
            return

        dlg = LabelPrintPreviewDialog(label_config, item_data, self)
        dlg.exec()

    def edit_recent_item(self, item_data):
        dialog = ProductEditDialog(self.manager, item_data, self)
        if dialog.exec():
            updated_data = self.manager.inventory.get_item_by_id(item_data['id'])
            if updated_data:
                for i, itm in enumerate(self.session_added_items):
                    if itm['id'] == item_data['id']:
                        self.session_added_items[i] = updated_data
                        break
                self.update_recent_table()
                self.item_saved.emit()

    def delete_recent_item(self, item_data):
        reply = QMessageBox.question(self, "Confirmation", f"Voulez-vous vraiment supprimer '{item_data['name']}' ?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            if self.manager.inventory.delete_item(item_data['id']):
                self.session_added_items = [itm for itm in self.session_added_items if itm['id'] != item_data['id']]
                self.update_recent_table()
                self.item_saved.emit()

    def clear_form(self, full_clear=True):
        self.inp_barcode.clear()
        self.spin_weight.setValue(0)
        self.spin_qty.setValue(1)
        
        if full_clear:
            self.inp_name.clear()
            self.spin_metal_cost.setValue(0)
            self.spin_labor_cost.setValue(0)
            self.spin_profit_margin.setValue(0)
            self.combo_metal.setCurrentIndex(0)
            self.combo_category.setCurrentIndex(0)
        
        self.calculate_totals()

    def generate_barcode(self):
        now = datetime.datetime.now()
        code_12 = f"21{now.strftime('%y%j%H%M%S')}{random.randint(10, 99)}"[-12:]
        check = (10 - ((sum(int(code_12[i]) for i in range(12) if i%2==0) + sum(int(code_12[i]) for i in range(12) if i%2!=0)*3) % 10)) % 10
        self.inp_barcode.setText(f"{code_12}{check}")

    def refresh_data(self):
        self.load_combos()