from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QMessageBox, QTextEdit, QVBoxLayout


class ClientForm(QDialog):
    def __init__(self, client: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("إضافة عميل" if client is None else "تعديل عميل")
        self.setLayoutDirection(Qt.RightToLeft)
        self.name = QLineEdit(client.get("name", "") if client else "")
        self.name.setPlaceholderText("اسم العميل")
        self.phone = QLineEdit(client.get("phone", "") if client else "")
        self.phone.setPlaceholderText("رقم الهاتف")
        self.address = QLineEdit(client.get("address", "") if client else "")
        self.address.setPlaceholderText("العنوان")
        self.regular = QCheckBox("عميل منتظم")
        self.regular.setChecked(bool(client.get("is_regular", False)) if client else False)
        self.notes = QTextEdit(client.get("notes", "") if client else "")
        self.notes.setPlaceholderText("ملاحظات")
        self.notes.setFixedHeight(90)
        form = QFormLayout()
        form.addRow("اسم العميل", self.name)
        form.addRow("الهاتف", self.phone)
        form.addRow("العنوان", self.address)
        form.addRow("", self.regular)
        form.addRow("ملاحظات", self.notes)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.resize(430, 280)

    def accept(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(self, "تنبيه", "يجب إدخال اسم العميل")
            return
        super().accept()

    def data(self) -> dict:
        return {
            "name": self.name.text().strip(),
            "phone": self.phone.text().strip() or None,
            "address": self.address.text().strip() or None,
            "is_regular": self.regular.isChecked(),
            "notes": self.notes.toPlainText().strip() or None,
        }
