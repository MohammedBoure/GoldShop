"""Touch helpers for repair and artisan service workflows."""

from __future__ import annotations

from typing import Mapping, Optional

from PySide6.QtWidgets import QHBoxLayout, QMessageBox, QPushButton, QWidget

from ui.touch_design import apply_touch_button_defaults
from ui.tools.virtual_numpad import VirtualNumpad


REPAIR_STATUS_LABELS = {
    "Received": "Reçu",
    "SentToArtisan": "Envoyé",
    "Ready": "Prêt",
    "Delivered": "Livré",
    "Cancelled": "Annulé",
}


def repair_status_label(status: str) -> str:
    return REPAIR_STATUS_LABELS.get(status or "", status or "-")


def open_repair_numpad(
    parent: QWidget,
    target_widget,
    title: str,
    *,
    allow_decimal: bool = True,
) -> None:
    dialog = VirtualNumpad(
        title=title,
        mode="direct",
        target_widget=target_widget,
        allow_decimal=allow_decimal,
        parent=parent.window() if isinstance(parent, QWidget) else None,
    )
    dialog.exec()


def make_repair_numpad_button(
    parent: QWidget,
    target_widget,
    title: str,
    *,
    allow_decimal: bool = True,
) -> QPushButton:
    button = QPushButton("123")
    button.setObjectName("btn_repair_touch_numpad")
    button.setToolTip("Pave numerique")
    button.setFixedWidth(58)
    apply_touch_button_defaults(button)
    button.clicked.connect(
        lambda _checked=False: open_repair_numpad(
            parent,
            target_widget,
            title,
            allow_decimal=allow_decimal,
        )
    )
    return button


def wrap_repair_numpad(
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
        make_repair_numpad_button(
            parent,
            target_widget,
            title,
            allow_decimal=allow_decimal,
        )
    )
    container = QWidget()
    container.setLayout(row)
    return container


def money(value) -> str:
    try:
        return f"{float(value or 0):,.2f} DA"
    except (TypeError, ValueError):
        return "0.00 DA"


def weight(value) -> str:
    try:
        return f"{float(value or 0):.2f} g"
    except (TypeError, ValueError):
        return "0.00 g"


def build_repair_creation_summary(data: Mapping[str, object]) -> str:
    return "\n".join(
        [
            "Verifier la fiche de reparation avant creation.",
            "",
            f"Client : {data.get('client_name') or '-'}",
            f"Telephone : {data.get('client_phone') or '-'}",
            f"Article : {data.get('item_description') or '-'}",
            f"Type : {data.get('task_type') or '-'}",
            f"Details : {data.get('task_description') or '-'}",
            f"Poids recu : {weight(data.get('weight_in'))}",
            f"Prix client prevu : {money(data.get('client_price'))}",
            f"Date prevue : {data.get('expected_delivery') or '-'}",
            f"Artisan initial : {data.get('artisan_name') or '-'}",
        ]
    )


def build_status_transition_summary(
    repair: Mapping[str, object],
    *,
    target_status: str,
    action_label: str,
    artisan_name: Optional[str] = None,
) -> str:
    return "\n".join(
        [
            "Verifier la reparation selectionnee avant de changer son statut.",
            "",
            f"Reparation : #{repair.get('id')}",
            f"Client : {repair.get('client_name') or '-'}",
            f"Article : {repair.get('item_description') or '-'}",
            f"Statut actuel : {repair_status_label(str(repair.get('status') or ''))}",
            f"Nouveau statut : {repair_status_label(target_status)}",
            f"Action : {action_label}",
            f"Artisan : {artisan_name or repair.get('artisan_name') or '-'}",
        ]
    )


def build_artisan_receipt_summary(repair: Mapping[str, object], payload: Mapping[str, object]) -> str:
    diff = payload.get("metal_diff", 0)
    metal_mode = "converti en especes" if payload.get("is_cash_convert") else "conserve en metal"
    return "\n".join(
        [
            "Verifier le retour artisan avant validation.",
            "",
            f"Reparation : #{repair.get('id')}",
            f"Client : {repair.get('client_name') or '-'}",
            f"Artisan : {repair.get('artisan_name') or '-'}",
            f"Poids entree : {weight(repair.get('weight_in'))}",
            f"Poids sortie : {weight(payload.get('weight_out'))}",
            f"Ecart metal : {weight(diff)} ({metal_mode})",
            f"Main d'oeuvre : {money(payload.get('labor_cost'))}",
            f"Total immediat / dette : {money(payload.get('total_money_due'))}",
            f"Paiement immediat : {'Oui' if payload.get('pay_now') else 'Non'}",
        ]
    )


def build_delivery_summary(
    repair: Mapping[str, object],
    payload: Mapping[str, object],
    *,
    currency_code: str = "",
    location_name: str = "",
) -> str:
    expected = float(repair.get("client_price") or 0)
    paid = float(payload.get("amount") or 0) if payload.get("pay_now") else 0.0
    remaining = expected - paid
    unit = "g" if currency_code in {"OR", "ARG"} else "DA"
    paid_text = f"{paid:,.3f} {unit}" if unit == "g" else f"{paid:,.2f} DA"
    return "\n".join(
        [
            "Verifier la livraison client avant validation.",
            "",
            f"Reparation : #{repair.get('id')}",
            f"Client : {repair.get('client_name') or '-'}",
            f"Article : {repair.get('item_description') or '-'}",
            f"Montant attendu : {money(expected)}",
            f"Montant encaisse : {paid_text}",
            f"Reste indicatif : {remaining:,.2f} DA",
            f"Caisse : {location_name or '-'}",
        ]
    )


def confirm_repair_summary(parent: QWidget, title: str, summary: str) -> bool:
    reply = QMessageBox.question(
        parent,
        title,
        summary,
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return reply == QMessageBox.Yes
