"""Shared helpers for legacy supplier import staging."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

from scripts.maintenance.analyze_supplier_workbook import (
    STAGE_NEEDS_REVIEW,
    STAGE_OUT_OF_SCOPE,
    analyze_workbook,
    extract_staging_rows,
)
from ..supplier_security import (
    SUPPLIER_IMPORT_STAGE,
    require_supplier_permission,
)


class LegacySupplierImportBaseMixin:
    REQUIRED_PERMISSION = SUPPLIER_IMPORT_STAGE

    REVIEWABLE_OPERATION_TYPES = {
        "GOODS_RECEIPT",
        "OPENING_BALANCE",
        "LABOR_CHARGE",
        "CASH_PAYMENT",
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
    }

    @staticmethod
    def _row_value(row, key: str, position: int = 0):
        if isinstance(row, dict):
            return row.get(key)
        return row[position] if row else None

    @classmethod
    def _authorize(cls, cursor, user_id: int) -> None:
        require_supplier_permission(cursor, user_id, cls.REQUIRED_PERMISSION)

    @staticmethod
    def _checksum(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _row_identity(row: Dict[str, Any]) -> str:
        identity = "{sheet}\x1f{section}\x1f{column}\x1f{row}".format(
            sheet=row["sheet_name"],
            section=row.get("section_hint") or "",
            column=row.get("segment_start_column") or "",
            row=int(row.get("row_number") or 0),
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    @staticmethod
    def _json_payload(payload: Any) -> str:
        return json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True)

    @staticmethod
    def _json_values(value) -> Dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _decimal_value(*values):
        for value in values:
            if value is not None and str(value).strip() != "":
                return value
        return None

    @staticmethod
    def _workbook_year(path: Path) -> Optional[int]:
        match = re.search(r"(20\d{2})", path.stem)
        return int(match.group(1)) if match else None

    @staticmethod
    def _sheet_count(report) -> int:
        sheets = getattr(report, "sheets", None)
        if sheets is None and isinstance(report, dict):
            sheets = report.get("sheets")
        try:
            return len(sheets or [])
        except TypeError:
            return 0

    @staticmethod
    def _extract_workbook(path: Path, opener=None, manually_included_sheets=None):
        if opener is None:
            import xlrd

            opener = xlrd.open_workbook
        workbook = opener(str(path), on_demand=True)
        try:
            report = analyze_workbook(workbook, path.name)
            return report, extract_staging_rows(
                workbook, report, manually_included_sheets=manually_included_sheets
            )
        finally:
            release_resources = getattr(workbook, "release_resources", None)
            if callable(release_resources):
                release_resources()

    @staticmethod
    def _batch_status(rows: Iterable[Dict[str, Any]]) -> Tuple[str, int, int]:
        rows = list(rows)
        error_rows = sum(
            row["validation_status"] in {STAGE_NEEDS_REVIEW, "INVALID"} for row in rows
        )
        if error_rows:
            status = "NEEDS_REVIEW"
        elif rows and all(row["validation_status"] == STAGE_OUT_OF_SCOPE for row in rows):
            status = "OUT_OF_SCOPE"
        else:
            status = "STAGED"
        return status, len(rows), error_rows
