"""Reconciled publication of staged legacy supplier rows."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from ..supplier_operation_manager import SupplierOperationManager
from .base import LegacySupplierPublishBaseMixin
from .posting import LegacySupplierPublishPostingMixin
from .publish import LegacySupplierPublishWorkflowMixin
from .reconciliation import LegacySupplierPublishReconciliationMixin
from .resolution import LegacySupplierPublishResolutionMixin

PublishResult = Tuple[bool, str, Optional[Dict[str, Any]]]


class LegacySupplierPublishManager(
    LegacySupplierPublishWorkflowMixin,
    LegacySupplierPublishPostingMixin,
    LegacySupplierPublishResolutionMixin,
    LegacySupplierPublishReconciliationMixin,
    LegacySupplierPublishBaseMixin,
):
    """Publishes one reviewed import batch to supplier operations atomically."""

    def __init__(self, db_instance):
        self.db = db_instance
        self.operations = SupplierOperationManager(db_instance)


__all__ = ["LegacySupplierPublishManager", "PublishResult"]
