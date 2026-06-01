"""Publication workflows for legacy supplier import batches."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Dict

from ..supplier_security import insert_supplier_audit


class LegacySupplierPublishWorkflowMixin:
    def get_reconciliation_report(
        self, batch_id: int, user_id: int, publication_mode: str, cutoff_date=None
    ) -> PublishResult:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                self._authorize(cursor, user_id, self.PUBLISH_PERMISSION)
                batch, rows = self._load_batch_and_rows(cursor, batch_id)
                report = self._build_report(batch, rows, publication_mode, cutoff_date)
                return True, "Reconciliation report prepared.", report
        except (PermissionError, ValueError) as exc:
            return False, str(exc), None
        except Exception as exc:
            return False, f"Unable to reconcile legacy batch: {exc}", None

    def publish_batch(
        self,
        batch_id: int,
        user_id: int,
        publication_mode: str,
        *,
        cutoff_date=None,
        override_reason: str = "",
    ) -> PublishResult:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            self._authorize(cursor, user_id, self.PUBLISH_PERMISSION)
            batch, rows = self._load_batch_and_rows(cursor, batch_id, for_update=True)
            report = self._build_report(batch, rows, publication_mode, cutoff_date)
            if report["rejected_rows"]:
                raise ValueError("Batch contains supplier rows that are not mapped and READY.")
            if not report["groups"]:
                raise ValueError("Batch contains no publishable supplier rows.")
            override_by_user_id = None
            if report["tolerance_violations"]:
                if not str(override_reason or "").strip():
                    raise ValueError("Reconciliation exceeds tolerance; an authorized override reason is required.")
                self._authorize(cursor, user_id, self.OVERRIDE_PERMISSION)
                override_by_user_id = user_id

            accepted, _rejected, _out, _total, _pending = self._candidate_rows(rows)
            supplier_cache: Dict[str, int] = {}
            account_cache: Dict[str, Dict[str, Any]] = {}
            row_operations: Dict[int, int] = {}
            grouped_rows: Dict[str, list] = OrderedDict()
            for row in accepted:
                grouped_rows.setdefault(self._mapping_key(row), []).append(row)

            for source_rows in grouped_rows.values():
                representative = source_rows[0]
                supplier_id = self._resolve_supplier(cursor, representative, supplier_cache)
                account = self._resolve_account(cursor, representative, supplier_id, account_cache)
                if publication_mode == self.OPENING_BALANCE:
                    operation_id = self._post_operation(
                        cursor,
                        representative,
                        supplier_id,
                        account,
                        batch_id,
                        user_id,
                        "OPENING_BALANCE",
                        source_rows,
                        operation_date=cutoff_date,
                    )
                    for row in source_rows:
                        row_operations[row["id"]] = operation_id
                else:
                    for row in source_rows:
                        operation_id = self._post_operation(
                            cursor,
                            row,
                            supplier_id,
                            account,
                            batch_id,
                            user_id,
                            row["proposed_operation_type"],
                            [row],
                            operation_date=self._json_values(
                                row.get("normalized_values_json")
                            ).get("operation_date"),
                        )
                        row_operations[row["id"]] = operation_id

            for row_id, operation_id in row_operations.items():
                cursor.execute(
                    "UPDATE LegacyImportRows SET published_operation_id = %s WHERE id = %s",
                    (operation_id, row_id),
                )
                cursor.execute(
                    """
                    UPDATE LegacySupplierCreditRows
                    SET published_operation_id = %s,
                        validation_status = 'PUBLISHED',
                        validation_message = 'Published as supplier operation.',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE import_row_id = %s
                    """,
                    (operation_id, row_id),
                )
            cursor.execute(
                """
                UPDATE LegacyImportBatches
                SET status = 'PUBLISHED', publication_mode = %s, cutoff_date = %s,
                    reconciliation_report_json = %s, published_at = CURRENT_TIMESTAMP,
                    published_by_user_id = %s, override_reason = %s,
                    override_by_user_id = %s
                WHERE id = %s AND status <> 'PUBLISHED'
                """,
                (
                    publication_mode,
                    cutoff_date,
                    self._json_report(report),
                    user_id,
                    str(override_reason or "").strip() or None,
                    override_by_user_id,
                    batch_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("This legacy batch is already published.")
            insert_supplier_audit(
                cursor,
                user_id,
                "[PUBLISH] SUPPLIER_IMPORT",
                {
                    "batch_id": batch_id,
                    "publication_mode": publication_mode,
                    "published_operation_ids": sorted(set(row_operations.values())),
                    "accepted_row_count": report["accepted_row_count"],
                },
            )
            if override_by_user_id:
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[OVERRIDE] SUPPLIER_RECONCILIATION",
                    {
                        "batch_id": batch_id,
                        "reason": str(override_reason).strip(),
                        "tolerance_violations": report["tolerance_violations"],
                    },
                )
            conn.commit()
            return True, "Legacy supplier batch published after reconciliation.", report
        except (PermissionError, ValueError) as exc:
            if conn:
                conn.rollback()
            return False, str(exc), None
        except Exception as exc:
            if conn:
                conn.rollback()
            return False, f"Legacy supplier publication failed: {exc}", None
        finally:
            if conn:
                conn.close()
