# ui/widgets/inventory/price_update_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QComboBox, 
    QDoubleSpinBox, QLabel, QFrame, QGroupBox, QRadioButton, 
    QMessageBox, QFormLayout, QButtonGroup, QTabWidget, QWidget,
    QScrollArea, QCheckBox, QApplication
)
from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QFont, QIcon
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog

class PriceUpdateDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.vkb = None 
        
        self.settings = QSettings("MyLabApp", "PriceUpdateDialog")
        self.setWindowTitle("Gestionnaire Avancé des Prix")
        
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(900, int(screen.width() * 0.95))
        h = min(550, int(screen.height() * 0.60))
        self.setFixedSize(w, h)
        
        # 🟢 تم إصلاح الـ Stylesheet بالكامل هنا لمنع رسائل التحذير
        self.setStyleSheet("""
            QDialog { background-color: #f4f6f9; }
            QGroupBox { font-size: 14px; font-weight: bold; border: 1px solid #dcdde1; border-radius: 8px; margin-top: 10px; padding-top: 20px; background-color: #ffffff; }
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; color: #2c3e50; }
            QTabWidget::pane { border: 1px solid #dcdde1; border-radius: 8px; background: transparent; }
            QTabBar::tab { background: #e1e2e6; padding: 10px 20px; font-size: 14px; border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 2px; }
            QTabBar::tab:selected { background: #ffffff; color: #2980b9; font-weight: bold; border: 1px solid #dcdde1; border-bottom-color: #ffffff; }
            QRadioButton, QCheckBox { font-size: 13px; padding: 2px; color: #2c3e50; font-weight: bold; }
            QRadioButton::indicator { width: 18px; height: 18px; }
            QLabel[class="desc"] { color: #7f8c8d; font-size: 12px; font-weight: normal; margin-left: 25px; margin-bottom: 5px; }
            
            /* تصميم الحقول العامة */
            QComboBox, QDoubleSpinBox {
                font-size: 15px; padding: 5px; border: 1px solid #bdc3c7; border-radius: 6px; background-color: #f8f9fa;
            }
            QComboBox:focus, QDoubleSpinBox:focus {
                border: 2px solid #3498db; background-color: white;
            }
        """)
        
        self.metals = []
        self.checkboxes = {}
        
        self.init_ui()
        self.load_saved_settings()

    def showEvent(self, event):
        super().showEvent(event)
        parent = self.parentWidget()
        if parent:
            x = parent.geometry().x() + (parent.width() - self.width()) // 2
            y = parent.geometry().y() 
            self.move(x, y)
        else:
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
        self.save_current_settings()
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)

        # 1. Header
        header_lay = QHBoxLayout()
        icon_lbl = QLabel()
        icon_lbl.setPixmap(qta.icon("fa5s.balance-scale", color="#f39c12").pixmap(30, 30))
        title_lbl = QLabel("Mise à Jour Sécurisée des Prix")
        title_lbl.setStyleSheet("font-size: 20px; font-weight: 900; color: #2c3e50;")
        header_lay.addWidget(icon_lbl)
        header_lay.addWidget(title_lbl)
        header_lay.addStretch()
        main_layout.addLayout(header_lay)

        # 2. Tabs
        self.tabs = QTabWidget()
        self.tab_gold = QWidget()
        self.tab_margins_only = QWidget()
        
        self.tabs.addTab(self.tab_gold, "📈 1. MÀJ Cours de l'Or (Marché)")
        self.tabs.addTab(self.tab_margins_only, "💰 2. Ajuster les Bénéfices Seuls")
        
        self.setup_gold_tab()
        self.setup_margins_only_tab()
        main_layout.addWidget(self.tabs)

        # 3. Buttons
        btn_box = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedHeight(45)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; font-size: 14px; border-radius: 6px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_kb = QPushButton("⌨️")
        btn_kb.setFixedSize(55, 45)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-size: 20px; border-radius: 6px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        self.btn_apply = QPushButton(" Confirmer et Exécuter")
        self.btn_apply.setIcon(qta.icon("fa5s.shield-alt", color="white"))
        self.btn_apply.setFixedHeight(45)
        self.btn_apply.setStyleSheet("QPushButton { background-color: #27ae60; color: white; font-weight: bold; font-size: 15px; border-radius: 6px; } QPushButton:hover { background-color: #2ecc71; }")
        self.btn_apply.clicked.connect(self.apply_update)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(self.btn_apply, stretch=1)
        main_layout.addLayout(btn_box)

        self.load_combos()

    def setup_gold_tab(self):
        layout = QHBoxLayout(self.tab_gold)
        left_col = QVBoxLayout()
        right_col = QVBoxLayout()

        # --- A. Section Cours ---
        ref_group = QGroupBox("1. Définir le nouveau cours")
        ref_layout = QFormLayout(ref_group)
        self.combo_ref_metal = QComboBox(); self.combo_ref_metal.setFixedHeight(35)
        
        self.spin_ref_price = QDoubleSpinBox()
        self.spin_ref_price.setRange(1, 1000000); self.spin_ref_price.setDecimals(2); self.spin_ref_price.setSuffix(" DA/g"); self.spin_ref_price.setFixedHeight(35)
        self.spin_ref_price.setStyleSheet("QDoubleSpinBox { color: #c0392b; font-weight: bold; }")
        
        # 🟢 تم تحديث نص الـ Checkbox
        self.chk_update_currency = QCheckBox("MÀJ devise système globale (OR / ARG)")
        self.chk_update_currency.setChecked(True)
        self.chk_update_currency.setStyleSheet("color: #27ae60; font-weight: bold;")
        
        ref_layout.addRow("Métal :", self.combo_ref_metal)
        ref_layout.addRow("Prix (DA) :", self.spin_ref_price)
        ref_layout.addRow("", self.chk_update_currency)
        left_col.addWidget(ref_group)

        # --- B. Section Modes ---
        mode_group = QGroupBox("2. Comportement des Bénéfices (Important)")
        mode_layout = QVBoxLayout(mode_group)
        mode_layout.setSpacing(2)
        
        self.bg_mode = QButtonGroup(self)
        
        # Mode 1
        self.rad_dynamic = QRadioButton("Mode Dynamique (Standard)")
        lbl_dyn = QLabel("Le prix change, les bénéfices en % s'adaptent automatiquement au nouveau coût.")
        lbl_dyn.setProperty("class", "desc") 
        lbl_dyn.setWordWrap(True)
        
        # Mode 2
        self.rad_freeze = QRadioButton("Mode Gelé (Bénéfice Intact)")
        self.rad_freeze.setStyleSheet("color: #d35400;")
        lbl_freeze = QLabel("Le prix change, mais votre gain net actuel reste exactement le même (Les % deviennent fixes).")
        lbl_freeze.setProperty("class", "desc") 
        lbl_freeze.setWordWrap(True)
        
        # Mode 3
        self.rad_adjust = QRadioButton("Mode Mixte (Cours + Marge Manuelle)")
        lbl_adj = QLabel("Change le cours de l'or ET ajoute/soustrait un montant à la marge.")
        lbl_adj.setProperty("class", "desc") 
        lbl_adj.setWordWrap(True)
        
        self.spin_mix_margin = QDoubleSpinBox()
        self.spin_mix_margin.setRange(-1000000, 1000000); self.spin_mix_margin.setSuffix(" DA"); self.spin_mix_margin.setFixedHeight(30)
        self.spin_mix_margin.setStyleSheet("QDoubleSpinBox { margin-left: 25px; }")
        self.spin_mix_margin.setEnabled(False)

        self.bg_mode.addButton(self.rad_dynamic, 1)
        self.bg_mode.addButton(self.rad_freeze, 2)
        self.bg_mode.addButton(self.rad_adjust, 3)
        self.rad_dynamic.setChecked(True)
        
        self.bg_mode.buttonClicked.connect(lambda: self.spin_mix_margin.setEnabled(self.rad_adjust.isChecked()))

        mode_layout.addWidget(self.rad_dynamic); mode_layout.addWidget(lbl_dyn)
        mode_layout.addWidget(self.rad_freeze); mode_layout.addWidget(lbl_freeze)
        mode_layout.addWidget(self.rad_adjust); mode_layout.addWidget(lbl_adj)
        mode_layout.addWidget(self.spin_mix_margin)
        
        left_col.addWidget(mode_group)
        left_col.addStretch()

        # --- C. Section cibles ---
        target_group = QGroupBox("3. Appliquer aux métaux sélectionnés")
        target_layout = QVBoxLayout(target_group)
        self.scroll_area = QScrollArea(); self.scroll_area.setWidgetResizable(True)
        self.scroll_widget = QWidget(); self.scroll_layout = QVBoxLayout(self.scroll_widget)
        self.scroll_area.setWidget(self.scroll_widget)
        target_layout.addWidget(self.scroll_area)
        right_col.addWidget(target_group)

        layout.addLayout(left_col, stretch=5)
        layout.addLayout(right_col, stretch=4)

    def setup_margins_only_tab(self):
        layout = QHBoxLayout(self.tab_margins_only)
        left_col = QVBoxLayout()
        right_col = QVBoxLayout()

        # Cible
        target_group = QGroupBox("1. Sélectionner les articles")
        target_layout = QVBoxLayout(target_group)
        self.bg_target = QButtonGroup(self)
        self.radio_all = QRadioButton("Tout le stock"); self.radio_all.setChecked(True)
        self.radio_cat = QRadioButton("Par Catégorie")
        self.radio_metal = QRadioButton("Par Métal")
        self.bg_target.addButton(self.radio_all, 1); self.bg_target.addButton(self.radio_cat, 2); self.bg_target.addButton(self.radio_metal, 3)
        
        r_lay = QHBoxLayout(); r_lay.addWidget(self.radio_all); r_lay.addWidget(self.radio_cat); r_lay.addWidget(self.radio_metal)
        target_layout.addLayout(r_lay)
        
        self.combo_cats = QComboBox(); self.combo_cats.setFixedHeight(35); self.combo_cats.setEnabled(False)
        self.combo_metals = QComboBox(); self.combo_metals.setFixedHeight(35); self.combo_metals.setEnabled(False)
        target_layout.addWidget(self.combo_cats); target_layout.addWidget(self.combo_metals)
        left_col.addWidget(target_group)
        left_col.addStretch()
        self.bg_target.buttonClicked.connect(self.on_target_changed)

        # Action
        op_group = QGroupBox("2. Action directe sur le Bénéfice (Sans toucher l'Or)")
        op_layout = QFormLayout(op_group)
        op_layout.setVerticalSpacing(15)
        
        self.combo_operation = QComboBox(); self.combo_operation.setFixedHeight(35)
        self.combo_operation.addItems(["Ajustement par Pourcentage (%)", "Montant Fixe (DA)"])
        self.combo_operation.currentIndexChanged.connect(self.on_operation_changed)
        
        self.spin_value = QDoubleSpinBox(); self.spin_value.setRange(-1000000, 1000000); self.spin_value.setDecimals(2); self.spin_value.setSuffix(" %"); self.spin_value.setFixedHeight(35)
        self.spin_value.setStyleSheet("QDoubleSpinBox { color: #2980b9; font-weight: bold; }")
        
        op_layout.addRow("Opération :", self.combo_operation)
        op_layout.addRow("Valeur (±) :", self.spin_value)
        right_col.addWidget(op_group)
        
        lbl_info = QLabel("⚠️ Utile pour faire des soldes ou augmenter les prix de main d'oeuvre sans modifier le prix de base du marché de l'or.")
        lbl_info.setWordWrap(True); lbl_info.setStyleSheet("color: #8e44ad; font-weight: bold; font-size: 13px; margin-top: 10px;")
        right_col.addWidget(lbl_info)
        right_col.addStretch()

        layout.addLayout(left_col, stretch=1)
        layout.addLayout(right_col, stretch=1)

    def load_combos(self):
        saved_metals = self.settings.value("selected_metals", [])
        if isinstance(saved_metals, list):
            saved_metals = [int(x) for x in saved_metals if str(x).isdigit()]
        
        try:
            cats = self.manager.categories.get_all_categories()
            for c in cats: self.combo_cats.addItem(c['name'], c['id'])
        except: pass
            
        try:
            self.metals = self.manager.metal_types.get_all_metal_types()
            idx_750 = 0
            for i, m in enumerate(self.metals):
                purity = float(m['purity_value'])
                name_full = f"{m['name']} ({purity})"
                m_id = m['id']
                
                self.combo_metals.addItem(m['name'], m_id)
                self.combo_ref_metal.addItem(name_full, purity)
                
                chk = QCheckBox(name_full)
                if saved_metals:
                    if m_id in saved_metals: chk.setChecked(True)
                else:
                    if purity == 750 or purity == 950: chk.setChecked(True)
                
                self.checkboxes[m_id] = chk
                self.scroll_layout.addWidget(chk)
                
                if purity == 750: idx_750 = i
            
            if self.combo_ref_metal.count() > 0:
                self.combo_ref_metal.setCurrentIndex(idx_750)
        except Exception as e: print(e)

    def on_target_changed(self):
        checked_id = self.bg_target.checkedId()
        self.combo_cats.setEnabled(checked_id == 2)
        self.combo_metals.setEnabled(checked_id == 3)

    def on_operation_changed(self):
        idx = self.combo_operation.currentIndex()
        if idx == 0: self.spin_value.setSuffix(" %"); self.spin_value.setRange(-99, 500)
        elif idx == 1: self.spin_value.setSuffix(" DA"); self.spin_value.setRange(-1000000, 1000000)

    def save_current_settings(self):
        self.settings.setValue("active_tab", self.tabs.currentIndex())
        self.settings.setValue("ref_price", self.spin_ref_price.value())
        self.settings.setValue("update_currency", self.chk_update_currency.isChecked())
        
        self.settings.setValue("gold_mode", self.bg_mode.checkedId())
        self.settings.setValue("mixed_margin", self.spin_mix_margin.value())
        
        selected_metals = [m_id for m_id, chk in self.checkboxes.items() if chk.isChecked()]
        self.settings.setValue("selected_metals", selected_metals)

    def load_saved_settings(self):
        self.tabs.setCurrentIndex(self.settings.value("active_tab", 0, type=int))
        
        saved_price = self.settings.value("ref_price", 0.0, type=float)
        if saved_price > 0: self.spin_ref_price.setValue(saved_price)
            
        self.chk_update_currency.setChecked(self.settings.value("update_currency", True, type=bool))
        
        saved_mode = self.settings.value("gold_mode", 1, type=int)
        if saved_mode == 1: self.rad_dynamic.setChecked(True)
        elif saved_mode == 2: self.rad_freeze.setChecked(True)
        elif saved_mode == 3: 
            self.rad_adjust.setChecked(True)
            self.spin_mix_margin.setEnabled(True)
            
        self.spin_mix_margin.setValue(self.settings.value("mixed_margin", 0.0, type=float))

    def apply_update(self):
        active_tab = self.tabs.currentIndex()
        
        if active_tab == 0:
            ref_purity = self.combo_ref_metal.currentData()
            new_price = self.spin_ref_price.value()
            update_sys_curr = self.chk_update_currency.isChecked()
            
            if not ref_purity or new_price <= 0:
                QMessageBox.warning(self, "Erreur", "Veuillez entrer un prix du jour valide.")
                return
                
            selected_metal_ids = [m_id for m_id, chk in self.checkboxes.items() if chk.isChecked()]
            if not selected_metal_ids:
                QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins un métal.")
                return
            
            mode = self.bg_mode.checkedId()
            freeze = False
            margin_adj = 0.0
            
            if mode == 1:
                msg_desc = "Mode Dynamique : Les pourcentages s'adapteront au nouveau prix."
            elif mode == 2:
                freeze = True
                msg_desc = "Mode Gelé : Vos gains actuels en DA resteront identiques."
            elif mode == 3:
                margin_adj = self.spin_mix_margin.value()
                action = "ajoutant" if margin_adj > 0 else "soustrayant"
                msg_desc = f"Mode Mixte : En {action} {abs(margin_adj)} DA à la marge."
                
            msg = f"Mettre à jour le cours de base à {new_price} DA/g ({ref_purity}) ?\n\n🛡️ {msg_desc}"
            
            if QMessageBox.question(self, "Confirmation", msg, QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                try:
                    # تحديث أسعار المنتجات
                    affected = self.manager.inventory.update_prices_by_reference(
                        reference_purity=ref_purity,
                        new_price=new_price,
                        target_metal_ids=selected_metal_ids,
                        margin_adjustment=margin_adj, 
                        freeze_margins=freeze 
                    )
                    
                    # 🟢 التحديث الذكي والديناميكي لسعر العملة في النظام
                    if update_sys_curr:
                        currencies = self.manager.currencies.get_all_currencies()
                        
                        # استخراج اسم المعدن لتحديد ما إذا كان فضة أم ذهباً
                        metal_text = self.combo_ref_metal.currentText().lower()
                        target_code = 'ARG' if 'arg' in metal_text or 'argent' in metal_text else 'OR'
                        
                        target_curr = next((c for c in currencies if c['code'] == target_code), None)
                        if target_curr:
                            self.manager.currencies.update_exchange_rate(target_curr['id'], new_price)
                    
                    if affected >= 0:
                        QMessageBox.information(self, "Succès", f"Opération réussie avec succès.\n{affected} article(s) impacté(s).")
                        self.accept()
                    else:
                        QMessageBox.warning(self, "Erreur", "Erreur lors de la mise à jour.")
                except Exception as e:
                    QMessageBox.critical(self, "Erreur Technique", str(e))
                    
        elif active_tab == 1:
            val = self.spin_value.value()
            if val == 0:
                QMessageBox.warning(self, "Erreur", "La valeur ne peut pas être zéro.")
                return
            
            target_type_id = self.bg_target.checkedId()
            target_type_str = "ALL"
            target_id = None
            
            if target_type_id == 2:
                target_type_str = "CATEGORY"
                target_id = self.combo_cats.currentData()
            elif target_type_id == 3:
                target_type_str = "METAL"
                target_id = self.combo_metals.currentData()
                
            operation_type = self.combo_operation.currentIndex() 
            is_percentage = (operation_type == 0)
            action_text = "Ajouter" if val > 0 else "Soustraire"
            sym = "%" if is_percentage else "DA"
            
            msg = f"Voulez-vous vraiment {action_text.lower()} {abs(val)} {sym} aux articles sélectionnés (Sans toucher le coût de l'or) ?"
            
            if QMessageBox.question(self, "Confirmation", msg, QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                try:
                    affected = self.manager.inventory.bulk_update_prices(
                        target_type=target_type_str,
                        target_id=target_id,
                        operation_type=operation_type,
                        value=val
                    )
                    
                    if affected >= 0:
                        QMessageBox.information(self, "Succès", f"Bénéfices ajustés.\n{affected} article(s) mis à jour.")
                        self.accept()
                    else:
                        QMessageBox.warning(self, "Erreur", "Erreur lors de la mise à jour.")
                except Exception as e:
                    QMessageBox.critical(self, "Erreur Technique", str(e))