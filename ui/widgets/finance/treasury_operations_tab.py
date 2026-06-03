# ui/widgets/finance/treasury_operations_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, 
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
)
from PySide6.QtCore import Qt, QDate, QSize
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

from ui.deferred_loading import defer_initial_load
from ui.widgets.finance.transaction_dialog import TransactionDialog
from ui.widgets.finance.transfer_dialog import TransferDialog

class TreasuryOperationsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)

        # 1. Header
        lbl_title = QLabel("Opérations Rapides (Caisse & Coffre)")
        lbl_title.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c3e50;")
        layout.addWidget(lbl_title)

        # 2. Action buttons
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(15)
        
        btn_in = QPushButton(" Encaissement (Entrée)")
        btn_in.setIcon(qta.icon("fa5s.arrow-down", color="white"))
        btn_in.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 15px; border-radius: 8px; font-size: 16px;")
        btn_in.clicked.connect(lambda: self.execute_transaction('IN'))
        
        btn_out = QPushButton(" Décaissement (Sortie)")
        btn_out.setIcon(qta.icon("fa5s.arrow-up", color="white"))
        btn_out.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; padding: 15px; border-radius: 8px; font-size: 16px;")
        btn_out.clicked.connect(lambda: self.execute_transaction('OUT'))
        
        btn_transfer = QPushButton(" Transfert Interne")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold; padding: 15px; border-radius: 8px; font-size: 16px;")
        btn_transfer.clicked.connect(self.open_transfer_dialog)

        actions_layout.addWidget(btn_in)
        actions_layout.addWidget(btn_out)
        actions_layout.addWidget(btn_transfer)
        
        layout.addLayout(actions_layout)

        # 3. Table for recent history
        lbl_history = QLabel("Historique Récent:")
        lbl_history.setStyleSheet("font-size: 16px; font-weight: bold; color: #34495e; margin-top: 10px;")
        layout.addWidget(lbl_history)

        self.table = QTableWidget()
        # 🟢 إضافة عمود العميل
        cols = ["ID", "Type", "Client", "Emplacement", "Devise", "Montant", "Description", "Date"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setStyleSheet("QTableWidget { font-size: 14px; background-color: white; }")
        layout.addWidget(self.table)

        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.load_recent_history()

    def load_recent_history(self):
        try:
            trans = self.manager.cash_box.get_history()[:50] 
            loc_map = {l['id']: l['name'] for l in self.manager.treasury.get_all_locations()}
            
            self.table.setRowCount(0)
            
            type_translation = {
                'SALE': 'Vente', 'DEPOSIT': 'Encaissement', 'WITHDRAWAL': 'Décaissement',
                'EXPENSE': 'Dépense', 'TRANSFER_IN': 'Transfert Reçu', 'TRANSFER_OUT': 'Transfert Envoyé',
                'DEBT_PAYMENT': 'Paiement Client', 'SUPPLIER_PAYMENT': 'Paiement Fournisseur',
                'IN': 'Entrée', 'OUT': 'Sortie'
            }

            for row, t in enumerate(trans):
                self.table.insertRow(row)
                
                self.table.setItem(row, 0, QTableWidgetItem(str(t['id'])))
                
                t_type = t['transaction_type']
                t_type_fr = type_translation.get(t_type, t_type) 
                typ_item = QTableWidgetItem(t_type_fr)
                amt = float(t['amount'])
                
                if 'IN' in t_type or 'DEPOSIT' in t_type:
                    typ_item.setForeground(QColor("green"))
                elif 'OUT' in t_type or 'WITHDRAWAL' in t_type or 'EXPENSE' in t_type:
                    typ_item.setForeground(QColor("red"))
                elif 'TRANSFER' in t_type:
                    typ_item.setForeground(QColor("blue"))
                    
                self.table.setItem(row, 1, typ_item)
                
                # 🟢 عرض اسم العميل
                client_name = t.get('client_name') or "-"
                self.table.setItem(row, 2, QTableWidgetItem(client_name))
                
                loc_name = loc_map.get(t['location_id'], f"Loc {t['location_id']}")
                self.table.setItem(row, 3, QTableWidgetItem(loc_name))
                self.table.setItem(row, 4, QTableWidgetItem(t.get('currency_code', '')))
                
                amt_item = QTableWidgetItem(f"{abs(amt):,.3f}")
                amt_item.setFont(QFont("Arial", 10, QFont.Bold))
                self.table.setItem(row, 5, amt_item)
                self.table.setItem(row, 6, QTableWidgetItem(t.get('description', '')))
                self.table.setItem(row, 7, QTableWidgetItem(str(t['transaction_date'])[:16]))
        except Exception as e:
            print(f"Error loading history: {e}")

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

    def open_transfer_dialog(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            self.load_recent_history()

    def execute_transaction(self, t_type):
        dlg = TransactionDialog(self.manager, t_type=t_type, parent=self)
        if dlg.exec():
            data = dlg.get_data()
            client_id = data.get('client_id') # 🟢 جلب العميل من النافذة
            
            try:
                if data.get('is_metal'):
                    if t_type == 'IN':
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
                            
                    elif t_type == 'OUT':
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

                # =========================================================
                # 🔵 2. التعامل مع السجل المالي/المحاسبي
                # =========================================================
                if data.get('is_fonte'):
                    brut = data['brut']
                    perte = data['perte']
                    net = data['amount']
                    cat_id = self._get_fonte_category_id()
                    
                    if t_type == 'IN':
                        self.manager.cash_box.add_transaction(
                            location_id=data['location_id'],
                            currency_id=data['currency_id'],
                            amount=brut,
                            transaction_type='DEPOSIT',
                            description=f"{data['desc']} [Entrée Brut]",
                            client_id=client_id # 🟢 إرسال العميل
                        )
                        if perte > 0:
                            exp_desc = f"Perte de Fonte au feu: Brut {brut:.3f}g -> Net {net:.3f}g"
                            new_exp_id = self.manager.expenses.add_expense(
                                perte, cat_id, exp_desc, 'OPERATIONAL', "Atelier", 
                                data['location_id'], data['currency_id']
                            )
                            self.manager.cash_box.add_transaction(
                                location_id=data['location_id'], currency_id=data['currency_id'],
                                amount=-perte, transaction_type='EXPENSE', 
                                description=exp_desc, related_expense_id=new_exp_id,
                                client_id=client_id # 🟢 إرسال العميل هنا أيضاً
                            )
                            
                    elif t_type == 'OUT':
                        self.manager.cash_box.add_transaction(
                            location_id=data['location_id'],
                            currency_id=data['currency_id'],
                            amount=-net,
                            transaction_type='WITHDRAWAL',
                            description=f"{data['desc']} [Sortie Net]",
                            client_id=client_id # 🟢 إرسال العميل
                        )
                        if perte > 0:
                            exp_desc = f"Perte de Fonte au feu: Brut {brut:.3f}g -> Net {net:.3f}g"
                            new_exp_id = self.manager.expenses.add_expense(
                                perte, cat_id, exp_desc, 'OPERATIONAL', "Atelier", 
                                data['location_id'], data['currency_id']
                            )
                            self.manager.cash_box.add_transaction(
                                location_id=data['location_id'], currency_id=data['currency_id'],
                                amount=-perte, transaction_type='EXPENSE', 
                                description=exp_desc, related_expense_id=new_exp_id,
                                client_id=client_id # 🟢 إرسال العميل
                            )
                else:
                    raw_amount = data['amount']
                    final_amount = raw_amount if t_type == 'IN' else -raw_amount
                    trans_type = 'DEPOSIT' if t_type == 'IN' else 'WITHDRAWAL'
                    
                    self.manager.cash_box.add_transaction(
                        location_id=data['location_id'],
                        currency_id=data['currency_id'],
                        amount=final_amount,
                        transaction_type=trans_type,
                        description=data['desc'],
                        client_id=client_id # 🟢 إرسال العميل هنا أيضاً
                    )
                    
                self.load_recent_history()
                QMessageBox.information(self, "Succès", "Opération enregistrée avec succès.")
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors de l'enregistrement: {e}")
