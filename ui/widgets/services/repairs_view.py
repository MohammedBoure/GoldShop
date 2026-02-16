# ui/widgets/services/repairs_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QDateEdit, QDialog,
    QDialogButtonBox, QCheckBox, QFrame, QRadioButton, QButtonGroup
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor
import qtawesome as qta
import datetime

# ... (SelectArtisanDialog يبقى كما هو) ...
class SelectArtisanDialog(QDialog):
    def __init__(self, artisans, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Envoyer à l'Artisan")
        self.setFixedWidth(300)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sélectionnez l'artisan :"))
        self.combo = QComboBox()
        for art in artisans:
            self.combo.addItem(art['name'], art['id'])
        layout.addWidget(self.combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
    def get_selected_artisan(self):
        return self.combo.currentData()

# ============================================================
# 2. Dialog: Réception de l'Artisan (المعدلة كلياً)
# ============================================================
class ReceiveFromArtisanDialog(QDialog):
    def __init__(self, weight_in, locations, currencies, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Retour de l'Artisan")
        self.setFixedWidth(450)
        self.weight_in = weight_in
        
        layout = QVBoxLayout(self)

        # --- 1. الأوزان ---
        grp_gold = QGroupBox("1. Poids & Différence")
        form_gold = QFormLayout(grp_gold)

        self.lbl_weight_in = QLabel(f"{weight_in:.2f} g")
        self.lbl_weight_in.setStyleSheet("font-weight: bold; color: #7f8c8d;")
        
        self.spin_weight_out = QDoubleSpinBox()
        self.spin_weight_out.setRange(0, 10000); self.spin_weight_out.setDecimals(2); self.spin_weight_out.setSuffix(" g")
        self.spin_weight_out.setValue(weight_in)
        self.spin_weight_out.valueChanged.connect(self.recalculate_all)
        
        self.lbl_diff = QLabel("0.00 g")
        self.lbl_diff.setStyleSheet("font-weight: bold; color: #2980b9;")

        form_gold.addRow("Poids Reçu (Entrée):", self.lbl_weight_in)
        form_gold.addRow("Poids Final (Sortie):", self.spin_weight_out)
        form_gold.addRow("Différence (Or):", self.lbl_diff)
        layout.addWidget(grp_gold)

        # --- 2. خيارات التعامل مع الفرق ---
        grp_action = QGroupBox("2. Traitement de la Différence")
        vbox_action = QVBoxLayout(grp_action)
        
        self.radio_gold_debt = QRadioButton("Enregistrer comme Dette/Crédit OR (Grammes)")
        self.radio_convert_cash = QRadioButton("Convertir en ARGENT (Payer/Déduire en DA)")
        self.radio_gold_debt.setChecked(True)
        
        self.btn_group = QButtonGroup()
        self.btn_group.addButton(self.radio_gold_debt)
        self.btn_group.addButton(self.radio_convert_cash)
        
        self.radio_gold_debt.toggled.connect(self.toggle_gold_mode)
        self.radio_convert_cash.toggled.connect(self.toggle_gold_mode)

        # حقل سعر الغرام (يظهر فقط عند اختيار التحويل للمال)
        self.container_price = QWidget()
        form_price = QFormLayout(self.container_price)
        self.spin_gold_price = QDoubleSpinBox()
        self.spin_gold_price.setRange(0, 1000000); self.spin_gold_price.setSuffix(" DA")
        self.spin_gold_price.setValue(12000) # سعر افتراضي
        self.spin_gold_price.valueChanged.connect(self.recalculate_all)
        form_price.addRow("Prix du Gramme (Calcul):", self.spin_gold_price)
        
        vbox_action.addWidget(self.radio_gold_debt)
        vbox_action.addWidget(self.radio_convert_cash)
        vbox_action.addWidget(self.container_price)
        layout.addWidget(grp_action)

        # --- 3. التكاليف والدفع ---
        grp_money = QGroupBox("3. Paiement Final")
        form_money = QFormLayout(grp_money)

        self.spin_labor_cost = QDoubleSpinBox()
        self.spin_labor_cost.setRange(0, 1000000); self.spin_labor_cost.setSuffix(" DA")
        self.spin_labor_cost.valueChanged.connect(self.recalculate_all)
        
        # عرض القيمة المحسوبة للذهب (إن وجد)
        self.lbl_gold_value = QLabel("0.00 DA")
        
        # المجموع النهائي المستحق
        self.lbl_total_due = QLabel("0.00 DA")
        self.lbl_total_due.setStyleSheet("font-size: 16px; font-weight: bold; color: #c0392b;")

        # خيارات الدفع
        self.chk_pay_now = QCheckBox("Effectuer le paiement maintenant ?")
        self.chk_pay_now.toggled.connect(self.toggle_payment_source)
        
        self.combo_source = QComboBox()
        for loc in locations:
            icon = "fa5s.cash-register" if loc['type'] == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon), f"{loc['name']} ({loc['type']})", loc['id'])
        
        self.combo_currency = QComboBox()
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])

        form_money.addRow("Coût Main d'œuvre:", self.spin_labor_cost)
        form_money.addRow("Valeur de l'Or (Diff):", self.lbl_gold_value)
        form_money.addRow("TOTAL À PAYER/ENREGISTRER:", self.lbl_total_due)
        form_money.addRow(self.chk_pay_now)
        form_money.addRow("Source:", self.combo_source)
        form_money.addRow("Devise:", self.combo_currency)
        
        layout.addWidget(grp_money)

        self.toggle_gold_mode()
        self.toggle_payment_source()
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def toggle_gold_mode(self):
        is_cash_mode = self.radio_convert_cash.isChecked()
        self.container_price.setVisible(is_cash_mode)
        self.recalculate_all()

    def toggle_payment_source(self):
        is_paying = self.chk_pay_now.isChecked()
        self.combo_source.setEnabled(is_paying)
        self.combo_currency.setEnabled(is_paying)

    def recalculate_all(self):
        # 1. حساب فرق الذهب
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        
        sign = "+" if diff > 0 else ""
        color = "#27ae60" if diff > 0 else ("#c0392b" if diff < 0 else "#2980b9")
        self.lbl_diff.setText(f"{sign}{diff:.2f} g")
        self.lbl_diff.setStyleSheet(f"font-weight: bold; color: {color};")

        # 2. حساب القيمة المالية للذهب
        gold_cash_value = 0.0
        if self.radio_convert_cash.isChecked():
            price = self.spin_gold_price.value()
            gold_cash_value = diff * price # يمكن أن يكون سالباً أو موجباً
            self.lbl_gold_value.setText(f"{gold_cash_value:,.2f} DA")
            if gold_cash_value > 0:
                self.lbl_gold_value.setStyleSheet("color: #c0392b;") # علينا دفعه (أحمر)
            else:
                self.lbl_gold_value.setStyleSheet("color: #27ae60;") # سنخصمه (أخضر)
        else:
            self.lbl_gold_value.setText("Enregistré en Or (0.00 DA)")
            self.lbl_gold_value.setStyleSheet("color: #7f8c8d;")

        # 3. حساب المجموع الكلي (حق اليد + قيمة الذهب)
        labor = self.spin_labor_cost.value()
        total = labor + gold_cash_value 
        
        self.lbl_total_due.setText(f"{total:,.2f} DA")

    def get_data(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        is_cash_convert = self.radio_convert_cash.isChecked()
        gold_price = self.spin_gold_price.value() if is_cash_convert else 0
        gold_cash_value = diff * gold_price if is_cash_convert else 0
        labor = self.spin_labor_cost.value()
        total_money = labor + gold_cash_value
        
        return {
            'weight_out': w_out,
            'gold_diff': diff,
            'is_cash_convert': is_cash_convert, # هل حولناه لمال؟
            'gold_cash_value': gold_cash_value, # قيمة الذهب بالمال
            'labor_cost': labor,
            'total_money_due': total_money, # المبلغ الإجمالي النهائي
            'pay_now': self.chk_pay_now.isChecked(),
            'source_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData()
        }

# ... (EditRepairDialog يبقى كما هو) ...
class EditRepairDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Modifier Réparation #{data['id']}")
        self.setFixedWidth(400)
        
        layout = QFormLayout(self)
        
        self.inp_client = QLineEdit(data.get('client_name', ''))
        self.inp_phone = QLineEdit(data.get('client_phone', ''))
        self.inp_desc = QLineEdit(data.get('item_description', ''))
        
        self.spin_w_in = QDoubleSpinBox()
        self.spin_w_in.setRange(0, 10000); self.spin_w_in.setDecimals(2); self.spin_w_in.setSuffix(" g")
        self.spin_w_in.setValue(float(data.get('weight_in', 0)))
        
        self.spin_w_out = QDoubleSpinBox()
        self.spin_w_out.setRange(0, 10000); self.spin_w_out.setDecimals(2); self.spin_w_out.setSuffix(" g")
        self.spin_w_out.setValue(float(data.get('weight_out', 0) or 0))
        
        self.spin_labor = QDoubleSpinBox()
        self.spin_labor.setRange(0, 1000000); self.spin_labor.setSuffix(" DA")
        self.spin_labor.setValue(float(data.get('labor_cost', 0) or 0))
        
        self.spin_price = QDoubleSpinBox()
        self.spin_price.setRange(0, 1000000); self.spin_price.setSuffix(" DA")
        self.spin_price.setValue(float(data.get('client_price', 0)))

        layout.addRow("Client:", self.inp_client)
        layout.addRow("Téléphone:", self.inp_phone)
        layout.addRow("Description:", self.inp_desc)
        layout.addRow("Poids Entrée (g):", self.spin_w_in)
        layout.addRow("Poids Sortie (g):", self.spin_w_out)
        layout.addRow("Coût Artisan (DA):", self.spin_labor)
        layout.addRow("Prix Client (DA):", self.spin_price)
        
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_data(self):
        return (
            self.inp_client.text(), self.inp_phone.text(), self.inp_desc.text(),
            self.spin_w_in.value(), self.spin_w_out.value(), 
            self.spin_labor.value(), self.spin_price.value()
        )

# ============================================================
# RepairsView Class
# ============================================================
class RepairsView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    # ... (init_ui, load_data, add_repair, action_edit_repair, action_send_to_artisan كما هي) ...
    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()
        toolbar = QHBoxLayout()
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Recherche...")
        self.search_input.textChanged.connect(self.filter_table)
        
        self.chk_history = QCheckBox("Historique")
        self.chk_history.stateChanged.connect(self.load_data)
        
        self.btn_send = QPushButton("Envoyer Artisan")
        self.btn_send.setIcon(qta.icon("fa5s.shipping-fast", color="#2980b9"))
        self.btn_send.clicked.connect(self.action_send_to_artisan)
        
        self.btn_receive = QPushButton("Recevoir Artisan")
        self.btn_receive.setIcon(qta.icon("fa5s.box-open", color="#27ae60"))
        self.btn_receive.clicked.connect(self.action_receive_from_artisan)
        
        self.btn_deliver = QPushButton("Livrer Client")
        self.btn_deliver.setIcon(qta.icon("fa5s.check-double", color="#8e44ad"))
        self.btn_deliver.clicked.connect(self.action_deliver_to_client)

        self.btn_edit = QPushButton("Modifier")
        self.btn_edit.setIcon(qta.icon("fa5s.edit", color="#f39c12"))
        self.btn_edit.clicked.connect(self.action_edit_repair)

        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_data)

        toolbar.addWidget(self.search_input)
        toolbar.addWidget(self.chk_history)
        toolbar.addWidget(self.btn_send)
        toolbar.addWidget(self.btn_receive)
        toolbar.addWidget(self.btn_deliver)
        toolbar.addWidget(self.btn_edit)
        toolbar.addWidget(self.btn_refresh)
        
        table_layout.addLayout(toolbar)

        self.table = QTableWidget()
        cols = ["ID", "Client", "Article", "Reçu le", "Poids In", "Statut", "Lieu", "Artisan"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        form_wrapper = QGroupBox("Nouvelle Réparation")
        form_wrapper.setFixedWidth(350)
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        self.inp_client_name = QLineEdit()
        self.inp_client_phone = QLineEdit()
        self.inp_item_desc = QLineEdit()
        self.spin_weight_in = QDoubleSpinBox()
        self.spin_weight_in.setRange(0, 10000); self.spin_weight_in.setDecimals(2); self.spin_weight_in.setSuffix(" g")
        self.spin_client_price = QDoubleSpinBox()
        self.spin_client_price.setRange(0, 1000000); self.spin_client_price.setSuffix(" DA")
        self.date_delivery = QDateEdit()
        self.date_delivery.setDate(QDate.currentDate().addDays(3))
        self.date_delivery.setCalendarPopup(True)

        form.addRow("Client:", self.inp_client_name)
        form.addRow("Téléphone:", self.inp_client_phone)
        form.addRow("Article:", self.inp_item_desc)
        form.addRow("Poids Reçu:", self.spin_weight_in)
        form.addRow("Prix Client:", self.spin_client_price)
        form.addRow("Date Prévue:", self.date_delivery)
        
        form_layout.addLayout(form)
        
        self.btn_add = QPushButton("Créer Réparation")
        self.btn_add.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        self.btn_add.setProperty("class", "btn_primary")
        self.btn_add.clicked.connect(self.add_repair)
        self.btn_clear = QPushButton("Annuler")
        self.btn_clear.clicked.connect(self.clear_form)
        
        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_add)
        form_layout.addWidget(self.btn_clear)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_wrapper)

        self.load_data()

    def load_data(self):
        self.table.setRowCount(0)
        filter_status = 'Active' 
        if self.chk_history.isChecked(): filter_status = None

        repairs = self.manager.repairs.get_all_repairs(status_filter=filter_status)
        for row, rep in enumerate(repairs):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(rep['id'])))
            self.table.setItem(row, 1, QTableWidgetItem(rep['client_name']))
            self.table.setItem(row, 2, QTableWidgetItem(rep['item_description']))
            date_recv = rep['received_date']
            if isinstance(date_recv, datetime.datetime): date_recv = date_recv.strftime("%Y-%m-%d")
            self.table.setItem(row, 3, QTableWidgetItem(str(date_recv)))
            self.table.setItem(row, 4, QTableWidgetItem(f"{rep['weight_in']:.2f}"))
            
            status = rep['status']
            item_status = QTableWidgetItem(status)
            if status == 'Received': item_status.setForeground(QColor("#e67e22"))
            elif status == 'SentToArtisan': item_status.setForeground(QColor("#3498db"))
            elif status == 'Ready': item_status.setForeground(QColor("#27ae60"))
            elif status == 'Delivered': item_status.setForeground(QColor("#7f8c8d"))
            self.table.setItem(row, 5, item_status)
            self.table.setItem(row, 6, QTableWidgetItem(rep.get('current_location', '')))
            self.table.setItem(row, 7, QTableWidgetItem(rep.get('artisan_name', '-')))
            self.table.item(row, 0).setData(Qt.UserRole, rep)
        self.update_buttons_state()

    def add_repair(self):
        client = self.inp_client_name.text().strip()
        phone = self.inp_client_phone.text().strip()
        desc = self.inp_item_desc.text().strip()
        w_in = self.spin_weight_in.value()
        price = self.spin_client_price.value()
        date_del = self.date_delivery.date().toPython()
        
        if not client or not desc:
            QMessageBox.warning(self, "Attention", "Nom et description obligatoires.")
            return

        new_id = self.manager.repairs.add_repair(client, desc, phone, w_in, price, date_del)
        if new_id:
            QMessageBox.information(self, "Succès", "Ajouté.")
            self.clear_form()
            self.load_data()
    
    def action_edit_repair(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        dlg = EditRepairDialog(data, self)
        if dlg.exec():
            name, phone, desc, w_in, w_out, labor, price = dlg.get_data()
            success = self.manager.repairs.update_repair(data['id'], name, phone, desc, w_in, w_out, labor, price)
            if success:
                self.load_data()
                QMessageBox.information(self, "Succès", "Mise à jour effectuée.")

    def action_send_to_artisan(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        artisans = self.manager.suppliers.get_all_suppliers()
        dlg = SelectArtisanDialog(artisans, self)
        if dlg.exec():
            artisan_id = dlg.get_selected_artisan()
            if artisan_id:
                if self.manager.repairs.send_to_artisan(data['id'], artisan_id):
                    self.load_data()
                    QMessageBox.information(self, "Succès", "Envoyé.")

    def action_receive_from_artisan(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        repair_id = data['id']
        artisan_id = data.get('artisan_id')
        artisan_name = data.get('artisan_name', 'Artisan')
        w_in = float(data.get('weight_in', 0))
        
        locations = self.manager.treasury.get_all_locations(only_active=True)
        currencies = self.manager.currencies.get_all_currencies()
        
        dlg = ReceiveFromArtisanDialog(w_in, locations, currencies, self)
        if dlg.exec():
            res = dlg.get_data()
            w_out = res['weight_out']
            gold_diff = res['gold_diff']
            
            is_cash_convert = res['is_cash_convert']
            gold_cash_value = res['gold_cash_value'] # قيمة الذهب بالمال
            labor_cost = res['labor_cost'] # حق اليد
            
            total_money_due = res['total_money_due'] # المجموع (يد + ذهب)
            
            # 1. تحديث حالة التصليح
            if self.manager.repairs.receive_from_artisan(repair_id, w_out, labor_cost):
                
                # 2. معالجة فرق الذهب
                if gold_diff != 0 and artisan_id:
                    if is_cash_convert:
                        # تحويل الذهب لمال
                        # إذا الفرق موجب (هو أضاف ذهب) -> نشتري منه -> PURCHASE MONEY
                        # إذا الفرق سالب (هو أخذ ذهب) -> يشتري منا -> PAYMENT MONEY (أو خصم)
                        
                        desc_gold = f"Achat Or {gold_diff:+.2f}g (Rép #{repair_id})"
                        
                        # نسجل القيمة المالية للذهب في حسابه
                        # gold_cash_value موجب يعني له، سالب يعني عليه
                        if gold_cash_value > 0:
                            self.manager.suppliers.add_flexible_transaction(
                                artisan_id, "CREDIT", "MONEY", gold_cash_value, 0, desc_gold
                            )
                        else:
                            self.manager.suppliers.add_flexible_transaction(
                                artisan_id, "DEBIT", "MONEY", abs(gold_cash_value), 0, desc_gold
                            )
                            
                    else:
                        # الطريقة القديمة: تسجيل كدين ذهب
                        if gold_diff > 0:
                            self.manager.suppliers.add_flexible_transaction(
                                artisan_id, "CREDIT", "GOLD", 0, gold_diff, f"Or ajouté (Rép #{repair_id})"
                            )
                        else:
                            self.manager.suppliers.add_flexible_transaction(
                                artisan_id, "DEBIT", "GOLD", 0, abs(gold_diff), f"Or perdu/gardé (Rép #{repair_id})"
                            )

                # 3. معالجة تكلفة اليد (المال)
                if labor_cost > 0 and artisan_id:
                    self.manager.suppliers.add_flexible_transaction(
                        artisan_id, "CREDIT", "MONEY", labor_cost, 0, f"Main d'œuvre (Rép #{repair_id})"
                    )

                # 4. الدفع الفوري (Pay Now)
                # ندفع المبلغ الإجمالي (total_money_due) الذي يشمل اليد + الذهب
                if res['pay_now'] and total_money_due > 0:
                    source_id = res['source_id']
                    curr_id = res['currency_id']
                    
                    try:
                        # أ) خصم من الخزنة
                        self.manager.cash_box.add_transaction(
                            location_id=source_id,
                            currency_id=curr_id,
                            amount=-total_money_due, # خروج مال
                            transaction_type='EXPENSE',
                            description=f"Paiement Artisan Total: {artisan_name} (Rép #{repair_id})"
                        )
                        
                        # ب) تسجيل السداد في حساب الحرفي
                        self.manager.suppliers.add_flexible_transaction(
                            artisan_id, "DEBIT", "MONEY", total_money_due, 0, 
                            f"Paiement immédiat Total (Rép #{repair_id})"
                        )
                        QMessageBox.information(self, "Paiement", f"Montant payé: {total_money_due:,.2f} DA")
                    except Exception as e:
                        QMessageBox.critical(self, "Erreur", f"Erreur paiement: {e}")

                self.load_data()
                QMessageBox.information(self, "Succès", "Réception validée.")

    def action_deliver_to_client(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        repair_id = data['id']
        client_name = data.get('client_name', 'Client')
        try: client_price = float(data.get('client_price', 0))
        except: client_price = 0.0
        confirm = QMessageBox.question(self, "Livraison", 
            f"Livrer #{repair_id} ?\nMontant : {client_price:,.2f} DA",
            QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.repairs.deliver_to_client(repair_id):
                if client_price > 0:
                    try:
                        self.manager.cash_box.add_transaction(
                            location_id=1, currency_id=1, amount=client_price,
                            transaction_type='SERVICE',
                            description=f"Paiement Réparation #{repair_id}: {client_name}"
                        )
                    except: pass
                self.load_data()
                QMessageBox.information(self, "Succès", "Livré et encaissé.")

    def on_table_click(self):
        self.update_buttons_state()

    def update_buttons_state(self):
        row = self.table.currentRow()
        self.btn_edit.setEnabled(row >= 0)
        if row < 0:
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)
            return
        status = self.table.item(row, 5).text()
        if status == 'Received':
            self.btn_send.setEnabled(True); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)
        elif status == 'SentToArtisan':
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(True); self.btn_deliver.setEnabled(False)
        elif status == 'Ready':
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(True)
        else:
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)

    def filter_table(self):
        text = self.search_input.text().lower()
        for row in range(self.table.rowCount()):
            client = self.table.item(row, 1).text().lower()
            item_id = self.table.item(row, 0).text().lower()
            if text in client or text in item_id:
                self.table.setRowHidden(row, False)
            else:
                self.table.setRowHidden(row, True)

    def clear_form(self):
        self.inp_client_name.clear()
        self.inp_client_phone.clear()
        self.inp_item_desc.clear()
        self.spin_weight_in.setValue(0)
        self.spin_client_price.setValue(0)