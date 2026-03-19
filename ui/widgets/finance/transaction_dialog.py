# ui/widgets/finance/transaction_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QFormLayout, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame,
    QTextEdit, QCheckBox, QApplication, QAbstractSpinBox, QLayout, QWidget
)
from PySide6.QtCore import Qt
import qtawesome as qta

# Virtual keyboard and numpad imports
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad 

from ui.widgets.finance.transfer_dialog import MetalSelectionDialog

class TransactionDialog(QDialog):
    def __init__(self, manager, t_type='IN', default_loc_id=None, default_curr_id=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.t_type = t_type
        self.vkb = None
        
        # 🟢 متغيرات لحفظ القطع المحددة ووزنها الإجمالي عند عملية السحب (OUT)
        self.selected_metal_ids = []
        self.selected_metal_weight = 0.0
        
        self._load_defaults()
        
        title = "📥 Encaissement (Entrée)" if t_type == 'IN' else "📤 Décaissement (Sortie)"
        self.setWindowTitle(title)
        
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(600, int(screen.width() * 0.90))
        self.setFixedWidth(w)
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        
        self.default_loc_id = default_loc_id
        self.default_curr_id = default_curr_id
        self.init_ui()

    def _load_defaults(self):
        self.default_gold_purity = 730.0
        self.default_silver_purity = 925.0
        try:
            import json, os
            if os.path.exists("config.json"):
                with open("config.json", "r", encoding="utf-8") as f:
                    config = json.load(f)
                    if config.get("default_gold_purity"):
                        self.default_gold_purity = float(config["default_gold_purity"])
                    if config.get("default_silver_purity"):
                        self.default_silver_purity = float(config["default_silver_purity"])
        except Exception as e:
            print(f"Erreur de configuration: {e}")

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
            
    def open_numpad(self, target_widget, title="Saisie"):
        self.close_keyboard()
        pad = VirtualNumpad(title, mode="direct", target_widget=target_widget, parent=self)
        pad.exec()

    def create_numpad_row(self, widget, title):
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        lay.addWidget(widget)
        btn = QPushButton("🔢")
        btn.setFixedSize(50, 45)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-size: 20px;")
        btn.clicked.connect(lambda: self.open_numpad(widget, title))
        lay.addWidget(btn)
        return lay

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        form_frame = QFrame()
        form_frame.setStyleSheet("background-color: white; border: 1px solid #dcdde1; border-radius: 10px; padding: 10px;")
        self.form = QFormLayout(form_frame)
        self.form.setVerticalSpacing(15)
        
        input_style = "font-size: 16px; font-weight: bold; min-height: 45px; padding: 5px 10px; border: 2px solid #bdc3c7; border-radius: 6px; background-color: #fcfcfc;"
        focus_style = "QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus { border: 2px solid #3498db; background-color: white; }"
        lbl_style = "font-size: 15px; font-weight: bold; color: #2c3e50;"
        
        self.combo_loc = QComboBox(); self.combo_loc.setStyleSheet(input_style + focus_style)
        self._load_locations(self.default_loc_id)
        
        self.combo_currency = QComboBox(); self.combo_currency.setStyleSheet(input_style + focus_style)
        self._load_currencies(self.default_curr_id)
        
        self.chk_assayed = QCheckBox("☑️ Titre Confirmé (Assayed)")
        self.chk_assayed.setStyleSheet("font-weight: bold; color: #27ae60; font-size: 15px; padding: 5px;")
        self.chk_assayed.setChecked(True)
        self.chk_assayed.setVisible(False)

        self.amount_container = QWidget()
        amt_lay = QVBoxLayout(self.amount_container)
        amt_lay.setContentsMargins(0, 0, 0, 0)

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(3)
        self.spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
        
        color = '#27ae60' if self.t_type=='IN' else '#c0392b'
        self.spin_amount.setStyleSheet(input_style + focus_style + f"color: {color}; font-size: 22px;")
        amt_lay.addLayout(self.create_numpad_row(self.spin_amount, "Montant / Poids"))
        
        self.chk_casse = QCheckBox("Métal Cassé (Fonte Physique)")
        self.chk_casse.setStyleSheet("font-weight: bold; color: #d35400; padding: 10px 0; font-size: 16px;")
        self.chk_casse.toggled.connect(self.toggle_casse)
        
        self.casse_widget = QWidget()
        casse_layout = QFormLayout(self.casse_widget)
        casse_layout.setContentsMargins(10, 10, 10, 10)
        self.casse_widget.setStyleSheet("background-color: #fff3e0; border-radius: 8px; border: 1px dashed #e67e22;")
        
        self.spin_poids_brut = QDoubleSpinBox(); self.spin_poids_brut.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_poids_brut.setRange(0, 100000); self.spin_poids_brut.setDecimals(3); self.spin_poids_brut.setSuffix(" g")
        self.spin_poids_brut.setStyleSheet(input_style + "color: #34495e;")
        self.spin_poids_brut.valueChanged.connect(self.calculate_net_weight)

        self.spin_perte = QDoubleSpinBox(); self.spin_perte.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_perte.setRange(0, 10000); self.spin_perte.setDecimals(3); self.spin_perte.setSuffix(" g")
        self.spin_perte.setStyleSheet(input_style + "color: #c0392b;")
        self.spin_perte.valueChanged.connect(self.calculate_net_weight)

        self.spin_titre_out = QDoubleSpinBox(); self.spin_titre_out.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_titre_out.setRange(1, 1000); self.spin_titre_out.setDecimals(1); self.spin_titre_out.setSuffix(" ‰"); self.spin_titre_out.setValue(750.0) 
        self.spin_titre_out.setStyleSheet(input_style + "color: #27ae60;")
        self.spin_titre_out.valueChanged.connect(self.calculate_net_weight)

        casse_layout.addRow(QLabel("Poids Brut:"), self.create_numpad_row(self.spin_poids_brut, "Poids Brut"))
        casse_layout.addRow(QLabel("La Perte (Feu):"), self.create_numpad_row(self.spin_perte, "Perte"))
        casse_layout.addRow(QLabel("Titre Obtenu:"), self.create_numpad_row(self.spin_titre_out, "Titre Obtenu"))
        
        self.casse_widget.setVisible(False)
        self.chk_casse.setVisible(False)

        self.lbl_converted_info = QLabel("")
        self.lbl_converted_info.setStyleSheet("color: #8e44ad; font-weight: bold; font-size: 15px; background-color: #f4ecf7; padding: 10px; border-radius: 6px; border: 1px dashed #9b59b6;")
        self.lbl_converted_info.setAlignment(Qt.AlignCenter)
        self.lbl_converted_info.setVisible(False)

        self.txt_desc = QTextEdit()
        self.txt_desc.setPlaceholderText("Motif...")
        self.txt_desc.setMaximumHeight(80)
        self.txt_desc.setStyleSheet(input_style + focus_style)
        
        def add_row_styled(label_text, widget_or_layout):
            lbl = QLabel(label_text); lbl.setStyleSheet(lbl_style)
            if isinstance(widget_or_layout, QLayout):
                self.form.addRow(lbl, widget_or_layout)
            else:
                self.form.addRow(lbl, widget_or_layout)
            
        add_row_styled("Emplacement:", self.combo_loc)
        add_row_styled("Devise:", self.combo_currency)
        
        self.form.addRow(self.chk_assayed)
        self.form.addRow(self.chk_casse)
        self.form.addRow(self.casse_widget)
        
        self.lbl_amount = QLabel("Montant/Poids:")
        self.lbl_amount.setStyleSheet(lbl_style)
        self.form.addRow(self.lbl_amount, self.amount_container)
        
        # 🟢 الزر الجديد الذي يفتح نافذة اختيار القطع
        self.lbl_table = QLabel("Sélection (Pièces):")
        self.lbl_table.setStyleSheet(lbl_style)
        self.btn_select_metals = QPushButton(" Sélect. Pièces")
        self.btn_select_metals.setIcon(qta.icon("fa5s.tasks", color="white")) # تم تغيير الأيقونة لتفادي الخطأ
        self.btn_select_metals.setFixedHeight(45)
        self.btn_select_metals.setCursor(Qt.PointingHandCursor)
        self.btn_select_metals.setStyleSheet("""
            QPushButton { background-color: #d35400; color: white; padding: 8px; font-weight: bold; font-size: 15px; border-radius: 5px; }
            QPushButton:hover { background-color: #e67e22; }
        """)
        self.btn_select_metals.clicked.connect(self.open_metal_selection)
        
        # إخفاء التحديد مبدئياً
        self.btn_select_metals.setVisible(False)
        self.lbl_table.setVisible(False)
        
        self.form.addRow(self.lbl_table, self.btn_select_metals)
        
        self.form.addRow(self.lbl_converted_info)
        add_row_styled("Description:", self.txt_desc)
        
        layout.addWidget(form_frame)
        
        btn_box = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedHeight(55)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_kb = QPushButton("⌨️ Texte") 
        btn_kb.setFixedHeight(55)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        btn_confirm = QPushButton("✔ Confirmer")
        btn_confirm.setFixedHeight(55)
        btn_confirm.setStyleSheet(f"background-color: {color}; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_confirm.clicked.connect(self.validate_and_accept)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(btn_confirm)
        layout.addLayout(btn_box)

        self.combo_currency.currentIndexChanged.connect(self.on_context_change)
        self.combo_loc.currentIndexChanged.connect(self.on_context_change)
        
        self.on_context_change()

    def _load_locations(self, default_id):
        self.combo_loc.clear()
        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
            for l in locs:
                icon = "🔒" if l['type'] == 'SAFE' else "🖥️"
                self.combo_loc.addItem(f"{icon} {l['name']}", l['id'])
            if default_id:
                idx = self.combo_loc.findData(default_id)
                if idx >= 0: self.combo_loc.setCurrentIndex(idx)
        except: pass

    def _load_currencies(self, default_id):
        self.combo_currency.clear()
        try:
            currs = self.manager.currencies.get_all_currencies()
            for c in currs: 
                self.combo_currency.addItem(c['code'], c['id'])
            if default_id:
                idx = self.combo_currency.findData(default_id)
                if idx >= 0: self.combo_currency.setCurrentIndex(idx)
        except: pass

    def on_context_change(self):
        curr_text = self.combo_currency.currentText()
        if not curr_text: return
        
        curr_code = curr_text.split('-')[0].strip()
        self.is_metal = curr_code in ['OR', 'ARG', 'OC']
        
        if self.is_metal:
            if curr_code in ['OR', 'OC']:
                self.spin_titre_out.setValue(self.default_gold_purity)
            elif curr_code == 'ARG':
                self.spin_titre_out.setValue(self.default_silver_purity)
                
            if self.t_type == 'IN':
                self.chk_assayed.setVisible(True)
                self.chk_casse.setVisible(True)
                self.lbl_table.setVisible(False)
                self.btn_select_metals.setVisible(False)
                
                self.lbl_amount.setVisible(True)
                self.amount_container.setVisible(True)
                self.spin_amount.setSuffix(" g")
            else:
                self.chk_assayed.setVisible(False)
                self.chk_casse.setVisible(False)
                self.casse_widget.setVisible(False)
                self.lbl_converted_info.setVisible(False)
                
                self.lbl_amount.setVisible(False)
                self.amount_container.setVisible(False)
                
                self.lbl_table.setVisible(True)
                self.btn_select_metals.setVisible(True)
                
                # 🟢 إعادة تعيين الاختيار عند تغيير العملة
                self.selected_metal_ids = []
                self.selected_metal_weight = 0.0
                self.btn_select_metals.setText(" Sélect. Pièces")
        else:
            self.chk_assayed.setVisible(False)
            self.chk_casse.setVisible(False)
            self.chk_casse.setChecked(False)
            
            self.lbl_table.setVisible(False)
            self.btn_select_metals.setVisible(False)
            
            self.lbl_amount.setVisible(True)
            self.amount_container.setVisible(True)
            self.spin_amount.setSuffix(" DA" if curr_code == 'DZD' else "")
            
        self.calculate_net_weight()

    def open_metal_selection(self):
        """ 🟢 فتح نافذة التحديد المنبثقة """
        loc_id = self.combo_loc.currentData()
        curr_id = self.combo_currency.currentData()
        curr_code = self.combo_currency.currentText()
        
        dlg = MetalSelectionDialog(self.manager, loc_id, curr_id, curr_code, self)
        if dlg.exec():
            self.selected_metal_ids = dlg.selected_ids
            self.selected_metal_weight = dlg.total_weight
            # تحديث نص الزر ليعرض عدد القطع ووزنها
            self.btn_select_metals.setText(f" {len(self.selected_metal_ids)} Pièce(s) | {self.selected_metal_weight:.2f}g")

    def toggle_casse(self, checked):
        self.casse_widget.setVisible(checked)
        self.lbl_converted_info.setVisible(checked)
        self.spin_amount.setReadOnly(checked)
        if checked:
            self.spin_amount.setStyleSheet("font-size: 22px; font-weight: bold; min-height: 45px; padding: 5px; border: 2px solid #27ae60; border-radius: 6px; background-color: #e8f8f5; color: #27ae60;")
            self.calculate_net_weight()
        else:
            color = '#27ae60' if self.t_type=='IN' else '#c0392b'
            self.spin_amount.setStyleSheet(f"font-size: 22px; font-weight: bold; min-height: 45px; padding: 5px; border: 2px solid #bdc3c7; border-radius: 6px; background-color: white; color: {color};")

    def calculate_net_weight(self):
        if not self.chk_casse.isChecked() or not self.is_metal: return
        
        brut = self.spin_poids_brut.value()
        perte = self.spin_perte.value()
        titre_out = self.spin_titre_out.value()
        net = max(0.0, brut - perte)
        
        self.spin_amount.blockSignals(True)
        self.spin_amount.setValue(net)
        self.spin_amount.blockSignals(False)

        curr_code = self.combo_currency.currentText().split('-')[0].strip()
        target_purity = self.default_gold_purity if curr_code in ['OR', 'OC'] else self.default_silver_purity
        if target_purity <= 0: target_purity = 730.0 
        
        conv_net = (net * titre_out) / target_purity
        self.lbl_converted_info.setText(f"⚖️ Poids Comptable ({target_purity}‰) :  <b>{conv_net:.3f} g</b>")

    def validate_and_accept(self):
        if self.t_type == 'OUT' and self.is_metal:
            if not self.selected_metal_ids:
                QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins une pièce de métal à retirer.")
                return
        else:
            if self.spin_amount.value() <= 0:
                QMessageBox.warning(self, "Erreur", "Le montant/poids doit être supérieur à zéro.")
                return
                
        self.accept()

    def get_data(self):
        base_desc = self.txt_desc.toPlainText().strip()
        curr_code = self.combo_currency.currentText().split('-')[0].strip()
        target_purity = self.default_gold_purity if curr_code in ['OR', 'OC'] else self.default_silver_purity
        if target_purity <= 0: target_purity = 730.0
        
        data = {
            'location_id': self.combo_loc.currentData(),
            'currency_id': self.combo_currency.currentData(),
            'desc': base_desc,
            'is_metal': self.is_metal,
            't_type': self.t_type
        }
        
        # 🟢 إذا كان سحب لمعادن، نرسل القطع + الوزن الصافي الخاص بها
        if self.t_type == 'OUT' and self.is_metal:
            data['selected_metal_ids'] = self.selected_metal_ids
            data['amount'] = self.selected_metal_weight  
            return data

        if self.chk_casse.isChecked() and self.is_metal:
            brut_reel = self.spin_poids_brut.value()
            perte_reel = self.spin_perte.value()
            titre_out = self.spin_titre_out.value()
            net_reel = self.spin_amount.value()
            
            conv_brut = (brut_reel * titre_out) / target_purity
            conv_perte = (perte_reel * titre_out) / target_purity
            conv_net = (net_reel * titre_out) / target_purity
            
            auto_desc = f"Fonte: Brut {brut_reel:.2f}g - Perte {perte_reel:.2f}g (Titre {titre_out}‰) ➔ Net Converti ({target_purity}‰): {conv_net:.3f}g"
            final_desc = f"{auto_desc} | {base_desc}" if base_desc else auto_desc
            
            data.update({
                'amount': conv_net, 'brut': conv_brut, 'perte': conv_perte,
                'orig_brut': brut_reel, 'orig_perte': perte_reel, 'orig_net': net_reel,
                'target_purity': target_purity, 'is_fonte': True, 'desc': final_desc,
                'metal_gross_weight': brut_reel,
                'metal_loss_weight': perte_reel,
                'metal_purity': titre_out,
                'is_assayed': self.chk_assayed.isChecked()
            })
        else:
            val = self.spin_amount.value()
            data.update({
                'amount': val, 'is_fonte': False, 'desc': base_desc,
                'metal_gross_weight': val,
                'metal_loss_weight': 0.0,
                'metal_purity': target_purity,
                'is_assayed': self.chk_assayed.isChecked() if hasattr(self, 'chk_assayed') else False
            })
            
        return data