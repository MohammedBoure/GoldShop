"""Helpers for stable versement operation numbers."""

from __future__ import annotations

import logging
from typing import Optional, Tuple

LOGGER = logging.getLogger("JEWELLERY_SYS")

VERSEMENT_OPERATION_PREFIX = "VRS"
FACTURE_DOCUMENT_PREFIX = "F"
VERSEMENT_DOCUMENT_PREFIX = "V"
VERSEMENT_LIBRE = "VERSEMENT_LIBRE"
VERSEMENT_PRODUIT = "VERSEMENT_PRODUIT"
VERSEMENT_POIDS = "VERSEMENT_POIDS"
VERSEMENT_DOCUMENT = "VERSEMENT"
PAIEMENT_VERSEMENT = "PAIEMENT_VERSEMENT"
FACTURE_VENTE = "FACTURE_VENTE"
CREDIT_CLIENT = "CREDIT_CLIENT"
CREDIT_CLIENT_RECEIPT_PREFIX = "CC"
VERSEMENT_RECEIPT_TYPES = frozenset({VERSEMENT_LIBRE, VERSEMENT_PRODUIT})
VERSEMENT_DOCUMENT_TYPES = frozenset({
    VERSEMENT_DOCUMENT,
    VERSEMENT_LIBRE,
    VERSEMENT_PRODUIT,
    VERSEMENT_POIDS,
})
INTERNAL_VERSEMENT_PAYMENT_TYPES = frozenset({
    PAIEMENT_VERSEMENT,
    "PAYMENT_VERSEMENT",
    "VERSEMENT_PAYMENT",
})
FACTURE_DOCUMENT_TYPES = frozenset({
    FACTURE_VENTE,
    "FACTURE",
    "FACTURE_PAYEE",
    "INVOICE",
    "SALE",
    "VENTE",
})
CREDIT_DOCUMENT_TYPES = frozenset({
    CREDIT_CLIENT,
    "LEGACY_CLIENT_CREDIT",
    "LEGACY_OPENING_BALANCE",
    "LEGACY_CLIENT_CREDIT_PAYMENT",
})
VERSEMENT_RECEIPT_PREFIXES = {
    VERSEMENT_LIBRE: "VL",
    VERSEMENT_PRODUIT: "VP",
}
CLIENT_PAYMENT_RECEIPT_PREFIXES = {
    **VERSEMENT_RECEIPT_PREFIXES,
    CREDIT_CLIENT: CREDIT_CLIENT_RECEIPT_PREFIX,
}
PRODUCT_PAYMENT_TYPES = frozenset({"ACOMPTE_PRODUIT", "PAIEMENT_FACTURE", "CORRECTION_ADMIN"})
CREDIT_PAYMENT_TYPES = frozenset({
    CREDIT_CLIENT,
    "LEGACY_CLIENT_CREDIT",
    "LEGACY_OPENING_BALANCE",
    "LEGACY_CLIENT_CREDIT_PAYMENT",
})
FACTURE_PAYMENT_TYPES = frozenset({
    FACTURE_VENTE,
    "FACTURE",
    "INVOICE",
    "SALE",
    "VENTE",
    "PAIEMENT_VENTE",
    "PAIEMENT_COMPLET",
    "FULL_PAYMENT",
})


def _document_type_code(document_type: str = "") -> str:
    dtype = str(document_type or "").strip().upper()
    if dtype in FACTURE_DOCUMENT_TYPES:
        return "FACTURE"
    if dtype in VERSEMENT_DOCUMENT_TYPES:
        return VERSEMENT_DOCUMENT
    if dtype in INTERNAL_VERSEMENT_PAYMENT_TYPES:
        return PAIEMENT_VERSEMENT
    if dtype in CREDIT_DOCUMENT_TYPES:
        return CREDIT_CLIENT
    return dtype


def _format_prefixed_number(prefix: str, sequence, existing_number: str = "") -> str:
    text = str(existing_number or "").strip()
    if text:
        return text
    try:
        seq = int(sequence or 0)
    except (TypeError, ValueError):
        return ""
    if seq <= 0:
        return ""
    return f"{prefix}-{seq:06d}"


def format_facture_number(sequence=None, facture_number: str = "") -> str:
    return _format_prefixed_number(FACTURE_DOCUMENT_PREFIX, sequence, facture_number)


def format_versement_document_number(sequence=None, versement_number: str = "") -> str:
    return _format_prefixed_number(VERSEMENT_DOCUMENT_PREFIX, sequence, versement_number)


def normalize_document_number(
    document_type: str,
    sequence=None,
    document_number: str = "",
    fallback_id=None,
) -> str:
    """Return the display number for top-level documents without cross-contaminating sequences."""
    dtype = _document_type_code(document_type)
    if dtype == "FACTURE":
        return format_facture_number(sequence, document_number)
    if dtype == VERSEMENT_DOCUMENT:
        return format_versement_document_number(sequence, document_number)
    if dtype == CREDIT_CLIENT:
        return format_credit_client_receipt_number(sequence, document_number, fallback_id)
    # Internal payments deliberately do not receive a top-level document number.
    if dtype == PAIEMENT_VERSEMENT:
        return str(document_number or "").strip()
    return str(document_number or "").strip()


def format_versement_operation_number(operation_id, operation_number: str = "") -> str:
    """Return the user-facing operation number for a versement group."""
    text = str(operation_number or "").strip()
    if text:
        return text
    try:
        return f"{VERSEMENT_OPERATION_PREFIX}-{int(operation_id):06d}"
    except (TypeError, ValueError):
        return ""


def classify_sale_document_type(source_type: str = "") -> str:
    source = str(source_type or "").upper()
    if source in {"LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE"}:
        return CREDIT_CLIENT
    return FACTURE_VENTE


def classify_payment_document_type(
    payment_type: str = VERSEMENT_LIBRE,
    sale_id: Optional[int] = None,
    sale_source_type: str = "",
) -> str:
    """Return the stable accounting document type for a client payment row."""
    source = str(sale_source_type or "").upper()
    if source in {"LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE"}:
        return CREDIT_CLIENT

    ptype = str(payment_type or "").upper()
    if ptype in CREDIT_PAYMENT_TYPES:
        return CREDIT_CLIENT
    if ptype in FACTURE_PAYMENT_TYPES:
        return FACTURE_VENTE
    if ptype == VERSEMENT_LIBRE and not sale_id:
        return VERSEMENT_LIBRE
    if ptype == VERSEMENT_PRODUIT or ptype in PRODUCT_PAYMENT_TYPES:
        return VERSEMENT_PRODUIT
    if sale_id and ptype in {"", VERSEMENT_LIBRE}:
        return VERSEMENT_PRODUIT
    return ptype or VERSEMENT_LIBRE


def is_versement_document_type(document_type: str) -> bool:
    return _document_type_code(document_type) == VERSEMENT_DOCUMENT


def is_credit_document_type(document_type: str) -> bool:
    return _document_type_code(document_type) == CREDIT_CLIENT


def is_facture_document_type(document_type: str) -> bool:
    return _document_type_code(document_type) == "FACTURE"


def format_client_payment_receipt_number(
    document_type: str,
    receipt_sequence,
    receipt_number: str = "",
) -> str:
    text = str(receipt_number or "").strip()
    if text:
        return text
    dtype = str(document_type or "").upper()
    prefix = CLIENT_PAYMENT_RECEIPT_PREFIXES.get(dtype)
    if not prefix:
        return ""
    try:
        sequence = int(receipt_sequence or 0)
    except (TypeError, ValueError):
        return ""
    if sequence <= 0:
        return ""
    return f"{prefix}-{sequence:06d}"


def format_credit_client_receipt_number(
    receipt_sequence=None,
    receipt_number: str = "",
    fallback_id=None,
) -> str:
    """Return a display number for credit rows without consuming VL/VP sequence."""
    text = str(receipt_number or "").strip()
    if text and not text.upper().startswith(("VL-", "VP-", "VRS-")):
        return text

    number = format_client_payment_receipt_number(
        CREDIT_CLIENT,
        receipt_sequence,
        "",
    )
    if number:
        return number
    try:
        fallback = int(fallback_id or 0)
    except (TypeError, ValueError):
        return ""
    if fallback <= 0:
        return ""
    return f"{CREDIT_CLIENT_RECEIPT_PREFIX}-{fallback:06d}"


def ensure_client_payment_receipt(cursor, document_type: str) -> Tuple[Optional[int], str]:
    """Reserve the legacy ClientPayments VL/VP receipt number only.

    New top-level documents must use ensure_facture_number or
    ensure_versement_number. Internal PAIEMENT_VERSEMENT rows intentionally do
    not consume this sequence.
    """
    dtype = str(document_type or "").upper()
    if dtype not in VERSEMENT_RECEIPT_TYPES:
        return None, ""
    try:
        cursor.execute(
            """
            INSERT INTO ClientVersementReceiptSequence (id, last_value, updated_at)
            VALUES (1, LAST_INSERT_ID(1), NOW())
            ON DUPLICATE KEY UPDATE
                last_value = LAST_INSERT_ID(last_value + 1),
                updated_at = NOW()
            """
        )
        cursor.execute("SELECT LAST_INSERT_ID() AS receipt_sequence")
        sequence = _first_value(cursor.fetchone(), "receipt_sequence")
        if not sequence:
            sequence = getattr(cursor, "lastrowid", None)
        sequence = int(sequence)
        return sequence, format_client_payment_receipt_number(dtype, sequence)
    except Exception as exc:
        LOGGER.warning("Unable to reserve client payment receipt: %s", exc)
        return None, ""


def ensure_facture_number(cursor, sale_id: Optional[int] = None) -> Tuple[Optional[int], str]:
    """Reserve or return a FACTURE number from the facture-only sequence."""
    try:
        sale_id = _positive_int(sale_id)
        if sale_id:
            cursor.execute(
                """
                SELECT facture_sequence, facture_number
                FROM Sales
                WHERE id = %s
                FOR UPDATE
                """,
                (sale_id,),
            )
            row = cursor.fetchone()
            sequence = _row_value(row, "facture_sequence", 0)
            number = normalize_document_number(
                "FACTURE",
                sequence,
                _row_value(row, "facture_number", 1, ""),
            )
            if number:
                return _safe_int(sequence), number

        sequence = _reserve_sequence(cursor, "ClientFactureDocumentSequence", "facture_sequence")
        number = format_facture_number(sequence)
        if sale_id:
            cursor.execute(
                """
                UPDATE Sales
                SET facture_sequence = COALESCE(facture_sequence, %s),
                    facture_number = COALESCE(NULLIF(facture_number, ''), %s)
                WHERE id = %s
                """,
                (sequence, number, sale_id),
            )
        return sequence, number
    except Exception as exc:
        LOGGER.warning("Unable to reserve facture number: %s", exc)
        return None, ""


def ensure_versement_number(
    cursor,
    versement_id: Optional[int] = None,
    document_type: str = VERSEMENT_DOCUMENT,
) -> Tuple[Optional[int], str]:
    """Reserve or return a top-level VERSEMENT number.

    PAIEMENT_VERSEMENT is an internal payment and deliberately receives no
    top-level versement number.
    """
    dtype = _document_type_code(document_type)
    if dtype != VERSEMENT_DOCUMENT:
        return None, ""
    try:
        versement_id = _positive_int(versement_id)
        if versement_id:
            cursor.execute(
                """
                SELECT versement_sequence, versement_number
                FROM ClientVersements
                WHERE id = %s
                FOR UPDATE
                """,
                (versement_id,),
            )
            row = cursor.fetchone()
            sequence = _row_value(row, "versement_sequence", 0)
            number = normalize_document_number(
                VERSEMENT_DOCUMENT,
                sequence,
                _row_value(row, "versement_number", 1, ""),
            )
            if number:
                return _safe_int(sequence), number

        sequence = _reserve_sequence(cursor, "ClientVersementDocumentSequence", "versement_sequence")
        number = format_versement_document_number(sequence)
        if versement_id:
            cursor.execute(
                """
                UPDATE ClientVersements
                SET versement_sequence = COALESCE(versement_sequence, %s),
                    versement_number = COALESCE(NULLIF(versement_number, ''), %s)
                WHERE id = %s
                """,
                (sequence, number, versement_id),
            )
        return sequence, number
    except Exception as exc:
        LOGGER.warning("Unable to reserve versement number: %s", exc)
        return None, ""


def ensure_credit_client_number(
    cursor,
    payment_id: Optional[int] = None,
) -> Tuple[Optional[int], str]:
    """Reserve or return a CREDIT_CLIENT number without consuming F/V sequences."""
    try:
        payment_id = _positive_int(payment_id)
        if payment_id:
            cursor.execute(
                """
                SELECT receipt_sequence, receipt_number
                FROM ClientPayments
                WHERE id = %s
                FOR UPDATE
                """,
                (payment_id,),
            )
            row = cursor.fetchone()
            sequence = _row_value(row, "receipt_sequence", 0)
            raw_number = str(_row_value(row, "receipt_number", 1, "") or "").strip()
            if raw_number and not raw_number.upper().startswith(("VL-", "VP-", "VRS-")):
                return _safe_int(sequence), raw_number
            number = format_credit_client_receipt_number(sequence)
            if number:
                return _safe_int(sequence), number

        sequence = _reserve_sequence(cursor, "ClientCreditReceiptSequence", "credit_sequence")
        number = format_credit_client_receipt_number(sequence)
        if payment_id:
            cursor.execute(
                """
                UPDATE ClientPayments
                SET document_type = %s,
                    receipt_sequence = COALESCE(receipt_sequence, %s),
                    receipt_number = COALESCE(NULLIF(receipt_number, ''), %s)
                WHERE id = %s
                """,
                (CREDIT_CLIENT, sequence, number, payment_id),
            )
        return sequence, number
    except Exception as exc:
        LOGGER.warning("Unable to reserve credit client number: %s", exc)
        return None, ""


def normalize_client_payment_number(row):
    """Prefer stable receipt numbers, falling back to legacy VRS where needed."""
    if not isinstance(row, dict):
        return row
    if is_credit_document_type(row.get("document_type", "")):
        receipt_number = format_credit_client_receipt_number(
            row.get("receipt_sequence"),
            row.get("receipt_number", ""),
            row.get("id") or row.get("payment_id") or row.get("versement_operation_id"),
        )
        if receipt_number:
            row["receipt_number"] = receipt_number
            row["operation_number"] = receipt_number
        return row

    receipt_number = format_client_payment_receipt_number(
        row.get("document_type", ""),
        row.get("receipt_sequence"),
        row.get("receipt_number", ""),
    )
    if receipt_number:
        row["receipt_number"] = receipt_number
        row["operation_number"] = receipt_number
        return row
    operation_id = row.get("versement_operation_id")
    row["operation_number"] = format_versement_operation_number(
        operation_id,
        row.get("operation_number", ""),
    )
    return row


def ensure_versement_operation(
    cursor,
    client_id: int,
    sale_id: Optional[int] = None,
    payment_type: str = "VERSEMENT_LIBRE",
    source_payment_id: Optional[int] = None,
    versement_operation_id: Optional[int] = None,
    sale_source_type: str = "",
) -> Optional[int]:
    """Create or return the stable operation id for a payment row."""
    try:
        if versement_operation_id:
            return int(versement_operation_id)

        document_type = classify_payment_document_type(
            payment_type,
            sale_id=sale_id,
            sale_source_type=sale_source_type,
        )
        if not is_versement_document_type(document_type):
            return None

        if document_type == VERSEMENT_PRODUIT:
            if not sale_id:
                return None
            existing = _find_operation_by_sale(cursor, client_id, sale_id)
            if existing:
                return existing
            return _create_operation(cursor, client_id, sale_id=sale_id, operation_type="PRODUCT")

        if document_type == VERSEMENT_LIBRE and source_payment_id:
            source_operation = _find_operation_by_source_payment(cursor, source_payment_id)
            if source_operation:
                return source_operation

        if document_type == VERSEMENT_LIBRE:
            return _create_operation(cursor, client_id, operation_type="FREE")

    except Exception as exc:
        LOGGER.warning("Unable to ensure versement operation: %s", exc)
    return None


def attach_source_payment_to_operation(cursor, operation_id: Optional[int], payment_id: Optional[int]) -> None:
    if not operation_id or not payment_id:
        return
    try:
        cursor.execute(
            """
            UPDATE VersementOperations
            SET source_payment_id = COALESCE(source_payment_id, %s)
            WHERE id = %s
            """,
            (payment_id, operation_id),
        )
    except Exception as exc:
        LOGGER.warning("Unable to attach source payment to versement operation: %s", exc)


def _find_operation_by_sale(cursor, client_id: int, sale_id: int) -> Optional[int]:
    cursor.execute(
        """
        SELECT id
        FROM VersementOperations
        WHERE client_id = %s AND sale_id = %s
        LIMIT 1
        """,
        (client_id, sale_id),
    )
    return _first_value(cursor.fetchone(), "id")


def _find_operation_by_source_payment(cursor, source_payment_id: int) -> Optional[int]:
    cursor.execute(
        """
        SELECT versement_operation_id
        FROM ClientPayments
        WHERE id = %s AND versement_operation_id IS NOT NULL
        LIMIT 1
        """,
        (source_payment_id,),
    )
    return _first_value(cursor.fetchone(), "versement_operation_id")


def _create_operation(
    cursor,
    client_id: int,
    sale_id: Optional[int] = None,
    operation_type: str = "GENERAL",
) -> Optional[int]:
    cursor.execute(
        """
        INSERT INTO VersementOperations
            (client_id, sale_id, operation_type, created_at, updated_at)
        VALUES (%s, %s, %s, NOW(), NOW())
        """,
        (client_id, sale_id, operation_type),
    )
    operation_id = cursor.lastrowid
    operation_number = format_versement_operation_number(operation_id)
    cursor.execute(
        """
        UPDATE VersementOperations
        SET operation_number = %s
        WHERE id = %s
        """,
        (operation_number, operation_id),
    )
    return operation_id


def _reserve_sequence(cursor, table_name: str, result_key: str) -> int:
    allowed_tables = {
        "ClientFactureDocumentSequence",
        "ClientVersementDocumentSequence",
        "ClientCreditReceiptSequence",
        "ClientVersementReceiptSequence",
    }
    if table_name not in allowed_tables:
        raise ValueError(f"Unsupported sequence table: {table_name}")
    cursor.execute(
        f"""
        INSERT INTO {table_name} (id, last_value, updated_at)
        VALUES (1, LAST_INSERT_ID(1), NOW())
        ON DUPLICATE KEY UPDATE
            last_value = LAST_INSERT_ID(last_value + 1),
            updated_at = NOW()
        """
    )
    cursor.execute(f"SELECT LAST_INSERT_ID() AS {result_key}")
    sequence = _first_value(cursor.fetchone(), result_key)
    if not sequence:
        sequence = getattr(cursor, "lastrowid", None)
    return int(sequence)


def _row_value(row, key: str, index: int, default=None):
    if not row:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[index]
    except (TypeError, IndexError):
        return default


def _safe_int(value) -> Optional[int]:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _positive_int(value) -> Optional[int]:
    return _safe_int(value)


def _first_value(row, key: str):
    if not row:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[0]
    except (TypeError, IndexError):
        return None
