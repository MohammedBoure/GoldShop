"""Touch helpers for supplier ledger dialogs."""

from __future__ import annotations

from decimal import Decimal

from PySide6.QtWidgets import QHBoxLayout, QMessageBox, QPushButton, QWidget

from ui.touch_design import apply_touch_button_defaults
from ui.tools.virtual_numpad import VirtualNumpad


def open_supplier_numpad(parent: QWidget, target_widget, title: str, *, allow_decimal: bool = True) -> None:
    dialog = VirtualNumpad(
        title=title,
        mode="direct",
        target_widget=target_widget,
        allow_decimal=allow_decimal,
        parent=parent.window() if isinstance(parent, QWidget) else None,
    )
    dialog.exec()


def make_supplier_numpad_button(
    parent: QWidget,
    target_widget,
    title: str,
    *,
    allow_decimal: bool = True,
) -> QPushButton:
    button = QPushButton("123")
    button.setObjectName("btn_supplier_touch_numpad")
    button.setToolTip("Pave numerique")
    button.setFixedWidth(58)
    apply_touch_button_defaults(button)
    button.clicked.connect(
        lambda _checked=False: open_supplier_numpad(
            parent,
            target_widget,
            title,
            allow_decimal=allow_decimal,
        )
    )
    return button


def wrap_supplier_numpad(
    parent: QWidget,
    target_widget,
    title: str,
    *,
    allow_decimal: bool = True,
) -> QWidget:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    row.addWidget(target_widget, 1)
    row.addWidget(
        make_supplier_numpad_button(
            parent,
            target_widget,
            title,
            allow_decimal=allow_decimal,
        )
    )
    container = QWidget()
    container.setLayout(row)
    return container


def _decimal(value) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except Exception:
        return Decimal("0")


def build_receipt_summary(dialog) -> str:
    account = dialog.combo_account.currentData() or {}
    lines = getattr(dialog, "lines", [])
    raw_total = sum((_decimal(line["values"].get("raw_weight")) for line in lines), Decimal("0"))
    accounted_total = sum(
        (_decimal(line["values"].get("accounted_weight")) for line in lines), Decimal("0")
    )
    money_total = sum((_decimal(line["values"].get("money_amount")) for line in lines), Decimal("0"))
    review_count = sum(1 for line in lines if line["values"].get("requires_review"))
    return "\n".join(
        [
            "Verifier le bon fournisseur avant enregistrement.",
            "",
            f"Compte : {account.get('account_code') or '-'} - {account.get('account_name') or ''}",
            f"Reference titre : {float(account.get('reference_purity') or 0):.2f} /1000",
            f"Lignes : {len(lines)}",
            f"Poids brut total : {raw_total:.3f} g",
            f"Poids comptable total : {accounted_total:.3f} g",
            f"Montant facon total : {money_total:.2f} DA",
            f"Lignes a revoir : {review_count}",
        ]
    )


def confirm_receipt_save(dialog) -> bool:
    if not isinstance(dialog, QWidget):
        return True
    reply = QMessageBox.question(
        dialog,
        "Confirmer le bon fournisseur",
        build_receipt_summary(dialog),
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return reply == QMessageBox.Yes


def build_settlement_summary(dialog) -> str:
    action = "Achat / augmentation dette" if dialog.btn_purchase.isChecked() else "Paiement / diminution dette"
    lines = []
    total_cash = Decimal("0")
    total_gold = Decimal("0")
    total_silver = Decimal("0")
    for item in getattr(dialog, "payment_items", []):
        source = str(item.get("source_name") or "")
        value = _decimal(item.get("value"))
        paid = _decimal(item.get("paid_value"))
        if item.get("mode") == "MONEY" or item.get("is_fixing"):
            total_cash += paid
        if source in {"OR", "OC"}:
            total_gold += value
        elif source == "ARG":
            total_silver += value
        lines.append(f"- {source or item.get('mode')}: {paid:.3f} paye / {value:.3f} equiv.")
    return "\n".join(
        [
            "Verifier la settlement fournisseur avant validation.",
            "",
            f"Fournisseur : {dialog.supplier_name}",
            f"Action : {action}",
            f"Nombre de lignes : {len(getattr(dialog, 'payment_items', []))}",
            f"Cash / fixing : {total_cash:.2f} DA",
            f"Or equiv. : {total_gold:.3f} g",
            f"Argent equiv. : {total_silver:.3f} g",
            "",
            *(lines or ["- Aucune ligne"]),
        ]
    )


def confirm_settlement(dialog) -> bool:
    if not isinstance(dialog, QWidget):
        return True
    reply = QMessageBox.question(
        dialog,
        "Confirmer la settlement fournisseur",
        build_settlement_summary(dialog),
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return reply == QMessageBox.Yes


def friendly_import_status(status: str, message: str = "", classification: str = "") -> str:
    status = (status or classification or "").strip().upper()
    message = (message or "").strip()
    explanations = {
        "NEEDS_MAPPING": "Affectation requise: choisir fournisseur, compte et type avant publication.",
        "NEEDS_REVIEW": "Revue requise: verifier poids, afacon ou montant avant publication.",
        "VALID": "Pret pour reconciliation.",
        "READY": "Pret pour reconciliation.",
        "ERROR": "Erreur: corriger la ligne avant publication.",
    }
    base = explanations.get(status, status or "Etat non defini")
    return f"{base} {message}".strip()
