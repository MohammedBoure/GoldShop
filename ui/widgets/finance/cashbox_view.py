# ui/widgets/finance/cashbox_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QDateEdit,
    QDialog, QTextEdit, QSizePolicy, QCheckBox, QApplication
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

from ui.deferred_loading import defer_initial_load
from ui.widgets.finance.transaction_dialog import TransactionDialog
from ui.widgets.finance.transfer_dialog import TransferDialog

class TransactionDetailsDialog(QDialog):
    def __init__(self, details_html, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Détails de l'opération")
        
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(500, int(screen.width() * 0.90))
        h = min(400, int(screen.height() * 0.50))
        self.setFixedSize(w, h)
        self.setStyleSheet("QDialog { background-color: #ecf0f1; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setHtml(details_html)
        self.text_edit.setStyleSheet("""
            QTextEdit { background-color: #ffffff; border: 2px solid #bdc3c7; border-radius: 8px; font-size: 16px; padding: 15px; color: #2c3e50; }
        """)
        layout.addWidget(self.text_edit)

        btn_close = QPushButton(" Fermer")
        btn_close.setIcon(qta.icon("fa5s.times", color="white"))
        btn_close.setFixedHeight(50)
        btn_close.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 8px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = (screen_geom.height() - self.height()) // 2
        self.move(x, y)


class CompactStatCard(QFrame):
    def __init__(self, title, value, icon_char, color="#007572"):
        super().__init__()
        self.setFixedSize(300, 100) 
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet(f"""
            QFrame {{ background-color: white; border-radius: 10px; border: 1px solid #eef2f5; }}
            QFrame:hover {{ border: 1px solid {color}; background-color: #fcfdfd; }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        
        text_side = QVBoxLayout()
        lbl_title = QLabel(title.upper())
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 10px; font-weight: 700; border:none;")
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 800; border:none;")
        text_side.addWidget(lbl_title)
        text_side.addWidget(self.lbl_value)
        text_side.addStretch()
        
        icon_circle = QLabel(icon_char)
        icon_circle.setFixedSize(45, 45)
        icon_circle.setAlignment(Qt.AlignCenter)
        icon_circle.setStyleSheet(f"background-color: {color}15; border-radius: 22px; font-size: 20px; color: {color}; border:none;")
        
        layout.addLayout(text_side)
        layout.addWidget(icon_circle)


class CashBoxView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        filter_frame = QFrame()
        filter_frame.setStyleSheet("background-color: #f8f9fa; border: 1px solid #dcdde1; border-radius: 6px;")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(10, 5, 10, 5)

        filter_layout.addWidget(QLabel("<b>Afficher pour :</b>"))
        
        self.combo_filter_loc = QComboBox()
        self.combo_filter_loc.setMinimumWidth(150)
        self.combo_filter_loc.currentIndexChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.combo_filter_loc)

        self.combo_filter_curr = QComboBox()
        self.combo_filter_curr.setMinimumWidth(100)
        self.combo_filter_curr.currentIndexChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.combo_filter_curr)

        filter_layout.addStretch()
        
        filter_layout.addWidget(QLabel("Période:"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_from.dateChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.date_from)
        
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self.refresh_all_data)
        filter_layout.addWidget(self.date_to)

        btn_refresh = QPushButton()
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.clicked.connect(self.refresh_all_data)
        filter_layout.addWidget(btn_refresh)

        layout.addWidget(filter_frame)

        stats_container = QWidget(); stats_container.setFixedHeight(110)
        stats_layout = QHBoxLayout(stats_container); stats_layout.setContentsMargins(0,0,0,0)
        
        self.card_balance = CompactStatCard("SOLDE ACTUEL", "---", "💰", "#2980b9")
        self.card_in = CompactStatCard("TOTAL ENTRÉES", "---", "📥", "#27ae60")
        self.card_out = CompactStatCard("TOTAL SORTIES", "---", "📤", "#c0392b")
        
        stats_layout.addWidget(self.card_balance)
        stats_layout.addWidget(self.card_in)
        stats_layout.addWidget(self.card_out)
        layout.addWidget(stats_container)

        action_layout = QHBoxLayout()
        
        btn_in = QPushButton("Encaissement (Entrée)")
        btn_in.setIcon(qta.icon("fa5s.plus", color="white"))
        btn_in.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px;")
        btn_in.clicked.connect(lambda: self.add_manual_transaction('IN'))
        
        btn_out = QPushButton("Décaissement (Sortie)")
        btn_out.setIcon(qta.icon("fa5s.minus", color="white"))
        btn_out.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px;")
        btn_out.clicked.connect(lambda: self.add_manual_transaction('OUT'))
        
        btn_transfer = QPushButton("Transfert Interne")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px;")
        btn_transfer.clicked.connect(self.open_transfer_dialog)

        action_layout.addWidget(btn_in)
        action_layout.addWidget(btn_out)
        action_layout.addWidget(btn_transfer)
        action_layout.addStretch()
        
        layout.addLayout(action_layout)

        self.table = QTableWidget()
        # 🟢 تمت إضافة عمود العميل
        cols = ["ID", "Date", "Type", "Client", "Emplacement", "Devise", "Montant", "Description"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.cellClicked.connect(self.on_row_clicked)
        
        layout.addWidget(self.table)
        defer_initial_load(self, self.load_combos)

    def on_row_clicked(self, row, col):
        data = self.table.item(row, 0).data(Qt.UserRole)
        if data:
            notes = str(data.get('description', '')).strip()
            if not notes: 
                notes = "<i>Aucune note / description disponible pour cette opération.</i>"
            
            type_translation = {
                'SALE': 'Vente', 'DEPOSIT': 'Encaissement', 'WITHDRAWAL': 'Décaissement',
                'EXPENSE': 'Dépense', 'TRANSFER_IN': 'Transfert Reçu', 'TRANSFER_OUT': 'Transfert Envoyé',
                'DEBT_PAYMENT': 'Paiement Client', 'SUPPLIER_PAYMENT': 'Paiement Fournisseur',
                'IN': 'Entrée', 'OUT': 'Sortie'
            }
            raw_type = str(data.get('transaction_type', ''))
            t_type = type_translation.get(raw_type, raw_type)
            amt = float(data.get('amount', 0))
            curr_code = str(data.get('currency_code', ''))
            
            client_str = data.get('client_name') or "Opération Libre"
            
            detail_html = f"""
            <span style='color: #7f8c8d; font-size: 14px;'>Opération ID: <b>{data['id']}</b> | Type: <b>{t_type}</b></span><br>
            <span style='color: #2c3e50; font-size: 14px;'>Client: <b>{client_str}</b></span><br>
            <span style='color: #2980b9; font-size: 16px;'><b>Montant/Poids:</b> {amt:,.3f} {curr_code}</span>
            <hr>
            <span style='color: #d35400; font-weight: bold; font-size: 16px;'>📝 Notes & Détails :</span><br><br>
            <span style='color: #2c3e50; font-size: 16px;'>{notes}</span>
            """
            dlg = TransactionDetailsDialog(detail_html, self)
            dlg.exec()

    def load_combos(self):
        self.combo_filter_loc.blockSignals(True)
        self.combo_filter_loc.clear()
        self.combo_filter_loc.addItem("🌍 Toutes les Sources", 0) 
        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
            for l in locs:
                icon = "🔒" if l['type'] == 'SAFE' else "🖥️"
                self.combo_filter_loc.addItem(f"{icon} {l['name']}", l['id'])
        except: pass
        self.combo_filter_loc.blockSignals(False)

        self.combo_filter_curr.blockSignals(True)
        self.combo_filter_curr.clear()
        self.combo_filter_curr.addItem("💰 Toutes les Devises", 0)
        try:
            currs = self.manager.currencies.get_all_currencies()
            for c in currs:
                self.combo_filter_curr.addItem(c['code'], c)
        except: pass
        self.combo_filter_curr.blockSignals(False)
        
        self.refresh_all_data()

    def refresh_all_data(self):
        loc_id = self.combo_filter_loc.currentData()
        curr_data = self.combo_filter_curr.currentData()
        
        if loc_id is None or curr_data is None: return
        
        is_all_locs = (loc_id == 0)
        is_all_currs = (curr_data == 0)
        
        if is_all_currs:
            self.card_balance.lbl_value.setText("---")
            self.card_in.lbl_value.setText("---")
            self.card_out.lbl_value.setText("---")
        else:
            curr_id = curr_data['id']
            curr_symbol = curr_data['symbol'] or curr_data['code']
            
            if is_all_locs:
                total_bal = 0.0
                locs = self.manager.treasury.get_all_locations(only_active=True)
                for l in locs:
                    total_bal += self.manager.cash_box.get_balance(location_id=l['id'], currency_id=curr_id)
                self.card_balance.lbl_value.setText(f"{total_bal:,.2f} {curr_symbol}")
            else:
                balance = self.manager.cash_box.get_balance(location_id=loc_id, currency_id=curr_id)
                self.card_balance.lbl_value.setText(f"{balance:,.2f} {curr_symbol}")
        
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        
        try:
            loc_map = {l['id']: l['name'] for l in self.manager.treasury.get_all_locations()}
            search_loc_id = None if is_all_locs else loc_id
            trans = self.manager.cash_box.get_history(location_id=search_loc_id, start_date=d_from, end_date=d_to)
            
            self.table.setRowCount(0)
            total_in = 0.0
            total_out = 0.0
            
            for row, t in enumerate(trans):
                if not is_all_currs and t['currency_id'] != curr_data['id']:
                    continue
                    
                self.table.insertRow(self.table.rowCount())
                curr_row = self.table.rowCount() - 1
                
                id_item = QTableWidgetItem(str(t['id']))
                id_item.setData(Qt.UserRole, t)
                self.table.setItem(curr_row, 0, id_item)
                
                self.table.setItem(curr_row, 1, QTableWidgetItem(str(t['transaction_date'])[:16]))
                
                type_translation = {
                    'SALE': 'Vente', 'DEPOSIT': 'Encaissement', 'WITHDRAWAL': 'Décaissement',
                    'EXPENSE': 'Dépense', 'TRANSFER_IN': 'Transfert Reçu', 'TRANSFER_OUT': 'Transfert Envoyé',
                    'DEBT_PAYMENT': 'Paiement Client', 'SUPPLIER_PAYMENT': 'Paiement Fournisseur',
                    'IN': 'Entrée', 'OUT': 'Sortie'
                }
                
                t_type = t['transaction_type']
                t_type_fr = type_translation.get(t_type, t_type) 
                
                typ_item = QTableWidgetItem(t_type_fr)
                amt = float(t['amount'])
                
                if 'IN' in t_type or 'SALE' in t_type or 'DEPOSIT' in t_type:
                    typ_item.setForeground(QColor("green"))
                    if amt > 0: total_in += amt
                elif 'OUT' in t_type or 'WITHDRAWAL' in t_type or 'EXPENSE' in t_type:
                    typ_item.setForeground(QColor("red"))
                    if amt < 0: total_out += abs(amt)
                
                self.table.setItem(curr_row, 2, typ_item)
                
                # 🟢 عرض العميل
                client_name = t.get('client_name') or "-"
                client_item = QTableWidgetItem(client_name)
                client_item.setForeground(QColor("#8e44ad") if client_name != "-" else QColor("#bdc3c7"))
                self.table.setItem(curr_row, 3, client_item)
                
                real_loc_name = loc_map.get(t['location_id'], f"Caisse {t['location_id']}")
                self.table.setItem(curr_row, 4, QTableWidgetItem(real_loc_name))
                self.table.setItem(curr_row, 5, QTableWidgetItem(t.get('currency_code', '')))
                
                amt_item = QTableWidgetItem(f"{amt:,.3f}")
                amt_item.setFont(QFont("Arial", 10, QFont.Bold))
                self.table.setItem(curr_row, 6, amt_item)
                self.table.setItem(curr_row, 7, QTableWidgetItem(t.get('description', '')))

            if not is_all_currs:
                self.card_in.lbl_value.setText(f"{total_in:,.2f} {curr_symbol}")
                self.card_out.lbl_value.setText(f"{total_out:,.2f} {curr_symbol}")
            
        except Exception as e:
            print(f"Error refreshing cashbox view: {e}")

    def _get_fonte_category_id(self):
        try:
            cats = self.manager.expense_categories.get_all()
            for c in cats:
                if 'fonte' in c['name'].lower() or 'perte' in c['name'].lower():
                    return c['id']
            if hasattr(self.manager.expense_categories, 'add_category'):
                return self.manager.expense_categories.add_category("Perte de Fonte")
            if len(cats) > 0: return cats[0]['id']
        except Exception as e: print(f"Erreur Catégorie Fonte: {e}")
        return None

    def add_manual_transaction(self, t_type):
        def_loc = self.combo_filter_loc.currentData()
        def_curr = self.combo_filter_curr.currentData()
        
        def_loc_id = def_loc if def_loc != 0 else None
        def_curr_id = def_curr['id'] if (def_curr and def_curr != 0) else None
        
        dlg = TransactionDialog(self.manager, t_type, def_loc_id, def_curr_id, self)
        if dlg.exec():
            data = dlg.get_data()
            client_id = data.get('client_id') # 🟢 جلب العميل
            
            try:
                # 🟢 1. التعامل مع المخزون الفيزيائي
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
                            for metal_id in selected_ids:
                                self.manager.treasury.consume_metal(metal_id)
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
                    
                    if t_type == 'IN':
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
                            
                    elif t_type == 'OUT':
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
                    final_amount = raw_amount if t_type == 'IN' else -raw_amount
                    trans_type = 'DEPOSIT' if t_type == 'IN' else 'WITHDRAWAL'
                    
                    self.manager.cash_box.add_transaction(
                        location_id=data['location_id'],
                        currency_id=data['currency_id'],
                        amount=final_amount,
                        transaction_type=trans_type,
                        description=data['desc'],
                        client_id=client_id # 🟢 العميل
                    )
                
                self.refresh_all_data()
                
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors de l'enregistrement: {e}")

    def open_transfer_dialog(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            self.refresh_all_data()
