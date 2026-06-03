"""Touch helpers for finance dialogs and cash-safe operations."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QMessageBox, QPushButton, QWidget

from ui.touch_design import apply_touch_button_defaults
from ui.tools.virtual_numpad import VirtualNumpad


def open_finance_numpad(parent: QWidget, target_widget, title: str, *, allow_decimal: bool = True) -> None:
    pad = VirtualNumpad(
        title=title,
        mode="direct",
        target_widget=target_widget,
        allow_decimal=allow_decimal,
        parent=parent.window() if isinstance(parent, QWidget) else None,
    )
    pad.exec()


def make_finance_numpad_button(parent: QWidget, target_widget, title: str, *, allow_decimal: bool = True) -> QPushButton:
    button = QPushButton("123")
    button.setObjectName("btn_finance_touch_numpad")
    button.setToolTip("Pavé numérique")
    button.setFixedWidth(58)
    apply_touch_button_defaults(button)
    button.clicked.connect(
        lambda _checked=False: open_finance_numpad(
            parent,
            target_widget,
            title,
            allow_decimal=allow_decimal,
        )
    )
    return button


def wrap_finance_numpad(parent: QWidget, target_widget, title: str, *, allow_decimal: bool = True) -> QWidget:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    row.addWidget(target_widget, 1)
    row.addWidget(make_finance_numpad_button(parent, target_widget, title, allow_decimal=allow_decimal))
    container = QWidget()
    container.setLayout(row)
    return container


def build_expense_summary(dialog) -> str:
    amount = float(dialog.spin_amount.value() or 0)
    unit = "g" if getattr(dialog, "is_metal", False) else "DA"
    source = dialog.combo_location.currentText() if hasattr(dialog, "combo_location") else "-"
    currency = dialog.combo_currency.currentText() if hasattr(dialog, "combo_currency") else "-"
    category = dialog.combo_category.currentText() if hasattr(dialog, "combo_category") else "-"
    beneficiary = dialog.inp_beneficiary.text().strip() if hasattr(dialog, "inp_beneficiary") else ""
    reason = dialog.txt_desc.toPlainText().strip() if hasattr(dialog, "txt_desc") else ""
    amount_line = f"Montant / poids : {amount:,.3f} {unit}" if unit == "g" else f"Montant / poids : {amount:,.2f} DA"
    return "\n".join(
        [
            "Verifier la sortie de caisse/coffre avant enregistrement.",
            "",
            f"Source : {source or '-'}",
            "Destination : Depense",
            f"Devise / metal : {currency or '-'}",
            amount_line,
            f"Categorie : {category or '-'}",
            f"Beneficiaire : {beneficiary or '-'}",
            f"Raison : {reason or '-'}",
            f"Deduction immediate : {'Oui' if dialog.chk_deduct_cash.isChecked() else 'Non'}",
        ]
    )


def build_transfer_summary(dialog) -> str:
    lines = []
    for item in getattr(dialog, "transfers_queue", []):
        unit = item.get("currency_code") or ""
        amount = float(item.get("amount") or 0)
        metal_ids = item.get("metal_ids") or []
        unit_code = str(unit).split("-")[0].strip()
        if metal_ids:
            movement = f" (pieces: {len(metal_ids)})"
        elif unit_code in {"OR", "ARG", "OC"}:
            movement = " (direct)"
        else:
            movement = ""
        lines.append(f"- {amount:,.3f} {unit}{movement}")
    return "\n".join(
        [
            "Verifier le transfert avant execution.",
            "",
            f"Source : {dialog.combo_from.currentText()}",
            f"Destination : {dialog.combo_to.currentText()}",
            "Montants / poids :",
            *(lines or ["- Aucun montant"]),
            f"Raison : {dialog.inp_note.text().strip() or '-'}",
        ]
    )


def build_cashbox_transaction_summary(dialog) -> str:
    direction = "Entree caisse/coffre" if getattr(dialog, "t_type", "IN") == "IN" else "Sortie caisse/coffre"
    source = dialog.combo_loc.currentText() if hasattr(dialog, "combo_loc") else "-"
    currency = dialog.combo_currency.currentText() if hasattr(dialog, "combo_currency") else "-"
    reason = dialog.txt_desc.toPlainText().strip() if hasattr(dialog, "txt_desc") else ""
    client = getattr(dialog, "selected_client_id", None)
    if getattr(dialog, "t_type", "IN") == "OUT" and getattr(dialog, "is_metal", False) and dialog.chk_assayed.isChecked():
        amount = float(getattr(dialog, "selected_metal_weight", 0.0) or 0.0)
    else:
        amount = float(dialog.spin_amount.value() or 0)
    unit = "g" if getattr(dialog, "is_metal", False) else "DA"
    amount_line = f"Montant / poids : {amount:,.3f} {unit}" if unit == "g" else f"Montant / poids : {amount:,.2f} {unit}"
    destination = "Caisse / coffre" if getattr(dialog, "t_type", "IN") == "IN" else "Sortie externe"
    return "\n".join(
        [
            "Verifier le mouvement de caisse/coffre avant validation.",
            "",
            f"Operation : {direction}",
            f"Source : {source or '-'}",
            f"Destination : {destination}",
            f"Devise / metal : {currency or '-'}",
            amount_line,
            f"Client lie : {client or '-'}",
            f"Raison : {reason or '-'}",
        ]
    )


def build_close_session_summary(dialog) -> str:
    lines = []
    for row in range(dialog.table.rowCount()):
        code = dialog.table.item(row, 0).text()
        spin = dialog.table.cellWidget(row, 2)
        expected = float(spin.property("expected") or 0)
        counted = float(spin.value() or 0)
        diff = counted - expected
        lines.append(f"- {code}: theorique {expected:,.2f} / compte {counted:,.2f} / ecart {diff:+,.2f}")
    return "\n".join(
        [
            "Verifier les montants comptes avant cloture.",
            "",
            *lines,
            "",
            f"Note : {dialog.txt_notes.text().strip() or '-'}",
        ]
    )


def confirm_finance_summary(parent: QWidget, title: str, summary: str) -> bool:
    reply = QMessageBox.question(
        parent,
        title,
        summary,
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return reply == QMessageBox.Yes
