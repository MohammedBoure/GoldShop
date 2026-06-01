# ui/widgets/sales/invoice_dialogs.py

import datetime

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLabel, QLineEdit, QCheckBox, QComboBox,
    QMessageBox
)
from PySide6.QtCore import Qt
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.invoice_generator import PdfHelper

VERSEMENT_PRODUIT = "VERSEMENT_PRODUIT"
PRODUCT_PAYMENT_TYPES = {
    "ACOMPTE_PRODUIT",
    "PAIEMENT_FACTURE",
    "VERSEMENT_PRODUIT",
    "CORRECTION_ADMIN",
}
CREDIT_PAYMENT_TYPES = {
    "CREDIT_CLIENT",
    "LEGACY_CLIENT_CREDIT",
    "LEGACY_CLIENT_CREDIT_PAYMENT",
    "LEGACY_OPENING_BALANCE",
}
CREDIT_DOCUMENT_TYPES = {"CREDIT_CLIENT"}


def _safe_float(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_datetime(value):
    if hasattr(value, "date"):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    candidates = [text, text[:19], text[:16], text[:10]]
    for candidate in candidates:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.datetime.strptime(candidate, fmt)
            except ValueError:
                continue
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_product_versement_payment(payment: dict) -> bool:
    if not payment:
        return False
    document_type = str(payment.get("document_type") or payment.get("client_document_type") or "").upper()
    payment_type = str(payment.get("payment_type") or "").upper()
    if document_type in CREDIT_DOCUMENT_TYPES or payment_type in CREDIT_PAYMENT_TYPES:
        return False
    if _safe_float(payment.get("amount")) <= 0.001:
        return False
    if document_type == VERSEMENT_PRODUIT or payment_type in PRODUCT_PAYMENT_TYPES:
        return True
    has_legacy_receipt = any(
        payment.get(key)
        for key in ("versement_operation_id", "operation_number", "receipt_number")
    )
    return has_legacy_receipt and not document_type and not payment_type


class AddNoteDialog(QDialog):
    """
    نافذة بسيطة لإدخال نص ملاحظة جديدة وحفظها في قاعدة البيانات.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ajouter une nouvelle note")
        self.resize(450, 180)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLabel { font-size: 14px; font-weight: bold; color: #2c3e50; }
            QLineEdit { 
                font-size: 15px; 
                padding: 10px; 
                border-radius: 8px; 
                border: 1px solid #bdc3c7; 
                background-color: #f8f9fa; 
            }
            QLineEdit:focus { border: 2px solid #3498db; }
        """)
        self.vkb = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        lbl = QLabel("Saisissez le texte de la nouvelle note :")
        layout.addWidget(lbl)

        self.input_note = QLineEdit()
        self.input_note.setPlaceholderText("Ex: Produit sans garantie...")
        layout.addWidget(self.input_note)

        btn_layout = QHBoxLayout()

        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("""
            QPushButton {
                background-color: #34495e; color: white; border-radius: 8px;
                padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        btn_kb.clicked.connect(self.show_vkb)

        btn_ok = QPushButton(" Confirmer")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setStyleSheet("""
            QPushButton {
                background-color: #27ae60; color: white; border-radius: 8px;
                padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #2ecc71; }
        """)
        btn_ok.clicked.connect(self.accept)

        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c; color: white; border-radius: 8px;
                padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #c0392b; }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_kb)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

    def show_vkb(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def get_text(self) -> str:
        return self.input_note.text().strip()


# ---------------------------------------------------------------------------

class InvoiceItemsDialog(QDialog):
    """
    نافذة تسمح باختيار ملاحظات لكل سطر منتج قبل توليد الفاتورة،
    مع خيار إضافة ملاحظات جديدة إلى قاعدة البيانات مباشرةً.
    """

    def __init__(self, sale_details, manager, parent=None):
        super().__init__(parent)
        self.sale_details = sale_details
        self.manager = manager
        self.inputs = []

        self.saved_notes = [""] + self.manager.invoice_notes.get_all_notes()

        self.setWindowTitle("📝 Détails de la Facture")
        self.resize(700, 480)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QComboBox { 
                font-size: 14px; padding: 6px; border-radius: 6px;
                border: 1px solid #e0e0e0; background-color: #f8f9fa;
            }
            QComboBox:focus { border: 2px solid #3498db; }
            QComboBox::drop-down { border: none; width: 25px; }
            QTableWidget { border: 1px solid #eee; border-radius: 8px; }
            QHeaderView::section {
                background-color: #f8f9fa; font-weight: bold; padding: 8px; border: none;
            }
            QPushButton#btnAddNote {
                background-color: #2ecc71; color: white; font-weight: bold;
                border-radius: 6px; padding: 6px 15px; font-size: 13px;
            }
            QPushButton#btnAddNote:hover { background-color: #27ae60; }
        """)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # Header
        header_layout = QHBoxLayout()
        lbl_title = QLabel(f"Articles pour la Vente #{self.sale_details.get('id', 0):05d}")
        lbl_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()

        btn_add_note = QPushButton("➕ Ajouter une nouvelle note")
        btn_add_note.setObjectName("btnAddNote")
        btn_add_note.setCursor(Qt.PointingHandCursor)
        btn_add_note.clicked.connect(self.add_new_note_to_db)
        header_layout.addWidget(btn_add_note)
        layout.addLayout(header_layout)

        # Items table
        items = self.sale_details.get('items', [])
        self.table = QTableWidget(len(items), 2)
        self.table.setHorizontalHeaderLabels(["Article", "Choisir une note existante"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.NoSelection)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)

        for row, item in enumerate(items):
            item_name = item.get('item_name') or item.get('name') or 'Article'
            cell_name = QTableWidgetItem(item_name)
            cell_name.setFlags(cell_name.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, cell_name)

            combo_box = QComboBox()
            combo_box.setEditable(False)
            combo_box.addItems(self.saved_notes)
            self.table.setCellWidget(row, 1, combo_box)
            self.inputs.append(combo_box)
            self.table.setRowHeight(row, 45)

        layout.addWidget(self.table)

        # Show only real product-payment history on the facture PDF.
        has_printable_history = bool(self.get_printable_payment_history())
        self.chk_show_history = QCheckBox(
            " Afficher les versements sur produit de cette facture"
        )
        _, pdf_cfg = PdfHelper.load_pdf_config()
        self.chk_show_history.setChecked(
            has_printable_history and pdf_cfg["display"].get("show_history", True)
        )
        self.chk_show_history.setEnabled(has_printable_history)
        self.chk_show_history.setCursor(Qt.PointingHandCursor)
        if has_printable_history:
            self.chk_show_history.setToolTip("Ajoute uniquement les vrais versements sur produit lies a cette facture.")
        else:
            self.chk_show_history.setToolTip("Aucun versement sur produit separe n'est lie a cette facture.")
        self.chk_show_history.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #34495e; padding: 5px;"
        )
        layout.addWidget(self.chk_show_history)

        # Generate button
        btn_generate = QPushButton(" Générer la Facture")
        btn_generate.setIcon(qta.icon("fa5s.file-pdf", color="white"))
        btn_generate.setFixedHeight(45)
        btn_generate.setCursor(Qt.PointingHandCursor)
        btn_generate.setStyleSheet("""
            QPushButton {
                background-color: #3498db; color: white;
                font-weight: bold; border-radius: 8px; font-size: 15px;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_generate.clicked.connect(self.accept)
        layout.addWidget(btn_generate)

    def add_new_note_to_db(self):
        dialog = AddNoteDialog(self)
        if dialog.exec() == QDialog.Accepted:
            new_note = dialog.get_text()
            if new_note:
                if self.manager.invoice_notes.add_note(new_note):
                    QMessageBox.information(self, "Succès", "La note a été ajoutée au système avec succès.")
                    self.saved_notes.append(new_note)
                    self.saved_notes.sort()
                    for combo in self.inputs:
                        combo.clear()
                        combo.addItems(self.saved_notes)
                        combo.setCurrentText(new_note)
                else:
                    QMessageBox.warning(self, "Erreur", "Une erreur s'est produite ou la note existe déjà.")

    def get_modified_items(self) -> list:
        items = self.sale_details.get('items', [])
        modified_items = []
        for row, item in enumerate(items):
            new_item = dict(item)
            new_item['custom_note'] = self.inputs[row].currentText().strip()
            modified_items.append(new_item)
        return modified_items

    def should_show_history(self) -> bool:
        return self.chk_show_history.isChecked() and bool(self.get_printable_payment_history())

    def get_printable_payment_history(self) -> list:
        payments = [
            dict(payment)
            for payment in self.sale_details.get('payments_history', []) or []
            if _is_product_versement_payment(payment)
        ]
        if self._looks_like_initial_full_facture_payment(payments):
            return []
        return payments

    def _looks_like_initial_full_facture_payment(self, payments: list[dict]) -> bool:
        if len(payments) != 1:
            return False

        status = str(self.sale_details.get("payment_status") or "").strip().lower()
        total = _safe_float(
            self.sale_details.get("final_amount")
            or self.sale_details.get("total_amount")
            or 0
        )
        paid = _safe_float(self.sale_details.get("paid_amount"))
        remaining = _safe_float(
            self.sale_details.get("remaining_amount"),
            max(0.0, total - paid),
        )
        remaining_weight = _safe_float(self.sale_details.get("remaining_weight"))
        if status != "paid" and (remaining > 0.05 or remaining_weight > 0.005):
            return False

        payment = payments[0]
        amount = _safe_float(payment.get("amount"))
        if total > 0 and amount < total - 0.05:
            return False

        total_weight = _safe_float(self.sale_details.get("total_weight"))
        payment_weight = _safe_float(payment.get("weight") or payment.get("purchased_weight"))
        if total_weight > 0.005 and payment_weight > 0 and payment_weight < total_weight - 0.005:
            return False

        sale_date = _parse_datetime(self.sale_details.get("sale_date"))
        payment_date = _parse_datetime(payment.get("payment_date"))
        if sale_date and payment_date:
            try:
                if payment_date.date() > sale_date.date():
                    return False
            except AttributeError:
                return False
        return True
