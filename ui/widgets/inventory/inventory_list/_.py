# ui/widgets/inventory/inventory_view.py

import os
import json
import random
import datetime
import io
import copy

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QDialog,
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QSpinBox,
    QCheckBox, QInputDialog, QTabWidget, QScrollArea, QApplication,
    QSplitter, QGridLayout, QSizePolicy, QAbstractSpinBox,
    QListWidget, QListWidgetItem 
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPixmap 
import qtawesome as qta

from ui.dialogs.price_update import PriceUpdateDialog
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.dialogs.printer_label import LocalLabelPrinter,LabelPrintPreviewDialog
from ui.dialogs.Product_edit import ProductEditDialog
from ui.dialogs.margin_update import MarginUpdateDialog


class SortableTableWidgetItem(QTableWidgetItem):
    def __init__(self, text, sort_value=None):
        super().__init__(text)
        self.sort_value = sort_value if sort_value is not None else text

    def __lt__(self, other):
        try:
            if isinstance(self.sort_value, (int, float)) and isinstance(other.sort_value, (int, float)):
                return float(self.sort_value) < float(other.sort_value)
            return str(self.sort_value).lower() < str(other.sort_value).lower()
        except Exception:
            return super().__lt__(other)


class ProductNameSelectionDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Sélectionner une Désignation")
        self.setFixedSize(400, 500)
        self.setStyleSheet("QDialog { background-color: #f4f7fa; }")
        self.init_ui()
        self.load_names()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 Rechercher une désignation...")
        self.search_bar.setFixedHeight(40)
        self.search_bar.setStyleSheet("font-size: 14px; padding: 5px; border: 2px solid #bdc3c7; border-radius: 8px;")
        self.search_bar.textChanged.connect(self.filter_names)
        layout.addWidget(self.search_bar)
        
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget { font-size: 16px; font-weight: bold; border: 2px solid #bdc3c7; border-radius: 8px; background-color: white; }
            QListWidget::item { padding: 10px; border-bottom: 1px solid #ecf0f1; }
            QListWidget::item:selected { background-color: #3498db; color: white; }
            QListWidget::item:hover { background-color: #ecf0f1; color: #2c3e50; }
        """)
        self.list_widget.itemDoubleClicked.connect(self.accept) 
        layout.addWidget(self.list_widget)
        
        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setIcon(qta.icon("fa5s.times", color="#c0392b"))
        btn_cancel.setStyleSheet("padding: 8px; font-weight: bold; font-size: 14px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_select = QPushButton(" Sélectionner")
        btn_select.setIcon(qta.icon("fa5s.check", color="white"))
        btn_select.setStyleSheet("background-color: #27ae60; color: white; padding: 8px; font-weight: bold; font-size: 14px;")
        btn_select.clicked.connect(self.accept)
        
        btn_layout.addWidget(btn_cancel)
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
    
class InventoryListTab(QWidget):
    request_history = Signal(str)

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        self.limit = 50       
        self.offset = 0       
        self.is_loading = False  
        self.all_loaded = False  
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        toolbar = QHBoxLayout()
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Recherche (Code-barres, Nom)...")
        self.search_input.setFixedHeight(35)
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(300) 
        self.search_timer.timeout.connect(self.reset_and_load)
        self.search_input.textChanged.connect(self.search_timer.start)
        toolbar.addWidget(self.search_input, 2)

        self.filter_category = QComboBox()
        self.filter_category.setFixedHeight(35)
        self.filter_category.addItem("Toutes Catégories", None)
        self.filter_category.currentIndexChanged.connect(self.reset_and_load)
        toolbar.addWidget(self.filter_category, 1)

        self.btn_update_price = QPushButton("Mise à jour Cours Or")
        self.btn_update_price.setFixedHeight(35)
        self.btn_update_price.setIcon(qta.icon("fa5s.chart-line", color="#d35400"))
        self.btn_update_price.setStyleSheet("color: #d35400; font-weight: bold; border: 1px solid #d35400; padding: 5px 10px; border-radius: 4px;")
        self.btn_update_price.clicked.connect(self.open_price_update_dialog)
        toolbar.addWidget(self.btn_update_price) 

        self.btn_update_margin = QPushButton("Marge par Poids")
        self.btn_update_margin.setFixedHeight(35)
        self.btn_update_margin.setIcon(qta.icon("fa5s.percent", color="#2980b9"))
        self.btn_update_margin.setStyleSheet("color: #2980b9; font-weight: bold; border: 1px solid #2980b9; padding: 5px 10px; border-radius: 4px;")
        self.btn_update_margin.clicked.connect(self.open_margin_update_dialog)
        toolbar.addWidget(self.btn_update_margin)

        self.chk_show_zero = QCheckBox("Afficher Stock Épuisé")
        self.chk_show_zero.setStyleSheet("font-weight: bold; color: #c0392b;")
        self.chk_show_zero.stateChanged.connect(self.reset_and_load)
        toolbar.addWidget(self.chk_show_zero)

        self.btn_refresh = QPushButton()
        self.btn_refresh.setFixedHeight(35)
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.refresh_data)
        toolbar.addWidget(self.btn_refresh)

        layout.addLayout(toolbar)

        # 🟢 تعديل الأعمدة وحذف الكمية والنوع وإضافة المصنعية والفائدة
        self.table = QTableWidget()
        columns = ["ID", "Code-barres", "Article", "Catégorie", "Métal", "Poids U.", "Pds Reste", "Coût Façon", "Type Marge", "Marge", "P.Vente", "Réservé", "Statut", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)  # Poids U.
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)  # Pds Reste
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)  # Coût Façon
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeToContents)  # Type Marge
        self.table.horizontalHeader().setSectionResizeMode(9, QHeaderView.ResizeToContents)  # Marge
        self.table.horizontalHeader().setSectionResizeMode(13, QHeaderView.Fixed)            # Actions
        self.table.setColumnWidth(13, 60)
        
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        
        self.sort_col = 0
        self.sort_dir = "DESC"
        
        self.table.setSortingEnabled(False)
        self.table.horizontalHeader().setSectionsClickable(True)
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().setSortIndicator(0, Qt.DescendingOrder)
        self.table.horizontalHeader().sectionClicked.connect(self.handle_header_sort)
        
        self.table.clicked.connect(self.on_table_click)
        self.table.verticalScrollBar().valueChanged.connect(self.check_scroll_position)
        
        layout.addWidget(self.table)

        self.lbl_status = QLabel("Chargement...")
        self.lbl_status.setStyleSheet("color: #7f8c8d; font-size: 12px; font-weight: bold;")
        layout.addWidget(self.lbl_status)

        self.load_combos()

    def handle_header_sort(self, logical_index):
        # منع الترتيب عند الضغط على عمود الأزرار "Actions"
        if logical_index == 13: 
            return

        # عكس الترتيب (تصاعدي/تنازلي) إذا تم الضغط على نفس العمود
        if self.sort_col == logical_index:
            self.sort_dir = "DESC" if self.sort_dir == "ASC" else "ASC"
        else:
            self.sort_col = logical_index
            self.sort_dir = "ASC"

        # تغيير اتجاه السهم في الواجهة
        qt_order = Qt.AscendingOrder if self.sort_dir == "ASC" else Qt.DescendingOrder
        self.table.horizontalHeader().setSortIndicator(logical_index, qt_order)

        # تفريغ الجدول وتحميله من جديد بالترتيب الجديد
        self.reset_and_load()

    def load_combos(self):
        self.filter_category.clear()
        self.filter_category.addItem("Toutes Catégories", None)
        try:
            for c in self.manager.categories.get_all_categories():
                self.filter_category.addItem(c['name'], c['id'])
        except Exception: pass

    def open_price_update_dialog(self):
        dlg = PriceUpdateDialog(self.manager, self)
        if dlg.exec():
            self.reset_and_load()

    def open_margin_update_dialog(self):
        dlg = MarginUpdateDialog(self.manager, self)
        if dlg.exec():
            self.reset_and_load()
    def reset_and_load(self):
        self.table.setSortingEnabled(False) 
        self.table.clearContents()         
        self.table.setRowCount(0)           
        
        self.offset = 0           
        self.all_loaded = False   
        self.load_batch()  

    def check_scroll_position(self, value):
        if self.is_loading or self.all_loaded: return
        max_val = self.table.verticalScrollBar().maximum()
        if max_val > 0 and value >= (max_val * 0.9):
            self.load_batch()

    def load_batch(self):
        self.is_loading = True
        self.lbl_status.setText("Chargement en cours...")
        
        search_txt = self.search_input.text().strip()
        show_zero = self.chk_show_zero.isChecked()
        cat_id = self.filter_category.currentData()

        try:
            items, total_count, total_weight = self.manager.inventory.get_inventory_paginated(
                limit=self.limit, offset=self.offset, search_text=search_txt,
                show_zero_stock=show_zero, category_id=cat_id,
                sort_col=self.sort_col, sort_dir=self.sort_dir
            )
            
            if items:
                self.append_to_table(items)
                self.offset += len(items) 
                # 🟢 NOUVEAU : Mise à jour de l'affichage avec le poids total
                self.lbl_status.setText(f"Affichage: {self.table.rowCount()} / {total_count} articles   |   ⚖️ Poids Total : {total_weight:,.2f} g")
            else:
                self.all_loaded = True
                self.lbl_status.setText(f"Fin de la liste ({total_count} articles)   |   ⚖️ Poids Total : {total_weight:,.2f} g.")
        except Exception as e:
            self.lbl_status.setText("Erreur de chargement.")
        
        self.is_loading = False

    def append_to_table(self, items):
        self.table.setSortingEnabled(False)
        
        start_row = self.table.rowCount()
        self.table.setRowCount(start_row + len(items))
        
        for i, item in enumerate(items):
            row = start_row + i
            
            self.table.setItem(row, 0, SortableTableWidgetItem(str(item.get('id')), item.get('id')))
            self.table.setItem(row, 1, QTableWidgetItem(str(item.get('barcode') or "-")))
            
            name_item = QTableWidgetItem(str(item.get('name') or ""))
            name_item.setData(Qt.UserRole, item) 
            self.table.setItem(row, 2, name_item)
            
            i_type = item.get('item_type', 'WEIGHT')
            
            self.table.setItem(row, 3, QTableWidgetItem(str(item.get('category_name') or "-")))
            self.table.setItem(row, 4, QTableWidgetItem(str(item.get('metal_type_name') or "-")))
            
            # Poids U.
            weight_val = float(item.get('weight') or 0)
            weight_str = f"{weight_val:.2f} g" if i_type == 'WEIGHT' else "-"
            weight_item = SortableTableWidgetItem(weight_str, weight_val)
            weight_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 5, weight_item)

            # Pds Reste
            rem_weight_val = float(item.get('remaining_weight') or 0)
            rem_weight_str = f"{rem_weight_val:.2f} g" if i_type == 'WEIGHT' else "-"
            rem_weight_item = SortableTableWidgetItem(rem_weight_str, rem_weight_val)
            rem_weight_item.setTextAlignment(Qt.AlignCenter)
            if i_type == 'WEIGHT' and rem_weight_val <= 0:
                rem_weight_item.setBackground(QColor("#ffebee"))
                rem_weight_item.setForeground(QColor("#c0392b"))
            elif i_type == 'WEIGHT':
                rem_weight_item.setForeground(QColor("#27ae60"))
                rem_weight_item.setFont(QFont("Arial", 10, QFont.Bold))
            self.table.setItem(row, 6, rem_weight_item)
            
            # 🟢 التكلفة المصنعية
            labor_val = float(item.get('labor_cost_per_gram') or 0)
            labor_item = SortableTableWidgetItem(f"{labor_val:,.2f} DA", labor_val)
            labor_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 7, labor_item)

            # 🟢 نوع الفائدة
            margin_type = item.get('margin_type', 'FIXED')
            m_type_str = "%" if margin_type == "PERCENTAGE" else "Fixe"
            m_type_item = QTableWidgetItem(m_type_str)
            m_type_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 8, m_type_item)

            # 🟢 الفائدة
            margin_val = float(item.get('profit_margin') or 0)
            suffix = "%" if margin_type == "PERCENTAGE" else "DA"
            margin_item = SortableTableWidgetItem(f"{margin_val:,.2f} {suffix}", margin_val)
            margin_item.setTextAlignment(Qt.AlignCenter)
            margin_item.setForeground(QColor("#2980b9"))
            margin_item.setFont(QFont("Arial", 10, QFont.Bold))
            self.table.setItem(row, 9, margin_item)
            
            # السعر
            price_val = float(item.get('selling_price') or 0)
            p_item = SortableTableWidgetItem(f"{price_val:,.2f}", price_val)
            p_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 10, p_item)

            # محجوز لـ
            reserved_name = str(item.get('reserved_client_name') or '-')
            res_item = QTableWidgetItem(reserved_name)
            res_item.setTextAlignment(Qt.AlignCenter)
            if reserved_name != '-':
                res_item.setForeground(QColor("#8e44ad")) 
                res_item.setFont(QFont("Arial", 10, QFont.Bold))
            self.table.setItem(row, 11, res_item)
            
            # الحالة
            is_zero = (rem_weight_val <= 0)
            status = str(item.get('status') or 'Available')
            status_item = QTableWidgetItem(status)
            if status == 'Partially_Sold':
                status_item.setForeground(QColor("#d35400"))
            else:
                status_item.setForeground(QColor("green") if status == 'Available' and not is_zero else QColor("red"))
            self.table.setItem(row, 12, status_item)

            # الأزرار
            btn_print = QPushButton()
            btn_print.setIcon(qta.icon("fa5s.print", color="#34495e"))
            btn_print.setCursor(Qt.PointingHandCursor)
            btn_print.setFixedSize(28, 28) 
            btn_print.setStyleSheet("QPushButton { background-color: transparent; border: none; margin: 0px; padding: 0px; } QPushButton:hover { background-color: #e0e0e0; border-radius: 4px; }")
            btn_print.clicked.connect(lambda checked=False, data=item: self.print_barcode_action(data))

            container = QWidget()
            container.setStyleSheet("background-color: transparent;")
            layout = QHBoxLayout(container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.setAlignment(Qt.AlignCenter) 
            layout.addWidget(btn_print)
            self.table.setCellWidget(row, 13, container) 
            
        self.table.setSortingEnabled(True)

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        item = self.table.item(row, 2)
        if item and item.data(Qt.UserRole):
            data = item.data(Qt.UserRole)
            dialog = ProductEditDialog(self.manager, data, self)
            if dialog.exec():
                self.reset_and_load() 

    def print_barcode_action(self, item_data):
        if not item_data: return

        config_file = "config.json"
        if not os.path.exists(config_file):
            QMessageBox.warning(self, "Erreur", "Fichier de configuration introuvable.")
            return

        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"Erreur de lecture: {e}")
            return

        label_config = config.get("label_config", {})
        printer_name = label_config.get("printer_name", "")

        if not printer_name:
            QMessageBox.warning(self, "Erreur", "Aucune imprimante d'étiquettes n'est sélectionnée.")
            return

        dlg = LabelPrintPreviewDialog(label_config, item_data, self)
        dlg.exec()

    def refresh_data(self):
        self.load_combos()
        self.reset_and_load()

# =======================================================
# 🟢 2. تبويب إضافة المخزون السريع 
# =======================================================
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

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def restore_layout(self):
        self.recent_wrapper.show()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        self.splitter = QSplitter(Qt.Vertical) 
        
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
        self.btn_choose_name.clicked.connect(self.open_name_selection_dialog)
        
        name_lay = QHBoxLayout()
        name_lay.setSpacing(5); name_lay.setContentsMargins(0,0,0,0)
        name_lay.addWidget(self.inp_name)
        name_lay.addWidget(self.btn_choose_name)
        name_widget = QWidget(); name_widget.setLayout(name_lay)
        
        self.combo_item_type = QComboBox(); self.combo_item_type.setFixedHeight(45); self.combo_item_type.setStyleSheet(input_style + focus_style)
        self.combo_item_type.addItem("Au Poids (Or/Argent)", "WEIGHT")
        self.combo_item_type.addItem("À la Pièce (Montres, Accessoires)", "PIECE")
        self.combo_item_type.currentIndexChanged.connect(self.toggle_type_fields)

        self.combo_category = QComboBox(); self.combo_category.setFixedHeight(45); self.combo_category.setStyleSheet(input_style + focus_style)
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

        grid.addLayout(create_vbox("Code-barres:", bc_widget), 0, 0)
        grid.addLayout(create_vbox("Désignation:", name_widget), 0, 1) 
        grid.addLayout(create_vbox("Type d'Article:", self.combo_item_type), 0, 2)

        grid.addLayout(create_vbox("Catégorie:", self.combo_category), 1, 0)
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
        
        btn_box = QHBoxLayout()
        btn_box.setSpacing(15)
        
        self.btn_clear = QPushButton(" Vider")
        self.btn_clear.setIcon(qta.icon("fa5s.eraser", color="#2c3e50"))
        self.btn_clear.setFixedHeight(55)
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.setStyleSheet("background-color: #ecf0f1; color: #2c3e50; font-weight: bold; font-size: 16px; border-radius: 8px;")
        self.btn_clear.clicked.connect(self.clear_form)
        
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
        
        self.recent_wrapper = QGroupBox("📦 Articles ajoutés lors de cette session")
        self.recent_wrapper.setStyleSheet("QGroupBox { font-weight: bold; font-size: 16px; color: #2c3e50; border: 2px solid #bdc3c7; border-radius: 8px; margin-top: 10px; background-color: white; }")
        recent_layout = QVBoxLayout(self.recent_wrapper)
        
        # 🟢 تعديل جدول الإضافة الحديثة
        self.table_recent = QTableWidget()
        cols = ["Code", "Article", "Poids U.", "Pds Reste", "Coût Façon", "Type Marge", "Marge", "P.Vente", "Actions"]
        self.table_recent.setColumnCount(len(cols))
        self.table_recent.setHorizontalHeaderLabels(cols)
        
        header = self.table_recent.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.Fixed) # عمود الأزرار
        self.table_recent.setColumnWidth(8, 140) 
        
        self.table_recent.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_recent.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_recent.setAlternatingRowColors(True)
        self.table_recent.verticalHeader().setVisible(False)
        self.table_recent.verticalHeader().setDefaultSectionSize(55)
        self.table_recent.setSortingEnabled(True)

        self.table_recent.setStyleSheet("""
            QTableWidget { font-size: 15px; background-color: white; border: none; }
            QHeaderView::section { font-weight: bold; background-color: #ecf0f1; padding: 10px; border-bottom: 2px solid #bdc3c7; color: #2c3e50; font-size: 14px;}
        """)

        recent_layout.addWidget(self.table_recent)
        self.splitter.addWidget(self.recent_wrapper)

        self.splitter.setSizes([700, 300])
        main_layout.addWidget(self.splitter)

        self.load_combos()
        self.toggle_type_fields()

    def update_margin_suffix(self):
        if self.combo_margin_type.currentData() == "PERCENTAGE":
            self.spin_profit_margin.setSuffix(" %")
        else:
            self.spin_profit_margin.setSuffix(" DA/g")
        self.calculate_totals()

    def open_name_selection_dialog(self):
        dialog = ProductNameSelectionDialog(self.manager, self)
        if dialog.exec() == QDialog.Accepted:
            selected_name = dialog.get_selected_name()
            if selected_name:
                self.inp_name.setText(selected_name)
                self.combo_item_type.setFocus()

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

    def save_item(self):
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


        data = {
            "barcode": barcode, "name": name, "item_type": item_type,
            "category_id": category_id, "metal_type_id": metal_type_id,
            "weight": weight, "quantity": quantity,
            "metal_cost_per_gram": metal_cost, "labor_cost_per_gram": labor_cost, 
            "profit_margin": profit_margin, "margin_type": margin_type, 
            "total_cost": total_cost, "selling_price": selling_price,
            "location_id": location_id, "supplier_id": supplier_id
        }
        
        try:
            new_id = self.manager.inventory.add_item(**data)
            if new_id:
                self.item_saved.emit() 
                new_item_data = self.manager.inventory.get_item_by_id(new_id)
                
                if not new_item_data:
                    new_item_data = {
                        'id': new_id, 'barcode': barcode or "-", 'name': name, 'item_type': item_type,
                        'weight': weight, 'quantity': quantity, 'selling_price': selling_price,
                        'labor_cost_per_gram': labor_cost, 'margin_type': margin_type, 'profit_margin': profit_margin
                    }
                    
                self.session_added_items.insert(0, new_item_data)
                self.update_recent_table()

                self.clear_form()
                self.inp_barcode.setFocus()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ajouter le produit : {e}")
            
    def update_recent_table(self):
        self.table_recent.setSortingEnabled(False)
        self.table_recent.setRowCount(len(self.session_added_items))
        
        for row, item in enumerate(self.session_added_items):
            self.table_recent.setItem(row, 0, QTableWidgetItem(str(item.get('barcode') or "-")))
            
            name_item = QTableWidgetItem(str(item.get('name') or ""))
            name_item.setData(Qt.UserRole, item) 
            self.table_recent.setItem(row, 1, name_item)
            
            i_type = item.get('item_type', 'WEIGHT')
            
            # Poids U.
            weight_val = float(item.get('weight') or 0)
            weight_str = f"{weight_val:.2f} g" if i_type == 'WEIGHT' else "-"
            w_item = SortableTableWidgetItem(weight_str, weight_val)
            w_item.setTextAlignment(Qt.AlignCenter)
            self.table_recent.setItem(row, 2, w_item)

            # Pds Reste
            rem_weight_val = float(item.get('remaining_weight') or 0)
            rem_weight_str = f"{rem_weight_val:.2f} g" if i_type == 'WEIGHT' else "-"
            rem_w_item = SortableTableWidgetItem(rem_weight_str, rem_weight_val)
            rem_w_item.setTextAlignment(Qt.AlignCenter)
            rem_w_item.setForeground(QColor("#27ae60"))
            rem_w_item.setFont(QFont("", 11, QFont.Bold))
            self.table_recent.setItem(row, 3, rem_w_item)
            
            # 🟢 التكلفة المصنعية
            labor_val = float(item.get('labor_cost_per_gram') or 0)
            labor_item = SortableTableWidgetItem(f"{labor_val:,.2f} DA", labor_val)
            labor_item.setTextAlignment(Qt.AlignCenter)
            self.table_recent.setItem(row, 4, labor_item)

            # 🟢 نوع الفائدة
            margin_type = item.get('margin_type', 'FIXED')
            m_type_str = "%" if margin_type == "PERCENTAGE" else "Fixe"
            m_type_item = QTableWidgetItem(m_type_str)
            m_type_item.setTextAlignment(Qt.AlignCenter)
            self.table_recent.setItem(row, 5, m_type_item)

            # 🟢 الفائدة
            margin_val = float(item.get('profit_margin') or 0)
            suffix = "%" if margin_type == "PERCENTAGE" else "DA"
            margin_item = SortableTableWidgetItem(f"{margin_val:,.2f} {suffix}", margin_val)
            margin_item.setTextAlignment(Qt.AlignCenter)
            margin_item.setForeground(QColor("#2980b9"))
            margin_item.setFont(QFont("", 11, QFont.Bold))
            self.table_recent.setItem(row, 6, margin_item)
            
            # السعر
            price_val = float(item.get('selling_price') or 0)
            price_item = SortableTableWidgetItem(f"{price_val:,.2f} DA", price_val)
            price_item.setForeground(QColor("#27ae60"))
            price_item.setFont(QFont("", 12, QFont.Bold))
            price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table_recent.setItem(row, 7, price_item)
            
            # الأزرار
            btn_container = QWidget()
            btn_layout = QHBoxLayout(btn_container)
            btn_layout.setContentsMargins(5, 5, 5, 5)
            btn_layout.setSpacing(10)
            
            btn_print = QPushButton()
            btn_print.setIcon(qta.icon("fa5s.print", color="#34495e"))
            btn_print.setFixedSize(40, 40)
            btn_print.setStyleSheet("background-color: #ecf0f1; border-radius: 8px;")
            btn_print.clicked.connect(lambda _, d=item: self.print_recent_item(d))
            
            btn_edit = QPushButton()
            btn_edit.setIcon(qta.icon("fa5s.edit", color="#f39c12"))
            btn_edit.setFixedSize(40, 40)
            btn_edit.setStyleSheet("background-color: #fdf2e9; border-radius: 8px;")
            btn_edit.clicked.connect(lambda _, d=item: self.edit_recent_item(d))
            
            btn_delete = QPushButton()
            btn_delete.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
            btn_delete.setFixedSize(40, 40)
            btn_delete.setStyleSheet("background-color: #fadbd8; border-radius: 8px;")
            btn_delete.clicked.connect(lambda _, d=item: self.delete_recent_item(d))
            
            btn_layout.addWidget(btn_print)
            btn_layout.addWidget(btn_edit)
            btn_layout.addWidget(btn_delete)
            
            self.table_recent.setCellWidget(row, 8, btn_container)

        self.table_recent.setSortingEnabled(True)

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

    def clear_form(self):
        self.inp_barcode.clear()
        self.inp_name.clear()
        self.spin_weight.setValue(0)
        self.spin_qty.setValue(1)
        self.spin_metal_cost.setValue(0)
        self.spin_labor_cost.setValue(0)
        
        self.combo_margin_type.setCurrentIndex(0)
        self.spin_profit_margin.setValue(0)
        
        if self.combo_item_type.currentData() == "PIECE":
            self.spin_total_cost.setValue(0)
            self.spin_selling_price.setValue(0)
            
        self.calculate_totals() 

    def generate_barcode(self):
        now = datetime.datetime.now()
        code_12 = f"21{now.strftime('%y%j%H%M%S')}{random.randint(10, 99)}"[-12:]
        check = (10 - ((sum(int(code_12[i]) for i in range(12) if i%2==0) + sum(int(code_12[i]) for i in range(12) if i%2!=0)*3) % 10)) % 10
        self.inp_barcode.setText(f"{code_12}{check}")

    def refresh_data(self):
        self.load_combos()