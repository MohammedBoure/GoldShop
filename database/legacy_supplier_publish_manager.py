"""Reconciled publication of staged legacy supplier rows."""

from __future__ import annotations

import json
from collections import OrderedDict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, Iterable, Optional, Tuple

from .supplier_operation_manager import SupplierOperationManager
from .supplier_security import (
    SUPPLIER_IMPORT_PUBLISH,
    SUPPLIER_RECONCILIATION_OVERRIDE,
    insert_supplier_audit,
    require_supplier_permission,
)


PublishResult = Tuple[bool, str, Optional[Dict[str, Any]]]


class LegacySupplierPublishManager:
    """Publishes one reviewed import batch to supplier operations atomically."""

    PUBLISH_PERMISSION = SUPPLIER_IMPORT_PUBLISH
    OVERRIDE_PERMISSION = SUPPLIER_RECONCILIATION_OVERRIDE
    HISTORICAL_ROWS = "HISTORICAL_ROWS"
    OPENING_BALANCE = "OPENING_BALANCE"
    PUBLICATION_MODES = {HISTORICAL_ROWS, OPENING_BALANCE}
    HISTORICAL_OPERATION_TYPES = {
        "GOODS_RECEIPT",
        "LABOR_CHARGE",
        "CASH_PAYMENT",
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
    }
    WEIGHT_DEBIT_TYPES = {
        "METAL_PAYMENT",
        "METAL_FIXING_PAYMENT",
        "RETURN_TO_SUPPLIER",
    }
    WEIGHT_TOLERANCE = Decimal("0.001")
    MONEY_TOLERANCE = Decimal("0.01")
    ZERO = Decimal("0")

    def __init__(self, db_instance):
        self.db = db_instance
        self.operations = SupplierOperationManager(db_instance)

    @staticmethod
    def _row_value(row, key: str, position: int = 0):
        if isinstance(row, dict):
            return row.get(key)
        return row[position] if row else None

    @staticmethod
    def _json_values(value) -> Dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        try:
            return json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}

    @classmethod
    def _decimal(cls, value, name: str, default=ZERO) -> Decimal:
        if value is None or str(value).strip() == "":
            return Decimal(default)
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid staged numeric value for {name}.") from exc

    @classmethod
    def _weight(cls, value) -> Decimal:
        return cls._decimal(value, "weight").quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

    @classmethod
    def _money(cls, value) -> Decimal:
        return cls._decimal(value, "money").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @classmethod
    def _authorize(cls, cursor, user_id: int, permission_key: str) -> None:
        require_supplier_permission(cursor, user_id, permission_key)

    @staticmethod
    def _load_batch_and_rows(cursor, batch_id: int, for_update: bool = False):
        lock = " FOR UPDATE" if for_update else ""
        cursor.execute(
            f"""
            SELECT id, status, publication_mode, cutoff_date, published_at
            FROM LegacyImportBatches
            WHERE id = %s{lock}
            """,
            (batch_id,),
        )
        batch = cursor.fetchone()
        if not batch:
            raise ValueError("Legacy import batch was not found.")
        cursor.execute(
            f"""
            SELECT id, batch_id, sheet_name, sheet_classification, section_hint,
                   row_number, normalized_values_json, proposed_operation_type,
                   proposed_supplier_id, proposed_supplier_name,
                   proposed_supplier_account_id, proposed_account_code,
                   proposed_client_id, proposed_client_name,
                   proposed_reference_metal_type_id, proposed_reference_purity,
                   validation_status, validation_message, published_operation_id,
                   published_sale_id, published_payment_id
            FROM LegacyImportRows
            WHERE batch_id = %s
            ORDER BY sheet_name, section_hint, row_number, id{lock}
            """,
            (batch_id,),
        )
        return batch, cursor.fetchall()

    @staticmethod
    def _mapping_key(row: Dict[str, Any]) -> str:
        supplier = row.get("proposed_supplier_id") or f"NEW:{row.get('proposed_supplier_name') or ''}"
        account = row.get("proposed_supplier_account_id") or f"NEW:{row.get('proposed_account_code') or ''}"
        return f"{supplier}/{account}"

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

    @staticmethod
    def _json_report(report: Dict[str, Any]) -> str:
        return json.dumps(report, ensure_ascii=False, default=str, sort_keys=True)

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

    def _resolve_supplier(self, cursor, row: Dict[str, Any], supplier_cache: Dict[str, int]) -> int:
        if row.get("proposed_supplier_id"):
            cursor.execute(
                "SELECT id, is_active FROM Suppliers WHERE id = %s LIMIT 1 FOR UPDATE",
                (row["proposed_supplier_id"],),
            )
            stored = cursor.fetchone()
            if not stored or not bool(self._row_value(stored, "is_active", 1)):
                raise ValueError("Mapped supplier is unavailable or inactive.")
            return int(self._row_value(stored, "id", 0))
        supplier_name = str(row.get("proposed_supplier_name") or "").strip()
        key = supplier_name.casefold()
        if key in supplier_cache:
            return supplier_cache[key]
        cursor.execute(
            "SELECT id, is_active FROM Suppliers WHERE name = %s LIMIT 1 FOR UPDATE",
            (supplier_name,),
        )
        stored = cursor.fetchone()
        if stored:
            if not bool(self._row_value(stored, "is_active", 1)):
                raise ValueError("Mapped supplier name resolves to an inactive supplier.")
            supplier_id = int(self._row_value(stored, "id", 0))
        else:
            cursor.execute(
                "INSERT INTO Suppliers (name, base_metal_type_id) VALUES (%s, %s)",
                (supplier_name, row["proposed_reference_metal_type_id"]),
            )
            supplier_id = int(cursor.lastrowid)
        supplier_cache[key] = supplier_id
        return supplier_id

    def _resolve_account(
        self,
        cursor,
        row: Dict[str, Any],
        supplier_id: int,
        account_cache: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        if row.get("proposed_supplier_account_id"):
            account = self.operations._load_account(
                cursor, supplier_id, int(row["proposed_supplier_account_id"])
            )
            if int(account.get("reference_metal_type_id") or 0) != int(
                row.get("proposed_reference_metal_type_id") or 0
            ):
                raise ValueError("Reviewed metal mapping does not match the existing supplier account.")
            account_purity = self._decimal(account.get("reference_purity"), "account reference purity")
            proposed_purity = self._decimal(
                row.get("proposed_reference_purity"), "reviewed reference purity"
            )
            if abs(account_purity - proposed_purity) > self.WEIGHT_TOLERANCE:
                raise ValueError("Reviewed purity does not match the existing supplier account.")
            return account
        code = str(row.get("proposed_account_code") or "").strip().upper()
        key = f"{supplier_id}:{code}"
        if key in account_cache:
            return account_cache[key]
        cursor.execute(
            """
            SELECT id, supplier_id, code, name, account_type,
                   reference_metal_type_id, reference_purity, is_active
            FROM SupplierAccounts
            WHERE supplier_id = %s AND code = %s
            LIMIT 1
            FOR UPDATE
            """,
            (supplier_id, code),
        )
        stored = cursor.fetchone()
        if stored:
            account = stored if isinstance(stored, dict) else {
                "id": stored[0],
                "supplier_id": stored[1],
                "code": stored[2],
                "name": stored[3],
                "account_type": stored[4],
                "reference_metal_type_id": stored[5],
                "reference_purity": stored[6],
                "is_active": stored[7],
            }
        else:
            account_type = code if code in {"LOCAL", "IMPORT"} else "OTHER"
            cursor.execute(
                """
                INSERT INTO SupplierAccounts
                (
                    supplier_id, code, name, account_type,
                    reference_metal_type_id, reference_purity, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                """,
                (
                    supplier_id,
                    code,
                    code.title(),
                    account_type,
                    row["proposed_reference_metal_type_id"],
                    row["proposed_reference_purity"],
                ),
            )
            account = {
                "id": int(cursor.lastrowid),
                "supplier_id": supplier_id,
                "code": code,
                "name": code.title(),
                "account_type": account_type,
                "reference_metal_type_id": row["proposed_reference_metal_type_id"],
                "reference_purity": row["proposed_reference_purity"],
                "is_active": True,
            }
        if not bool(account.get("is_active", True)):
            raise ValueError("Mapped supplier account is inactive.")
        if int(account.get("reference_metal_type_id") or 0) != int(
            row.get("proposed_reference_metal_type_id") or 0
        ):
            raise ValueError("Reviewed metal mapping does not match the stored supplier account.")
        if abs(
            self._decimal(account.get("reference_purity"), "stored account purity")
            - self._decimal(row.get("proposed_reference_purity"), "reviewed account purity")
        ) > self.WEIGHT_TOLERANCE:
            raise ValueError("Reviewed purity does not match the stored supplier account.")
        account_cache[key] = account
        return account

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
