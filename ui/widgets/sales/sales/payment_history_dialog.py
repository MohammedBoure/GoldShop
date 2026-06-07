# ui\widgets\sales\sales\payment_history_dialog.py

from __future__ import annotations

import datetime
import json
import logging
import os
import re

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QApplication,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from database.system_logger import active_user_id
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad
from ui.tools.invoice_generator import (
    PdfHelper,
    ReceiptGenerator,
    build_free_versement_filename,
    build_product_versement_filename,
)

VERSEMENT_LIBRE = "VERSEMENT_LIBRE"
VERSEMENT_PRODUIT = "VERSEMENT_PRODUIT"
CREDIT_CLIENT = "CREDIT_CLIENT"
PERM_VERSEMENT_VIEW = "versement_view"
PERM_VERSEMENT_ADD = "act_versement_add"
PERM_VERSEMENT_PRINT = "act_versement_print"
PERM_VERSEMENT_CREATE_FACTURE = "act_versement_create_facture"
PERM_VERSEMENT_REVERSE_PAYMENT = "act_versement_reverse_payment"
PERM_VERSEMENT_REGULARISE_FACTURE = "act_versement_regularise_facture"
PERM_VERSEMENT_WITHDRAW_FREE = "act_versement_withdraw_free"
logger = logging.getLogger("JEWELLERY_SYS")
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
CREDIT_SOURCE_TYPES = {
    "LEGACY_CLIENT_CREDIT",
    "LEGACY_OPENING_BALANCE",
}
VERSEMENT_PAYMENT_REVERSAL_MARKER = "REVERSAL_OF_CVP:"


class ReadOnlyTableTextDelegate(QStyledItemDelegate):
    """Open a selectable read-only text editor on double click."""

    def createEditor(self, parent, option, index):
        editor = QTextEdit(parent)
        editor.setReadOnly(True)
        editor.setFrameShape(QFrame.NoFrame)
        editor.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        return editor

    def setEditorData(self, editor, index):
        editor.setPlainText(str(index.data(Qt.DisplayRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index):
        return


def _log_payment_history_event(level: str, message: str, **context) -> None:
    try:
        payload = json.dumps(context, default=str, ensure_ascii=True, sort_keys=True)
    except TypeError:
        payload = str(context)
    log_method = getattr(logger, level, logger.info)
    log_method(f"{message} | {payload}")


def _clean_text(value) -> str:
    return str(value or "").strip()


def _format_purity(value) -> str:
    if value in (None, ""):
        return ""
    try:
        numeric = float(value)
        text = f"{numeric:.0f}" if numeric.is_integer() else f"{numeric:g}"
    except (TypeError, ValueError):
        text = str(value).strip()
    if not text:
        return ""
    return text if "‰" in text else f"{text}‰"


def _top_level_versement_number(details: dict, fallback_id=None) -> str:
    raw = str((details or {}).get("document_number") or (details or {}).get("versement_number") or "").strip()
    if raw and not raw.isdigit():
        return raw
    candidates = (
        (details or {}).get("document_sequence"),
        (details or {}).get("versement_sequence"),
        raw,
        fallback_id,
        (details or {}).get("id"),
    )
    for candidate in candidates:
        try:
            sequence = int(candidate or 0)
        except (TypeError, ValueError):
            continue
        if sequence > 0:
            return f"V-{sequence:06d}"
    return raw


def _product_line(item: dict) -> str:
    name = (
        _clean_text(item.get("item_name"))
        or _clean_text(item.get("name"))
        or _clean_text(item.get("description"))
        or "Article"
    )
    description = _clean_text(item.get("description"))
    barcode = (
        _clean_text(item.get("item_barcode"))
        or _clean_text(item.get("barcode"))
        or _clean_text(item.get("code"))
    )
    category = (
        _clean_text(item.get("category_name"))
        or _clean_text(item.get("category"))
    )
    metal = (
        _clean_text(item.get("metal_invoice_name"))
        or _clean_text(item.get("metal_type_name"))
        or _clean_text(item.get("metal_name"))
        or _clean_text(item.get("metal_type"))
    )
    purity = _format_purity(
        item.get("metal_purity")
        or item.get("inventory_metal_purity")
        or item.get("metal_purity_at_sale")
        or item.get("purity_value")
        or item.get("purity")
    )
    supplier = (
        _clean_text(item.get("supplier_name"))
        or _clean_text(item.get("supplier"))
    )
    location = (
        _clean_text(item.get("location_name"))
        or _clean_text(item.get("location"))
    )

    parts = [name]
    if barcode:
        parts.append(f"Code: {barcode}")
    if description and description != name:
        parts.append(f"Description: {description}")
    if category:
        parts.append(f"Catégorie: {category}")
    if metal or purity:
        metal_text = " ".join(part for part in (metal, purity) if part)
        parts.append(f"Métal/Titre: {metal_text}")
    if supplier:
        parts.append(f"Fournisseur: {supplier}")
    if location:
        parts.append(f"Emplacement: {location}")
    return " | ".join(parts)


def _display_versement_number(operation_number) -> str:
    operation_number = str(operation_number or "").strip()
    return operation_number


def _payment_document_type(payment: dict) -> str:
    return str(payment.get("document_type") or payment.get("client_document_type") or "").upper()


def _payment_type(payment: dict) -> str:
    return str(payment.get("payment_type") or "").upper()


def _is_credit_payment(payment: dict) -> bool:
    return _payment_document_type(payment) == CREDIT_CLIENT or _payment_type(payment) in CREDIT_PAYMENT_TYPES


def _is_product_versement_payment(payment: dict) -> bool:
    if not payment or _is_credit_payment(payment):
        return False
    try:
        if float(payment.get("amount") or 0) <= 0.001:
            return False
    except (TypeError, ValueError):
        return False
    document_type = _payment_document_type(payment)
    payment_type = _payment_type(payment)
    if document_type == VERSEMENT_PRODUIT:
        return True
    if payment_type in PRODUCT_PAYMENT_TYPES:
        return True
    has_legacy_receipt = any(
        payment.get(key)
        for key in ("versement_operation_id", "operation_number", "receipt_number")
    )
    return has_legacy_receipt and document_type not in {VERSEMENT_LIBRE, CREDIT_CLIENT}


def _is_free_versement_payment(payment: dict) -> bool:
    if not payment or _is_credit_payment(payment):
        return False
    return _payment_document_type(payment) == VERSEMENT_LIBRE or _payment_type(payment) == VERSEMENT_LIBRE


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


def _safe_float(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _payment_rate_reference(payment: dict) -> float:
    rate = _safe_float(
        payment.get("metal_rate_reference")
        or payment.get("metal_rate_at_payment")
        or payment.get("current_gold_rate")
    )
    if rate > 0:
        return rate
    amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
    weight = _safe_float(payment.get("paid_weight") or payment.get("weight") or payment.get("purchased_weight"))
    return round(amount / weight, 2) if amount > 0 and weight > 0 else 0.0


def _positive_int(value) -> int:
    try:
        numeric = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return numeric if numeric > 0 else 0


def _first_non_empty(*values):
    for value in values:
        if value not in (None, ""):
            return value
    return None


class VersementEntryDialog(QDialog):
    """Saisie commune pour versement produit, crédit client et versement libre."""

    MODE_SALE = "SALE"
    MODE_FREE = "FREE"

    def __init__(self, sale_details: dict | None, manager, parent=None, allow_free: bool = True):
        super().__init__(parent)
        self.sale_details = sale_details or {}
        self.manager = manager
        self.allow_free = allow_free
        self.sale_id = self.sale_details.get("id")
        self.client_id = self.sale_details.get("client_id")
        self.vkb = None
        self._locations = self._load_locations()
        self._currencies = self._load_currencies()

        self.setWindowTitle("Ajouter versement")
        self.setMinimumSize(640, 460)
        self.resize(760, 540)
        self._build_ui()
        self._connect_signals()
        self._sync_mode()
        self._fit_to_screen_top()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Ajouter un versement")
        title.setObjectName("sectionTitle")
        title.setProperty("ui_element_type", "display_field")
        title.setFont(QFont("", 16, QFont.Bold))
        layout.addWidget(title)

        self.lbl_product_info = QLabel(self._product_name_summary())
        self.lbl_product_info.setObjectName("mutedLabel")
        self.lbl_product_info.setWordWrap(True)
        self.lbl_product_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_product_info.setVisible(bool(self.lbl_product_info.text().strip()))
        layout.addWidget(self.lbl_product_info)

        form = QFormLayout()
        form.setVerticalSpacing(10)

        self.combo_mode = QComboBox()
        apply_touch_input_defaults(self.combo_mode)
        if self.sale_id and not self._sale_is_paid():
            label = "Reglement credit client" if self._is_legacy_credit() else "Versement sur produit"
            self.combo_mode.addItem(label, self.MODE_SALE)
        if self.client_id and self.allow_free:
            self.combo_mode.addItem("Versement libre", self.MODE_FREE)
        if self.combo_mode.count() == 0:
            self.combo_mode.addItem("Aucun versement disponible", None)
        form.addRow("Type:", self.combo_mode)

        self.spin_amount = QDoubleSpinBox()
        apply_touch_input_defaults(self.spin_amount)
        self.spin_amount.setRange(0, 999_999_999_999)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")
        self.spin_amount.setValue(self._default_amount())
        amount_row, self.btn_amount_numpad = self._spin_with_numpad(self.spin_amount, "Saisir le montant")
        form.addRow("Montant:", amount_row)

        self.spin_rate = QDoubleSpinBox()
        apply_touch_input_defaults(self.spin_rate)
        self.spin_rate.setRange(0, 999_999_999)
        self.spin_rate.setDecimals(2)
        self.spin_rate.setSuffix(" DA/g")
        self.spin_rate.setValue(self._default_gold_rate())
        rate_row, self.btn_rate_numpad = self._spin_with_numpad(self.spin_rate, "Saisir le prix actuel/g")
        form.addRow("Prix actuel/g:", rate_row)

        self.chk_track_weight = QCheckBox("Calculer le poids pour ce versement libre")
        form.addRow("", self.chk_track_weight)

        self.spin_purity = QDoubleSpinBox()
        apply_touch_input_defaults(self.spin_purity)
        self.spin_purity.setRange(0, 9999)
        self.spin_purity.setDecimals(2)
        self.spin_purity.setSuffix(" ‰")
        self.spin_purity.setValue(750)
        purity_row, self.btn_purity_numpad = self._spin_with_numpad(self.spin_purity, "Saisir le titre")
        form.addRow("Titre:", purity_row)

        self.chk_caisse = QCheckBox("Répercuter sur caisse / coffre")
        self.chk_caisse.setChecked(bool(self._locations))
        self.chk_caisse.setEnabled(bool(self._locations))
        form.addRow("", self.chk_caisse)

        self.combo_location = QComboBox()
        apply_touch_input_defaults(self.combo_location)
        for loc in self._locations:
            icon = "fa5s.cash-register" if loc.get("type") == "REGISTER" else "fa5s.lock"
            self.combo_location.addItem(qta.icon(icon), str(loc.get("name") or ""), loc.get("id"))
        form.addRow("Caisse / coffre:", self.combo_location)

        self.inp_notes = QLineEdit()
        apply_touch_input_defaults(self.inp_notes)
        self.inp_notes.setPlaceholderText("Note ou observation...")
        form.addRow("Observation:", self.inp_notes)

        layout.addLayout(form)

        self.lbl_preview = QLabel()
        self.lbl_preview.setObjectName("mutedLabel")
        self.lbl_preview.setWordWrap(True)
        layout.addWidget(self.lbl_preview)

        buttons = QHBoxLayout()
        self.btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(self.btn_cancel)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_keyboard = QPushButton(" Clavier")
        self.btn_keyboard.setIcon(qta.icon("fa5s.keyboard"))
        apply_touch_button_defaults(self.btn_keyboard)
        self.btn_keyboard.clicked.connect(self.show_virtual_keyboard)

        self.btn_confirm = QPushButton("Enregistrer versement")
        self.btn_confirm.setProperty("permission_key", PERM_VERSEMENT_ADD)
        self.btn_confirm.setProperty("permission_label", "Ajouter paiement ou versement")
        apply_touch_button_defaults(self.btn_confirm, primary=True)
        self.btn_confirm.setIcon(qta.icon("fa5s.check", color="white"))
        self.btn_confirm.clicked.connect(self.accept)

        buttons.addStretch()
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_keyboard)
        buttons.addWidget(self.btn_confirm)
        layout.addLayout(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_to_screen_top()

    def show_virtual_keyboard(self):
        self.inp_notes.setFocus()
        if self.vkb is None:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_virtual_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        data = self.get_payment_data()
        if data["mode"] is None:
            QMessageBox.warning(self, "Versement", "Aucun type de versement disponible.")
            return
        if data["amount"] <= 0:
            QMessageBox.warning(self, "Montant invalide", "Saisissez un montant positif.")
            return
        if data["mode"] == self.MODE_SALE and data["current_gold_rate"] <= 0:
            QMessageBox.warning(
                self,
                "Prix/g requis",
                "Saisissez le prix actuel par gramme pour calculer le poids payé.",
            )
            return
        if data.get("track_weight") and data["current_gold_rate"] <= 0:
            QMessageBox.warning(
                self,
                "Prix/g requis",
                "Saisissez le prix actuel par gramme pour calculer le poids.",
            )
            return

        reply = QMessageBox.question(
            self,
            "Confirmer versement",
            self._confirmation_text(data),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self.close_virtual_keyboard()
        super().accept()

    def reject(self):
        self.close_virtual_keyboard()
        super().reject()

    def _spin_with_numpad(self, spin: QDoubleSpinBox, title: str):
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        button = QPushButton("123")
        button.setToolTip("Pavé numérique")
        button.setIcon(qta.icon("fa5s.calculator"))
        apply_touch_button_defaults(button)
        button.clicked.connect(lambda: self._open_spin_numpad(spin, title))

        row.addWidget(spin, 1)
        row.addWidget(button)
        return container, button

    def _open_spin_numpad(self, spin: QDoubleSpinBox, title: str):
        pad = VirtualNumpad(
            title,
            allow_decimal=spin.decimals() > 0,
            initial_value=spin.value(),
            parent=self,
        )
        if pad.exec() != QDialog.Accepted:
            return
        value = pad.get_value()
        if value == "":
            return
        try:
            spin.setValue(float(str(value).replace(",", ".")))
        except (TypeError, ValueError):
            QMessageBox.warning(self, "Valeur invalide", "La valeur saisie n'est pas numérique.")

    def _fit_to_screen_top(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        screen_geom = screen.availableGeometry()
        width = min(780, max(640, screen_geom.width() - 40))
        height = min(560, max(460, screen_geom.height() - 320))
        self.resize(width, height)
        x = screen_geom.x() + (screen_geom.width() - self.width()) // 2
        self.move(x, screen_geom.y())

    def _product_name_summary(self) -> str:
        items = self.sale_details.get("items") or []
        if items:
            lines = [_product_line(item) for item in items[:3]]
            if len(items) > 3:
                lines.append(f"+ {len(items) - 3} autre(s) article(s)")
            return "\n".join(lines)

        legacy_description = _clean_text(self.sale_details.get("legacy_description"))
        source_ref = _clean_text(self.sale_details.get("legacy_source_ref"))
        if legacy_description or source_ref:
            parts = [part for part in ("Crédit client", legacy_description, source_ref) if part]
            return " | ".join(parts)
        return ""

    def _connect_signals(self):
        self.combo_mode.currentIndexChanged.connect(self._sync_mode)
        self.spin_amount.valueChanged.connect(self._update_preview)
        self.spin_rate.valueChanged.connect(self._update_preview)
        self.spin_purity.valueChanged.connect(self._update_preview)
        self.chk_track_weight.toggled.connect(self._sync_mode)
        self.chk_caisse.toggled.connect(self.combo_location.setEnabled)

    def _load_locations(self):
        try:
            if hasattr(self.manager, "treasury"):
                return self.manager.treasury.get_all_locations(only_active=True) or []
        except Exception:
            return []
        return []

    def _load_currencies(self):
        try:
            if hasattr(self.manager, "currencies"):
                return self.manager.currencies.get_all_currencies() or []
        except Exception:
            return []
        return []

    def _sale_is_paid(self) -> bool:
        status = str(self.sale_details.get("payment_status") or "").strip().lower()
        remaining_da = self._remaining_amount()
        remaining_g = float(self.sale_details.get("remaining_weight") or 0)
        return status == "paid" or (remaining_da <= 0.05 and remaining_g <= 0.005)

    def _is_legacy_credit(self) -> bool:
        return str(self.sale_details.get("source_type") or "").upper() in CREDIT_SOURCE_TYPES

    def _remaining_amount(self) -> float:
        final_amount = float(
            self.sale_details.get("final_amount")
            or self.sale_details.get("total_amount")
            or self.sale_details.get("remaining_amount")
            or 0
        )
        paid = float(self.sale_details.get("paid_amount") or 0)
        remaining = self.sale_details.get("remaining_amount")
        if remaining is not None:
            return max(0.0, float(remaining or 0))
        return max(0.0, final_amount - paid)

    def _default_amount(self) -> float:
        remaining = self._remaining_amount()
        if remaining > 0:
            return min(remaining, 100_000.0)
        return 0.0

    def _sale_price_per_gram(self) -> float:
        total_weight = float(self.sale_details.get("total_weight") or 0)
        final_amount = float(
            self.sale_details.get("final_amount")
            or self.sale_details.get("total_amount")
            or 0
        )
        if total_weight > 0 and final_amount > 0:
            return final_amount / total_weight
        return 0.0

    def _default_gold_rate(self) -> float:
        for curr in self._currencies:
            if str(curr.get("code") or "").upper() == "OR":
                rate = float(curr.get("exchange_rate") or curr.get("rate") or 0)
                if rate > 0:
                    return rate
        for curr in self._currencies:
            code = str(curr.get("code") or "").upper()
            symbol = str(curr.get("symbol") or "").lower()
            if code != "DZD" and symbol == "g":
                rate = float(curr.get("exchange_rate") or curr.get("rate") or 0)
                if rate > 0:
                    return rate
        return self._sale_price_per_gram()

    def _sync_mode(self):
        mode = self.combo_mode.currentData()
        is_sale = mode == self.MODE_SALE
        track_weight = is_sale or self.chk_track_weight.isChecked()

        self.chk_track_weight.setVisible(not is_sale)
        self.spin_rate.setEnabled(track_weight)
        self.spin_purity.setEnabled(not is_sale and track_weight)
        self.combo_location.setEnabled(self.chk_caisse.isChecked() and bool(self._locations))

        if is_sale:
            if self._is_legacy_credit():
                self.chk_caisse.setText("Repercuter ce reglement credit client sur caisse / coffre")
            else:
                self.chk_caisse.setText("Repercuter ce versement sur produit sur caisse / coffre")
        else:
            self.chk_caisse.setText("Repercuter ce versement libre sur caisse / coffre")
        self._update_preview()

    def _payment_weight(self) -> float:
        rate = float(self.spin_rate.value() or 0)
        amount = float(self.spin_amount.value() or 0)
        if rate <= 0:
            return 0.0
        return amount / rate

    def _update_preview(self):
        mode = self.combo_mode.currentData()
        amount = float(self.spin_amount.value() or 0)
        rate = float(self.spin_rate.value() or 0)
        weight = self._payment_weight()

        if mode == self.MODE_SALE:
            source = "Crédit client" if self._is_legacy_credit() else "Produit / facture"
            remaining_da = self._remaining_amount()
            remaining_g = float(self.sale_details.get("remaining_weight") or 0)
            action = "Ce reglement" if self._is_legacy_credit() else "Ce versement sur produit"
            self.lbl_preview.setText(
                f"{source} - reste actuel: {remaining_da:,.2f} DA"
                f" / {remaining_g:.3f} g. "
                f"{action} couvre environ {weight:.3f} g au prix {rate:,.2f} DA/g."
            )
        elif self.chk_track_weight.isChecked():
            self.lbl_preview.setText(
                f"Versement libre: {amount:,.2f} DA, soit {weight:.3f} g "
                f"au prix {rate:,.2f} DA/g."
            )
        else:
            self.lbl_preview.setText(f"Versement libre: {amount:,.2f} DA.")

    def _confirmation_text(self, data: dict) -> str:
        lines = [
            f"Type: {self.combo_mode.currentText()}",
            f"Montant: {data['amount']:,.2f} DA",
        ]
        if data.get("track_weight") or data["mode"] == self.MODE_SALE:
            lines.append(
                f"Poids calculé: {data['purchased_weight']:.3f} g "
                f"@ {data['current_gold_rate']:,.2f} DA/g"
            )
        lines.append(f"Caisse/coffre: {'Oui' if data['apply_caisse'] else 'Non'}")
        if data["notes"]:
            lines.append(f"Note: {data['notes']}")
        lines.append("")
        lines.append("Vérifier avant validation.")
        return "\n".join(lines)

    def get_payment_data(self) -> dict:
        mode = self.combo_mode.currentData()
        track_weight = mode == self.MODE_SALE or self.chk_track_weight.isChecked()
        rate = float(self.spin_rate.value() or 0) if track_weight else 0.0
        purchased_weight = self._payment_weight() if track_weight else 0.0
        return {
            "mode": mode,
            "amount": float(self.spin_amount.value() or 0),
            "current_gold_rate": rate,
            "purchased_weight": purchased_weight,
            "metal_purity_at_payment": float(self.spin_purity.value() or 0) if track_weight else 0.0,
            "track_weight": track_weight,
            "apply_caisse": self.chk_caisse.isChecked() and bool(self._locations),
            "location_id": self.combo_location.currentData(),
            "currency_id": 1,
            "notes": self.inp_notes.text().strip(),
        }


class VersementPaymentEntryDialog(QDialog):
    """Saisie d'un PAIEMENT_VERSEMENT dans un versement existant."""

    def __init__(self, versement_details: dict, manager, parent=None):
        super().__init__(parent)
        self.versement_details = versement_details or {}
        self.manager = manager
        self._locations = self._load_locations()

        self.setWindowTitle("Ajouter un paiement au versement")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        remaining = self._remaining_amount()
        self.spin_amount = QDoubleSpinBox()
        apply_touch_input_defaults(self.spin_amount)
        self.spin_amount.setRange(0, 999_999_999_999)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")
        self.spin_amount.setValue(min(remaining, 100_000.0) if remaining > 0 else 0.0)
        form.addRow("Montant:", self.spin_amount)

        self.spin_rate = QDoubleSpinBox()
        apply_touch_input_defaults(self.spin_rate)
        self.spin_rate.setRange(0, 999_999_999)
        self.spin_rate.setDecimals(2)
        self.spin_rate.setSuffix(" DA/g")
        self.spin_rate.setValue(float(self.versement_details.get("metal_rate_reference") or 0))
        form.addRow("Prix actuel/g:", self.spin_rate)

        self.chk_caisse = QCheckBox("Répercuter sur caisse / coffre")
        self.chk_caisse.setChecked(bool(self._locations))
        self.chk_caisse.setEnabled(bool(self._locations))
        form.addRow("", self.chk_caisse)

        self.combo_location = QComboBox()
        apply_touch_input_defaults(self.combo_location)
        for loc in self._locations:
            icon = "fa5s.cash-register" if loc.get("type") == "REGISTER" else "fa5s.lock"
            self.combo_location.addItem(qta.icon(icon), str(loc.get("name") or ""), loc.get("id"))
        self.combo_location.setEnabled(self.chk_caisse.isChecked())
        self.chk_caisse.toggled.connect(self.combo_location.setEnabled)
        form.addRow("Caisse / coffre:", self.combo_location)

        self.inp_notes = QLineEdit()
        apply_touch_input_defaults(self.inp_notes)
        self.inp_notes.setPlaceholderText("Note ou observation...")
        form.addRow("Observation:", self.inp_notes)

        layout.addLayout(form)

        buttons = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Ajouter un paiement au versement")
        btn_ok.setProperty("permission_key", PERM_VERSEMENT_ADD)
        btn_ok.setProperty("permission_label", "Ajouter paiement ou versement")
        apply_touch_button_defaults(btn_ok, primary=True)
        btn_ok.clicked.connect(self.accept)
        buttons.addStretch()
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_ok)
        layout.addLayout(buttons)

    def _load_locations(self):
        try:
            if hasattr(self.manager, "treasury"):
                return self.manager.treasury.get_all_locations(only_active=True) or []
        except Exception:
            return []
        return []

    def _remaining_amount(self) -> float:
        return max(0.0, float(self.versement_details.get("remaining_amount") or 0))

    def _remaining_weight(self) -> float:
        return max(0.0, float(self.versement_details.get("remaining_weight") or 0))

    def accept(self):
        if self.spin_amount.value() <= 0:
            QMessageBox.warning(self, "Montant invalide", "Saisissez un montant positif.")
            return
        if self._remaining_weight() > 0.005 and self.spin_rate.value() <= 0:
            QMessageBox.warning(self, "Prix/g requis", "Saisissez le prix actuel par gramme.")
            return
        super().accept()

    def get_data(self) -> dict:
        amount = float(self.spin_amount.value() or 0)
        rate = float(self.spin_rate.value() or 0)
        paid_weight = 0.0
        if self._remaining_weight() > 0.005 and rate > 0:
            paid_weight = min(self._remaining_weight(), amount / rate)
        return {
            "amount": amount,
            "current_gold_rate": rate,
            "paid_weight": paid_weight,
            "notes": self.inp_notes.text().strip(),
            "apply_caisse": self.chk_caisse.isChecked(),
            "location_id": self.combo_location.currentData() if self.combo_location.count() else None,
            "currency_id": 1,
        }


class VersementPaymentReversalDialog(QDialog):
    """Choisir et documenter l'annulation d'un paiement interne de versement."""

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

        if self.payments:
            self.table.selectRow(0)

    def _set_cell(self, row: int, column: int, text: str, payment: dict | None = None,
                  align: Qt.AlignmentFlag = Qt.AlignCenter, bold: bool = False):
        item = QTableWidgetItem(str(text))
        item.setToolTip(str(text))
        item.setTextAlignment(align)
        if bold:
            item.setFont(QFont("", 11, QFont.Bold))
        if payment is not None:
            item.setData(Qt.UserRole, payment)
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
            f"Paiement #{pay_id} | {source} | {amount:,.2f} DA | {weight:.3f} g"
            f" | {rate:,.2f} DA/g\n"
            f"Caisse: {cash} | Note: {note}"
        )

    def selected_payment(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if not item:
            return None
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
    def _default_reason() -> str:
        return "Correction paiement versement"

    @staticmethod
    def _source_label(payment: dict) -> str:
        source_type = str(payment.get("source_type") or "").upper()
        method = str(payment.get("payment_method") or "").strip()
        if payment.get("source_free_versement_id") or source_type == VERSEMENT_LIBRE:
            return "Versement libre"
        if payment.get("source_client_payment_id"):
            return "Solde client"
        if source_type == "MULTI_CURRENCY":
            return "Multi-devise"
        if source_type == "CASH":
            return method or "Caisse"
        return source_type.replace("_", " ").title() if source_type else (method or "-")

    @staticmethod
    def _cash_label(payment: dict) -> str:
        if payment.get("money_transaction_id") or payment.get("cash_transaction_id"):
            return "Mouvement lié"
        amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
        if amount <= 0:
            return "Sans sortie caisse"
        if payment.get("source_free_versement_id") or payment.get("source_client_payment_id"):
            return "Solde interne"
        return "Recherche auto"


class VersementSettlementDialog(QDialog):
    """Interface de regularisation d'un versement verrouille par facture."""

    ACTION_CANCEL_FACTURE = "cancel_facture"

    def __init__(self, versement_details: dict, facture_label: str,
                 linked_sale_id: int | None, can_cancel_facture: bool, parent=None):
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
        if self.linked_sale_id:
            form.addRow("ID facture:", self._value_label(f"#{self.linked_sale_id:05d}"))
        form.addRow("Montant paye:", self._value_label(f"{_safe_float(self.versement_details.get('paid_amount')):,.2f} DA"))
        paid_weight = _safe_float(self.versement_details.get("paid_weight"))
        if paid_weight > 0:
            form.addRow("Poids paye:", self._value_label(f"{paid_weight:.3f} g"))
        layout.addLayout(form)

        action_note = QLabel(
            "Action disponible: annuler la facture liee, puis revenir au versement "
            "pour annuler ou corriger le paiement."
        )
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
        if self.can_cancel_facture:
            self.btn_cancel_facture.setToolTip("Annuler la facture liee et liberer le versement pour correction.")
        else:
            self.btn_cancel_facture.setToolTip("Reference facture introuvable ou backend indisponible.")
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


class PaymentHistoryDialog(QDialog):
    """
    Fenêtre de détails et versements pour une facture, un crédit publié,
    ou les versements libres d'un client.
    """

    def __init__(self, sale_id: int | None, manager, parent=None,
                 client_id: int | None = None, versement_id: int | None = None):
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
        for column in range(1, 6):
            items_header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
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
        self.btn_add_versement.setProperty("permission_label", "Ajouter paiement ou versement")
        self.btn_add_versement.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        apply_touch_button_defaults(self.btn_add_versement, primary=True)
        self.btn_add_versement.clicked.connect(self._open_add_versement_dialog)

        self.btn_print = QPushButton(" Imprimer / PDF")
        self.btn_print.setProperty("permission_key", PERM_VERSEMENT_PRINT)
        self.btn_print.setProperty("permission_label", "Imprimer Bon de Versement")
        self.btn_print.setIcon(qta.icon("fa5s.file-invoice-dollar"))
        apply_touch_button_defaults(self.btn_print)
        self.btn_print.clicked.connect(self.print_receipt_via_parent)

        self.btn_reverse_payment = QPushButton(" Annuler paiement")
        self.btn_reverse_payment.setProperty("permission_key", PERM_VERSEMENT_REVERSE_PAYMENT)
        self.btn_reverse_payment.setProperty("permission_label", "Annuler paiement de versement")
        self.btn_reverse_payment.setIcon(qta.icon("fa5s.undo-alt", color="white"))
        apply_touch_button_defaults(self.btn_reverse_payment)
        self.btn_reverse_payment.clicked.connect(self._open_reverse_versement_payment_dialog)
        self.btn_reverse_payment.hide()

        self.btn_settle_versement = QPushButton(" Regulariser")
        self.btn_settle_versement.setProperty("permission_key", PERM_VERSEMENT_REGULARISE_FACTURE)
        self.btn_settle_versement.setProperty("permission_label", "Regulariser versement facture")
        self.btn_settle_versement.setIcon(qta.icon("fa5s.unlink", color="white"))
        apply_touch_button_defaults(self.btn_settle_versement, primary=True)
        self.btn_settle_versement.clicked.connect(self._open_versement_settlement_dialog)
        self.btn_settle_versement.hide()

        self.btn_create_facture = QPushButton(" Versement complet - creer facture")
        self.btn_create_facture.setProperty("permission_key", PERM_VERSEMENT_CREATE_FACTURE)
        self.btn_create_facture.setProperty("permission_label", "Creer facture depuis versement complet")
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
        if self.versement_id:
            _log_payment_history_event(
                "info",
                "PaymentHistoryDialog versement data refreshed",
                **self._versement_reversal_context(
                    raw_payment_ids=[payment.get("id") for payment in self.raw_payments],
                    visible_payment_ids=[payment.get("id") for payment in self.payments],
                ),
            )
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
            "id": None,
            "client_id": self.client_id,
            "client_name": self._client_name(self.client_id),
            "payments_history": payments,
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

        product_payments = [
            payment for payment in payments
            if _is_product_versement_payment(payment)
        ]
        if self._looks_like_initial_full_facture_payment(product_payments):
            return []
        return product_payments

    def _free_versement_display_history(self, payments: list[dict]) -> list[dict]:
        """Build a readable history for a top-level free versement."""
        rows = [dict(payment) for payment in payments or []]
        versement_number = _top_level_versement_number(self.sale_details, self.versement_id)
        amount = _safe_float(self.sale_details.get("total_amount") or self.sale_details.get("paid_amount"))
        used_amount = _safe_float(self.sale_details.get("used_amount"))
        available_amount = _safe_float(
            self.sale_details.get("available_amount")
            or max(0.0, amount - used_amount)
        )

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
        if not self.sale_id or self._is_credit_source() or len(payments) != 1:
            return False
        if not self._sale_is_paid():
            return False

        payment = payments[0]
        total = _safe_float(
            self.sale_details.get("final_amount")
            or self.sale_details.get("total_amount")
            or 0
        )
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

    def _client_name(self, client_id) -> str:
        if not client_id:
            return "Client"
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT name FROM Clients WHERE id = %s", (client_id,))
                row = cursor.fetchone() or {}
                return row.get("name") or "Client"
        except Exception:
            return "Client"

    def _populate_header(self):
        client_name = self.sale_details.get("client_name") or "Passager"
        if self.versement_id:
            number = _top_level_versement_number(self.sale_details, self.versement_id)
            versement_type = self._versement_type_label()
            title = f"Details {versement_type} - {number}"
            self.setWindowTitle(f"Historique paiements versement - {number}")
        elif self.sale_id:
            title = f"Details facture / paiements - Vente #{int(self.sale_id):05d}"
            self.setWindowTitle(f"Historique des paiements - Vente #{int(self.sale_id):05d}")
        else:
            title = "Détails versements libres"
            self.setWindowTitle("Historique des Versements - Client")
        self.lbl_title.setText(title)
        self.lbl_client.setText(f"Client : {client_name}")

        total = float(
            self.sale_details.get("final_amount")
            or self.sale_details.get("total_amount")
            or self.sale_details.get("remaining_amount")
            or 0
        )
        paid = float(self.sale_details.get("paid_amount") or 0)
        remaining = max(0.0, float(self.sale_details.get("remaining_amount") or (total - paid)))
        total_weight = float(self.sale_details.get("total_weight") or 0)
        remaining_weight = float(self.sale_details.get("remaining_weight") or 0)
        source = self._source_label()

        self.lbl_total.setText(f"Total : {total:,.2f} DA")
        paid_label = "Regle" if self._is_credit_source() else "Paye"
        self.lbl_paid.setText(f"{paid_label} : {paid:,.2f} DA")
        self.lbl_remaining.setText(f"Reste : {remaining:,.2f} DA")
        self.lbl_weight.setText(f"Poids : {total_weight:.3f} g / reste {remaining_weight:.3f} g")
        self.lbl_source.setText(f"Source : {source}")

        if self.versement_id:
            status = str(self.sale_details.get("status") or self.sale_details.get("document_status") or "-")
            versement_type = self._versement_type_label()
            if str(self.sale_details.get("versement_type") or "").upper() == VERSEMENT_LIBRE:
                remaining = float(
                    self.sale_details.get("available_amount")
                    or max(0.0, total - float(self.sale_details.get("used_amount") or 0))
                )
                self.lbl_remaining.setText(f"Disponible : {remaining:,.2f} DA")
            self.lbl_source.setText(f"{versement_type} | Etat : {status}")

        if not self.sale_id and not self.versement_id:
            free_total = sum(float(p.get("remaining_amount") or p.get("amount") or 0) for p in self.payments)
            self.lbl_total.setText(f"Versements : {len(self.payments)}")
            self.lbl_paid.setText(f"Disponible estimé : {free_total:,.2f} DA")
            self.lbl_remaining.setText("")
            self.lbl_weight.setText("")
            self.lbl_source.setText("Source : Versements libres")

    def _source_label(self) -> str:
        if self.versement_id:
            return self._versement_type_label()
        source = str(self.sale_details.get("source_type") or "NORMAL").upper()
        if source in CREDIT_SOURCE_TYPES:
            return "Crédit client"
        return "Normal"

    def _versement_type_label(self) -> str:
        versement_type = str(self.sale_details.get("versement_type") or "").upper()
        if versement_type == VERSEMENT_LIBRE:
            return "Versement libre"
        if versement_type == VERSEMENT_PRODUIT:
            return "Versement produit"
        return "Versement"

    @staticmethod
    def _versement_item_amounts(item: dict) -> tuple[float, float, float]:
        total_amount = float(item.get("total_amount") or item.get("cart_line_total") or 0)
        total_weight = float(item.get("total_weight") or item.get("cart_sold_weight") or 0)
        paid_weight = float(item.get("paid_weight") or item.get("item_paid_weight") or 0)

        paid_amount_value = (
            item.get("item_paid_amount")
            if item.get("item_paid_amount") is not None
            else item.get("allocated_payment")
        )
        if paid_amount_value is None and total_weight > 0:
            paid_amount = total_amount * min(max(paid_weight, 0.0), total_weight) / total_weight
        else:
            paid_amount = float(paid_amount_value or 0)
        paid_amount = min(max(paid_amount, 0.0), total_amount) if total_amount > 0 else max(paid_amount, 0.0)

        remaining_amount_value = (
            item.get("item_remaining_amount")
            if item.get("item_remaining_amount") is not None
            else item.get("remaining_amount")
        )
        if remaining_amount_value is None:
            remaining_amount = max(0.0, total_amount - paid_amount)
        else:
            remaining_amount = max(0.0, float(remaining_amount_value or 0))

        remaining_weight_value = (
            item.get("item_remaining_weight")
            if item.get("item_remaining_weight") is not None
            else item.get("remaining_weight")
        )
        if remaining_weight_value is None:
            remaining_weight = max(0.0, total_weight - paid_weight)
        else:
            remaining_weight = max(0.0, float(remaining_weight_value or 0))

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
                paid_weight = float(item.get("paid_weight") or 0)
                paid_amount, remaining_amount, remaining_weight = self._versement_item_amounts(item)
                self._set_item_cell(row, 0, _product_line(item))
                self._set_item_cell(row, 1, f"{total_weight:.3f} g" if total_weight > 0 else "-")
                self._set_item_cell(row, 2, f"{float(item.get('total_amount') or 0):,.2f} DA")
                paid_text = f"{paid_amount:,.2f} DA\n{paid_weight:.3f} g" if total_weight > 0 else f"{paid_amount:,.2f} DA"
                remaining_text = f"{remaining_amount:,.2f} DA\n{remaining_weight:.3f} g" if total_weight > 0 else f"{remaining_amount:,.2f} DA"
                self._set_item_cell(row, 3, paid_text)
                self._set_item_cell(row, 4, remaining_text)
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
            description = (
                self.sale_details.get("legacy_description")
                or self.sale_details.get("notes")
                or self._source_label()
            )
            self._set_item_cell(0, 0, description)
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
            remaining_weight = max(0.0, sold_weight - paid_weight)
            self._set_item_cell(row, 0, _product_line(item))
            self._set_item_cell(row, 1, f"{sold_weight:.3f} g")
            self._set_item_cell(row, 2, f"{float(item.get('sold_price') or 0):,.2f} DA")
            self._set_item_cell(row, 3, f"{paid_weight:.3f} g")
            self._set_item_cell(row, 4, f"{remaining_weight:.3f} g")
            self._set_item_cell(row, 5, "Livre" if item.get("is_delivered") else "En attente")
            self.items_table.setRowHeight(row, max(self.items_table.rowHeight(row), 64))

        self.items_title.setVisible(bool(self.sale_id))
        self.items_table.setVisible(bool(self.sale_id))

    def _set_item_cell(self, row: int, column: int, text: str):
        item = QTableWidgetItem(str(text))
        item.setToolTip(str(text))
        if column > 0:
            item.setTextAlignment(Qt.AlignCenter)
        self.items_table.setItem(row, column, item)

    def _populate_payments(self):
        self.table.setRowCount(len(self.payments))
        total_paid = 0.0
        total_weight = 0.0

        for row, payment in enumerate(self.payments):
            pay_id = payment.get("id", "N/A")
            operation_number = str(
                payment.get("operation_number")
                or self.sale_details.get("document_number")
                or self.sale_details.get("versement_number")
                or ""
            ).strip()
            display_number = _display_versement_number(operation_number)
            id_text = f"{display_number}\nPaiement #{pay_id}" if display_number else f"#{pay_id}"

            it_id = QTableWidgetItem(id_text)
            it_id.setTextAlignment(Qt.AlignCenter)
            it_id.setFont(QFont("", 11, QFont.Bold))
            it_id.setForeground(QColor("#7f8c8d"))

            date_val = payment.get("payment_date", "")
            date_str = date_val.strftime("%Y-%m-%d %H:%M") if hasattr(date_val, "strftime") else str(date_val or "")
            it_date = QTableWidgetItem(date_str)
            it_date.setTextAlignment(Qt.AlignCenter)

            payment_type = self._payment_type_label(payment)
            it_type = QTableWidgetItem(payment_type)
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

            note = payment.get("note")
            if note is None:
                note = payment.get("notes") or payment.get("product_name") or ""
            it_note = QTableWidgetItem(str(note or ""))

            self.table.setItem(row, 0, it_id)
            self.table.setItem(row, 1, it_date)
            self.table.setItem(row, 2, it_type)
            self.table.setItem(row, 3, it_amt)
            self.table.setItem(row, 4, it_w)
            self.table.setItem(row, 5, it_rate)
            self.table.setItem(row, 6, it_note)
            self.table.setRowHeight(row, 58 if display_number else 46)

        if self.versement_id:
            title = f"Paiements internes du {self._versement_type_label()}"
        elif self.sale_id and self._is_credit_source():
            title = "Historique des reglements credit client"
        elif self.sale_id and self._sale_is_paid() and not self.payments:
            title = "Paiement facture"
        elif self.sale_id:
            title = "Historique des versements sur produit"
        else:
            title = "Historique des versements libres"
        self.payments_title.setText(
            f"{title} - total {total_paid:,.2f} DA / {total_weight:.3f} g"
        )

    def _payment_type_label(self, payment: dict) -> str:
        raw = _payment_type(payment)
        document_type = _payment_document_type(payment)
        payment_document_type = str(payment.get("payment_document_type") or "").upper()
        if payment_document_type == "PAIEMENT_VERSEMENT":
            return "Paiement du versement"
        if document_type == VERSEMENT_LIBRE or raw == VERSEMENT_LIBRE:
            return "Versement libre"
        if raw == "CONSOMMATION_VERSEMENT_LIBRE":
            return "Consommation versement libre"
        if document_type == VERSEMENT_PRODUIT or raw in PRODUCT_PAYMENT_TYPES:
            return "Versement sur produit"
        if document_type == CREDIT_CLIENT or raw in CREDIT_PAYMENT_TYPES:
            return "Reglement credit client"
        return raw.replace("_", " ").title() if raw else "-"

    def _update_empty_state(self):
        has_payments = bool(self.payments)
        self.lbl_empty.setVisible(not has_payments)
        if has_payments:
            self.lbl_empty.setText("")
        elif self.versement_id:
            self.lbl_empty.setText("Aucun paiement interne n'est encore enregistre pour ce versement.")
        elif self.sale_id and self._is_credit_source():
            self.lbl_empty.setText("Aucun reglement credit client n'est encore enregistre.")
        elif self.sale_id:
            if self._sale_is_paid():
                self.lbl_empty.setText("Facture payee sans versement produit separe.")
            else:
                self.lbl_empty.setText("Aucun versement sur produit n'est encore enregistre pour cette facture.")
        else:
            self.lbl_empty.setText("Aucun versement libre n'est encore enregistre pour ce client.")

    def _has_ui_permission(self, permission_key: str) -> bool:
        permission_key = str(permission_key or "").strip()
        if not permission_key:
            return True
        widget = self
        while widget is not None:
            checker = getattr(widget, "has_permission", None)
            if callable(checker):
                try:
                    return bool(checker(permission_key))
                except Exception:
                    return False
            parent_getter = getattr(widget, "parentWidget", None)
            widget = parent_getter() if callable(parent_getter) else None
        return True

    def _update_actions(self):
        if self.versement_id:
            is_open = str(self.sale_details.get("status") or "").upper() == "OPEN"
            versement_type = str(self.sale_details.get("versement_type") or "").upper()
            has_facture_reference = self._has_facture_reference()
            reversible_count = len(self._reversible_versement_payments())
            can_reverse = bool(reversible_count and self._has_reverse_versement_backend())
            can_add_payment = (
                is_open
                and versement_type != VERSEMENT_LIBRE
                and not self._versement_is_complete()
            )
            can_create_facture = (
                versement_type != VERSEMENT_LIBRE
                and self._versement_is_complete()
                and not has_facture_reference
            )
            can_settle_linked_facture = (
                has_facture_reference
                and bool(self._linked_facture_sale_id())
                and self._has_linked_facture_settlement_backend()
            )
            can_add_payment = can_add_payment and self._has_ui_permission(PERM_VERSEMENT_ADD)
            can_reverse = can_reverse and self._has_ui_permission(PERM_VERSEMENT_REVERSE_PAYMENT)
            can_create_facture = can_create_facture and self._has_ui_permission(PERM_VERSEMENT_CREATE_FACTURE)
            can_settle_linked_facture = (
                can_settle_linked_facture
                and self._has_ui_permission(PERM_VERSEMENT_REGULARISE_FACTURE)
            )
            self.btn_add_versement.setEnabled(can_add_payment)
            if versement_type == VERSEMENT_LIBRE:
                self.btn_add_versement.setText(" Versement libre")
            else:
                self.btn_add_versement.setText(" Ajouter un paiement au versement")
            self.btn_print.setEnabled(self._has_ui_permission(PERM_VERSEMENT_PRINT))
            self.btn_print.setText(" Imprimer Bon de Versement")
            self.btn_print.setToolTip("Imprimer le Bon du versement affiche.")
            self.btn_reverse_payment.setVisible(True)
            self.btn_reverse_payment.setEnabled(can_reverse)
            self.btn_reverse_payment.setText(
                f" Annuler paiement ({reversible_count})"
                if reversible_count else " Annuler paiement"
            )
            if can_reverse:
                self.btn_reverse_payment.setToolTip("Afficher les paiements réversibles et annuler celui sélectionné.")
            elif has_facture_reference:
                self.btn_reverse_payment.setToolTip("Une facture est déjà liée à ce versement.")
            else:
                self.btn_reverse_payment.setToolTip("Aucun paiement interne réversible n'est disponible.")
            self.btn_settle_versement.setVisible(has_facture_reference)
            self.btn_settle_versement.setEnabled(can_settle_linked_facture)
            if can_settle_linked_facture:
                self.btn_settle_versement.setToolTip("Ouvrir la regularisation pour annuler la facture liee.")
            elif has_facture_reference:
                self.btn_settle_versement.setToolTip("Regularisation indisponible: facture liee introuvable.")
            self.btn_create_facture.setVisible(can_create_facture)
            self.btn_create_facture.setEnabled(can_create_facture)
            return
        self.btn_create_facture.hide()
        self.btn_reverse_payment.hide()
        self.btn_settle_versement.hide()
        can_add_sale = bool(self.sale_id and self.sale_details and not self._sale_is_paid())
        can_add_free = bool(self.client_id and not self.sale_id)
        can_add_sale = can_add_sale and self._has_ui_permission(PERM_VERSEMENT_ADD)
        can_add_free = can_add_free and self._has_ui_permission(PERM_VERSEMENT_ADD)
        self.btn_add_versement.setEnabled(can_add_sale or can_add_free)
        can_print = bool(self.payments) and not (self.sale_id and self._is_credit_source())
        can_print = can_print and self._has_ui_permission(PERM_VERSEMENT_PRINT)
        self.btn_print.setEnabled(can_print)
        if self.sale_id and self._is_credit_source():
            label = " Ajouter reglement credit client"
            print_label = " Impression credit dediee"
            print_tooltip = "Le credit client ne s'imprime pas comme un Bon de Versement ordinaire."
        elif self.sale_id:
            if self._sale_is_paid() and not self.payments:
                label = " Facture payee"
                print_label = " Aucun Bon de Versement"
                print_tooltip = "Cette facture a ete payee directement; aucun versement separe n'existe."
            else:
                label = " Ajouter versement sur produit"
                print_label = " Imprimer Bon de Versement produit"
                print_tooltip = "Imprimer le recu des versements sur produit."
        else:
            label = " Ajouter versement libre"
            print_label = " Imprimer Bon de Versement libre"
            print_tooltip = "Imprimer le recu global des versements libres."
        self.btn_add_versement.setText(label)
        self.btn_print.setText(print_label)
        self.btn_print.setToolTip(print_tooltip)

    def _has_reverse_versement_backend(self) -> bool:
        client_payments = getattr(self.manager, "client_payments", None)
        return bool(client_payments and hasattr(client_payments, "reverse_versement_payment"))

    def _has_linked_facture_settlement_backend(self) -> bool:
        sales = getattr(self.manager, "sales", None)
        return bool(sales and hasattr(sales, "delete_sale"))

    def _versement_reversal_context(self, **extra) -> dict:
        details = self.sale_details or {}
        context = {
            "sale_id": self.sale_id,
            "versement_id": self.versement_id,
            "client_id": self.client_id or details.get("client_id"),
            "document_number": (
                details.get("document_number")
                or details.get("versement_number")
                or details.get("display_number")
            ),
            "versement_type": details.get("versement_type"),
            "status": details.get("status") or details.get("document_status"),
            "linked_sale_id": details.get("linked_sale_id"),
            "sale_id_from_details": details.get("sale_id"),
            "source_facture_sale_id": details.get("source_facture_sale_id"),
            "facture_number": details.get("facture_number"),
            "raw_payment_count": len(getattr(self, "raw_payments", []) or []),
            "visible_payment_count": len(getattr(self, "payments", []) or []),
        }
        context.update(extra)
        return context

    def _has_facture_reference(self) -> bool:
        return bool(
            _positive_int(self.sale_details.get("linked_sale_id"))
            or _positive_int(self.sale_details.get("source_facture_sale_id"))
            or str(self.sale_details.get("facture_number") or "").strip()
        )

    def _linked_facture_sale_id(self) -> int:
        details = self.sale_details or {}
        for key in ("linked_sale_id", "source_facture_sale_id"):
            sale_id = _positive_int(details.get(key))
            if sale_id:
                return sale_id
        if self._has_facture_reference():
            return _positive_int(details.get("sale_id"))
        return 0

    def _facture_reference_label(self) -> str:
        details = self.sale_details or {}
        facture_number = str(details.get("facture_number") or "").strip()
        if facture_number:
            return facture_number
        for key in ("linked_sale_id", "source_facture_sale_id"):
            sale_id = _positive_int(details.get(key))
            if sale_id:
                return f"#{sale_id:05d}"
        return "la facture liee"

    def _linked_facture_reversal_message(self) -> str:
        versement_number = _top_level_versement_number(self.sale_details, self.versement_id)
        facture_label = self._facture_reference_label()
        return (
            f"Le versement {versement_number} contient bien un paiement, "
            f"mais il est verrouille parce qu'il est deja lie a la facture {facture_label}.\n\n"
            "Un paiement interne de versement ne peut pas etre annule separement apres la creation "
            "de la facture, sinon la facture resterait incoherente.\n\n"
            "Annulez d'abord la facture liee, puis revenez corriger le versement si necessaire."
        )

    def _reversible_versement_payments(self) -> list[dict]:
        self._last_reversal_diagnostics = []
        if not self.versement_id:
            _log_payment_history_event(
                "warning",
                "Versement reversal scan skipped",
                **self._versement_reversal_context(blocker="missing_versement_id"),
            )
            return []
        status = str(self.sale_details.get("status") or self.sale_details.get("document_status") or "").upper()
        if status in {"CANCELLED", "ABANDONED"}:
            _log_payment_history_event(
                "info",
                "Versement reversal scan blocked by status",
                **self._versement_reversal_context(blocker="blocked_status", blocked_status=status),
            )
            return []
        if self._has_facture_reference():
            diagnostics = []
            for payment in self.raw_payments:
                diagnostic = self._reversal_diagnostic_for_payment(payment)
                diagnostic["reversible"] = False
                diagnostic["reason"] = "linked_facture"
                diagnostic["facture_reference"] = self._facture_reference_label()
                diagnostics.append(diagnostic)
            self._last_reversal_diagnostics = diagnostics
            _log_payment_history_event(
                "info",
                "Versement reversal scan blocked by linked facture",
                **self._versement_reversal_context(
                    blocker="linked_sale_id_present",
                    blocked_status=status,
                    diagnostics=diagnostics,
                ),
            )
            return []

        reversed_ids = self._locally_reversed_payment_ids()
        rows = []
        diagnostics = []
        for payment in self.raw_payments:
            diagnostic = self._reversal_diagnostic_for_payment(payment, reversed_ids)
            diagnostics.append(diagnostic)
            if diagnostic["reversible"]:
                rows.append(dict(payment))
        self._last_reversal_diagnostics = diagnostics
        _log_payment_history_event(
            "info",
            "Versement reversal candidates evaluated",
            **self._versement_reversal_context(
                reversed_payment_ids=sorted(reversed_ids),
                reversible_count=len(rows),
                diagnostics=diagnostics,
            ),
        )
        return rows

    def _locally_reversed_payment_ids(self) -> set[int]:
        reversed_ids = set()
        pattern = re.compile(rf"{re.escape(VERSEMENT_PAYMENT_REVERSAL_MARKER)}(\d+)")
        for payment in self.raw_payments:
            notes = str(payment.get("notes") or payment.get("note") or "")
            match = pattern.search(notes)
            if match:
                reversed_ids.add(int(match.group(1)))
        return reversed_ids

    @staticmethod
    def _is_reversible_versement_payment_row(payment: dict) -> bool:
        return PaymentHistoryDialog._reversal_diagnostic_for_payment(payment)["reversible"]

    @staticmethod
    def _reversal_diagnostic_for_payment(payment: dict, reversed_ids: set[int] | None = None) -> dict:
        reversed_ids = reversed_ids or set()
        pay_id = _positive_int(payment.get("id"))
        source_type = str(payment.get("source_type") or "").upper()
        payment_method = str(payment.get("payment_method") or "").upper()
        notes = str(payment.get("notes") or payment.get("note") or "")
        amount_raw = _first_non_empty(payment.get("amount_base"), payment.get("amount"))
        weight_raw = _first_non_empty(
            payment.get("paid_weight"),
            payment.get("weight"),
            payment.get("purchased_weight"),
        )
        amount = _safe_float(amount_raw)
        weight = _safe_float(weight_raw)
        rate = _payment_rate_reference(payment)
        reason = "reversible"
        if not pay_id:
            reason = "missing_payment_id"
        elif pay_id in reversed_ids:
            reason = "already_reversed_by_marker"
        elif source_type == "CORRECTION":
            reason = "correction_source"
        elif payment_method == "REVERSAL":
            reason = "reversal_method"
        elif VERSEMENT_PAYMENT_REVERSAL_MARKER in notes:
            reason = "reversal_marker_on_row"
        elif amount <= 0.001 and weight <= 0.001:
            reason = "non_positive_amount_and_weight"
        return {
            "id": pay_id,
            "reversible": reason == "reversible",
            "reason": reason,
            "source_type": source_type,
            "payment_method": payment_method,
            "payment_type": payment.get("payment_type"),
            "document_type": payment.get("document_type"),
            "payment_document_type": payment.get("payment_document_type"),
            "currency_id": payment.get("currency_id"),
            "money_transaction_id": payment.get("money_transaction_id"),
            "cash_transaction_id": payment.get("cash_transaction_id"),
            "source_free_versement_id": payment.get("source_free_versement_id"),
            "source_client_payment_id": payment.get("source_client_payment_id"),
            "legacy_client_payment_id": payment.get("legacy_client_payment_id"),
            "amount": amount,
            "amount_base_raw": payment.get("amount_base"),
            "amount_raw": payment.get("amount"),
            "weight": weight,
            "metal_rate_reference": rate,
            "paid_weight_raw": payment.get("paid_weight"),
            "weight_raw": payment.get("weight"),
            "purchased_weight_raw": payment.get("purchased_weight"),
            "notes_preview": notes[:180],
        }

    def _no_reversible_payment_message(self) -> str:
        if self._has_facture_reference():
            return self._linked_facture_reversal_message()
        if not self.raw_payments:
            return (
                "Aucun paiement reversible n'est disponible pour ce versement.\n\n"
                "Diagnostic: aucun paiement interne n'a ete trouve dans l'historique du versement."
            )

        diagnostics = getattr(self, "_last_reversal_diagnostics", []) or []
        reason_labels = {
            "already_reversed_by_marker": "paiement deja annule par une ecriture de correction",
            "correction_source": "ligne de correction, non annulable directement",
            "reversal_method": "ligne d'annulation, non annulable directement",
            "reversal_marker_on_row": "ligne contenant deja une reference d'annulation",
            "non_positive_amount_and_weight": "montant et poids nuls",
            "missing_payment_id": "identifiant de paiement manquant",
            "linked_facture": "facture liee: regularisation necessaire",
            "reversible": "paiement reversible",
        }
        counts: dict[str, int] = {}
        for diagnostic in diagnostics:
            reason = str(diagnostic.get("reason") or "unknown")
            counts[reason] = counts.get(reason, 0) + 1

        if not counts:
            return "Aucun paiement reversible n'est disponible pour ce versement."

        lines = [
            "Aucun paiement reversible n'est disponible pour ce versement.",
            "",
            "Diagnostic:",
        ]
        for reason in sorted(counts):
            label = reason_labels.get(reason, reason.replace("_", " "))
            lines.append(f"- {label}: {counts[reason]}")
        lines.append("")
        lines.append("Les ecritures d'origine et de correction restent visibles dans l'historique.")
        return "\n".join(lines)

    def _sale_is_paid(self) -> bool:
        status = str(self.sale_details.get("payment_status") or "").strip().lower()
        total = float(
            self.sale_details.get("final_amount")
            or self.sale_details.get("total_amount")
            or 0
        )
        paid = float(self.sale_details.get("paid_amount") or 0)
        remaining_da = float(self.sale_details.get("remaining_amount") or max(0.0, total - paid))
        remaining_g = float(self.sale_details.get("remaining_weight") or 0)
        return status == "paid" or (self.sale_id and remaining_da <= 0.05 and remaining_g <= 0.005)

    def _versement_is_complete(self) -> bool:
        if not self.versement_id:
            return False
        details = self.sale_details or {}
        if str(details.get("versement_type") or "").upper() == VERSEMENT_LIBRE:
            return False
        status = str(details.get("status") or details.get("document_status") or "").upper()
        if status == "PAID":
            return True

        total_amount_raw = _first_non_empty(details.get("total_amount"), details.get("final_amount"))
        paid_amount_raw = details.get("paid_amount")
        remaining_amount_raw = details.get("remaining_amount")
        total_weight_raw = details.get("total_weight")
        paid_weight_raw = details.get("paid_weight")
        remaining_weight_raw = details.get("remaining_weight")

        has_amount_data = any(value not in (None, "") for value in (
            total_amount_raw,
            paid_amount_raw,
            remaining_amount_raw,
        ))
        has_weight_data = any(value not in (None, "") for value in (
            total_weight_raw,
            paid_weight_raw,
            remaining_weight_raw,
        ))
        if not has_amount_data and not has_weight_data:
            return False

        total_amount = _safe_float(total_amount_raw)
        paid_amount = _safe_float(paid_amount_raw)
        if remaining_amount_raw not in (None, ""):
            remaining_amount = _safe_float(remaining_amount_raw)
        else:
            remaining_amount = max(0.0, total_amount - paid_amount)

        total_weight = _safe_float(total_weight_raw)
        paid_weight = _safe_float(paid_weight_raw)
        if remaining_weight_raw not in (None, ""):
            remaining_weight = _safe_float(remaining_weight_raw)
        else:
            remaining_weight = max(0.0, total_weight - paid_weight)

        amount_is_complete = not has_amount_data or remaining_amount <= 0.05 or paid_amount >= (total_amount - 0.05)
        weight_is_complete = not has_weight_data or total_weight <= 0.005 or remaining_weight <= 0.005 or paid_weight >= (total_weight - 0.005)
        return amount_is_complete and weight_is_complete

    def _create_facture_from_versement(self, _checked=False, *, ask_confirmation: bool = True) -> bool:
        if not self.versement_id:
            return False
        if not self._has_ui_permission(PERM_VERSEMENT_CREATE_FACTURE):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de creer une facture depuis un versement.")
            return False
        if self._has_facture_reference():
            QMessageBox.information(self, "Facture", "Une facture est deja liee a ce versement.")
            return False
        if not self._versement_is_complete():
            QMessageBox.information(self, "Facture", "Le versement n'est pas encore complet.")
            return False
        if ask_confirmation:
            reply = QMessageBox.question(
                self,
                "Versement complet - creer facture",
                "Creer une facture finale pour ce versement complet ?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False
        ok, sale_id = self.manager.sales.create_facture_from_versement(
            self.versement_id,
            user_id=active_user_id.get(),
        )
        if not ok:
            QMessageBox.warning(self, "Facture", "Impossible de creer la facture depuis ce versement.")
            return False
        self.refresh_data()
        facture_label = self._facture_reference_label()
        if facture_label.startswith("#") and sale_id:
            facture_label = f"#{int(sale_id):05d}"
        QMessageBox.information(self, "Facture", f"Facture creee: {facture_label}.")
        self._refresh_parent_views()
        return True

    def _offer_facture_creation_after_completed_payment(self) -> bool:
        if not self.versement_id:
            return False
        if not self._has_ui_permission(PERM_VERSEMENT_CREATE_FACTURE):
            return False
        if self._has_facture_reference() or not self._versement_is_complete():
            return False
        reply = QMessageBox.question(
            self,
            "Versement complet",
            "Le paiement final est enregistre et le versement est complet.\nCreer la facture finale maintenant ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return False
        return self._create_facture_from_versement(ask_confirmation=False)

    def _open_reverse_versement_payment_dialog(self):
        if not self._has_ui_permission(PERM_VERSEMENT_REVERSE_PAYMENT):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'annuler un paiement de versement.")
            return
        _log_payment_history_event(
            "info",
            "Versement reversal dialog requested",
            **self._versement_reversal_context(
                backend_available=self._has_reverse_versement_backend(),
            ),
        )
        if not self.versement_id:
            _log_payment_history_event(
                "warning",
                "Versement reversal dialog blocked: missing versement id",
                **self._versement_reversal_context(),
            )
            QMessageBox.information(self, "Annulation", "Le versement est introuvable.")
            return
        if self._has_facture_reference():
            self._open_versement_settlement_dialog()
            return
        if not self._has_reverse_versement_backend():
            _log_payment_history_event(
                "warning",
                "Versement reversal dialog blocked: backend unavailable",
                **self._versement_reversal_context(
                    backend_available=self._has_reverse_versement_backend(),
                ),
            )
            QMessageBox.information(self, "Annulation", "Le module d'annulation des paiements versement n'est pas disponible.")
            return

        payments = self._reversible_versement_payments()
        if not payments:
            _log_payment_history_event(
                "warning",
                "Versement reversal dialog has no reversible payments",
                **self._versement_reversal_context(
                    diagnostics=getattr(self, "_last_reversal_diagnostics", []),
                ),
            )
            QMessageBox.information(self, "Annulation", self._no_reversible_payment_message())
            return

        dialog = VersementPaymentReversalDialog(self.sale_details, payments, parent=self)
        if dialog.exec() != QDialog.Accepted:
            selected_payment = dialog.selected_payment()
            _log_payment_history_event(
                "info",
                "Versement reversal dialog cancelled by user",
                **self._versement_reversal_context(
                    candidate_count=len(payments),
                    selected_payment_id=_positive_int((selected_payment or {}).get("id")),
                    reason_length=len(dialog.reason() or ""),
                ),
            )
            return

        payment = dialog.selected_payment()
        payment_id = _positive_int((payment or {}).get("id"))
        if not payment_id:
            _log_payment_history_event(
                "warning",
                "Versement reversal selected payment invalid",
                **self._versement_reversal_context(selected_payment=payment),
            )
            QMessageBox.warning(self, "Annulation", "Paiement sélectionné invalide.")
            return

        reason = dialog.reason()
        amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
        weight = _safe_float(payment.get("paid_weight") or payment.get("weight") or payment.get("purchased_weight"))
        _log_payment_history_event(
            "info",
            "Versement reversal payment selected",
            **self._versement_reversal_context(
                selected_payment_id=payment_id,
                selected_amount=amount,
                selected_weight=weight,
                reason_length=len(reason or ""),
                selected_payment_diagnostic=self._reversal_diagnostic_for_payment(
                    payment,
                    self._locally_reversed_payment_ids(),
                ),
            ),
        )
        reply = QMessageBox.question(
            self,
            "Confirmer l'annulation",
            (
                f"Annuler le paiement #{payment_id} ?\n\n"
                f"Montant: {amount:,.2f} DA\n"
                f"Poids: {weight:.3f} g\n"
                "Une écriture d'annulation sera enregistrée dans l'historique du versement."
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            _log_payment_history_event(
                "info",
                "Versement reversal confirmation declined",
                **self._versement_reversal_context(selected_payment_id=payment_id),
            )
            return

        client_payments = self.manager.client_payments
        try:
            _log_payment_history_event(
                "info",
                "Versement reversal backend call started",
                **self._versement_reversal_context(
                    selected_payment_id=payment_id,
                    user_id=active_user_id.get(),
                ),
            )
            reversal_id = client_payments.reverse_versement_payment(
                payment_id,
                user_id=active_user_id.get(),
                reason=reason,
            )
        except TypeError:
            _log_payment_history_event(
                "warning",
                "Versement reversal backend call retrying legacy signature",
                **self._versement_reversal_context(selected_payment_id=payment_id),
            )
            reversal_id = client_payments.reverse_versement_payment(payment_id)
        if not reversal_id:
            _log_payment_history_event(
                "warning",
                "Versement reversal backend returned no reversal id",
                **self._versement_reversal_context(selected_payment_id=payment_id),
            )
            QMessageBox.warning(
                self,
                "Annulation",
                "Impossible d'annuler ce paiement. Il est peut-être déjà annulé ou lié à une facture.",
            )
            self.refresh_data()
            return

        _log_payment_history_event(
            "info",
            "Versement reversal backend succeeded",
            **self._versement_reversal_context(
                selected_payment_id=payment_id,
                reversal_id=reversal_id,
            ),
        )
        self.refresh_data()
        self._refresh_parent_views()
        QMessageBox.information(self, "Annulation", "Paiement annulé dans l'historique du versement.")

    def _open_versement_settlement_dialog(self):
        if not self._has_ui_permission(PERM_VERSEMENT_REGULARISE_FACTURE):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de regulariser ce versement.")
            return
        if not self.versement_id or not self._has_facture_reference():
            QMessageBox.information(self, "Regularisation", "Aucune facture liee n'est disponible pour ce versement.")
            return
        sale_id = self._linked_facture_sale_id()
        can_cancel_facture = bool(sale_id and self._has_linked_facture_settlement_backend())
        _log_payment_history_event(
            "info",
            "Versement settlement dialog requested",
            **self._versement_reversal_context(
                linked_facture_sale_id=sale_id,
                settlement_backend_available=self._has_linked_facture_settlement_backend(),
            ),
        )
        dialog = VersementSettlementDialog(
            self.sale_details,
            self._facture_reference_label(),
            sale_id,
            can_cancel_facture,
            parent=self,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        if dialog.selected_action() == VersementSettlementDialog.ACTION_CANCEL_FACTURE:
            self._cancel_linked_facture_for_settlement(sale_id)

    def _cancel_linked_facture_for_settlement(self, sale_id: int):
        if not self._has_ui_permission(PERM_VERSEMENT_REGULARISE_FACTURE):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de regulariser ce versement.")
            return
        sale_id = _positive_int(sale_id)
        if not sale_id or not self._has_linked_facture_settlement_backend():
            QMessageBox.warning(
                self,
                "Regularisation",
                "La facture liee ne peut pas etre retrouvee automatiquement.",
            )
            return
        facture_label = self._facture_reference_label()
        reply = QMessageBox.question(
            self,
            "Confirmer regularisation",
            (
                f"Annuler {facture_label} pour liberer le versement ?\n\n"
                "La facture sera retiree des vues actives, puis le versement pourra etre corrige."
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        _log_payment_history_event(
            "info",
            "Cancelling linked facture for versement settlement",
            **self._versement_reversal_context(linked_facture_sale_id=sale_id),
        )
        try:
            ok = bool(self.manager.sales.delete_sale(sale_id))
        except Exception as exc:
            _log_payment_history_event(
                "error",
                "Linked facture settlement failed",
                **self._versement_reversal_context(linked_facture_sale_id=sale_id, error=str(exc)),
            )
            QMessageBox.critical(self, "Regularisation", f"Erreur lors de l'annulation de la facture:\n{exc}")
            return
        if not ok:
            _log_payment_history_event(
                "warning",
                "Linked facture settlement delete_sale returned false",
                **self._versement_reversal_context(linked_facture_sale_id=sale_id),
            )
            QMessageBox.warning(self, "Regularisation", "Impossible d'annuler la facture liee.")
            return
        QMessageBox.information(
            self,
            "Regularisation",
            "Facture liee annulee. Le versement est maintenant disponible pour correction.",
        )
        self.refresh_data()
        self._refresh_parent_views()

    def _open_add_versement_dialog(self):
        if not self._has_ui_permission(PERM_VERSEMENT_ADD):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'ajouter un versement.")
            return
        if self.versement_id:
            dialog = VersementPaymentEntryDialog(self.sale_details, self.manager, parent=self)
            if dialog.exec() != QDialog.Accepted:
                return
            ok = self._add_internal_versement_payment(dialog.get_data())
            if not ok:
                QMessageBox.warning(self, "Versement", "Impossible d'enregistrer ce paiement.")
                return
            self.refresh_data()
            self._refresh_parent_views()
            if self._offer_facture_creation_after_completed_payment():
                return
            QMessageBox.information(self, "Versement", "Paiement ajoute au versement.")
            return

        dialog = VersementEntryDialog(
            self.sale_details,
            self.manager,
            parent=self,
            allow_free=not bool(self.sale_id),
        )
        if dialog.exec() != QDialog.Accepted:
            return

        data = dialog.get_payment_data()
        if data["mode"] == VersementEntryDialog.MODE_SALE:
            ok = self._add_sale_versement(data)
        elif data["mode"] == VersementEntryDialog.MODE_FREE:
            if self.sale_id:
                QMessageBox.warning(
                    self,
                    "Versement",
                    "Depuis cette fenêtre, le versement doit être lié à la facture ou au crédit affiché.",
                )
                return
            ok = self._add_free_versement(data)
        else:
            ok = False

        if not ok:
            QMessageBox.warning(self, "Versement", "Impossible d'enregistrer ce versement.")
            return

        self.refresh_data()
        self._refresh_parent_views()
        QMessageBox.information(self, "Versement", "Versement enregistré.")

    def _add_internal_versement_payment(self, data: dict) -> bool:
        if not self.versement_id or not hasattr(self.manager, "client_payments"):
            return False
        notes = data.get("notes") or ""
        cash_transaction = self._cash_transaction(
            data,
            f"Paiement versement #{int(self.versement_id):05d} | {notes}",
            transaction_type="VERSEMENT_PAYMENT",
        )
        try:
            return bool(
                self.manager.client_payments.add_versement_payment(
                    self.versement_id,
                    data["amount"],
                    paid_weight=data.get("paid_weight") or 0,
                    current_gold_rate=data.get("current_gold_rate") or 0,
                    notes=notes,
                    cash_transaction=cash_transaction,
                    user_id=active_user_id.get(),
                    payment_method="CASH" if cash_transaction else None,
                )
            )
        except TypeError:
            return bool(
                self.manager.client_payments.add_versement_payment(
                    self.versement_id,
                    data["amount"],
                    paid_weight=data.get("paid_weight") or 0,
                    current_gold_rate=data.get("current_gold_rate") or 0,
                    notes=notes,
                )
            )

    def _add_sale_versement(self, data: dict) -> bool:
        if not self.sale_id:
            return False
        notes = data.get("notes") or ""
        label = "Reglement credit client" if self._is_credit_source() else "Versement sur produit"
        cash_transaction = self._cash_transaction(data, f"{label} #{int(self.sale_id):05d} | {notes}")
        try:
            return bool(
                self.manager.sales.add_payment(
                    self.sale_id,
                    data["amount"],
                    current_gold_rate=data["current_gold_rate"],
                    notes=notes,
                    cash_transaction=cash_transaction,
                    user_id=active_user_id.get(),
                )
            )
        except TypeError:
            return bool(
                self.manager.sales.add_payment(
                    self.sale_id,
                    data["amount"],
                    data["current_gold_rate"],
                    notes,
                )
            )

    def _add_free_versement(self, data: dict) -> bool:
        if not self.client_id or not hasattr(self.manager, "client_payments"):
            return False
        notes = data.get("notes") or ""
        purchased_weight = float(data.get("purchased_weight") or 0)
        current_gold_rate = float(data.get("current_gold_rate") or 0)
        if data.get("track_weight") and purchased_weight > 0:
            weight_note = (
                f"Poids acquis: {purchased_weight:.3f} g "
                f"@ {current_gold_rate:,.2f} DA/g"
            )
            notes = f"{notes} | {weight_note}" if notes else weight_note
            cash_transaction = self._cash_transaction(
                data,
                f"Versement Libre | {notes}",
                transaction_type="VERSEMENT_PAYMENT",
            )
            if hasattr(self.manager.client_payments, "create_versement"):
                versement_id = self.manager.client_payments.create_versement(
                    client_id=self.client_id,
                    versement_type=VERSEMENT_LIBRE,
                    total_amount=data["amount"],
                    total_weight=purchased_weight,
                    initial_payment_amount=data["amount"],
                    initial_paid_weight=purchased_weight,
                    currency_id=data.get("currency_id") or 1,
                    user_id=active_user_id.get(),
                    notes=notes,
                    metal_purity=data.get("metal_purity_at_payment") or 0,
                    metal_rate_reference=current_gold_rate,
                    cash_transaction=cash_transaction,
                )
                return bool(versement_id)
            return False

        cash_transaction = self._cash_transaction(
            data,
            f"Versement Libre | {notes}",
            transaction_type="VERSEMENT_PAYMENT",
        )
        if hasattr(self.manager.client_payments, "create_free_versement"):
            versement_id = self.manager.client_payments.create_free_versement(
                client_id=self.client_id,
                amount=data["amount"],
                user_id=active_user_id.get(),
                notes=notes,
                currency_id=data.get("currency_id") or 1,
                cash_transaction=cash_transaction,
            )
            return bool(versement_id)
        if hasattr(self.manager.client_payments, "create_versement"):
            versement_id = self.manager.client_payments.create_versement(
                client_id=self.client_id,
                versement_type=VERSEMENT_LIBRE,
                total_amount=data["amount"],
                initial_payment_amount=data["amount"],
                currency_id=data.get("currency_id") or 1,
                user_id=active_user_id.get(),
                notes=notes,
                cash_transaction=cash_transaction,
            )
            return bool(versement_id)
        return False

    def _cash_transaction(self, data: dict, description: str,
                          transaction_type: str = "DEBT_PAYMENT") -> dict | None:
        if not data.get("apply_caisse"):
            return None
        location_id = data.get("location_id")
        if not location_id:
            return None
        return {
            "location_id": location_id,
            "currency_id": data.get("currency_id") or 1,
            "transaction_type": transaction_type,
            "description": description.strip(" |"),
            "session_id": self._active_session_id(location_id),
        }

    def _active_session_id(self, location_id):
        user_id = active_user_id.get()
        try:
            if user_id and hasattr(self.manager, "sessions"):
                session = self.manager.sessions.get_active_session_by_user(user_id)
                if session and int(session.get("location_id") or 0) == int(location_id):
                    return session.get("id")
        except Exception:
            return None
        return None

    def _refresh_parent_views(self):
        parent = self.parent()
        if parent and hasattr(parent, "load_excel_data"):
            parent.load_excel_data(reset=True)
        if parent and hasattr(parent, "load_credit_client_data"):
            parent.load_credit_client_data()
        if parent and hasattr(parent, "load_sales"):
            parent.load_sales(reset=False)

    def print_receipt_via_parent(self):
        has_permission = getattr(self, "_has_ui_permission", lambda _key: True)
        if not has_permission(PERM_VERSEMENT_PRINT):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'imprimer un Bon de Versement.")
            return
        if self.versement_id:
            if self.parent() and hasattr(self.parent(), "print_versement_document_receipt"):
                self.parent().print_versement_document_receipt(self.versement_id)
                return
            self._print_top_level_versement_receipt()
            return
        if self.sale_id and self._is_credit_source():
            self._show_credit_print_message()
            return
        if (
            self.parent()
            and hasattr(self.parent(), "print_versement_receipt")
            and self.sale_id
            and any(_is_product_versement_payment(payment) for payment in self.payments)
        ):
            self.parent().print_versement_receipt(self.sale_id)
            return
        self._print_receipt_locally()

    def _print_receipt_locally(self):
        if not self.payments:
            QMessageBox.information(self, "Versement", "Aucun versement a imprimer.")
            return
        try:
            if self.versement_id:
                self._print_top_level_versement_receipt()
            elif self.sale_id and self._is_credit_source():
                self._show_credit_print_message()
            elif self.sale_id:
                self._print_sale_versement_receipt()
            else:
                self._print_free_versement_receipt()
        except Exception as exc:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la generation du recu :\n{exc}")

    def _show_credit_print_message(self):
        QMessageBox.information(
            self,
            "Credit client",
            "Le credit client utilise un parcours dedie et ne s'imprime pas comme un Bon de Versement ordinaire.",
        )

    def _print_top_level_versement_receipt(self):
        if not self.versement_id:
            return
        versement_type = str(self.sale_details.get("versement_type") or "").upper()
        if versement_type == VERSEMENT_LIBRE:
            self._print_free_versement_receipt()
        else:
            self._print_sale_versement_receipt()

    def _print_sale_versement_receipt(self):
        details = self.sale_details or self._load_details()
        if self.versement_id:
            payments = []
            versement_number = _top_level_versement_number(details, self.versement_id)
            versement_type = str(details.get("versement_type") or VERSEMENT_PRODUIT).upper()
            facture_number = str(details.get("facture_number") or "").strip()
            linked_sale_id = details.get("linked_sale_id") or details.get("sale_id")
            for payment in self.payments:
                row = dict(payment)
                row["operation_number"] = versement_number
                row["receipt_number"] = versement_number
                row["document_type"] = versement_type
                row["payment_type"] = versement_type
                row["amount"] = float(row.get("amount_base") or row.get("amount") or 0)
                row["purchased_weight"] = float(row.get("paid_weight") or 0)
                payments.append(row)
            if not payments:
                payments.append({
                    "id": details.get("id"),
                    "operation_number": versement_number,
                    "receipt_number": versement_number,
                    "document_type": versement_type,
                    "payment_type": versement_type,
                    "amount": float(details.get("paid_amount") or 0),
                    "purchased_weight": float(details.get("paid_weight") or 0),
                    "payment_date": details.get("opened_at"),
                })

            items_for_pdf = []
            total_quantity = 0.0
            for item in details.get("items", []) or []:
                total_weight = float(item.get("total_weight") or 0)
                item_kind = str(item.get("item_kind") or "").upper()
                is_weight = total_weight > 0 or item_kind == "WEIGHT"
                paid_amount, remaining_amount, remaining_weight = self._versement_item_amounts(item)
                items_for_pdf.append({
                    "name": item.get("description") or "Article",
                    "barcode": item.get("item_barcode") or item.get("barcode"),
                    "inventory_id": item.get("inventory_id"),
                    "item_type": "WEIGHT" if is_weight else "QTY",
                    "cart_sold_weight": total_weight,
                    "cart_sold_qty": 1,
                    "cart_line_total": float(item.get("total_amount") or 0),
                    "allocated_payment": paid_amount,
                    "item_paid_amount": paid_amount,
                    "item_paid_weight": float(item.get("paid_weight") or 0),
                    "item_remaining_amount": remaining_amount,
                    "item_remaining_weight": remaining_weight,
                    "status": item.get("status"),
                })
                if not is_weight:
                    total_quantity += 1

            client_name = details.get("client_name") or self._client_name(self.client_id) or "Passager"
            data = {
                "customer_name": client_name,
                "sale_id": linked_sale_id,
                "facture_number": facture_number,
                "items": items_for_pdf,
                "total_price": float(details.get("total_amount") or 0),
                "total_weight": float(details.get("total_weight") or 0),
                "total_quantity": total_quantity,
                "total_paid": float(details.get("paid_amount") or 0),
                "remaining_amount": float(details.get("remaining_amount") or 0),
                "remaining_weight": float(details.get("remaining_weight") or 0),
                "remaining_quantity": 0,
                "versements": payments,
                "exact_paid_weight": float(details.get("paid_weight") or 0),
            }
            client_dir = self._receipt_client_dir(client_name)
            out_path = os.path.abspath(os.path.join(client_dir, build_product_versement_filename(data)))
            pdf_path = ReceiptGenerator.generate_product_versement_receipt(data, out_path)
            if pdf_path and os.path.exists(pdf_path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))
            return

        payments = [
            dict(payment)
            for payment in self.payments
            if _is_product_versement_payment(payment)
        ]
        if not payments:
            QMessageBox.information(self, "Versement", "Aucun versement sur produit a imprimer.")
            return
        items_for_pdf = []
        total_paid_weight = 0.0
        real_total_weight = 0.0
        total_quantity = 0.0
        for item in details.get("items", []) or []:
            new_item = dict(item)
            sold_weight = float(item.get("sold_weight") or item.get("weight") or 0)
            sold_qty = float(item.get("sold_qty") or item.get("sold_quantity") or item.get("quantity") or 1)
            paid_weight = float(item.get("item_paid_weight") or 0)
            new_item["item_type"] = "WEIGHT" if sold_weight > 0 else "QTY"
            new_item["cart_sold_weight"] = sold_weight
            new_item["cart_sold_qty"] = sold_qty
            new_item["cart_line_total"] = float(item.get("sold_price") or item.get("cart_line_total") or 0)
            new_item["allocated_payment"] = float(item.get("allocated_payment") or 0)
            new_item["item_paid_weight"] = paid_weight
            items_for_pdf.append(new_item)
            real_total_weight += sold_weight
            total_paid_weight += paid_weight
            if sold_weight <= 0:
                total_quantity += sold_qty

        if real_total_weight <= 0:
            real_total_weight = float(details.get("total_weight") or 0)
        if total_paid_weight <= 0:
            total_paid_weight = float(details.get("paid_weight") or 0)

        client_name = details.get("client_name") or self._client_name(self.client_id) or "Passager"
        total_price = float(details.get("final_amount") or details.get("total_amount") or 0)
        paid_amount = float(details.get("paid_amount") or sum(float(p.get("amount") or 0) for p in self.payments))
        remaining_amount = float(details.get("remaining_amount") or max(0.0, total_price - paid_amount))
        remaining_weight = float(details.get("remaining_weight") or max(0.0, real_total_weight - total_paid_weight))
        data = {
            "customer_name": client_name,
            "sale_id": self.sale_id,
            "facture_number": details.get("facture_number") or "",
            "items": items_for_pdf,
            "total_price": total_price,
            "total_weight": real_total_weight,
            "total_quantity": total_quantity,
            "total_paid": paid_amount,
            "remaining_amount": remaining_amount,
            "remaining_weight": remaining_weight,
            "remaining_quantity": details.get("remaining_quantity") or 0,
            "versements": payments,
            "exact_paid_weight": total_paid_weight,
        }

        client_dir = self._receipt_client_dir(client_name)
        out_path = os.path.abspath(os.path.join(client_dir, build_product_versement_filename(data)))
        pdf_path = ReceiptGenerator.generate_product_versement_receipt(data, out_path)
        if pdf_path and os.path.exists(pdf_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))

    def _print_free_versement_receipt(self):
        client_name = self.sale_details.get("client_name") or self._client_name(self.client_id)
        if self.versement_id:
            amount = float(self.sale_details.get("total_amount") or self.sale_details.get("paid_amount") or 0)
            used_amount = float(self.sale_details.get("used_amount") or 0)
            remaining_amount = float(
                self.sale_details.get("available_amount")
                or max(0.0, amount - used_amount)
            )
            payments = [{
                "id": self.sale_details.get("id") or self.versement_id,
                "operation_number": _top_level_versement_number(self.sale_details, self.versement_id),
                "receipt_number": _top_level_versement_number(self.sale_details, self.versement_id),
                "document_type": VERSEMENT_LIBRE,
                "payment_type": VERSEMENT_LIBRE,
                "amount": amount,
                "used_amount": used_amount,
                "remaining_amount": remaining_amount,
                "payment_date": self.sale_details.get("opened_at") or datetime.datetime.now(),
                "notes": self.sale_details.get("notes") or "",
            }]
            data = {
                "customer_name": client_name,
                "phone": self.sale_details.get("client_phone") or self.sale_details.get("phone") or "",
                "versements": payments,
            }
            client_dir = self._receipt_client_dir(client_name)
            filename = build_free_versement_filename(
                data,
                datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'),
            )
            out_path = os.path.abspath(os.path.join(client_dir, filename))
            pdf_path = ReceiptGenerator.generate_global_versement_receipt(data, out_path)
            if pdf_path and os.path.exists(pdf_path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))
            return

        payments = [
            dict(payment)
            for payment in self.payments
            if _is_free_versement_payment(payment)
        ]
        if not payments:
            QMessageBox.information(self, "Versement", "Aucun versement libre a imprimer.")
            return
        data = {
            "customer_name": client_name,
            "phone": self.sale_details.get("phone", ""),
            "versements": payments,
        }

        client_dir = self._receipt_client_dir(client_name)
        filename = build_free_versement_filename(
            data,
            datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'),
        )
        out_path = os.path.abspath(os.path.join(client_dir, filename))
        pdf_path = ReceiptGenerator.generate_global_versement_receipt(data, out_path)
        if pdf_path and os.path.exists(pdf_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))

    def _receipt_client_dir(self, client_name: str) -> str:
        global_cfg, _ = PdfHelper.load_pdf_config()
        invoice_dir = global_cfg.get("invoice_path", "./factures")
        safe_client = re.sub(r'[\\/*?:"<>|]', "", str(client_name or "")).strip() or "Client"
        client_dir = os.path.join(invoice_dir, safe_client)
        os.makedirs(client_dir, exist_ok=True)
        return client_dir
