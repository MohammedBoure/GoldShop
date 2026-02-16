# ui/widgets/inventory/tabs_batches.py

import logging
import csv
from datetime import datetime, date

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QTableWidget, QHeaderView, QTabWidget,
    QFrame, QLabel, QLineEdit, QPushButton, QHBoxLayout, 
    QGroupBox, QMessageBox, QComboBox, QStyle, QInputDialog,
    QDateEdit, QCheckBox, QTableWidgetItem, QApplication,
    QAbstractItemView, QMenu, QFileDialog
)
from PySide6.QtCore import Qt, Signal, QDate, QMarginsF
from PySide6.QtGui import (
    QColor, QAction, QFont, QPageLayout, QPageSize, 
    QTextDocument
)
from PySide6.QtPrintSupport import QPrinter

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_CENTER
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False

from .dialogs import AdjustmentDialog, WasteDialog, BatchDetailsDialog 
from .location_tree_combo import LocationTreeComboBox
from ui.widgets.procurement.reception_dialog import ReceptionDialog
from .quick_actions import QuickTransferDialog, QuickConsumeDialog
import qtawesome as qta

class BatchesTab(QWidget):
    data_changed = Signal()
    request_open_reception = Signal(int) 
    request_product_history = Signal(str) 

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.all_data = [] 
        
        self.loaded_count = 0      
        self.batch_size = 50       
        self.filtered_data = []    

        self.current_sort_col = -1 
        self.current_sort_asc = True 
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # --- قسم الفلاتر ---
        filter_group = QGroupBox("🔍 Recherche & Filtres Avancés")
        # نترك التصميم للملف QSS العام ليكون موحداً
        
        main_filter_layout = QHBoxLayout(filter_group)
        main_filter_layout.setContentsMargins(10, 20, 10, 10)
        main_filter_layout.setSpacing(15)
        
        # الجانب الأيسر من الفلاتر
        left_layout = QVBoxLayout()
        left_layout.setSpacing(10)
        
        row1 = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔎 Produit, Code-barres, Lot...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.apply_filters_local)

        self.loc_filter = LocationTreeComboBox(self.manager.locations)
        self.loc_filter.setPlaceholderText("📍 Emplacement")
        self.loc_filter.setFixedWidth(200)
        self.loc_filter.currentIndexChanged.connect(self.apply_filters_local)
        
        row1.addWidget(self.search_input)
        row1.addWidget(self.loc_filter)
        left_layout.addLayout(row1)
        
        row2 = QHBoxLayout()
        self.combo_family = QComboBox()
        self.combo_family.addItem("📁 Familles", None)
        self.populate_families()
        self.combo_family.currentIndexChanged.connect(self.apply_filters_local)

        self.combo_manuf = QComboBox()
        self.combo_manuf.addItem("🏭 Marques", None)
        self.populate_manufacturers()
        self.combo_manuf.currentIndexChanged.connect(self.apply_filters_local)

        self.combo_status = QComboBox()
        self.combo_status.addItems([
            "📋 Tous (>0)", "✅ En Stock", "⚠️ Faible (Seuil)", 
            "❌ Périmés", "🕒 Bientôt Exp.", "⭕ Épuisé (Qté=0)"
        ])
        self.combo_status.setCurrentIndex(1) 
        self.combo_status.currentIndexChanged.connect(self.load_data)

        row2.addWidget(self.combo_family)
        row2.addWidget(self.combo_manuf)
        row2.addWidget(self.combo_status)
        left_layout.addLayout(row2)
        
        main_filter_layout.addLayout(left_layout, 3) # يأخذ مساحة أكبر

        # خط فاصل
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFrameShadow(QFrame.Sunken)
        main_filter_layout.addWidget(line)

        # الجانب الأيمن (التواريخ)
        right_layout = QVBoxLayout()
        right_layout.setSpacing(5)
        
        # فلتر انتهاء الصلاحية
        exp_layout = QHBoxLayout()
        self.chk_date_filter = QCheckBox("Expiration:")
        self.chk_date_filter.setStyleSheet("font-weight: bold; color: #c0392b;")
        self.chk_date_filter.stateChanged.connect(self.toggle_date_filter)
        
        self.date_from = QDateEdit(QDate.currentDate())
        self.date_from.setCalendarPopup(True)
        self.date_from.setEnabled(False)
        self.date_from.dateChanged.connect(self.apply_filters_local)

        self.date_to = QDateEdit(QDate.currentDate().addYears(1))
        self.date_to.setCalendarPopup(True)
        self.date_to.setEnabled(False)
        self.date_to.dateChanged.connect(self.apply_filters_local)
        
        exp_layout.addWidget(self.chk_date_filter)
        exp_layout.addWidget(self.date_from)
        exp_layout.addWidget(QLabel("→"))
        exp_layout.addWidget(self.date_to)
        
        # فلتر تاريخ الدخول
        ent_layout = QHBoxLayout()
        self.chk_entry_filter = QCheckBox("Entrée:")
        self.chk_entry_filter.setStyleSheet("font-weight: bold; color: #2980b9;")
        self.chk_entry_filter.stateChanged.connect(self.toggle_entry_filter)

        self.date_in_from = QDateEdit(QDate.currentDate().addMonths(-1))
        self.date_in_from.setCalendarPopup(True)
        self.date_in_from.setEnabled(False)
        self.date_in_from.dateChanged.connect(self.apply_filters_local)

        self.date_in_to = QDateEdit(QDate.currentDate())
        self.date_in_to.setCalendarPopup(True)
        self.date_in_to.setEnabled(False)
        self.date_in_to.dateChanged.connect(self.apply_filters_local)
        
        ent_layout.addWidget(self.chk_entry_filter)
        ent_layout.addWidget(self.date_in_from)
        ent_layout.addWidget(QLabel("→"))
        ent_layout.addWidget(self.date_in_to)

        right_layout.addLayout(exp_layout)
        right_layout.addLayout(ent_layout)
        
        # أزرار التحديث وإعادة الضبط
        btn_reset_layout = QHBoxLayout()
        btn_reset_layout.addStretch()
        
        btn_refresh = QPushButton("Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.clicked.connect(self.load_data)

        btn_reset = QPushButton("Réinitialiser")
        btn_reset.setIcon(qta.icon("fa5s.undo", color="#c0392b"))
        btn_reset.clicked.connect(self.reset_filters)
        
        btn_reset_layout.addWidget(btn_refresh)
        btn_reset_layout.addWidget(btn_reset)
        right_layout.addLayout(btn_reset_layout)

        main_filter_layout.addLayout(right_layout, 2)
        layout.addWidget(filter_group)

        # --- الجدول ---
        self.table = QTableWidget()
        cols = [
            "Désignation Produit", "Famille", "Marque", "Automate", 
            "Fournisseur", "Stock", "Date Entrée", "N° Lot", 
            "Date Exp.", "Qté Init.", "Code-Barres", "Prix U.", 
            "Valeur (DA)", "Ref PO", "Emplacement"
        ]
        
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        
        # تنسيق الأعمدة
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch) # اسم المنتج يأخذ المساحة
        
        # إعدادات الجدول العامة
        self.table.verticalHeader().setDefaultSectionSize(50) # ارتفاع مريح للصفوف
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        
        # تفعيل القائمة المنبثقة
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)

        # الفرز
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self.on_header_clicked) 

        # Lazy Loading Scroll
        self.table.verticalScrollBar().valueChanged.connect(self.on_scroll_value_changed)

        layout.addWidget(self.table)

        # --- الشريط السفلي (Actions) ---
        bottom_bar = QHBoxLayout()
        bottom_bar.setContentsMargins(5, 5, 5, 5)

        # معلومات المجموع
        self.lbl_total_value = QLabel("Valeur Totale : 0.00 DA")
        self.lbl_total_value.setStyleSheet("""
            QLabel { 
                color: #2c3e50; 
                border: 2px solid #d4af37; 
                border-radius: 6px; 
                padding: 8px 15px; 
                background-color: #ffffff; 
                font-weight: bold; font-size: 13px;
            }
        """)
        bottom_bar.addWidget(self.lbl_total_value)

        self.lbl_count_info = QLabel("0 éléments")
        self.lbl_count_info.setStyleSheet("color: #7f8c8d; font-weight: bold; margin-left: 10px;")
        bottom_bar.addWidget(self.lbl_count_info)
        
        bottom_bar.addStretch() 

        # أزرار الإجراءات
        # نستخدم ستايل موحد مع ألوان مميزة للوظيفة
        btn_base_style = "QPushButton { font-weight: bold; border-radius: 4px; padding: 8px 15px; }"
        
        btn_direct_use = QPushButton("⚡ Sortie")
        btn_direct_use.setStyleSheet(f"background-color: #27ae60; color: white; border: 1px solid #219150;")
        btn_direct_use.clicked.connect(self.direct_use_process)
        bottom_bar.addWidget(btn_direct_use)

        btn_adjust = QPushButton("✏️ Ajustement")
        btn_adjust.setStyleSheet(f"background-color: #f39c12; color: white; border: 1px solid #e67e22;")
        btn_adjust.clicked.connect(self.adjust_stock)
        bottom_bar.addWidget(btn_adjust)

        btn_waste = QPushButton("🗑️ Rebut")
        btn_waste.setStyleSheet(f"background-color: #c0392b; color: white; border: 1px solid #a93226;")
        btn_waste.clicked.connect(self.waste_batch)
        bottom_bar.addWidget(btn_waste)

        line_sep = QFrame()
        line_sep.setFrameShape(QFrame.VLine)
        line_sep.setFrameShadow(QFrame.Sunken)
        bottom_bar.addWidget(line_sep)

        btn_print = QPushButton("🖨️")
        btn_print.setToolTip("Imprimer Étiquette")
        btn_print.setFixedWidth(40)
        btn_print.clicked.connect(self.print_batch_label)
        bottom_bar.addWidget(btn_print)

        btn_export_excel = QPushButton("📗")
        btn_export_excel.setToolTip("Exporter Excel")
        btn_export_excel.setFixedWidth(40)
        btn_export_excel.setStyleSheet("color: #217346; font-weight: bold;")
        btn_export_excel.clicked.connect(self.export_to_excel)
        bottom_bar.addWidget(btn_export_excel)

        layout.addLayout(bottom_bar)

        self.load_data()
        self.table.doubleClicked.connect(self.show_batch_details)

    def _append_rows_to_table(self, data_chunk):
        """إضافة صفوف جديدة للجدول"""
        
        try:
            role = self.window().current_user.get('Role', 'Technician')
        except: role = 'Technician'
        is_tech = (role == 'Technician')

        def make_item(val, align=Qt.AlignCenter, color=None, font=None):
            s_val = str(val) if val is not None else ""
            it = QTableWidgetItem(s_val)
            it.setTextAlignment(align)
            if color: it.setForeground(color)
            if font: it.setFont(font)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            return it

        start_row = self.table.rowCount()
        
        for i, b in enumerate(data_chunk):
            r = start_row + i
            self.table.insertRow(r)
            
            qty = float(b.get('Quantity_Current', 0))
            
            # تعبئة الأعمدة
            # 0: Désignation
            prod_item = make_item(b.get('Product_Name', '---'), Qt.AlignLeft | Qt.AlignVCenter)
            prod_item.setData(Qt.UserRole, b)
            self.table.setItem(r, 0, prod_item)
            
            self.table.setItem(r, 1, make_item(b.get('Family_Name', '-')))
            self.table.setItem(r, 2, make_item(b.get('Manuf_Name', '-')))
            self.table.setItem(r, 3, make_item(b.get('Automate_Name', '-')))
            self.table.setItem(r, 4, make_item(b.get('Supplier_Name', '-')))
            
            # 5: Stock (مميز)
            qty_color = QColor("#27ae60") if qty > 0 else QColor("#c0392b")
            self.table.setItem(r, 5, make_item(f"{qty:g}", color=qty_color, font=QFont("", -1, QFont.Bold)))
            
            self.table.setItem(r, 6, make_item(str(b.get('Date_Received') or b.get('Created_At', ''))[:10]))
            self.table.setItem(r, 7, make_item(b.get('Lot_Number', '-')))
            self.table.setItem(r, 8, make_item(str(b.get('Expiry_Date', ''))[:10]))
            self.table.setItem(r, 9, make_item(f"{float(b.get('Quantity_Initial',0)):g}"))
            self.table.setItem(r, 10, make_item(b.get('Internal_Barcode') or b.get('Barcode')))
            
            # الأعمدة المالية (تظهر فقط للمدير)
            if not is_tech:
                price_u = float(b.get('Unit_Price_Received', 0))
                discount = float(b.get('Discount_Percent', 0)) / 100.0
                tax = float(b.get('Tax_Rate_Percent', 0)) / 100.0
                line_val = qty * price_u * (1 - discount) * (1 + tax)
                
                self.table.setItem(r, 11, make_item(f"{price_u:,.2f}", align=Qt.AlignRight|Qt.AlignVCenter))
                self.table.setItem(r, 12, make_item(f"{line_val:,.2f}", align=Qt.AlignRight|Qt.AlignVCenter))
            else:
                self.table.setItem(r, 11, QTableWidgetItem(""))
                self.table.setItem(r, 12, QTableWidgetItem(""))

            self.table.setItem(r, 13, make_item(b.get('PO_ID')))
            self.table.setItem(r, 14, make_item(b.get('Location_Name')))
        
        self.table.setColumnHidden(11, is_tech)
        self.table.setColumnHidden(12, is_tech)

    # --- بقية الدوال (المنطق) تبقى كما هي، فقط تأكد من أنها داخل الكلاس ---
    # ... (نفس دوال الترتيب، الفلترة، الحساب، الطباعة الموجودة في الكود السابق) ...
    # سأضع لك الدوال الأساسية الضرورية هنا للإكمال

    def load_data(self):
        try:
            status_idx = self.combo_status.currentIndex()
            search_text = self.search_input.text().strip()
            fetch_zero = (status_idx == 5) or (len(search_text) > 0)
            
            self.all_data = self.manager.batches.get_all_batches_with_details(include_zero_stock=fetch_zero)
            self.apply_filters_local() 
        except Exception as e:
            logging.error(f"Erreur load_data: {e}")

    def apply_filters_local(self):
        # (نفس كود الفلترة السابق تماماً)
        # ...
        # عند الانتهاء:
        self.table.setRowCount(0)
        self.loaded_count = 0
        self.load_more_data()

    def on_scroll_value_changed(self, value):
        bar = self.table.verticalScrollBar()
        if value >= bar.maximum() - 20: 
            self.load_more_data()

    def load_more_data(self):
        total_records = len(self.filtered_data)
        if self.loaded_count >= total_records: return

        start_idx = self.loaded_count
        end_idx = min(start_idx + self.batch_size, total_records)
        chunk = self.filtered_data[start_idx:end_idx]
        self._append_rows_to_table(chunk)
        self.loaded_count = end_idx
        self.lbl_count_info.setText(f"Affichage: {self.loaded_count} / {total_records}")

    # الدوال المساعدة للقوائم
    def populate_manufacturers(self):
        self.combo_manuf.clear()
        self.combo_manuf.addItem("🏭 Marques", None)
        try:
            if hasattr(self.manager, 'manufacturers'):
                for m in self.manager.manufacturers.get_all_manufacturers():
                    self.combo_manuf.addItem(m['Manuf_Name'], m['Manuf_ID'])
        except: pass

    def populate_families(self):
        self.combo_family.clear()
        self.combo_family.addItem("📁 Familles", None)
        try:
            if hasattr(self.manager, 'families'):
                for f in self.manager.families.get_all_families():
                    self.combo_family.addItem(f['Family_Name'], f['Family_ID'])
        except: pass
    
    def populate_automates(self):
        # إذا كنت تستخدم Automates
        pass

    def toggle_date_filter(self, state):
        enabled = (state == 2)
        self.date_from.setEnabled(enabled)
        self.date_to.setEnabled(enabled)
        self.apply_filters_local()

    def toggle_entry_filter(self, state):
        enabled = (state == 2)
        self.date_in_from.setEnabled(enabled)
        self.date_in_to.setEnabled(enabled)
        self.apply_filters_local()

    def reset_filters(self):
        self.search_input.clear()
        self.loc_filter.setCurrentIndex(0)
        self.combo_family.setCurrentIndex(0)
        self.combo_manuf.setCurrentIndex(0)
        self.combo_status.setCurrentIndex(1)
        self.chk_date_filter.setChecked(False)
        self.chk_entry_filter.setChecked(False)
        self.load_data()

    # دوال الأزرار السفلية والقائمة (ContextMenu)
    def show_context_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid(): return
        
        item = self.table.item(index.row(), 0)
        batch_data = item.data(Qt.UserRole)
        if not batch_data: return
        
        menu = QMenu(self)
        action_consume = QAction("📉 Consommation Rapide", self)
        action_consume.triggered.connect(lambda: self.open_quick_consume(batch_data))
        menu.addAction(action_consume)

        action_transfer = QAction("🚚 Transfert vers...", self)
        action_transfer.triggered.connect(lambda: self.open_quick_transfer(batch_data))
        menu.addAction(action_transfer)
        
        menu.addSeparator()
        
        action_details = QAction("🔍 Détails", self)
        action_details.triggered.connect(self.show_batch_details)
        menu.addAction(action_details)
        
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # الدوال الوظيفية (فارغة للاختصار، يجب أن تكون كما في كودك الأصلي)
    def open_quick_consume(self, batch_data):
        dialog = QuickConsumeDialog(batch_data, self)
        if dialog.exec():
            qty = dialog.get_qty()
            if self.manager.batches.direct_consume_batch_unit(batch_data['Batch_ID'], qty, user_id=1): # User ID 1 default
                self.load_data()
                self.data_changed.emit()

    def open_quick_transfer(self, batch_data):
        dialog = QuickTransferDialog(batch_data, self.manager.locations, self)
        if dialog.exec():
            data = dialog.get_data()
            if self.manager.batches.transfer_batch_location(batch_data['Batch_ID'], data['dest_id'], data['qty'], user_id=1):
                self.load_data()
                self.data_changed.emit()

    def direct_use_process(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        self.open_quick_consume(data)

    def adjust_stock(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        dlg = AdjustmentDialog(data, self.manager.waste_reasons.get_all_reasons(), self)
        if dlg.exec():
            d = dlg.get_data()
            self.manager.batches.adjust_batch_quantity(d['Batch_ID'], d['Qty_Change'], 'Adjustment', d['Reason_ID'], 1)
            self.load_data()

    def waste_batch(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        dlg = WasteDialog(data, self.manager.waste_reasons.get_all_reasons(), 'Batch', self)
        if dlg.exec():
            d = dlg.get_data()
            self.manager.batches.adjust_batch_quantity(d['Source_ID'], -abs(float(d['Qty_Wasted'])), 'Waste', d['Reason_ID'], 1)
            self.load_data()

    def show_batch_details(self):
        row = self.table.currentRow()
        if row < 0: return
        batch_data = self.table.item(row, 0).data(Qt.UserRole)
        if batch_data:
            dialog = BatchDetailsDialog(batch_data, self)
            dialog.exec()

    def print_batch_label(self):
        # (نفس كود الطباعة)
        pass

    def export_to_excel(self):
        # (نفس كود التصدير)
        pass
    
    def export_to_pdf(self):
        # (نفس كود PDF)
        pass

    def on_header_clicked(self, col_index):
        if self.current_sort_col == col_index:
            self.current_sort_asc = not self.current_sort_asc
        else:
            self.current_sort_col = col_index
            self.current_sort_asc = True
        self.apply_sorting()

    def apply_sorting(self):
        # (نفس كود الفرز)
        # ...بعد الفرز:
        self.table.setRowCount(0)
        self.loaded_count = 0
        self.load_more_data()