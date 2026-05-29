"""Dialog for managing client credit directly inside the application."""

from __future__ import annotations

from PySide6.QtCore import QDate, QEvent, Qt
from PySide6.QtWidgets import (
    QApplication,
    QAbstractSpinBox,
    QComboBox,
    QCompleter,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults, apply_touch_table_defaults


def _editable_keyboard_target(widget):
    current = widget
    while current is not None:
        try:
            if isinstance(current, QComboBox):
                return current.lineEdit() if current.isEditable() else None
            if isinstance(current, QAbstractSpinBox):
                return current.lineEdit()
            if isinstance(current, (QLineEdit, QTextEdit, QPlainTextEdit)):
                return current
            current = current.parentWidget()
        except RuntimeError:
            return None
    return None


def _is_keyboard_target_usable(widget) -> bool:
    if widget is None:
        return False
    try:
        if not widget.isEnabled():
            return False
        if hasattr(widget, "isReadOnly") and widget.isReadOnly():
            return False
    except RuntimeError:
        return False
    return True


def _dialog_keyboard_target(dialog, fallback=None):
    remembered = getattr(dialog, "_last_keyboard_target", None)
    if _is_keyboard_target_usable(remembered):
        try:
            if remembered.window() is dialog:
                return remembered
        except RuntimeError:
            pass

    focus = QApplication.focusWidget()
    target = None
    if focus is not None and (focus is dialog or dialog.isAncestorOf(focus)):
        target = _editable_keyboard_target(focus)
    if _is_keyboard_target_usable(target):
        return target

    try:
        from ui.tools.virtual_keyboard import KeyboardFocusTracker

        previous = KeyboardFocusTracker.last_input_widget
        if previous is not None and previous.window() is dialog:
            target = _editable_keyboard_target(previous)
    except RuntimeError:
        target = None
    if _is_keyboard_target_usable(target):
        return target

    target = _editable_keyboard_target(fallback)
    return target if _is_keyboard_target_usable(target) else None


def _show_keyboard_for(dialog, target, keyboard_attr="vkb"):
    if target is not None:
        target.setFocus(Qt.OtherFocusReason)
    from ui.tools.virtual_keyboard import KeyboardFocusTracker, VirtualKeyboardDialog

    if target is not None:
        dialog._last_keyboard_target = target
        KeyboardFocusTracker.last_input_widget = target
    keyboard = getattr(dialog, keyboard_attr, None)
    if keyboard is None:
        keyboard = VirtualKeyboardDialog(dialog)
        setattr(dialog, keyboard_attr, keyboard)
    keyboard.show()
    keyboard.raise_()


class ClientCreditEditorDialog(QDialog):
    """Editor used by the partners tab to create or update client credits."""

    def __init__(self, manager, parent=None, *, credit=None, selected_client=None):
        super().__init__(parent)
        self.manager = manager
        self.credit = credit or {}
        self.selected_client = selected_client or {}
        self.vkb = None
        self._last_keyboard_target = None
        self.setWindowTitle("Crédit client")
        self.resize(620, 560)
        self._build_ui()
        self._load_clients()
        self._load_inventory_items()
        self._apply_values()
        self._fit_to_screen_top()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.combo_client = QComboBox()
        self.combo_client.setEditable(True)
        self.combo_client.setInsertPolicy(QComboBox.NoInsert)
        self.combo_client.lineEdit().setPlaceholderText("Rechercher un client existant")
        completer = self.combo_client.completer()
        if completer is not None:
            completer.setCompletionMode(QCompleter.PopupCompletion)
            completer.setFilterMode(Qt.MatchContains)

        self.inp_client_name = QLineEdit()
        self.inp_client_name.setPlaceholderText("Nom client si nouveau")
        self.date_credit = QDateEdit(QDate.currentDate())
        self.date_credit.setCalendarPopup(True)
        self.inp_object = QLineEdit()
        self.inp_object.setPlaceholderText("Objet / description")
        self.combo_inventory = QComboBox()
        self.combo_inventory.setEditable(True)
        self.combo_inventory.setInsertPolicy(QComboBox.NoInsert)
        self.combo_inventory.lineEdit().setPlaceholderText("Rechercher une pièce du stock")
        inventory_completer = self.combo_inventory.completer()
        if inventory_completer is not None:
            inventory_completer.setCompletionMode(QCompleter.PopupCompletion)
            inventory_completer.setFilterMode(Qt.MatchContains)

        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 1_000_000)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1_000_000_000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")

        self.spin_paid = QDoubleSpinBox()
        self.spin_paid.setRange(0, 1_000_000_000)
        self.spin_paid.setDecimals(2)
        self.spin_paid.setSuffix(" DA")

        self.spin_price_per_gram = QDoubleSpinBox()
        self.spin_price_per_gram.setRange(0, 1_000_000_000)
        self.spin_price_per_gram.setDecimals(2)
        self.spin_price_per_gram.setSuffix(" DA/g")
        self.spin_price_per_gram.setEnabled(False)

        self.spin_remaining = QDoubleSpinBox()
        self.spin_remaining.setRange(0, 1_000_000_000)
        self.spin_remaining.setDecimals(2)
        self.spin_remaining.setSuffix(" DA")
        self.spin_remaining.setEnabled(False)

        self.spin_remaining_weight = QDoubleSpinBox()
        self.spin_remaining_weight.setRange(0, 1_000_000)
        self.spin_remaining_weight.setDecimals(3)
        self.spin_remaining_weight.setSuffix(" g")
        self.spin_remaining_weight.setEnabled(False)

        self.txt_observation = QTextEdit()
        self.txt_observation.setMaximumHeight(80)

        for widget in (
            self.combo_client,
            self.inp_client_name,
            self.date_credit,
            self.combo_inventory,
            self.inp_object,
            self.spin_weight,
            self.spin_amount,
            self.spin_paid,
            self.spin_price_per_gram,
            self.spin_remaining,
            self.spin_remaining_weight,
            self.txt_observation,
        ):
            apply_touch_input_defaults(widget)
        self._register_keyboard_targets(
            self.combo_client,
            self.combo_client.lineEdit(),
            self.inp_client_name,
            self.combo_inventory,
            self.combo_inventory.lineEdit(),
            self.inp_object,
            self.spin_weight,
            self.spin_amount,
            self.spin_paid,
            self.txt_observation,
        )

        self.spin_weight.valueChanged.connect(self._update_remaining)
        self.spin_amount.valueChanged.connect(self._update_remaining)
        self.spin_paid.valueChanged.connect(self._update_remaining)
        self.combo_inventory.currentIndexChanged.connect(self._on_inventory_changed)

        form.addRow("Client existant:", self.combo_client)
        form.addRow("Ou nouveau client:", self.inp_client_name)
        form.addRow("Date:", self.date_credit)
        form.addRow("Article du stock:", self.combo_inventory)
        form.addRow("Objet:", self.inp_object)
        form.addRow("Poids:", self.spin_weight)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Déjà versé:", self.spin_paid)
        form.addRow("Prix actuel/g:", self.spin_price_per_gram)
        form.addRow("Reste montant:", self.spin_remaining)
        form.addRow("Reste poids:", self.spin_remaining_weight)
        form.addRow("Observation:", self.txt_observation)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.btn_keyboard = QPushButton("Clavier")
        self.btn_keyboard.setToolTip("Clavier")
        self.btn_keyboard.setFocusPolicy(Qt.NoFocus)
        apply_touch_button_defaults(self.btn_keyboard)
        self.btn_keyboard.clicked.connect(self.show_virtual_keyboard)
        buttons.addButton(self.btn_keyboard, QDialogButtonBox.ActionRole)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _register_keyboard_targets(self, *widgets):
        for widget in widgets:
            target = _editable_keyboard_target(widget)
            if not _is_keyboard_target_usable(target):
                continue
            if self._last_keyboard_target is None:
                self._last_keyboard_target = target
            for watched in {widget, target, getattr(widget, "viewport", lambda: None)()}:
                if watched is not None:
                    watched.installEventFilter(self)

    def _remember_keyboard_target(self, widget):
        target = _editable_keyboard_target(widget)
        if not _is_keyboard_target_usable(target):
            try:
                target = _editable_keyboard_target(widget.parentWidget())
            except RuntimeError:
                target = None
        if _is_keyboard_target_usable(target):
            self._last_keyboard_target = target
            try:
                from ui.tools.virtual_keyboard import KeyboardFocusTracker

                KeyboardFocusTracker.last_input_widget = target
            except RuntimeError:
                pass

    def eventFilter(self, obj, event):
        if event.type() in {
            QEvent.FocusIn,
            QEvent.MouseButtonPress,
            QEvent.MouseButtonRelease,
            QEvent.TouchBegin,
        }:
            self._remember_keyboard_target(obj)
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_to_screen_top()

    def _fit_to_screen_top(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        screen_geom = screen.availableGeometry()
        width = min(660, max(560, screen_geom.width() - 40))
        height = min(580, max(500, screen_geom.height() - 320))
        self.resize(width, height)
        x = screen_geom.x() + (screen_geom.width() - self.width()) // 2
        self.move(x, screen_geom.y())

    def _keyboard_target(self):
        return _dialog_keyboard_target(self, self.combo_client.lineEdit() or self.inp_client_name)

    def show_virtual_keyboard(self):
        _show_keyboard_for(self, self._keyboard_target())

    def close_virtual_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_virtual_keyboard()
        super().accept()

    def reject(self):
        self.close_virtual_keyboard()
        super().reject()

    def closeEvent(self, event):
        self.close_virtual_keyboard()
        super().closeEvent(event)

    def _load_clients(self):
        self.combo_client.clear()
        self.combo_client.addItem("Nouveau client / non lié", None)
        clients_service = getattr(self.manager, "clients", None)
        if clients_service is None:
            return
        try:
            clients = clients_service.get_clients_paginated("", 1000, 0)
        except Exception:
            clients = []
        for client in clients or []:
            name = client.get("name") or client.get("client_name") or ""
            self.combo_client.addItem(name, client)

    def _load_inventory_items(self):
        self.combo_inventory.clear()
        self.combo_inventory.addItem("Aucun article du stock", None)
        inventory_service = getattr(self.manager, "inventory", None)
        if inventory_service is None:
            return
        try:
            if hasattr(inventory_service, "get_inventory_items"):
                items = inventory_service.get_inventory_items(status="Available")
            elif hasattr(inventory_service, "get_inventory_paginated"):
                items, _total, _weight = inventory_service.get_inventory_paginated(
                    500, 0, status="SELLABLE"
                )
            else:
                items = []
        except Exception:
            items = []
        for item in items or []:
            self.combo_inventory.addItem(self._inventory_label(item), item)

    def _find_client_by_id(self, client_id):
        if not client_id:
            return -1
        for index in range(self.combo_client.count()):
            data = self.combo_client.itemData(index) or {}
            if int(data.get("id") or 0) == int(client_id):
                return index
        return -1

    def _find_client_by_text(self, text):
        normalized = (text or "").strip().casefold()
        if not normalized:
            return None
        for index in range(self.combo_client.count()):
            if self.combo_client.itemText(index).strip().casefold() == normalized:
                return self.combo_client.itemData(index) or None
        return None

    def _selected_client(self):
        data = self.combo_client.currentData()
        if data:
            return data
        return self._find_client_by_text(self.combo_client.currentText())

    @staticmethod
    def _inventory_label(item):
        if not item:
            return ""
        barcode = item.get("barcode") or f"#{item.get('id')}"
        name = item.get("name") or item.get("item_name") or "Article"
        item_type = str(item.get("item_type") or "WEIGHT").upper()
        if item_type == "WEIGHT":
            stock = f"{float(item.get('remaining_weight') or item.get('weight') or 0):,.3f} g"
        else:
            stock = f"Qté {int(item.get('remaining_quantity') or item.get('quantity') or 0)}"
        price = float(item.get("selling_price") or 0)
        return f"{barcode} - {name} - {stock} - {price:,.2f} DA"

    def _find_inventory_by_id(self, inventory_id):
        if not inventory_id:
            return -1
        for index in range(self.combo_inventory.count()):
            data = self.combo_inventory.itemData(index) or {}
            if int(data.get("id") or 0) == int(inventory_id):
                return index
        return -1

    def _selected_inventory(self):
        return self.combo_inventory.currentData() or None

    def _on_inventory_changed(self):
        item = self._selected_inventory()
        if not item:
            return
        if not self.inp_object.text().strip():
            self.inp_object.setText(item.get("name") or item.get("item_name") or "")
        if self.spin_amount.value() <= 0:
            self.spin_amount.setValue(float(item.get("selling_price") or 0))
        if self.spin_weight.value() <= 0 and str(item.get("item_type") or "").upper() == "WEIGHT":
            self.spin_weight.setValue(float(item.get("remaining_weight") or item.get("weight") or 0))

    def _apply_values(self):
        client_id = self.credit.get("client_id") or self.selected_client.get("id")
        index = self._find_client_by_id(client_id)
        if index >= 0:
            self.combo_client.setCurrentIndex(index)
        client_name = (
            self.credit.get("client_name")
            or self.selected_client.get("name")
            or self.selected_client.get("client_name")
            or ""
        )
        self.inp_client_name.setText(client_name)

        raw_date = str(self.credit.get("credit_date") or "")[:10]
        if raw_date:
            parsed = QDate.fromString(raw_date, "yyyy-MM-dd")
            if parsed.isValid():
                self.date_credit.setDate(parsed)
        self.inp_object.setText(str(self.credit.get("object_description") or ""))
        inventory_index = self._find_inventory_by_id(self.credit.get("inventory_id"))
        if inventory_index < 0 and self.credit.get("inventory_id"):
            preserved_item = {
                "id": self.credit.get("inventory_id"),
                "barcode": self.credit.get("inventory_barcode"),
                "name": self.credit.get("object_description") or self.credit.get("inventory_label") or "Article du stock",
                "item_type": self.credit.get("inventory_item_type") or "WEIGHT",
                "remaining_weight": self.credit.get("weight_g") or 0,
                "remaining_quantity": 1,
                "selling_price": self.credit.get("amount_da") or 0,
            }
            self.combo_inventory.addItem(
                self.credit.get("inventory_label") or self._inventory_label(preserved_item),
                preserved_item,
            )
            inventory_index = self.combo_inventory.count() - 1
        if inventory_index >= 0:
            self.combo_inventory.setCurrentIndex(inventory_index)
        self.spin_weight.setValue(float(self.credit.get("weight_g") or 0))
        self.spin_amount.setValue(float(self.credit.get("amount_da") or 0))
        self.spin_paid.setValue(float(self.credit.get("paid_amount_da") or 0))
        self.txt_observation.setPlainText(str(self.credit.get("observation") or ""))
        self._update_remaining()

    def _update_remaining(self):
        amount = self.spin_amount.value()
        paid = self.spin_paid.value()
        weight = self.spin_weight.value()
        remaining_amount = max(0.0, amount - paid)
        price_per_gram = (amount / weight) if amount > 0 and weight > 0 else 0.0
        remaining_weight = (remaining_amount / price_per_gram) if price_per_gram > 0 else max(0.0, weight)
        self.spin_price_per_gram.setValue(price_per_gram)
        self.spin_remaining.setValue(remaining_amount)
        self.spin_remaining_weight.setValue(remaining_weight)

    def _validate_payload(self, payload):
        if not payload["client_id"] and not payload["client_name"]:
            return "Choisissez un client ou saisissez un nouveau nom."
        if payload["amount_da"] <= 0 and payload["weight_g"] <= 0:
            return "Saisissez un montant ou un poids."
        if payload.get("inventory_id") and not payload["object_description"]:
            return "L'article du stock doit avoir une description."
        if payload["paid_amount_da"] > payload["amount_da"] and payload["amount_da"] > 0:
            return "Le montant versé ne peut pas dépasser le montant du crédit."
        if payload["remaining_amount_da"] < 0:
            return "Le reste ne peut pas être négatif."
        if payload["remaining_weight_g"] < 0:
            return "Le reste poids ne peut pas être négatif."
        return ""

    def _validate_and_accept(self):
        error = self._validate_payload(self.get_payload())
        if error:
            QMessageBox.warning(self, "Crédit client", error)
            return
        self.accept()

    def get_payload(self):
        selected_client = self._selected_client() or {}
        selected_inventory = self._selected_inventory() or {}
        client_name = self.inp_client_name.text().strip() or selected_client.get("name") or ""
        remaining = max(0.0, self.spin_amount.value() - self.spin_paid.value())
        return {
            "client_id": selected_client.get("id"),
            "client_name": client_name,
            "credit_date": self.date_credit.date().toPython(),
            "object_description": self.inp_object.text().strip(),
            "inventory_id": selected_inventory.get("id"),
            "inventory_label": self._inventory_label(selected_inventory),
            "inventory_barcode": selected_inventory.get("barcode"),
            "inventory_item_type": selected_inventory.get("item_type"),
            "weight_g": self.spin_weight.value(),
            "amount_da": self.spin_amount.value(),
            "paid_amount_da": self.spin_paid.value(),
            "remaining_amount_da": remaining,
            "price_per_gram_da": self.spin_price_per_gram.value(),
            "remaining_weight_g": self.spin_remaining_weight.value(),
            "observation": self.txt_observation.toPlainText().strip(),
        }


class ClientCreditManagementDialog(QDialog):
    def __init__(self, manager, parent=None, selected_client=None):
        super().__init__(parent)
        self.manager = manager
        self.selected_client = selected_client or {}
        self.vkb = None
        self._last_keyboard_target = None
        self.setWindowTitle("Gestion Crédit client")
        self.resize(900, 620)
        self._build_ui()
        self._apply_selected_client()
        self.load_credits()
        self._fit_to_screen_top()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        self.lbl_client = QLabel("Client: -")
        self.lbl_client.setStyleSheet("font-weight: bold; font-size: 15px;")
        layout.addWidget(self.lbl_client)

        form = QFormLayout()
        self.date_credit = QDateEdit(QDate.currentDate())
        self.date_credit.setCalendarPopup(True)
        self.inp_ref = QLineEdit()
        self.inp_ref.setPlaceholderText("Référence interne, note, numéro...")
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1_000_000_000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")
        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 1_000_000)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")
        self.txt_description = QTextEdit()
        self.txt_description.setMaximumHeight(80)
        self.txt_description.setPlaceholderText("Observation / origine du crédit")
        for widget in (self.date_credit, self.inp_ref, self.spin_amount, self.spin_weight, self.txt_description):
            apply_touch_input_defaults(widget)
        self._register_keyboard_targets(
            self.inp_ref,
            self.spin_amount,
            self.spin_weight,
            self.txt_description,
        )
        form.addRow("Date:", self.date_credit)
        form.addRow("Référence:", self.inp_ref)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Poids Or:", self.spin_weight)
        form.addRow("Observation:", self.txt_description)
        layout.addLayout(form)

        actions = QHBoxLayout()
        self.btn_save = QPushButton("Enregistrer crédit")
        apply_touch_button_defaults(self.btn_save, primary=True)
        self.btn_save.clicked.connect(self.save_credit)
        self.btn_keyboard = QPushButton("Clavier")
        self.btn_keyboard.setToolTip("Clavier")
        self.btn_keyboard.setFocusPolicy(Qt.NoFocus)
        apply_touch_button_defaults(self.btn_keyboard)
        self.btn_keyboard.clicked.connect(self.show_virtual_keyboard)
        actions.addStretch()
        actions.addWidget(self.btn_keyboard)
        actions.addWidget(self.btn_save)
        layout.addLayout(actions)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["ID", "Date", "Référence", "Montant", "Reste DA", "Reste g", "État"])
        apply_touch_table_defaults(self.table)
        layout.addWidget(self.table, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _register_keyboard_targets(self, *widgets):
        for widget in widgets:
            target = _editable_keyboard_target(widget)
            if not _is_keyboard_target_usable(target):
                continue
            if self._last_keyboard_target is None:
                self._last_keyboard_target = target
            for watched in {widget, target, getattr(widget, "viewport", lambda: None)()}:
                if watched is not None:
                    watched.installEventFilter(self)

    def _remember_keyboard_target(self, widget):
        target = _editable_keyboard_target(widget)
        if not _is_keyboard_target_usable(target):
            try:
                target = _editable_keyboard_target(widget.parentWidget())
            except RuntimeError:
                target = None
        if _is_keyboard_target_usable(target):
            self._last_keyboard_target = target
            try:
                from ui.tools.virtual_keyboard import KeyboardFocusTracker

                KeyboardFocusTracker.last_input_widget = target
            except RuntimeError:
                pass

    def eventFilter(self, obj, event):
        if event.type() in {
            QEvent.FocusIn,
            QEvent.MouseButtonPress,
            QEvent.MouseButtonRelease,
            QEvent.TouchBegin,
        }:
            self._remember_keyboard_target(obj)
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_to_screen_top()

    def _fit_to_screen_top(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        screen_geom = screen.availableGeometry()
        width = min(940, max(720, screen_geom.width() - 40))
        height = min(640, max(520, screen_geom.height() - 320))
        self.resize(width, height)
        x = screen_geom.x() + (screen_geom.width() - self.width()) // 2
        self.move(x, screen_geom.y())

    def _keyboard_target(self):
        return _dialog_keyboard_target(self, self.inp_ref)

    def show_virtual_keyboard(self):
        _show_keyboard_for(self, self._keyboard_target())

    def close_virtual_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_virtual_keyboard()
        super().accept()

    def reject(self):
        self.close_virtual_keyboard()
        super().reject()

    def closeEvent(self, event):
        self.close_virtual_keyboard()
        super().closeEvent(event)

    def _apply_selected_client(self):
        name = self.selected_client.get("name") or "-"
        client_id = self.selected_client.get("id")
        self.lbl_client.setText(f"Client: {name}  #{client_id or '-'}")

    def _client_id(self):
        return self.selected_client.get("id")

    def save_credit(self):
        client_id = self._client_id()
        if not client_id:
            QMessageBox.warning(self, "Client requis", "Sélectionnez un client avant d'ajouter un crédit.")
            return
        try:
            self.manager.client_credits.create_credit(
                client_id,
                amount_da=self.spin_amount.value(),
                weight_g=self.spin_weight.value(),
                credit_date=self.date_credit.date().toPython(),
                source_ref=self.inp_ref.text(),
                description=self.txt_description.toPlainText(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Crédit client", str(exc))
            return
        self.spin_amount.setValue(0)
        self.spin_weight.setValue(0)
        self.inp_ref.clear()
        self.txt_description.clear()
        self.load_credits()
        QMessageBox.information(self, "Crédit client", "Crédit client enregistré.")

    def load_credits(self):
        credits = self.manager.client_credits.list_credits(self._client_id())
        self.table.setRowCount(0)
        for credit in credits:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                credit.get("id"),
                credit.get("sale_date"),
                credit.get("legacy_source_ref") or "",
                f"{float(credit.get('final_amount') or 0):,.2f}",
                f"{float(credit.get('remaining_amount') or 0):,.2f}",
                f"{float(credit.get('remaining_weight') or 0):.3f}",
                credit.get("payment_status") or "",
            ]
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
