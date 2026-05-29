from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.virtual_numpad import VirtualNumpad


class ManualReceiptNumberDialog(QDialog):
    def __init__(self, current_number: str = "", parent=None):
        super().__init__(parent)
        self._keyboard = None
        self.setWindowTitle("Numero du versement")
        self.setMinimumWidth(520)
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self._build_ui(str(current_number or ""))

    def _build_ui(self, current_number: str) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        label = QLabel("Numero a afficher a cote du VRS (facultatif).")
        label.setWordWrap(True)
        layout.addWidget(label)

        self.input_number = QLineEdit()
        self.input_number.setText(current_number)
        self.input_number.setPlaceholderText("Laissez vide pour ne rien afficher")
        self.input_number.setMinimumHeight(44)
        layout.addWidget(self.input_number)

        tools = QHBoxLayout()
        self.btn_numpad = QPushButton("Pave numerique")
        self.btn_keyboard = QPushButton("Clavier")
        self.btn_numpad.setMinimumHeight(42)
        self.btn_keyboard.setMinimumHeight(42)
        self.btn_numpad.clicked.connect(self._open_numpad)
        self.btn_keyboard.clicked.connect(self._open_keyboard)
        tools.addWidget(self.btn_numpad)
        tools.addWidget(self.btn_keyboard)
        layout.addLayout(tools)

        actions = QHBoxLayout()
        actions.addStretch()
        btn_cancel = QPushButton("Annuler")
        btn_ok = QPushButton("Valider")
        btn_cancel.setMinimumHeight(42)
        btn_ok.setMinimumHeight(42)
        btn_cancel.clicked.connect(self.reject)
        btn_ok.clicked.connect(self.accept)
        actions.addWidget(btn_cancel)
        actions.addWidget(btn_ok)
        layout.addLayout(actions)

    def _open_numpad(self) -> None:
        pad = VirtualNumpad(
            "Numero du versement",
            allow_decimal=False,
            allow_leading_zero=True,
            initial_value=self.input_number.text(),
            parent=self,
        )
        if pad.exec() == QDialog.Accepted:
            self.input_number.setText(str(pad.get_value() or "").strip())
            self.input_number.setFocus()

    def _open_keyboard(self) -> None:
        self.input_number.setFocus()
        self._keyboard = VirtualKeyboardDialog(self)
        self._keyboard.show()
        self._keyboard.raise_()

    def manual_number(self) -> str:
        return str(self.input_number.text() or "").replace("\r", " ").replace("\n", " ").strip()[:80].strip()


def versement_rows_for_receipt(data: dict):
    return data.get("versements") or data.get("payments_history") or []


def primary_versement_operation_context(data: dict):
    operation_id = data.get("versement_operation_id")
    manual_number = str(data.get("manual_receipt_number") or "").strip()
    for payment in versement_rows_for_receipt(data):
        if not operation_id:
            operation_id = payment.get("versement_operation_id")
        if not manual_number:
            manual_number = str(payment.get("manual_receipt_number") or "").strip()
        if operation_id and manual_number:
            break
    try:
        operation_id = int(operation_id or 0)
    except (TypeError, ValueError):
        operation_id = 0
    return operation_id, manual_number


def apply_manual_receipt_number_to_data(data: dict, operation_id: int, manual_number: str) -> None:
    data["manual_receipt_number"] = manual_number
    for payment in versement_rows_for_receipt(data):
        try:
            payment_operation_id = int(payment.get("versement_operation_id") or 0)
        except (TypeError, ValueError):
            payment_operation_id = 0
        if payment_operation_id == operation_id:
            payment["manual_receipt_number"] = manual_number


def prompt_manual_receipt_number_for_pdf(parent, manager, data: dict) -> bool:
    operation_id, current_number = primary_versement_operation_context(data)
    if not operation_id:
        return True

    dialog = ManualReceiptNumberDialog(current_number, parent)
    if dialog.exec() != QDialog.Accepted:
        return False

    manual_number = dialog.manual_number()
    client_payments = getattr(manager, "client_payments", None)
    if not client_payments or not hasattr(client_payments, "update_versement_manual_receipt_number"):
        QMessageBox.warning(parent, "Versement", "Impossible de sauvegarder le numero du versement.")
        return False
    if not client_payments.update_versement_manual_receipt_number(operation_id, manual_number):
        QMessageBox.warning(parent, "Versement", "Le numero du versement n'a pas pu etre sauvegarde.")
        return False

    apply_manual_receipt_number_to_data(data, operation_id, manual_number)
    return True
