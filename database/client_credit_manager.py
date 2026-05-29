"""Manual client credit management."""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional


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
    def _format_date(value) -> str:
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(value, date):
            return value.strftime("%Y-%m-%d 00:00:00")
        if value:
            return str(value)
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def create_credit(
        self,
        client_id: int,
        *,
        amount_da=0,
        weight_g=0,
        credit_date=None,
        source_ref: str = "",
        description: str = "",
    ) -> int:
        amount = self._decimal(amount_da, "credit amount")
        weight = self._decimal(weight_g, "credit weight")
        if amount <= 0 and weight <= 0:
            raise ValueError("Enter a DA amount or gold weight for the client credit.")
        if not client_id:
            raise ValueError("A client is required.")

        with self.db.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO Sales
                (
                    client_id, sale_date, currency_id,
                    total_weight, total_cost, total_amount, discount, total_facon,
                    final_amount, paid_amount, paid_weight, remaining_weight,
                    payment_status, source_type, legacy_source_ref,
                    legacy_description, legacy_imported_at
                )
                VALUES
                (%s, %s, 1, %s, 0, %s, 0, %s, %s, 0, 0, %s,
                 'Unpaid', %s, %s, %s, NOW())
                """,
                (
                    int(client_id),
                    self._format_date(credit_date),
                    str(weight),
                    str(amount),
                    str(amount),
                    str(amount),
                    str(weight),
                    self.LEGACY_SOURCE,
                    source_ref.strip() or None,
                    description.strip() or "Credit client manuel",
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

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
