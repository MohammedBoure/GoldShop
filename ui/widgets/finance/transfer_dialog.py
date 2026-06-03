# ui/widgets/finance/transfer_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, 
    QDoubleSpinBox, QPushButton, QMessageBox, QFrame, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QApplication 
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.finance.finance_touch_helpers import (
    build_transfer_summary,
    confirm_finance_summary,
    make_finance_numpad_button,
)

# =========================================================
# 🟢 نافذة منبثقة جديدة لاختيار القطع الفيزيائية قبل تحويلها (محسنة لشاشات اللمس)
# =========================================================
class MetalSelectionDialog(QDialog):
    def __init__(self, manager, loc_id, curr_id, curr_code, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.loc_id = loc_id
        self.curr_id = curr_id
        self.curr_code = curr_code
        self.setWindowTitle(f"Sélectionner les pièces - {self.curr_code}")
        
        # تكبير النافذة لتناسب شاشات اللمس
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(900, int(screen.width() * 0.85)), min(600, int(screen.height() * 0.75)))
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        
        self.selected_ids = []
        self.total_weight = 0.0
        
        self.init_ui()
        self.load_data()
        
    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        lbl = QLabel("👆 Cochez les pièces que vous souhaitez transférer (Touchez la ligne pour sélectionner) :")
        lbl.setStyleSheet("font-weight: bold; font-size: 18px; color: #2c3e50; margin-bottom: 5px;")
        layout.addWidget(lbl)
        
        self.table = QTableWidget()
        # إضافة العيار والملاحظة (8 أعمدة بدلاً من 6)
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels(["✔", "Date", "Brut", "Perte", "Net", "Titre", "État", "Note"])
        
        # ضبط المسافات للأعمدة
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch) # تكبير عمود الصافي
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch) # تكبير عمود الملاحظة
        
        # 🟢 تحسينات شاشة اللمس
        self.table.verticalHeader().setDefaultSectionSize(60) # تكبير ارتفاع الصف (ممتاز للأصابع)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers) # منع التعديل
        self.table.setSelectionMode(QAbstractItemView.NoSelection) # منع التحديد الأزرق المزعج
        self.table.setAlternatingRowColors(True)
        
        # ستايل الجدول لتكبير الخطوط وصندوق الاختيار
        self.table.setStyleSheet("""
            QTableWidget { 
                font-size: 16px; 
                border: 1px solid #dcdde1; 
                border-radius: 8px; 
                background-color: white;
            }
            QTableWidget::item {
                padding: 5px;
            }
            /* تكبير الـ Checkbox ليتناسب مع اللمس */
            QTableWidget::indicator {
                width: 30px; 
                height: 30px;
            }
            QHeaderView::section { 
                background-color: #ecf0f1; 
                font-weight: bold; 
                font-size: 15px;
                padding: 10px; 
                border-bottom: 2px solid #bdc3c7;
            }
        """)
        
        # ربط النقر على أي مكان في الصف لتغيير حالة المربع
        self.table.cellClicked.connect(self.toggle_row_selection)
        
        layout.addWidget(self.table)
        
        # 🟢 تكبير الأزرار السفلية
        btn_box = QHBoxLayout()
        btn_box.setSpacing(15)
        
        btn_cancel = QPushButton(" ✖ Annuler")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFixedHeight(55) # زر كبير
        btn_cancel.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_confirm = QPushButton(" ✔ Confirmer la sélection")
        btn_confirm.setCursor(Qt.PointingHandCursor)
        btn_confirm.setFixedHeight(55) # زر كبير
        btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_confirm.clicked.connect(self.accept_selection)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_confirm)
        layout.addLayout(btn_box)

    def toggle_row_selection(self, row, column):
        """تسمح بتحديد الـ Checkbox عند لمس أي مكان في الصف"""
        if column != 0: # إذا لم يتم النقر مباشرة على المربع
            item = self.table.item(row, 0)
            if item.checkState() == Qt.Checked:
                item.setCheckState(Qt.Unchecked)
            else:
                item.setCheckState(Qt.Checked)
        
    def load_data(self):
        items = self.manager.treasury_metals.get_available_metals(self.loc_id, self.curr_id)
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            # 0. Checkbox
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Unchecked)
            chk.setData(Qt.UserRole, item['id'])
            chk.setData(Qt.UserRole + 1, float(item['net_weight']))
            self.table.setItem(row, 0, chk)
            
            # 1. Date
            date_item = QTableWidgetItem(str(item.get('added_at', ''))[:10])
            date_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, date_item)
            
            # 2. Brut
            brut_item = QTableWidgetItem(f"{item.get('gross_weight', 0):.2f} g")
            brut_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 2, brut_item)
            
            # 3. Perte
            perte_item = QTableWidgetItem(f"{item.get('loss_weight', 0):.2f} g")
            perte_item.setTextAlignment(Qt.AlignCenter)
            perte_item.setForeground(QColor('#c0392b'))
            self.table.setItem(row, 3, perte_item)
            
            # 4. Net
            net_item = QTableWidgetItem(f"{item.get('net_weight', 0):.3f} g")
            net_item.setTextAlignment(Qt.AlignCenter)
            net_item.setForeground(QColor('#8e44ad'))
            net_item.setFont(QFont("Segoe UI", 12, QFont.Bold))
            self.table.setItem(row, 4, net_item)
            
            # 🟢 5. Titre (العيار)
            purity = item.get('purity', 0)
            titre_item = QTableWidgetItem(f"{purity:.1f} ‰")
            titre_item.setTextAlignment(Qt.AlignCenter)
            titre_item.setFont(QFont("Segoe UI", 11, QFont.Bold))
            titre_item.setForeground(QColor('#2980b9'))
            self.table.setItem(row, 5, titre_item)
            
            # 6. État
            is_assayed = item.get('is_assayed', False)
            etat = "Confirmé" if is_assayed else "Estimé"
            etat_item = QTableWidgetItem(etat)
            etat_item.setTextAlignment(Qt.AlignCenter)
            etat_item.setForeground(QColor('#27ae60') if is_assayed else QColor('#f39c12'))
            self.table.setItem(row, 6, etat_item)
            
            note_val = item.get('description', '')
            note_item = QTableWidgetItem(str(note_val))
            note_item.setToolTip(str(note_val))
            self.table.setItem(row, 7, note_item)
            
    def accept_selection(self):
        self.selected_ids = []
        self.total_weight = 0.0
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item.checkState() == Qt.Checked:
                self.selected_ids.append(item.data(Qt.UserRole))
                self.total_weight += item.data(Qt.UserRole + 1)
        
        if not self.selected_ids:
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins une pièce.")
            return
        self.accept()
# =========================================================
# 🟢 النافذة الرئيسية للتحويل
# =========================================================
class TransferDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Transfert de Fonds (Multi-Devises)")
        self.vkb = None 
        self.transfers_queue = [] 
        
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(850, int(screen.width() * 0.95))
        h = min(600, int(screen.height() * 0.60)) 
        self.resize(w, h)
        
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        
        self.init_ui()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        self.move(x, 0)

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
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        lbl_title = QLabel("Transfert de Fonds")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2980b9; margin-bottom: 5px;")
        lbl_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_title)

        top_frame = QFrame()
        top_frame.setStyleSheet("background-color: white; border: 1px solid #dcdde1; border-radius: 8px;")
        top_layout = QVBoxLayout(top_frame)
        
        hbox_locs = QHBoxLayout()
        
        vbox_src = QVBoxLayout()
        lbl_src = QLabel("De (Source):")
        lbl_src.setStyleSheet("font-weight: bold; font-size: 14px; color: #2c3e50;")
        vbox_src.addWidget(lbl_src)
        self.combo_from = QComboBox()
        self.combo_from.setFixedHeight(45)
        self.combo_from.setStyleSheet("font-size: 15px; padding: 5px; border: 1px solid #bdc3c7; border-radius: 4px;")
        apply_touch_input_defaults(self.combo_from)
        vbox_src.addWidget(self.combo_from)
        hbox_locs.addLayout(vbox_src)

        arrow = QLabel("➜")
        arrow.setStyleSheet("font-size: 26px; color: #3498db; font-weight: bold; margin: 10px; border: none;")
        arrow.setAlignment(Qt.AlignCenter)
        hbox_locs.addWidget(arrow)

        vbox_dst = QVBoxLayout()
        lbl_dst = QLabel("Vers (Destination):")
        lbl_dst.setStyleSheet("font-weight: bold; font-size: 14px; color: #2c3e50;")
        vbox_dst.addWidget(lbl_dst)
        self.combo_to = QComboBox()
        self.combo_to.setFixedHeight(45)
        self.combo_to.setStyleSheet("font-size: 15px; padding: 5px; border: 1px solid #bdc3c7; border-radius: 4px;")
        apply_touch_input_defaults(self.combo_to)
        vbox_dst.addWidget(self.combo_to)
        hbox_locs.addLayout(vbox_dst)
        
        top_layout.addLayout(hbox_locs)
        layout.addWidget(top_frame)

        add_frame = QFrame()
        add_layout = QHBoxLayout(add_frame)
        add_layout.setContentsMargins(0, 0, 0, 0)
        add_layout.setSpacing(10)
        
        self.combo_curr = QComboBox()
        self.combo_curr.setFixedWidth(120)
        self.combo_curr.setFixedHeight(45)
        self.combo_curr.setStyleSheet("font-size: 15px; padding: 5px; border: 1px solid #bdc3c7; border-radius: 4px; background-color: white;")
        self.combo_curr.currentIndexChanged.connect(self.on_curr_changed)
        apply_touch_input_defaults(self.combo_curr)
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 999999999)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin_amount.setFixedHeight(45)
        self.spin_amount.setStyleSheet("""
            QDoubleSpinBox {
                font-size: 16px; font-weight: bold; padding: 5px; color: #2c3e50;
                background-color: white; border: 2px solid #bdc3c7; border-radius: 6px;
            }
            QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: #f1f8ff; }
        """)
        apply_touch_input_defaults(self.spin_amount)
        self.btn_amount_numpad = make_finance_numpad_button(self, self.spin_amount, "Montant transfert")
        
        self.btn_add = QPushButton(" Ajouter")
        self.btn_add.setIcon(qta.icon("fa5s.plus", color="white"))
        self.btn_add.setFixedHeight(45)
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setStyleSheet("""
            QPushButton { background-color: #27ae60; color: white; padding: 8px; font-weight: bold; font-size: 14px; border-radius: 5px; }
            QPushButton:hover { background-color: #219150; }
        """)
        self.btn_add.clicked.connect(self.add_to_queue)
        apply_touch_button_defaults(self.btn_add, primary=True)

        # 🟢 زر إضافي يظهر فقط للمعادن
        self.btn_select_metals = QPushButton(" Sélect. Pièces")
        self.btn_select_metals.setIcon(qta.icon("fa5s.tasks", color="white"))
        self.btn_select_metals.setFixedHeight(45)
        self.btn_select_metals.setCursor(Qt.PointingHandCursor)
        self.btn_select_metals.setStyleSheet("""
            QPushButton { background-color: #d35400; color: white; padding: 8px; font-weight: bold; font-size: 14px; border-radius: 5px; }
            QPushButton:hover { background-color: #e67e22; }
        """)
        self.btn_select_metals.clicked.connect(self.open_metal_selection)
        self.btn_select_metals.setVisible(False)
        apply_touch_button_defaults(self.btn_select_metals)

        btn_add_all = QPushButton(" Vider la Source")
        btn_add_all.setIcon(qta.icon("fa5s.angle-double-down", color="white"))
        btn_add_all.setFixedHeight(45)
        btn_add_all.setCursor(Qt.PointingHandCursor)
        btn_add_all.setToolTip("Ajoute tous les soldes disponibles de la source vers la liste de transfert")
        btn_add_all.setStyleSheet("""
            QPushButton { background-color: #8e44ad; color: white; padding: 8px; font-weight: bold; font-size: 14px; border-radius: 5px; }
            QPushButton:hover { background-color: #732d91; }
        """)
        btn_add_all.clicked.connect(self.add_all_balances_to_queue)
        apply_touch_button_defaults(btn_add_all)
        
        add_layout.addWidget(self.spin_amount, stretch=2)
        add_layout.addWidget(self.btn_amount_numpad)
        add_layout.addWidget(self.btn_select_metals, stretch=2)
        add_layout.addWidget(self.combo_curr, stretch=1)
        add_layout.addWidget(self.btn_add, stretch=1)
        add_layout.addWidget(btn_add_all, stretch=1)
        
        lbl_montants = QLabel("Montants / Pièces à transférer:")
        lbl_montants.setStyleSheet("font-weight: bold; font-size: 14px; color: #2c3e50;")
        layout.addWidget(lbl_montants)
        layout.addWidget(add_frame)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Montant / Poids", "Devise", "Action"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(55)
        self.table.verticalHeader().setVisible(False)
        apply_touch_table_defaults(self.table)
        self.table.setStyleSheet("""
            QTableWidget { border: 1px solid #dcdde1; font-size: 15px; background-color: white; border-radius: 5px; }
            QHeaderView::section { background-color: #ecf0f1; font-weight: bold; padding: 8px; border-bottom: 2px solid #2980b9; color: #2c3e50; }
        """)
        layout.addWidget(self.table)

        lbl_note = QLabel("Note (Optionnel):")
        lbl_note.setStyleSheet("font-weight: bold; font-size: 14px; color: #2c3e50;")
        layout.addWidget(lbl_note)
        
        self.inp_note = QLineEdit()
        self.inp_note.setFixedHeight(45)
        self.inp_note.setPlaceholderText("Ex: Versement fin de journée...")
        self.inp_note.setStyleSheet("border: 1px solid #bdc3c7; border-radius: 4px; padding: 5px; font-size: 15px; background-color: white;")
        apply_touch_input_defaults(self.inp_note)
        layout.addWidget(self.inp_note)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        
        self.btn_cancel = QPushButton("Annuler")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(45)
        self.btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_cancel.clicked.connect(self.reject)
        apply_touch_button_defaults(self.btn_cancel)
        
        self.btn_kb = QPushButton("⌨️ Clavier")
        self.btn_kb.setCursor(Qt.PointingHandCursor)
        self.btn_kb.setFixedHeight(45)
        self.btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_kb.clicked.connect(self.show_virtual_keyboard)
        apply_touch_button_defaults(self.btn_kb)
        
        self.btn_transfer = QPushButton(" Exécuter le Transfert")
        self.btn_transfer.setIcon(qta.icon("fa5s.check-double", color="white"))
        self.btn_transfer.setFixedHeight(45)
        self.btn_transfer.setCursor(Qt.PointingHandCursor)
        self.btn_transfer.setStyleSheet("""
            QPushButton { background-color: #2980b9; color: white; font-weight: bold; font-size: 15px; border-radius: 5px; padding: 10px; }
            QPushButton:hover { background-color: #3498db; }
        """)
        self.btn_transfer.clicked.connect(self.do_batch_transfer)
        apply_touch_button_defaults(self.btn_transfer, primary=True)
        
        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_kb)
        btn_box.addWidget(self.btn_transfer, stretch=1)
        layout.addLayout(btn_box)

        self.load_data()

    def load_data(self):
        self.combo_from.clear()
        self.combo_to.clear()
        
        locations = self.manager.treasury.get_all_locations(only_active=True)
        first_caisse_idx, first_coffre_idx = -1, -1
        
        for i, loc in enumerate(locations):
            icon = "🔒" if loc['type'] == 'SAFE' else "🖥️"
            self.combo_from.addItem(f"{icon} {loc['name']}", loc['id'])
            self.combo_to.addItem(f"{icon} {loc['name']}", loc['id'])
            
            if loc['type'] != 'SAFE' and first_caisse_idx == -1: first_caisse_idx = i
            if loc['type'] == 'SAFE' and first_coffre_idx == -1: first_coffre_idx = i
                
        if first_caisse_idx != -1: self.combo_from.setCurrentIndex(first_caisse_idx)
        if first_coffre_idx != -1: self.combo_to.setCurrentIndex(first_coffre_idx)

        self.combo_curr.clear()
        currencies = self.manager.currencies.get_all_currencies()
        for curr in currencies:
            self.combo_curr.addItem(f"{curr['code']}", curr['id'])
            
        self.on_curr_changed()

    def on_curr_changed(self):
        curr_text = self.combo_curr.currentText()
        if not curr_text: return
        
        is_metal = self._is_metal_currency(curr_text)
        self.spin_amount.setDecimals(3 if is_metal else 2)
        self.spin_amount.setSuffix(" g" if is_metal else "")
        self.spin_amount.setVisible(True)
        self.btn_amount_numpad.setVisible(True)
        self.btn_add.setVisible(True)
        self.btn_select_metals.setVisible(is_metal)

    def _currency_code(self, curr_text=None):
        text = self.combo_curr.currentText() if curr_text is None else curr_text
        return str(text or "").split('-')[0].strip()

    def _is_metal_currency(self, curr_text=None):
        return self._currency_code(curr_text) in ['OR', 'ARG', 'OC']

    def _queued_metal_ids(self):
        queued = set()
        for item in self.transfers_queue:
            queued.update(item.get('metal_ids') or [])
        return queued

    def open_metal_selection(self):
        loc_id = self.combo_from.currentData()
        curr_id = self.combo_curr.currentData()
        curr_text = self.combo_curr.currentText()
                
        dlg = MetalSelectionDialog(self.manager, loc_id, curr_id, curr_text, self)
        if dlg.exec():
            ids = dlg.selected_ids
            duplicates = self._queued_metal_ids().intersection(ids)
            if duplicates:
                QMessageBox.warning(self, "Attention", "Une ou plusieurs pièces sélectionnées sont déjà dans la liste.")
                return
            weight = dlg.total_weight
            self._add_item_to_table(weight, curr_id, curr_text, metal_ids=ids)

    def add_to_queue(self):
        amount = self.spin_amount.value()
        curr_id = self.combo_curr.currentData()
        curr_text = self.combo_curr.currentText()
        is_metal = self._is_metal_currency(curr_text)
        
        if amount <= 0: return

        if not is_metal:
            for item in self.transfers_queue:
                if item['currency_id'] != curr_id:
                    continue
                self.close_keyboard()
                QMessageBox.warning(self, "Attention", f"La devise {curr_text} est déjà dans la liste.")
                return

        self._add_item_to_table(amount, curr_id, curr_text)
        self.spin_amount.setValue(0)
        self.spin_amount.setFocus()

    def add_all_balances_to_queue(self):
        src_id = self.combo_from.currentData()
        if not src_id: return

        try:
            locs_data = self.manager.treasury.get_all_balances()
            src_data = next((l for l in locs_data if l['id'] == src_id), None)

            if not src_data or not src_data.get('balances'):
                self.close_keyboard()
                QMessageBox.information(self, "Info", "La source est vide (Aucun solde disponible).")
                return

            curr_map = {self.combo_curr.itemText(i): self.combo_curr.itemData(i) for i in range(self.combo_curr.count())}

            added_something = False
            balances_data = src_data['balances']
            
            items_list = balances_data if isinstance(balances_data, list) else [{'code': k, 'amount': v} for k, v in balances_data.items()]
                
            for item in items_list:
                code = item.get('code')
                amount = float(item.get('amount', 0))
                
                if amount > 0 and code in curr_map:
                    curr_id = curr_map[code]
                    if not any(q['currency_id'] == curr_id for q in self.transfers_queue):
                        is_metal = self._is_metal_currency(code)
                        if is_metal:
                            # 🟢 جلب القطع الفيزيائية بشكل كامل للتحويل الشامل
                            metal_items = self.manager.treasury_metals.get_available_metals(src_id, curr_id)
                            if metal_items:
                                ids = [i['id'] for i in metal_items]
                                weight = sum(float(i['net_weight']) for i in metal_items)
                                self._add_item_to_table(weight, curr_id, code, metal_ids=ids)
                                added_something = True
                            else:
                                self._add_item_to_table(amount, curr_id, code)
                                added_something = True
                        else:
                            self._add_item_to_table(amount, curr_id, code)
                            added_something = True

            if not added_something:
                 self.close_keyboard()
                 QMessageBox.information(self, "Info", "Tous les soldes disponibles sont déjà dans la liste, ou le solde est à 0.")

        except Exception as e:
            self.close_keyboard()
            QMessageBox.warning(self, "Erreur", f"Impossible de récupérer les soldes: {e}")
            
    def _add_item_to_table(self, amount, curr_id, curr_text, metal_ids=None):
        metal_ids = metal_ids or []
        is_metal = self._is_metal_currency(curr_text)
        movement_kind = 'PIECES' if metal_ids else ('DIRECT_METAL' if is_metal else 'AMOUNT')
        self.transfers_queue.append({
            'amount': amount,
            'currency_id': curr_id,
            'currency_code': curr_text,
            'metal_ids': metal_ids, # 🟢 حفظ معرفات القطع
            'movement_kind': movement_kind
        })
        
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        decimals = 3 if is_metal else 2
        item_amount = QTableWidgetItem(f"{amount:,.{decimals}f}")
        item_amount.setTextAlignment(Qt.AlignCenter)
        font = QFont(); font.setBold(True); item_amount.setFont(font)
        self.table.setItem(row, 0, item_amount)
        
        if is_metal:
            suffix = f" ({len(metal_ids)} pièce(s))" if metal_ids else " (direct)"
            curr_display = f"{curr_text}{suffix}"
        else:
            curr_display = curr_text
        item_curr = QTableWidgetItem(curr_display)
        item_curr.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(row, 1, item_curr)
        
        btn_del = QPushButton()
        btn_del.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
        btn_del.setFlat(True)
        btn_del.setCursor(Qt.PointingHandCursor)
        btn_del.setIconSize(QSize(24, 24))
        btn_del.setFixedSize(48, 48)
        apply_touch_button_defaults(btn_del, danger=True)
        btn_del.clicked.connect(lambda _, r=row: self.remove_from_queue(r))
        self.table.setCellWidget(row, 2, btn_del)

    def remove_from_queue(self, row):
        if 0 <= row < len(self.transfers_queue):
            del self.transfers_queue[row]
            self.table.removeRow(row)
            for i in range(self.table.rowCount()):
                btn = self.table.cellWidget(i, 2)
                if btn:
                    try: btn.clicked.disconnect() 
                    except: pass
                    btn.clicked.connect(lambda _, r=i: self.remove_from_queue(r))

    def do_batch_transfer(self):
        self.close_keyboard() 
        if not self.transfers_queue:
            QMessageBox.warning(self, "Erreur", "La liste de transfert est vide.")
            return

        src_id = self.combo_from.currentData()
        dst_id = self.combo_to.currentData()
        note = self.inp_note.text().strip()

        if src_id == dst_id:
            QMessageBox.warning(self, "Erreur", "La source et la destination sont identiques.")
            return

        final_list = []
        for item in self.transfers_queue:
            final_list.append({
                'from_id': src_id,
                'to_id': dst_id,
                'currency_id': item['currency_id'],
                'amount': item['amount'],
                'currency_code': item.get('currency_code'),
                'movement_kind': item.get('movement_kind'),
                'metal_ids': item.get('metal_ids', []) # 🟢 تمرير معرفات القطع
            })

        if not confirm_finance_summary(
            self,
            "Confirmer le transfert",
            build_transfer_summary(self),
        ):
            return

        success, msg = self.manager.treasury.process_batch_transfer(final_list, 1, note)
        if success:
            self.accept()
        else:
            QMessageBox.critical(self, "Erreur", msg)
