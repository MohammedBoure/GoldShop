"""Helpers for stable versement operation numbers."""

from __future__ import annotations

import logging
from typing import Optional

LOGGER = logging.getLogger("JEWELLERY_SYS")

VERSEMENT_OPERATION_PREFIX = "VRS"
MAX_MANUAL_RECEIPT_NUMBER_LENGTH = 80


def format_versement_operation_number(operation_id, operation_number: str = "") -> str:
    """Return the user-facing operation number for a versement group."""
    text = str(operation_number or "").strip()
    if text:
        return text
    try:
        return f"{VERSEMENT_OPERATION_PREFIX}-{int(operation_id):06d}"
    except (TypeError, ValueError):
        return ""


def clean_manual_receipt_number(value) -> str:
    """Normalize the optional user-facing number printed next to the VRS."""
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    if len(text) > MAX_MANUAL_RECEIPT_NUMBER_LENGTH:
        text = text[:MAX_MANUAL_RECEIPT_NUMBER_LENGTH].strip()
    return text


def set_manual_receipt_number(cursor, operation_id, manual_receipt_number) -> bool:
    try:
        operation_id = int(operation_id or 0)
    except (TypeError, ValueError):
        return False
    if operation_id <= 0:
        return False

    cleaned = clean_manual_receipt_number(manual_receipt_number)
    cursor.execute(
        """
        UPDATE VersementOperations
        SET manual_receipt_number = %s
        WHERE id = %s
        """,
        (cleaned or None, operation_id),
    )
    return True


def fetch_manual_receipt_number(cursor, operation_id) -> str:
    try:
        operation_id = int(operation_id or 0)
    except (TypeError, ValueError):
        return ""
    if operation_id <= 0:
        return ""

    cursor.execute(
        """
        SELECT manual_receipt_number
        FROM VersementOperations
        WHERE id = %s
        LIMIT 1
        """,
        (operation_id,),
    )
    return clean_manual_receipt_number(_first_value(cursor.fetchone(), "manual_receipt_number"))


def ensure_versement_operation(
    cursor,
    client_id: int,
    sale_id: Optional[int] = None,
    payment_type: str = "VERSEMENT_LIBRE",
    source_payment_id: Optional[int] = None,
    versement_operation_id: Optional[int] = None,
) -> Optional[int]:
    """Create or return the stable operation id for a payment row."""
    try:
        if versement_operation_id:
            return int(versement_operation_id)

        if sale_id:
            existing = _find_operation_by_sale(cursor, client_id, sale_id)
            if existing:
                return existing
            return _create_operation(cursor, client_id, sale_id=sale_id, operation_type="PRODUCT")

        if source_payment_id:
            source_operation = _find_operation_by_source_payment(cursor, source_payment_id)
            if source_operation:
                return source_operation

        if str(payment_type or "").upper() == "VERSEMENT_LIBRE":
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


def _first_value(row, key: str):
    if not row:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[0]
    except (TypeError, IndexError):
        return None
