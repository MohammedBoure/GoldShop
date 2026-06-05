from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QTextEdit, QVBoxLayout


class ClientForm(QDialog):
    def __init__(self, client: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("????? ????" if client is None else "????? ????")
        self.name = QLineEdit(client.get("name", "") if client else "")
        self.phone = QLineEdit(client.get("phone", "") if client else "")
        self.address = QLineEdit(client.get("address", "") if client else "")
        self.regular = QCheckBox("???? ?????")
        self.regular.setChecked(bool(client.get("is_regular", False)) if client else False)
        self.notes = QTextEdit(client.get("notes", "") if client else "")
        self.notes.setFixedHeight(90)
        form = QFormLayout()
        form.addRow("??? ??????", self.name)
        form.addRow("??????", self.phone)
        form.addRow("???????", self.address)
        form.addRow("", self.regular)
        form.addRow("???????", self.notes)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def data(self) -> dict:
        return {
            "name": self.name.text().strip(),
            "phone": self.phone.text().strip() or None,
            "address": self.address.text().strip() or None,
            "is_regular": self.regular.isChecked(),
            "notes": self.notes.toPlainText().strip() or None,
        }
