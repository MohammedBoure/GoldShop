# ui/widgets/partners/clients_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QTextEdit, QLabel, QCheckBox, QDialog, QDoubleSpinBox, 
    QDialogButtonBox, QComboBox, QSizePolicy
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

# =============================================================================
# Payment Dialog (محدث لدعم تحويل العملات/الذهب وقت السداد)
# =============================================================================
class PaymentDialog(QDialog):
    def __init__(self, manager, client_name, client_id, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.client_id = client_id
        self.setWindowTitle(f"Règlement de Dette : {client_name}")
        self.setFixedWidth(500)
        self.currencies = self.manager.currencies.get_all_currencies()
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # --- 1. وضعية العميل ---
        info_group = QGroupBox("Situation Actuelle du Client")
        info_layout = QVBoxLayout(info_group)
        self.lbl_info = QLabel("Calcul des dettes en cours...")
        self.lbl_info.setStyleSheet("color: #c0392b; font-weight: bold; font-size: 14px;")
        self.lbl_info.setAlignment(Qt.AlignCenter)
        info_layout.addWidget(self.lbl_info)
        layout.addWidget(info_group)
        
        # --- 2. تفاصيل الدين المراد خفضه ---
        form_group = QGroupBox("Dette à Réduire")
        form_layout = QFormLayout(form_group)
        
        self.combo_curr = QComboBox()
        self.combo_curr.currentIndexChanged.connect(self.update_spin_suffix)
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 10000000)
        self.spin_amount.setDecimals(3)
        self.spin_amount.setStyleSheet("font-size: 16px; font-weight: bold; color: #c0392b;")
        self.spin_amount.valueChanged.connect(self.on_amount_changed)
        
        form_layout.addRow("Devise / Métal (Dette):", self.combo_curr)
        form_layout.addRow("Quantité / Montant à réduire:", self.spin_amount)
        layout.addWidget(form_group)

        # --- 3. نظام التحويل للسداد المتقاطع (الجديد) ---
        self.chk_conversion = QCheckBox("🔄 Convertir le paiement (Ex: Payer une dette Or avec du DZD)")
        self.chk_conversion.setStyleSheet("color: #8e44ad; font-weight: bold; font-size: 13px;")
        self.chk_conversion.stateChanged.connect(self.toggle_conversion)
        layout.addWidget(self.chk_conversion)

        self.conv_group = QGroupBox("Détails de l'Encaissement (Caisse)")
        conv_layout = QFormLayout(self.conv_group)
        self.conv_group.setVisible(False)

        self.combo_treasury_curr = QComboBox()
        self.combo_treasury_curr.currentIndexChanged.connect(self.update_treasury_suffix)

        self.spin_rate = QDoubleSpinBox()
        self.spin_rate.setRange(0.01, 10000000)
        self.spin_rate.setDecimals(2)
        self.spin_rate.setValue(12000.0) # سعر افتراضي يمكن تغييره
        self.spin_rate.valueChanged.connect(self.on_amount_changed)

        self.spin_treasury_amount = QDoubleSpinBox()
        self.spin_treasury_amount.setRange(0, 100000000)
        self.spin_treasury_amount.setDecimals(2)
        self.spin_treasury_amount.setStyleSheet("background-color: #e8f8f5; font-size: 16px; font-weight: bold; color: #27ae60;")
        self.spin_treasury_amount.valueChanged.connect(self.on_treasury_amount_changed)

        conv_layout.addRow("Devise Encaissée:", self.combo_treasury_curr)
        conv_layout.addRow("Cours du Jour (Taux):", self.spin_rate)
        conv_layout.addRow("Montant Réel Encaissé:", self.spin_treasury_amount)
        layout.addWidget(self.conv_group)

        # --- 4. الوجهة (الخزينة) ---
        treasury_group = QGroupBox("Destination")
        t_layout = QFormLayout(treasury_group)
        
        self.chk_link = QCheckBox("Verser directement dans la Caisse/Coffre")
        self.chk_link.setChecked(True)
        self.chk_link.setStyleSheet("color: #2980b9; font-weight: bold;")
        self.chk_link.stateChanged.connect(self.toggle_treasury)

        self.combo_loc = QComboBox()
        t_layout.addRow("", self.chk_link)
        t_layout.addRow("Caisse / Coffre:", self.combo_loc)
        layout.addWidget(treasury_group)
        
        self.btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.btn_box.accepted.connect(self.validate_and_accept)
        self.btn_box.rejected.connect(self.reject)
        layout.addWidget(self.btn_box)

        self.load_treasury_data()
        self.load_client_debts()
        self.toggle_treasury()

    def load_client_debts(self):
        try:
            balances = self.manager.clients.get_client_current_balances(self.client_id)
            if not balances:
                self.lbl_info.setText("Ce client n'a aucune dette enregistrée.")
                self.lbl_info.setStyleSheet("color: #27ae60; font-weight: bold; font-size: 14px;")
            else:
                bal_texts = []
                for b in balances:
                    amt = float(b['balance'])
                    if amt != 0:
                        symbol = b.get('symbol', '') or b.get('name', '') 
                        decimals = 3 if symbol.lower() in ['g', 'or'] else 2
                        bal_texts.append(f"{amt:,.{decimals}f} {symbol}")
                
                if bal_texts:
                    self.lbl_info.setText("Dettes: " + " | ".join(bal_texts))
                else:
                    self.lbl_info.setText("Ce client n'a aucune dette enregistrée.")
                    self.lbl_info.setStyleSheet("color: #27ae60; font-weight: bold; font-size: 14px;")
        except Exception as e:
            self.lbl_info.setText("Erreur lors de la lecture des dettes.")

    def update_spin_suffix(self):
        curr_id = self.combo_curr.currentData()
        if not curr_id: return
        curr_info = next((c for c in self.currencies if c['id'] == curr_id), None)
        if curr_info:
            symbol = curr_info.get('symbol', '')
            self.spin_amount.setSuffix(f" {symbol}")
            self.spin_amount.setDecimals(3 if symbol.lower() in ['g', 'or'] else 2)

    def update_treasury_suffix(self):
        curr_id = self.combo_treasury_curr.currentData()
        if not curr_id: return
        curr_info = next((c for c in self.currencies if c['id'] == curr_id), None)
        if curr_info:
            self.spin_treasury_amount.setSuffix(f" {curr_info.get('symbol', '')}")

    def load_treasury_data(self):
        self.combo_loc.clear()
        self.combo_curr.clear()
        self.combo_treasury_curr.clear()
        try:
            for loc in self.manager.treasury.get_all_locations(only_active=True):
                icon = "🔒" if loc['type'] == 'SAFE' else "🖥️"
                self.combo_loc.addItem(f"{icon} {loc['name']}", loc['id'])
            
            for curr in self.currencies:
                name_display = f"{curr['code']} ({curr['symbol']})"
                self.combo_curr.addItem(name_display, curr['id'])
                self.combo_treasury_curr.addItem(name_display, curr['id'])
                
            self.update_spin_suffix()
            self.update_treasury_suffix()
        except Exception as e:
            print(f"Error loading treasury data: {e}")

    def toggle_conversion(self):
        self.conv_group.setVisible(self.chk_conversion.isChecked())
        if self.chk_conversion.isChecked():
            # تعيين افتراضي: دين ذهب والدفع دينار
            for i in range(self.combo_curr.count()):
                if "OR" in self.combo_curr.itemText(i).upper() or "g" in self.combo_curr.itemText(i):
                    self.combo_curr.setCurrentIndex(i)
                    break
            for i in range(self.combo_treasury_curr.count()):
                if "DZD" in self.combo_treasury_curr.itemText(i).upper():
                    self.combo_treasury_curr.setCurrentIndex(i)
                    break

    def toggle_treasury(self):
        self.combo_loc.setEnabled(self.chk_link.isChecked())

    def on_amount_changed(self):
        if not self.chk_conversion.isChecked(): return
        self.spin_treasury_amount.blockSignals(True)
        # حساب كم دينار يدفع مقابل الغرامات التي أراد تخفيضها
        val = self.spin_amount.value() * self.spin_rate.value()
        self.spin_treasury_amount.setValue(val)
        self.spin_treasury_amount.blockSignals(False)

    def on_treasury_amount_changed(self):
        if not self.chk_conversion.isChecked() or self.spin_rate.value() == 0: return
        self.spin_amount.blockSignals(True)
        # حساب كم غرام سيتم خصمها بناءً على الكاش الذي أعطاه العميل
        val = self.spin_treasury_amount.value() / self.spin_rate.value()
        self.spin_amount.setValue(val)
        self.spin_amount.blockSignals(False)

    def validate_and_accept(self):
        if self.spin_amount.value() <= 0:
            QMessageBox.warning(self, "Erreur", "Le montant/poids à réduire doit être supérieur à 0.")
            return
        if self.chk_link.isChecked() and self.combo_loc.currentData() is None:
            QMessageBox.warning(self, "Erreur", "Veuillez sélectionner une caisse ou un coffre.")
            return
        if self.chk_conversion.isChecked() and self.spin_treasury_amount.value() <= 0:
            QMessageBox.warning(self, "Erreur", "Le montant encaissé doit être supérieur à 0.")
            return
        self.accept()

    def get_data(self):
        is_conv = self.chk_conversion.isChecked()
        return {
            'is_conversion': is_conv,
            'debt_amount': self.spin_amount.value(),
            'debt_curr_id': self.combo_curr.currentData(),
            'treasury_amount': self.spin_treasury_amount.value() if is_conv else self.spin_amount.value(),
            'treasury_curr_id': self.combo_treasury_curr.currentData() if is_conv else self.combo_curr.currentData(),
            'rate': self.spin_rate.value() if is_conv else 1,
            'link_treasury': self.chk_link.isChecked(),
            'loc_id': self.combo_loc.currentData()
        }

# =============================================================================
# Main Clients Tab
# =============================================================================
class ClientsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.current_edit_id = None
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()
        
        btn_layout = QHBoxLayout()
        self.btn_refresh = QPushButton(" Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_data)
        
        self.btn_delete = QPushButton(" Supprimer le client")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        self.btn_delete.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.btn_delete.clicked.connect(self.delete_client)
        
        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addWidget(self.btn_delete)
        btn_layout.addStretch()
        table_layout.addLayout(btn_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["ID", "Nom du Client", "Téléphone", "Dette Totale"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        table_layout.addWidget(self.table)

        form_wrapper = QGroupBox("Détails du Client")
        form_wrapper.setFixedWidth(380)
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Nom complet du client")
        self.inp_phone = QLineEdit()
        self.inp_phone.setPlaceholderText("0555...")
        self.inp_address = QTextEdit()
        self.inp_address.setMaximumHeight(50)
        self.inp_notes = QTextEdit()
        self.inp_notes.setMaximumHeight(50)
        
        form.addRow("Nom Complet:", self.inp_name)
        form.addRow("Téléphone:", self.inp_phone)
        form.addRow("Adresse:", self.inp_address)
        form.addRow("Notes:", self.inp_notes)
        form_layout.addLayout(form)
        
        debt_group = QGroupBox("Finances & Dettes")
        debt_group.setStyleSheet("QGroupBox { border: 1px solid #bdc3c7; border-radius: 5px; margin-top: 10px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 3px; }")
        debt_layout = QVBoxLayout(debt_group)
        
        self.lbl_debt = QLabel("0.00 DA")
        self.lbl_debt.setStyleSheet("color: #2c3e50; font-size: 16px; font-weight: bold;")
        self.lbl_debt.setAlignment(Qt.AlignCenter)
        self.lbl_debt.setWordWrap(True)
        
        self.btn_pay = QPushButton(" Effectuer un Règlement")
        self.btn_pay.setIcon(qta.icon("fa5s.hand-holding-usd", color="white"))
        self.btn_pay.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px;")
        self.btn_pay.setEnabled(False)
        self.btn_pay.clicked.connect(self.pay_debt)
        
        debt_layout.addWidget(QLabel("Dette Enregistrée:"))
        debt_layout.addWidget(self.lbl_debt)
        debt_layout.addWidget(self.btn_pay)
        form_layout.addWidget(debt_group)

        actions_box = QHBoxLayout()
        self.btn_save = QPushButton(" Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setStyleSheet("background-color: #2980b9; color: white; padding: 8px; font-weight: bold; border-radius: 5px;")
        self.btn_save.clicked.connect(self.save_client)
        
        self.btn_clear = QPushButton(" Nouveau")
        self.btn_clear.setIcon(qta.icon("fa5s.plus", color="#2c3e50"))
        self.btn_clear.setStyleSheet("padding: 8px; font-weight: bold; border-radius: 5px;")
        self.btn_clear.clicked.connect(self.clear_form)
        
        actions_box.addWidget(self.btn_save)
        actions_box.addWidget(self.btn_clear)
        form_layout.addLayout(actions_box)
        form_layout.addStretch()

        layout.addLayout(table_layout)
        layout.addWidget(form_wrapper)
        
        self.load_data()

    def load_data(self):
        clients = self.manager.clients.get_all_clients()
        self.table.setRowCount(0)
        
        for client in clients:
            row = self.table.rowCount()
            self.table.insertRow(row)
            
            self.table.setItem(row, 0, QTableWidgetItem(str(client['id'])))
            
            item_name = QTableWidgetItem(client['name'])
            item_name.setData(Qt.UserRole, client)
            self.table.setItem(row, 1, item_name)
            
            self.table.setItem(row, 2, QTableWidgetItem(client.get('phone', '')))
            
            try:
                balances = self.manager.clients.get_client_current_balances(client['id'])
            except:
                try: balances = self.manager.clients.get_client_balances(client['id'])
                except: balances = []
            
            bal_texts = []
            for b in balances:
                amt = float(b.get('balance', 0))
                if amt != 0:
                    symbol = b.get('symbol', '') or b.get('name', '')
                    decimals = 3 if symbol.lower() in ['g', 'or'] else 2
                    bal_texts.append(f"{amt:,.{decimals}f} {symbol}")
            
            debt_str = " | ".join(bal_texts) if bal_texts else "0.00 DA"
            item_debt = QTableWidgetItem(debt_str)
            item_debt.setTextAlignment(Qt.AlignCenter)
            item_debt.setForeground(QColor("#c0392b") if bal_texts else QColor("#27ae60"))
            
            self.table.setItem(row, 3, item_debt)

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        
        item = self.table.item(row, 1)
        data = item.data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.inp_name.setText(data.get('name', ''))
            self.inp_phone.setText(data.get('phone', '') or '')
            self.inp_address.setPlainText(data.get('address', '') or '')
            self.inp_notes.setPlainText(data.get('notes', '') or '')
            
            try: balances = self.manager.clients.get_client_current_balances(data['id'])
            except: balances = []
                
            bal_texts = []
            has_debt = False
            
            for b in balances:
                amt = float(b.get('balance', 0))
                if amt != 0: 
                    has_debt = True
                    symbol = b.get('symbol', '') or b.get('name', '')
                    decimals = 3 if symbol.lower() in ['g', 'or'] else 2
                    bal_texts.append(f"{amt:,.{decimals}f} {symbol}")
            
            if has_debt:
                self.lbl_debt.setText(" | ".join(bal_texts))
                self.lbl_debt.setStyleSheet("color: #c0392b; font-size: 16px; font-weight: bold;")
            else:
                self.lbl_debt.setText("Aucune Dette")
                self.lbl_debt.setStyleSheet("color: #27ae60; font-size: 16px; font-weight: bold;")
                
            self.btn_pay.setEnabled(has_debt)
            self.btn_save.setText(" Modifier le Client")

    def pay_debt(self):
        if not self.current_edit_id: return
        row = self.table.currentRow()
        name = self.table.item(row, 1).text()
        
        dlg = PaymentDialog(self.manager, name, self.current_edit_id, self)
        if dlg.exec():
            res = dlg.get_data()
            try:
                # 1. إعداد ملاحظة الدفع
                note_text = "Règlement de dette"
                if res['is_conversion']:
                    note_text += f" (Converti: Encaissement de {res['treasury_amount']:,.2f} avec un cours de {res['rate']:,.2f})"

                # 2. خصم الدين من حساب العميل (بالغرامات أو العملة الأصلية للدين)
                success = self.manager.clients.record_payment(
                    client_id=self.current_edit_id, 
                    amount=res['debt_amount'],
                    currency_id=res['debt_curr_id'], 
                    notes=note_text
                )
                
                # 3. إيداع الأموال الفعلية في الصندوق (DZD في حالة التحويل)
                if success:
                    if res['link_treasury']:
                        self.manager.cash_box.add_transaction(
                            location_id=res['loc_id'],
                            currency_id=res['treasury_curr_id'], # العملة التي دخلت الصندوق فعلاً
                            amount=res['treasury_amount'],       # المبلغ الذي دخل الصندوق فعلاً
                            transaction_type='DEPOSIT',
                            description=f"Règlement Dette Client: {name}" + (" (Conversion)" if res['is_conversion'] else "")
                        )
                    
                    QMessageBox.information(self, "Succès", f"Opération enregistrée avec succès.")
                    self.load_data()
                    self.table.selectRow(row)
                    self.on_table_click() 
                    
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors du paiement: {e}")

    def save_client(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Attention", "Le nom du client est obligatoire.")
            return
        
        if self.current_edit_id:
            self.manager.clients.update_client(self.current_edit_id, name, 
                                             self.inp_phone.text(), 
                                             self.inp_address.toPlainText(), 
                                             self.inp_notes.toPlainText())
            QMessageBox.information(self, "Succès", "Client modifié avec succès.")
        else:
            self.manager.clients.add_client(name, self.inp_phone.text(), 
                                          self.inp_address.toPlainText(), 
                                          self.inp_notes.toPlainText())
            QMessageBox.information(self, "Succès", "Nouveau client ajouté.")
            
        self.load_data()
        self.clear_form()

    def delete_client(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(self, "Confirmation", 
                                       "Êtes-vous sûr de vouloir supprimer ce client ?\n(Impossible s'il a des dettes ou un historique)", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.clients.delete_client(self.current_edit_id):
                self.load_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer. Ce client possède un historique de transactions ou des dettes en cours.")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.inp_notes.clear()
        self.lbl_debt.setText("0.00 DA")
        self.btn_pay.setEnabled(False)
        self.btn_save.setText(" Enregistrer")
        self.table.clearSelection()

    def refresh_data(self):
        self.load_data()