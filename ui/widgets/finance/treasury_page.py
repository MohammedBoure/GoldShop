# ui/widgets/finance/treasury_page.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QDialog, QFormLayout, 
    QComboBox, QDoubleSpinBox, QTextEdit, QMessageBox, QGroupBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

from ui.deferred_loading import defer_initial_load
from ui.widgets.finance.transfer_dialog import TransferDialog
from ui.widgets.finance.transaction_dialog import TransactionDialog

class TreasuryPageView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        
        header_layout = QHBoxLayout()
        title = QLabel("Gestion Globale de la Trésorerie")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50;")
        
        btn_transfer = QPushButton("Nouveau Transfert (تحويل)")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setStyleSheet("background-color: #2980b9; color: white; padding: 8px 15px; font-weight: bold;")
        btn_transfer.clicked.connect(self.open_transfer)
        
        btn_add = QPushButton("Alimentation (إضافة مال)")
        btn_add.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        btn_add.setStyleSheet("background-color: #27ae60; color: white; padding: 8px 15px; font-weight: bold;")
        btn_add.clicked.connect(lambda: self.open_direct_op('IN'))

        btn_sub = QPushButton("Retrait (إنقاص مال)")
        btn_sub.setIcon(qta.icon("fa5s.minus-circle", color="white"))
        btn_sub.setStyleSheet("background-color: #c0392b; color: white; padding: 8px 15px; font-weight: bold;")
        btn_sub.clicked.connect(lambda: self.open_direct_op('OUT'))
        
        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(btn_transfer)
        header_layout.addWidget(btn_add)
        header_layout.addWidget(btn_sub)
        
        layout.addLayout(header_layout)
        
        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setStyleSheet("QTableWidget { font-size: 14px; }")
        
        layout.addWidget(self.table)
        
        btn_refresh = QPushButton("Actualiser les soldes")
        btn_refresh.clicked.connect(self.load_data)
        layout.addWidget(btn_refresh)
        
        defer_initial_load(self, self.load_data)

    def load_data(self):
        data = self.manager.cash_box.get_treasury_status()
        if not data: return
        
        all_currencies = set()
        for loc in data:
            all_currencies.update(loc['balances'].keys())
        sorted_currencies = sorted(list(all_currencies)) 
        
        cols = ["Emplacement", "Type"] + sorted_currencies
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        
        self.table.setRowCount(0)
        
        for row_idx, loc in enumerate(data):
            self.table.insertRow(row_idx)
            
            name_item = QTableWidgetItem(loc['name'])
            name_item.setFont(QFont("Segoe UI", 10, QFont.Bold))
            self.table.setItem(row_idx, 0, name_item)
            
            type_item = QTableWidgetItem("COFFRE" if loc['type'] == 'SAFE' else "CAISSE")
            if loc['type'] == 'SAFE': type_item.setForeground(QColor("#e67e22"))
            else: type_item.setForeground(QColor("#2980b9"))
            self.table.setItem(row_idx, 1, type_item)
            
            for i, curr_code in enumerate(sorted_currencies):
                bal = loc['balances'].get(curr_code, 0.0)
                bal_item = QTableWidgetItem(f"{bal:,.2f}")
                bal_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                
                if bal < 0: bal_item.setForeground(QColor("red"))
                elif bal > 0: bal_item.setForeground(QColor("green"))
                
                self.table.setItem(row_idx, 2 + i, bal_item)

    def open_transfer(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            self.load_data()

    def _get_fonte_category_id(self):
        try:
            cats = self.manager.expense_categories.get_all()
            for c in cats:
                if 'fonte' in c['name'].lower() or 'perte' in c['name'].lower():
                    return c['id']
            if hasattr(self.manager.expense_categories, 'add_category'):
                return self.manager.expense_categories.add_category("Perte de Fonte")
            if len(cats) > 0: return cats[0]['id']
        except: pass
        return None

    def _consume_assayed_metals(self, metal_ids):
        for metal_id in metal_ids:
            success, message = self.manager.treasury_metals.consume_metal(metal_id)
            if not success:
                return False, message
        return True, ""

    def open_direct_op(self, op_type):
        dlg = TransactionDialog(self.manager, t_type=op_type, parent=self)
        if dlg.exec():
            data = dlg.get_data()
            client_id = data.get('client_id') # 🟢 جلب العميل
            
            try:
                # 🟢 1. التعامل مع المخزون الفيزيائي
                if data.get('is_metal'):
                    if op_type == 'IN':
                        metal_id = self.manager.treasury.add_treasury_metal(
                            location_id=data['location_id'],
                            currency_id=data['currency_id'],
                            gross_weight=data.get('metal_gross_weight', data.get('amount', 0.0)),
                            loss_weight=data.get('metal_loss_weight', 0.0),
                            purity=data.get('metal_purity', 730.0),
                            is_assayed=data.get('is_assayed', False),
                            description=data.get('desc', 'Entrée manuelle')
                        )
                        if not metal_id:
                            QMessageBox.warning(self, "Erreur", "Erreur lors de l'ajout du métal physique.")
                            return 
                            
                    elif op_type == 'OUT':
                        if data.get('direct_metal_withdrawal'):
                            pass
                        elif data.get('is_assayed'):
                            selected_ids = data.get('selected_metal_ids', [])
                            success, msg = self._consume_assayed_metals(selected_ids)
                            if not success:
                                QMessageBox.warning(self, "Erreur", msg)
                                return
                        else:
                            weight_to_withdraw = data['amount']
                            success, msg = self.manager.treasury.withdraw_unassayed_metal(
                                location_id=data['location_id'],
                                currency_id=data['currency_id'],
                                weight_to_withdraw=weight_to_withdraw
                            )
                            if not success:
                                QMessageBox.warning(self, "Solde Insuffisant", msg)
                                return 

                # 🔵 2. التعامل مع السجل المالي
                if data.get('is_fonte'):
                    brut = data['brut']
                    perte = data['perte']
                    net = data['amount']
                    cat_id = self._get_fonte_category_id()
                    
                    if op_type == 'IN':
                        self.manager.cash_box.add_transaction(
                            location_id=data['location_id'], currency_id=data['currency_id'],
                            amount=brut, transaction_type='DEPOSIT', description=f"{data['desc']} [Entrée Brut]",
                            client_id=client_id # 🟢 العميل
                        )
                        if perte > 0:
                            exp_desc = f"Perte de Fonte: Brut {brut:.3f}g -> Net {net:.3f}g"
                            new_exp_id = self.manager.expenses.add_expense(
                                perte, cat_id, exp_desc, 'OPERATIONAL', "Atelier", 
                                data['location_id'], data['currency_id']
                            )
                            self.manager.cash_box.add_transaction(
                                location_id=data['location_id'], currency_id=data['currency_id'],
                                amount=-perte, transaction_type='EXPENSE', 
                                description=exp_desc, related_expense_id=new_exp_id,
                                client_id=client_id # 🟢 العميل
                            )
                            
                    elif op_type == 'OUT':
                        self.manager.cash_box.add_transaction(
                            location_id=data['location_id'], currency_id=data['currency_id'],
                            amount=-net, transaction_type='WITHDRAWAL', description=f"{data['desc']} [Sortie Net]",
                            client_id=client_id # 🟢 العميل
                        )
                        if perte > 0:
                            exp_desc = f"Perte de Fonte: Brut {brut:.3f}g -> Net {net:.3f}g"
                            new_exp_id = self.manager.expenses.add_expense(
                                perte, cat_id, exp_desc, 'OPERATIONAL', "Atelier", 
                                data['location_id'], data['currency_id']
                            )
                            self.manager.cash_box.add_transaction(
                                location_id=data['location_id'], currency_id=data['currency_id'],
                                amount=-perte, transaction_type='EXPENSE', 
                                description=exp_desc, related_expense_id=new_exp_id,
                                client_id=client_id # 🟢 العميل
                            )
                else:
                    raw_amount = data['amount']
                    final_amount = raw_amount if op_type == 'IN' else -raw_amount
                    trans_type = 'DEPOSIT' if op_type == 'IN' else 'WITHDRAWAL'
                    
                    self.manager.cash_box.add_transaction(
                        location_id=data['location_id'],
                        currency_id=data['currency_id'],
                        amount=final_amount,
                        transaction_type=trans_type,
                        description=data['desc'],
                        client_id=client_id # 🟢 العميل
                    )
                    
                self.load_data()
                
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors de l'enregistrement: {e}")
