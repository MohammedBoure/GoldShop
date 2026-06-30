# ui/widgets/sales/payment_history_dialog.py

import datetime
import os
import re

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFrame, QHBoxLayout, QHeaderView,
    QApplication, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout
)
import qtawesome as qta

from database.system_logger import active_user_id
from ui.touch_design import apply_touch_button_defaults, apply_touch_table_defaults
from ui.tools.invoice_generator import PdfHelper, ReceiptGenerator, build_free_versement_filename, build_product_versement_filename

# Imports from new helpers
from .payment_helpers import (
    ReadOnlyTableTextDelegate, VERSEMENT_LIBRE, VERSEMENT_PRODUIT,
    CREDIT_CLIENT, CREDIT_SOURCE_TYPES, PRODUCT_PAYMENT_TYPES, CREDIT_PAYMENT_TYPES,
    VERSEMENT_PAYMENT_REVERSAL_MARKER,
    PERM_VERSEMENT_VIEW, PERM_VERSEMENT_ADD, PERM_VERSEMENT_PRINT,
    PERM_VERSEMENT_CREATE_FACTURE, PERM_VERSEMENT_REVERSE_PAYMENT,
    PERM_VERSEMENT_REGULARISE_FACTURE, PERM_VERSEMENT_WITHDRAW_FREE,
    _clean_text, _top_level_versement_number, _product_line,
    _display_versement_number, _payment_document_type, _payment_type,
    _is_credit_payment, _is_product_versement_payment, _is_free_versement_payment,
    _parse_datetime, _safe_float, _payment_rate_reference, _positive_int, _first_non_empty
)
from .versement_entry_dialogs import VersementEntryDialog, VersementPaymentEntryDialog
from .versement_action_dialogs import VersementPaymentReversalDialog, VersementSettlementDialog

class PaymentHistoryDialog(QDialog):
    def __init__(self, sale_id: int | None, manager, parent=None, client_id: int | None = None, versement_id: int | None = None):
        super().__init__(parent)
        self.sale_id = sale_id
        self.versement_id = versement_id
        self.client_id = client_id
        self.manager = manager
        self.sale_details: dict = {}
        self.raw_payments: list[dict] = []
        self.payments: list[dict] = []
        self._last_reversal_diagnostics: list[dict] = []

        self.setObjectName("paymentHistoryDialog")
        self.setProperty("permission_scope_key", "nav_versement")
        self.setProperty("permission_scope_label", "Versements et dettes")
        self.resize(920, 680)
        self.setMinimumSize(760, 560)
        self._build_ui()
        self.refresh_data()
        self._maximize_to_screen()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header_layout = QHBoxLayout()
        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("pageTitle")
        self.lbl_title.setFont(QFont("", 18, QFont.Bold))

        self.lbl_client = QLabel()
        self.lbl_client.setObjectName("sectionTitle")
        self.lbl_client.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        header_layout.addWidget(self.lbl_title, 2)
        header_layout.addWidget(self.lbl_client, 1)
        layout.addLayout(header_layout)

        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("panel")
        self.summary_frame.setProperty("ui_element_type", "data_container")
        summary_layout = QHBoxLayout(self.summary_frame)
        summary_layout.setContentsMargins(12, 10, 12, 10)
        summary_layout.setSpacing(18)
        self.lbl_total = QLabel()
        self.lbl_paid = QLabel()
        self.lbl_remaining = QLabel()
        self.lbl_weight = QLabel()
        self.lbl_source = QLabel()
        for label in (self.lbl_total, self.lbl_paid, self.lbl_remaining, self.lbl_weight, self.lbl_source):
            label.setProperty("ui_element_type", "display_field")
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            summary_layout.addWidget(label)
        summary_layout.addStretch()
        layout.addWidget(self.summary_frame)

        self.items_title = QLabel("Articles / crédit")
        self.items_title.setObjectName("sectionTitle")
        layout.addWidget(self.items_title)

        self._read_only_text_delegate = ReadOnlyTableTextDelegate(self)

        self.items_table = QTableWidget(0, 6)
        self.items_table.setHorizontalHeaderLabels(["Article", "Poids", "Prix", "Payé", "Reste", "Etat"])
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.setItemDelegate(self._read_only_text_delegate)
        self.items_table.setEditTriggers(QAbstractItemView.DoubleClicked)
        apply_touch_table_defaults(self.items_table)
        items_header = self.items_table.horizontalHeader()
        items_header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, 6): items_header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        layout.addWidget(self.items_table, 1)

        self.payments_title = QLabel("Historique des versements")
        self.payments_title.setObjectName("sectionTitle")
        layout.addWidget(self.payments_title)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["N° Opération", "Date", "Type", "Montant", "Poids Équiv.", "Prix/g paiement", "Observation"])
        self.table.verticalHeader().setVisible(False)
        self.table.setItemDelegate(self._read_only_text_delegate)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setFocusPolicy(Qt.StrongFocus)
        apply_touch_table_defaults(self.table)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.Stretch)
        layout.addWidget(self.table, 2)

        self.lbl_empty = QLabel()
        self.lbl_empty.setObjectName("mutedLabel")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        layout.addWidget(self.lbl_empty)

        btn_layout = QHBoxLayout()

        self.btn_add_versement = QPushButton(" Ajouter versement")
        self.btn_add_versement.setProperty("permission_key", PERM_VERSEMENT_ADD)
        self.btn_add_versement.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        apply_touch_button_defaults(self.btn_add_versement, primary=True)
        self.btn_add_versement.clicked.connect(self._open_add_versement_dialog)

        self.btn_print = QPushButton(" Imprimer / PDF")
        self.btn_print.setProperty("permission_key", PERM_VERSEMENT_PRINT)
        self.btn_print.setIcon(qta.icon("fa5s.file-invoice-dollar"))
        apply_touch_button_defaults(self.btn_print)
        self.btn_print.clicked.connect(self.print_receipt_via_parent)

        self.btn_reverse_payment = QPushButton(" Annuler paiement")
        self.btn_reverse_payment.setProperty("permission_key", PERM_VERSEMENT_REVERSE_PAYMENT)
        self.btn_reverse_payment.setIcon(qta.icon("fa5s.undo-alt", color="white"))
        apply_touch_button_defaults(self.btn_reverse_payment)
        self.btn_reverse_payment.clicked.connect(self._open_reverse_versement_payment_dialog)
        self.btn_reverse_payment.hide()

        self.btn_settle_versement = QPushButton(" Regulariser")
        self.btn_settle_versement.setProperty("permission_key", PERM_VERSEMENT_REGULARISE_FACTURE)
        self.btn_settle_versement.setIcon(qta.icon("fa5s.unlink", color="white"))
        apply_touch_button_defaults(self.btn_settle_versement, primary=True)
        self.btn_settle_versement.clicked.connect(self._open_versement_settlement_dialog)
        self.btn_settle_versement.hide()

        self.btn_create_facture = QPushButton(" Versement complet - creer facture")
        self.btn_create_facture.setProperty("permission_key", PERM_VERSEMENT_CREATE_FACTURE)
        self.btn_create_facture.setIcon(qta.icon("fa5s.file-invoice", color="white"))
        apply_touch_button_defaults(self.btn_create_facture, primary=True)
        self.btn_create_facture.clicked.connect(self._create_facture_from_versement)
        self.btn_create_facture.hide()

        self.btn_close = QPushButton(" Fermer")
        apply_touch_button_defaults(self.btn_close)
        self.btn_close.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_add_versement)
        btn_layout.addWidget(self.btn_print)
        btn_layout.addWidget(self.btn_reverse_payment)
        btn_layout.addWidget(self.btn_settle_versement)
        btn_layout.addWidget(self.btn_create_facture)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

    def _maximize_to_screen(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None and hasattr(screen, "availableGeometry"):
            self.resize(screen.availableGeometry().size())
        self.setWindowState(self.windowState() | Qt.WindowMaximized)

    def refresh_data(self):
        self.sale_details = self._load_details()
        self.client_id = self.client_id or self.sale_details.get("client_id")
        raw_payments = self.sale_details.get("payments_history", []) if self.sale_details else []
        self.raw_payments = [dict(payment) for payment in raw_payments or []]
        self.payments = self._visible_payments(raw_payments)
        self._populate_header()
        self._populate_items()
        self._populate_payments()
        self._update_empty_state()
        self._update_actions()

    def _load_details(self) -> dict:
        if self.versement_id:
            versement = self.manager.sales.get_versement_details(self.versement_id)
            if versement:
                versement.setdefault("id", self.versement_id)
                number = _top_level_versement_number(versement, self.versement_id)
                if number:
                    versement["document_number"] = number
                    versement["versement_number"] = number
                return versement
            return {"id": self.versement_id, "document_type": "VERSEMENT", "payments_history": []}
        if self.sale_id:
            sale = self.manager.sales.get_sale_details(self.sale_id)
            if sale:
                sale.setdefault("id", self.sale_id)
                return sale
            return {"id": self.sale_id, "payments_history": []}
        return self._load_client_payments()

    def _load_client_payments(self) -> dict:
        payments = []
        if self.client_id and hasattr(self.manager, "client_payments"):
            payments = self.manager.client_payments.get_payments_by_client(self.client_id) or []
        return {
            "id": None, "client_id": self.client_id, "client_name": self._client_name(self.client_id), "payments_history": payments,
        }

    def _visible_payments(self, payments: list[dict]) -> list[dict]:
        payments = [dict(payment) for payment in payments or []]
        if self.versement_id:
            if str(self.sale_details.get("versement_type") or "").upper() == VERSEMENT_LIBRE:
                return self._free_versement_display_history(payments)
            return payments
        if not self.sale_id:
            return [payment for payment in payments if _is_free_versement_payment(payment)]
        if self._is_credit_source():
            return [payment for payment in payments if _is_credit_payment(payment)]

        product_payments = [payment for payment in payments if _is_product_versement_payment(payment)]
        if self._looks_like_initial_full_facture_payment(product_payments): return []
        return product_payments

    def _free_versement_display_history(self, payments: list[dict]) -> list[dict]:
        rows = [dict(payment) for payment in payments or []]
        versement_number = _top_level_versement_number(self.sale_details, self.versement_id)
        amount = _safe_float(self.sale_details.get("total_amount") or self.sale_details.get("paid_amount"))
        used_amount = _safe_float(self.sale_details.get("used_amount"))
        available_amount = _safe_float(self.sale_details.get("available_amount") or max(0.0, amount - used_amount))

        if not rows and amount > 0:
            rows.append({
                "id": self.sale_details.get("id") or self.versement_id,
                "operation_number": versement_number,
                "receipt_number": versement_number,
                "payment_document_type": "PAIEMENT_VERSEMENT",
                "document_type": VERSEMENT_LIBRE,
                "payment_type": VERSEMENT_LIBRE,
                "payment_date": self.sale_details.get("opened_at"),
                "amount": amount,
                "notes": "Depot initial du versement libre",
            })

        if used_amount > 0.05:
            rows.append({
                "id": "UTILISE",
                "operation_number": versement_number,
                "receipt_number": versement_number,
                "payment_document_type": "PAIEMENT_VERSEMENT",
                "payment_type": "CONSOMMATION_VERSEMENT_LIBRE",
                "payment_date": self.sale_details.get("updated_at") or self.sale_details.get("opened_at"),
                "amount": used_amount,
                "notes": f"Montant consomme ou retire. Disponible: {available_amount:,.2f} DA",
            })
        return rows

    def _is_credit_source(self) -> bool:
        return str(self.sale_details.get("source_type") or "").upper() in CREDIT_SOURCE_TYPES

    def _looks_like_initial_full_facture_payment(self, payments: list[dict]) -> bool:
        if not self.sale_id or self._is_credit_source() or len(payments) != 1: return False
        if not self._sale_is_paid(): return False

        payment = payments[0]
        total = _safe_float(self.sale_details.get("final_amount") or self.sale_details.get("total_amount") or 0)
        amount = _safe_float(payment.get("amount"))
        if total > 0 and amount < total - 0.05: return False

        total_weight = _safe_float(self.sale_details.get("total_weight"))
        payment_weight = _safe_float(payment.get("weight") or payment.get("purchased_weight"))
        if total_weight > 0.005 and payment_weight > 0 and payment_weight < total_weight - 0.005: return False

        sale_date = _parse_datetime(self.sale_details.get("sale_date"))
        payment_date = _parse_datetime(payment.get("payment_date"))
        if sale_date and payment_date:
            try:
                if payment_date.date() > sale_date.date(): return False
            except AttributeError: return False
        return True

    def _client_name(self, client_id) -> str:
        if not client_id: return "Client"
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT name FROM Clients WHERE id = %s", (client_id,))
                row = cursor.fetchone() or {}
                return row.get("name") or "Client"
        except Exception: return "Client"

    def _populate_header(self):
        client_name = self.sale_details.get("client_name") or "Passager"
        if self.versement_id:
            number = _top_level_versement_number(self.sale_details, self.versement_id)
            self.setWindowTitle(f"Historique paiements versement - {number}")
            self.lbl_title.setText(f"Details {self._versement_type_label()} - {number}")
        elif self.sale_id:
            self.setWindowTitle(f"Historique des paiements - Vente #{int(self.sale_id):05d}")
            self.lbl_title.setText(f"Details facture / paiements - Vente #{int(self.sale_id):05d}")
        else:
            self.setWindowTitle("Historique des Versements - Client")
            self.lbl_title.setText("Détails versements libres")
        self.lbl_client.setText(f"Client : {client_name}")

        total = float(self.sale_details.get("final_amount") or self.sale_details.get("total_amount") or self.sale_details.get("remaining_amount") or 0)
        paid = float(self.sale_details.get("paid_amount") or 0)
        remaining = max(0.0, float(self.sale_details.get("remaining_amount") or (total - paid)))
        total_weight = float(self.sale_details.get("total_weight") or 0)
        remaining_weight = float(self.sale_details.get("remaining_weight") or 0)

        self.lbl_total.setText(f"Total : {total:,.2f} DA")
        self.lbl_paid.setText(f"{'Regle' if self._is_credit_source() else 'Paye'} : {paid:,.2f} DA")
        self.lbl_remaining.setText(f"Reste : {remaining:,.2f} DA")
        self.lbl_weight.setText(f"Poids : {total_weight:.3f} g / reste {remaining_weight:.3f} g")
        self.lbl_source.setText(f"Source : {self._source_label()}")

        if self.versement_id:
            status = str(self.sale_details.get("status") or self.sale_details.get("document_status") or "-")
            if str(self.sale_details.get("versement_type") or "").upper() == VERSEMENT_LIBRE:
                remaining = float(self.sale_details.get("available_amount") or max(0.0, total - float(self.sale_details.get("used_amount") or 0)))
                self.lbl_remaining.setText(f"Disponible : {remaining:,.2f} DA")
            self.lbl_source.setText(f"{self._versement_type_label()} | Etat : {status}")

        if not self.sale_id and not self.versement_id:
            free_total = sum(float(p.get("remaining_amount") or p.get("amount") or 0) for p in self.payments)
            self.lbl_total.setText(f"Versements : {len(self.payments)}")
            self.lbl_paid.setText(f"Disponible estimé : {free_total:,.2f} DA")
            self.lbl_remaining.setText("")
            self.lbl_weight.setText("")
            self.lbl_source.setText("Source : Versements libres")

    def _source_label(self) -> str:
        if self.versement_id: return self._versement_type_label()
        return "Crédit client" if str(self.sale_details.get("source_type") or "NORMAL").upper() in CREDIT_SOURCE_TYPES else "Normal"

    def _versement_type_label(self) -> str:
        v_type = str(self.sale_details.get("versement_type") or "").upper()
        if v_type == VERSEMENT_LIBRE: return "Versement libre"
        if v_type == VERSEMENT_PRODUIT: return "Versement produit"
        return "Versement"

    @staticmethod
    def _versement_item_amounts(item: dict) -> tuple[float, float, float]:
        total_amount = float(item.get("total_amount") or item.get("cart_line_total") or 0)
        total_weight = float(item.get("total_weight") or item.get("cart_sold_weight") or 0)
        paid_weight = float(item.get("paid_weight") or item.get("item_paid_weight") or 0)
        paid_amount_value = item.get("item_paid_amount") if item.get("item_paid_amount") is not None else item.get("allocated_payment")
        
        if paid_amount_value is None and total_weight > 0:
            paid_amount = total_amount * min(max(paid_weight, 0.0), total_weight) / total_weight
        else:
            paid_amount = float(paid_amount_value or 0)
        paid_amount = min(max(paid_amount, 0.0), total_amount) if total_amount > 0 else max(paid_amount, 0.0)

        remaining_amount_value = item.get("item_remaining_amount") if item.get("item_remaining_amount") is not None else item.get("remaining_amount")
        remaining_amount = max(0.0, total_amount - paid_amount) if remaining_amount_value is None else max(0.0, float(remaining_amount_value or 0))

        remaining_weight_value = item.get("item_remaining_weight") if item.get("item_remaining_weight") is not None else item.get("remaining_weight")
        remaining_weight = max(0.0, total_weight - paid_weight) if remaining_weight_value is None else max(0.0, float(remaining_weight_value or 0))

        return paid_amount, remaining_amount, remaining_weight

    def _populate_items(self):
        items = self.sale_details.get("items") or []
        self.items_table.setRowCount(0)

        if self.versement_id:
            self.items_title.setText("Elements du versement")
            self.items_title.setVisible(True)
            self.items_table.setVisible(True)
            self.items_table.setRowCount(len(items))
            for row, item in enumerate(items):
                total_weight = float(item.get("total_weight") or 0)
                paid_amount, remaining_amount, remaining_weight = self._versement_item_amounts(item)
                self._set_item_cell(row, 0, _product_line(item))
                self._set_item_cell(row, 1, f"{total_weight:.3f} g" if total_weight > 0 else "-")
                self._set_item_cell(row, 2, f"{float(item.get('total_amount') or 0):,.2f} DA")
                self._set_item_cell(row, 3, f"{paid_amount:,.2f} DA\n{float(item.get('paid_weight') or 0):.3f} g" if total_weight > 0 else f"{paid_amount:,.2f} DA")
                self._set_item_cell(row, 4, f"{remaining_amount:,.2f} DA\n{remaining_weight:.3f} g" if total_weight > 0 else f"{remaining_amount:,.2f} DA")
                self._set_item_cell(row, 5, str(item.get("status") or self.sale_details.get("status") or "-"))
                self.items_table.setRowHeight(row, max(self.items_table.rowHeight(row), 64))
            if not items:
                self.items_table.setRowCount(1)
                self._set_item_cell(0, 0, self._versement_type_label())
                self._set_item_cell(0, 1, f"{float(self.sale_details.get('total_weight') or 0):.3f} g")
                self._set_item_cell(0, 2, f"{float(self.sale_details.get('total_amount') or 0):,.2f} DA")
                self._set_item_cell(0, 3, f"{float(self.sale_details.get('paid_weight') or 0):.3f} g")
                self._set_item_cell(0, 4, f"{float(self.sale_details.get('remaining_weight') or 0):.3f} g")
                self._set_item_cell(0, 5, str(self.sale_details.get("status") or "-"))
            return

        if not items and self.sale_id:
            self.items_table.setRowCount(1)
            self._set_item_cell(0, 0, self.sale_details.get("legacy_description") or self.sale_details.get("notes") or self._source_label())
            self._set_item_cell(0, 1, f"{float(self.sale_details.get('total_weight') or 0):.3f} g")
            self._set_item_cell(0, 2, f"{float(self.sale_details.get('final_amount') or 0):,.2f} DA")
            self._set_item_cell(0, 3, f"{float(self.sale_details.get('paid_weight') or 0):.3f} g")
            self._set_item_cell(0, 4, f"{float(self.sale_details.get('remaining_weight') or 0):.3f} g")
            self._set_item_cell(0, 5, str(self.sale_details.get("payment_status") or "-"))
            return

        self.items_table.setRowCount(len(items))
        for row, item in enumerate(items):
            sold_weight = float(item.get("sold_weight") or item.get("weight") or 0)
            paid_weight = float(item.get("item_paid_weight") or 0)
            self._set_item_cell(row, 0, _product_line(item))
            self._set_item_cell(row, 1, f"{sold_weight:.3f} g")
            self._set_item_cell(row, 2, f"{float(item.get('sold_price') or 0):,.2f} DA")
            self._set_item_cell(row, 3, f"{paid_weight:.3f} g")
            self._set_item_cell(row, 4, f"{max(0.0, sold_weight - paid_weight):.3f} g")
            self._set_item_cell(row, 5, "Livre" if item.get("is_delivered") else "En attente")
            self.items_table.setRowHeight(row, max(self.items_table.rowHeight(row), 64))
        
        self.items_title.setVisible(bool(self.sale_id))
        self.items_table.setVisible(bool(self.sale_id))

    def _set_item_cell(self, row: int, column: int, text: str):
        item = QTableWidgetItem(str(text))
        item.setToolTip(str(text))
        if column > 0: item.setTextAlignment(Qt.AlignCenter)
        self.items_table.setItem(row, column, item)

    def _populate_payments(self):
        self.table.setRowCount(len(self.payments))
        total_paid, total_weight = 0.0, 0.0

        for row, payment in enumerate(self.payments):
            pay_id = payment.get("id", "N/A")
            operation_number = str(payment.get("operation_number") or self.sale_details.get("document_number") or self.sale_details.get("versement_number") or "").strip()
            display_number = _display_versement_number(operation_number)
            id_text = f"{display_number}\nPaiement #{pay_id}" if display_number else f"#{pay_id}"

            it_id = QTableWidgetItem(id_text)
            it_id.setTextAlignment(Qt.AlignCenter)
            it_id.setFont(QFont("", 11, QFont.Bold))
            it_id.setForeground(QColor("#7f8c8d"))

            date_val = payment.get("payment_date", "")
            it_date = QTableWidgetItem(date_val.strftime("%Y-%m-%d %H:%M") if hasattr(date_val, "strftime") else str(date_val or ""))
            it_date.setTextAlignment(Qt.AlignCenter)

            it_type = QTableWidgetItem(self._payment_type_label(payment))
            it_type.setTextAlignment(Qt.AlignCenter)

            amount = float(payment.get("amount_base") or payment.get("amount") or 0)
            total_paid += amount
            it_amt = QTableWidgetItem(f"{amount:,.2f} DA")
            it_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_amt.setFont(QFont("", 12, QFont.Bold))
            it_amt.setForeground(QColor("#27ae60"))

            weight = float(payment.get("paid_weight") or payment.get("weight") or payment.get("purchased_weight") or 0)
            total_weight += weight
            it_w = QTableWidgetItem(f"{weight:.3f} g" if weight > 0 else "-")
            it_w.setTextAlignment(Qt.AlignCenter)
            it_w.setFont(QFont("", 12, QFont.Bold))
            it_w.setForeground(QColor("#2980b9"))

            rate = _payment_rate_reference(payment)
            it_rate = QTableWidgetItem(f"{rate:,.2f} DA/g" if rate > 0 else "-")
            it_rate.setTextAlignment(Qt.AlignCenter)

            note = payment.get("note") if payment.get("note") is not None else (payment.get("notes") or payment.get("product_name") or "")
            it_note = QTableWidgetItem(str(note or ""))

            self.table.setItem(row, 0, it_id)
            self.table.setItem(row, 1, it_date)
            self.table.setItem(row, 2, it_type)
            self.table.setItem(row, 3, it_amt)
            self.table.setItem(row, 4, it_w)
            self.table.setItem(row, 5, it_rate)
            self.table.setItem(row, 6, it_note)
            self.table.setRowHeight(row, 58 if display_number else 46)

        if self.versement_id: title = f"Paiements internes du {self._versement_type_label()}"
        elif self.sale_id and self._is_credit_source(): title = "Historique des reglements credit client"
        elif self.sale_id and self._sale_is_paid() and not self.payments: title = "Paiement facture"
        elif self.sale_id: title = "Historique des versements sur produit"
        else: title = "Historique des versements libres"
        self.payments_title.setText(f"{title} - total {total_paid:,.2f} DA / {total_weight:.3f} g")

    def _payment_type_label(self, payment: dict) -> str:
        raw = _payment_type(payment)
        doc_type = _payment_document_type(payment)
        if str(payment.get("payment_document_type") or "").upper() == "PAIEMENT_VERSEMENT": return "Paiement du versement"
        if doc_type == VERSEMENT_LIBRE or raw == VERSEMENT_LIBRE: return "Versement libre"
        if raw == "CONSOMMATION_VERSEMENT_LIBRE": return "Consommation versement libre"
        if doc_type == VERSEMENT_PRODUIT or raw in PRODUCT_PAYMENT_TYPES: return "Versement sur produit"
        if doc_type == CREDIT_CLIENT or raw in CREDIT_PAYMENT_TYPES: return "Reglement credit client"
        return raw.replace("_", " ").title() if raw else "-"

    def _update_empty_state(self):
        has_payments = bool(self.payments)
        self.lbl_empty.setVisible(not has_payments)
        if has_payments: self.lbl_empty.setText("")
        elif self.versement_id: self.lbl_empty.setText("Aucun paiement interne n'est encore enregistre pour ce versement.")
        elif self.sale_id and self._is_credit_source(): self.lbl_empty.setText("Aucun reglement credit client n'est encore enregistre.")
        elif self.sale_id:
            if self._sale_is_paid(): self.lbl_empty.setText("Facture payee sans versement produit separe.")
            else: self.lbl_empty.setText("Aucun versement sur produit n'est encore enregistre pour cette facture.")
        else: self.lbl_empty.setText("Aucun versement libre n'est encore enregistre pour ce client.")

    def _has_ui_permission(self, permission_key: str) -> bool:
        permission_key = str(permission_key or "").strip()
        if not permission_key: return True
        widget = self
        while widget is not None:
            checker = getattr(widget, "has_permission", None)
            if callable(checker):
                try: return bool(checker(permission_key))
                except Exception: return False
            parent_getter = getattr(widget, "parentWidget", None)
            widget = parent_getter() if callable(parent_getter) else None
        return True

    def _update_actions(self):
        if self.versement_id:
            is_open = str(self.sale_details.get("status") or "").upper() == "OPEN"
            v_type = str(self.sale_details.get("versement_type") or "").upper()
            has_facture_ref = self._has_facture_reference()
            reversible_count = len(self._reversible_versement_payments())
            can_reverse = bool(reversible_count and self._has_reverse_versement_backend())
            can_add_payment = is_open and v_type != VERSEMENT_LIBRE and not self._versement_is_complete()
            can_create_facture = v_type != VERSEMENT_LIBRE and self._versement_is_complete() and not has_facture_ref
            can_settle = has_facture_ref and bool(self._linked_facture_sale_id()) and self._has_linked_facture_settlement_backend()

            self.btn_add_versement.setEnabled(can_add_payment and self._has_ui_permission(PERM_VERSEMENT_ADD))
            self.btn_add_versement.setText(" Versement libre" if v_type == VERSEMENT_LIBRE else " Ajouter un paiement au versement")
            self.btn_print.setEnabled(self._has_ui_permission(PERM_VERSEMENT_PRINT))
            self.btn_print.setText(" Imprimer Bon de Versement")
            self.btn_reverse_payment.setVisible(True)
            self.btn_reverse_payment.setEnabled(can_reverse and self._has_ui_permission(PERM_VERSEMENT_REVERSE_PAYMENT))
            self.btn_reverse_payment.setText(f" Annuler paiement ({reversible_count})" if reversible_count else " Annuler paiement")
            self.btn_settle_versement.setVisible(has_facture_ref)
            self.btn_settle_versement.setEnabled(can_settle and self._has_ui_permission(PERM_VERSEMENT_REGULARISE_FACTURE))
            self.btn_create_facture.setVisible(can_create_facture)
            self.btn_create_facture.setEnabled(can_create_facture and self._has_ui_permission(PERM_VERSEMENT_CREATE_FACTURE))
            return

        self.btn_create_facture.hide()
        self.btn_reverse_payment.hide()
        self.btn_settle_versement.hide()
        
        can_add_sale = bool(self.sale_id and self.sale_details and not self._sale_is_paid())
        can_add_free = bool(self.client_id and not self.sale_id)
        self.btn_add_versement.setEnabled((can_add_sale or can_add_free) and self._has_ui_permission(PERM_VERSEMENT_ADD))
        self.btn_print.setEnabled(bool(self.payments) and not (self.sale_id and self._is_credit_source()) and self._has_ui_permission(PERM_VERSEMENT_PRINT))

        if self.sale_id and self._is_credit_source():
            label, print_label = " Ajouter reglement credit client", " Impression credit dediee"
        elif self.sale_id:
            label, print_label = (" Facture payee", " Aucun Bon de Versement") if self._sale_is_paid() and not self.payments else (" Ajouter versement sur produit", " Imprimer Bon de Versement produit")
        else:
            label, print_label = " Ajouter versement libre", " Imprimer Bon de Versement libre"
            
        self.btn_add_versement.setText(label)
        self.btn_print.setText(print_label)

    def _has_reverse_versement_backend(self) -> bool:
        client_payments = getattr(self.manager, "client_payments", None)
        return bool(client_payments and hasattr(client_payments, "reverse_versement_payment"))

    def _has_linked_facture_settlement_backend(self) -> bool:
        sales = getattr(self.manager, "sales", None)
        return bool(sales and hasattr(sales, "delete_sale"))

    def _has_facture_reference(self) -> bool:
        return bool(_positive_int(self.sale_details.get("linked_sale_id")) or _positive_int(self.sale_details.get("source_facture_sale_id")) or str(self.sale_details.get("facture_number") or "").strip())

    def _linked_facture_sale_id(self) -> int:
        details = self.sale_details or {}
        for key in ("linked_sale_id", "source_facture_sale_id"):
            if sale_id := _positive_int(details.get(key)): return sale_id
        if self._has_facture_reference(): return _positive_int(details.get("sale_id"))
        return 0

    def _facture_reference_label(self) -> str:
        details = self.sale_details or {}
        if facture_number := str(details.get("facture_number") or "").strip(): return facture_number
        for key in ("linked_sale_id", "source_facture_sale_id"):
            if sale_id := _positive_int(details.get(key)): return f"#{sale_id:05d}"
        return "la facture liee"

    def _linked_facture_reversal_message(self) -> str:
        return (f"Le versement {_top_level_versement_number(self.sale_details, self.versement_id)} contient bien un paiement, "
                f"mais il est verrouille parce qu'il est deja lie a la facture {self._facture_reference_label()}.\n\n"
                "Annulez d'abord la facture liee, puis revenez corriger le versement si necessaire.")

    def _reversible_versement_payments(self) -> list[dict]:
        self._last_reversal_diagnostics = []
        if not self.versement_id: return []
        if str(self.sale_details.get("status") or self.sale_details.get("document_status") or "").upper() in {"CANCELLED", "ABANDONED"}: return []
        if self._has_facture_reference(): return []

        reversed_ids = self._locally_reversed_payment_ids()
        rows, diagnostics = [], []
        for payment in self.raw_payments:
            diagnostic = self._reversal_diagnostic_for_payment(payment, reversed_ids)
            diagnostics.append(diagnostic)
            if diagnostic["reversible"]: rows.append(dict(payment))
        self._last_reversal_diagnostics = diagnostics
        return rows

    def _locally_reversed_payment_ids(self) -> set[int]:
        reversed_ids = set()
        pattern = re.compile(rf"{re.escape(VERSEMENT_PAYMENT_REVERSAL_MARKER)}(\d+)")
        for payment in self.raw_payments:
            if match := pattern.search(str(payment.get("notes") or payment.get("note") or "")):
                reversed_ids.add(int(match.group(1)))
        return reversed_ids

    @staticmethod
    def _reversal_diagnostic_for_payment(payment: dict, reversed_ids: set[int] | None = None) -> dict:
        reversed_ids = reversed_ids or set()
        pay_id = _positive_int(payment.get("id"))
        source_type, payment_method = str(payment.get("source_type") or "").upper(), str(payment.get("payment_method") or "").upper()
        notes = str(payment.get("notes") or payment.get("note") or "")
        amount, weight = _safe_float(_first_non_empty(payment.get("amount_base"), payment.get("amount"))), _safe_float(_first_non_empty(payment.get("paid_weight"), payment.get("weight"), payment.get("purchased_weight")))
        
        reason = "reversible"
        if not pay_id: reason = "missing_payment_id"
        elif pay_id in reversed_ids: reason = "already_reversed_by_marker"
        elif source_type == "CORRECTION": reason = "correction_source"
        elif payment_method == "REVERSAL": reason = "reversal_method"
        elif VERSEMENT_PAYMENT_REVERSAL_MARKER in notes: reason = "reversal_marker_on_row"
        elif amount <= 0.001 and weight <= 0.001: reason = "non_positive_amount_and_weight"
        
        return {"id": pay_id, "reversible": reason == "reversible", "reason": reason}

    def _no_reversible_payment_message(self) -> str:
        if self._has_facture_reference(): return self._linked_facture_reversal_message()
        if not self.raw_payments: return "Aucun paiement reversible n'est disponible pour ce versement."
        
        counts = {}
        for diag in (getattr(self, "_last_reversal_diagnostics", []) or []):
            counts[diag.get("reason", "unknown")] = counts.get(diag.get("reason", "unknown"), 0) + 1
            
        if not counts: return "Aucun paiement reversible n'est disponible pour ce versement."
        lines = ["Aucun paiement reversible n'est disponible pour ce versement.\nDiagnostic:"]
        for reason in sorted(counts): lines.append(f"- {reason.replace('_', ' ')}: {counts[reason]}")
        return "\n".join(lines)

    def _sale_is_paid(self) -> bool:
        if str(self.sale_details.get("payment_status") or "").strip().lower() == "paid": return True
        return self.sale_id and float(self.sale_details.get("remaining_amount") or max(0.0, float(self.sale_details.get("final_amount") or self.sale_details.get("total_amount") or 0) - float(self.sale_details.get("paid_amount") or 0))) <= 0.05 and float(self.sale_details.get("remaining_weight") or 0) <= 0.005

    def _versement_is_complete(self) -> bool:
        if not self.versement_id or str(self.sale_details.get("versement_type") or "").upper() == VERSEMENT_LIBRE: return False
        if str(self.sale_details.get("status") or self.sale_details.get("document_status") or "").upper() == "PAID": return True

        total_a, paid_a, rem_a = self.sale_details.get("total_amount") or self.sale_details.get("final_amount"), self.sale_details.get("paid_amount"), self.sale_details.get("remaining_amount")
        total_w, paid_w, rem_w = self.sale_details.get("total_weight"), self.sale_details.get("paid_weight"), self.sale_details.get("remaining_weight")

        has_a = any(v not in (None, "") for v in (total_a, paid_a, rem_a))
        has_w = any(v not in (None, "") for v in (total_w, paid_w, rem_w))
        if not has_a and not has_w: return False

        amount_complete = not has_a or (_safe_float(rem_a) if rem_a not in (None, "") else max(0.0, _safe_float(total_a) - _safe_float(paid_a))) <= 0.05 or _safe_float(paid_a) >= (_safe_float(total_a) - 0.05)
        weight_complete = not has_w or _safe_float(total_w) <= 0.005 or (_safe_float(rem_w) if rem_w not in (None, "") else max(0.0, _safe_float(total_w) - _safe_float(paid_w))) <= 0.005 or _safe_float(paid_w) >= (_safe_float(total_w) - 0.005)
        return amount_complete and weight_complete

    def _create_facture_from_versement(self, _checked=False, *, ask_confirmation: bool = True) -> bool:
        if not self.versement_id or not self._has_ui_permission(PERM_VERSEMENT_CREATE_FACTURE): return False
        if self._has_facture_reference():
            QMessageBox.information(self, "Facture", "Une facture est deja liee a ce versement.")
            return False
        if not self._versement_is_complete():
            QMessageBox.information(self, "Facture", "Le versement n'est pas encore complet.")
            return False
        if ask_confirmation and QMessageBox.question(self, "Versement complet - creer facture", "Creer une facture finale pour ce versement complet ?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return False
        
        ok, sale_id = self.manager.sales.create_facture_from_versement(self.versement_id, user_id=active_user_id.get())
        if not ok:
            QMessageBox.warning(self, "Facture", "Impossible de creer la facture depuis ce versement.")
            return False
            
        self.refresh_data()
        self._refresh_parent_views()
        QMessageBox.information(self, "Facture", f"Facture creee: {f'#{int(sale_id):05d}' if str(self._facture_reference_label()).startswith('#') and sale_id else self._facture_reference_label()}.")
        return True

    def _offer_facture_creation_after_completed_payment(self) -> bool:
        if not self.versement_id or not self._has_ui_permission(PERM_VERSEMENT_CREATE_FACTURE) or self._has_facture_reference() or not self._versement_is_complete(): return False
        if QMessageBox.question(self, "Versement complet", "Le paiement final est enregistre et le versement est complet.\nCreer la facture finale maintenant ?", QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes:
            return self._create_facture_from_versement(ask_confirmation=False)
        return False

    def _open_reverse_versement_payment_dialog(self):
        if not self._has_ui_permission(PERM_VERSEMENT_REVERSE_PAYMENT): return
        if not self.versement_id:
            QMessageBox.information(self, "Annulation", "Le versement est introuvable.")
            return
        if self._has_facture_reference():
            self._open_versement_settlement_dialog()
            return
        if not self._has_reverse_versement_backend():
            QMessageBox.information(self, "Annulation", "Le module d'annulation des paiements versement n'est pas disponible.")
            return

        payments = self._reversible_versement_payments()
        if not payments:
            QMessageBox.information(self, "Annulation", self._no_reversible_payment_message())
            return

        dialog = VersementPaymentReversalDialog(self.sale_details, payments, parent=self)
        if dialog.exec() != QDialog.Accepted: return

        payment = dialog.selected_payment()
        if not (payment_id := _positive_int((payment or {}).get("id"))):
            QMessageBox.warning(self, "Annulation", "Paiement sélectionné invalide.")
            return

        if QMessageBox.question(self, "Confirmer l'annulation", f"Annuler le paiement #{payment_id} ?\n\nMontant: {_safe_float(payment.get('amount_base') or payment.get('amount')):,.2f} DA\nPoids: {_safe_float(payment.get('paid_weight') or payment.get('weight') or payment.get('purchased_weight')):.3f} g\nUne écriture d'annulation sera enregistrée.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return

        try: reversal_id = self.manager.client_payments.reverse_versement_payment(payment_id, user_id=active_user_id.get(), reason=dialog.reason())
        except TypeError: reversal_id = self.manager.client_payments.reverse_versement_payment(payment_id)
        
        if not reversal_id:
            QMessageBox.warning(self, "Annulation", "Impossible d'annuler ce paiement. Il est peut-être déjà annulé ou lié à une facture.")
            self.refresh_data()
            return

        self.refresh_data()
        self._refresh_parent_views()
        QMessageBox.information(self, "Annulation", "Paiement annulé dans l'historique du versement.")

    def _open_versement_settlement_dialog(self):
        if not self._has_ui_permission(PERM_VERSEMENT_REGULARISE_FACTURE): return
        if not self.versement_id or not self._has_facture_reference():
            QMessageBox.information(self, "Regularisation", "Aucune facture liee n'est disponible pour ce versement.")
            return
        
        dialog = VersementSettlementDialog(self.sale_details, self._facture_reference_label(), self._linked_facture_sale_id(), bool(self._linked_facture_sale_id() and self._has_linked_facture_settlement_backend()), parent=self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_action() == VersementSettlementDialog.ACTION_CANCEL_FACTURE:
            self._cancel_linked_facture_for_settlement(self._linked_facture_sale_id())

    def _cancel_linked_facture_for_settlement(self, sale_id: int):
        if not self._has_ui_permission(PERM_VERSEMENT_REGULARISE_FACTURE) or not (sale_id := _positive_int(sale_id)) or not self._has_linked_facture_settlement_backend():
            QMessageBox.warning(self, "Regularisation", "La facture liee ne peut pas etre retrouvee automatiquement.")
            return
        if QMessageBox.question(self, "Confirmer regularisation", f"Annuler {self._facture_reference_label()} pour liberer le versement ?\n\nLa facture sera retiree des vues actives, puis le versement pourra etre corrige.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
        
        try: ok = bool(self.manager.sales.delete_sale(sale_id))
        except Exception as exc:
            QMessageBox.critical(self, "Regularisation", f"Erreur lors de l'annulation de la facture:\n{exc}")
            return
            
        if not ok:
            QMessageBox.warning(self, "Regularisation", "Impossible d'annuler la facture liee.")
            return
            
        QMessageBox.information(self, "Regularisation", "Facture liee annulee. Le versement est maintenant disponible pour correction.")
        self.refresh_data()
        self._refresh_parent_views()

    def _open_add_versement_dialog(self):
        if not self._has_ui_permission(PERM_VERSEMENT_ADD): return
        if self.versement_id:
            dialog = VersementPaymentEntryDialog(self.sale_details, self.manager, parent=self)
            if dialog.exec() == QDialog.Accepted:
                if not self._add_internal_versement_payment(dialog.get_data()):
                    QMessageBox.warning(self, "Versement", "Impossible d'enregistrer ce paiement.")
                    return
                self.refresh_data()
                self._refresh_parent_views()
                if not self._offer_facture_creation_after_completed_payment(): QMessageBox.information(self, "Versement", "Paiement ajoute au versement.")
            return

        dialog = VersementEntryDialog(self.sale_details, self.manager, parent=self, allow_free=not bool(self.sale_id))
        if dialog.exec() == QDialog.Accepted:
            data = dialog.get_payment_data()
            if data["mode"] == VersementEntryDialog.MODE_SALE: ok = self._add_sale_versement(data)
            elif data["mode"] == VersementEntryDialog.MODE_FREE: ok = False if self.sale_id else self._add_free_versement(data)
            else: ok = False

            if not ok:
                QMessageBox.warning(self, "Versement", "Impossible d'enregistrer ce versement.")
                return

            self.refresh_data()
            self._refresh_parent_views()
            QMessageBox.information(self, "Versement", "Versement enregistré.")

    def _add_internal_versement_payment(self, data: dict) -> bool:
        if not self.versement_id or not hasattr(self.manager, "client_payments"): return False
        notes = data.get("notes") or ""
        cash_transaction = self._cash_transaction(data, f"Paiement versement #{int(self.versement_id):05d} | {notes}", "VERSEMENT_PAYMENT")
        try: return bool(self.manager.client_payments.add_versement_payment(self.versement_id, data["amount"], paid_weight=data.get("paid_weight") or 0, current_gold_rate=data.get("current_gold_rate") or 0, notes=notes, cash_transaction=cash_transaction, user_id=active_user_id.get(), payment_method="CASH" if cash_transaction else None))
        except TypeError: return bool(self.manager.client_payments.add_versement_payment(self.versement_id, data["amount"], paid_weight=data.get("paid_weight") or 0, current_gold_rate=data.get("current_gold_rate") or 0, notes=notes))

    def _add_sale_versement(self, data: dict) -> bool:
        if not self.sale_id: return False
        notes = data.get("notes") or ""
        cash_transaction = self._cash_transaction(data, f"{'Reglement credit client' if self._is_credit_source() else 'Versement sur produit'} #{int(self.sale_id):05d} | {notes}")
        try: return bool(self.manager.sales.add_payment(self.sale_id, data["amount"], current_gold_rate=data["current_gold_rate"], notes=notes, cash_transaction=cash_transaction, user_id=active_user_id.get()))
        except TypeError: return bool(self.manager.sales.add_payment(self.sale_id, data["amount"], data["current_gold_rate"], notes))

    def _add_free_versement(self, data: dict) -> bool:
        if not self.client_id or not hasattr(self.manager, "client_payments"): return False
        notes, purchased_weight, current_gold_rate = data.get("notes") or "", float(data.get("purchased_weight") or 0), float(data.get("current_gold_rate") or 0)
        
        if data.get("track_weight") and purchased_weight > 0:
            notes = f"{notes} | Poids acquis: {purchased_weight:.3f} g @ {current_gold_rate:,.2f} DA/g" if notes else f"Poids acquis: {purchased_weight:.3f} g @ {current_gold_rate:,.2f} DA/g"
            if hasattr(self.manager.client_payments, "create_versement"): return bool(self.manager.client_payments.create_versement(client_id=self.client_id, versement_type=VERSEMENT_LIBRE, total_amount=data["amount"], total_weight=purchased_weight, initial_payment_amount=data["amount"], initial_paid_weight=purchased_weight, currency_id=data.get("currency_id") or 1, user_id=active_user_id.get(), notes=notes, metal_purity=data.get("metal_purity_at_payment") or 0, metal_rate_reference=current_gold_rate, cash_transaction=self._cash_transaction(data, f"Versement Libre | {notes}", "VERSEMENT_PAYMENT")))
            return False

        cash_transaction = self._cash_transaction(data, f"Versement Libre | {notes}", "VERSEMENT_PAYMENT")
        if hasattr(self.manager.client_payments, "create_free_versement"): return bool(self.manager.client_payments.create_free_versement(client_id=self.client_id, amount=data["amount"], user_id=active_user_id.get(), notes=notes, currency_id=data.get("currency_id") or 1, cash_transaction=cash_transaction))
        if hasattr(self.manager.client_payments, "create_versement"): return bool(self.manager.client_payments.create_versement(client_id=self.client_id, versement_type=VERSEMENT_LIBRE, total_amount=data["amount"], initial_payment_amount=data["amount"], currency_id=data.get("currency_id") or 1, user_id=active_user_id.get(), notes=notes, cash_transaction=cash_transaction))
        return False

    def _cash_transaction(self, data: dict, description: str, transaction_type: str = "DEBT_PAYMENT") -> dict | None:
        if not data.get("apply_caisse") or not data.get("location_id"): return None
        return {"location_id": data.get("location_id"), "currency_id": data.get("currency_id") or 1, "transaction_type": transaction_type, "description": description.strip(" |"), "session_id": self._active_session_id(data.get("location_id"))}

    def _active_session_id(self, location_id):
        try: return next((s.get("id") for s in [self.manager.sessions.get_active_session_by_user(active_user_id.get())] if s and int(s.get("location_id") or 0) == int(location_id)), None) if active_user_id.get() and hasattr(self.manager, "sessions") else None
        except Exception: return None

    def _refresh_parent_views(self):
        if self.parent():
            if hasattr(self.parent(), "load_excel_data"): self.parent().load_excel_data(reset=True)
            if hasattr(self.parent(), "load_credit_client_data"): self.parent().load_credit_client_data()
            if hasattr(self.parent(), "load_sales"): self.parent().load_sales(reset=False)

    def print_receipt_via_parent(self):
        if not getattr(self, "_has_ui_permission", lambda _key: True)(PERM_VERSEMENT_PRINT): return QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'imprimer un Bon de Versement.")
        if self.versement_id: return self.parent().print_versement_document_receipt(self.versement_id) if self.parent() and hasattr(self.parent(), "print_versement_document_receipt") else self._print_top_level_versement_receipt()
        if self.sale_id and self._is_credit_source(): return QMessageBox.information(self, "Credit client", "Le credit client utilise un parcours dedie et ne s'imprime pas comme un Bon de Versement ordinaire.")
        if self.parent() and hasattr(self.parent(), "print_versement_receipt") and self.sale_id and any(_is_product_versement_payment(p) for p in self.payments): return self.parent().print_versement_receipt(self.sale_id)
        if not self.payments: return QMessageBox.information(self, "Versement", "Aucun versement a imprimer.")
        try: self._print_sale_versement_receipt() if self.sale_id else self._print_free_versement_receipt()
        except Exception as exc: QMessageBox.critical(self, "Erreur", f"Erreur lors de la generation du recu :\n{exc}")

    def _print_top_level_versement_receipt(self):
        if self.versement_id: self._print_free_versement_receipt() if str(self.sale_details.get("versement_type") or "").upper() == VERSEMENT_LIBRE else self._print_sale_versement_receipt()

    def _print_sale_versement_receipt(self):
        details = self.sale_details or self._load_details()
        if self.versement_id:
            payments, v_num, v_type = [], _top_level_versement_number(details, self.versement_id), str(details.get("versement_type") or VERSEMENT_PRODUIT).upper()
            for p in self.payments: payments.append({**p, "operation_number": v_num, "receipt_number": v_num, "document_type": v_type, "payment_type": v_type, "amount": float(p.get("amount_base") or p.get("amount") or 0), "purchased_weight": float(p.get("paid_weight") or 0)})
            if not payments: payments.append({"id": details.get("id"), "operation_number": v_num, "receipt_number": v_num, "document_type": v_type, "payment_type": v_type, "amount": float(details.get("paid_amount") or 0), "purchased_weight": float(details.get("paid_weight") or 0), "payment_date": details.get("opened_at")})
            
            items_for_pdf, total_qty = [], 0.0
            for item in details.get("items", []) or []:
                t_w, is_w = float(item.get("total_weight") or 0), float(item.get("total_weight") or 0) > 0 or str(item.get("item_kind") or "").upper() == "WEIGHT"
                p_a, r_a, r_w = self._versement_item_amounts(item)
                items_for_pdf.append({"name": item.get("description") or "Article", "barcode": item.get("item_barcode") or item.get("barcode"), "inventory_id": item.get("inventory_id"), "item_type": "WEIGHT" if is_w else "QTY", "cart_sold_weight": t_w, "cart_sold_qty": 1, "cart_line_total": float(item.get("total_amount") or 0), "allocated_payment": p_a, "item_paid_amount": p_a, "item_paid_weight": float(item.get("paid_weight") or 0), "item_remaining_amount": r_a, "item_remaining_weight": r_w, "status": item.get("status")})
                if not is_w: total_qty += 1

            data = {"customer_name": details.get("client_name") or self._client_name(self.client_id) or "Passager", "sale_id": details.get("linked_sale_id") or details.get("sale_id"), "facture_number": str(details.get("facture_number") or "").strip(), "items": items_for_pdf, "total_price": float(details.get("total_amount") or 0), "total_weight": float(details.get("total_weight") or 0), "total_quantity": total_qty, "total_paid": float(details.get("paid_amount") or 0), "remaining_amount": float(details.get("remaining_amount") or 0), "remaining_weight": float(details.get("remaining_weight") or 0), "remaining_quantity": 0, "versements": payments, "exact_paid_weight": float(details.get("paid_weight") or 0)}
            
            if pdf_path := ReceiptGenerator.generate_product_versement_receipt(data, os.path.abspath(os.path.join(self._receipt_client_dir(data["customer_name"]), build_product_versement_filename(data)))):
                if os.path.exists(pdf_path): QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))
            return

        payments = [dict(p) for p in self.payments if _is_product_versement_payment(p)]
        if not payments: return QMessageBox.information(self, "Versement", "Aucun versement sur produit a imprimer.")
        
        items_for_pdf, t_p_w, r_t_w, t_qty = [], 0.0, 0.0, 0.0
        for item in details.get("items", []) or []:
            s_w, p_w, s_q = float(item.get("sold_weight") or item.get("weight") or 0), float(item.get("item_paid_weight") or 0), float(item.get("sold_qty") or item.get("sold_quantity") or item.get("quantity") or 1)
            items_for_pdf.append({**item, "item_type": "WEIGHT" if s_w > 0 else "QTY", "cart_sold_weight": s_w, "cart_sold_qty": s_q, "cart_line_total": float(item.get("sold_price") or item.get("cart_line_total") or 0), "allocated_payment": float(item.get("allocated_payment") or 0), "item_paid_weight": p_w})
            r_t_w, t_p_w = r_t_w + s_w, t_p_w + p_w
            if s_w <= 0: t_qty += s_q

        r_t_w, t_p_w = r_t_w if r_t_w > 0 else float(details.get("total_weight") or 0), t_p_w if t_p_w > 0 else float(details.get("paid_weight") or 0)
        c_name, t_p, p_a = details.get("client_name") or self._client_name(self.client_id) or "Passager", float(details.get("final_amount") or details.get("total_amount") or 0), float(details.get("paid_amount") or sum(float(p.get("amount") or 0) for p in self.payments))
        
        data = {"customer_name": c_name, "sale_id": self.sale_id, "facture_number": details.get("facture_number") or "", "items": items_for_pdf, "total_price": t_p, "total_weight": r_t_w, "total_quantity": t_qty, "total_paid": p_a, "remaining_amount": float(details.get("remaining_amount") or max(0.0, t_p - p_a)), "remaining_weight": float(details.get("remaining_weight") or max(0.0, r_t_w - t_p_w)), "remaining_quantity": details.get("remaining_quantity") or 0, "versements": payments, "exact_paid_weight": t_p_w}
        
        if pdf_path := ReceiptGenerator.generate_product_versement_receipt(data, os.path.abspath(os.path.join(self._receipt_client_dir(c_name), build_product_versement_filename(data)))):
            if os.path.exists(pdf_path): QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))

    def _print_free_versement_receipt(self):
        c_name = self.sale_details.get("client_name") or self._client_name(self.client_id)
        if self.versement_id:
            amt, u_amt = float(self.sale_details.get("total_amount") or self.sale_details.get("paid_amount") or 0), float(self.sale_details.get("used_amount") or 0)
            data = {"customer_name": c_name, "phone": self.sale_details.get("client_phone") or self.sale_details.get("phone") or "", "versements": [{"id": self.sale_details.get("id") or self.versement_id, "operation_number": _top_level_versement_number(self.sale_details, self.versement_id), "receipt_number": _top_level_versement_number(self.sale_details, self.versement_id), "document_type": VERSEMENT_LIBRE, "payment_type": VERSEMENT_LIBRE, "amount": amt, "used_amount": u_amt, "remaining_amount": float(self.sale_details.get("available_amount") or max(0.0, amt - u_amt)), "payment_date": self.sale_details.get("opened_at") or datetime.datetime.now(), "notes": self.sale_details.get("notes") or ""}]}
        else:
            payments = [dict(p) for p in self.payments if _is_free_versement_payment(p)]
            if not payments: return QMessageBox.information(self, "Versement", "Aucun versement libre a imprimer.")
            data = {"customer_name": c_name, "phone": self.sale_details.get("phone", ""), "versements": payments}

        if pdf_path := ReceiptGenerator.generate_global_versement_receipt(data, os.path.abspath(os.path.join(self._receipt_client_dir(c_name), build_free_versement_filename(data, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'))))):
            if os.path.exists(pdf_path): QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))

    def _receipt_client_dir(self, client_name: str) -> str:
        cfg, _ = PdfHelper.load_pdf_config()
        d = os.path.join(cfg.get("invoice_path", "./factures"), re.sub(r'[\\/*?:"<>|]', "", str(client_name or "")).strip() or "Client")
        os.makedirs(d, exist_ok=True)
        return d