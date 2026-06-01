from decimal import Decimal
from typing import Optional

from .constants import PRODUCT_PAYMENT_TYPE, VERSEMENT_DOCUMENT_TYPES
from .operations import VERSEMENT_LIBRE, VERSEMENT_PRODUIT


class ClientPaymentBaseMixin:
    @staticmethod
    def _effective_payment_type(payment_type: str = VERSEMENT_LIBRE,
                                sale_id: Optional[int] = None,
                                inventory_id: Optional[int] = None) -> str:
        """Keep free balances and product payments distinct at the manager boundary."""
        raw_type = str(payment_type or "").strip()
        normalized_type = raw_type.upper()
        if (sale_id or inventory_id) and normalized_type in {"", VERSEMENT_LIBRE}:
            return PRODUCT_PAYMENT_TYPE
        return raw_type or VERSEMENT_LIBRE

    @staticmethod
    def _positive_payment_id(payment_id: Optional[int]) -> Optional[int]:
        try:
            payment_id = int(payment_id or 0)
        except (TypeError, ValueError):
            return None
        return payment_id if payment_id > 0 else None

    @staticmethod
    def _row_value(row, key: str, index: int, default=None):
        if not row:
            return default
        if isinstance(row, dict):
            return row.get(key, default)
        try:
            return row[index]
        except (IndexError, TypeError):
            return default

    @staticmethod
    def _money(value) -> Decimal:
        return Decimal(str(value or 0)).quantize(Decimal("0.01"))

    @staticmethod
    def _weight(value) -> Decimal:
        return Decimal(str(value or 0)).quantize(Decimal("0.001"))

    @staticmethod
    def _normalize_versement_type(versement_type: str) -> str:
        dtype = str(versement_type or "").strip().upper()
        aliases = {
            "PRODUCT": VERSEMENT_PRODUIT,
            "PRODUIT": VERSEMENT_PRODUIT,
            "POIDS": VERSEMENT_LIBRE,
            "WEIGHT": VERSEMENT_LIBRE,
            "VERSEMENT_POIDS": VERSEMENT_LIBRE,
            "FREE": VERSEMENT_LIBRE,
            "LIBRE": VERSEMENT_LIBRE,
        }
        dtype = aliases.get(dtype, dtype)
        if dtype not in VERSEMENT_DOCUMENT_TYPES:
            raise ValueError(f"Unsupported versement type: {versement_type}")
        return dtype
