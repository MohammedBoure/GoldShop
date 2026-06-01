"""Row insertion helpers for legacy supplier import staging."""

from __future__ import annotations

from typing import Any, Dict, Optional


class LegacySupplierImportRowMixin:
    @classmethod
    def _insert_row(cls, cursor, batch_id: int, row: Dict[str, Any]) -> int:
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
                cls._row_identity(row),
                cls._json_payload(row.get("raw_values") or {}),
                cls._json_payload(row.get("normalized_values") or {}),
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
