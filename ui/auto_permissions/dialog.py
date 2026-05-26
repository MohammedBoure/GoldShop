"""Inspector dialog used by automatic permission discovery."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ui.auto_permissions.support import _format_technical_key_details
from ui.dialog_theme import apply_dialog_theme


class TechnicalKeyDialog(QDialog):
    """Small copy-friendly inspector for discovered UI technical keys."""

    def __init__(self, parent=None):
        super().__init__(parent)
        apply_dialog_theme(self, parent, "technicalKeyDialog")
        self._current_context = {}
        self.setWindowTitle("Cle technique")
        self.setMinimumWidth(620)
        self.setWindowModality(Qt.NonModal)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Cle technique de l'element")
        title.setStyleSheet("font-size: 15px; font-weight: 700; color: #1f2933;")
        layout.addWidget(title)

        self.txt_key = QPlainTextEdit()
        self.txt_key.setReadOnly(True)
        self.txt_key.setFixedHeight(64)
        self.txt_key.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.txt_key.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 12px; "
            "border: 1px solid #cfd8df; border-radius: 4px; padding: 6px;"
        )
        layout.addWidget(self.txt_key)

        self.txt_details = QPlainTextEdit()
        self.txt_details.setReadOnly(True)
        self.txt_details.setMinimumHeight(150)
        self.txt_details.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.txt_details.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 12px; "
            "border: 1px solid #d9e1e8; border-radius: 4px; padding: 6px;"
        )
        layout.addWidget(self.txt_details)

        buttons = QHBoxLayout()
        buttons.addStretch()
        btn_copy_key = QPushButton("Copier la cle")
        btn_copy_key.clicked.connect(self.copy_key)
        btn_copy_details = QPushButton("Copier details")
        btn_copy_details.clicked.connect(self.copy_details)
        btn_close = QPushButton("Fermer")
        btn_close.clicked.connect(self.close)
        buttons.addWidget(btn_copy_key)
        buttons.addWidget(btn_copy_details)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)

    def set_context(self, context):
        self._current_context = dict(context or {})
        self.txt_key.setPlainText(str(self._current_context.get("key") or ""))
        self.txt_details.setPlainText(_format_technical_key_details(self._current_context))
        self.txt_key.selectAll()
        self.txt_key.setFocus(Qt.OtherFocusReason)

    def current_key(self):
        return str(self._current_context.get("key") or "")

    def copy_key(self):
        QApplication.clipboard().setText(self.current_key())

    def copy_details(self):
        QApplication.clipboard().setText(self.txt_details.toPlainText())
