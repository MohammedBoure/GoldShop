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
from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults
from ui.widgets.finance.finance_touch_helpers import (
    build_cashbox_transaction_summary,
    confirm_finance_summary,
)
# 🟢 استدعاء نافذة اختيار الزبون الاحترافية
from ui.dialogs.client_selection import ClientSelectionDialog

class TransactionDialog(QDialog):
    def __init__(self, manager, t_type='IN', default_loc_id=None, default_curr_id=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.t_type = t_type
        self.vkb = None

        self.selected_metal_ids = []
        self.selected_metal_weight = 0.0

        # 🟢 متغيرات لحفظ الزبون المختار
        self.selected_client_id = None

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
        btn = QPushButton("123")
        btn.setObjectName("btn_finance_transaction_numpad")
        btn.setToolTip("Pavé numérique")
        btn.setFixedSize(50, 45)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-size: 20px;")
        btn.clicked.connect(lambda: self.open_numpad(widget, title))
        apply_touch_button_defaults(btn)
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

        base_style = "font-size: 16px; font-weight: bold; min-height: 45px; padding: 5px 10px; border: 2px solid #bdc3c7; border-radius: 6px; background-color: #fcfcfc;"
        focus_style = "{ border: 2px solid #3498db; background-color: white; }"
        lbl_style = "font-size: 15px; font-weight: bold; color: #2c3e50;"

        # =======================================================
        # 🟢 واجهة اختيار العميل الجديدة (بدلاً من القائمة المنسدلة)
        # =======================================================
        self.client_container = QFrame()
        self.client_container.setStyleSheet("background-color: #f8f9fa; border: 1px dashed #bdc3c7; border-radius: 6px; padding: 5px;")
        client_lay = QHBoxLayout(self.client_container)
        client_lay.setContentsMargins(10, 5, 5, 5)

        self.lbl_selected_client = QLabel("👤 Aucun (Opération Libre)")
        self.lbl_selected_client.setStyleSheet("font-size: 15px; font-weight: bold; color: #7f8c8d; border: none; background: transparent;")

        self.btn_clear_client = QPushButton("✖")
        self.btn_clear_client.setCursor(Qt.PointingHandCursor)
        self.btn_clear_client.setToolTip("Annuler la sélection du client")
        self.btn_clear_client.setStyleSheet("color: #e74c3c; border: none; font-weight: bold; font-size: 16px; background: transparent;")
        self.btn_clear_client.clicked.connect(self.clear_client_selection)
        self.btn_clear_client.setVisible(False) # مخفي افتراضياً
        apply_touch_button_defaults(self.btn_clear_client, danger=True)

        self.btn_select_client = QPushButton(" 🔍 Choisir")
        self.btn_select_client.setCursor(Qt.PointingHandCursor)
        self.btn_select_client.setStyleSheet("""
            QPushButton { background-color: #34495e; color: white; font-weight: bold; border-radius: 4px; padding: 8px 15px; border: none; }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        self.btn_select_client.clicked.connect(self.open_client_selection)
        apply_touch_button_defaults(self.btn_select_client)

        client_lay.addWidget(self.lbl_selected_client)
        client_lay.addStretch()
        client_lay.addWidget(self.btn_clear_client)
        client_lay.addWidget(self.btn_select_client)
        # =======================================================

        self.combo_loc = QComboBox()
        self.combo_loc.setStyleSheet(f"QComboBox {{ {base_style} }} QComboBox:focus {focus_style}")
        self._load_locations(self.default_loc_id)
        apply_touch_input_defaults(self.combo_loc)

        self.combo_currency = QComboBox()
        self.combo_currency.setStyleSheet(f"QComboBox {{ {base_style} }} QComboBox:focus {focus_style}")
        self._load_currencies(self.default_curr_id)
        apply_touch_input_defaults(self.combo_currency)

        self.chk_assayed = QCheckBox("☑️ Titre Confirmé (Assayed)")
        self.chk_assayed.setStyleSheet("font-weight: bold; color: #27ae60; font-size: 15px; padding: 5px;")
        self.chk_assayed.setChecked(True)
        self.chk_assayed.setVisible(False)
        self.chk_assayed.toggled.connect(self.on_context_change)

        self.amount_container = QWidget()
        amt_lay = QVBoxLayout(self.amount_container)
        amt_lay.setContentsMargins(0, 0, 0, 0)

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(3)
        self.spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)

        color = '#27ae60' if self.t_type=='IN' else '#c0392b'
        self.spin_amount.setStyleSheet(f"QDoubleSpinBox {{ {base_style} color: {color}; font-size: 22px; }} QDoubleSpinBox:focus {focus_style}")
        apply_touch_input_defaults(self.spin_amount)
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
        self.spin_poids_brut.setStyleSheet(f"QDoubleSpinBox {{ {base_style} color: #34495e; }}")
        apply_touch_input_defaults(self.spin_poids_brut)
        self.spin_poids_brut.valueChanged.connect(self.calculate_net_weight)

        self.spin_perte = QDoubleSpinBox(); self.spin_perte.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_perte.setRange(0, 10000); self.spin_perte.setDecimals(3); self.spin_perte.setSuffix(" g")
        self.spin_perte.setStyleSheet(f"QDoubleSpinBox {{ {base_style} color: #c0392b; }}")
        apply_touch_input_defaults(self.spin_perte)
        self.spin_perte.valueChanged.connect(self.calculate_net_weight)

        self.spin_titre_out = QDoubleSpinBox(); self.spin_titre_out.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_titre_out.setRange(1, 1000); self.spin_titre_out.setDecimals(1); self.spin_titre_out.setSuffix(" ‰"); self.spin_titre_out.setValue(750.0)
        self.spin_titre_out.setStyleSheet(f"QDoubleSpinBox {{ {base_style} color: #27ae60; }}")
        apply_touch_input_defaults(self.spin_titre_out)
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
        self.txt_desc.setStyleSheet(f"QTextEdit {{ {base_style} }} QTextEdit:focus {focus_style}")
        apply_touch_input_defaults(self.txt_desc)

        def add_row_styled(label_text, widget_or_layout):
            lbl = QLabel(label_text); lbl.setStyleSheet(lbl_style)
            if isinstance(widget_or_layout, QLayout):
                self.form.addRow(lbl, widget_or_layout)
            else:
                self.form.addRow(lbl, widget_or_layout)

        add_row_styled("Client (Optionnel):", self.client_container) # 🟢 استخدام الحاوية الجديدة
        add_row_styled("Emplacement:", self.combo_loc)
        add_row_styled("Devise:", self.combo_currency)

        self.form.addRow(self.chk_assayed)
        self.form.addRow(self.chk_casse)
        self.form.addRow(self.casse_widget)

        self.lbl_amount = QLabel("Montant/Poids:")
        self.lbl_amount.setStyleSheet(lbl_style)
        self.form.addRow(self.lbl_amount, self.amount_container)

        self.lbl_table = QLabel("Sélection (Pièces):")
        self.lbl_table.setStyleSheet(lbl_style)
        self.btn_select_metals = QPushButton(" Sélect. Pièces")
        self.btn_select_metals.setIcon(qta.icon("fa5s.tasks", color="white"))
        self.btn_select_metals.setFixedHeight(45)
        self.btn_select_metals.setCursor(Qt.PointingHandCursor)
        self.btn_select_metals.setStyleSheet("""
            QPushButton { background-color: #d35400; color: white; padding: 8px; font-weight: bold; font-size: 15px; border-radius: 5px; }
            QPushButton:hover { background-color: #e67e22; }
        """)
        self.btn_select_metals.clicked.connect(self.open_metal_selection)
        apply_touch_button_defaults(self.btn_select_metals)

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
        apply_touch_button_defaults(btn_cancel)

        btn_kb = QPushButton("⌨️ Texte")
        btn_kb.setFixedHeight(55)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        apply_touch_button_defaults(btn_kb)

        btn_confirm = QPushButton("✔ Confirmer")
        btn_confirm.setFixedHeight(55)
        btn_confirm.setStyleSheet(f"background-color: {color}; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_confirm.clicked.connect(self.validate_and_accept)
        apply_touch_button_defaults(btn_confirm, primary=True)

        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_kb)
        btn_box.addWidget(btn_confirm)
        layout.addLayout(btn_box)

        self.combo_currency.currentIndexChanged.connect(self.on_context_change)
        self.combo_loc.currentIndexChanged.connect(self.on_context_change)

        self.on_context_change()

    # =======================================================
    # 🟢 دوال التحكم باختيار العميل
    # =======================================================
    def open_client_selection(self):
        dlg = ClientSelectionDialog(self.manager, self)
        if dlg.exec():
            if dlg.selected_client_id:
                self.selected_client_id = dlg.selected_client_id
                # جلب اسم العميل لعرضه
                try:
                    with self.manager.db.get_db_connection() as conn:
                        cursor = conn.cursor(dictionary=True)
                        cursor.execute("SELECT name FROM Clients WHERE id = %s", (self.selected_client_id,))
                        client_data = cursor.fetchone()
                        if client_data:
                            self.lbl_selected_client.setText(f"👤 {client_data['name']}")
                            self.lbl_selected_client.setStyleSheet("font-size: 15px; font-weight: bold; color: #27ae60; border: none; background: transparent;")
                            self.btn_clear_client.setVisible(True)
                except Exception as e:
                    print(f"Erreur chargement nom client: {e}")

    def clear_client_selection(self):
        self.selected_client_id = None
        self.lbl_selected_client.setText("👤 Aucun (Opération Libre)")
        self.lbl_selected_client.setStyleSheet("font-size: 15px; font-weight: bold; color: #7f8c8d; border: none; background: transparent;")
        self.btn_clear_client.setVisible(False)
    # =======================================================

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
        direct_weight_withdrawal = self._is_direct_weight_withdrawal(curr_code)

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
                self.spin_amount.setReadOnly(False)
            else:
                self.chk_assayed.setVisible(not direct_weight_withdrawal)
                self.chk_casse.setVisible(False)
                self.casse_widget.setVisible(False)
                self.lbl_converted_info.setVisible(False)

                is_assayed = self.chk_assayed.isChecked()
                if is_assayed and not direct_weight_withdrawal:
                    self.lbl_amount.setVisible(False)
                    self.amount_container.setVisible(False)
                    self.lbl_table.setVisible(True)
                    self.btn_select_metals.setVisible(True)
                else:
                    self.lbl_amount.setVisible(True)
                    self.amount_container.setVisible(True)
                    self.spin_amount.setSuffix(" g")
                    self.spin_amount.setReadOnly(False)
                    self.lbl_table.setVisible(False)
                    self.btn_select_metals.setVisible(False)

                self.selected_metal_ids = []
                self.selected_metal_weight = 0.0
                self.btn_select_metals.setText(" Sélect. Pièces")

        else:
            self.chk_assayed.setVisible(False)
            self.chk_casse.setVisible(False)

            self.chk_casse.blockSignals(True)
            self.chk_casse.setChecked(False)
            self.chk_casse.blockSignals(False)

            self.lbl_table.setVisible(False)
            self.btn_select_metals.setVisible(False)

            self.lbl_amount.setVisible(True)
            self.amount_container.setVisible(True)
            self.spin_amount.setReadOnly(False)
            self.spin_amount.setSuffix(" DA" if curr_code == 'DZD' else "")

        self.calculate_net_weight()

    def _is_direct_weight_withdrawal(self, curr_code=None):
        if curr_code is None:
            curr_text = self.combo_currency.currentText()
            curr_code = curr_text.split('-')[0].strip() if curr_text else ""
        return self.t_type == 'OUT' and self.is_metal and curr_code == 'OC'

    def open_metal_selection(self):
        loc_id = self.combo_loc.currentData()
        curr_id = self.combo_currency.currentData()
        curr_code = self.combo_currency.currentText()

        dlg = MetalSelectionDialog(self.manager, loc_id, curr_id, curr_code, self)
        if dlg.exec():
            self.selected_metal_ids = dlg.selected_ids
            self.selected_metal_weight = dlg.total_weight
            self.btn_select_metals.setText(f" {len(self.selected_metal_ids)} Pièce(s) | {self.selected_metal_weight:.2f}g")

    def toggle_casse(self, checked):
        self.casse_widget.setVisible(checked)
        self.lbl_converted_info.setVisible(checked)
        self.spin_amount.setReadOnly(checked)
        if checked:
            self.spin_amount.setStyleSheet("QDoubleSpinBox { font-size: 22px; font-weight: bold; min-height: 45px; padding: 5px; border: 2px solid #27ae60; border-radius: 6px; background-color: #e8f8f5; color: #27ae60; }")
            self.calculate_net_weight()
        else:
            color = '#27ae60' if self.t_type=='IN' else '#c0392b'
            self.spin_amount.setStyleSheet(f"QDoubleSpinBox {{ font-size: 22px; font-weight: bold; min-height: 45px; padding: 5px; border: 2px solid #bdc3c7; border-radius: 6px; background-color: white; color: {color}; }}")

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
        direct_weight_withdrawal = self._is_direct_weight_withdrawal()
        if self.t_type == 'OUT' and self.is_metal and self.chk_assayed.isChecked() and not direct_weight_withdrawal:
            if not self.selected_metal_ids:
                QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins une pièce de métal à retirer.")
                return
        else:
            if self.spin_amount.value() <= 0:
                QMessageBox.warning(self, "Erreur", "Le montant/poids doit être supérieur à zéro.")
                return

        if isinstance(self, QWidget) and not confirm_finance_summary(
            self,
            "Confirmer le mouvement",
            build_cashbox_transaction_summary(self),
        ):
            return

        self.accept()

    def get_data(self):
        base_desc = self.txt_desc.toPlainText().strip()
        curr_code = self.combo_currency.currentText().split('-')[0].strip()
        target_purity = self.default_gold_purity if curr_code in ['OR', 'OC'] else self.default_silver_purity
        if target_purity <= 0: target_purity = 730.0
        direct_weight_withdrawal = self._is_direct_weight_withdrawal(curr_code)

        # 🟢 استخدام id المختار من النافذة بدلاً من القائمة المنسدلة
        data = {
            'location_id': self.combo_loc.currentData(),
            'currency_id': self.combo_currency.currentData(),
            'client_id': self.selected_client_id,
            'desc': base_desc,
            'is_metal': self.is_metal,
            't_type': self.t_type,
            'is_assayed': self.chk_assayed.isChecked(),
            'direct_metal_withdrawal': direct_weight_withdrawal
        }

        if self.t_type == 'OUT' and self.is_metal and data['is_assayed'] and not direct_weight_withdrawal:
            data['selected_metal_ids'] = self.selected_metal_ids
            data['amount'] = self.selected_metal_weight
            return data

        if self.chk_casse.isChecked() and self.is_metal and self.t_type == 'IN':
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
                'is_assayed': self.chk_assayed.isChecked()
            })

        return data
