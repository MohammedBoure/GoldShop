import logging
from decimal import Decimal
from typing import Dict, List, Optional

from .operations import ensure_versement_number, normalize_document_number
from .operations import VERSEMENT_LIBRE, VERSEMENT_POIDS, VERSEMENT_PRODUIT


class ClientVersementWorkflowMixin:
    def create_versement(self, client_id: int, versement_type: str = VERSEMENT_PRODUIT,
                         total_amount: float = 0.0, total_weight: float = 0.0,
                         items: Optional[List[Dict]] = None,
                         initial_payment_amount: float = 0.0,
                         initial_paid_weight: float = 0.0,
                         currency_id: int = 1, user_id: Optional[int] = None,
                         notes: str = "", metal_type_id: Optional[int] = None,
                         metal_purity: float = 0.0,
                         metal_rate_reference: float = 0.0,
                         cash_transaction: Optional[Dict] = None,
                         source_free_versement_id: Optional[int] = None) -> Optional[int]:
        """Create a top-level VERSEMENT document with optional first internal payment."""
        conn = None
        try:
            dtype = self._normalize_versement_type(versement_type)
            total_amount_dec = self._money(total_amount)
            initial_payment_dec = self._money(initial_payment_amount)
            if dtype == VERSEMENT_LIBRE and total_amount_dec <= 0 and initial_payment_dec > 0:
                total_amount_dec = initial_payment_dec
            if total_amount_dec <= 0 and self._weight(total_weight) <= 0:
                logging.warning("Rejected versement without amount or weight for client %s.", client_id)
                return None
            if initial_payment_dec < 0:
                return None

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            sequence, versement_number = ensure_versement_number(cursor, document_type=dtype)
            cursor.execute("""
                INSERT INTO ClientVersements
                (versement_sequence, versement_number, client_id, versement_type, status,
                 currency_id, total_amount, paid_amount, used_amount, total_weight,
                 paid_weight, metal_type_id, metal_purity, metal_rate_reference,
                 source_free_versement_id, notes, user_id, opened_at, created_at, updated_at)
                VALUES (%s, %s, %s, %s, 'OPEN', %s, %s, 0, 0, %s, 0, %s, %s, %s, %s, %s, %s, NOW(), NOW(), NOW())
            """, (
                sequence,
                versement_number,
                client_id,
                dtype,
                currency_id or 1,
                float(total_amount_dec),
                float(self._weight(total_weight)),
                metal_type_id,
                float(Decimal(str(metal_purity or 0))),
                float(self._money(metal_rate_reference)),
                source_free_versement_id,
                notes,
                user_id,
            ))
            versement_id = cursor.lastrowid

            for item in items or []:
                self._insert_versement_item(cursor, versement_id, client_id, item)

            if initial_payment_dec > 0:
                self._insert_versement_payment(
                    cursor,
                    versement_id,
                    float(initial_payment_dec),
                    paid_weight=float(self._weight(initial_paid_weight)),
                    currency_id=currency_id,
                    user_id=user_id,
                    notes=notes,
                    cash_transaction=cash_transaction,
                    source_free_versement_id=source_free_versement_id,
                )
            elif dtype == VERSEMENT_LIBRE:
                cursor.execute("""
                    UPDATE ClientVersements
                    SET status = 'PAID', completed_at = NOW(), updated_at = NOW()
                    WHERE id = %s
                """, (versement_id,))

            conn.commit()
            return versement_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error(f"Error creating client versement for client {client_id}: {exc}")
            return None
        finally:
            if conn:
                conn.close()

    def create_free_versement(self, client_id: int, amount: float,
                              user_id: Optional[int] = None, notes: str = "",
                              currency_id: int = 1,
                              cash_transaction: Optional[Dict] = None) -> Optional[int]:
        """Create a printable top-level VERSEMENT_LIBRE document."""
        return self.create_versement(
            client_id=client_id,
            versement_type=VERSEMENT_LIBRE,
            total_amount=amount,
            initial_payment_amount=amount,
            currency_id=currency_id,
            user_id=user_id,
            notes=notes,
            cash_transaction=cash_transaction,
        )

    def add_versement_payment(self, versement_id: int, amount: float,
                              paid_weight: float = 0.0, currency_id: int = 1,
                              user_id: Optional[int] = None, notes: str = "",
                              cash_transaction: Optional[Dict] = None,
                              source_free_versement_id: Optional[int] = None,
                              source_client_payment_id: Optional[int] = None,
                              payment_method: Optional[str] = None,
                              inventory_id: Optional[int] = None,
                              source_amount_to_use: Optional[float] = None) -> Optional[int]:
        """Add an internal PAIEMENT_VERSEMENT to an existing top-level VERSEMENT."""
        conn = None
        try:
            amount_dec = self._money(amount)
            if amount_dec <= 0:
                return None
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            payment_id = self._insert_versement_payment(
                cursor,
                versement_id,
                float(amount_dec),
                paid_weight=float(self._weight(paid_weight)),
                currency_id=currency_id,
                user_id=user_id,
                notes=notes,
                cash_transaction=cash_transaction,
                source_free_versement_id=source_free_versement_id,
                source_client_payment_id=source_client_payment_id,
                payment_method=payment_method,
                inventory_id=inventory_id,
                source_amount_to_use=source_amount_to_use,
            )
            conn.commit()
            return payment_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error(f"Error adding versement payment {versement_id}: {exc}")
            return None
        finally:
            if conn:
                conn.close()

    def get_open_product_versement_for_inventory(self, inventory_id: int,
                                                 client_id: Optional[int] = None) -> Optional[Dict]:
        """Return the active top-level product/weight versement that owns an inventory item."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                params = [inventory_id]
                client_filter = ""
                if client_id:
                    client_filter = "AND v.client_id = %s"
                    params.append(client_id)
                cursor.execute(f"""
                    SELECT
                        v.id AS client_versement_id,
                        v.versement_number,
                        v.versement_sequence,
                        v.versement_type,
                        v.client_id,
                        v.status AS versement_status,
                        v.total_amount,
                        v.paid_amount,
                        v.remaining_amount,
                        v.total_weight,
                        v.paid_weight,
                        v.remaining_weight,
                        i.id AS versement_item_id,
                        i.inventory_id,
                        i.total_amount AS item_total_amount,
                        i.paid_weight AS item_paid_weight,
                        i.total_weight AS item_total_weight,
                        i.remaining_weight AS item_remaining_weight
                    FROM ClientVersementItems i
                    JOIN ClientVersements v ON v.id = i.versement_id
                    WHERE i.inventory_id = %s
                      {client_filter}
                      AND v.versement_type IN ('VERSEMENT_PRODUIT', 'VERSEMENT_POIDS')
                      AND v.status IN ('OPEN', 'PAID')
                      AND v.linked_sale_id IS NULL
                    ORDER BY v.opened_at DESC, v.id DESC
                    LIMIT 1
                """, tuple(params))
                row = cursor.fetchone()
                if not row:
                    return None
                row["document_number"] = normalize_document_number(
                    "VERSEMENT",
                    row.get("versement_sequence"),
                    row.get("versement_number"),
                    row.get("client_versement_id"),
                )
                return row
        except Exception as exc:
            logging.error(f"Error finding open versement for inventory {inventory_id}: {exc}")
            return None

    def get_available_free_versements(self, client_id: int) -> List[Dict]:
        """Return available top-level free money and weight balances."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT
                        v.*,
                        'VERSEMENT' AS document_type,
                        v.versement_sequence AS document_sequence,
                        v.versement_number AS document_number,
                        v.source_free_versement_id AS parent_free_versement_id,
                        v.available_amount AS remaining_amount,
                        CASE
                            WHEN COALESCE(v.total_weight, 0) > 0
                                 AND COALESCE(v.total_amount, 0) > 0
                                 AND COALESCE(v.available_amount, 0) > 0
                            THEN ROUND(v.total_weight * (v.available_amount / v.total_amount), 3)
                            ELSE 0
                        END AS available_weight
                    FROM ClientVersements v
                    WHERE v.client_id = %s
                      AND v.versement_type IN ('VERSEMENT_LIBRE', 'VERSEMENT_POIDS')
                      AND v.status IN ('OPEN', 'PAID')
                      AND v.linked_sale_id IS NULL
                      AND v.source_free_versement_id IS NULL
                      AND v.available_amount > 0.05
                    ORDER BY v.opened_at ASC, v.id ASC
                """, (client_id,))
                rows = cursor.fetchall()
                for row in rows or []:
                    row["display_number"] = normalize_document_number(
                        row.get("document_type", ""),
                        row.get("document_sequence"),
                        row.get("document_number", ""),
                        row.get("id"),
                    )
                    if row.get("display_number"):
                        row["document_number"] = row["display_number"]
                return rows
        except Exception as exc:
            logging.error(f"Error retrieving free versements for client {client_id}: {exc}")
            return []

    def consume_free_versement(self, versement_id: int, amount_to_use: float) -> bool:
        conn = None
        try:
            amount_dec = self._money(amount_to_use)
            if amount_dec <= 0:
                return False
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            if not self._reserve_source_free_versement(cursor, versement_id, float(amount_dec)):
                conn.rollback()
                return False
            conn.commit()
            return True
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error(f"Error consuming free versement {versement_id}: {exc}")
            return False
        finally:
            if conn:
                conn.close()

    @classmethod
    def _reserve_source_free_versement(cls, cursor, versement_id: Optional[int],
                                       amount_to_use: float) -> bool:
        versement_id = cls._positive_payment_id(versement_id)
        if not versement_id:
            return True
        amount_needed = Decimal(str(amount_to_use or 0))
        if amount_needed <= Decimal("0"):
            return False
        cursor.execute("""
            SELECT id, versement_type, total_amount, used_amount, status
            FROM ClientVersements
            WHERE id = %s
            FOR UPDATE
        """, (versement_id,))
        source = cursor.fetchone()
        if not source or str(source.get("versement_type") or "").upper() not in {VERSEMENT_LIBRE, VERSEMENT_POIDS}:
            return False
        total_amount = Decimal(str(source.get("total_amount") or 0))
        used_amount = Decimal(str(source.get("used_amount") or 0))
        available = total_amount - used_amount
        if available <= Decimal("0") or available < (amount_needed - Decimal("0.05")):
            return False
        cursor.execute("""
            UPDATE ClientVersements
            SET used_amount = used_amount + %s,
                updated_at = NOW()
            WHERE id = %s
        """, (float(min(amount_needed, available)), versement_id))
        return True

    def _insert_versement_payment(self, cursor, versement_id: int, amount: float,
                                  paid_weight: float = 0.0, currency_id: int = 1,
                                  user_id: Optional[int] = None, notes: str = "",
                                  cash_transaction: Optional[Dict] = None,
                                  source_free_versement_id: Optional[int] = None,
                                  source_client_payment_id: Optional[int] = None,
                                  payment_method: Optional[str] = None,
                                  inventory_id: Optional[int] = None,
                                  source_amount_to_use: Optional[float] = None) -> int:
        amount_dec = self._money(amount)
        source_amount_dec = (
            self._money(source_amount_to_use)
            if source_amount_to_use is not None else amount_dec
        )
        paid_weight_dec = self._weight(paid_weight)
        cursor.execute("""
            SELECT id, client_id, versement_type, status, total_amount, paid_amount, total_weight, paid_weight
            FROM ClientVersements
            WHERE id = %s
            FOR UPDATE
        """, (versement_id,))
        versement = cursor.fetchone()
        if not versement:
            raise ValueError(f"Versement not found: {versement_id}")
        if str(versement.get("status") or "").upper() in {"CANCELLED", "ABANDONED", "INVOICED"}:
            raise ValueError(f"Versement is not payable: {versement_id}")
        source_free_versement_id = self._positive_payment_id(source_free_versement_id)
        if source_free_versement_id and not self._reserve_source_free_versement(
            cursor,
            source_free_versement_id,
            float(source_amount_dec),
        ):
            raise ValueError(f"Free versement balance is not available: {source_free_versement_id}")

        source_type = "VERSEMENT_LIBRE" if source_free_versement_id else "CASH"
        cursor.execute("""
            INSERT INTO ClientVersementPayments
            (versement_id, payment_date, amount, currency_id, exchange_rate_at_time,
             amount_base, paid_weight, payment_method, source_type,
             source_free_versement_id, source_client_payment_id, notes, user_id,
             created_at, updated_at)
            VALUES (%s, NOW(), %s, %s, 1.0000, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
        """, (
            versement_id,
            float(amount_dec),
            currency_id or 1,
            float(amount_dec),
            float(paid_weight_dec),
            payment_method,
            source_type,
            source_free_versement_id,
            source_client_payment_id,
            notes,
            user_id,
        ))
        payment_id = cursor.lastrowid
        new_paid_amount = Decimal(str(versement.get("paid_amount") or 0)) + amount_dec
        new_paid_weight = Decimal(str(versement.get("paid_weight") or 0)) + paid_weight_dec
        total_amount = Decimal(str(versement.get("total_amount") or 0))
        total_weight = Decimal(str(versement.get("total_weight") or 0))
        complete_by_amount = total_amount <= 0 or new_paid_amount >= (total_amount - Decimal("0.05"))
        complete_by_weight = total_weight <= 0 or new_paid_weight >= (total_weight - Decimal("0.005"))
        status = "PAID" if complete_by_amount and complete_by_weight else "OPEN"
        cursor.execute("""
            UPDATE ClientVersements
            SET paid_amount = %s,
                paid_weight = %s,
                status = %s,
                completed_at = IF(%s = 'PAID', COALESCE(completed_at, NOW()), completed_at),
                updated_at = NOW()
            WHERE id = %s
        """, (
            float(new_paid_amount),
            float(new_paid_weight),
            status,
            status,
            versement_id,
        ))

        inventory_id = self._positive_payment_id(inventory_id)
        if inventory_id and paid_weight_dec > 0:
            cursor.execute("""
                UPDATE ClientVersementItems
                SET paid_weight = LEAST(total_weight, paid_weight + %s),
                    status = CASE
                        WHEN total_weight <= 0 OR (paid_weight + %s) >= (total_weight - 0.005)
                            THEN 'DELIVERED'
                        ELSE 'OPEN'
                    END,
                    updated_at = NOW()
                WHERE versement_id = %s AND inventory_id = %s
            """, (
                float(paid_weight_dec),
                float(paid_weight_dec),
                versement_id,
                inventory_id,
            ))
            cursor.execute("""
                UPDATE Inventory
                SET remaining_weight = CASE
                        WHEN item_type = 'WEIGHT' THEN GREATEST(0, remaining_weight - %s)
                        ELSE remaining_weight
                    END,
                    status = CASE
                        WHEN item_type = 'WEIGHT' AND GREATEST(0, remaining_weight - %s) <= 0.005
                            THEN 'Sold'
                        ELSE 'Partially_Sold'
                    END
                WHERE id = %s
            """, (
                float(paid_weight_dec),
                float(paid_weight_dec),
                inventory_id,
            ))

        if cash_transaction is not None:
            location_id = cash_transaction.get("location_id")
            if not location_id:
                raise ValueError("Cash-linked versement payment requires location_id")
            cursor.execute("""
                INSERT INTO MoneyTransactions
                (transaction_date, location_id, currency_id, amount, transaction_type,
                 client_operation_type, description, session_id, related_client_versement_id,
                 related_client_versement_payment_id, client_id, user_id)
                VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                location_id,
                cash_transaction.get("currency_id") or currency_id or 1,
                float(Decimal(str(cash_transaction.get("amount") or amount_dec))),
                cash_transaction.get("transaction_type") or "VERSEMENT_PAYMENT",
                versement.get("versement_type"),
                cash_transaction.get("description") or f"Paiement versement #{versement_id}",
                cash_transaction.get("session_id"),
                versement_id,
                payment_id,
                versement.get("client_id"),
                user_id,
            ))
            money_transaction_id = cursor.lastrowid
            cursor.execute("""
                UPDATE ClientVersementPayments
                SET money_transaction_id = %s
                WHERE id = %s
            """, (money_transaction_id, payment_id))
        return payment_id

    @staticmethod
    def _insert_versement_item(cursor, versement_id: int, client_id: int, item: Dict) -> None:
        item_kind = str(item.get("item_kind") or item.get("type") or "PRODUCT").upper()
        if item_kind not in {"PRODUCT", "WEIGHT", "FREE"}:
            item_kind = "PRODUCT"
        total_amount = Decimal(str(item.get("total_amount") or item.get("sold_price") or item.get("selling_price") or 0))
        total_weight = Decimal(str(item.get("total_weight") or item.get("sold_weight") or item.get("weight") or 0))
        paid_weight = Decimal(str(item.get("paid_weight") or item.get("allocated_paid_weight") or 0))
        item_status = "DELIVERED" if total_weight > 0 and paid_weight >= (total_weight - Decimal("0.005")) else "OPEN"
        cursor.execute("""
            INSERT INTO ClientVersementItems
            (versement_id, inventory_id, item_kind, description, total_amount,
             total_weight, paid_weight, metal_type_id, metal_purity,
             metal_rate_reference, status, notes, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
        """, (
            versement_id,
            item.get("inventory_id") or item.get("id"),
            item_kind,
            item.get("description") or item.get("name") or item.get("product_name"),
            float(total_amount),
            float(total_weight),
            float(max(Decimal("0"), min(paid_weight, total_weight)) if total_weight > 0 else Decimal("0")),
            item.get("metal_type_id"),
            float(Decimal(str(item.get("metal_purity") or item.get("purity") or 0))),
            float(Decimal(str(item.get("metal_rate_reference") or item.get("metal_rate") or 0))),
            item_status,
            item.get("notes"),
        ))
        inventory_id = item.get("inventory_id") or item.get("id")
        if inventory_id:
            paid_weight_to_reserve = float(max(Decimal("0"), min(paid_weight, total_weight)) if total_weight > 0 else Decimal("0"))
            cursor.execute("""
                UPDATE Inventory
                SET remaining_weight = CASE
                        WHEN item_type = 'WEIGHT' THEN GREATEST(0, remaining_weight - %s)
                        ELSE remaining_weight
                    END,
                    status = CASE
                        WHEN item_type = 'WEIGHT' AND GREATEST(0, remaining_weight - %s) <= 0.005
                            THEN 'Sold'
                        ELSE 'Partially_Sold'
                    END,
                    reserved_for_client_id = IF(
                        item_type = 'WEIGHT' AND GREATEST(0, remaining_weight - %s) <= 0.005,
                        NULL,
                        COALESCE(reserved_for_client_id, %s)
                    )
                WHERE id = %s
            """, (
                paid_weight_to_reserve,
                paid_weight_to_reserve,
                paid_weight_to_reserve,
                client_id,
                inventory_id,
            ))

    @classmethod
    def _reserve_source_free_payment(cls, cursor, source_payment_id: Optional[int],
                                     amount_to_use: float) -> bool:
        """Consume a free versement that is being converted into a product payment."""
        source_payment_id = cls._positive_payment_id(source_payment_id)
        if not source_payment_id:
            return True

        amount_needed = Decimal(str(amount_to_use or 0))
        if amount_needed <= Decimal('0'):
            return False

        cursor.execute("""
            SELECT amount, used_amount, payment_type, document_type, sale_id, inventory_id
            FROM ClientPayments
            WHERE id = %s
            FOR UPDATE
        """, (source_payment_id,))
        source = cursor.fetchone()
        if not source:
            return False

        payment_type = str(cls._row_value(source, "payment_type", 2, "") or "").upper()
        document_type = str(cls._row_value(source, "document_type", 3, "") or "").upper()
        source_sale_id = cls._row_value(source, "sale_id", 4)
        source_inventory_id = cls._row_value(source, "inventory_id", 5)
        is_free_source = (
            not source_sale_id
            and not source_inventory_id
            and payment_type in ("", VERSEMENT_LIBRE)
            and document_type in ("", VERSEMENT_LIBRE)
        )
        if not is_free_source:
            return False

        amount_total = Decimal(str(cls._row_value(source, "amount", 0, 0) or 0))
        used_so_far = Decimal(str(cls._row_value(source, "used_amount", 1, 0) or 0))
        remaining = amount_total - used_so_far
        if remaining <= Decimal('0') or remaining < (amount_needed - Decimal('0.05')):
            return False

        cursor.execute("""
            UPDATE ClientPayments
            SET used_amount = used_amount + %s
            WHERE id = %s
        """, (float(min(amount_needed, remaining)), source_payment_id))
        return True
