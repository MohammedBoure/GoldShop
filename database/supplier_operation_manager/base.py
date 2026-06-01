"""Shared helpers and constants for supplier operations."""

from __future__ import annotations

import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional


def _package_module():
    return sys.modules["database.supplier_operation_manager"]


class SupplierOperationBaseMixin:
    VALID_OPERATION_TYPES = {
        "OPENING_BALANCE",
        "GOODS_RECEIPT",
        "LABOR_CHARGE",
        "CASH_PAYMENT",
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
        "ASSAY_ADJUSTMENT",
        "REVERSAL",
        "SETTLEMENT",
    }

    WEIGHT_QUANTUM = Decimal("0.001")

    MONEY_QUANTUM = Decimal("0.01")

    PURITY_QUANTUM = Decimal("0.01")

    ZERO = Decimal("0")

    BASE_CURRENCY_ID = 1

    ACCOUNT_TYPES = {"DEFAULT", "LOCAL", "IMPORT", "LABOR", "OTHER"}

    @staticmethod
    def _decimal(value, field_name: str, default: Optional[Decimal] = None) -> Decimal:
        if value is None or str(value).strip() == "":
            if default is not None:
                return default
            raise ValueError(f"{field_name} is required.")
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"{field_name} must be numeric.") from exc

    @classmethod
    def _weight(cls, value, field_name: str = "raw_weight") -> Decimal:
        amount = cls._decimal(value, field_name, cls.ZERO)
        if amount < cls.ZERO:
            raise ValueError(f"{field_name} cannot be negative.")
        return amount.quantize(cls.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP)

    @classmethod
    def _money(cls, value, field_name: str) -> Decimal:
        amount = cls._decimal(value, field_name, cls.ZERO)
        if amount < cls.ZERO:
            raise ValueError(f"{field_name} cannot be negative.")
        return amount.quantize(cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP)

    @staticmethod
    def _row_value(row, key: str, position: int = 0):
        if isinstance(row, dict):
            return row.get(key)
        return row[position] if row else None

    @staticmethod
    def _is_silver_asset(metal_id=None, name: str = "", category: str = "") -> bool:
        return (
            str(category or "").upper() == "SILVER"
            or "ARG" in str(name or "").upper()
            or "SILVER" in str(name or "").upper()
            or "ARGENT" in str(name or "").upper()
            or metal_id in (6, 7, 8, 9)
        )

    @staticmethod
    def _require_financial_user(user_id: int) -> None:
        if not user_id:
            raise ValueError("An authenticated user is required for a financial settlement.")

    @staticmethod
    def _piece_value(piece: Dict, key: str):
        return piece.get(key) if isinstance(piece, dict) else None
