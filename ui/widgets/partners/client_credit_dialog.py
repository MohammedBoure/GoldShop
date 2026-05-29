"""Dialog for managing client credit directly inside the application."""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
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
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults, apply_touch_table_defaults


class ClientCreditEditorDialog(QDialog):
    """Editor used by the partners tab to create or update client credits."""

    def __init__(self, manager, parent=None, *, credit=None, selected_client=None):
        super().__init__(parent)
        self.manager = manager
        self.credit = credit or {}
        self.selected_client = selected_client or {}
        self.setWindowTitle("Crédit client")
        self.resize(560, 520)
        self._build_ui()
        self._load_clients()
        self._apply_values()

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

        self.spin_remaining = QDoubleSpinBox()
        self.spin_remaining.setRange(0, 1_000_000_000)
        self.spin_remaining.setDecimals(2)
        self.spin_remaining.setSuffix(" DA")
        self.spin_remaining.setEnabled(False)

        self.txt_observation = QTextEdit()
        self.txt_observation.setMaximumHeight(80)

        for widget in (
            self.combo_client,
            self.inp_client_name,
            self.date_credit,
            self.inp_object,
            self.spin_weight,
            self.spin_amount,
            self.spin_paid,
            self.spin_remaining,
            self.txt_observation,
        ):
            apply_touch_input_defaults(widget)

        self.spin_amount.valueChanged.connect(self._update_remaining)
        self.spin_paid.valueChanged.connect(self._update_remaining)

        form.addRow("Client existant:", self.combo_client)
        form.addRow("Ou nouveau client:", self.inp_client_name)
        form.addRow("Date:", self.date_credit)
        form.addRow("Objet:", self.inp_object)
        form.addRow("Poids:", self.spin_weight)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Déjà versé:", self.spin_paid)
        form.addRow("Reste:", self.spin_remaining)
        form.addRow("Observation:", self.txt_observation)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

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
        self.spin_weight.setValue(float(self.credit.get("weight_g") or 0))
        self.spin_amount.setValue(float(self.credit.get("amount_da") or 0))
        self.spin_paid.setValue(float(self.credit.get("paid_amount_da") or 0))
        self.txt_observation.setPlainText(str(self.credit.get("observation") or ""))
        self._update_remaining()

    def _update_remaining(self):
        self.spin_remaining.setValue(max(0.0, self.spin_amount.value() - self.spin_paid.value()))

    def _validate_payload(self, payload):
        if not payload["client_id"] and not payload["client_name"]:
            return "Choisissez un client ou saisissez un nouveau nom."
        if payload["amount_da"] <= 0 and payload["weight_g"] <= 0:
            return "Saisissez un montant ou un poids."
        if payload["paid_amount_da"] > payload["amount_da"] and payload["amount_da"] > 0:
            return "Le montant versé ne peut pas dépasser le montant du crédit."
        if payload["remaining_amount_da"] < 0:
            return "Le reste ne peut pas être négatif."
        return ""

    def _validate_and_accept(self):
        error = self._validate_payload(self.get_payload())
        if error:
            QMessageBox.warning(self, "Crédit client", error)
            return
        self.accept()

    def get_payload(self):
        selected_client = self._selected_client() or {}
        client_name = self.inp_client_name.text().strip() or selected_client.get("name") or ""
        remaining = max(0.0, self.spin_amount.value() - self.spin_paid.value())
        return {
            "client_id": selected_client.get("id"),
            "client_name": client_name,
            "credit_date": self.date_credit.date().toPython(),
            "object_description": self.inp_object.text().strip(),
            "weight_g": self.spin_weight.value(),
            "amount_da": self.spin_amount.value(),
            "paid_amount_da": self.spin_paid.value(),
            "remaining_amount_da": remaining,
            "observation": self.txt_observation.toPlainText().strip(),
        }


class ClientCreditManagementDialog(QDialog):
    def __init__(self, manager, parent=None, selected_client=None):
        super().__init__(parent)
        self.manager = manager
        self.selected_client = selected_client or {}
        self.setWindowTitle("Gestion Credit Client")
        self.resize(900, 620)
        self._build_ui()
        self._apply_selected_client()
        self.load_credits()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        self.lbl_client = QLabel("Client: -")
        self.lbl_client.setStyleSheet("font-weight: bold; font-size: 15px;")
        layout.addWidget(self.lbl_client)

        form = QFormLayout()
        self.date_credit = QDateEdit(QDate.currentDate())
        self.date_credit.setCalendarPopup(True)
        self.inp_ref = QLineEdit()
        self.inp_ref.setPlaceholderText("Reference interne, ancienne note, numero...")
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
        self.txt_description.setPlaceholderText("Observation / origine du credit")
        for widget in (self.date_credit, self.inp_ref, self.spin_amount, self.spin_weight, self.txt_description):
            apply_touch_input_defaults(widget)
        form.addRow("Date:", self.date_credit)
        form.addRow("Reference:", self.inp_ref)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Poids Or:", self.spin_weight)
        form.addRow("Observation:", self.txt_description)
        layout.addLayout(form)

        actions = QHBoxLayout()
        self.btn_save = QPushButton("Enregistrer credit")
        apply_touch_button_defaults(self.btn_save, primary=True)
        self.btn_save.clicked.connect(self.save_credit)
        actions.addStretch()
        actions.addWidget(self.btn_save)
        layout.addLayout(actions)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["ID", "Date", "Reference", "Montant", "Reste DA", "Reste g", "Etat"])
        apply_touch_table_defaults(self.table)
        layout.addWidget(self.table, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _apply_selected_client(self):
        name = self.selected_client.get("name") or "-"
        client_id = self.selected_client.get("id")
        self.lbl_client.setText(f"Client: {name}  #{client_id or '-'}")

    def _client_id(self):
        return self.selected_client.get("id")

    def save_credit(self):
        client_id = self._client_id()
        if not client_id:
            QMessageBox.warning(self, "Client requis", "Selectionnez un client avant d'ajouter un credit.")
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
            QMessageBox.critical(self, "Credit Client", str(exc))
            return
        self.spin_amount.setValue(0)
        self.spin_weight.setValue(0)
        self.inp_ref.clear()
        self.txt_description.clear()
        self.load_credits()
        QMessageBox.information(self, "Credit Client", "Credit client enregistre.")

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
