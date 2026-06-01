"""Read-only preview queries for legacy supplier import staging."""

from __future__ import annotations

from typing import Optional


class LegacySupplierImportQueryMixin:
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
