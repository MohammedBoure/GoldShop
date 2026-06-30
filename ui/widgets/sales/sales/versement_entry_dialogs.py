# ui/widgets/sales/versement_entry_dialogs.py

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QLabel, QComboBox, QDoubleSpinBox,
    QCheckBox, QLineEdit, QPushButton, QVBoxLayout, QWidget, QMessageBox, QApplication
)
import qtawesome as qta

from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad
from .payment_helpers import _clean_text, _product_line, PERM_VERSEMENT_ADD, CREDIT_SOURCE_TYPES

class VersementEntryDialog(QDialog):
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
            QMessageBox.warning(self, "Prix/g requis", "Saisissez le prix actuel par gramme pour calculer le poids payé.")
            return
        if data.get("track_weight") and data["current_gold_rate"] <= 0:
            QMessageBox.warning(self, "Prix/g requis", "Saisissez le prix actuel par gramme pour calculer le poids.")
            return

        reply = QMessageBox.question(
            self, "Confirmer versement", self._confirmation_text(data),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes: return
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
        pad = VirtualNumpad(title, allow_decimal=spin.decimals() > 0, initial_value=spin.value(), parent=self)
        if pad.exec() != QDialog.Accepted: return
        value = pad.get_value()
        if value == "": return
        try: spin.setValue(float(str(value).replace(",", ".")))
        except (TypeError, ValueError): QMessageBox.warning(self, "Valeur invalide", "La valeur saisie n'est pas numérique.")

    def _fit_to_screen_top(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None: return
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
            if len(items) > 3: lines.append(f"+ {len(items) - 3} autre(s) article(s)")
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
        except Exception: return []
        return []

    def _load_currencies(self):
        try:
            if hasattr(self.manager, "currencies"):
                return self.manager.currencies.get_all_currencies() or []
        except Exception: return []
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
            self.sale_details.get("final_amount") or self.sale_details.get("total_amount") or self.sale_details.get("remaining_amount") or 0
        )
        paid = float(self.sale_details.get("paid_amount") or 0)
        remaining = self.sale_details.get("remaining_amount")
        if remaining is not None: return max(0.0, float(remaining or 0))
        return max(0.0, final_amount - paid)

    def _default_amount(self) -> float:
        remaining = self._remaining_amount()
        if remaining > 0: return min(remaining, 100_000.0)
        return 0.0

    def _sale_price_per_gram(self) -> float:
        total_weight = float(self.sale_details.get("total_weight") or 0)
        final_amount = float(self.sale_details.get("final_amount") or self.sale_details.get("total_amount") or 0)
        if total_weight > 0 and final_amount > 0: return final_amount / total_weight
        return 0.0

    def _default_gold_rate(self) -> float:
        for curr in self._currencies:
            if str(curr.get("code") or "").upper() == "OR":
                rate = float(curr.get("exchange_rate") or curr.get("rate") or 0)
                if rate > 0: return rate
        for curr in self._currencies:
            code = str(curr.get("code") or "").upper()
            symbol = str(curr.get("symbol") or "").lower()
            if code != "DZD" and symbol == "g":
                rate = float(curr.get("exchange_rate") or curr.get("rate") or 0)
                if rate > 0: return rate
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
            if self._is_legacy_credit(): self.chk_caisse.setText("Repercuter ce reglement credit client sur caisse / coffre")
            else: self.chk_caisse.setText("Repercuter ce versement sur produit sur caisse / coffre")
        else:
            self.chk_caisse.setText("Repercuter ce versement libre sur caisse / coffre")
        self._update_preview()

    def _payment_weight(self) -> float:
        rate = float(self.spin_rate.value() or 0)
        amount = float(self.spin_amount.value() or 0)
        if rate <= 0: return 0.0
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
                f"{source} - reste actuel: {remaining_da:,.2f} DA / {remaining_g:.3f} g. "
                f"{action} couvre environ {weight:.3f} g au prix {rate:,.2f} DA/g."
            )
        elif self.chk_track_weight.isChecked():
            self.lbl_preview.setText(f"Versement libre: {amount:,.2f} DA, soit {weight:.3f} g au prix {rate:,.2f} DA/g.")
        else:
            self.lbl_preview.setText(f"Versement libre: {amount:,.2f} DA.")

    def _confirmation_text(self, data: dict) -> str:
        lines = [f"Type: {self.combo_mode.currentText()}", f"Montant: {data['amount']:,.2f} DA"]
        if data.get("track_weight") or data["mode"] == self.MODE_SALE:
            lines.append(f"Poids calculé: {data['purchased_weight']:.3f} g @ {data['current_gold_rate']:,.2f} DA/g")
        lines.append(f"Caisse/coffre: {'Oui' if data['apply_caisse'] else 'Non'}")
        if data["notes"]: lines.append(f"Note: {data['notes']}")
        lines.append("\nVérifier avant validation.")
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
        except Exception: return []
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