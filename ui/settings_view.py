from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QFormLayout, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget, QComboBox

from config import load_settings, save_settings
from services.auth import set_password
from services.backup import create_backup, restore_backup
from services.printing import available_printers
from ui.widgets import make_title


class SettingsView(QWidget):
    def __init__(self, on_theme_changed=None):
        super().__init__()
        self.on_theme_changed = on_theme_changed
        self.settings = load_settings()
        self.company = QLineEdit(self.settings.get("companyName", ""))
        self.address = QLineEdit(self.settings.get("companyAddress", ""))
        self.phone = QLineEdit(self.settings.get("companyPhone", ""))
        self.printer = QComboBox()
        printers = available_printers() or [self.settings.get("printerName", "XP-80C")]
        self.printer.addItems(printers)
        ix = self.printer.findText(self.settings.get("printerName", ""))
        if ix >= 0:
            self.printer.setCurrentIndex(ix)
        self.theme = QComboBox()
        self.theme.addItem("????", "light")
        self.theme.addItem("????", "dark")
        ix = self.theme.findData(self.settings.get("theme", "light"))
        self.theme.setCurrentIndex(max(ix, 0))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        save = QPushButton("??? ?????????")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self.save)
        backup = QPushButton("??? ???????")
        restore = QPushButton("???????")
        backup.clicked.connect(self.backup)
        restore.clicked.connect(self.restore)
        form = QFormLayout()
        form.addRow("??? ???????", self.company)
        form.addRow("???????", self.address)
        form.addRow("??????", self.phone)
        form.addRow("???????", self.printer)
        form.addRow("?????", self.theme)
        form.addRow("???? ???? ????????? ???????", self.password)
        layout = QVBoxLayout(self)
        layout.addWidget(make_title("?????????"))
        layout.addLayout(form)
        layout.addWidget(save)
        layout.addWidget(backup)
        layout.addWidget(restore)
        layout.addStretch(1)

    def save(self):
        self.settings.update({
            "companyName": self.company.text().strip(),
            "companyAddress": self.address.text().strip(),
            "companyPhone": self.phone.text().strip(),
            "printerName": self.printer.currentText(),
            "theme": self.theme.currentData(),
        })
        save_settings(self.settings)
        if self.password.text():
            set_password(self.password.text())
        if self.on_theme_changed:
            self.on_theme_changed(self.theme.currentData())
        QMessageBox.information(self, "??", "?? ??? ?????????")

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "??? ????", "backup.json", "JSON (*.json)")
        if path:
            create_backup(path)
            QMessageBox.information(self, "??", "?? ????? ?????? ??????????")

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "??????? ????", "", "JSON (*.json)")
        if path and QMessageBox.question(self, "?????", "???? ??????? ???????? ???????. ?? ??????") == QMessageBox.Yes:
            restore_backup(path)
            QMessageBox.information(self, "??", "?? ??????? ????????")
