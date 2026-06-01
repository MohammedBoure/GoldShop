"""Reconciliation calculations for legacy supplier publication."""

from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, Optional


class LegacySupplierPublishReconciliationMixin:
    @classmethod
    def _candidate_rows(cls, rows: Iterable[Dict[str, Any]]):
        accepted = []
        rejected = []
        out_of_scope = 0
        ignored_total = 0
        pending_mapping_sheets = 0
        for row in rows:
            classification = row.get("sheet_classification")
            status = row.get("validation_status")
            row_number = int(row.get("row_number") or 0)
            if classification == "OUT_OF_SCOPE" or status == "OUT_OF_SCOPE":
                out_of_scope += 1
                continue
            if status == "IGNORED_TOTAL":
                ignored_total += 1
                continue
            if row_number == 0 and classification == "NEEDS_MAPPING":
                pending_mapping_sheets += 1
                continue
            if (
                row.get("proposed_client_id")
                or str(row.get("proposed_client_name") or "").strip()
                or row.get("published_sale_id")
                or row.get("published_payment_id")
            ):
                rejected.append({"id": row.get("id"), "reason": "Client credit row is not publishable by supplier publisher."})
                continue
            if status != "READY":
                rejected.append({"id": row.get("id"), "reason": "Supplier row is not READY."})
                continue
            accepted.append(row)
        return accepted, rejected, out_of_scope, ignored_total, pending_mapping_sheets

    @classmethod
    def _row_totals(cls, row: Dict[str, Any], operation_type: Optional[str] = None) -> Dict[str, Decimal]:
        values = cls._json_values(row.get("normalized_values_json"))
        raw_weight = cls._weight(values.get("raw_weight"))
        labor_price = cls._money(values.get("labor_price_per_gram"))
        reference_purity = cls._decimal(row.get("proposed_reference_purity"), "reference_purity")
        if raw_weight > cls.ZERO and reference_purity <= cls.ZERO:
            raise ValueError("Mapped supplier account requires a positive reference purity.")
        input_purity = cls._decimal(values.get("input_purity"), "input_purity", reference_purity)
        normalized_weight = (
            (raw_weight * input_purity / reference_purity).quantize(
                Decimal("0.001"), rounding=ROUND_HALF_UP
            )
            if raw_weight > cls.ZERO
            else cls.ZERO.quantize(Decimal("0.001"))
        )
        accounted_weight = (
            cls.ZERO.quantize(Decimal("0.001"))
            if operation_type == "LABOR_CHARGE"
            else normalized_weight
        )
        expected_accounted = cls._weight(
            values.get("reviewed_accounted_weight", accounted_weight)
        )
        fixing_price = cls._money(
            values.get("fixing_price_per_gram", values.get("labor_price_per_gram"))
            if operation_type == "METAL_FIXING_PAYMENT"
            else values.get("fixing_price_per_gram")
        )
        calculated_labor = (
            cls.ZERO.quantize(Decimal("0.01"))
            if operation_type in cls.WEIGHT_DEBIT_TYPES or operation_type == "CASH_PAYMENT"
            else cls._money(raw_weight * labor_price)
        )
        calculated_fixing = (
            cls._money(accounted_weight * fixing_price)
            if operation_type == "METAL_FIXING_PAYMENT"
            else cls.ZERO.quantize(Decimal("0.01"))
        )
        if operation_type in {"METAL_PAYMENT", "RETURN_TO_SUPPLIER"}:
            money_amount = cls.ZERO.quantize(Decimal("0.01"))
        elif operation_type == "METAL_FIXING_PAYMENT":
            money_amount = cls._money(values.get("money_amount", calculated_fixing))
        else:
            money_amount = cls._money(values.get("money_amount", calculated_labor))
        comparison_amount = (
            calculated_fixing
            if operation_type == "METAL_FIXING_PAYMENT"
            else calculated_labor
        )
        compare_money = operation_type not in {"CASH_PAYMENT", "METAL_PAYMENT", "RETURN_TO_SUPPLIER"}
        money_difference = (
            money_amount - comparison_amount
            if compare_money
            else cls.ZERO.quantize(Decimal("0.01"))
        )
        weight_delta = (
            -accounted_weight if operation_type in cls.WEIGHT_DEBIT_TYPES else accounted_weight
        )
        money_delta = (
            -money_amount
            if operation_type == "CASH_PAYMENT"
            else money_amount
            if operation_type not in cls.WEIGHT_DEBIT_TYPES
            else cls.ZERO.quantize(Decimal("0.01"))
        )
        return {
            "raw_weight": raw_weight,
            "input_purity": input_purity,
            "accounted_weight": accounted_weight,
            "expected_accounted_weight": expected_accounted,
            "weight_difference": accounted_weight - expected_accounted,
            "calculated_labor_amount": calculated_labor,
            "fixing_price_per_gram": fixing_price,
            "calculated_fixing_amount": calculated_fixing,
            "money_amount": money_amount,
            "money_difference": money_difference,
            "weight_balance_delta": weight_delta,
            "money_balance_delta": money_delta,
        }

    @classmethod
    def _validate_mapping(cls, row: Dict[str, Any], publication_mode: str) -> Optional[str]:
        if not (row.get("proposed_supplier_id") or str(row.get("proposed_supplier_name") or "").strip()):
            return "Supplier mapping is missing."
        if not (
            row.get("proposed_supplier_account_id")
            or str(row.get("proposed_account_code") or "").strip()
        ):
            return "Supplier account mapping is missing."
        if not row.get("proposed_reference_metal_type_id") or not row.get("proposed_reference_purity"):
            return "Supplier account metal/purity mapping is missing."
        if publication_mode == cls.OPENING_BALANCE and row.get("proposed_operation_type") != "OPENING_BALANCE":
            return "Opening balance publication accepts only explicitly reviewed OPENING_BALANCE rows."
        if publication_mode == cls.HISTORICAL_ROWS and row.get("proposed_operation_type") == "OPENING_BALANCE":
            return "OPENING_BALANCE row cannot be mixed with HISTORICAL_ROWS publication."
        if publication_mode == cls.HISTORICAL_ROWS and row.get("proposed_operation_type") not in cls.HISTORICAL_OPERATION_TYPES:
            return "Historical row type is not publishable."
        return None

    @classmethod
    def _build_report(cls, batch, rows, publication_mode: str, cutoff_date=None) -> Dict[str, Any]:
        if publication_mode not in cls.PUBLICATION_MODES:
            raise ValueError("Select a supported publication mode.")
        if publication_mode == cls.OPENING_BALANCE and not cutoff_date:
            raise ValueError("Opening balance publication requires an explicit cutoff date.")
        if batch.get("status") == "PUBLISHED" or batch.get("published_at"):
            raise ValueError("This legacy batch is already published.")

        accepted, rejected, out_count, total_count, pending_mapping_count = cls._candidate_rows(rows)
        groups: Dict[str, Dict[str, Any]] = OrderedDict()
        tolerance_violations = []
        for row in accepted:
            mapping_error = cls._validate_mapping(row, publication_mode)
            if mapping_error:
                rejected.append({"id": row.get("id"), "reason": mapping_error})
                continue
            effective_type = (
                "OPENING_BALANCE"
                if publication_mode == cls.OPENING_BALANCE
                else row.get("proposed_operation_type")
            )
            totals = cls._row_totals(row, effective_type)
            key = cls._mapping_key(row)
            group = groups.get(key)
            if group and (
                group["reference_metal_type_id"] != row.get("proposed_reference_metal_type_id")
                or cls._decimal(group["reference_purity"], "group reference purity")
                != cls._decimal(row.get("proposed_reference_purity"), "row reference purity")
            ):
                rejected.append({"id": row.get("id"), "reason": "Rows in one account use conflicting metal/purity mappings."})
                continue
            group = groups.setdefault(
                key, {
                    "mapping_key": key,
                    "supplier_id": row.get("proposed_supplier_id"),
                    "supplier_name": row.get("proposed_supplier_name"),
                    "supplier_account_id": row.get("proposed_supplier_account_id"),
                    "account_code": row.get("proposed_account_code"),
                    "reference_metal_type_id": row.get("proposed_reference_metal_type_id"),
                    "reference_purity": str(row.get("proposed_reference_purity")),
                    "row_ids": [],
                    "raw_weight": cls.ZERO,
                    "accounted_weight": cls.ZERO,
                    "source_accounted_weight": cls.ZERO,
                    "money_amount": cls.ZERO,
                    "labor_amount": cls.ZERO,
                    "fixing_amount": cls.ZERO,
                    "money_difference": cls.ZERO,
                    "weight_difference": cls.ZERO,
                    "weight_balance_delta": cls.ZERO,
                    "money_balance_delta": cls.ZERO,
                },
            )
            group["row_ids"].append(row["id"])
            for field in (
                "raw_weight",
                "accounted_weight",
                "expected_accounted_weight",
                "money_amount",
                "calculated_labor_amount",
                "calculated_fixing_amount",
                "money_difference",
                "weight_difference",
                "weight_balance_delta",
                "money_balance_delta",
            ):
                target = {
                    "expected_accounted_weight": "source_accounted_weight",
                    "calculated_labor_amount": "labor_amount",
                    "calculated_fixing_amount": "fixing_amount",
                }.get(field, field)
                group[target] += totals[field]
            if abs(totals["weight_difference"]) > cls.WEIGHT_TOLERANCE:
                tolerance_violations.append(
                    f"Row {row['id']} weight difference {totals['weight_difference']:.3f} g exceeds tolerance."
                )
            if abs(totals["money_difference"]) > cls.MONEY_TOLERANCE:
                tolerance_violations.append(
                    f"Row {row['id']} money difference {totals['money_difference']:.2f} DA exceeds tolerance."
                )

        summary = {
            "raw_weight": sum((g["raw_weight"] for g in groups.values()), cls.ZERO),
            "accounted_weight": sum((g["accounted_weight"] for g in groups.values()), cls.ZERO),
            "source_accounted_weight": sum(
                (g["source_accounted_weight"] for g in groups.values()), cls.ZERO
            ),
            "money_amount": sum((g["money_amount"] for g in groups.values()), cls.ZERO),
            "labor_amount": sum((g["labor_amount"] for g in groups.values()), cls.ZERO),
            "fixing_amount": sum((g["fixing_amount"] for g in groups.values()), cls.ZERO),
            "money_difference": sum((g["money_difference"] for g in groups.values()), cls.ZERO),
            "weight_difference": sum((g["weight_difference"] for g in groups.values()), cls.ZERO),
            "weight_balance_delta": sum((g["weight_balance_delta"] for g in groups.values()), cls.ZERO),
            "money_balance_delta": sum((g["money_balance_delta"] for g in groups.values()), cls.ZERO),
        }
        return {
            "batch_id": batch["id"],
            "publication_mode": publication_mode,
            "cutoff_date": str(cutoff_date) if cutoff_date else None,
            "weight_tolerance": str(cls.WEIGHT_TOLERANCE),
            "money_tolerance": str(cls.MONEY_TOLERANCE),
            "accepted_row_count": sum(len(group["row_ids"]) for group in groups.values()),
            "rejected_row_count": len(rejected),
            "out_of_scope_row_count": out_count,
            "ignored_total_row_count": total_count,
            "pending_mapping_sheet_count": pending_mapping_count,
            "rejected_rows": rejected,
            "groups": list(groups.values()),
            "summary": summary,
            "tolerance_violations": tolerance_violations,
            "requires_override": bool(tolerance_violations),
            "can_publish_without_override": not rejected and not tolerance_violations and bool(groups),
        }
