# ui/widgets/sales/versement_action_dialogs.py

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QVBoxLayout, QMessageBox
)
import qtawesome as qta

from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults, apply_touch_table_defaults
from .payment_helpers import (
    _clean_text, _top_level_versement_number, _safe_float,
    _payment_rate_reference, _positive_int, VERSEMENT_LIBRE,
    PERM_VERSEMENT_REVERSE_PAYMENT, PERM_VERSEMENT_REGULARISE_FACTURE
)

class VersementPaymentReversalDialog(QDialog):
    def __init__(self, versement_details: dict, payments: list[dict], parent=None):
        super().__init__(parent)
        self.versement_details = versement_details or {}
        self.payments = [dict(payment) for payment in payments or []]
        self._selected_payment: dict | None = None

        self.setWindowTitle("Annuler un paiement de versement")
        self.setMinimumSize(820, 520)
        self.resize(940, 600)
        self._build_ui()
        self._populate_payments()
        self._sync_selection()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Paiements réversibles")
        title.setObjectName("sectionTitle")
        title.setFont(QFont("", 16, QFont.Bold))
        layout.addWidget(title)

        number = _top_level_versement_number(self.versement_details, self.versement_details.get("id"))
        client = _clean_text(self.versement_details.get("client_name")) or "Client"
        self.lbl_context = QLabel(f"{number or 'Versement'} | {client}")
        self.lbl_context.setObjectName("mutedLabel")
        self.lbl_context.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.lbl_context)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["Paiement", "Date", "Origine", "Montant", "Poids", "Prix/g", "Caisse", "Observation"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        apply_touch_table_defaults(self.table)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._sync_selection)
        self.table.itemDoubleClicked.connect(lambda *_: self.accept())
        layout.addWidget(self.table, 1)

        self.lbl_details = QLabel()
        self.lbl_details.setObjectName("panel")
        self.lbl_details.setProperty("ui_element_type", "display_field")
        self.lbl_details.setWordWrap(True)
        self.lbl_details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.lbl_details)

        form = QFormLayout()
        form.setVerticalSpacing(8)
        self.inp_reason = QLineEdit()
        apply_touch_input_defaults(self.inp_reason)
        self.inp_reason.setText(self._default_reason())
        self.inp_reason.setPlaceholderText("Motif de l'annulation...")
        form.addRow("Motif:", self.inp_reason)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(self.btn_cancel)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = QPushButton(" Annuler le paiement sélectionné")
        self.btn_confirm.setProperty("permission_key", PERM_VERSEMENT_REVERSE_PAYMENT)
        self.btn_confirm.setProperty("permission_label", "Annuler paiement de versement")
        self.btn_confirm.setIcon(qta.icon("fa5s.undo-alt", color="white"))
        apply_touch_button_defaults(self.btn_confirm, primary=True)
        self.btn_confirm.clicked.connect(self.accept)

        buttons.addStretch()
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_confirm)
        layout.addLayout(buttons)

    def _populate_payments(self):
        self.table.setRowCount(len(self.payments))
        for row, payment in enumerate(self.payments):
            pay_id = _positive_int(payment.get("id"))
            date_val = payment.get("payment_date")
            date_str = date_val.strftime("%Y-%m-%d %H:%M") if hasattr(date_val, "strftime") else str(date_val or "")
            amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
            weight = _safe_float(payment.get("paid_weight") or payment.get("weight") or payment.get("purchased_weight"))
            rate = _payment_rate_reference(payment)
            source = self._source_label(payment)
            cash = self._cash_label(payment)
            note = str(payment.get("notes") or payment.get("note") or "")

            self._set_cell(row, 0, f"#{pay_id}", payment=payment, bold=True)
            self._set_cell(row, 1, date_str)
            self._set_cell(row, 2, source)
            self._set_cell(row, 3, f"{amount:,.2f} DA", align=Qt.AlignRight | Qt.AlignVCenter, bold=True)
            self._set_cell(row, 4, f"{weight:.3f} g" if weight > 0 else "-", align=Qt.AlignCenter, bold=True)
            self._set_cell(row, 5, f"{rate:,.2f} DA/g" if rate > 0 else "-", align=Qt.AlignCenter)
            self._set_cell(row, 6, cash)
            self._set_cell(row, 7, note)
            self.table.setRowHeight(row, 58)

        if self.payments: self.table.selectRow(0)

    def _set_cell(self, row: int, column: int, text: str, payment: dict | None = None, align: Qt.AlignmentFlag = Qt.AlignCenter, bold: bool = False):
        item = QTableWidgetItem(str(text))
        item.setToolTip(str(text))
        item.setTextAlignment(align)
        if bold: item.setFont(QFont("", 11, QFont.Bold))
        if payment is not None: item.setData(Qt.UserRole, payment)
        self.table.setItem(row, column, item)

    def _sync_selection(self):
        payment = self.selected_payment()
        self._selected_payment = payment
        self.btn_confirm.setEnabled(bool(payment))
        if not payment:
            self.lbl_details.setText("Aucun paiement réversible sélectionné.")
            return

        pay_id = _positive_int(payment.get("id"))
        amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
        weight = _safe_float(payment.get("paid_weight") or payment.get("weight") or payment.get("purchased_weight"))
        rate = _payment_rate_reference(payment)
        source = self._source_label(payment)
        cash = self._cash_label(payment)
        note = str(payment.get("notes") or payment.get("note") or "").strip() or "-"
        self.lbl_details.setText(
            f"Paiement #{pay_id} | {source} | {amount:,.2f} DA | {weight:.3f} g | {rate:,.2f} DA/g\n"
            f"Caisse: {cash} | Note: {note}"
        )

    def selected_payment(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0: return None
        item = self.table.item(row, 0)
        if not item: return None
        payment = item.data(Qt.UserRole)
        return dict(payment) if isinstance(payment, dict) else None

    def reason(self) -> str:
        return self.inp_reason.text().strip() or self._default_reason()

    def accept(self):
        if not self.selected_payment():
            QMessageBox.information(self, "Annulation", "Sélectionnez un paiement à annuler.")
            return
        super().accept()

    @staticmethod
    def _default_reason() -> str: return "Correction paiement versement"

    @staticmethod
    def _source_label(payment: dict) -> str:
        source_type = str(payment.get("source_type") or "").upper()
        method = str(payment.get("payment_method") or "").strip()
        if payment.get("source_free_versement_id") or source_type == VERSEMENT_LIBRE: return "Versement libre"
        if payment.get("source_client_payment_id"): return "Solde client"
        if source_type == "MULTI_CURRENCY": return "Multi-devise"
        if source_type == "CASH": return method or "Caisse"
        return source_type.replace("_", " ").title() if source_type else (method or "-")

    @staticmethod
    def _cash_label(payment: dict) -> str:
        if payment.get("money_transaction_id") or payment.get("cash_transaction_id"): return "Mouvement lié"
        amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
        if amount <= 0: return "Sans sortie caisse"
        if payment.get("source_free_versement_id") or payment.get("source_client_payment_id"): return "Solde interne"
        return "Recherche auto"

class VersementSettlementDialog(QDialog):
    ACTION_CANCEL_FACTURE = "cancel_facture"

    def __init__(self, versement_details: dict, facture_label: str, linked_sale_id: int | None, can_cancel_facture: bool, parent=None):
        super().__init__(parent)
        self.versement_details = versement_details or {}
        self.facture_label = facture_label or "la facture liee"
        self.linked_sale_id = _positive_int(linked_sale_id)
        self.can_cancel_facture = bool(can_cancel_facture and self.linked_sale_id)
        self._selected_action: str | None = None

        self.setWindowTitle("Regulariser versement facture")
        self.setMinimumSize(620, 360)
        self.resize(720, 420)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Regularisation du versement")
        title.setObjectName("sectionTitle")
        title.setFont(QFont("", 16, QFont.Bold))
        layout.addWidget(title)

        number = _top_level_versement_number(self.versement_details, self.versement_details.get("id"))
        client = _clean_text(self.versement_details.get("client_name")) or "Client"
        context = QLabel(f"{number or 'Versement'} | {client}")
        context.setObjectName("mutedLabel")
        context.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(context)

        message = QLabel(
            f"Ce versement est verrouille parce qu'il est deja lie a {self.facture_label}. "
            "Pour corriger ses paiements internes sans incoherence, annulez d'abord la facture liee. "
            "Le versement redeviendra alors disponible pour correction."
        )
        message.setObjectName("panel")
        message.setProperty("ui_element_type", "display_field")
        message.setWordWrap(True)
        message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(message)

        form = QFormLayout()
        form.setVerticalSpacing(8)
        form.addRow("Versement:", self._value_label(number or "-"))
        form.addRow("Facture liee:", self._value_label(self.facture_label))
        if self.linked_sale_id: form.addRow("ID facture:", self._value_label(f"#{self.linked_sale_id:05d}"))
        form.addRow("Montant paye:", self._value_label(f"{_safe_float(self.versement_details.get('paid_amount')):,.2f} DA"))
        paid_weight = _safe_float(self.versement_details.get("paid_weight"))
        if paid_weight > 0: form.addRow("Poids paye:", self._value_label(f"{paid_weight:.3f} g"))
        layout.addLayout(form)

        action_note = QLabel("Action disponible: annuler la facture liee, puis revenir au versement pour annuler ou corriger le paiement.")
        action_note.setObjectName("mutedLabel")
        action_note.setWordWrap(True)
        layout.addWidget(action_note)

        buttons = QHBoxLayout()
        self.btn_close = QPushButton("Fermer")
        apply_touch_button_defaults(self.btn_close)
        self.btn_close.clicked.connect(self.reject)

        self.btn_cancel_facture = QPushButton(" Annuler la facture liee")
        self.btn_cancel_facture.setProperty("permission_key", PERM_VERSEMENT_REGULARISE_FACTURE)
        self.btn_cancel_facture.setProperty("permission_label", "Regulariser versement facture")
        self.btn_cancel_facture.setIcon(qta.icon("fa5s.unlink", color="white"))
        apply_touch_button_defaults(self.btn_cancel_facture, primary=True)
        self.btn_cancel_facture.setEnabled(self.can_cancel_facture)
        self.btn_cancel_facture.clicked.connect(self._select_cancel_facture)

        buttons.addStretch()
        buttons.addWidget(self.btn_close)
        buttons.addWidget(self.btn_cancel_facture)
        layout.addLayout(buttons)

    @staticmethod
    def _value_label(text: str) -> QLabel:
        label = QLabel(str(text or "-"))
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label.setWordWrap(True)
        return label

    def _select_cancel_facture(self):
        self._selected_action = self.ACTION_CANCEL_FACTURE
        self.accept()

    def selected_action(self) -> str | None:
        return self._selected_action