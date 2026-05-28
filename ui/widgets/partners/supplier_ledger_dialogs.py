"""Structured supplier account and daily receipt dialogs."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from database.system_logger import active_user_id
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.partners.supplier_touch_helpers import (
    confirm_receipt_save,
    wrap_supplier_numpad,
)


class SupplierAccountsDialog(QDialog):
    """Manage LOCAL/IMPORT accounts without deleting historical data."""

    def __init__(self, manager, supplier_id: int, supplier_name: str, metals, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.supplier_id = supplier_id
        self.metals = list(metals or [])
        self.selected_account_id = None
        self.selected_account_active = None
        self.vkb = None
        self.setWindowTitle(f"Comptes fournisseur - {supplier_name}")
        self.resize(980, 600)
        self._build_ui()
        self.load_accounts()

    def show_virtual_keyboard(self):
        if not self.vkb:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog

            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["Code", "Nom", "Type", "Metal", "Titre", "Etat", "Or (g)", "Arg. (g)", "DA"]
        )
        apply_touch_table_defaults(self.table)
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.cellClicked.connect(self.select_account)
        layout.addWidget(self.table)

        editor = QGroupBox("Compte")
        form = QFormLayout(editor)
        self.inp_code = QLineEdit()
        self.inp_name = QLineEdit()
        self.combo_type = QComboBox()
        for account_type in ("LOCAL", "IMPORT", "DEFAULT", "LABOR", "OTHER"):
            self.combo_type.addItem(account_type, account_type)
        self.combo_metal = QComboBox()
        for metal in self.metals:
            self.combo_metal.addItem(
                f"{metal.get('name', '')} ({float(metal.get('purity_value') or 0):.0f})",
                metal.get("id"),
            )
        self.spin_purity = QDoubleSpinBox()
        self.spin_purity.setRange(0.01, 999.99)
        self.spin_purity.setDecimals(2)
        self.spin_purity.setSuffix(" /1000")
        self.chk_active = QCheckBox("Actif")
        self.chk_active.setChecked(True)
        self.chk_active.setEnabled(False)
        for input_widget in (
            self.inp_code,
            self.inp_name,
            self.combo_type,
            self.combo_metal,
            self.spin_purity,
        ):
            apply_touch_input_defaults(input_widget)
        form.addRow("Code :", self.inp_code)
        form.addRow("Nom :", self.inp_name)
        form.addRow("Type :", self.combo_type)
        form.addRow("Metal reference :", self.combo_metal)
        form.addRow("Titre reference :", wrap_supplier_numpad(self, self.spin_purity, "Titre reference"))
        form.addRow("", self.chk_active)
        layout.addWidget(editor)

        actions = QHBoxLayout()
        self.btn_new = QPushButton("Nouveau")
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.setProperty("permission_key", "supplier_operation_create")
        self.btn_toggle = QPushButton("Activer / Desactiver")
        self.btn_toggle.setProperty("permission_key", "supplier_operation_create")
        self.btn_keyboard = QPushButton("Clavier")
        self.btn_close = QPushButton("Fermer")
        self.btn_new.clicked.connect(self.clear_editor)
        self.btn_save.clicked.connect(self.save_account)
        self.btn_toggle.clicked.connect(self.toggle_account)
        self.btn_keyboard.clicked.connect(self.show_virtual_keyboard)
        self.btn_close.clicked.connect(self.accept)
        for button in (self.btn_new, self.btn_save, self.btn_toggle, self.btn_keyboard, self.btn_close):
            apply_touch_button_defaults(button, primary=button is self.btn_save)
            actions.addWidget(button)
        layout.addLayout(actions)

    def load_accounts(self):
        summary = self.manager.supplier_operations.get_supplier_account_summary(self.supplier_id)
        accounts = list(summary.get("accounts") or [])
        metal_names = {metal.get("id"): metal.get("name", "") for metal in self.metals}
        self.table.setRowCount(0)
        for account in accounts:
            row = self.table.rowCount()
            self.table.insertRow(row)
            code_item = QTableWidgetItem(account.get("account_code") or "DEFAULT")
            code_item.setData(Qt.UserRole, account)
            self.table.setItem(row, 0, code_item)
            values = [
                account.get("account_name") or "",
                account.get("account_type") or "",
                metal_names.get(account.get("reference_metal_type_id"), ""),
                f"{float(account.get('reference_purity') or 0):.2f}",
                "Actif" if account.get("is_active", True) else "Inactif",
                f"{float(account.get('gold_balance_grams') or 0):.3f}",
                f"{float(account.get('silver_balance_grams') or 0):.3f}",
                f"{float(account.get('money_balance_dzd') or 0):,.2f}",
            ]
            for column, value in enumerate(values, start=1):
                self.table.setItem(row, column, QTableWidgetItem(value))
        totals = summary.get("totals") or {}
        self.table.insertRow(self.table.rowCount())
        total_row = self.table.rowCount() - 1
        self.table.setItem(total_row, 0, QTableWidgetItem("TOTAL"))
        self.table.setItem(total_row, 6, QTableWidgetItem(f"{float(totals.get('gold_balance_grams') or 0):.3f}"))
        self.table.setItem(total_row, 7, QTableWidgetItem(f"{float(totals.get('silver_balance_grams') or 0):.3f}"))
        self.table.setItem(total_row, 8, QTableWidgetItem(f"{float(totals.get('money_balance_dzd') or 0):,.2f}"))

    def select_account(self, row: int, _column: int):
        item = self.table.item(row, 0)
        account = item.data(Qt.UserRole) if item else None
        if not account:
            return
        self.selected_account_id = account.get("supplier_account_id")
        self.selected_account_active = bool(account.get("is_active", True))
        self.inp_code.setText(account.get("account_code") or "")
        self.inp_name.setText(account.get("account_name") or "")
        idx = self.combo_type.findData(account.get("account_type"))
        if idx >= 0:
            self.combo_type.setCurrentIndex(idx)
        idx = self.combo_metal.findData(account.get("reference_metal_type_id"))
        if idx >= 0:
            self.combo_metal.setCurrentIndex(idx)
        self.spin_purity.setValue(float(account.get("reference_purity") or 0))
        self.chk_active.setChecked(self.selected_account_active)

    def clear_editor(self):
        self.selected_account_id = None
        self.selected_account_active = None
        self.inp_code.clear()
        self.inp_name.clear()
        self.combo_type.setCurrentIndex(0)
        self.spin_purity.setValue(0.01)
        self.chk_active.setChecked(True)

    def _operator_id(self):
        user_id = active_user_id.get()
        if not user_id:
            QMessageBox.critical(self, "Erreur", "Une session utilisateur est requise.")
        return user_id

    def save_account(self):
        user_id = self._operator_id()
        if not user_id:
            return
        success, message, account_id = self.manager.supplier_operations.save_supplier_account(
            self.supplier_id,
            self.inp_code.text(),
            self.inp_name.text(),
            self.combo_type.currentData(),
            self.combo_metal.currentData(),
            self.spin_purity.value(),
            user_id,
            self.selected_account_id,
        )
        if not success:
            QMessageBox.critical(self, "Erreur", message)
            return
        self.selected_account_id = account_id
        self.load_accounts()

    def toggle_account(self):
        if not self.selected_account_id:
            QMessageBox.warning(self, "Attention", "Selectionnez un compte.")
            return
        user_id = self._operator_id()
        if not user_id:
            return
        action_text = "activer" if not self.selected_account_active else "desactiver"
        reply = QMessageBox.question(
            self,
            "Confirmer le changement",
            f"Voulez-vous {action_text} ce compte fournisseur ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        success, message = self.manager.supplier_operations.set_supplier_account_active(
            self.supplier_id,
            self.selected_account_id,
            not self.selected_account_active,
            user_id,
        )
        if not success:
            QMessageBox.critical(self, "Erreur", message)
            return
        self.clear_editor()
        self.load_accounts()


class SupplierReceiptDialog(QDialog):
    """Build a structured Poids / Afacon / Montant goods receipt."""

    WEIGHT_QUANTUM = Decimal("0.001")
    MONEY_QUANTUM = Decimal("0.01")

    def __init__(self, supplier_name: str, accounts, locations, currencies, parent=None):
        super().__init__(parent)
        self.accounts = list(accounts or [])
        self.lines = []
        self.vkb = None
        self.setWindowTitle(f"Bon d'achat fournisseur - {supplier_name}")
        self.resize(1220, 760)
        self._build_ui(locations, currencies)

    def show_virtual_keyboard(self):
        if not self.vkb:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog

            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    @classmethod
    def calculate_values(cls, raw_weight, input_purity, reference_purity, labor_price, entered_amount=None):
        try:
            raw = Decimal(str(raw_weight)).quantize(cls.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP)
            purity = Decimal(str(input_purity))
            reference = Decimal(str(reference_purity))
            labor = Decimal(str(labor_price))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("Valeurs numeriques invalides.") from exc
        if raw <= 0 or purity <= 0 or reference <= 0 or labor < 0:
            raise ValueError("Poids, titre et reference doivent etre valides.")
        accounted = (raw * purity / reference).quantize(cls.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP)
        calculated = (raw * labor).quantize(cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        stored = calculated if entered_amount is None else Decimal(str(entered_amount)).quantize(
            cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        difference = (stored - calculated).quantize(cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        return {
            "raw_weight": raw,
            "accounted_weight": accounted,
            "calculated_labor_amount": calculated,
            "money_amount": stored,
            "amount_difference": difference,
            "requires_review": entered_amount is not None and difference != 0,
        }

    def _build_ui(self, locations, currencies):
        layout = QVBoxLayout(self)
        header = QGroupBox("Document")
        header_form = QFormLayout(header)
        self.date_operation = QDateEdit(QDate.currentDate())
        self.date_operation.setCalendarPopup(True)
        self.combo_account = QComboBox()
        for account in self.accounts:
            self.combo_account.addItem(
                f"{account.get('account_code')} - {account.get('account_name')}",
                account,
            )
        self.combo_type = QComboBox()
        self.combo_type.addItem("Reception / achat metal", "GOODS_RECEIPT")
        self.combo_location = QComboBox()
        for location in locations or []:
            self.combo_location.addItem(location.get("name", ""), location.get("id"))
        self.combo_currency = QComboBox()
        for currency in currencies or []:
            self.combo_currency.addItem(currency.get("code", ""), currency.get("id"))
        self.inp_document_note = QLineEdit()
        for input_widget in (
            self.date_operation,
            self.combo_account,
            self.combo_type,
            self.combo_location,
            self.combo_currency,
            self.inp_document_note,
        ):
            apply_touch_input_defaults(input_widget)
        header_form.addRow("Date :", self.date_operation)
        header_form.addRow("Compte :", self.combo_account)
        header_form.addRow("Type :", self.combo_type)
        header_form.addRow("Coffre reception :", self.combo_location)
        header_form.addRow("Metal physique :", self.combo_currency)
        header_form.addRow("Description :", self.inp_document_note)
        layout.addWidget(header)

        editor = QGroupBox("Ligne Poids / Afacon / Montant")
        form = QFormLayout(editor)
        self.inp_item = QLineEdit()
        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 1000000)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")
        self.spin_purity = QDoubleSpinBox()
        self.spin_purity.setRange(0, 999.99)
        self.spin_purity.setDecimals(2)
        self.spin_labor = QDoubleSpinBox()
        self.spin_labor.setRange(0, 100000000)
        self.spin_labor.setDecimals(2)
        self.spin_labor.setSuffix(" DA/g")
        self.chk_entered_amount = QCheckBox("Montant saisi")
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1000000000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")
        self.inp_notes = QTextEdit()
        self.inp_notes.setMaximumHeight(55)
        self.lbl_preview = QLabel("Poids compte: 0.000 g | Montant calcule: 0.00 DA")
        self.lbl_review = QLabel("")
        self.lbl_review.setStyleSheet("color: #c0392b; font-weight: bold;")
        self.btn_add_line = QPushButton("Ajouter ligne")
        self.btn_add_line.clicked.connect(self.add_line)
        for input_widget in (
            self.inp_item,
            self.spin_weight,
            self.spin_purity,
            self.spin_labor,
            self.spin_amount,
            self.inp_notes,
        ):
            apply_touch_input_defaults(input_widget)
        apply_touch_button_defaults(self.btn_add_line, primary=True)
        for control in (self.spin_weight, self.spin_purity, self.spin_labor, self.spin_amount):
            control.valueChanged.connect(self.update_preview)
        self.chk_entered_amount.toggled.connect(self.update_preview)
        self.combo_account.currentIndexChanged.connect(self.update_preview)
        form.addRow("Description / article :", self.inp_item)
        form.addRow("Poids brut :", wrap_supplier_numpad(self, self.spin_weight, "Poids brut"))
        form.addRow("Titre entree :", wrap_supplier_numpad(self, self.spin_purity, "Titre entree"))
        form.addRow("Afacon :", wrap_supplier_numpad(self, self.spin_labor, "Afacon"))
        form.addRow(self.chk_entered_amount, wrap_supplier_numpad(self, self.spin_amount, "Montant"))
        form.addRow("Notes :", self.inp_notes)
        form.addRow("Calcul :", self.lbl_preview)
        form.addRow("", self.lbl_review)
        form.addRow("", self.btn_add_line)
        layout.addWidget(editor)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["Article", "Poids", "Titre", "Poids compte", "Afacon", "Calc.", "Montant", "Ecart", "Revue"]
        )
        apply_touch_table_defaults(self.table)
        self.table.verticalHeader().setDefaultSectionSize(48)
        layout.addWidget(self.table)

        actions = QHBoxLayout()
        self.btn_remove = QPushButton("Retirer ligne")
        self.btn_remove.clicked.connect(self.remove_selected_line)
        self.btn_cancel = QPushButton("Annuler")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_keyboard = QPushButton("Clavier")
        self.btn_keyboard.clicked.connect(self.show_virtual_keyboard)
        self.btn_save = QPushButton("Enregistrer le bon")
        self.btn_save.setProperty("permission_key", "supplier_operation_create")
        self.btn_save.clicked.connect(self.validate_and_accept)
        for button in (self.btn_remove, self.btn_cancel, self.btn_keyboard, self.btn_save):
            apply_touch_button_defaults(button, primary=button is self.btn_save)
        actions.addWidget(self.btn_remove)
        actions.addStretch()
        actions.addWidget(self.btn_keyboard)
        actions.addWidget(self.btn_cancel)
        actions.addWidget(self.btn_save)
        layout.addLayout(actions)
        self.update_preview()

    def _current_account(self):
        return self.combo_account.currentData() or {}

    def _current_calculation(self):
        account = self._current_account()
        entered = self.spin_amount.value() if self.chk_entered_amount.isChecked() else None
        return self.calculate_values(
            self.spin_weight.value(),
            self.spin_purity.value(),
            account.get("reference_purity"),
            self.spin_labor.value(),
            entered,
        )

    def update_preview(self, *_args):
        try:
            values = self._current_calculation()
            self.lbl_preview.setText(
                f"Poids compte: {values['accounted_weight']:.3f} g | "
                f"Montant calcule: {values['calculated_labor_amount']:.2f} DA"
            )
            if values["requires_review"]:
                self.lbl_review.setText(
                    f"Ecart: {values['amount_difference']:+.2f} DA - revue requise (P-02)"
                )
            else:
                self.lbl_review.setText("")
        except ValueError:
            self.lbl_preview.setText("Poids compte: - | Montant calcule: -")
            self.lbl_review.setText("")

    def add_line(self):
        account = self._current_account()
        try:
            values = self._current_calculation()
        except ValueError as exc:
            QMessageBox.warning(self, "Ligne invalide", str(exc))
            return
        payload = {
            "item_description": self.inp_item.text().strip(),
            "input_metal_type_id": account.get("reference_metal_type_id"),
            "raw_weight": values["raw_weight"],
            "input_purity": self.spin_purity.value(),
            "labor_price_per_gram": self.spin_labor.value(),
            "notes": self.inp_notes.toPlainText().strip(),
        }
        if self.chk_entered_amount.isChecked():
            payload["money_amount"] = values["money_amount"]
        self.lines.append({"payload": payload, "values": values})
        row = self.table.rowCount()
        self.table.insertRow(row)
        cells = [
            payload["item_description"],
            f"{values['raw_weight']:.3f}",
            f"{self.spin_purity.value():.2f}",
            f"{values['accounted_weight']:.3f}",
            f"{self.spin_labor.value():.2f}",
            f"{values['calculated_labor_amount']:.2f}",
            f"{values['money_amount']:.2f}",
            f"{values['amount_difference']:+.2f}",
            "A revoir" if values["requires_review"] else "",
        ]
        for column, value in enumerate(cells):
            item = QTableWidgetItem(value)
            if values["requires_review"] and column in (7, 8):
                item.setForeground(QColor("#c0392b"))
            self.table.setItem(row, column, item)
        if values["requires_review"]:
            QMessageBox.warning(
                self,
                "Montant different",
                "Le montant saisi differe de Poids x Afacon. Le bon sera marque a revoir.",
            )

    def remove_selected_line(self):
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)
            del self.lines[row]

    def validate_and_accept(self):
        if not self._current_account().get("supplier_account_id"):
            QMessageBox.warning(self, "Compte requis", "Selectionnez un compte fournisseur actif.")
            return
        if not self.combo_location.currentData() or not self.combo_currency.currentData():
            QMessageBox.warning(self, "Coffre requis", "Selectionnez le coffre et le metal physique.")
            return
        if not self.lines:
            QMessageBox.warning(self, "Lignes requises", "Ajoutez au moins une ligne.")
            return
        if not confirm_receipt_save(self):
            return
        self.accept()

    def get_data(self):
        account = self._current_account()
        return {
            "operation_type": self.combo_type.currentData(),
            "operation_date": self.date_operation.date().toPython(),
            "supplier_account_id": account.get("supplier_account_id"),
            "location_id": self.combo_location.currentData(),
            "currency_id": self.combo_currency.currentData(),
            "description": self.inp_document_note.text().strip(),
            "lines": [line["payload"] for line in self.lines],
            "requires_review": any(line["values"]["requires_review"] for line in self.lines),
        }
