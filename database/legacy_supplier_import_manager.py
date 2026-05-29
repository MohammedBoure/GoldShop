"""Review-only staging for legacy supplier workbook imports."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

from scripts.maintenance.analyze_supplier_workbook import (
    STAGE_IGNORED_TOTAL,
    STAGE_NEEDS_REVIEW,
    STAGE_OUT_OF_SCOPE,
    analyze_workbook,
    extract_staging_rows,
)
from .supplier_security import (
    SUPPLIER_IMPORT_STAGE,
    insert_supplier_audit,
    require_supplier_permission,
)


StageResult = Tuple[bool, str, Optional[int]]


class LegacySupplierImportManager:
    """Stages legacy workbook rows for review without publishing any ledger entry."""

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

    def __init__(self, db_instance):
        self.db = db_instance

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

    @staticmethod
    def _insert_row(cursor, batch_id: int, row: Dict[str, Any]) -> int:
        cursor.execute(
            """
            INSERT INTO LegacyImportRows
            (
                batch_id, sheet_name, sheet_classification, section_hint,
                segment_start_column, row_number, row_identity, raw_values_json, normalized_values_json,
                proposed_operation_type, proposed_client_id, proposed_client_name,
                validation_status, validation_message
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                batch_id,
                row["sheet_name"],
                row["sheet_classification"],
                row.get("section_hint") or "",
                row.get("segment_start_column"),
                int(row.get("row_number") or 0),
                LegacySupplierImportManager._row_identity(row),
                LegacySupplierImportManager._json_payload(row.get("raw_values") or {}),
                LegacySupplierImportManager._json_payload(row.get("normalized_values") or {}),
                row.get("proposed_operation_type"),
                row.get("proposed_client_id"),
                (row.get("proposed_client_name") or None),
                row["validation_status"],
                row.get("validation_message"),
            ),
        )
        return int(cursor.lastrowid)

    @classmethod
    def _ledger_domain(cls, row: Dict[str, Any]) -> str:
        classification = str(row.get("sheet_classification") or "").upper()
        sheet_name = str(row.get("sheet_name") or "").upper()
        section = str(row.get("section_hint") or "").upper()
        text = f"{classification} {sheet_name} {section}"
        if "TPE" in text:
            return "TPE"
        if "CASSE" in text or "SCRAP" in text:
            return "SCRAP_GOLD"
        if "MARCHANDISE" in text or "MERCHANDISE" in text or "BONO" in text:
            return "MERCHANDISE"
        if "APPART" in text or "ASSET" in text:
            return "ASSET"
        if "SUPPLIER" in classification or classification == "NEEDS_MAPPING":
            return "SUPPLIER"
        if classification == "OUT_OF_SCOPE":
            return "GENERAL"
        return "UNKNOWN"

    @classmethod
    def _insert_supplier_credit_row(
        cls, cursor, batch_id: int, import_row_id: int, row: Dict[str, Any]
    ) -> int:
        raw_values = row.get("raw_values") or {}
        normalized_values = row.get("normalized_values") or {}
        cursor.execute(
            """
            INSERT INTO LegacySupplierCreditRows
            (
                batch_id, import_row_id, sheet_name, sheet_classification,
                ledger_domain, section_hint, segment_start_column, row_number,
                row_identity, supplier_id, supplier_account_id, supplier_name,
                account_code, operation_date, article_description, raw_weight,
                input_purity, accounted_weight, labor_price_per_gram,
                labor_amount, money_amount, tpe_amount, card_number, phone_number,
                purchase_price, sale_price, loss_weight, visible_total_weight,
                visible_total_amount, weight_difference, amount_difference,
                observation, raw_values_json, normalized_values_json,
                validation_status, validation_message
            )
            VALUES
            (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
             %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
             %s, %s, %s, %s)
            """,
            (
                batch_id,
                import_row_id,
                row.get("sheet_name"),
                row.get("sheet_classification"),
                cls._ledger_domain(row),
                row.get("section_hint") or "",
                row.get("segment_start_column"),
                int(row.get("row_number") or 0),
                cls._row_identity(row),
                row.get("proposed_supplier_id"),
                row.get("proposed_supplier_account_id"),
                row.get("proposed_supplier_name"),
                row.get("proposed_account_code"),
                normalized_values.get("operation_date") or raw_values.get("date"),
                normalized_values.get("article_description") or raw_values.get("article") or raw_values.get("notes"),
                cls._decimal_value(normalized_values.get("raw_weight"), raw_values.get("poids")),
                normalized_values.get("input_purity"),
                normalized_values.get("accounted_weight") or normalized_values.get("reviewed_accounted_weight"),
                normalized_values.get("labor_price_per_gram"),
                normalized_values.get("calculated_labor_amount"),
                normalized_values.get("money_amount"),
                normalized_values.get("tpe_amount"),
                normalized_values.get("card_number") or raw_values.get("card_number"),
                normalized_values.get("phone_number") or raw_values.get("phone_number"),
                normalized_values.get("purchase_price"),
                normalized_values.get("sale_price"),
                normalized_values.get("loss_weight"),
                normalized_values.get("visible_total_weight"),
                normalized_values.get("visible_total_amount"),
                normalized_values.get("weight_difference"),
                normalized_values.get("amount_difference"),
                normalized_values.get("notes") or raw_values.get("notes"),
                cls._json_payload(raw_values),
                cls._json_payload(normalized_values),
                row["validation_status"],
                row.get("validation_message"),
            ),
        )
        return int(cursor.lastrowid)

    @classmethod
    def _insert_client_credit_row(
        cls, cursor, batch_id: int, import_row_id: int, row: Dict[str, Any]
    ) -> int:
        raw_values = row.get("raw_values") or {}
        normalized_values = row.get("normalized_values") or {}
        client_name = row.get("proposed_client_name") or normalized_values.get("client_name") or raw_values.get("client")
        amount = cls._decimal_value(
            normalized_values.get("amount_da"),
            normalized_values.get("total_amount"),
            normalized_values.get("money_amount"),
            raw_values.get("prix"),
            raw_values.get("montant"),
        )
        paid = cls._decimal_value(normalized_values.get("paid_amount_da"), raw_values.get("vers"), 0)
        remaining = cls._decimal_value(
            normalized_values.get("remaining_amount_da"),
            normalized_values.get("remaining_amount"),
            raw_values.get("reste"),
        )
        cursor.execute(
            """
            INSERT INTO LegacyClientCreditRows
            (
                batch_id, import_row_id, row_number, row_identity, client_id,
                client_name, credit_date, object_description, weight_g, amount_da,
                paid_amount_da, remaining_amount_da, observation,
                raw_values_json, normalized_values_json,
                validation_status, validation_message
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                batch_id,
                import_row_id,
                int(row.get("row_number") or 0),
                cls._row_identity(row),
                row.get("proposed_client_id"),
                client_name,
                normalized_values.get("credit_date") or normalized_values.get("operation_date") or raw_values.get("date"),
                normalized_values.get("object_description") or raw_values.get("objets") or raw_values.get("article"),
                cls._decimal_value(normalized_values.get("weight_g"), normalized_values.get("raw_weight"), raw_values.get("poids")),
                amount,
                paid,
                remaining,
                normalized_values.get("notes") or raw_values.get("notes"),
                cls._json_payload(raw_values),
                cls._json_payload(normalized_values),
                row["validation_status"],
                row.get("validation_message"),
            ),
        )
        return int(cursor.lastrowid)

    @classmethod
    def _insert_structured_credit_row(
        cls, cursor, batch_id: int, import_row_id: int, row: Dict[str, Any]
    ) -> Optional[int]:
        classification = str(row.get("sheet_classification") or "").upper()
        if classification == "CLIENT_CREDIT" or row.get("proposed_client_id") or row.get("proposed_client_name"):
            return cls._insert_client_credit_row(cursor, batch_id, import_row_id, row)
        return cls._insert_supplier_credit_row(cursor, batch_id, import_row_id, row)

    def stage_workbook_path(
        self,
        workbook_path: str | Path,
        user_id: int,
        *,
        confirm_duplicate: bool = False,
        opener=None,
        manually_included_sheets=None,
    ) -> StageResult:
        path = Path(workbook_path)
        if path.suffix.casefold() != ".xls":
            return False, "Only legacy .xls workbooks can be staged.", None
        if not path.exists():
            return False, "The selected workbook was not found.", None

        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            self._authorize(cursor, user_id)

            checksum = self._checksum(path)
            report, rows = self._extract_workbook(
                path, opener=opener, manually_included_sheets=manually_included_sheets
            )
            status, total_rows, error_rows = self._batch_status(rows)
            cursor.execute(
                """
                SELECT id, status
                FROM LegacyImportBatches
                WHERE source_checksum = %s
                LIMIT 1
                FOR UPDATE
                """,
                (checksum,),
            )
            existing = cursor.fetchone()
            if existing and self._row_value(existing, "status", 1) == "PUBLISHED":
                batch_id = int(self._row_value(existing, "id", 0))
                conn.rollback()
                return False, "A published legacy batch cannot be rebuilt.", batch_id
            if existing and not confirm_duplicate:
                batch_id = int(self._row_value(existing, "id", 0))
                conn.rollback()
                return (
                    False,
                    "This workbook checksum is already staged; confirm to rebuild its preview.",
                    batch_id,
                )

            if existing:
                batch_id = int(self._row_value(existing, "id", 0))
                cursor.execute("DELETE FROM LegacyClientCreditRows WHERE batch_id = %s", (batch_id,))
                cursor.execute("DELETE FROM LegacySupplierCreditRows WHERE batch_id = %s", (batch_id,))
                cursor.execute("DELETE FROM LegacyImportRows WHERE batch_id = %s", (batch_id,))
                cursor.execute(
                    """
                    UPDATE LegacyImportBatches
                    SET source_file_name = %s, analyzed_at = CURRENT_TIMESTAMP,
                        analyzed_by_user_id = %s, status = %s, total_rows = %s,
                        error_rows = %s, scope_report_json = %s,
                        import_domain = 'SUPPLIER_CREDIT', workbook_year = %s,
                        source_sheet_count = %s
                    WHERE id = %s
                    """,
                    (
                        path.name,
                        user_id,
                        status,
                        total_rows,
                        error_rows,
                        self._json_payload(report),
                        self._workbook_year(path),
                        self._sheet_count(report),
                        batch_id,
                    ),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO LegacyImportBatches
                    (
                        source_file_name, source_checksum, import_domain,
                        workbook_year, source_sheet_count,
                        analyzed_by_user_id, status, total_rows,
                        error_rows, scope_report_json
                    )
                    VALUES (%s, %s, 'SUPPLIER_CREDIT', %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        path.name,
                        checksum,
                        self._workbook_year(path),
                        self._sheet_count(report),
                        user_id,
                        status,
                        total_rows,
                        error_rows,
                        self._json_payload(report),
                    ),
                )
                batch_id = int(cursor.lastrowid)

            for row in rows:
                import_row_id = self._insert_row(cursor, batch_id, row)
                self._insert_structured_credit_row(cursor, batch_id, import_row_id, row)
            insert_supplier_audit(
                cursor,
                user_id,
                "[STAGE] SUPPLIER_IMPORT",
                {
                    "batch_id": batch_id,
                    "status": status,
                    "total_rows": total_rows,
                    "error_rows": error_rows,
                    "source_checksum": checksum,
                },
            )
            conn.commit()
            return True, "Workbook staged for supplier review only.", batch_id
        except (PermissionError, ValueError, OSError) as exc:
            if conn:
                conn.rollback()
            return False, str(exc), None
        except Exception as exc:
            if conn:
                conn.rollback()
            return False, f"Legacy import staging failed: {exc}", None
        finally:
            if conn:
                conn.close()

    def get_batch_preview(self, batch_id: int, user_id: int):
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            self._authorize(cursor, user_id)
            cursor.execute(
                """
                SELECT id, source_file_name, source_checksum, analyzed_at, status,
                       total_rows, error_rows, import_domain, workbook_year,
                       source_sheet_count
                FROM LegacyImportBatches
                WHERE id = %s
                """,
                (batch_id,),
            )
            batch = cursor.fetchone()
            if not batch:
                return None, []
            cursor.execute(
                """
                SELECT id, sheet_name, sheet_classification, section_hint, row_number,
                       segment_start_column,
                       raw_values_json, normalized_values_json, proposed_operation_type,
                       proposed_supplier_id, proposed_supplier_name,
                       proposed_supplier_account_id, proposed_account_code,
                       proposed_client_id, proposed_client_name,
                       proposed_reference_metal_type_id, proposed_reference_purity,
                       published_operation_id, published_sale_id, published_payment_id,
                       validation_status, validation_message
                FROM LegacyImportRows
                WHERE batch_id = %s
                ORDER BY sheet_name, section_hint, row_number, id
                """,
                (batch_id,),
            )
            return batch, cursor.fetchall()

    def list_supplier_credit_rows(
        self,
        batch_id: Optional[int] = None,
        *,
        status: Optional[str] = None,
        ledger_domain: Optional[str] = None,
        limit: int = 500,
    ):
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            clauses = []
            params = []
            if batch_id is not None:
                clauses.append("batch_id = %s")
                params.append(int(batch_id))
            if status:
                clauses.append("validation_status = %s")
                params.append(status)
            if ledger_domain:
                clauses.append("ledger_domain = %s")
                params.append(ledger_domain)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            cursor.execute(
                f"""
                SELECT *
                FROM LegacySupplierCreditRows
                {where}
                ORDER BY sheet_name, section_hint, row_number, id
                LIMIT {int(limit)}
                """,
                tuple(params),
            )
            return cursor.fetchall()

    def list_client_credit_rows(
        self,
        batch_id: Optional[int] = None,
        *,
        status: Optional[str] = None,
        limit: int = 500,
    ):
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            clauses = []
            params = []
            if batch_id is not None:
                clauses.append("batch_id = %s")
                params.append(int(batch_id))
            if status:
                clauses.append("validation_status = %s")
                params.append(status)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            cursor.execute(
                f"""
                SELECT *
                FROM LegacyClientCreditRows
                {where}
                ORDER BY credit_date DESC, row_number, id
                LIMIT {int(limit)}
                """,
                tuple(params),
            )
            return cursor.fetchall()

    def update_row_mapping(
        self,
        row_id: int,
        user_id: int,
        *,
        supplier_id: Optional[int] = None,
        supplier_account_id: Optional[int] = None,
        proposed_supplier_name: str = "",
        proposed_account_code: str = "",
        proposed_reference_metal_type_id: Optional[int] = None,
        proposed_reference_purity=None,
        proposed_operation_type: Optional[str] = None,
        validation_message: str = "",
        apply_to_section: bool = False,
        accept_calculation_warning: bool = False,
    ) -> Tuple[bool, str]:
        if proposed_operation_type not in self.REVIEWABLE_OPERATION_TYPES:
            return False, "Select a reviewable supplier operation type."
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            self._authorize(cursor, user_id)
            cursor.execute(
                """
                SELECT id, batch_id, sheet_name, section_hint, sheet_classification,
                       row_number, validation_status, normalized_values_json
                FROM LegacyImportRows
                WHERE id = %s
                LIMIT 1
                FOR UPDATE
                """,
                (row_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Staged row was not found.")
            if self._row_value(row, "validation_status", 6) in {
                STAGE_OUT_OF_SCOPE,
                STAGE_IGNORED_TOTAL,
            }:
                raise ValueError("Out-of-scope and total rows cannot be mapped as transactions.")
            if (
                self._row_value(row, "sheet_classification", 4) == "NEEDS_MAPPING"
                and int(self._row_value(row, "row_number", 5) or 0) == 0
            ):
                raise ValueError("Include this sheet explicitly before mapping its transaction rows.")

            if supplier_account_id:
                if not supplier_id:
                    raise ValueError("An existing account requires its supplier.")
                cursor.execute(
                    """
                    SELECT id
                    FROM SupplierAccounts
                    WHERE id = %s AND supplier_id = %s
                    LIMIT 1
                    """,
                    (supplier_account_id, supplier_id),
                )
                if not cursor.fetchone():
                    raise ValueError("The selected supplier account does not belong to the supplier.")

            existing_mapping = bool(supplier_id and (supplier_account_id or proposed_account_code.strip()))
            new_mapping = bool(proposed_supplier_name.strip() and proposed_account_code.strip())
            if not (existing_mapping or new_mapping):
                raise ValueError("Select an existing account or propose a supplier and account code.")
            if not proposed_reference_metal_type_id or not proposed_reference_purity:
                raise ValueError("A proposed account metal and reference purity are required.")
            normalized_values = self._row_value(row, "normalized_values_json", 7) or {}
            if isinstance(normalized_values, str):
                try:
                    normalized_values = json.loads(normalized_values)
                except (TypeError, ValueError):
                    normalized_values = {}
            requires_calculation_review = bool(normalized_values.get("requires_review"))
            validation_status = (
                "NEEDS_REVIEW"
                if requires_calculation_review and not accept_calculation_warning
                else "READY"
            )
            default_message = (
                "Mapping saved; Montant difference still requires explicit review."
                if validation_status == "NEEDS_REVIEW"
                else "Mapping reviewed; no supplier ledger operation published."
            )
            mapping_values = (
                proposed_operation_type,
                supplier_id,
                proposed_supplier_name.strip() or None,
                supplier_account_id,
                proposed_account_code.strip() or None,
                proposed_reference_metal_type_id,
                proposed_reference_purity,
            )
            if apply_to_section:
                section_message = (
                    validation_message.strip()
                    or "Section mapping saved; rows with Montant differences require explicit review."
                )
                cursor.execute(
                    """
                    UPDATE LegacyImportRows
                    SET proposed_operation_type = %s, proposed_supplier_id = %s,
                        proposed_supplier_name = %s, proposed_supplier_account_id = %s,
                        proposed_account_code = %s, proposed_reference_metal_type_id = %s,
                        proposed_reference_purity = %s,
                        proposed_client_id = NULL, proposed_client_name = NULL,
                        published_sale_id = NULL, published_payment_id = NULL,
                        validation_status = CASE
                            WHEN %s = FALSE
                             AND JSON_UNQUOTE(JSON_EXTRACT(normalized_values_json, '$.requires_review')) = 'true'
                            THEN 'NEEDS_REVIEW'
                            ELSE 'READY'
                        END,
                        validation_message = %s
                    WHERE batch_id = %s AND sheet_name = %s AND section_hint = %s
                      AND validation_status NOT IN ('OUT_OF_SCOPE', 'IGNORED_TOTAL')
                    """,
                    mapping_values
                    + (
                        bool(accept_calculation_warning),
                        section_message,
                        self._row_value(row, "batch_id", 1),
                        self._row_value(row, "sheet_name", 2),
                        self._row_value(row, "section_hint", 3),
                    ),
                )
                cursor.execute(
                    """
                    UPDATE LegacySupplierCreditRows
                    SET supplier_id = %s, supplier_account_id = %s,
                        supplier_name = %s, account_code = %s,
                        validation_status = CASE
                            WHEN %s = FALSE AND amount_difference IS NOT NULL
                             AND ABS(amount_difference) > 0.01
                            THEN 'NEEDS_REVIEW'
                            ELSE 'READY'
                        END,
                        validation_message = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE import_row_id IN (
                        SELECT id FROM LegacyImportRows
                        WHERE batch_id = %s AND sheet_name = %s AND section_hint = %s
                          AND validation_status NOT IN ('OUT_OF_SCOPE', 'IGNORED_TOTAL')
                    )
                    """,
                    (
                        supplier_id,
                        supplier_account_id,
                        proposed_supplier_name.strip() or None,
                        proposed_account_code.strip() or None,
                        bool(accept_calculation_warning),
                        section_message,
                        self._row_value(row, "batch_id", 1),
                        self._row_value(row, "sheet_name", 2),
                        self._row_value(row, "section_hint", 3),
                    ),
                )
            else:
                cursor.execute(
                    """
                    UPDATE LegacyImportRows
                    SET proposed_operation_type = %s, proposed_supplier_id = %s,
                        proposed_supplier_name = %s, proposed_supplier_account_id = %s,
                        proposed_account_code = %s, proposed_reference_metal_type_id = %s,
                        proposed_reference_purity = %s,
                        proposed_client_id = NULL, proposed_client_name = NULL,
                        published_sale_id = NULL, published_payment_id = NULL,
                        validation_status = %s,
                        validation_message = %s
                    WHERE id = %s
                    """,
                    mapping_values + (validation_status, validation_message.strip() or default_message, row_id),
                )
                cursor.execute(
                    """
                    UPDATE LegacySupplierCreditRows
                    SET supplier_id = %s, supplier_account_id = %s,
                        supplier_name = %s, account_code = %s,
                        input_purity = %s, validation_status = %s,
                        validation_message = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE import_row_id = %s
                    """,
                    (
                        supplier_id,
                        supplier_account_id,
                        proposed_supplier_name.strip() or None,
                        proposed_account_code.strip() or None,
                        proposed_reference_purity,
                        validation_status,
                        validation_message.strip() or default_message,
                        row_id,
                    ),
                )
            insert_supplier_audit(
                cursor,
                user_id,
                "[UPDATE] SUPPLIER_IMPORT_MAPPING",
                {
                    "batch_id": self._row_value(row, "batch_id", 1),
                    "row_id": row_id,
                    "apply_to_section": bool(apply_to_section),
                    "validation_status": validation_status,
                    "review_message": validation_message.strip() or default_message,
                },
            )
            conn.commit()
            if validation_status == "NEEDS_REVIEW":
                return True, "Mapping saved; calculation difference still needs review."
            return True, "Staged row mapping saved for review."
        except (PermissionError, ValueError) as exc:
            if conn:
                conn.rollback()
            return False, str(exc)
        except Exception as exc:
            if conn:
                conn.rollback()
            return False, f"Unable to save staged mapping: {exc}"
        finally:
            if conn:
                conn.close()
