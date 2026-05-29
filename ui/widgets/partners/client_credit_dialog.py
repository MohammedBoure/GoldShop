"""Dialog for managing client credit directly inside the application."""

from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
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
