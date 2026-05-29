"""Manual client credit management."""

from __future__ import annotations

import logging
import json
import hashlib
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from .credit_security import (
    CLIENT_CREDIT_CREATE,
    CLIENT_CREDIT_PUBLISH,
    CLIENT_CREDIT_UPDATE,
    require_credit_permission,
)


class ClientCreditManager:
    LEGACY_SOURCE = "LEGACY_CLIENT_CREDIT"

    def __init__(self, db_instance):
        self.db = db_instance

    @staticmethod
    def _decimal(value, field_name: str) -> Decimal:
        try:
            amount = Decimal(str(value or 0))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {field_name}.") from exc
        if amount < 0:
            raise ValueError(f"{field_name} must be positive or zero.")
        return amount

    @staticmethod
    def _row_value(row, key: str, position: int = 0):
        if isinstance(row, dict):
            return row.get(key)
        return row[position] if row else None

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def _json_payload(payload: Any) -> str:
        return json.dumps(payload or {}, ensure_ascii=False, default=str, sort_keys=True)

    @staticmethod
    def _json_object(payload: Any) -> Dict[str, Any]:
        if isinstance(payload, dict):
            return dict(payload)
        if not payload:
            return {}
        try:
            parsed = json.loads(payload)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    @classmethod
    def _normalized_payload(cls, row: Dict[str, Any], existing: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        payload = dict(existing or cls._json_object(row.get("normalized_values")) or {})
        for key in ("inventory_id", "inventory_label", "inventory_barcode", "inventory_item_type"):
            if key in row:
                value = row.get(key)
                if key == "inventory_id" and value in (None, "", 0, "0"):
                    payload.pop(key, None)
                elif value not in (None, ""):
                    payload[key] = value
        return payload

    @classmethod
    def _with_normalized_values(cls, row: Dict[str, Any]) -> Dict[str, Any]:
        data = dict(row or {})
        normalized = cls._json_object(data.get("normalized_values_json"))
        data["normalized_values"] = normalized
        for key in (
            "inventory_id",
            "inventory_label",
            "inventory_barcode",
            "inventory_item_type",
            "price_per_gram_da",
            "paid_weight_g",
            "remaining_weight_g",
        ):
            if key in normalized and key not in data:
                data[key] = normalized.get(key)
        return data

    @classmethod
    def _with_live_published_balance(cls, row: Dict[str, Any]) -> Dict[str, Any]:
        data = cls._with_normalized_values(row)
        if not data.get("published_sale_id"):
            return data

        live_final = data.get("live_final_amount_da")
        live_paid = data.get("live_paid_amount_da")
        live_paid_weight = data.get("live_paid_weight_g")
        live_remaining_weight = data.get("live_remaining_weight_g")
        live_total_weight = data.get("live_total_weight_g")
        if live_final is None and live_paid is None and live_remaining_weight is None:
            return data

        final_amount = cls._money(cls._decimal(live_final, "published credit total"))
        paid_amount = cls._money(cls._decimal(live_paid, "published credit paid amount"))
        remaining_amount = cls._money(max(final_amount - paid_amount, Decimal("0")))
        remaining_weight = cls._weight(cls._decimal(live_remaining_weight, "published credit remaining weight"))
        paid_weight = cls._weight(cls._decimal(live_paid_weight, "published credit paid weight"))
        total_weight = cls._weight(cls._decimal(live_total_weight, "published credit total weight"))

        data["amount_da"] = str(final_amount)
        data["paid_amount_da"] = str(paid_amount)
        data["remaining_amount_da"] = str(remaining_amount)
        data["weight_g"] = str(total_weight)
        data["paid_weight_g"] = str(paid_weight)
        data["remaining_weight_g"] = str(remaining_weight)
        data["payment_status"] = data.get("live_payment_status") or data.get("payment_status")

        normalized = dict(data.get("normalized_values") or {})
        normalized.update({
            "amount_da": str(final_amount),
            "paid_amount_da": str(paid_amount),
            "remaining_amount_da": str(remaining_amount),
            "weight_g": str(total_weight),
            "paid_weight_g": str(paid_weight),
            "remaining_weight_g": str(remaining_weight),
        })
        if total_weight > 0 and final_amount > 0:
            normalized["price_per_gram_da"] = str(cls._money(final_amount / total_weight))
        data["normalized_values"] = normalized
        for key in (
            "live_final_amount_da",
            "live_paid_amount_da",
            "live_paid_weight_g",
            "live_remaining_weight_g",
            "live_total_weight_g",
            "live_payment_status",
        ):
            data.pop(key, None)
        return data

    @staticmethod
    def _row_identity(row: Dict[str, Any]) -> str:
        identity = "{client}\x1f{date}\x1f{ref}\x1f{row}".format(
            client=row.get("client_id") or row.get("client_name") or row.get("Nom") or "",
            date=row.get("credit_date") or row.get("Dates") or "",
            ref=(
                row.get("source_ref")
                or row.get("legacy_source_ref")
                or row.get("NO")
                or row.get("object_description")
                or row.get("Objets")
                or ""
            ),
            row=row.get("row_number") or "",
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    @staticmethod
    def _format_date(value) -> str:
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(value, date):
            return value.strftime("%Y-%m-%d 00:00:00")
        if value:
            return str(value)
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _weight(value: Decimal) -> Decimal:
        return Decimal(value).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _money(value: Decimal) -> Decimal:
        return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @classmethod
    def _price_per_gram(cls, amount: Decimal, weight: Decimal, fallback=None) -> Decimal:
        fallback_price = cls._decimal(fallback, "credit price per gram") if fallback not in (None, "") else Decimal("0")
        if fallback_price > 0:
            return fallback_price
        if amount > 0 and weight > 0:
            return cls._money(amount / weight)
        return Decimal("0")

    @classmethod
    def _credit_balance(
        cls,
        *,
        amount: Decimal,
        weight: Decimal,
        paid_amount: Decimal,
        paid_weight: Optional[Decimal] = None,
        remaining_amount: Optional[Decimal] = None,
        remaining_weight: Optional[Decimal] = None,
        price_per_gram: Optional[Decimal] = None,
    ) -> Dict[str, Decimal]:
        price = cls._price_per_gram(amount, weight, price_per_gram)
        remaining_amount = (
            cls._money(max(amount - paid_amount, Decimal("0")))
            if remaining_amount is None
            else cls._money(max(remaining_amount, Decimal("0")))
        )
        if paid_weight is None:
            paid_weight = (
                cls._weight(paid_amount / price)
                if price > 0 and paid_amount > 0
                else Decimal("0.000")
            )
        else:
            paid_weight = cls._weight(max(paid_weight, Decimal("0")))

        if remaining_weight is None:
            if price > 0 and remaining_amount > 0:
                remaining_weight = cls._weight(remaining_amount / price)
            else:
                remaining_weight = cls._weight(max(weight - paid_weight, Decimal("0")))
        else:
            remaining_weight = cls._weight(max(remaining_weight, Decimal("0")))

        if weight > 0:
            paid_weight = min(paid_weight, cls._weight(weight))
            remaining_weight = min(remaining_weight, cls._weight(weight))
        return {
            "price_per_gram": price,
            "paid_weight": paid_weight,
            "remaining_amount": remaining_amount,
            "remaining_weight": remaining_weight,
        }

    def create_credit(
        self,
        client_id: int,
        *,
        amount_da=0,
        weight_g=0,
        paid_amount_da=0,
        paid_weight_g=0,
        credit_date=None,
        source_ref: str = "",
        description: str = "",
        import_batch_id: Optional[int] = None,
        import_row_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> int:
        amount = self._decimal(amount_da, "credit amount")
        weight = self._decimal(weight_g, "credit weight")
        paid_amount = self._decimal(paid_amount_da, "paid credit amount")
        raw_paid_weight = self._decimal(paid_weight_g, "paid credit weight")
        if paid_amount > amount and amount > 0:
            raise ValueError("paid credit amount cannot exceed credit amount.")
        if raw_paid_weight > weight and weight > 0:
            raise ValueError("paid credit weight cannot exceed credit weight.")
        if amount <= 0 and weight <= 0:
            raise ValueError("Enter a DA amount or gold weight for the client credit.")
        if not client_id:
            raise ValueError("A client is required.")
        balance = self._credit_balance(
            amount=amount,
            weight=weight,
            paid_amount=paid_amount,
            paid_weight=raw_paid_weight if raw_paid_weight > 0 else None,
        )
        paid_weight = balance["paid_weight"]
        remaining_weight = balance["remaining_weight"]
        if (amount > 0 and paid_amount >= amount) and remaining_weight <= 0:
            payment_status = "Paid"
        elif paid_amount > 0 or paid_weight > 0:
            payment_status = "Partial"
        else:
            payment_status = "Unpaid"
        source_ref_text = self._text(source_ref)
        description_text = self._text(description)

        with self.db.get_db_connection() as conn:
            cursor = conn.cursor()
            require_credit_permission(cursor, user_id, CLIENT_CREDIT_CREATE)
            cursor.execute(
                """
                INSERT INTO Sales
                (
                    client_id, sale_date, currency_id,
                    total_weight, total_cost, total_amount, discount, total_facon,
                    final_amount, paid_amount, paid_weight, remaining_weight,
                    payment_status, source_type, legacy_import_batch_id,
                    legacy_import_row_id, legacy_source_ref,
                    legacy_description, legacy_imported_at
                )
                VALUES
                (%s, %s, 1, %s, 0, %s, 0, %s, %s, %s, %s, %s,
                 %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    int(client_id),
                    self._format_date(credit_date),
                    str(weight),
                    str(amount),
                    str(amount),
                    str(amount),
                    str(paid_amount),
                    str(paid_weight),
                    str(remaining_weight),
                    payment_status,
                    self.LEGACY_SOURCE,
                    import_batch_id,
                    import_row_id,
                    source_ref_text or None,
                    description_text or "Credit client manuel",
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def get_or_create_manual_batch(self, user_id: Optional[int] = None) -> int:
        """Return the reusable in-app batch used for manually managed client credits."""
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            checksum = "manual-client-credit"
            cursor.execute(
                """
                SELECT id
                FROM LegacyImportBatches
                WHERE import_domain = 'CLIENT_CREDIT' AND source_checksum = %s
                LIMIT 1
                """,
                (checksum,),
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
                ('Crédit client manuel', %s, 'CLIENT_CREDIT', NULL, 0, %s,
                 'STAGED', 0, 0, JSON_OBJECT('source', 'in_app'))
                """,
                (checksum, user_id),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def stage_credit_rows(
        self,
        batch_id: int,
        rows: List[Dict[str, Any]],
        *,
        replace: bool = False,
        user_id: Optional[int] = None,
    ) -> int:
        """Store reviewed client credit rows before publishing them to Sales."""
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()
            require_credit_permission(cursor, user_id, CLIENT_CREDIT_CREATE)
            if replace:
                cursor.execute("DELETE FROM LegacyClientCreditRows WHERE batch_id = %s", (batch_id,))
            count = 0
            for row in rows:
                self._insert_staged_credit_row(cursor, batch_id, row)
                count += 1
            conn.commit()
            return count
        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    @classmethod
    def _insert_staged_credit_row(cls, cursor, batch_id: int, row: Dict[str, Any]) -> int:
        row = dict(row)
        if not row.get("row_identity") and not row.get("import_row_id") and not row.get("row_number"):
            identity_seed = cls._json_payload(row) + "\x1f" + datetime.now().isoformat(timespec="microseconds")
            row["row_identity"] = hashlib.sha256(identity_seed.encode("utf-8")).hexdigest()
        amount = cls._decimal(row.get("amount_da") or row.get("Prix"), "credit amount")
        paid = cls._decimal(row.get("paid_amount_da") or row.get("Vers"), "paid credit amount")
        weight = cls._decimal(row.get("weight_g") or row.get("Poids"), "credit weight")
        remaining = row.get("remaining_amount_da")
        if remaining is None:
            remaining = row.get("Reste_DA")
        if remaining is None:
            remaining = max(amount - paid, Decimal("0"))
        remaining = cls._decimal(remaining, "remaining credit amount")
        remaining_weight = row.get("remaining_weight_g")
        if remaining_weight is None:
            remaining_weight = row.get("Reste_g")
        remaining_weight = (
            cls._decimal(remaining_weight, "remaining credit weight")
            if remaining_weight not in (None, "")
            else None
        )
        balance = cls._credit_balance(
            amount=amount,
            weight=weight,
            paid_amount=paid,
            remaining_amount=remaining,
            remaining_weight=remaining_weight,
            price_per_gram=row.get("price_per_gram_da"),
        )
        normalized = cls._normalized_payload(row)
        normalized.update({
            "price_per_gram_da": str(balance["price_per_gram"]),
            "paid_weight_g": str(balance["paid_weight"]),
            "remaining_weight_g": str(balance["remaining_weight"]),
        })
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
                row.get("import_row_id"),
                int(row.get("row_number") or 0),
                row.get("row_identity") or cls._row_identity(row),
                row.get("client_id"),
                row.get("client_name") or row.get("Nom"),
                cls._format_date(row.get("credit_date") or row.get("Dates")),
                row.get("object_description") or row.get("Objets"),
                str(weight),
                str(amount),
                str(paid),
                str(remaining),
                row.get("observation") or row.get("Observation"),
                cls._json_payload(row.get("raw_values") or row),
                cls._json_payload(normalized),
                row.get("validation_status") or "NEEDS_REVIEW",
                row.get("validation_message"),
            ),
        )
        return int(cursor.lastrowid)

    def list_staged_credit_rows(
        self,
        batch_id: Optional[int] = None,
        *,
        status: Optional[str] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            clauses = []
            params: list[Any] = []
            if batch_id is not None:
                clauses.append("l.batch_id = %s")
                params.append(int(batch_id))
            if status:
                clauses.append("l.validation_status = %s")
                params.append(status)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            cursor.execute(
                f"""
                SELECT l.*,
                       s.final_amount AS live_final_amount_da,
                       s.paid_amount AS live_paid_amount_da,
                       s.paid_weight AS live_paid_weight_g,
                       s.remaining_weight AS live_remaining_weight_g,
                       s.total_weight AS live_total_weight_g,
                       s.payment_status AS live_payment_status
                FROM LegacyClientCreditRows l
                LEFT JOIN Sales s ON s.id = l.published_sale_id
                {where}
                ORDER BY l.credit_date DESC, l.id DESC
                LIMIT {int(limit)}
                """,
                tuple(params),
            )
            return [self._with_live_published_balance(row) for row in cursor.fetchall()]

    def update_staged_credit_row(
        self,
        row_id: int,
        *,
        client_id: Optional[int] = None,
        client_name: str = "",
        credit_date=None,
        object_description: str = "",
        weight_g=None,
        amount_da=None,
        paid_amount_da=None,
        remaining_amount_da=None,
        observation: str = "",
        validation_status: str = "READY",
        validation_message: str = "",
        inventory_id: Optional[int] = None,
        inventory_label: str = "",
        inventory_barcode: str = "",
        inventory_item_type: str = "",
        user_id: Optional[int] = None,
    ) -> bool:
        with self.db.get_db_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            require_credit_permission(cursor, user_id, CLIENT_CREDIT_UPDATE)
            cursor.execute(
                """
                SELECT validation_status, published_sale_id, normalized_values_json
                FROM LegacyClientCreditRows
                WHERE id = %s
                LIMIT 1
                """,
                (row_id,),
            )
            stored = cursor.fetchone()
            if not stored:
                return False
            if self._row_value(stored, "published_sale_id") or self._row_value(stored, "validation_status") == "PUBLISHED":
                raise ValueError("Published client credit cannot be edited directly.")
            amount = self._decimal(amount_da, "credit amount")
            paid = self._decimal(paid_amount_da, "paid credit amount")
            weight = self._decimal(weight_g, "credit weight")
            if amount <= 0 and weight <= 0:
                raise ValueError("Enter a DA amount or gold weight for the client credit.")
            if paid > amount and amount > 0:
                raise ValueError("paid credit amount cannot exceed credit amount.")
            requested_remaining = (
                None
                if remaining_amount_da is None
                else self._decimal(remaining_amount_da, "remaining credit amount")
            )
            balance = self._credit_balance(
                amount=amount,
                weight=weight,
                paid_amount=paid,
                remaining_amount=requested_remaining,
                price_per_gram=None,
            )
            remaining = balance["remaining_amount"]
            normalized = self._normalized_payload({
                "inventory_id": inventory_id,
                "inventory_label": inventory_label,
                "inventory_barcode": inventory_barcode,
                "inventory_item_type": inventory_item_type,
            }, existing=self._json_object(self._row_value(stored, "normalized_values_json")))
            normalized.update({
                "source": "in_app",
                "amount_da": str(amount),
                "paid_amount_da": str(paid),
                "remaining_amount_da": str(remaining),
                "weight_g": str(weight),
                "price_per_gram_da": str(balance["price_per_gram"]),
                "paid_weight_g": str(balance["paid_weight"]),
                "remaining_weight_g": str(balance["remaining_weight"]),
            })
            client_name_text = self._text(client_name)
            object_description_text = self._text(object_description)
            observation_text = self._text(observation)
            validation_status_text = self._text(validation_status) or "READY"
            validation_message_text = self._text(validation_message)
            cursor.execute(
                """
                UPDATE LegacyClientCreditRows
                SET client_id = %s, client_name = COALESCE(NULLIF(%s, ''), client_name),
                    credit_date = %s, object_description = %s,
                    weight_g = %s, amount_da = %s, paid_amount_da = %s,
                    remaining_amount_da = %s, observation = %s,
                    validation_status = %s, validation_message = %s,
                    normalized_values_json = %s,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (
                    client_id,
                    client_name_text,
                    self._format_date(credit_date),
                    object_description_text or None,
                    str(weight),
                    str(amount),
                    str(paid),
                    str(remaining),
                    observation_text or None,
                    validation_status_text,
                    validation_message_text or None,
                    self._json_payload(normalized),
                    row_id,
                ),
            )
            conn.commit()
            return cursor.rowcount > 0

    def publish_staged_credit_row(self, row_id: int, *, user_id: Optional[int] = None) -> int:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            require_credit_permission(cursor, user_id, CLIENT_CREDIT_PUBLISH)
            cursor.execute(
                """
                SELECT *
                FROM LegacyClientCreditRows
                WHERE id = %s
                LIMIT 1
                FOR UPDATE
                """,
                (row_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Client credit row was not found.")
            row = self._with_normalized_values(row)
            if self._row_value(row, "published_sale_id"):
                conn.commit()
                return int(self._row_value(row, "published_sale_id"))
            if self._row_value(row, "validation_status") not in {"READY", "NEEDS_REVIEW"}:
                raise ValueError("Only reviewed client credit rows can be published.")

            client_id = self._resolve_client(cursor, row)
            inventory = self._lock_inventory_for_credit(cursor, row, client_id)
            amount = self._decimal(self._row_value(row, "amount_da"), "credit amount")
            paid = self._decimal(self._row_value(row, "paid_amount_da"), "paid credit amount")
            remaining = self._decimal(self._row_value(row, "remaining_amount_da"), "remaining credit amount")
            if amount <= 0 and remaining > 0:
                amount = paid + remaining
            weight = self._decimal(self._row_value(row, "weight_g"), "credit weight")
            if inventory and amount <= 0:
                amount = self._decimal(inventory.get("selling_price"), "inventory selling price")
            if inventory and weight <= 0 and str(inventory.get("item_type") or "").upper() == "WEIGHT":
                weight = self._decimal(
                    inventory.get("remaining_weight") or inventory.get("weight"),
                    "inventory remaining weight",
                )
            normalized_values = row.get("normalized_values") or {}
            remaining_weight = self._decimal(
                normalized_values.get("remaining_weight_g"),
                "remaining credit weight",
            ) if normalized_values.get("remaining_weight_g") not in (None, "") else None
            balance = self._credit_balance(
                amount=amount,
                weight=weight,
                paid_amount=paid,
                remaining_amount=remaining,
                remaining_weight=remaining_weight,
                price_per_gram=normalized_values.get("price_per_gram_da"),
            )
            paid_weight = balance["paid_weight"]
            remaining = balance["remaining_amount"]
            remaining_weight = balance["remaining_weight"]
            status = "Paid" if amount > 0 and paid >= amount and remaining_weight <= 0 else "Partial" if paid > 0 else "Unpaid"
            description = (
                self._row_value(row, "object_description")
                or (inventory.get("name") if inventory else None)
                or self._row_value(row, "observation")
                or "Crédit client"
            )
            cursor.execute(
                """
                INSERT INTO Sales
                (
                    client_id, sale_date, currency_id, total_weight, total_cost,
                    total_amount, discount, total_facon, final_amount, paid_amount,
                    paid_weight, remaining_weight, payment_status, source_type,
                    legacy_import_batch_id, legacy_import_row_id, legacy_source_ref,
                    legacy_description, legacy_imported_at
                )
                VALUES (%s, %s, 1, %s, 0, %s, 0, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    client_id,
                    self._format_date(self._row_value(row, "credit_date")),
                    str(weight),
                    str(amount),
                    str(amount),
                    str(amount),
                    str(paid),
                    str(paid_weight),
                    str(remaining_weight),
                    status,
                    self.LEGACY_SOURCE,
                    self._row_value(row, "batch_id"),
                    self._row_value(row, "import_row_id"),
                    self._row_value(row, "row_identity"),
                    description,
                ),
            )
            sale_id = int(cursor.lastrowid)
            if inventory:
                self._insert_inventory_sale_item(
                    cursor,
                    sale_id=sale_id,
                    client_id=client_id,
                    inventory=inventory,
                    sold_amount=amount,
                    sold_weight=weight,
                    user_id=user_id,
                )
            payment_id = None
            if paid > 0:
                cursor.execute(
                    """
                    INSERT INTO ClientPayments
                    (
                        client_id, sale_id, amount, used_amount, payment_type,
                        user_id, notes, metal_rate_at_payment, purchased_weight
                    )
                    VALUES (%s, %s, %s, %s, 'LEGACY_CLIENT_CREDIT_PAYMENT', %s, %s, %s, %s)
                    """,
                    (
                        client_id,
                        sale_id,
                        str(paid),
                        str(paid),
                        user_id,
                        "Paiement historique lie au credit client ancien",
                        str(balance["price_per_gram"]),
                        str(paid_weight),
                    ),
                )
                payment_id = int(cursor.lastrowid)
            cursor.execute(
                """
                UPDATE LegacyClientCreditRows
                SET client_id = %s, published_sale_id = %s, published_payment_id = %s,
                    validation_status = 'PUBLISHED',
                    validation_message = 'Published as legacy client credit sale.',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (client_id, sale_id, payment_id, row_id),
            )
            import_row_id = self._row_value(row, "import_row_id")
            if import_row_id:
                cursor.execute(
                    """
                    UPDATE LegacyImportRows
                    SET published_sale_id = %s, published_payment_id = %s
                    WHERE id = %s
                    """,
                    (sale_id, payment_id, import_row_id),
                )
            conn.commit()
            return sale_id
        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    def _resolve_client(self, cursor, row) -> int:
        client_id = self._row_value(row, "client_id")
        if client_id:
            return int(client_id)
        client_name = str(self._row_value(row, "client_name") or "").strip()
        if not client_name:
            raise ValueError("Client credit row needs a client.")
        cursor.execute("SELECT id FROM Clients WHERE name = %s LIMIT 1 FOR UPDATE", (client_name,))
        stored = cursor.fetchone()
        if stored:
            return int(self._row_value(stored, "id", 0))
        cursor.execute("INSERT INTO Clients (name) VALUES (%s)", (client_name,))
        return int(cursor.lastrowid)

    def _lock_inventory_for_credit(self, cursor, row, client_id: int) -> Optional[Dict[str, Any]]:
        inventory_id = self._row_value(row, "inventory_id")
        if not inventory_id:
            return None
        cursor.execute(
            """
            SELECT *
            FROM Inventory
            WHERE id = %s
            FOR UPDATE
            """,
            (int(inventory_id),),
        )
        inventory = cursor.fetchone()
        if not inventory:
            raise ValueError("Article de stock introuvable pour ce Crédit client.")
        inventory = dict(inventory)
        status = str(inventory.get("status") or "").strip()
        reserved_for = inventory.get("reserved_for_client_id")
        if status not in {"Available", "Partially_Sold", "Reserved"}:
            raise ValueError("Cet article n'est plus disponible en stock.")
        if status == "Reserved" and reserved_for not in (None, client_id):
            raise ValueError("Cet article est réservé à un autre client.")
        item_type = str(inventory.get("item_type") or "WEIGHT").upper()
        remaining_weight = self._decimal(inventory.get("remaining_weight"), "inventory remaining weight")
        remaining_quantity = int(inventory.get("remaining_quantity") or 0)
        if item_type == "WEIGHT" and remaining_weight <= 0:
            raise ValueError("Cet article n'a plus de poids disponible.")
        if item_type != "WEIGHT" and remaining_quantity <= 0:
            raise ValueError("Cet article n'a plus de quantité disponible.")
        return inventory

    def _insert_inventory_sale_item(
        self,
        cursor,
        *,
        sale_id: int,
        client_id: int,
        inventory: Dict[str, Any],
        sold_amount: Decimal,
        sold_weight: Decimal,
        user_id: Optional[int],
    ) -> None:
        inventory_id = int(inventory["id"])
        item_type = str(inventory.get("item_type") or "WEIGHT").upper()
        remaining_weight = self._decimal(inventory.get("remaining_weight"), "inventory remaining weight")
        remaining_quantity = int(inventory.get("remaining_quantity") or 0)
        sold_weight = max(Decimal("0"), sold_weight)
        if item_type == "WEIGHT":
            if sold_weight <= 0:
                sold_weight = remaining_weight
            sold_weight = min(sold_weight, remaining_weight)
            new_remaining_weight = max(Decimal("0"), remaining_weight - sold_weight)
            new_remaining_quantity = 0 if new_remaining_weight <= Decimal("0.005") else max(1, remaining_quantity)
            new_status = "Sold" if new_remaining_weight <= Decimal("0.005") else "Partially_Sold"
        else:
            sold_weight = Decimal("0")
            new_remaining_weight = remaining_weight
            new_remaining_quantity = max(0, remaining_quantity - 1)
            new_status = "Sold" if new_remaining_quantity <= 0 else "Partially_Sold"

        metal_rate = self._decimal(inventory.get("metal_cost_per_gram"), "inventory metal cost")
        labor_rate = self._decimal(inventory.get("labor_cost_per_gram"), "inventory labor cost")
        if item_type == "WEIGHT":
            cost_price = (metal_rate + labor_rate) * sold_weight
        else:
            total_cost = self._decimal(inventory.get("total_cost") or inventory.get("initial_cost"), "inventory total cost")
            quantity = max(1, int(inventory.get("quantity") or 1))
            cost_price = total_cost / Decimal(quantity)

        cursor.execute(
            """
            INSERT INTO SaleItems
            (sale_id, inventory_id, sold_price, sold_weight, cost_price, metal_rate_at_sale, item_paid_weight, is_delivered, delivery_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE, NOW())
            """,
            (
                sale_id,
                inventory_id,
                str(sold_amount),
                str(sold_weight),
                str(cost_price),
                str(metal_rate),
                str(sold_weight),
            ),
        )
        cursor.execute(
            """
            UPDATE Inventory
            SET remaining_weight = %s,
                remaining_quantity = %s,
                status = %s,
                sold_at = IF(%s = 'Sold', COALESCE(sold_at, NOW()), sold_at),
                sold_price = IF(%s = 'Sold', %s, sold_price),
                reserved_for_client_id = IF(%s = 'Sold', NULL, COALESCE(reserved_for_client_id, %s))
            WHERE id = %s
            """,
            (
                str(new_remaining_weight),
                new_remaining_quantity,
                new_status,
                new_status,
                new_status,
                str(sold_amount),
                new_status,
                client_id,
                inventory_id,
            ),
        )
        cursor.execute(
            """
            INSERT INTO ProductHistory
            (inventory_id, user_id, action_type, old_value, new_value, notes, action_date)
            VALUES (%s, %s, 'CLIENT_CREDIT', %s, %s, %s, NOW())
            """,
            (
                inventory_id,
                user_id,
                inventory.get("status") or "Available",
                new_status,
                f"Crédit client publié comme vente #{sale_id}",
            ),
        )

    def list_credits(self, client_id: Optional[int] = None, limit: int = 100) -> List[Dict[str, Any]]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                params: list[Any] = [self.LEGACY_SOURCE]
                where = "WHERE s.source_type = %s"
                if client_id:
                    where += " AND s.client_id = %s"
                    params.append(int(client_id))
                query = f"""
                    SELECT s.id, s.client_id, c.name AS client_name, s.sale_date,
                           s.final_amount, s.paid_amount, s.remaining_amount,
                           s.total_weight, s.paid_weight, s.remaining_weight,
                           s.payment_status, s.legacy_source_ref, s.legacy_description
                    FROM Sales s
                    LEFT JOIN Clients c ON c.id = s.client_id
                    {where}
                    ORDER BY s.sale_date DESC, s.id DESC
                    LIMIT {int(limit)}
                """
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as exc:
            logging.error("Unable to list client credits: %s", exc)
            return []
