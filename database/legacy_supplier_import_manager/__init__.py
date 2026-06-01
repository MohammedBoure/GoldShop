"""Review-only staging for legacy supplier workbook imports."""

from __future__ import annotations

from typing import Optional, Tuple

from .base import LegacySupplierImportBaseMixin
from .mapping import LegacySupplierImportMappingMixin
from .queries import LegacySupplierImportQueryMixin
from .rows import LegacySupplierImportRowMixin
from .staging import LegacySupplierImportStagingMixin

StageResult = Tuple[bool, str, Optional[int]]


class LegacySupplierImportManager(
    LegacySupplierImportStagingMixin,
    LegacySupplierImportMappingMixin,
    LegacySupplierImportQueryMixin,
    LegacySupplierImportRowMixin,
    LegacySupplierImportBaseMixin,
):
    """Stages legacy workbook rows for review without publishing any ledger entry."""

    def __init__(self, db_instance):
        self.db = db_instance


__all__ = ["LegacySupplierImportManager", "StageResult"]
