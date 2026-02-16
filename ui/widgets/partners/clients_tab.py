# ui/widgets/partners/clients_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QTextEdit, QLabel, QCheckBox, QDialog, QDoubleSpinBox, QDialogButtonBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

# =============================================================================
# Payment Dialog
# =============================================================================
class PaymentDialog(QDialog):
    def __init__(self, client_name, total_debt, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Paiement : {client_name}")
        self.setFixedWidth(400)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # Info Dette
        info_group = QGroupBox("Situation Actuelle")
        info_layout = QVBoxLayout(info_group)
        lbl_info = QLabel(f"Dette Totale : {total_debt:,.2f} DA")
        lbl_info.setStyleSheet("color: #c0392b; font-weight: bold; font-size: 16px;")
        lbl_info.setAlignment(Qt.AlignCenter)
        info_layout.addWidget(lbl_info)
        layout.addWidget(info_group)
        
        # Formulaire
        form_group = QGroupBox("Détails du Paiement")
        form = QFormLayout(form_group)
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")
        self.spin_amount.setValue(total_debt) # Default to full debt
        self.spin_amount.setGroupSeparatorShown(True)
        
        self.txt_notes = QTextEdit()
        self.txt_notes.setPlaceholderText("Mode de paiement, Chèque N°...")
        self.txt_notes.setMaximumHeight(60)
        
        form.addRow("Montant Versé :", self.spin_amount)
        form.addRow("Note / Mémo :", self.txt_notes)
        layout.addWidget(form_group)
        
        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Valider Paiement")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_data(self):
        return self.spin_amount.value(), self.txt_notes.toPlainText()

# =============================================================================
# Clients Tab
# =============================================================================
class ClientsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # --- 1. Tableau ---
        table_layout = QVBoxLayout()
        
        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Rechercher (Nom, Tél)...")
        self.search_input.textChanged.connect(self.filter_table)
        
        self.chk_debt_only = QCheckBox("Créditeurs seulement")
        self.chk_debt_only.setStyleSheet("font-weight: bold; color: #c0392b;")
        self.chk_debt_only.toggled.connect(self.filter_table)
        
        self.btn_refresh = QPushButton("Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_data)
        
        toolbar.addWidget(self.search_input)
        toolbar.addWidget(self.chk_debt_only)
        toolbar.addWidget(self.btn_refresh)
        table_layout.addLayout(toolbar)

        self.table = QTableWidget()
        columns = ["ID", "Nom", "Téléphone", "Adresse", "Dette (DA)", "Actions"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(50)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        # --- 2. Formulaire ---
        form_container = QGroupBox("Fiche Client")
        form_container.setFixedWidth(380)
        form_layout = QVBoxLayout(form_container)
        
        form = QFormLayout()
        form.setVerticalSpacing(15)
        
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Nom complet")
        self.inp_phone = QLineEdit()
        self.inp_phone.setPlaceholderText("05/06/07...")
        self.inp_address = QTextEdit()
        self.inp_address.setMaximumHeight(60)
        self.inp_notes = QTextEdit()
        self.inp_notes.setMaximumHeight(60)
        
        self.lbl_debt = QLabel("0.00 DA")
        self.lbl_debt.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 18px; border: 1px solid #e74c3c; border-radius: 4px; padding: 5px; background-color: #fceceb;")
        self.lbl_debt.setAlignment(Qt.AlignCenter)

        form.addRow("Nom :", self.inp_name)
        form.addRow("Tél :", self.inp_phone)
        form.addRow("Adresse :", self.inp_address)
        form.addRow("Notes :", self.inp_notes)
        form.addRow("Dette Actuelle :", self.lbl_debt)
        
        form_layout.addLayout(form)
        
        self.btn_pay = QPushButton(" Paiement / Versement")
        self.btn_pay.setIcon(qta.icon("fa5s.money-bill-wave", color="white"))
        self.btn_pay.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; font-size: 14px;")
        self.btn_pay.clicked.connect(self.make_payment)
        self.btn_pay.setEnabled(False)
        
        form_layout.addWidget(self.btn_pay)
        form_layout.addSpacing(15)
        
        hbox_btns = QHBoxLayout()
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="#2c3e50"))
        self.btn_save.clicked.connect(self.save_client)
        
        self.btn_clear = QPushButton("Nouveau")
        self.btn_clear.clicked.connect(self.clear_form)
        
        hbox_btns.addWidget(self.btn_save)
        hbox_btns.addWidget(self.btn_clear)
        form_layout.addLayout(hbox_btns)
        
        self.btn_delete = QPushButton("Supprimer")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
        self.btn_delete.setStyleSheet("color: #c0392b;")
        self.btn_delete.clicked.connect(self.delete_client)
        form_layout.addWidget(self.btn_delete)
        
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_container)
        
        self.current_edit_id = None
        self.load_data()

    def load_data(self):
        self.table.setRowCount(0)
        clients = self.manager.clients.get_all_clients()
        
        for row, client in enumerate(clients):
            self.table.insertRow(row)
            
            # ID
            id_item = QTableWidgetItem(str(client['id']))
            id_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 0, id_item)
            
            # Info
            self.table.setItem(row, 1, QTableWidgetItem(client['name']))
            self.table.setItem(row, 2, QTableWidgetItem(client.get('phone', '')))
            self.table.setItem(row, 3, QTableWidgetItem(client.get('address', '')))
            
            # Calcul Dette
            debt = self.manager.clients.get_client_total_debt(client['id'])
            debt_item = QTableWidgetItem(f"{debt:,.2f}")
            debt_item.setForeground(QColor("#c0392b") if debt > 0 else QColor("#27ae60"))
            debt_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 4, debt_item)
            
            # Actions (Bouton Paiement Rapide)
            cell_widget = QWidget()
            layout_btns = QHBoxLayout(cell_widget)
            layout_btns.setContentsMargins(0, 0, 0, 0)
            layout_btns.setAlignment(Qt.AlignCenter)
            
            btn_row_pay = QPushButton()
            btn_row_pay.setIcon(qta.icon("fa5s.hand-holding-usd", color="#27ae60"))
            btn_row_pay.setToolTip("Enregistrer un paiement")
            btn_row_pay.setFixedSize(30, 30)
            btn_row_pay.setStyleSheet("""
                QPushButton { background-color: #e8f5e9; border: 1px solid #a5d6a7; border-radius: 4px; }
                QPushButton:hover { background-color: #c8e6c9; }
            """)
            btn_row_pay.clicked.connect(lambda _, r=row: self.select_and_pay(r))
            
            layout_btns.addWidget(btn_row_pay)
            self.table.setCellWidget(row, 5, cell_widget)
            
            client['current_debt'] = debt
            self.table.item(row, 1).setData(Qt.UserRole, client)
            
        self.filter_table()

    def filter_table(self):
        text = self.search_input.text().lower()
        show_debt_only = self.chk_debt_only.isChecked()
        
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 1)
            data = item.data(Qt.UserRole)
            name = data['name'].lower()
            phone = (data.get('phone') or "").lower()
            debt = data.get('current_debt', 0)
            
            match_text = text in name or text in phone
            match_debt = (debt > 0) if show_debt_only else True
            
            self.table.setRowHidden(row, not (match_text and match_debt))

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 1).data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.inp_name.setText(data['name'])
            self.inp_phone.setText(data.get('phone', ''))
            self.inp_address.setPlainText(data.get('address', ''))
            self.inp_notes.setPlainText(data.get('notes', ''))
            
            debt = data.get('current_debt', 0)
            self.lbl_debt.setText(f"{debt:,.2f} DA")
            
            self.btn_pay.setEnabled(True)
            self.btn_save.setText("Modifier")

    def select_and_pay(self, row):
        self.table.selectRow(row)
        self.on_table_click()
        self.make_payment()

    def make_payment(self):
        if not self.current_edit_id: return
        
        name = self.inp_name.text()
        
        # --- تصحيح قراءة الدين (إزالة الفراغات والفواصل والعملة) ---
        debt_str = self.lbl_debt.text().replace(" DA", "").replace(",", "").replace(" ", "")
        try:
            total_debt = float(debt_str)
        except:
            total_debt = 0.0
            
        dlg = PaymentDialog(name, total_debt, self)
        if dlg.exec():
            amount, note = dlg.get_data()
            if self.manager.clients.add_payment(self.current_edit_id, amount, note):
                QMessageBox.information(self, "Succès", "Paiement enregistré.")
                self.load_data() 
                self.clear_form() 
            else:
                QMessageBox.warning(self, "Erreur", "Erreur lors de l'enregistrement dans la base de données.")

    def save_client(self):
        name = self.inp_name.text().strip()
        if not name: return
        
        if self.current_edit_id:
            self.manager.clients.update_client(self.current_edit_id, name, 
                                             self.inp_phone.text(), 
                                             self.inp_address.toPlainText(), 
                                             self.inp_notes.toPlainText())
        else:
            self.manager.clients.add_client(name, self.inp_phone.text(), 
                                          self.inp_address.toPlainText(), 
                                          self.inp_notes.toPlainText())
        self.load_data()
        self.clear_form()

    def delete_client(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(self, "Confirmation", 
                                       "Êtes-vous sûr de vouloir supprimer ce client ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.clients.delete_client(self.current_edit_id):
                self.load_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer (dettes ou historique existants).")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.inp_notes.clear()
        self.lbl_debt.setText("0.00 DA")
        self.btn_pay.setEnabled(False)
        self.btn_save.setText("Enregistrer")