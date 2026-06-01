"""Shared helpers for legacy supplier publication."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict

from ..supplier_security import (
    SUPPLIER_IMPORT_PUBLISH,
    SUPPLIER_RECONCILIATION_OVERRIDE,
    require_supplier_permission,
)


class LegacySupplierPublishBaseMixin:
    PUBLISH_PERMISSION = SUPPLIER_IMPORT_PUBLISH

    OVERRIDE_PERMISSION = SUPPLIER_RECONCILIATION_OVERRIDE

    HISTORICAL_ROWS = "HISTORICAL_ROWS"

    OPENING_BALANCE = "OPENING_BALANCE"

    PUBLICATION_MODES = {HISTORICAL_ROWS, OPENING_BALANCE}

    HISTORICAL_OPERATION_TYPES = {
        "GOODS_RECEIPT",
        "LABOR_CHARGE",
        "CASH_PAYMENT",
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
    }

    WEIGHT_DEBIT_TYPES = {
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
    }

    WEIGHT_TOLERANCE = Decimal("0.001")

    MONEY_TOLERANCE = Decimal("0.01")

    ZERO = Decimal("0")

    @staticmethod
    def _row_value(row, key: str, position: int = 0):
        if isinstance(row, dict):
            return row.get(key)
        return row[position] if row else None

    @staticmethod
    def _json_values(value) -> Dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    @classmethod
    def _decimal(cls, value, name: str, default=ZERO) -> Decimal:
        if value is None or str(value).strip() == "":
            return Decimal(default)
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid staged numeric value for {name}.") from exc

    @classmethod
    def _weight(cls, value) -> Decimal:
        return cls._decimal(value, "weight").quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

    @classmethod
    def _money(cls, value) -> Decimal:
        return cls._decimal(value, "money").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @classmethod
    def _authorize(cls, cursor, user_id: int, permission_key: str) -> None:
        require_supplier_permission(cursor, user_id, permission_key)

    @staticmethod
    def _load_batch_and_rows(cursor, batch_id: int, for_update: bool = False):
        lock = " FOR UPDATE" if for_update else ""
        cursor.execute(
            f"""
            SELECT id, status, publication_mode, cutoff_date, published_at
            FROM LegacyImportBatches
            WHERE id = %s{lock}
            """,
            (batch_id,),
        )
        batch = cursor.fetchone()
        if not batch:
            raise ValueError("Legacy import batch was not found.")
        cursor.execute(
            f"""
            SELECT id, batch_id, sheet_name, sheet_classification, section_hint,
                   row_number, normalized_values_json, proposed_operation_type,
                   proposed_supplier_id, proposed_supplier_name,
                   proposed_supplier_account_id, proposed_account_code,
                   proposed_client_id, proposed_client_name,
                   proposed_reference_metal_type_id, proposed_reference_purity,
                   validation_status, validation_message, published_operation_id,
                   published_sale_id, published_payment_id
            FROM LegacyImportRows
            WHERE batch_id = %s
            ORDER BY sheet_name, section_hint, row_number, id{lock}
            """,
            (batch_id,),
        )
        return batch, cursor.fetchall()

    @staticmethod
    def _mapping_key(row: Dict[str, Any]) -> str:
        supplier = row.get("proposed_supplier_id") or f"NEW:{row.get('proposed_supplier_name') or ''}"
        account = row.get("proposed_supplier_account_id") or f"NEW:{row.get('proposed_account_code') or ''}"
        return f"{supplier}/{account}"

    @staticmethod
    def _json_report(report: Dict[str, Any]) -> str:
        return json.dumps(report, ensure_ascii=False, default=str, sort_keys=True)
