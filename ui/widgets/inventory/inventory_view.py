# ui/widgets/inventory/inventory_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QDialog,
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QSpinBox,
    QCheckBox, QSplitter
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import random
import datetime


class PriceUpdateDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Mise à jour du Cours de l'Or")
        self.setFixedWidth(400)
        self.setStyleSheet("background-color: white;")
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # العنوان
        header = QLabel("Changement du Prix du Gramme")
        header.setStyleSheet("font-size: 16px; font-weight: bold; color: #d35400;")
        header.setAlignment(Qt.AlignCenter)
        layout.addWidget(header)
        
        form = QFormLayout()
        
        # اختيار العيار (المعدن)
        self.combo_metal = QComboBox()
        self.load_metals()
        
        # السعر الجديد للغرام
        self.spin_price = QDoubleSpinBox()
        self.spin_price.setRange(0, 1000000)
        self.spin_price.setDecimals(2)
        self.spin_price.setSuffix(" DA/g")
        self.spin_price.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
        
        form.addRow("Type de Métal (ex: 18K):", self.combo_metal)
        form.addRow("Nouveau Prix du Gramme:", self.spin_price)
        
        layout.addLayout(form)
        
        # تنبيه
        lbl_info = QLabel("⚠️ Attention: Cela va recalculer le prix de vente de TOUS les articles en stock pour ce métal.")
        lbl_info.setWordWrap(True)
        lbl_info.setStyleSheet("color: #7f8c8d; font-size: 11px; margin-top: 10px;")
        layout.addWidget(lbl_info)
        
        # أزرار
        btn_box = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.clicked.connect(self.reject)
        
        btn_apply = QPushButton("Appliquer le nouveau prix")
        btn_apply.setIcon(qta.icon("fa5s.chart-line", color="white"))
        btn_apply.setStyleSheet("background-color: #d35400; color: white; font-weight: bold; padding: 10px;")
        btn_apply.clicked.connect(self.apply_update)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_apply)
        layout.addLayout(btn_box)

    def load_metals(self):
        try:
            metals = self.manager.metal_types.get_all_metal_types()
            for m in metals:
                self.combo_metal.addItem(f"{m['name']}", m['id'])
        except: pass

    def update_gold_price_by_metal(self, metal_type_id, new_price_per_gram):
        """
        تحديث سعر البيع بناءً على نوع المعدن.
        تم التصحيح لاستخدام COALESCE لتجنب إنتاج قيم NULL.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # المعادلة الآمنة: (الوزن * السعر) + (تكلفة الصياغة أو 0)
                # COALESCE(col, 0) تعني: لو القيمة NULL اعتبرها 0
                query = """
                    UPDATE Inventory
                    SET selling_price = (COALESCE(weight, 0) * %s) + COALESCE(labor_cost_per_gram, 0)
                    WHERE metal_type_id = %s AND status = 'Available'
                """
                cursor.execute(query, (new_price_per_gram, metal_type_id))
                rows_affected = cursor.rowcount
                
                # خطوة إضافية: إصلاح أي قيم NULL قديمة قد تكون نتجت عن العملية السابقة
                cursor.execute("""
                    UPDATE Inventory 
                    SET selling_price = 0 
                    WHERE selling_price IS NULL
                """)
                
                conn.commit()
                
                logging.info(f"Mise à jour prix métal {metal_type_id}: {rows_affected} articles.")
                return rows_affected, "Mise à jour réussie."

        except Exception as e:
            logging.error(f"Erreur update_gold_price: {e}")
            return False, f"Erreur: {e}"

    def apply_update(self):
        price = self.spin_price.value()
        metal_id = self.combo_metal.currentData()
        metal_name = self.combo_metal.currentText()
        
        if price <= 0:
            QMessageBox.warning(self, "Erreur", "Veuillez entrer un prix valide.")
            return
            
        confirm = QMessageBox.question(self, "Confirmation", 
            f"Voulez-vous vraiment mettre à jour le prix de vente pour :\n\n"
            f"Métal: {metal_name}\n"
            f"Base: {price:,.2f} DA/g\n\n"
            f"Formule: (Poids x {price}) + Façon",
            QMessageBox.Yes | QMessageBox.No)
            
        if confirm == QMessageBox.Yes:
            count, msg = self.manager.inventory.update_gold_price_by_metal(metal_id, price)
            if count is not False:
                QMessageBox.information(self, "Succès", f"{msg}\n({count} articles mis à jour)")
                self.accept()
            else:
                QMessageBox.critical(self, "Erreur", msg)



class InventoryView(QWidget):
    # إشارة لفتح سجل التتبع
    request_history = Signal(str)

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        # --- متغيرات Lazy Loading ---
        self.limit = 50       # عدد العناصر في كل دفعة
        self.offset = 0       # نقطة البداية الحالية
        self.is_loading = False  # لمنع التكرار أثناء التحميل
        self.all_loaded = False  # هل انتهت البيانات؟
        
        self.current_edit_id = None
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # =========================================================
        # 1. القسم الأيمن: الجدول والبحث
        # =========================================================
        table_container = QWidget()
        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(0, 0, 0, 0)

        # --- شريط الأدوات العلوي ---
        toolbar = QHBoxLayout()
        
        # بحث
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Recherche (Code-barres, Nom)...")
        # نستخدم مؤقت لمنع التحديث مع كل حرف (لتحسين الأداء)
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(300) # انتظار 300ms بعد الكتابة
        self.search_timer.timeout.connect(self.reset_and_load)
        self.search_input.textChanged.connect(self.search_timer.start)
        
        toolbar.addWidget(self.search_input, 2)

        # فلتر التصنيف
        self.filter_category = QComboBox()
        self.filter_category.addItem("Toutes Catégories", None)
        self.filter_category.currentIndexChanged.connect(self.reset_and_load)
        toolbar.addWidget(self.filter_category, 1)

        self.btn_update_price = QPushButton("Mise à jour Cours Or")
        self.btn_update_price.setIcon(qta.icon("fa5s.chart-line", color="#d35400"))
        self.btn_update_price.setStyleSheet("color: #d35400; font-weight: bold; border: 1px solid #d35400; padding: 5px 10px; border-radius: 4px;")
        self.btn_update_price.setToolTip("Mettre à jour les prix de vente selon le cours du gramme")
        self.btn_update_price.clicked.connect(self.open_price_update_dialog)
        toolbar.addWidget(self.btn_update_price) 

        self.btn_refresh = QPushButton()

        self.chk_show_zero = QCheckBox("Afficher Stock Épuisé")
        self.chk_show_zero.setStyleSheet("font-weight: bold; color: #c0392b;")
        self.chk_show_zero.stateChanged.connect(self.reset_and_load)
        toolbar.addWidget(self.chk_show_zero)

        # زر تحديث
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.setToolTip("Actualiser")
        self.btn_refresh.clicked.connect(lambda: (self.load_combos(), self.reset_and_load()))
        toolbar.addWidget(self.btn_refresh)

        table_layout.addLayout(toolbar)

        # --- الجدول ---
        self.table = QTableWidget()
        columns = ["ID", "Code-barres", "Article", "Catégorie", "Métal", "Poids (g)", "Qté", "P.Vente", "Statut", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents) # ID small
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents) # Qty small
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        
        # --- ربط شريط التمرير بآلية Lazy Loading ---
        self.table.verticalScrollBar().valueChanged.connect(self.check_scroll_position)
        
        table_layout.addWidget(self.table)

        # شريط الحالة السفلي (يعرض العدد الإجمالي)
        self.lbl_status = QLabel("Chargement...")
        self.lbl_status.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        table_layout.addWidget(self.lbl_status)

        # =========================================================
        # 2. القسم الأيسر: النموذج
        # =========================================================
        form_wrapper = QGroupBox("Détails de l'Article")
        form_wrapper.setFixedWidth(380)
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        form.setVerticalSpacing(10)
        
        barcode_layout = QHBoxLayout()
        self.inp_barcode = QLineEdit()
        self.inp_barcode.setPlaceholderText("Scan ou Génération Auto")
        self.btn_gen_barcode = QPushButton()
        self.btn_gen_barcode.setIcon(qta.icon("fa5s.magic", color="#d4af37"))
        self.btn_gen_barcode.setFixedWidth(40)
        self.btn_gen_barcode.clicked.connect(self.generate_barcode)
        barcode_layout.addWidget(self.inp_barcode)
        barcode_layout.addWidget(self.btn_gen_barcode)
        
        self.inp_name = QLineEdit()
        self.combo_category = QComboBox()
        self.combo_metal = QComboBox()
        self.combo_location = QComboBox()
        self.combo_supplier = QComboBox()

        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 10000); self.spin_weight.setDecimals(3); self.spin_weight.setSuffix(" g")
        
        self.spin_qty = QSpinBox()
        self.spin_qty.setRange(0, 10000); self.spin_qty.setValue(1); self.spin_qty.setSuffix(" pcs")
        
        self.spin_labor_cost = QDoubleSpinBox()
        self.spin_labor_cost.setRange(0, 1000000); self.spin_labor_cost.setSuffix(" DA")

        self.spin_total_cost = QDoubleSpinBox()
        self.spin_total_cost.setRange(0, 100000000); self.spin_total_cost.setSuffix(" DA")
        
        self.spin_selling_price = QDoubleSpinBox()
        self.spin_selling_price.setRange(0, 100000000); self.spin_selling_price.setSuffix(" DA")

        form.addRow("Code-barres:", barcode_layout)
        form.addRow("Désignation:", self.inp_name)
        form.addRow("Catégorie:", self.combo_category)
        form.addRow("Métal:", self.combo_metal)
        form.addRow("Poids (g):", self.spin_weight)
        form.addRow("Quantité:", self.spin_qty)
        form.addRow("Coût Façon:", self.spin_labor_cost)
        form.addRow("Prix Vente:", self.spin_selling_price)
        form.addRow("Emplacement:", self.combo_location)
        form.addRow("Fournisseur:", self.combo_supplier)

        form_layout.addLayout(form)
        
        btn_box = QHBoxLayout()
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 8px;")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_item)
        
        self.btn_clear = QPushButton("Nouveau")
        self.btn_clear.setIcon(qta.icon("fa5s.plus", color="#2c3e50"))
        self.btn_clear.clicked.connect(self.clear_form)
        
        btn_box.addWidget(self.btn_save)
        btn_box.addWidget(self.btn_clear)
        form_layout.addLayout(btn_box)
        
        self.btn_history = QPushButton("Voir Historique")
        self.btn_history.setIcon(qta.icon("fa5s.history", color="#34495e"))
        self.btn_history.clicked.connect(self.show_product_history)
        self.btn_history.setEnabled(False)
        form_layout.addWidget(self.btn_history)
        
        self.btn_delete = QPushButton("Supprimer")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
        self.btn_delete.setStyleSheet("color: #c0392b; border: 1px solid #c0392b; padding: 5px;")
        self.btn_delete.clicked.connect(self.delete_item)
        form_layout.addWidget(self.btn_delete)

        form_layout.addStretch()

        layout.addWidget(table_container, 1)
        layout.addWidget(form_wrapper)

        self.load_combos()
        self.reset_and_load() # التحميل الأولي

    # =========================================================================
    # منطق Lazy Loading (القلب النابض)
    # =========================================================================


    def open_price_update_dialog(self):
        """فتح نافذة تحديث أسعار الذهب الجماعية"""
        dlg = PriceUpdateDialog(self.manager, self)
        if dlg.exec():
            # إعادة تحميل الجدول لرؤية الأسعار الجديدة
            self.reset_and_load()
    
    def reset_and_load(self):
        """إعادة تعيين الجدول والبدء من الصفر (عند البحث أو الفلتر)"""
        self.table.setRowCount(0) # مسح الجدول
        self.offset = 0           # تصفير العداد
        self.all_loaded = False   # السماح بالتحميل
        self.load_batch()         # تحميل الدفعة الأولى

    def check_scroll_position(self, value):
        """فحص هل وصل السكرول للنهاية؟"""
        if self.is_loading or self.all_loaded:
            return
            
        # إذا وصل المستخدم إلى 90% من الأسفل، نحمل المزيد
        max_val = self.table.verticalScrollBar().maximum()
        if max_val > 0 and value >= (max_val * 0.9):
            self.load_batch()

    def load_batch(self):
        """تحميل دفعة بيانات وإضافتها للجدول"""
        self.is_loading = True
        self.lbl_status.setText("Chargement en cours...")
        
        # إعداد الفلاتر
        search_txt = self.search_input.text().strip()
        show_zero = self.chk_show_zero.isChecked()
        cat_id = self.filter_category.currentData()

        try:
            # استدعاء الباك-إند
            items, total_count = self.manager.inventory.get_inventory_paginated(
                limit=self.limit,
                offset=self.offset,
                search_text=search_txt,
                show_zero_stock=show_zero,
                category_id=cat_id
            )
            
            if items:
                self.append_to_table(items)
                self.offset += len(items) # تحديث الأوفست
                
                # تحديث التسمية
                current_count = self.table.rowCount()
                self.lbl_status.setText(f"Affichage: {current_count} / {total_count} articles")
            else:
                self.all_loaded = True
                self.lbl_status.setText(f"Fin de la liste ({total_count} articles).")

        except Exception as e:
            print(f"Error loading batch: {e}")
            self.lbl_status.setText("Erreur de chargement.")
        
        self.is_loading = False

    def append_to_table(self, items):
        """إضافة أسطر جديدة للجدول مع حماية ضد القيم الفارغة"""
        start_row = self.table.rowCount()
        self.table.setRowCount(start_row + len(items))
        
        for i, item in enumerate(items):
            row = start_row + i
            
            # ID
            self.table.setItem(row, 0, QTableWidgetItem(str(item.get('id'))))
            # Code-barres (مع حماية None)
            self.table.setItem(row, 1, QTableWidgetItem(str(item.get('barcode') or "-")))
            # Name
            self.table.setItem(row, 2, QTableWidgetItem(str(item.get('name') or "")))
            # Category
            self.table.setItem(row, 3, QTableWidgetItem(str(item.get('category_name') or "-")))
            # Metal
            self.table.setItem(row, 4, QTableWidgetItem(str(item.get('metal_type_name') or "-")))
            
            # --- تصحيح الخطأ هنا (Weight) ---
            # نستخدم (or 0) لضمان وجود رقم دائماً
            weight_val = float(item.get('weight') or 0)
            w_item = QTableWidgetItem(f"{weight_val:.2f}")
            w_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 5, w_item)
            
            # Quantity
            qty = int(item.get('quantity') or 0)
            q_item = QTableWidgetItem(str(qty))
            q_item.setTextAlignment(Qt.AlignCenter)
            if qty <= 0:
                q_item.setBackground(QColor("#ffebee"))
                q_item.setForeground(QColor("#c0392b"))
            self.table.setItem(row, 6, q_item)
            
            # --- تصحيح الخطأ هنا (Selling Price) ---
            price_val = float(item.get('selling_price') or 0)
            p_item = QTableWidgetItem(f"{price_val:,.2f}")
            p_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 7, p_item)
            
            # Statut
            status = str(item.get('status') or 'Available')
            status_item = QTableWidgetItem(status)
            if status == 'Available' and qty > 0:
                status_item.setForeground(QColor("green"))
            else:
                status_item.setForeground(QColor("red"))
            self.table.setItem(row, 8, status_item)

            # Actions
            btn_print = QPushButton()
            btn_print.setIcon(qta.icon("fa5s.print", color="#34495e"))
            btn_print.setToolTip("Imprimer")
            btn_print.clicked.connect(self.print_barcode_action)
            self.table.setCellWidget(row, 9, btn_print)

            # تخزين البيانات الأصلية
            self.table.item(row, 2).setData(Qt.UserRole, item)
    # =========================================================================
    # بقية الدوال (CRUD, Forms) - كما هي
    # =========================================================================
    
    def load_combos(self):
        self.combo_category.clear()
        self.filter_category.clear()
        self.filter_category.addItem("Toutes Catégories", None)
        cats = self.manager.categories.get_all_categories()
        for c in cats:
            self.combo_category.addItem(c['name'], c['id'])
            self.filter_category.addItem(c['name'], c['id'])
        self.combo_metal.clear()
        metals = self.manager.metal_types.get_all_metal_types()
        for m in metals:
            self.combo_metal.addItem(f"{m['name']} ({m['purity_value']})", m['id'])
        self.combo_location.clear()
        locs = self.manager.storage_locations.get_all_locations()
        for l in locs:
            self.combo_location.addItem(l['name'], l['id'])
        self.combo_supplier.clear()
        sups = self.manager.suppliers.get_all_suppliers()
        for s in sups:
            self.combo_supplier.addItem(s['name'], s['id'])

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: 
            return
            
        item = self.table.item(row, 2)
        if not item: 
            return
            
        data = item.data(Qt.UserRole)
        
        if data:
            # معرف العنصر الحالي
            self.current_edit_id = data.get('id')
            
            # النصوص: نستخدم str() و or '' لضمان عدم وضع None في الحقل
            self.inp_barcode.setText(str(data.get('barcode') or ''))
            self.inp_name.setText(str(data.get('name') or ''))
            
            # القوائم المنسدلة (Combobox)
            self.set_combo_index(self.combo_category, data.get('category_id'))
            self.set_combo_index(self.combo_metal, data.get('metal_type_id'))
            self.set_combo_index(self.combo_location, data.get('location_id'))
            self.set_combo_index(self.combo_supplier, data.get('supplier_id'))
            
            # الحقول الرقمية: التحويل الآمن لتجنب خطأ float() argument must be a string or a real number, not 'NoneType'
            self.spin_weight.setValue(float(data.get('weight') or 0))
            self.spin_qty.setValue(int(data.get('quantity') or 1))
            self.spin_labor_cost.setValue(float(data.get('labor_cost_per_gram') or 0))
            self.spin_total_cost.setValue(float(data.get('total_cost') or 0))
            self.spin_selling_price.setValue(float(data.get('selling_price') or 0))
            
            # تحديث واجهة الأزرار
            self.btn_save.setText("Modifier")
            self.btn_history.setEnabled(True)

    def set_combo_index(self, combo, value):
        if value is None: return
        idx = combo.findData(value)
        if idx >= 0: combo.setCurrentIndex(idx)

    def save_item(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
            return
            
        data = {
            "barcode": self.inp_barcode.text().strip() or None,
            "name": name,
            "category_id": self.combo_category.currentData(),
            "metal_type_id": self.combo_metal.currentData(),
            "location_id": self.combo_location.currentData(),
            "supplier_id": self.combo_supplier.currentData(),
            "weight": self.spin_weight.value(),
            "quantity": self.spin_qty.value(),
            "labor_cost": self.spin_labor_cost.value(),
            "total_cost": self.spin_total_cost.value(),
            "selling_price": self.spin_selling_price.value()
        }
        
        if self.current_edit_id:
            if self.manager.inventory.update_item(self.current_edit_id, **data):
                QMessageBox.information(self, "Succès", "Article mis à jour.")
                # نحدث السطر المحدد فقط أو نعيد التحميل
                self.reset_and_load()
                self.clear_form()
        else:
            if self.manager.inventory.add_item(**data):
                QMessageBox.information(self, "Succès", "Article ajouté.")
                self.reset_and_load()
                self.clear_form()

    def delete_item(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(self, "Confirmation", "Supprimer cet article ?", QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.inventory.delete_item(self.current_edit_id):
                self.reset_and_load()
                self.clear_form()

    def clear_form(self):
        self.current_edit_id = None
        self.inp_barcode.clear()
        self.inp_name.clear()
        self.spin_weight.setValue(0)
        self.spin_qty.setValue(1)
        self.spin_labor_cost.setValue(0)
        self.spin_total_cost.setValue(0)
        self.spin_selling_price.setValue(0)
        self.btn_save.setText("Enregistrer")
        self.btn_history.setEnabled(False)

    def generate_barcode(self):
        prefix = "21"
        now = datetime.datetime.now()
        seed = f"{now.strftime('%y%j%H%M%S')}{random.randint(10, 99)}" 
        rand_part = seed[-10:]
        code_12 = prefix + rand_part
        sum_odd = sum(int(code_12[i]) for i in range(len(code_12)) if i % 2 == 0)
        sum_even = sum(int(code_12[i]) for i in range(len(code_12)) if i % 2 != 0)
        total = sum_odd + (sum_even * 3)
        check_digit = (10 - (total % 10)) % 10
        self.inp_barcode.setText(f"{code_12}{check_digit}")

    def show_product_history(self):
        if not self.current_edit_id:
            row = self.table.currentRow()
            if row >= 0:
                item_data = self.table.item(row, 2).data(Qt.UserRole)
                if item_data: self.current_edit_id = item_data['id']

        if self.current_edit_id:
            self.request_history.emit(str(self.current_edit_id))
        else:
            QMessageBox.warning(self, "Sélection", "Veuillez sélectionner un article.")

    def print_barcode_action(self):
        row = self.table.currentRow()
        if row < 0: return
        name = self.table.item(row, 2).text()
        barcode = self.table.item(row, 1).text()
        QMessageBox.information(self, "Impression", f"Impression étiquette pour:\n{name}\n[{barcode}]")

    def refresh_data(self):
        """تحديث بيانات المخزون والقوائم المنسدلة"""
        self.load_combos()
        self.reset_and_load()