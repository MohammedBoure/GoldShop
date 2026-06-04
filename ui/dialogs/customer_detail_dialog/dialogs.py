# ui/widgets/finance/dialogs.py
"""
Dialogs partagés utilisés par customer_detail_dialog et customer_wallet_tab.
Contient :
  - AddNoteDialog
  - InvoiceItemsDialog
  - PrintChoiceDialog
  - DepositSelectionDialog
  - TransactionDialog
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QFormLayout,
    QMessageBox, QLabel, QComboBox, QDialog, QAbstractItemView,
    QCheckBox, QFrame
)
from PySide6.QtGui import QFont, QColor
from PySide6.QtCore import Qt

import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)


def _deposit_first_value(row, *keys, default=None):
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return default


def _deposit_remaining_amount(row):
    document_type = str(row.get("document_type") or "").strip().upper()
    source_kind = str(row.get("source_kind") or "").strip().upper()
    if document_type == "VERSEMENT" or source_kind == "CLIENT_VERSEMENT":
        value = _deposit_first_value(row, "available_amount", "remaining_amount")
    else:
        value = _deposit_first_value(row, "remaining_amount", "available_amount")
    if value is None:
        total = float(row.get("paid_amount") or row.get("amount") or row.get("total_amount") or 0)
        used = float(row.get("used_amount") or 0)
        value = max(0.0, total - used)
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _deposit_display_label(row):
    date_val = _deposit_first_value(
        row,
        "payment_date",
        "opened_at",
        "created_at",
        "activity_date",
        "date",
    )
    if hasattr(date_val, "strftime"):
        date_str = date_val.strftime("%Y-%m-%d %H:%M")
    elif date_val:
        date_str = str(date_val)
    else:
        date_str = f"Versement #{row.get('id') or '-'}"

    number = str(
        _deposit_first_value(row, "display_number", "document_number", "operation_number", default="")
        or ""
    ).strip()
    if number and number not in date_str:
        date_str = f"{number} - {date_str}"
    if row.get("product_name"):
        date_str += f" ({row['product_name']})"
    return date_str


# ─────────────────────────────────────────────────────────
#  AddNoteDialog
# ─────────────────────────────────────────────────────────

class AddNoteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ajouter une nouvelle note")
        self.resize(450, 180)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLabel { font-size: 14px; font-weight: bold; color: #2c3e50; }
            QLineEdit {
                font-size: 15px; padding: 10px; border-radius: 8px;
                border: 1px solid #bdc3c7; background-color: #f8f9fa;
            }
            QLineEdit:focus { border: 2px solid #3498db; }
        """)
        self.vkb = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        layout.addWidget(QLabel("Saisissez le texte de la nouvelle note :"))

        self.input_note = QLineEdit()
        self.input_note.setPlaceholderText("Ex: Produit sans garantie...")
        layout.addWidget(self.input_note)

        btn_row = QHBoxLayout()

        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet(
            "QPushButton{background-color:#34495e;color:white;border-radius:8px;"
            "padding:10px 15px;font-weight:bold;font-size:13px;}"
            "QPushButton:hover{background-color:#2c3e50;}"
        )
        btn_kb.clicked.connect(self._show_vkb)

        btn_ok = QPushButton(" Confirmer")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setStyleSheet(
            "QPushButton{background-color:#27ae60;color:white;border-radius:8px;"
            "padding:10px 15px;font-weight:bold;font-size:13px;}"
            "QPushButton:hover{background-color:#2ecc71;}"
        )
        btn_ok.clicked.connect(self.accept)

        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet(
            "QPushButton{background-color:#e74c3c;color:white;border-radius:8px;"
            "padding:10px 15px;font-weight:bold;font-size:13px;}"
            "QPushButton:hover{background-color:#c0392b;}"
        )
        btn_cancel.clicked.connect(self.reject)

        btn_row.addWidget(btn_kb)
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def _show_vkb(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def get_text(self):
        return self.input_note.text().strip()


# ─────────────────────────────────────────────────────────
#  InvoiceItemsDialog
# ─────────────────────────────────────────────────────────

class InvoiceItemsDialog(QDialog):
    def __init__(self, sale_details, manager, parent=None):
        super().__init__(parent)
        self.sale_details = sale_details
        self.manager = manager
        self.inputs = []
        self.saved_notes = [""] + self.manager.invoice_notes.get_all_notes()

        self.setWindowTitle("📝 Détails de la Facture")
        self.resize(700, 450)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QComboBox {
                font-size: 14px; padding: 6px; border-radius: 6px;
                border: 1px solid #e0e0e0; background-color: #f8f9fa;
            }
            QComboBox:focus { border: 2px solid #3498db; }
            QComboBox::drop-down { border: none; width: 25px; }
            QTableWidget { border: 1px solid #eee; border-radius: 8px; }
            QHeaderView::section { background-color: #f8f9fa; font-weight: bold; padding: 8px; border: none; }
            QPushButton#btnAddNote {
                background-color: #2ecc71; color: white; font-weight: bold;
                border-radius: 6px; padding: 6px 15px; font-size: 13px;
            }
            QPushButton#btnAddNote:hover { background-color: #27ae60; }
        """)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        header = QHBoxLayout()
        lbl = QLabel(f"Articles pour la Vente #{self.sale_details.get('id', 0):05d}")
        lbl.setStyleSheet("font-size:16px;font-weight:bold;color:#2c3e50;")
        header.addWidget(lbl)
        header.addStretch()

        btn_add_note = QPushButton("➕ Ajouter une nouvelle note")
        btn_add_note.setObjectName("btnAddNote")
        btn_add_note.setCursor(Qt.PointingHandCursor)
        btn_add_note.clicked.connect(self._add_note_to_db)
        header.addWidget(btn_add_note)
        layout.addLayout(header)

        items = self.sale_details.get('items', [])
        self.table = QTableWidget(len(items), 2)
        self.table.setHorizontalHeaderLabels(["Article", "Choisir une note existante"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

        for row, item in enumerate(items):
            item_name = item.get('item_name') or item.get('name') or 'Article'
            cell = QTableWidgetItem(item_name)
            cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, cell)

            combo = QComboBox()
            combo.setEditable(False)
            combo.addItems(self.saved_notes)
            self.table.setCellWidget(row, 1, combo)
            self.inputs.append(combo)
            self.table.setRowHeight(row, 45)

        layout.addWidget(self.table)

        btn_gen = QPushButton(" Générer la Facture")
        btn_gen.setIcon(qta.icon("fa5s.file-pdf", color="white"))
        btn_gen.setFixedHeight(45)
        btn_gen.setCursor(Qt.PointingHandCursor)
        btn_gen.setStyleSheet(
            "QPushButton{background-color:#3498db;color:white;font-weight:bold;"
            "border-radius:8px;font-size:15px;}"
            "QPushButton:hover{background-color:#2980b9;}"
        )
        btn_gen.clicked.connect(self.accept)
        layout.addWidget(btn_gen)

    def _add_note_to_db(self):
        dlg = AddNoteDialog(self)
        if dlg.exec() == QDialog.Accepted:
            new_note = dlg.get_text()
            if new_note:
                if self.manager.invoice_notes.add_note(new_note):
                    QMessageBox.information(self, "Succès", "Note ajoutée avec succès.")
                    self.saved_notes.append(new_note)
                    self.saved_notes.sort()
                    for combo in self.inputs:
                        combo.clear()
                        combo.addItems(self.saved_notes)
                        combo.setCurrentText(new_note)
                else:
                    QMessageBox.warning(self, "Erreur", "Erreur ou note déjà existante.")

    def get_modified_items(self):
        items = self.sale_details.get('items', [])
        result = []
        for row, item in enumerate(items):
            new_item = dict(item)
            new_item['custom_note'] = self.inputs[row].currentText().strip()
            result.append(new_item)
        return result


# ─────────────────────────────────────────────────────────
#  PrintChoiceDialog
# ─────────────────────────────────────────────────────────

class PrintChoiceDialog(QDialog):
    def __init__(self, is_fully_paid, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choix d'impression")
        self.resize(400, 260)
        self.setStyleSheet("""
            QDialog { background-color: white; border-top: 5px solid #2c3e50; }
            QPushButton {
                font-size: 14px; font-weight: bold; border-radius: 6px;
                padding: 12px; color: white; margin-bottom: 5px;
            }
        """)
        self.is_acompte   = True
        self.show_history = True
        self.show_discount = True

        layout = QVBoxLayout(self)

        lbl = QLabel("Veuillez choisir le format d'impression :")
        lbl.setStyleSheet("font-size:16px;font-weight:bold;color:#2c3e50;margin-bottom:10px;")
        layout.addWidget(lbl)

        if is_fully_paid:
            self.chk_remise = QCheckBox("🏷️ Afficher la remise (si applicable)")
            self.chk_remise.setChecked(True)
            self.chk_remise.setStyleSheet("font-size:14px;font-weight:bold;color:#d35400;margin-bottom:10px;")
            layout.addWidget(self.chk_remise)

            btn_hist = QPushButton("📄 Facture Finale (AVEC Historique)")
            btn_hist.setStyleSheet("background-color:#2980b9;")
            btn_hist.setCursor(Qt.PointingHandCursor)
            btn_hist.clicked.connect(lambda: self._choose(False, True))

            btn_no_hist = QPushButton("📄 Facture Finale (SANS Historique)")
            btn_no_hist.setStyleSheet("background-color:#3498db;")
            btn_no_hist.setCursor(Qt.PointingHandCursor)
            btn_no_hist.clicked.connect(lambda: self._choose(False, False))

            layout.addWidget(btn_hist)
            layout.addWidget(btn_no_hist)

            sep = QFrame()
            sep.setFrameShape(QFrame.HLine)
            sep.setStyleSheet("color:#bdc3c7;margin:5px 0;")
            layout.addWidget(sep)

        btn_vers = QPushButton("🧾 Bon de Versement")
        btn_vers.setStyleSheet("background-color:#27ae60;")
        btn_vers.setCursor(Qt.PointingHandCursor)
        btn_vers.clicked.connect(lambda: self._choose(True, True))
        layout.addWidget(btn_vers)

        layout.addStretch()

        btn_cancel = QPushButton("❌ Annuler")
        btn_cancel.setStyleSheet("background-color:#e74c3c;margin-top:10px;")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        layout.addWidget(btn_cancel)

    def _choose(self, is_acompte, show_history):
        self.is_acompte   = is_acompte
        self.show_history = show_history
        if hasattr(self, 'chk_remise'):
            self.show_discount = self.chk_remise.isChecked()
        else:
            self.show_discount = False
        self.accept()


# ─────────────────────────────────────────────────────────
#  DepositSelectionDialog
# ─────────────────────────────────────────────────────────

class DepositSelectionDialog(QDialog):
    def __init__(self, available_deposits, currently_selected, parent=None):
        super().__init__(parent)
        self.available_deposits = available_deposits
        self.setWindowTitle("Sélectionner le solde libre")
        self.resize(680, 520)
        self.setStyleSheet("QDialog{background-color:white;border-top:5px solid #34495e;}")

        layout = QVBoxLayout(self)

        lbl = QLabel("Veuillez cocher les versements libres à utiliser ou retirer :")
        lbl.setStyleSheet("font-size:15px;color:#2c3e50;font-weight:bold;margin-bottom:10px;")
        layout.addWidget(lbl)

        self.table = QTableWidget(len(available_deposits), 3)
        apply_touch_table_defaults(self.table)
        self.table.setHorizontalHeaderLabels(["", "Versement libre", "Solde libre restant"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("""
            QTableWidget{font-size:14px;background:#f8f9fa;border:1px solid #bdc3c7;border-radius:6px;}
            QHeaderView::section{font-size:13px;font-weight:bold;background-color:#ecf0f1;padding:8px;border:none;}
        """)

        selected_ids = [d['id'] for d in currently_selected]

        for i, dep in enumerate(available_deposits):
            chk = QCheckBox()
            chk.setChecked(dep['id'] in selected_ids)
            chk.setMinimumSize(44, 44)
            chk.stateChanged.connect(self._update_total)

            chk_w = QWidget()
            cl = QHBoxLayout(chk_w)
            cl.setContentsMargins(5, 0, 5, 0)
            cl.setAlignment(Qt.AlignCenter)
            cl.addWidget(chk)
            self.table.setCellWidget(i, 0, chk_w)

            self.table.setItem(i, 1, QTableWidgetItem(_deposit_display_label(dep)))

            rem = _deposit_remaining_amount(dep)
            it  = QTableWidgetItem(f"{rem:,.2f} DA")
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it.setFont(QFont("", -1, QFont.Bold))
            it.setForeground(QColor("#27ae60"))
            self.table.setItem(i, 2, it)

        layout.addWidget(self.table)

        self.lbl_total = QLabel()
        self.lbl_total.setStyleSheet("font-size:18px;font-weight:bold;color:#c0392b;margin-top:10px;")
        self.lbl_total.setAlignment(Qt.AlignRight)
        self._update_total()
        layout.addWidget(self.lbl_total)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.setStyleSheet(
            "background-color:white;border:1px solid #bdc3c7;border-radius:4px;"
            "font-size:14px;font-weight:bold;"
        )
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("✅ Valider la sélection")
        apply_touch_button_defaults(btn_ok, primary=True)
        btn_ok.setStyleSheet(
            "background-color:#34495e;color:white;font-size:15px;font-weight:bold;border-radius:4px;"
        )
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def _update_total(self):
        total = 0.0
        for row in range(self.table.rowCount()):
            chk = self.table.cellWidget(row, 0).findChild(QCheckBox)
            if chk and chk.isChecked():
                total += _deposit_remaining_amount(self.available_deposits[row])
        self.lbl_total.setText(f"Total Sélectionné: {total:,.2f} DA")

    def get_selected(self):
        return [
            self.available_deposits[row]
            for row in range(self.table.rowCount())
            if self.table.cellWidget(row, 0).findChild(QCheckBox).isChecked()
        ]


# ─────────────────────────────────────────────────────────
#  Legacy payment administrative refund
# ─────────────────────────────────────────────────────────

class LegacyPaymentRefundDialog(QDialog):
    def __init__(self, payment_data, locations, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Regularisation administrative")
        self.setFixedWidth(500)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        amount = float(payment_data.get('amount') or 0)
        form.addRow("Paiement ancien:", QLabel(f"{amount:,.2f} DA"))

        self.combo_location = QComboBox()
        for location in locations or []:
            self.combo_location.addItem(location.get('name', 'Caisse'), location.get('id'))
        form.addRow("Sortie de caisse:", self.combo_location)

        self.inp_reason = QLineEdit()
        self.inp_reason.setPlaceholderText("Motif obligatoire de la regularisation...")
        form.addRow("Motif:", self.inp_reason)
        layout.addLayout(form)

        warning = QLabel(
            "Cette action enregistre une sortie de caisse documentee puis supprime le paiement ancien."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet("color:#c0392b;font-weight:bold;")
        layout.addWidget(warning)

        buttons = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.clicked.connect(self.reject)
        btn_confirm = QPushButton("Confirmer la regularisation")
        btn_confirm.clicked.connect(self.accept)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_confirm)
        layout.addLayout(buttons)

    def get_data(self):
        return {
            'location_id': self.combo_location.currentData(),
            'reason': self.inp_reason.text().strip(),
        }


# ─────────────────────────────────────────────────────────
#  TransactionDialog
# ─────────────────────────────────────────────────────────

class TransactionDialog(QDialog):
    def __init__(
        self,
        action_type,
        locations,
        currencies,
        available_deposits=None,
        parent=None,
        allow_weight_deposit=True,
    ):
        super().__init__(parent)
        self.action_type        = action_type
        self.available_deposits = available_deposits or []
        self.currencies         = currencies or []
        self.allow_weight_deposit = bool(allow_weight_deposit)

        if action_type == 'DEPOSIT':
            self.setWindowTitle("Nouveau Versement / Dépôt")
            color     = "#27ae60"
            btn_title = "✅ Confirmer le Versement"
        else:
            self.setWindowTitle("Retrait de Fonds")
            color     = "#c0392b"
            btn_title = "✅ Confirmer le Retrait"

        self.setMinimumSize(620, 640)
        self.resize(620, 680)
        self.setStyleSheet(f"QDialog{{border-top:5px solid {color};background-color:white;}}")

        layout = QVBoxLayout(self)
        from PySide6.QtWidgets import QFormLayout
        form = QFormLayout()
        form.setVerticalSpacing(15)

        input_style = "font-size:16px;padding:5px 10px;border:1px solid #bdc3c7;border-radius:4px;"
        lbl_style   = "font-size:15px;font-weight:bold;color:#2c3e50;"

        # Currency combo
        self.combo_currency = QComboBox()
        apply_touch_input_defaults(self.combo_currency)
        self.combo_currency.setStyleSheet(input_style)
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])

        # Amount widget
        self.amt_widget = QWidget()
        al = QHBoxLayout(self.amt_widget)
        al.setContentsMargins(0, 0, 0, 0)
        self.inp_amount = QLineEdit()
        apply_touch_input_defaults(self.inp_amount)
        self.inp_amount.setStyleSheet(input_style)
        self.inp_amount.setPlaceholderText("0.00")
        btn_num = QPushButton("🔢")
        btn_num.setToolTip("Pavé numérique")
        apply_touch_button_defaults(btn_num)
        btn_num.clicked.connect(self._open_numpad)
        al.addWidget(self.inp_amount)
        al.addWidget(btn_num)

        self.chk_weight = QCheckBox("Achat poids sans produit")
        self.chk_weight.setStyleSheet("font-size:14px;font-weight:bold;color:#2980b9;")

        self.weight_fields = QWidget()
        wf = QFormLayout(self.weight_fields)
        wf.setContentsMargins(0, 0, 0, 0)
        wf.setVerticalSpacing(10)

        rate_row = QHBoxLayout()
        self.inp_gold_rate = QLineEdit()
        apply_touch_input_defaults(self.inp_gold_rate)
        self.inp_gold_rate.setStyleSheet(input_style)
        self.inp_gold_rate.setPlaceholderText("Prix/g")
        default_rate = self._default_gold_rate()
        if default_rate > 0:
            self.inp_gold_rate.setText(f"{default_rate:.2f}")
        btn_rate = QPushButton("123")
        btn_rate.setToolTip("Pavé numérique")
        apply_touch_button_defaults(btn_rate)
        btn_rate.clicked.connect(self._open_rate_numpad)
        rate_row.addWidget(self.inp_gold_rate)
        rate_row.addWidget(btn_rate)

        purity_row = QHBoxLayout()
        self.inp_gold_purity = QLineEdit()
        apply_touch_input_defaults(self.inp_gold_purity)
        self.inp_gold_purity.setStyleSheet(input_style)
        self.inp_gold_purity.setPlaceholderText("Titre")
        self.inp_gold_purity.setText("750")
        btn_purity = QPushButton("123")
        btn_purity.setToolTip("Pavé numérique")
        apply_touch_button_defaults(btn_purity)
        btn_purity.clicked.connect(self._open_purity_numpad)
        purity_row.addWidget(self.inp_gold_purity)
        purity_row.addWidget(btn_purity)

        self.inp_purchased_weight = QLineEdit()
        apply_touch_input_defaults(self.inp_purchased_weight)
        self.inp_purchased_weight.setReadOnly(True)
        self.inp_purchased_weight.setStyleSheet(
            input_style + "font-weight:bold;color:#2980b9;background-color:#f4f8fb;"
        )
        self.inp_purchased_weight.setPlaceholderText("0.000 g")

        wf.addRow(QLabel("Prix/g:", styleSheet=lbl_style), rate_row)
        wf.addRow(QLabel("Titre:", styleSheet=lbl_style), purity_row)
        wf.addRow(QLabel("Poids acquis:", styleSheet=lbl_style), self.inp_purchased_weight)

        # Withdrawal deposits selector
        self.wdz_container = QWidget()
        wl = QVBoxLayout(self.wdz_container)
        wl.setContentsMargins(0, 0, 0, 0)
        self.selected_deposits = list(self.available_deposits)
        self.btn_select = QPushButton()
        apply_touch_button_defaults(self.btn_select)
        self.btn_select.setIcon(qta.icon("fa5s.tasks", color="white"))
        self.btn_select.setStyleSheet(
            "background-color:#34495e;color:white;font-size:14px;font-weight:bold;"
            "border-radius:4px;padding:0 10px;text-align:left;"
        )
        self.btn_select.setCursor(Qt.PointingHandCursor)
        self.btn_select.clicked.connect(self._open_selection)

        self.lbl_sel_total = QLabel()
        self.lbl_sel_total.setStyleSheet("font-size:16px;font-weight:bold;color:#c0392b;margin-top:5px;")
        wl.addWidget(self.btn_select)
        wl.addWidget(self.lbl_sel_total)
        self._update_withdrawal_display()

        self.lbl_amount = QLabel("Montant / Poids:", styleSheet=lbl_style)

        form.addRow(QLabel("Devise / Métal:", styleSheet=lbl_style), self.combo_currency)
        form.addRow(self.lbl_amount, self.amt_widget)
        form.addRow(self.chk_weight)
        form.addRow("", self.weight_fields)
        form.addRow("", self.wdz_container)

        # Source location
        self.combo_source = QComboBox()
        apply_touch_input_defaults(self.combo_source)
        self.combo_source.setStyleSheet(input_style)
        for loc in locations:
            icon_name = "fa5s.cash-register" if loc['type'] == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon_name), loc['name'], loc['id'])

        # Notes
        notes_row = QHBoxLayout()
        self.inp_notes = QLineEdit()
        apply_touch_input_defaults(self.inp_notes)
        self.inp_notes.setStyleSheet(input_style)
        self.inp_notes.setPlaceholderText("Raison ou note...")
        btn_kb = QPushButton("⌨️")
        btn_kb.setToolTip("Clavier")
        apply_touch_button_defaults(btn_kb)
        btn_kb.clicked.connect(self._open_keyboard)
        notes_row.addWidget(self.inp_notes)
        notes_row.addWidget(btn_kb)

        self.chk_caisse = QCheckBox("Répercuter sur la caisse/coffre ?")
        self.chk_caisse.setStyleSheet("font-size:14px;font-weight:bold;color:#34495e;")
        self.chk_caisse.setChecked(True)
        self.chk_caisse.toggled.connect(self.combo_source.setEnabled)

        form.addRow(self.chk_caisse)
        form.addRow(QLabel("Caisse / Coffre:", styleSheet=lbl_style), self.combo_source)
        form.addRow(QLabel("Notes:", styleSheet=lbl_style), notes_row)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.setStyleSheet(
            "background-color:white;border:1px solid #bdc3c7;border-radius:4px;"
            "font-size:15px;font-weight:bold;color:#7f8c8d;"
        )
        btn_cancel.clicked.connect(self.reject)

        btn_confirm = QPushButton(btn_title)
        apply_touch_button_defaults(btn_confirm, primary=True)
        btn_confirm.setStyleSheet(
            f"background-color:{color};border-radius:4px;font-size:15px;font-weight:bold;color:white;"
        )
        btn_confirm.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_confirm)
        layout.addLayout(btn_row)

        self.combo_currency.currentTextChanged.connect(self._toggle_mode)
        self.inp_amount.textChanged.connect(self._update_purchased_weight)
        self.inp_gold_rate.textChanged.connect(self._update_purchased_weight)
        self.chk_weight.toggled.connect(self._toggle_weight_fields)
        self._toggle_mode()

    def _toggle_mode(self):
        is_dzd_w = (self.action_type == 'WITHDRAWAL' and self.combo_currency.currentText() == 'DZD')
        is_weight_deposit = (
            self.allow_weight_deposit
            and self.action_type == 'DEPOSIT'
            and self.combo_currency.currentText() == 'DZD'
        )
        if is_dzd_w:
            self.amt_widget.hide()
            self.wdz_container.show()
            self.lbl_amount.setText("Sélect. Versements:")
        else:
            self.amt_widget.show()
            self.wdz_container.hide()
            self.lbl_amount.setText("Montant / Poids:")
        self.chk_weight.setVisible(is_weight_deposit)
        if not is_weight_deposit:
            self.chk_weight.setChecked(False)
        self._toggle_weight_fields()

    def _toggle_weight_fields(self):
        show_fields = (
            self.action_type == 'DEPOSIT'
            and self.combo_currency.currentText() == 'DZD'
            and self.chk_weight.isChecked()
        )
        self.weight_fields.setVisible(show_fields)
        self._update_purchased_weight()

    def _default_gold_rate(self):
        for curr in self.currencies:
            if str(curr.get('code', '')).upper() == 'OR':
                return float(curr.get('exchange_rate') or 0)
        for curr in self.currencies:
            code = str(curr.get('code', '')).upper()
            symbol = str(curr.get('symbol', '')).lower()
            if code != 'DZD' and symbol == 'g':
                return float(curr.get('exchange_rate') or 0)
        return 0.0

    @staticmethod
    def _to_float(text):
        try:
            return float(str(text or "").replace(" ", "").replace(",", "."))
        except (TypeError, ValueError):
            return 0.0

    def _update_purchased_weight(self, *_):
        if not hasattr(self, 'inp_purchased_weight'):
            return
        amount = self._to_float(self.inp_amount.text())
        rate = self._to_float(self.inp_gold_rate.text())
        weight = (amount / rate) if rate > 0 else 0.0
        self.inp_purchased_weight.setText(f"{weight:.3f} g" if weight > 0 else "0.000 g")

    def _open_selection(self):
        dlg = DepositSelectionDialog(self.available_deposits, self.selected_deposits, self)
        if dlg.exec():
            self.selected_deposits = dlg.get_selected()
            self._update_withdrawal_display()

    def _update_withdrawal_display(self):
        total = sum(_deposit_remaining_amount(d) for d in self.selected_deposits)
        self.lbl_sel_total.setText(f"Total à retirer : {total:,.2f} DA")
        self.btn_select.setText(f" Modifier la sélection ({len(self.selected_deposits)} cochés)")

    def _open_numpad(self):
        pad = VirtualNumpad("Saisir le Montant", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted and pad.get_value():
            self.inp_amount.setText(pad.get_value())

    def _open_rate_numpad(self):
        pad = VirtualNumpad("Saisir le Prix/g", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted and pad.get_value():
            self.inp_gold_rate.setText(pad.get_value())

    def _open_purity_numpad(self):
        pad = VirtualNumpad("Saisir le Titre", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted and pad.get_value():
            self.inp_gold_purity.setText(pad.get_value())

    def _open_keyboard(self):
        self.inp_notes.setFocus()
        if not hasattr(self, '_vkb') or self._vkb is None:
            self._vkb = VirtualKeyboardDialog(self)
        self._vkb.show()
        self._vkb.raise_()

    def _confirmation_text(self, data):
        action_label = "Versement" if self.action_type == 'DEPOSIT' else "Retrait"
        lines = [
            f"Operation: {action_label}",
            f"Devise / metal: {data['currency_code']}",
            f"Montant: {data['amount']:,.2f}",
            f"Caisse/coffre: {'Oui' if data['apply_caisse'] else 'Non'}",
        ]
        if data.get('track_weight'):
            lines.append(
                f"Poids acquis: {data['purchased_weight']:.3f} g "
                f"@ {data['metal_rate_at_payment']:,.2f} DA/g "
                f"[{data['metal_purity_at_payment']:.0f}‰]"
            )
        if data.get('is_dzd_withdrawal'):
            lines.append(f"Versements selectionnes: {len(data['selected_deposits'])}")
        if data.get('notes'):
            lines.append(f"Note: {data['notes']}")
        lines.append("")
        lines.append("Verifiez ce resume avant validation.")
        return "\n".join(lines)

    def accept(self):
        data = self.get_data()
        if data['amount'] <= 0:
            QMessageBox.warning(
                self,
                "Montant invalide",
                "Saisissez un montant positif ou selectionnez au moins un versement a retirer.",
            )
            return
        if data.get('track_weight') and (
            data['metal_rate_at_payment'] <= 0
            or data['metal_purity_at_payment'] <= 0
            or data['purchased_weight'] <= 0
        ):
            QMessageBox.warning(
                self,
                "Poids invalide",
                "Verifiez le prix par gramme et le titre avant de valider le versement par poids.",
            )
            return
        reply = QMessageBox.question(
            self,
            "Confirmer l'operation",
            self._confirmation_text(data),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        super().accept()

    def get_data(self):
        is_dzd_w = (self.action_type == 'WITHDRAWAL' and self.combo_currency.currentText() == 'DZD')
        if is_dzd_w:
            amount = sum(_deposit_remaining_amount(d) for d in self.selected_deposits)
        else:
            amount = self._to_float(self.inp_amount.text())
        track_weight = (
            self.allow_weight_deposit
            and self.action_type == 'DEPOSIT'
            and self.combo_currency.currentText() == 'DZD'
            and self.chk_weight.isChecked()
        )
        metal_rate = self._to_float(self.inp_gold_rate.text()) if track_weight else 0.0
        metal_purity = self._to_float(self.inp_gold_purity.text()) if track_weight else 0.0
        purchased_weight = (amount / metal_rate) if (track_weight and metal_rate > 0) else 0.0
        return {
            'amount':            amount,
            'currency_id':       self.combo_currency.currentData(),
            'notes':             self.inp_notes.text().strip(),
            'apply_caisse':      self.chk_caisse.isChecked(),
            'location_id':       self.combo_source.currentData(),
            'currency_code':     self.combo_currency.currentText(),
            'selected_deposits': self.selected_deposits,
            'is_dzd_withdrawal': is_dzd_w,
            'track_weight':      track_weight,
            'metal_rate_at_payment': metal_rate,
            'metal_purity_at_payment': metal_purity,
            'purchased_weight':  purchased_weight
        }
