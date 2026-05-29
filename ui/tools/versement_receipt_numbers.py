from __future__ import annotations

from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox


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

    text, ok = QInputDialog.getText(
        parent,
        "Numero du versement",
        "Numero a afficher a cote du VRS (facultatif).\nLaissez vide pour ne rien afficher :",
        QLineEdit.Normal,
        current_number,
    )
    if not ok:
        return False

    manual_number = str(text or "").replace("\r", " ").replace("\n", " ").strip()[:80].strip()
    client_payments = getattr(manager, "client_payments", None)
    if not client_payments or not hasattr(client_payments, "update_versement_manual_receipt_number"):
        QMessageBox.warning(parent, "Versement", "Impossible de sauvegarder le numero du versement.")
        return False
    if not client_payments.update_versement_manual_receipt_number(operation_id, manual_number):
        QMessageBox.warning(parent, "Versement", "Le numero du versement n'a pas pu etre sauvegarde.")
        return False

    apply_manual_receipt_number_to_data(data, operation_id, manual_number)
    return True
