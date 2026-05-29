# ui\widgets\sales\sales\payment_history_dialog.py

from __future__ import annotations

import datetime
import os
import re

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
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
    QTableWidget,
    QTableWidgetItem,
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
    build_product_versement_filename,
)
from ui.tools.versement_receipt_numbers import prompt_manual_receipt_number_for_pdf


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


def _product_line(item: dict) -> str:
    name = (
        _clean_text(item.get("item_name"))
        or _clean_text(item.get("name"))
        or "Article"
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
        or item.get("metal_purity_at_sale")
        or item.get("purity_value")
        or item.get("purity")
    )
    supplier = (
        _clean_text(item.get("supplier_name"))
        or _clean_text(item.get("supplier"))
    )

    parts = [name]
    if category:
        parts.append(f"Catégorie: {category}")
    if metal or purity:
        metal_text = " ".join(part for part in (metal, purity) if part)
        parts.append(f"Métal/Titre: {metal_text}")
    if supplier:
        parts.append(f"Fournisseur: {supplier}")
    return " | ".join(parts)


def _display_versement_number(operation_number, manual_number="") -> str:
    operation_number = str(operation_number or "").strip()
    manual_number = str(manual_number or "").strip()
    if operation_number and manual_number:
        return f"{operation_number} / {manual_number}"
    return operation_number or manual_number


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
            label = "Versement crédit" if self._is_legacy_credit() else "Versement produit / facture"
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
        return str(self.sale_details.get("source_type") or "").upper() == "LEGACY_CLIENT_CREDIT"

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
            self.chk_caisse.setText("Répercuter ce versement facture sur caisse / coffre")
        else:
            self.chk_caisse.setText("Répercuter ce versement libre sur caisse / coffre")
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
            self.lbl_preview.setText(
                f"{source} - reste actuel: {remaining_da:,.2f} DA"
                f" / {remaining_g:.3f} g. "
                f"Ce versement couvre environ {weight:.3f} g au prix {rate:,.2f} DA/g."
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


class PaymentHistoryDialog(QDialog):
    """
    Fenêtre de détails et versements pour une facture, un crédit publié,
    ou les versements libres d'un client.
    """

    def __init__(self, sale_id: int | None, manager, parent=None, client_id: int | None = None):
        super().__init__(parent)
        self.sale_id = sale_id
        self.client_id = client_id
        self.manager = manager
        self.sale_details: dict = {}
        self.payments: list[dict] = []

        self.setObjectName("paymentHistoryDialog")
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

        self.items_table = QTableWidget(0, 6)
        self.items_table.setHorizontalHeaderLabels(["Article", "Poids", "Prix", "Payé", "Reste", "Etat"])
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.setEditTriggers(QTableWidget.NoEditTriggers)
        apply_touch_table_defaults(self.items_table)
        items_header = self.items_table.horizontalHeader()
        items_header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, 6):
            items_header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        layout.addWidget(self.items_table, 1)

        self.payments_title = QLabel("Historique des versements")
        self.payments_title.setObjectName("sectionTitle")
        layout.addWidget(self.payments_title)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["N° Opération", "Date", "Type", "Montant", "Poids Équiv.", "Observation"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setFocusPolicy(Qt.NoFocus)
        apply_touch_table_defaults(self.table)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        layout.addWidget(self.table, 2)

        self.lbl_empty = QLabel()
        self.lbl_empty.setObjectName("mutedLabel")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        layout.addWidget(self.lbl_empty)

        btn_layout = QHBoxLayout()

        self.btn_add_versement = QPushButton(" Ajouter versement")
        self.btn_add_versement.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        apply_touch_button_defaults(self.btn_add_versement, primary=True)
        self.btn_add_versement.clicked.connect(self._open_add_versement_dialog)

        self.btn_print = QPushButton(" Imprimer / PDF")
        self.btn_print.setIcon(qta.icon("fa5s.file-invoice-dollar"))
        apply_touch_button_defaults(self.btn_print)
        self.btn_print.clicked.connect(self.print_receipt_via_parent)

        self.btn_close = QPushButton(" Fermer")
        apply_touch_button_defaults(self.btn_close)
        self.btn_close.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_add_versement)
        btn_layout.addWidget(self.btn_print)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

    def _maximize_to_screen(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            self.resize(screen.availableGeometry().size())
        self.setWindowState(self.windowState() | Qt.WindowMaximized)

    def refresh_data(self):
        self.sale_details = self._load_details()
        self.client_id = self.client_id or self.sale_details.get("client_id")
        self.payments = self.sale_details.get("payments_history", []) if self.sale_details else []
        self._populate_header()
        self._populate_items()
        self._populate_payments()
        self._update_empty_state()
        self._update_actions()

    def _load_details(self) -> dict:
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
        if self.sale_id:
            title = f"Détails facture / versements - Vente #{int(self.sale_id):05d}"
            self.setWindowTitle(f"Historique des Versements - Vente #{int(self.sale_id):05d}")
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
        self.lbl_paid.setText(f"Verse : {paid:,.2f} DA")
        self.lbl_remaining.setText(f"Reste : {remaining:,.2f} DA")
        self.lbl_weight.setText(f"Poids : {total_weight:.3f} g / reste {remaining_weight:.3f} g")
        self.lbl_source.setText(f"Source : {source}")

        if not self.sale_id:
            free_total = sum(float(p.get("remaining_amount") or p.get("amount") or 0) for p in self.payments)
            self.lbl_total.setText(f"Versements : {len(self.payments)}")
            self.lbl_paid.setText(f"Disponible estimé : {free_total:,.2f} DA")
            self.lbl_remaining.setText("")
            self.lbl_weight.setText("")
            self.lbl_source.setText("Source : Versements libres")

    def _source_label(self) -> str:
        source = str(self.sale_details.get("source_type") or "NORMAL").upper()
        if source == "LEGACY_CLIENT_CREDIT":
            return "Crédit client"
        if source == "LEGACY_OPENING_BALANCE":
            return "Balance initiale"
        return "Normal"

    def _populate_items(self):
        items = self.sale_details.get("items") or []
        self.items_table.setRowCount(0)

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
            operation_number = str(payment.get("operation_number") or "").strip()
            display_number = _display_versement_number(
                operation_number,
                payment.get("manual_receipt_number"),
            )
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

            amount = float(payment.get("amount") or 0)
            total_paid += amount
            it_amt = QTableWidgetItem(f"{amount:,.2f} DA")
            it_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_amt.setFont(QFont("", 12, QFont.Bold))
            it_amt.setForeground(QColor("#27ae60"))

            weight = float(payment.get("weight") or payment.get("purchased_weight") or 0)
            total_weight += weight
            it_w = QTableWidgetItem(f"{weight:.3f} g" if weight > 0 else "-")
            it_w.setTextAlignment(Qt.AlignCenter)
            it_w.setFont(QFont("", 12, QFont.Bold))
            it_w.setForeground(QColor("#2980b9"))

            note = payment.get("note")
            if note is None:
                note = payment.get("notes") or payment.get("product_name") or ""
            it_note = QTableWidgetItem(str(note or ""))

            self.table.setItem(row, 0, it_id)
            self.table.setItem(row, 1, it_date)
            self.table.setItem(row, 2, it_type)
            self.table.setItem(row, 3, it_amt)
            self.table.setItem(row, 4, it_w)
            self.table.setItem(row, 5, it_note)
            self.table.setRowHeight(row, 58 if display_number else 46)

        self.payments_title.setText(
            f"Historique des versements - total {total_paid:,.2f} DA / {total_weight:.3f} g"
        )

    def _payment_type_label(self, payment: dict) -> str:
        raw = str(payment.get("payment_type") or "").upper()
        if raw == "VERSEMENT_LIBRE":
            return "Versement libre"
        if raw in {"ACOMPTE_PRODUIT", "PAIEMENT_FACTURE"}:
            return "Versement produit"
        if raw == "LEGACY_CLIENT_CREDIT":
            return "Crédit client"
        if raw == "LEGACY_OPENING_BALANCE":
            return "Balance initiale"
        return raw.replace("_", " ").title() if raw else "-"

    def _update_empty_state(self):
        has_payments = bool(self.payments)
        self.lbl_empty.setVisible(not has_payments)
        if has_payments:
            self.lbl_empty.setText("")
        elif self.sale_id:
            self.lbl_empty.setText("Aucun versement n'est encore enregistré pour cette facture.")
        else:
            self.lbl_empty.setText("Aucun versement libre n'est encore enregistré pour ce client.")

    def _update_actions(self):
        can_add_sale = bool(self.sale_id and self.sale_details and not self._sale_is_paid())
        can_add_free = bool(self.client_id and not self.sale_id)
        self.btn_add_versement.setEnabled(can_add_sale or can_add_free)
        self.btn_print.setEnabled(bool(self.payments))
        if self.sale_id:
            label = " Ajouter versement crédit" if self._source_label() == "Crédit client" else " Ajouter versement facture"
        else:
            label = " Ajouter versement libre"
        self.btn_add_versement.setText(label)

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

    def _open_add_versement_dialog(self):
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

    def _add_sale_versement(self, data: dict) -> bool:
        if not self.sale_id:
            return False
        notes = data.get("notes") or ""
        label = "Versement crédit" if self._source_label() == "Crédit client" else "Versement facture"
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
        if data.get("track_weight") and data.get("purchased_weight"):
            weight_note = (
                f"Poids acquis: {data['purchased_weight']:.3f} g "
                f"@ {data['current_gold_rate']:,.2f} DA/g"
            )
            notes = f"{notes} | {weight_note}" if notes else weight_note
        cash_transaction = self._cash_transaction(data, f"Versement Libre | {notes}")
        payment_id = self.manager.client_payments.add_free_deposit(
            client_id=self.client_id,
            amount=data["amount"],
            user_id=active_user_id.get(),
            notes=notes,
            metal_rate_at_payment=data.get("current_gold_rate") or 0,
            purchased_weight=data.get("purchased_weight") or 0,
            metal_purity_at_payment=data.get("metal_purity_at_payment") or 0,
            cash_transaction=cash_transaction,
        )
        return bool(payment_id)

    def _cash_transaction(self, data: dict, description: str) -> dict | None:
        if not data.get("apply_caisse"):
            return None
        location_id = data.get("location_id")
        if not location_id:
            return None
        return {
            "location_id": location_id,
            "currency_id": data.get("currency_id") or 1,
            "transaction_type": "DEBT_PAYMENT",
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

    def print_receipt_via_parent(self):
        if self.parent() and hasattr(self.parent(), "print_versement_receipt") and self.sale_id:
            self.parent().print_versement_receipt(self.sale_id)
            return
        self._print_receipt_locally()

    def _print_receipt_locally(self):
        if not self.payments:
            QMessageBox.information(self, "Versement", "Aucun versement a imprimer.")
            return
        try:
            if self.sale_id:
                self._print_sale_versement_receipt()
            else:
                self._print_free_versement_receipt()
        except Exception as exc:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la generation du recu :\n{exc}")

    def _print_sale_versement_receipt(self):
        details = self.sale_details or self._load_details()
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
            "items": items_for_pdf,
            "total_price": total_price,
            "total_weight": real_total_weight,
            "total_quantity": total_quantity,
            "total_paid": paid_amount,
            "remaining_amount": remaining_amount,
            "remaining_weight": remaining_weight,
            "remaining_quantity": details.get("remaining_quantity") or 0,
            "versements": [dict(payment) for payment in self.payments],
            "exact_paid_weight": total_paid_weight,
        }
        if not prompt_manual_receipt_number_for_pdf(self, self.manager, data):
            return

        client_dir = self._receipt_client_dir(client_name)
        out_path = os.path.abspath(os.path.join(client_dir, build_product_versement_filename(data)))
        pdf_path = ReceiptGenerator.generate_product_versement_receipt(data, out_path)
        if pdf_path and os.path.exists(pdf_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))

    def _print_free_versement_receipt(self):
        client_name = self.sale_details.get("client_name") or self._client_name(self.client_id)
        data = {
            "customer_name": client_name,
            "phone": self.sale_details.get("phone", ""),
            "versements": [dict(payment) for payment in self.payments],
        }
        if not prompt_manual_receipt_number_for_pdf(self, self.manager, data):
            return

        client_dir = self._receipt_client_dir(client_name)
        filename = f"{datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}_Bon_Versement_Global.pdf"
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
