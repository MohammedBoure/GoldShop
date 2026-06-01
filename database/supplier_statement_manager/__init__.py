"""Supplier statements, payable summaries, and reviewable XLSX reports."""

from __future__ import annotations

from ..supplier_manager import SupplierManager
from ..supplier_security import (
    SUPPLIER_STATEMENT_EXPORT,
    SUPPLIER_STATEMENT_VIEW,
    require_supplier_permission,
)
from .base import SupplierStatementBaseMixin
from .exports import SupplierStatementExportMixin
from .statement import SupplierStatementReportMixin
from .summary import SupplierDebtSummaryMixin


class SupplierStatementManager(
    SupplierStatementExportMixin,
    SupplierDebtSummaryMixin,
    SupplierStatementReportMixin,
    SupplierStatementBaseMixin,
):
    """Read-only reporting service for the structured and legacy supplier ledger."""

    def __init__(self, db_instance):
        self.db = db_instance
        self.suppliers = SupplierManager(db_instance)


__all__ = [
    "SupplierStatementManager",
    "SUPPLIER_STATEMENT_EXPORT",
    "SUPPLIER_STATEMENT_VIEW",
    "require_supplier_permission",
]
