"""Workbook staging workflow for legacy supplier imports."""

from __future__ import annotations

from pathlib import Path

from ..supplier_security import insert_supplier_audit


class LegacySupplierImportStagingMixin:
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
