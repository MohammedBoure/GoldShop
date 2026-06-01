"""Supplier operation posting for legacy supplier publication."""

from __future__ import annotations

from decimal import ROUND_HALF_UP
from typing import Any, Dict, Iterable


class LegacySupplierPublishPostingMixin:
    def _post_operation(
        self,
        cursor,
        row: Dict[str, Any],
        supplier_id: int,
        account: Dict[str, Any],
        batch_id: int,
        user_id: int,
        operation_type: str,
        source_rows: Iterable[Dict[str, Any]],
        operation_date=None,
    ) -> int:
        source_rows = list(source_rows)
        description = f"Legacy supplier import batch {batch_id}"
        operation_id = self.operations._insert_operation(
            cursor,
            supplier_id,
            account["id"],
            operation_type,
            "POSTED",
            user_id,
            operation_date,
            description,
            "LEGACY_IMPORT",
            batch_id,
        )
        operation = {
            "id": operation_id,
            "supplier_id": supplier_id,
            "supplier_account_id": account["id"],
            "operation_type": operation_type,
            "operation_date": operation_date,
            "description": description,
        }
        if operation_type in {
            "CASH_PAYMENT",
            "METAL_PAYMENT",
            "METAL_FIXING_PAYMENT",
            "RETURN_TO_SUPPLIER",
        }:
            item = source_rows[0]
            values = self._json_values(item.get("normalized_values_json"))
            totals = self._row_totals(item, operation_type)
            source_reference = f"LegacyImportRows:{item['id']}"
            line = self.operations._payment_line(
                operation_type,
                item_description=item.get("sheet_name"),
                raw_weight=totals["raw_weight"],
                accounted_weight=totals["accounted_weight"],
                input_purity=totals["input_purity"],
                fixing_price=totals["fixing_price_per_gram"],
                money_amount=totals["money_amount"],
                currency_id=self.operations.BASE_CURRENCY_ID if totals["money_amount"] else None,
                notes=values.get("notes"),
                source_reference=source_reference,
            )
            line["input_metal_type_id"] = item["proposed_reference_metal_type_id"]
            self.operations._insert_line(cursor, operation_id, line)
            if operation_type == "CASH_PAYMENT":
                self.operations._insert_money_debit(
                    cursor, operation, line, "LEGACY_PAYMENT_CASH"
                )
            else:
                self.operations._insert_metal_debit(
                    cursor, operation, account, line, f"LEGACY_{operation_type}"
                )
                assay_difference = (
                    totals["accounted_weight"] - totals["raw_weight"]
                ).quantize(self.WEIGHT_TOLERANCE, rounding=ROUND_HALF_UP)
                if operation_type in {"METAL_PAYMENT", "RETURN_TO_SUPPLIER"} and assay_difference:
                    adjustment = self.operations._payment_line(
                        "ASSAY_ADJUSTMENT",
                        item_description="Legacy reviewed purity conversion difference",
                        raw_weight=totals["raw_weight"],
                        input_purity=totals["input_purity"],
                        notes=values.get("notes"),
                        source_reference=source_reference,
                    )
                    adjustment["accounted_weight"] = assay_difference
                    self.operations._insert_line(cursor, operation_id, adjustment)
            return operation_id

        prepared_lines = []
        if operation_type == "OPENING_BALANCE":
            raw_weight = sum(
                (self._row_totals(item, "OPENING_BALANCE")["accounted_weight"] for item in source_rows),
                self.ZERO,
            )
            money_amount = sum(
                (self._row_totals(item, "OPENING_BALANCE")["money_amount"] for item in source_rows),
                self.ZERO,
            )
            source_reference = f"LegacyImportBatch:{batch_id}:{account['id']}"
            line_payloads = [{
                "item_description": "Legacy reviewed opening balance",
                "input_metal_type_id": account["reference_metal_type_id"],
                "input_purity": account["reference_purity"],
                "raw_weight": raw_weight,
                "labor_price_per_gram": 0,
                "money_amount": money_amount,
                "source_row_reference": source_reference,
                "notes": "Source transaction detail retained in staging.",
            }]
        else:
            line_payloads = []
            for item in source_rows:
                values = self._json_values(item.get("normalized_values_json"))
                line_payloads.append({
                    "item_description": item.get("sheet_name"),
                    "input_metal_type_id": item["proposed_reference_metal_type_id"],
                    "input_purity": values.get("input_purity") or item["proposed_reference_purity"],
                    "raw_weight": values.get("raw_weight", 0),
                    "labor_price_per_gram": values.get("labor_price_per_gram", 0),
                    "money_amount": values.get(
                        "money_amount", values.get("calculated_labor_amount", 0)
                    ),
                    "source_row_reference": f"LegacyImportRows:{item['id']}",
                    "notes": values.get("notes"),
                })
        for payload in line_payloads:
            line = self.operations._prepare_line(payload, account, operation_type)
            self.operations._insert_line(cursor, operation_id, line)
            prepared_lines.append(line)
        self.operations._post_lines(cursor, operation, account, prepared_lines)
        return operation_id
