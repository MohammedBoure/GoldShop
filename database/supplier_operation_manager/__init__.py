"""Structured supplier operations and atomic treasury-backed settlements."""

from __future__ import annotations

from typing import Optional, Tuple

from ..supplier_security import (
    SUPPLIER_OPERATION_CREATE,
    SUPPLIER_OPERATION_REVERSE,
    SUPPLIER_PAYMENT_POST,
    insert_supplier_audit,
    require_supplier_permission,
)
from ..system_logger import log_methods
from .accounts import SupplierOperationAccountsMixin
from .atomic_settlements import SupplierOperationAtomicSettlementMixin
from .balances import SupplierOperationBalancesMixin
from .base import SupplierOperationBaseMixin
from .ledger import SupplierOperationLedgerMixin
from .operations import SupplierOperationWorkflowMixin
from .reversals import SupplierOperationReversalMixin
from .settlements import SupplierOperationSettlementMixin

OperationResult = Tuple[bool, str, Optional[int]]
StockedReceiptResult = Tuple[bool, str, Optional[int], Optional[int]]


@log_methods("SupplierOperationManager")
class SupplierOperationManager(
    SupplierOperationSettlementMixin,
    SupplierOperationReversalMixin,
    SupplierOperationWorkflowMixin,
    SupplierOperationAtomicSettlementMixin,
    SupplierOperationAccountsMixin,
    SupplierOperationBalancesMixin,
    SupplierOperationLedgerMixin,
    SupplierOperationBaseMixin,
):
    """Creates supplier documents and posts treasury-backed settlements atomically."""

    def __init__(self, db_instance):
        self.db = db_instance


__all__ = [
    "SupplierOperationManager",
    "OperationResult",
    "StockedReceiptResult",
    "SUPPLIER_OPERATION_CREATE",
    "SUPPLIER_OPERATION_REVERSE",
    "SUPPLIER_PAYMENT_POST",
    "insert_supplier_audit",
    "require_supplier_permission",
]
