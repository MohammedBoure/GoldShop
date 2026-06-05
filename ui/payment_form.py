from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QTextEdit, QVBoxLayout

from db.repositories import ClientsRepository


class PaymentForm(QDialog):
    def __init__(self, payment: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("????? ????" if payment is None else "????? ????")
        self.clients = ClientsRepository()
        self.client = QComboBox()
        for row in self.clients.combo():
            self.client.addItem(row["name"], row["client_id"])
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0.01, 999999999)
        self.amount.setDecimals(2)
        self.notes = QTextEdit()
        self.notes.setFixedHeight(90)
        if payment:
            ix = self.client.findData(payment.get("client_id"))
            if ix >= 0:
                self.client.setCurrentIndex(ix)
            if payment.get("date"):
                self.date.setDate(QDate.fromString(str(payment["date"]), "yyyy-MM-dd"))
            self.amount.setValue(float(payment.get("amount") or 0))
            self.notes.setPlainText(payment.get("notes") or "")
        form = QFormLayout()
        form.addRow("??????", self.client)
        form.addRow("???????", self.date)
        form.addRow("??????", self.amount)
        form.addRow("???????", self.notes)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def data(self) -> dict:
        return {
            "client_id": self.client.currentData(),
            "date": self.date.date().toString("yyyy-MM-dd"),
            "amount": self.amount.value(),
            "notes": self.notes.toPlainText().strip() or None,
        }
