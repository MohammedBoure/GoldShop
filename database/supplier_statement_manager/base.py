"""Shared helpers for supplier statements."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, Optional

from ..supplier_manager import SupplierManager


class SupplierStatementBaseMixin:
    GOLD_REFERENCE_PURITY = Decimal("750")

    WEIGHT_QUANTUM = Decimal("0.001")

    MONEY_QUANTUM = Decimal("0.01")

    ZERO = Decimal("0")

    @classmethod
    def _decimal(cls, value, quantum: Optional[Decimal] = None) -> Decimal:
        try:
            result = Decimal(str(value or 0))
        except (InvalidOperation, TypeError, ValueError):
            result = cls.ZERO
        return result.quantize(quantum, rounding=ROUND_HALF_UP) if quantum else result

    @classmethod
    def _weight(cls, value) -> Decimal:
        return cls._decimal(value, cls.WEIGHT_QUANTUM)

    @classmethod
    def _money(cls, value) -> Decimal:
        return cls._decimal(value, cls.MONEY_QUANTUM)

    @staticmethod
    def _date(value) -> dt.date:
        if isinstance(value, dt.datetime):
            return value.date()
        if isinstance(value, dt.date):
            return value
        return dt.date.fromisoformat(str(value)[:10])

    @classmethod
    def _empty_balance(cls) -> Dict[str, Decimal]:
        return {
            "gold_weight": cls._weight(0),
            "silver_weight": cls._weight(0),
            "money_dzd": cls._money(0),
        }

    @classmethod
    def _copy_balance(cls, value: Dict[str, Decimal]) -> Dict[str, Decimal]:
        return {
            "gold_weight": cls._weight(value.get("gold_weight")),
            "silver_weight": cls._weight(value.get("silver_weight")),
            "money_dzd": cls._money(value.get("money_dzd")),
        }

    @classmethod
    def _add_delta(cls, balance: Dict[str, Decimal], delta: Dict[str, Decimal]) -> None:
        balance["gold_weight"] = cls._weight(balance["gold_weight"] + delta["gold_weight"])
        balance["silver_weight"] = cls._weight(balance["silver_weight"] + delta["silver_weight"])
        balance["money_dzd"] = cls._money(balance["money_dzd"] + delta["money_dzd"])

    @classmethod
    def _initial_delta(cls, row: Dict[str, Any]) -> Dict[str, Decimal]:
        delta = cls._empty_balance()
        amount = cls._decimal(row.get("initial_amount"))
        if row.get("currency_id") is not None:
            delta["money_dzd"] = cls._money(amount)
        elif SupplierManager._is_silver_asset(
            row.get("metal_type_id"), row.get("metal_name", ""), row.get("metal_category", "")
        ):
            delta["silver_weight"] = cls._weight(amount)
        else:
            delta["gold_weight"] = cls._weight(amount)
        return delta

    def _transaction_delta(self, row: Dict[str, Any]) -> Dict[str, Decimal]:
        normalized = self.suppliers._normalize_transaction_row(row)
        delta = self._empty_balance()
        delta["money_dzd"] = self._money(normalized.get("money_delta"))
        if normalized.get("is_silver"):
            delta["silver_weight"] = self._weight(normalized.get("weight_delta"))
        else:
            delta["gold_weight"] = self._weight(normalized.get("weight_delta"))
        return delta

    @staticmethod
    def _mapped_account_id(row: Dict[str, Any], default_account_id: Optional[int]):
        return row.get("supplier_account_id") or default_account_id

    @classmethod
    def _selected_account(
        cls, row: Dict[str, Any], selected_account_id: Optional[int], default_account_id: Optional[int]
    ) -> bool:
        if selected_account_id is None:
            return True
        return cls._mapped_account_id(row, default_account_id) == selected_account_id

    @staticmethod
    def _source_label(document: Dict[str, Any]) -> str:
        source_kind = str(document.get("source_kind") or "MANUAL").upper()
        operation_type = str(document.get("operation_type") or "").upper()
        if source_kind == "SUPPLIER_CREDIT" and operation_type == "OPENING_BALANCE":
            return "Balance initiale"
        if source_kind in {"SUPPLIER_CREDIT", "LEGACY_IMPORT", "LEGACY_TRANSACTION"}:
            return "Crédit fournisseur"
        return "Normal"
