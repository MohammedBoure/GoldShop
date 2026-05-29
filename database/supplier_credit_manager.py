"""In-app supplier credit management without Excel imports."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, Optional

from .supplier_operation_manager import SupplierOperationManager
from .supplier_security import (
    SUPPLIER_CREDIT_CREATE,
    SUPPLIER_CREDIT_PUBLISH,
    SUPPLIER_CREDIT_UPDATE,
    insert_supplier_audit,
    require_supplier_permission,
)


class SupplierCreditManager:
    """Create, review, and publish supplier credit rows from the application UI."""

    SOURCE_KIND = "SUPPLIER_CREDIT"
    MANUAL_CHECKSUM = "manual-supplier-credit"
    VALID_STATUSES = {"NEEDS_REVIEW", "READY", "PUBLISHED", "INVALID"}
    VALID_OPERATION_TYPES = {"OPENING_BALANCE", "GOODS_RECEIPT", "LABOR_CHARGE"}
    VALID_LEDGER_DOMAINS = {
        "SUPPLIER",
        "TPE",
        "SCRAP_GOLD",
        "MERCHANDISE",
        "ASSET",
        "GENERAL",
        "UNKNOWN",
    }
    WEIGHT_QUANTUM = Decimal("0.001")
    MONEY_QUANTUM = Decimal("0.01")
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
    def _json_payload(payload: Any) -> str:
        return json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True)

    @classmethod
    def _decimal(cls, value, field_name: str, default=ZERO) -> Decimal:
        if value is None or str(value).strip() == "":
            return Decimal(default)
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"{field_name} must be numeric.") from exc

    @classmethod
    def _weight(cls, value, field_name: str) -> Decimal:
        weight = cls._decimal(value, field_name)
        if weight < cls.ZERO:
            raise ValueError(f"{field_name} cannot be negative.")
        return weight.quantize(cls.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP)

    @classmethod
    def _money(cls, value, field_name: str) -> Decimal:
        amount = cls._decimal(value, field_name)
        if amount < cls.ZERO:
            raise ValueError(f"{field_name} cannot be negative.")
        return amount.quantize(cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP)

    @staticmethod
    def _format_date(value):
        if value is None or value == "":
            return date.today().isoformat()
        if hasattr(value, "strftime"):
            return value.strftime("%Y-%m-%d")
        return str(value)[:10]

    @classmethod
    def _ledger_domain(cls, value) -> str:
        domain = str(value or "SUPPLIER").strip().upper()
        return domain if domain in cls.VALID_LEDGER_DOMAINS else "SUPPLIER"

    @classmethod
    def _status(cls, value) -> str:
        status = str(value or "NEEDS_REVIEW").strip().upper()
        return status if status in cls.VALID_STATUSES else "NEEDS_REVIEW"

    @classmethod
    def _operation_type(cls, value) -> str:
        operation_type = str(value or "OPENING_BALANCE").strip().upper()
        return operation_type if operation_type in cls.VALID_OPERATION_TYPES else "OPENING_BALANCE"

    @classmethod
    def _normalize_payload(cls, data: Dict[str, Any], *, status: str = "NEEDS_REVIEW") -> Dict[str, Any]:
        payload = dict(data or {})
        supplier_id = payload.get("supplier_id")
        supplier_account_id = payload.get("supplier_account_id")
        supplier_name = str(payload.get("supplier_name") or "").strip()
        account_code = str(payload.get("account_code") or "").strip().upper()
        if not supplier_id and not supplier_name:
            raise ValueError("supplier_id or supplier_name is required.")
        if not supplier_account_id and not account_code:
            raise ValueError("supplier_account_id or account_code is required.")

        raw_weight = cls._weight(payload.get("raw_weight"), "raw_weight")
        accounted_weight = cls._weight(payload.get("accounted_weight"), "accounted_weight")
        input_purity = cls._decimal(payload.get("input_purity"), "input_purity", cls.ZERO)
        labor_price = cls._money(payload.get("labor_price_per_gram"), "labor_price_per_gram")
        labor_amount = cls._money(payload.get("labor_amount"), "labor_amount")
        money_amount = cls._money(payload.get("money_amount"), "money_amount")
        if raw_weight <= cls.ZERO and accounted_weight <= cls.ZERO and money_amount <= cls.ZERO and labor_amount <= cls.ZERO:
            raise ValueError("Enter a supplier credit weight or money amount.")
        if raw_weight > cls.ZERO and input_purity <= cls.ZERO and accounted_weight <= cls.ZERO:
            raise ValueError("input_purity is required when raw_weight is used without accounted_weight.")
        if labor_amount <= cls.ZERO and raw_weight > cls.ZERO and labor_price > cls.ZERO:
            labor_amount = (raw_weight * labor_price).quantize(cls.MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        if money_amount <= cls.ZERO and labor_amount > cls.ZERO:
            money_amount = labor_amount

        normalized = {
            "supplier_id": int(supplier_id) if supplier_id else None,
            "supplier_account_id": int(supplier_account_id) if supplier_account_id else None,
            "supplier_name": supplier_name or None,
            "account_code": account_code or None,
            "operation_date": cls._format_date(payload.get("operation_date")),
            "operation_type": cls._operation_type(payload.get("operation_type")),
            "ledger_domain": cls._ledger_domain(payload.get("ledger_domain")),
            "article_description": str(payload.get("article_description") or "").strip() or None,
            "raw_weight": raw_weight,
            "input_purity": input_purity,
            "accounted_weight": accounted_weight,
            "labor_price_per_gram": labor_price,
            "labor_amount": labor_amount,
            "money_amount": money_amount,
            "observation": str(payload.get("observation") or "").strip() or None,
            "validation_status": cls._status(status),
        }
        return normalized

    @classmethod
    def _row_identity(cls, payload: Dict[str, Any]) -> str:
        seed = cls._json_payload({
            "supplier_id": payload.get("supplier_id"),
            "supplier_name": payload.get("supplier_name"),
            "supplier_account_id": payload.get("supplier_account_id"),
            "account_code": payload.get("account_code"),
            "operation_date": payload.get("operation_date"),
            "article_description": payload.get("article_description"),
            "created_at": datetime.now().isoformat(timespec="microseconds"),
        })
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()

    def get_or_create_manual_batch(self, user_id: Optional[int] = None) -> int:
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            batch_id = self._get_or_create_manual_batch(cursor, user_id)
            conn.commit()
            return batch_id

    def _get_or_create_manual_batch(self, cursor, user_id: Optional[int] = None) -> int:
        cursor.execute(
            """
            SELECT id
            FROM LegacyImportBatches
            WHERE import_domain = 'SUPPLIER_CREDIT' AND source_checksum = %s
            LIMIT 1
            """,
            (self.MANUAL_CHECKSUM,),
        )
        batch = cursor.fetchone()
        if batch:
            return int(self._row_value(batch, "id", 0))
        cursor.execute(
            """
            INSERT INTO LegacyImportBatches
            (
                source_file_name, source_checksum, import_domain,
                workbook_year, source_sheet_count, analyzed_by_user_id,
                status, total_rows, error_rows, scope_report_json
            )
            VALUES
            ('Crédit fournisseur manuel', %s, 'SUPPLIER_CREDIT', NULL, 0, %s,
             'STAGED', 0, 0, JSON_OBJECT('source', 'in_app'))
            """,
            (self.MANUAL_CHECKSUM, user_id),
        )
        return int(cursor.lastrowid)

    def create_supplier_credit_row(self, user_id: Optional[int] = None, **data) -> int:
        payload = self._normalize_payload(data, status=data.get("validation_status", "NEEDS_REVIEW"))
        identity = self._row_identity(payload)
        raw_json = self._json_payload({"source": "in_app", **data})
        normalized_json = self._json_payload({k: str(v) if isinstance(v, Decimal) else v for k, v in payload.items()})
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            require_supplier_permission(cursor, user_id, SUPPLIER_CREDIT_CREATE)
            batch_id = int(data.get("batch_id") or self._get_or_create_manual_batch(cursor, user_id))
            cursor.execute(
                """
                INSERT INTO LegacySupplierCreditRows
                (
                    batch_id, import_row_id, sheet_name, sheet_classification,
                    ledger_domain, section_hint, segment_start_column, row_number,
                    row_identity, supplier_id, supplier_account_id, supplier_name,
                    account_code, operation_date, article_description, raw_weight,
                    input_purity, accounted_weight, labor_price_per_gram,
                    labor_amount, money_amount, observation, raw_values_json,
                    normalized_values_json, validation_status, validation_message
                )
                VALUES
                (%s, NULL, 'Crédit fournisseur', 'SUPPLIER_CREDIT',
                 %s, 'IN_APP', NULL, 0, %s, %s, %s, %s, %s, %s, %s, %s,
                 %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    batch_id,
                    payload["ledger_domain"],
                    identity,
                    payload["supplier_id"],
                    payload["supplier_account_id"],
                    payload["supplier_name"],
                    payload["account_code"],
                    payload["operation_date"],
                    payload["article_description"],
                    str(payload["raw_weight"]),
                    str(payload["input_purity"]),
                    str(payload["accounted_weight"]),
                    str(payload["labor_price_per_gram"]),
                    str(payload["labor_amount"]),
                    str(payload["money_amount"]),
                    payload["observation"],
                    raw_json,
                    normalized_json,
                    payload["validation_status"],
                    "Crédit fournisseur créé depuis le programme.",
                ),
            )
            row_id = int(cursor.lastrowid)
            if user_id:
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[CREATE] SUPPLIER_CREDIT",
                    {"row_id": row_id, "batch_id": batch_id},
                )
            conn.commit()
            return row_id

    def list_supplier_credit_rows(
        self,
        *,
        supplier_id: Optional[int] = None,
        account_code: Optional[str] = None,
        status: Optional[str] = None,
        ledger_domain: Optional[str] = None,
        start_date=None,
        end_date=None,
        limit: int = 500,
    ):
        clauses = ["lsc.sheet_classification = 'SUPPLIER_CREDIT'"]
        params = []
        if supplier_id is not None:
            clauses.append("lsc.supplier_id = %s")
            params.append(int(supplier_id))
        if account_code:
            clauses.append("COALESCE(sa.code, lsc.account_code) = %s")
            params.append(str(account_code).strip().upper())
        if status:
            clauses.append("lsc.validation_status = %s")
            params.append(self._status(status))
        if ledger_domain:
            clauses.append("lsc.ledger_domain = %s")
            params.append(self._ledger_domain(ledger_domain))
        if start_date:
            clauses.append("lsc.operation_date >= %s")
            params.append(self._format_date(start_date))
        if end_date:
            clauses.append("lsc.operation_date <= %s")
            params.append(self._format_date(end_date))
        limit = max(1, min(int(limit or 500), 2000))
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                f"""
                SELECT lsc.*,
                       COALESCE(s.name, lsc.supplier_name) AS supplier_name,
                       COALESCE(sa.code, lsc.account_code) AS account_code,
                       JSON_UNQUOTE(JSON_EXTRACT(lsc.normalized_values_json, '$.operation_type')) AS operation_type
                FROM LegacySupplierCreditRows lsc
                LEFT JOIN Suppliers s ON s.id = lsc.supplier_id
                LEFT JOIN SupplierAccounts sa ON sa.id = lsc.supplier_account_id
                WHERE {' AND '.join(clauses)}
                ORDER BY lsc.operation_date DESC, lsc.id DESC
                LIMIT {limit}
                """,
                tuple(params),
            )
            return cursor.fetchall()

    def update_supplier_credit_row(self, row_id: int, user_id: Optional[int] = None, **data) -> bool:
        payload = self._normalize_payload(data, status=data.get("validation_status", "NEEDS_REVIEW"))
        normalized_json = self._json_payload({k: str(v) if isinstance(v, Decimal) else v for k, v in payload.items()})
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            require_supplier_permission(cursor, user_id, SUPPLIER_CREDIT_UPDATE)
            cursor.execute(
                """
                SELECT validation_status, published_operation_id
                FROM LegacySupplierCreditRows
                WHERE id = %s
                LIMIT 1
                """,
                (row_id,),
            )
            stored = cursor.fetchone()
            if not stored:
                return False
            if self._row_value(stored, "published_operation_id") or self._row_value(stored, "validation_status") == "PUBLISHED":
                raise ValueError("Published supplier credit cannot be edited directly.")
            cursor.execute(
                """
                UPDATE LegacySupplierCreditRows
                SET ledger_domain = %s, supplier_id = %s, supplier_account_id = %s,
                    supplier_name = %s, account_code = %s, operation_date = %s,
                    article_description = %s, raw_weight = %s, input_purity = %s,
                    accounted_weight = %s, labor_price_per_gram = %s,
                    labor_amount = %s, money_amount = %s, observation = %s,
                    normalized_values_json = %s, validation_status = %s,
                    validation_message = %s, updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (
                    payload["ledger_domain"],
                    payload["supplier_id"],
                    payload["supplier_account_id"],
                    payload["supplier_name"],
                    payload["account_code"],
                    payload["operation_date"],
                    payload["article_description"],
                    str(payload["raw_weight"]),
                    str(payload["input_purity"]),
                    str(payload["accounted_weight"]),
                    str(payload["labor_price_per_gram"]),
                    str(payload["labor_amount"]),
                    str(payload["money_amount"]),
                    payload["observation"],
                    normalized_json,
                    payload["validation_status"],
                    "Crédit fournisseur mis à jour depuis le programme.",
                    row_id,
                ),
            )
            if user_id:
                insert_supplier_audit(
                    cursor,
                    user_id,
                    "[UPDATE] SUPPLIER_CREDIT",
                    {"row_id": row_id, "validation_status": payload["validation_status"]},
                )
            conn.commit()
            return cursor.rowcount > 0

    def mark_supplier_credit_ready(self, row_id: int, user_id: Optional[int] = None) -> bool:
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            require_supplier_permission(cursor, user_id, SUPPLIER_CREDIT_UPDATE)
            cursor.execute(
                """
                UPDATE LegacySupplierCreditRows
                SET validation_status = 'READY',
                    validation_message = 'Crédit fournisseur prêt à publier.',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                  AND published_operation_id IS NULL
                  AND validation_status <> 'PUBLISHED'
                """,
                (row_id,),
            )
            if user_id:
                insert_supplier_audit(cursor, user_id, "[READY] SUPPLIER_CREDIT", {"row_id": row_id})
            conn.commit()
            return cursor.rowcount > 0

    def _resolve_supplier(self, cursor, row: Dict[str, Any]) -> int:
        supplier_id = self._row_value(row, "supplier_id")
        if supplier_id:
            cursor.execute(
                "SELECT id, is_active FROM Suppliers WHERE id = %s LIMIT 1 FOR UPDATE",
                (supplier_id,),
            )
            stored = cursor.fetchone()
            if not stored or not bool(self._row_value(stored, "is_active", 1)):
                raise ValueError("Supplier is unavailable or inactive.")
            return int(self._row_value(stored, "id", 0))
        supplier_name = str(self._row_value(row, "supplier_name") or "").strip()
        if not supplier_name:
            raise ValueError("Supplier is required before publishing.")
        cursor.execute(
            "SELECT id, is_active FROM Suppliers WHERE name = %s LIMIT 1 FOR UPDATE",
            (supplier_name,),
        )
        stored = cursor.fetchone()
        if stored:
            if not bool(self._row_value(stored, "is_active", 1)):
                raise ValueError("Supplier name resolves to an inactive supplier.")
            return int(self._row_value(stored, "id", 0))
        cursor.execute("INSERT INTO Suppliers (name) VALUES (%s)", (supplier_name,))
        return int(cursor.lastrowid)

    def _resolve_account(self, cursor, row: Dict[str, Any], supplier_id: int) -> Dict[str, Any]:
        account_id = self._row_value(row, "supplier_account_id")
        if account_id:
            return self.operations._load_account(cursor, supplier_id, int(account_id))
        code = str(self._row_value(row, "account_code") or "").strip().upper()
        if not code:
            raise ValueError("Supplier account is required before publishing.")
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
        account = cursor.fetchone()
        if account:
            if not bool(self._row_value(account, "is_active", 7)):
                raise ValueError("Supplier account is inactive.")
            return account if isinstance(account, dict) else {
                "id": account[0],
                "supplier_id": account[1],
                "code": account[2],
                "name": account[3],
                "account_type": account[4],
                "reference_metal_type_id": account[5],
                "reference_purity": account[6],
                "is_active": account[7],
            }
        raw_weight = self._decimal(self._row_value(row, "raw_weight"), "raw_weight")
        accounted_weight = self._decimal(self._row_value(row, "accounted_weight"), "accounted_weight")
        if raw_weight > self.ZERO or accounted_weight > self.ZERO:
            raise ValueError("Create the supplier account with metal/purity before publishing weighted credit.")
        cursor.execute(
            """
            INSERT INTO SupplierAccounts
            (supplier_id, code, name, account_type, is_active)
            VALUES (%s, %s, %s, 'OTHER', TRUE)
            """,
            (supplier_id, code, code.title()),
        )
        return {
            "id": int(cursor.lastrowid),
            "supplier_id": supplier_id,
            "code": code,
            "name": code.title(),
            "account_type": "OTHER",
            "reference_metal_type_id": None,
            "reference_purity": None,
            "is_active": True,
        }

    def _operation_line(self, row: Dict[str, Any], account: Dict[str, Any]) -> Dict[str, Any]:
        accounted_weight = self._weight(self._row_value(row, "accounted_weight"), "accounted_weight")
        raw_weight = self._weight(self._row_value(row, "raw_weight"), "raw_weight")
        if accounted_weight > self.ZERO:
            line_weight = accounted_weight
            line_purity = account.get("reference_purity") or self._row_value(row, "input_purity") or 0
        else:
            line_weight = raw_weight
            line_purity = self._row_value(row, "input_purity") or account.get("reference_purity") or 0
        money_amount = self._money(
            self._row_value(row, "money_amount") or self._row_value(row, "labor_amount"),
            "money_amount",
        )
        return {
            "item_description": self._row_value(row, "article_description") or "Crédit fournisseur",
            "raw_weight": line_weight,
            "input_purity": line_purity,
            "labor_price_per_gram": self._row_value(row, "labor_price_per_gram") or 0,
            "money_amount": money_amount,
            "source_row_reference": f"SupplierCreditRows:{self._row_value(row, 'id')}",
            "notes": self._row_value(row, "observation"),
        }

    def publish_supplier_credit_row(self, row_id: int, user_id: int):
        if not user_id:
            return False, "An authenticated user is required.", None
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            require_supplier_permission(cursor, user_id, SUPPLIER_CREDIT_PUBLISH)
            cursor.execute(
                """
                SELECT *
                FROM LegacySupplierCreditRows
                WHERE id = %s
                LIMIT 1
                FOR UPDATE
                """,
                (row_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Supplier credit row was not found.")
            if self._row_value(row, "published_operation_id") or self._row_value(row, "validation_status") == "PUBLISHED":
                raise ValueError("Supplier credit row is already published.")
            if self._row_value(row, "validation_status") != "READY":
                raise ValueError("Mark supplier credit ready before publishing.")
            supplier_id = self._resolve_supplier(cursor, row)
            account = self._resolve_account(cursor, row, supplier_id)
            line = self.operations._prepare_line(
                self._operation_line(row, account),
                account,
                "OPENING_BALANCE",
            )
            description = self._row_value(row, "article_description") or "Crédit fournisseur"
            operation_id = self.operations._insert_operation(
                cursor,
                supplier_id,
                int(account["id"]),
                "OPENING_BALANCE",
                "POSTED",
                user_id,
                self._row_value(row, "operation_date"),
                description,
                self.SOURCE_KIND,
                self._row_value(row, "batch_id"),
            )
            operation = {
                "id": operation_id,
                "supplier_id": supplier_id,
                "supplier_account_id": int(account["id"]),
                "operation_type": "OPENING_BALANCE",
                "operation_date": self._row_value(row, "operation_date"),
                "description": description,
            }
            self.operations._insert_line(cursor, operation_id, line)
            self.operations._post_lines(cursor, operation, account, [line])
            cursor.execute(
                """
                UPDATE LegacySupplierCreditRows
                SET supplier_id = %s, supplier_account_id = %s,
                    published_operation_id = %s,
                    validation_status = 'PUBLISHED',
                    validation_message = 'Publié comme crédit fournisseur.',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s AND published_operation_id IS NULL
                """,
                (supplier_id, int(account["id"]), operation_id, row_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Supplier credit row could not be marked as published.")
            insert_supplier_audit(
                cursor,
                user_id,
                "[PUBLISH] SUPPLIER_CREDIT",
                {
                    "row_id": row_id,
                    "supplier_id": supplier_id,
                    "supplier_account_id": int(account["id"]),
                    "operation_id": operation_id,
                    "source_kind": self.SOURCE_KIND,
                },
            )
            conn.commit()
            return True, "Crédit fournisseur publié.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            return False, str(exc), None
        finally:
            if conn:
                conn.close()
