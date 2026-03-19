# ui/widgets/finance/customer_wallet_tab.py
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QLabel, QComboBox, QDialog, QDialogButtonBox, 
    QAbstractItemView, QCheckBox, QFrame, QFileDialog, QDateEdit, QScroller
)
from PySide6.QtGui import QTextDocument, QFont, QColor, QDesktopServices, QPageSize, QPageLayout
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtCore import Qt, QUrl, QMarginsF, QDate

import os
import qtawesome as qta
import datetime
import json

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad

class ReceiptGenerator:
    @staticmethod
    def generate_receipt(data, output_path="receipt.pdf"):
        # 🟢 تصنيف العمليات لطباعة الفاتورة
        is_depot   = data['type'] in ['DEPOSIT', 'DEBT_PAYMENT', 'SALE_ACOMPTE']
        
        if data['type'] == 'DEPOSIT': type_text = 'DÉPÔT (Amanat)'
        elif data['type'] == 'DEBT_PAYMENT': type_text = 'RÈGLEMENT DETTE'
        elif data['type'] == 'SALE_ACOMPTE': type_text = 'ACOMPTE VENTE'
        else: type_text = 'RETRAIT'

        doc_title  = "Bon de Dépôt" if is_depot else "Bon de Retrait"
        color      = "#1a6e45" if is_depot else "#9b1c1c"
        bg_color   = "#e8f5ee" if is_depot else "#fdecea"

        config = {"shop_name": "Nom de l'Entreprise", "shop_address": "", "shop_phone": "", "shop_rc": "", "shop_nif": ""}
        if os.path.exists("config.json"):
            try:
                with open("config.json", 'r', encoding='utf-8') as f: config.update(json.load(f))
            except: pass

        balances_html = ""
        if data['balances']:
            for b in data['balances']:
                balances_html += f"<tr><td style='padding: 8px; border-bottom: 1px dashed #dde1e8; color: #5a6472; font-size: 12px; font-weight: bold;'>{b['code']}</td><td style='padding: 8px; border-bottom: 1px dashed #dde1e8; text-align: right; color: #1a3a6e; font-size: 14px; font-weight: bold;'>{b['amount']}</td></tr>"
        else: balances_html = '<tr><td colspan="2" style="padding: 8px; color: #99a3af; text-align: center; font-style: italic;">Aucun solde actif</td></tr>'

        notes_html = f"<br><table width='100%' style='margin-top: 10px; border-top: 1px dashed #dde1e8;'><tr><td style='padding-top: 10px; font-size: 11px; color: #5a6472; font-weight: bold;'>Notes / Motif:</td></tr><tr><td style='font-size: 12px; color: #5a6472; font-style: italic;'>{data['notes']}</td></tr></table>" if data.get('notes') else ""

        html = f"""
        <html><head><meta charset="utf-8"></head><body style="font-family: Arial, sans-serif; padding: 20px; color: #0f1923;">
        <table width="100%" cellpadding="0" cellspacing="0" style="border-bottom: 1px solid #dde1e8; margin-bottom: 15px;">
            <tr>
                <td width="60%" style="padding-bottom: 15px;">
                    <div style="font-size: 22px; font-weight: bold; color: #0f1923;">{config.get('shop_name', 'Nom de l\'Entreprise')}</div>
                    <div style="font-size: 11px; color: #5a6472; margin-top: 5px;">{config.get('shop_address', '')}<br>Tél: {config.get('shop_phone', '')} | RC: {config.get('shop_rc', '')}</div>
                </td>
                <td width="40%" style="text-align: right; vertical-align: top; padding-bottom: 15px;">
                    <div style="font-size: 18px; font-weight: bold; color: #0f1923; text-transform: uppercase;">{doc_title}</div>
                    <div style="font-size: 11px; color: #5a6472; margin-top: 8px;">N° {datetime.datetime.now().strftime('%y%m%d%H%M')}<br>{datetime.datetime.now().strftime('%d/%m/%Y %H:%M')}</div>
                </td>
            </tr>
        </table>
        <table width="100%" cellpadding="15" cellspacing="10" style="margin-left: -10px; margin-bottom: 20px;">
            <tr>
                <td width="50%" style="background-color: #f7f8fa; border: 1px solid #dde1e8; border-radius: 6px; vertical-align: top;">
                    <div style="font-size: 10px; font-weight: bold; color: #5a6472; text-transform: uppercase; border-bottom: 1px solid #dde1e8; padding-bottom: 5px; margin-bottom: 10px;">Informations Client</div>
                    <table width="100%"><tr><td style="font-size: 12px; color: #5a6472; padding-bottom: 5px;">Nom :</td><td style="font-size: 12px; font-weight: bold; color: #0f1923; text-align: right; padding-bottom: 5px;">{data['customer_name']}</td></tr><tr><td style="font-size: 12px; color: #5a6472;">Téléphone :</td><td style="font-size: 12px; font-weight: bold; color: #0f1923; text-align: right;">{data.get('phone', 'N/A')}</td></tr></table>
                </td>
                <td width="50%" style="background-color: #e8eef5; border: 1px solid #b8c8e0; border-radius: 6px; vertical-align: top;">
                    <div style="font-size: 10px; font-weight: bold; color: #1a3a6e; text-transform: uppercase; border-bottom: 1px solid #c0d4e8; padding-bottom: 5px; margin-bottom: 10px;">Détails de l'Opération</div>
                    <table width="100%"><tr><td style="font-size: 12px; color: #5a6472;">Type :</td><td style="text-align: right;"><span style="background-color: {bg_color}; color: {color}; padding: 3px 8px; border-radius: 10px; font-size: 11px; font-weight: bold;">{type_text}</span></td></tr></table>
                    <div style="background-color: {bg_color}; padding: 15px; text-align: center; border-radius: 5px; margin-top: 15px;"><div style="font-size: 10px; color: {color}; text-transform: uppercase; margin-bottom: 5px;">Montant de l'opération</div><div style="font-size: 24px; font-weight: bold; color: {color};">{data['amount']}</div></div>
                    {notes_html}
                </td>
            </tr>
        </table>
        <table width="100%" cellpadding="15" style="background-color: #f7f8fa; border: 1px solid #dde1e8; border-radius: 6px; margin-bottom: 30px;">
            <tr><td><div style="font-size: 10px; font-weight: bold; color: #5a6472; text-transform: uppercase; border-bottom: 1px solid #dde1e8; padding-bottom: 5px; margin-bottom: 10px;">Situation Actuelle (Soldes du Client)</div><table width="100%" cellspacing="0">{balances_html}</table></td></tr>
        </table>
        </body></html>
        """
        document = QTextDocument()
        document.setHtml(html)
        printer = QPrinter()
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setPageSize(QPageSize(QPageSize.A5))
        printer.setPageOrientation(QPageLayout.Portrait)
        printer.setOutputFileName(output_path)
        printer.setPageMargins(QMarginsF(12, 12, 12, 12))
        document.setPageSize(printer.pageRect(QPrinter.DevicePixel).size())
        document.print_(printer)
        return output_path

class TransactionDialog(QDialog):
    def __init__(self, action_type, locations, currencies, parent=None):
        super().__init__(parent)
        self.action_type = action_type 
        
        if action_type == 'DEPOSIT':
            self.setWindowTitle("Nouveau Dépôt (Amanat)")
            color = "#27ae60"
            btn_title = "✅ Confirmer le Dépôt"
        else:
            self.setWindowTitle("Retrait de Fonds (Amanat)")
            color = "#c0392b"
            btn_title = "✅ Confirmer le Retrait"
            
        self.setFixedWidth(450)
        self.setStyleSheet(f"QDialog {{ border-top: 5px solid {color}; background-color: white; }}")
        
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setVerticalSpacing(15)
        
        input_style = "font-size: 16px; padding: 5px 10px; border: 1px solid #bdc3c7; border-radius: 4px;"
        lbl_style = "font-size: 15px; font-weight: bold; color: #2c3e50;"
        
        amt_layout = QHBoxLayout()
        self.inp_amount = QLineEdit()
        self.inp_amount.setFixedHeight(40)
        self.inp_amount.setStyleSheet(input_style)
        self.inp_amount.setPlaceholderText("0.00")
        btn_numpad = QPushButton("🔢")
        btn_numpad.setFixedSize(40, 40)
        btn_numpad.clicked.connect(self.open_numpad)
        amt_layout.addWidget(self.inp_amount)
        amt_layout.addWidget(btn_numpad)
        
        self.combo_currency = QComboBox()
        self.combo_currency.setFixedHeight(40)
        self.combo_currency.setStyleSheet(input_style)
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])
            
        self.combo_source = QComboBox()
        self.combo_source.setFixedHeight(40)
        self.combo_source.setStyleSheet(input_style)
        for loc in locations:
            icon = "fa5s.cash-register" if loc['type'] == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon), loc['name'], loc['id'])
            
        notes_layout = QHBoxLayout()
        self.inp_notes = QLineEdit()
        self.inp_notes.setFixedHeight(40)
        self.inp_notes.setStyleSheet(input_style)
        self.inp_notes.setPlaceholderText("Raison ou note...")
        btn_kb = QPushButton("⌨️")
        btn_kb.setFixedSize(40, 40)
        btn_kb.clicked.connect(self.open_keyboard)
        notes_layout.addWidget(self.inp_notes)
        notes_layout.addWidget(btn_kb)
        
        form.addRow(QLabel("Montant / Poids:", styleSheet=lbl_style), amt_layout)
        form.addRow(QLabel("Devise / Métal:", styleSheet=lbl_style), self.combo_currency)
        
        self.chk_apply_caisse = QCheckBox("Répercuter sur la caisse/coffre ?")
        self.chk_apply_caisse.setStyleSheet("font-size: 14px; font-weight: bold; color: #34495e;")
        self.chk_apply_caisse.setChecked(True)
        self.chk_apply_caisse.toggled.connect(self.combo_source.setEnabled)
        
        form.addRow(self.chk_apply_caisse)
        form.addRow(QLabel("Caisse / Coffre:", styleSheet=lbl_style), self.combo_source)
        form.addRow(QLabel("Notes:", styleSheet=lbl_style), notes_layout)
        
        layout.addLayout(form)
        
        btn_box = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedHeight(45)
        btn_cancel.setStyleSheet("background-color: white; border: 1px solid #bdc3c7; border-radius: 4px; font-size: 15px; font-weight: bold; color: #7f8c8d;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_confirm = QPushButton(btn_title)
        btn_confirm.setFixedHeight(45)
        btn_confirm.setStyleSheet(f"background-color: {color}; border-radius: 4px; font-size: 15px; font-weight: bold; color: white;")
        btn_confirm.clicked.connect(self.accept)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_confirm)
        layout.addLayout(btn_box)

    def open_numpad(self):
        pad = VirtualNumpad("Saisir le Montant", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted and pad.get_value():
            self.inp_amount.setText(pad.get_value())

    def open_keyboard(self):
        self.inp_notes.setFocus()
        if not hasattr(self, 'vkb') or self.vkb is None:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def get_data(self):
        try: amount = float(self.inp_amount.text())
        except ValueError: amount = 0.0
        return {
            'amount': amount,
            'currency_id': self.combo_currency.currentData(),
            'notes': self.inp_notes.text().strip(),
            'apply_caisse': self.chk_apply_caisse.isChecked(),
            'location_id': self.combo_source.currentData()
        }

class CustomerWalletTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.selected_customer_id = None
        self.all_customers_data = []
        self.init_ui()

    def create_hybrid_input(self, placeholder, is_numeric=False):
        container = QWidget()
        lay = QHBoxLayout(container)
        lay.setContentsMargins(0,0,0,0)
        lay.setSpacing(5)
        
        inp = QLineEdit()
        inp.setPlaceholderText(placeholder)
        inp.setFixedHeight(45)
        inp.setStyleSheet("font-size: 15px; padding: 5px 10px; border: 1px solid #bdc3c7; border-radius: 6px; background-color: white;")
        
        btn = QPushButton("🔢" if is_numeric else "⌨️")
        btn.setFixedSize(45, 45)
        btn.setStyleSheet("background-color: #ecf0f1; border: 1px solid #bdc3c7; border-radius: 6px; font-size: 16px;")
        
        if is_numeric:
            btn.clicked.connect(lambda: self.open_numpad_for(inp))
        else:
            btn.clicked.connect(lambda: self.open_keyboard_for(inp))
            
        lay.addWidget(inp)
        lay.addWidget(btn)
        return container, inp

    def open_keyboard_for(self, line_edit):
        line_edit.setFocus()
        if not hasattr(self, 'vkb') or self.vkb is None:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()
        
    def open_numpad_for(self, line_edit):
        pad = VirtualNumpad("Saisie Numérique", allow_decimal=False, parent=self)
        if pad.exec() == QDialog.Accepted: line_edit.setText(pad.get_value())

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)

        left_panel = QFrame()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0,0,0,0)
        
        search_layout = QHBoxLayout()
        search_cont, self.inp_search = self.create_hybrid_input("🔍 Rechercher un client...")
        self.inp_search.textChanged.connect(self.filter_customers)
        
        btn_refresh = QPushButton()
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.setFixedSize(45, 45)
        btn_refresh.setStyleSheet("background-color: white; border: 1px solid #bdc3c7; border-radius: 6px;")
        btn_refresh.clicked.connect(self.load_customers)
        
        search_layout.addWidget(search_cont)
        search_layout.addWidget(btn_refresh)
        left_layout.addLayout(search_layout)

        self.table_customers = QTableWidget(0, 3)
        self.table_customers.setHorizontalHeaderLabels(["Nom du Client", "Tél", "Soldes Actuels"])
        self.table_customers.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_customers.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table_customers.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_customers.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_customers.setAlternatingRowColors(True)
        self.table_customers.verticalHeader().setDefaultSectionSize(55) 
        self.table_customers.setStyleSheet("""
            QTableWidget { font-size: 15px; background-color: white; border: 1px solid #dcdde1; border-radius: 6px;}
            QHeaderView::section { font-size: 14px; font-weight: bold; background-color: #f8f9fa; padding: 10px; border: none; border-bottom: 2px solid #dee2e6;}
            QTableWidget::item { padding: 5px 10px; }
            QTableWidget::item:selected { background-color: #3498db; color: white; }
        """)
        QScroller.grabGesture(self.table_customers.viewport(), QScroller.TouchGesture)
        self.table_customers.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table_customers.clicked.connect(self.on_customer_click)
        left_layout.addWidget(self.table_customers)

        grp_add = QGroupBox("Nouveau Client")
        grp_add.setStyleSheet("QGroupBox { font-size: 14px; font-weight: bold; color: #2c3e50; border: 1px solid #dcdde1; border-radius: 6px; margin-top: 10px;} QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }")
        form_add = QFormLayout(grp_add)
        
        name_cont, self.inp_name = self.create_hybrid_input("Nom complet...")
        phone_cont, self.inp_phone = self.create_hybrid_input("N° Téléphone...", is_numeric=True)
        
        btn_save = QPushButton(" Ajouter Client")
        btn_save.setIcon(qta.icon("fa5s.user-plus", color="white"))
        btn_save.setFixedHeight(45)
        btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 15px; border-radius: 6px;")
        btn_save.clicked.connect(self.add_customer)
        
        form_add.addRow("Nom:", name_cont)
        form_add.addRow("Tél:", phone_cont)
        form_add.addRow(btn_save)
        left_layout.addWidget(grp_add)

        self.right_panel = QFrame()
        self.right_panel.setStyleSheet("QFrame#RightPanel { background-color: #f4f6f9; border: 1px solid #dcdde1; border-radius: 8px; }")
        self.right_panel.setObjectName("RightPanel")
        right_layout = QVBoxLayout(self.right_panel)
        right_layout.setContentsMargins(20, 20, 20, 20)
        right_layout.setSpacing(15)
        
        self.lbl_empty_state = QLabel("Sélectionnez un client dans la liste pour voir ses détails.")
        self.lbl_empty_state.setAlignment(Qt.AlignCenter)
        self.lbl_empty_state.setStyleSheet("font-size: 18px; color: #95a5a6; font-style: italic;")
        right_layout.addWidget(self.lbl_empty_state)
        
        self.details_container = QWidget()
        details_layout = QVBoxLayout(self.details_container)
        details_layout.setContentsMargins(0,0,0,0)
        details_layout.setSpacing(15)
        
        header_frame = QFrame()
        header_frame.setStyleSheet("background-color: white; border-radius: 8px; border: 1px solid #dcdde1;")
        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(15, 15, 15, 15)
        
        info_lay = QVBoxLayout()
        self.lbl_c_name = QLabel()
        self.lbl_c_name.setStyleSheet("font-size: 22px; font-weight: 900; color: #2c3e50;")
        self.lbl_c_phone = QLabel()
        self.lbl_c_phone.setStyleSheet("font-size: 14px; color: #7f8c8d;")
        info_lay.addWidget(self.lbl_c_name)
        info_lay.addWidget(self.lbl_c_phone)
        h_layout.addLayout(info_lay)
        
        h_layout.addStretch()
        self.lbl_c_balances = QLabel()
        self.lbl_c_balances.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_c_balances.setStyleSheet("font-size: 15px; color: #34495e;")
        h_layout.addWidget(self.lbl_c_balances)
        details_layout.addWidget(header_frame)

        actions_lay = QHBoxLayout()
        self.btn_deposit = QPushButton(" DÉPÔT (Mettre en sécurité)")
        self.btn_deposit.setIcon(qta.icon("fa5s.arrow-down", color="white"))
        self.btn_deposit.setFixedHeight(60)
        self.btn_deposit.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        self.btn_deposit.clicked.connect(lambda: self.open_transaction('DEPOSIT'))
        
        self.btn_withdraw = QPushButton(" RETRAIT")
        self.btn_withdraw.setIcon(qta.icon("fa5s.arrow-up", color="white"))
        self.btn_withdraw.setFixedHeight(60)
        self.btn_withdraw.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        self.btn_withdraw.clicked.connect(lambda: self.open_transaction('WITHDRAWAL'))
        
        actions_lay.addWidget(self.btn_deposit)
        actions_lay.addWidget(self.btn_withdraw)
        details_layout.addLayout(actions_lay)

        lbl_hist = QLabel("<b>Historique des Opérations</b>")
        lbl_hist.setStyleSheet("font-size: 16px; color: #2c3e50;")
        details_layout.addWidget(lbl_hist)
        
        filter_lay = QHBoxLayout()
        self.date_from = QDateEdit(QDate.currentDate().addMonths(-1))
        self.date_from.setCalendarPopup(True)
        self.date_from.setFixedHeight(40)
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setFixedHeight(40)
        
        btn_filter = QPushButton(" Filtrer")
        btn_filter.setFixedHeight(40)
        btn_filter.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; border-radius: 4px; padding: 0 15px;")
        btn_filter.clicked.connect(self.load_history)
        
        filter_lay.addWidget(QLabel("Du:"))
        filter_lay.addWidget(self.date_from)
        filter_lay.addWidget(QLabel("Au:"))
        filter_lay.addWidget(self.date_to)
        filter_lay.addWidget(btn_filter)
        filter_lay.addStretch()
        details_layout.addLayout(filter_lay)

        self.table_history = QTableWidget(0, 4)
        self.table_history.setHorizontalHeaderLabels(["Date", "Type", "Montant/Poids", "Notes"])
        self.table_history.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_history.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_history.setAlternatingRowColors(True)
        self.table_history.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_history.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_history.verticalHeader().setDefaultSectionSize(50)
        self.table_history.setStyleSheet("""
            QTableWidget { font-size: 15px; background-color: white; border: 1px solid #dcdde1; border-radius: 6px;}
            QHeaderView::section { font-size: 14px; font-weight: bold; background-color: #f8f9fa; padding: 8px; border: none; border-bottom: 2px solid #dee2e6;}
            QTableWidget::item { padding: 5px; }
        """)
        QScroller.grabGesture(self.table_history.viewport(), QScroller.TouchGesture)
        self.table_history.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        details_layout.addWidget(self.table_history)

        self.btn_print_history = QPushButton(" Générer Bon PDF")
        self.btn_print_history.setIcon(qta.icon("fa5s.file-invoice", color="white"))
        self.btn_print_history.setFixedHeight(45)
        self.btn_print_history.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold; font-size: 15px; border-radius: 6px;")
        self.btn_print_history.clicked.connect(self.print_selected_history)
        self.btn_print_history.setEnabled(False)
        self.table_history.itemSelectionChanged.connect(lambda: self.btn_print_history.setEnabled(len(self.table_history.selectedItems()) > 0))
        details_layout.addWidget(self.btn_print_history)

        right_layout.addWidget(self.details_container)
        self.details_container.setVisible(False) 

        main_layout.addWidget(left_panel, stretch=2)
        main_layout.addWidget(self.right_panel, stretch=3)

        self.load_customers()

    def load_customers(self):
        try:
            self.all_customers_data = self.manager.customers.get_all_customers_with_balances()
            self.filter_customers() 
        except Exception as e: print(f"Error loading customers: {e}")

    def filter_customers(self):
        self.table_customers.setRowCount(0)
        search_text = self.inp_search.text().lower().strip()
        
        row = 0
        for cust in self.all_customers_data:
            if search_text and search_text not in cust['name'].lower(): continue
            self.table_customers.insertRow(row)
            
            name_item = QTableWidgetItem(cust['name'])
            name_item.setData(Qt.UserRole, cust)
            name_item.setFont(QFont("Arial", 12, QFont.Bold))
            self.table_customers.setItem(row, 0, name_item)
            
            self.table_customers.setItem(row, 1, QTableWidgetItem(cust.get('phone', '')))
            
            # 🟢 عرض الأمانات والديون منفصلة تماماً
            amanat_texts = []
            for b in cust.get('amanat', []):
                val = float(b['amount'])
                c, s = b.get('code', ''), b.get('symbol', '')
                amanat_texts.append(f"{val:.3f}g" if c in ['OR', 'ARG'] else f"{val:,.2f}{s}")
                
            debt_texts = []
            for b in cust.get('debts', []):
                val = float(b['amount'])
                c, s = b.get('code', ''), b.get('symbol', '')
                debt_texts.append(f"{val:.3f}g" if c in ['OR', 'ARG'] else f"{val:,.2f}{s}")
                
            display_text = ""
            if amanat_texts: display_text += f"🟢 Amanat: {' | '.join(amanat_texts)}\n"
            if debt_texts: display_text += f"🔴 Dettes: {' | '.join(debt_texts)}"
            
            if not display_text: display_text = "Vide"
                
            bal_item = QTableWidgetItem(display_text.strip())
            bal_item.setFont(QFont("Arial", 10, QFont.Bold))
            self.table_customers.setItem(row, 2, bal_item)
            self.table_customers.setRowHeight(row, 65) # توسيع السطر ليتسع للسطرين
            row += 1

    def on_customer_click(self):
        row = self.table_customers.currentRow()
        if row < 0: return
        
        cust = self.table_customers.item(row, 0).data(Qt.UserRole)
        self.selected_customer_id = cust['id']
        
        self.lbl_empty_state.setVisible(False)
        self.details_container.setVisible(True)
        
        self.lbl_c_name.setText(f"👤 {cust['name']}")
        self.lbl_c_phone.setText(f"📞 {cust.get('phone', 'N/A')}")
        
        # 🟢 تنسيق القائمة الجانبية اليمنى لتعرض التفاصيل بوضوح
        amanat_texts = []
        for b in cust.get('amanat', []):
            val = float(b['amount'])
            c, s = b.get('code', ''), b.get('symbol', '')
            if c == 'OR': amanat_texts.append(f"<b>Or:</b> <span style='color:#27ae60;'>{val:.3f} g</span>")
            elif c == 'ARG': amanat_texts.append(f"<b>Argent:</b> <span style='color:#7f8c8d;'>{val:.3f} g</span>")
            else: amanat_texts.append(f"<b>{c}:</b> <span style='color:#27ae60;'>{val:,.2f} {s}</span>")
            
        debt_texts = []
        for b in cust.get('debts', []):
            val = float(b['amount'])
            c, s = b.get('code', ''), b.get('symbol', '')
            if c == 'OR': debt_texts.append(f"<b>Or:</b> <span style='color:#c0392b;'>{val:.3f} g</span>")
            elif c == 'ARG': debt_texts.append(f"<b>Argent:</b> <span style='color:#7f8c8d;'>{val:.3f} g</span>")
            else: debt_texts.append(f"<b>{c}:</b> <span style='color:#c0392b;'>{val:,.2f} {s}</span>")
            
        amanat_str = "<br>".join(amanat_texts) if amanat_texts else "<i>Aucun dépôt</i>"
        dette_str = "<br>".join(debt_texts) if debt_texts else "<i>Aucune dette</i>"
        
        self.lbl_c_balances.setText(f"<div style='text-align: right; font-size: 14px;'><b>🟢 AMANAT (Dépôts) :</b><br>{amanat_str}<br><br><b>🔴 DETTES (Crédit) :</b><br>{dette_str}</div>")
        
        self.load_history()

    def on_customer_click(self):
        row = self.table_customers.currentRow()
        if row < 0: return
        
        cust = self.table_customers.item(row, 0).data(Qt.UserRole)
        self.selected_customer_id = cust['id']
        
        self.lbl_empty_state.setVisible(False)
        self.details_container.setVisible(True)
        
        self.lbl_c_name.setText(f"👤 {cust['name']}")
        self.lbl_c_phone.setText(f"📞 {cust.get('phone', 'N/A')}")
        
        bal_texts = []
        for b in cust.get('balances', []):
            val = float(b['balance'])
            if val != 0:
                c, s = b.get('code', ''), b.get('symbol', '')
                if c == 'OR': bal_texts.append(f"<b>Or:</b> <span style='color:#d35400;'>{val:.3f} g</span>")
                elif c == 'ARG': bal_texts.append(f"<b>Argent:</b> <span style='color:#7f8c8d;'>{val:.3f} g</span>")
                else: bal_texts.append(f"<b>{c}:</b> <span style='color:#27ae60;'>{val:,.2f} {s}</span>")
                
        self.lbl_c_balances.setText("<br>".join(bal_texts) if bal_texts else "<i>Aucun solde</i>")
        self.load_history()

    def load_history(self):
        self.table_history.setRowCount(0)
        try:
            history = self.manager.customers.get_customer_history(self.selected_customer_id)
            sd, ed = self.date_from.date().toPython(), self.date_to.date().toPython()
            
            row_idx = 0
            for t in history:
                d = t['transaction_date']
                td = d.date() if isinstance(d, datetime.datetime) else datetime.datetime.strptime(str(d)[:10], "%Y-%m-%d").date()
                if not (sd <= td <= ed): continue

                self.table_history.insertRow(row_idx)
                
                di = QTableWidgetItem(d.strftime("%Y-%m-%d %H:%M") if isinstance(d, datetime.datetime) else str(d))
                di.setData(Qt.UserRole, t)
                self.table_history.setItem(row_idx, 0, di)
                
                # 🟢 [جديد] تصنيف وتلوين العمليات 
                ty_val = t['transaction_type']
                if ty_val == 'DEPOSIT':
                    ty_text = "Dépôt (Amanat)"
                    color = "#27ae60" # أخضر
                elif ty_val == 'DEBT_PAYMENT':
                    ty_text = "Règlement Dette"
                    color = "#2980b9" # أزرق
                elif ty_val == 'SALE_ACOMPTE':
                    ty_text = "Acompte Vente"
                    color = "#8e44ad" # بنفسجي
                else:
                    ty_text = "Retrait"
                    color = "#c0392b" # أحمر
                
                ty = QTableWidgetItem(ty_text)
                ty.setForeground(QColor(color))
                ty.setFont(QFont("", -1, QFont.Bold))
                self.table_history.setItem(row_idx, 1, ty)
                
                amt, c, s = float(t['amount']), t.get('currency_code', ''), t.get('currency_symbol', '')
                mi = QTableWidgetItem(f"{amt:.3f} g" if c in ['OR', 'ARG'] else f"{amt:,.2f} {s}")
                mi.setTextAlignment(Qt.AlignCenter)
                mi.setFont(QFont("", -1, QFont.Bold))
                self.table_history.setItem(row_idx, 2, mi)
                
                self.table_history.setItem(row_idx, 3, QTableWidgetItem(t.get('description', '')))
                row_idx += 1
        except Exception as e: print(e)

    def open_transaction(self, action_type):
        locs, currs = [], []
        try:
            if hasattr(self.manager, 'treasury'): locs = self.manager.treasury.get_all_locations(only_active=True)
            if hasattr(self.manager, 'currencies'): currs = self.manager.currencies.get_all_currencies()
        except: pass
        
        dlg = TransactionDialog(action_type, locs, currs, self)
        if dlg.exec():
            data = dlg.get_data()
            if data['amount'] <= 0: return QMessageBox.warning(self, "Erreur", "Montant invalide.")
            
            if self.manager.customers.add_transaction(self.selected_customer_id, action_type, data['amount'], data['currency_id'], data['notes']):
                if data['apply_caisse'] and data['location_id']:
                    try:
                        self.manager.cash_box.add_transaction(
                            location_id=data['location_id'], currency_id=data['currency_id'], amount=data['amount'],
                            transaction_type='DEPOSIT' if action_type == 'DEPOSIT' else 'WITHDRAWAL',
                            description=f"Amanat | {data['notes']}"
                        )
                    except: pass
                self.load_customers()
                for i in range(self.table_customers.rowCount()):
                    if self.table_customers.item(i, 0).data(Qt.UserRole)['id'] == self.selected_customer_id:
                        self.table_customers.selectRow(i); self.on_customer_click(); break
                        
                if QMessageBox.question(self, "PDF", "Générer un Bon PDF ?", QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                    self.print_selected_history() 

    def print_selected_history(self):
        row = self.table_history.currentRow()
        if row < 0: return
        trans = self.table_history.item(row, 0).data(Qt.UserRole)
        cust = next((c for c in self.all_customers_data if c['id'] == self.selected_customer_id), None)
        if not trans or not cust: return

        bals = [{'code': b.get('code',''), 'amount': f"{float(b['balance']):.3f} g" if b.get('code') in ['OR','ARG'] else f"{float(b['balance']):,.2f} {b.get('symbol','')}"} for b in cust.get('balances', []) if float(b['balance']) != 0]
        
        amt = float(trans['amount'])
        c, s = trans.get('currency_code', 'DA'), trans.get('currency_symbol', '')
        fmt_amt = f"{amt:.3f} g" if c in ['OR', 'ARG'] else f"{amt:,.2f} {s}"

        data = {
            'customer_name': cust['name'], 'phone': cust.get('phone', ''),
            'type': trans['transaction_type'], 'amount': fmt_amt, 'currency': '',
            'notes': trans.get('description', ''), 'balances': bals
        }
        
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer PDF", f"Bon_{cust['name']}.pdf", "PDF (*.pdf)")
        if path: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(ReceiptGenerator.generate_receipt(data, path))))

    def add_customer(self):
        name, phone = self.inp_name.text().strip(), self.inp_phone.text().strip()
        if not name: return QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
        if self.manager.customers.add_customer(name, phone):
            self.inp_name.clear(); self.inp_phone.clear()
            self.load_customers()