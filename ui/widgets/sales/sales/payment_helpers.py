# ui/widgets/sales/payment_helpers.py

import datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTextEdit, QFrame, QStyledItemDelegate

VERSEMENT_LIBRE = "VERSEMENT_LIBRE"
VERSEMENT_PRODUIT = "VERSEMENT_PRODUIT"
CREDIT_CLIENT = "CREDIT_CLIENT"

# Permissions
PERM_VERSEMENT_VIEW = "versement_view"
PERM_VERSEMENT_ADD = "act_versement_add"
PERM_VERSEMENT_PRINT = "act_versement_print"
PERM_VERSEMENT_CREATE_FACTURE = "act_versement_create_facture"
PERM_VERSEMENT_REVERSE_PAYMENT = "act_versement_reverse_payment"
PERM_VERSEMENT_REGULARISE_FACTURE = "act_versement_regularise_facture"
PERM_VERSEMENT_WITHDRAW_FREE = "act_versement_withdraw_free"

PRODUCT_PAYMENT_TYPES = {
    "ACOMPTE_PRODUIT", "PAIEMENT_FACTURE", "VERSEMENT_PRODUIT", "CORRECTION_ADMIN",
}
CREDIT_PAYMENT_TYPES = {
    "CREDIT_CLIENT", "LEGACY_CLIENT_CREDIT", "LEGACY_CLIENT_CREDIT_PAYMENT", "LEGACY_OPENING_BALANCE",
}
CREDIT_SOURCE_TYPES = {
    "LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE",
}
VERSEMENT_PAYMENT_REVERSAL_MARKER = "REVERSAL_OF_CVP:"

class ReadOnlyTableTextDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = QTextEdit(parent)
        editor.setReadOnly(True)
        editor.setFrameShape(QFrame.NoFrame)
        editor.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        return editor

    def setEditorData(self, editor, index):
        editor.setPlainText(str(index.data(Qt.DisplayRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index):
        return

def _clean_text(value) -> str:
    return str(value or "").strip()

def _format_purity(value) -> str:
    if value in (None, ""): return ""
    try:
        numeric = float(value)
        text = f"{numeric:.0f}" if numeric.is_integer() else f"{numeric:g}"
    except (TypeError, ValueError):
        text = str(value).strip()
    if not text: return ""
    return text if "‰" in text else f"{text}‰"

def _top_level_versement_number(details: dict, fallback_id=None) -> str:
    raw = str((details or {}).get("document_number") or (details or {}).get("versement_number") or "").strip()
    if raw and not raw.isdigit(): return raw
    candidates = (
        (details or {}).get("document_sequence"),
        (details or {}).get("versement_sequence"),
        raw, fallback_id, (details or {}).get("id"),
    )
    for candidate in candidates:
        try: sequence = int(candidate or 0)
        except (TypeError, ValueError): continue
        if sequence > 0: return f"V-{sequence:06d}"
    return raw

def _product_line(item: dict) -> str:
    name = _clean_text(item.get("item_name")) or _clean_text(item.get("name")) or _clean_text(item.get("description")) or "Article"
    description = _clean_text(item.get("description"))
    barcode = _clean_text(item.get("item_barcode")) or _clean_text(item.get("barcode")) or _clean_text(item.get("code"))
    category = _clean_text(item.get("category_name")) or _clean_text(item.get("category"))
    metal = _clean_text(item.get("metal_invoice_name")) or _clean_text(item.get("metal_type_name")) or _clean_text(item.get("metal_name")) or _clean_text(item.get("metal_type"))
    purity = _format_purity(item.get("metal_purity") or item.get("inventory_metal_purity") or item.get("metal_purity_at_sale") or item.get("purity_value") or item.get("purity"))
    supplier = _clean_text(item.get("supplier_name")) or _clean_text(item.get("supplier"))
    location = _clean_text(item.get("location_name")) or _clean_text(item.get("location"))

    parts = [name]
    if barcode: parts.append(f"Code: {barcode}")
    if description and description != name: parts.append(f"Description: {description}")
    if category: parts.append(f"Catégorie: {category}")
    if metal or purity: parts.append(f"Métal/Titre: {' '.join(part for part in (metal, purity) if part)}")
    if supplier: parts.append(f"Fournisseur: {supplier}")
    if location: parts.append(f"Emplacement: {location}")
    return " | ".join(parts)

def _display_versement_number(operation_number) -> str:
    return str(operation_number or "").strip()

def _payment_document_type(payment: dict) -> str:
    return str(payment.get("document_type") or payment.get("client_document_type") or "").upper()

def _payment_type(payment: dict) -> str:
    return str(payment.get("payment_type") or "").upper()

def _is_credit_payment(payment: dict) -> bool:
    return _payment_document_type(payment) == CREDIT_CLIENT or _payment_type(payment) in CREDIT_PAYMENT_TYPES

def _is_product_versement_payment(payment: dict) -> bool:
    if not payment or _is_credit_payment(payment): return False
    try:
        if float(payment.get("amount") or 0) <= 0.001: return False
    except (TypeError, ValueError): return False
    
    document_type = _payment_document_type(payment)
    payment_type = _payment_type(payment)
    if document_type == VERSEMENT_PRODUIT or payment_type in PRODUCT_PAYMENT_TYPES: return True
    has_legacy_receipt = any(payment.get(key) for key in ("versement_operation_id", "operation_number", "receipt_number"))
    return has_legacy_receipt and document_type not in {VERSEMENT_LIBRE, CREDIT_CLIENT}

def _is_free_versement_payment(payment: dict) -> bool:
    if not payment or _is_credit_payment(payment): return False
    return _payment_document_type(payment) == VERSEMENT_LIBRE or _payment_type(payment) == VERSEMENT_LIBRE

def _parse_datetime(value):
    if hasattr(value, "date"): return value
    text = str(value or "").strip()
    if not text: return None
    for candidate in [text, text[:19], text[:16], text[:10]]:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try: return datetime.datetime.strptime(candidate, fmt)
            except ValueError: continue
    try: return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError: return None

def _safe_float(value, default=0.0) -> float:
    try: return float(value)
    except (TypeError, ValueError): return default

def _payment_rate_reference(payment: dict) -> float:
    rate = _safe_float(payment.get("metal_rate_reference") or payment.get("metal_rate_at_payment") or payment.get("current_gold_rate"))
    if rate > 0: return rate
    amount = _safe_float(payment.get("amount_base") or payment.get("amount"))
    weight = _safe_float(payment.get("paid_weight") or payment.get("weight") or payment.get("purchased_weight"))
    return round(amount / weight, 2) if amount > 0 and weight > 0 else 0.0

def _positive_int(value) -> int:
    try: numeric = int(value or 0)
    except (TypeError, ValueError): return 0
    return numeric if numeric > 0 else 0

def _first_non_empty(*values):
    for value in values:
        if value not in (None, ""): return value
    return None