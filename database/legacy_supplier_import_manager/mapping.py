"""Review mapping updates for legacy supplier import rows."""

from __future__ import annotations

import json
from typing import Optional, Tuple

from scripts.maintenance.analyze_supplier_workbook import (
    STAGE_IGNORED_TOTAL,
    STAGE_OUT_OF_SCOPE,
)
from ..supplier_security import insert_supplier_audit


class LegacySupplierImportMappingMixin:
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
