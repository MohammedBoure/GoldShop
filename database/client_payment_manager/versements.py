import json
import logging
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from ..deletion_archive import archive_operational_deletion
from .operations import ensure_versement_number, normalize_document_number
from .operations import VERSEMENT_LIBRE, VERSEMENT_PRODUIT


VERSEMENT_PAYMENT_REVERSAL_MARKER = "REVERSAL_OF_CVP:"
logger = logging.getLogger("JEWELLERY_SYS")


def _log_versement_workflow_event(level: str, message: str, **context) -> None:
    try:
        payload = json.dumps(context, default=str, ensure_ascii=True, sort_keys=True)
    except TypeError:
        payload = str(context)
    log_method = getattr(logger, level, logger.info)
    log_method(f"{message} | {payload}")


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
                    metal_rate_reference=metal_rate_reference,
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
                              current_gold_rate: Optional[float] = None,
                              metal_rate_reference: Optional[float] = None,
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
                metal_rate_reference=metal_rate_reference if metal_rate_reference is not None else current_gold_rate,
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

    def reverse_versement_payment(self, versement_payment_id: int,
                                  user_id: Optional[int] = None,
                                  reason: str = "",
                                  cash_transaction: Optional[Dict] = None) -> Optional[int]:
        """
        Reverse one internal ClientVersementPayments row without deleting it.

        The original payment remains in history. The reversal is represented by a
        negative ClientVersementPayments row. Cashbox movements are not touched
        here; the operation only removes the selected versement payment effect.
        """
        payment_id = self._positive_payment_id(versement_payment_id)
        if not payment_id:
            _log_versement_workflow_event(
                "warning",
                "reverse_versement_payment rejected invalid id",
                requested_payment_id=versement_payment_id,
            )
            return None

        conn = None
        try:
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment transaction starting",
                payment_id=payment_id,
                user_id=user_id,
                reason_length=len(str(reason or "")),
                cash_transaction_provided=cash_transaction is not None,
            )
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            payment = self._load_versement_payment_for_reversal(cursor, payment_id)
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment loaded payment",
                payment_id=payment_id,
                payment=self._versement_payment_reversal_snapshot(payment),
            )
            blocker = self._versement_payment_reversal_blocker(payment)
            if blocker:
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment rolled back before reversal",
                    payment_id=payment_id,
                    blocker=blocker,
                    payment=self._versement_payment_reversal_snapshot(payment),
                )
                return None

            amount_dec = self._money(payment.get("amount_base") or payment.get("amount"))
            paid_weight_dec = self._weight(payment.get("paid_weight"))
            if amount_dec <= 0 and paid_weight_dec <= 0:
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment rolled back: empty amount and weight",
                    payment_id=payment_id,
                    amount=str(amount_dec),
                    paid_weight=str(paid_weight_dec),
                    payment=self._versement_payment_reversal_snapshot(payment),
                )
                return None

            marker = f"{VERSEMENT_PAYMENT_REVERSAL_MARKER}{payment_id}"
            if self._versement_payment_reversal_exists(cursor, payment, marker):
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment rolled back: reversal already exists",
                    payment_id=payment_id,
                    marker=marker,
                    payment=self._versement_payment_reversal_snapshot(payment),
                )
                return None

            versement_type = str(payment.get("versement_type") or "").upper()
            if versement_type == VERSEMENT_LIBRE and not self._free_versement_can_release(
                payment,
                amount_dec,
            ):
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment rolled back: free versement cannot release",
                    payment_id=payment_id,
                    amount=str(amount_dec),
                    payment=self._versement_payment_reversal_snapshot(payment),
                )
                return None

            if not self._release_versement_payment_source(cursor, payment, amount_dec):
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment rolled back: source release failed",
                    payment_id=payment_id,
                    amount=str(amount_dec),
                    payment=self._versement_payment_reversal_snapshot(payment),
                )
                return None

            reversal_id = self._insert_versement_payment_reversal_row(
                cursor,
                payment,
                amount_dec,
                paid_weight_dec,
                user_id,
                reason,
                marker,
            )
            self._apply_versement_payment_reversal_totals(
                cursor,
                payment,
                amount_dec,
                paid_weight_dec,
            )
            if paid_weight_dec > 0 and versement_type != VERSEMENT_LIBRE:
                self._release_versement_item_weight(cursor, payment, paid_weight_dec)

            conn.commit()
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment committed",
                payment_id=payment_id,
                reversal_id=reversal_id,
                versement_id=payment.get("versement_id"),
                amount_reversed=str(amount_dec),
                paid_weight_reversed=str(paid_weight_dec),
                versement_type=versement_type,
            )
            return reversal_id
        except Exception as exc:
            if conn:
                conn.rollback()
            _log_versement_workflow_event(
                "error",
                "reverse_versement_payment failed with exception",
                requested_payment_id=versement_payment_id,
                normalized_payment_id=payment_id,
                error=str(exc),
            )
            logger.exception("reverse_versement_payment traceback")
            return None
        finally:
            if conn:
                conn.close()

    def delete_versement_payment(self, versement_payment_id: int,
                                 user_id: Optional[int] = None,
                                 reason: str = "") -> bool:
        """Remove one internal versement payment from active records after archiving it."""
        payment_id = self._positive_payment_id(versement_payment_id)
        if not payment_id:
            return False

        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            payment = self._load_versement_payment_for_reversal(cursor, payment_id)
            blocker = self._versement_payment_reversal_blocker(payment)
            if blocker:
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "delete_versement_payment rejected",
                    payment_id=payment_id,
                    blocker=blocker,
                    payment=self._versement_payment_reversal_snapshot(payment),
                )
                return False

            amount_dec = self._money(payment.get("amount_base") or payment.get("amount"))
            paid_weight_dec = self._weight(payment.get("paid_weight"))
            if amount_dec <= 0 and paid_weight_dec <= 0:
                conn.rollback()
                return False

            versement_type = str(payment.get("versement_type") or "").upper()
            if versement_type == VERSEMENT_LIBRE and not self._free_versement_can_release(
                payment,
                amount_dec,
            ):
                conn.rollback()
                return False

            money_transaction_id = self._positive_payment_id(payment.get("money_transaction_id")) or 0
            cursor.execute("""
                SELECT *
                FROM MoneyTransactions
                WHERE related_client_versement_payment_id = %s
                   OR id = %s
                ORDER BY id
            """, (payment_id, money_transaction_id))
            money_transactions = cursor.fetchall() or []

            cursor.execute(
                "SELECT * FROM ClientVersements WHERE id = %s FOR UPDATE",
                (payment.get("versement_id"),),
            )
            versement = cursor.fetchone()
            archive_operational_deletion(
                cursor,
                "CLIENT_VERSEMENT_PAYMENT",
                payment_id,
                {
                    "ClientVersementPayments": [payment],
                    "MoneyTransactions": money_transactions,
                    "ClientVersements": [versement] if versement else [],
                },
                document_number=(versement or {}).get("versement_number") or f"CVP-{payment_id}",
                client_id=payment.get("versement_client_id"),
                deleted_by_user_id=user_id or payment.get("user_id"),
                reason=reason or "delete_versement_payment",
                metadata={
                    "mode": "archived_hard_delete",
                    "visual_trace_policy": "remove_active_rows",
                },
            )

            if not self._release_versement_payment_source(cursor, payment, amount_dec):
                conn.rollback()
                return False

            self._apply_versement_payment_reversal_totals(
                cursor,
                payment,
                amount_dec,
                paid_weight_dec,
            )
            if paid_weight_dec > 0 and versement_type != VERSEMENT_LIBRE:
                self._release_versement_item_weight(cursor, payment, paid_weight_dec)

            money_ids = [int(row["id"]) for row in money_transactions if row.get("id")]
            if money_ids:
                placeholders = ", ".join(["%s"] * len(money_ids))
                cursor.execute(
                    f"DELETE FROM MoneyTransactions WHERE id IN ({placeholders})",
                    tuple(money_ids),
                )
            cursor.execute("DELETE FROM ClientVersementPayments WHERE id = %s", (payment_id,))

            conn.commit()
            return True
        except Exception as exc:
            if conn:
                conn.rollback()
            _log_versement_workflow_event(
                "error",
                "delete_versement_payment failed",
                payment_id=payment_id,
                error=str(exc),
            )
            logger.exception("delete_versement_payment traceback")
            return False
        finally:
            if conn:
                conn.close()

    def delete_versement(self, versement_id: int,
                         user_id: Optional[int] = None,
                         reason: str = "") -> bool:
        """Remove a top-level versement from active records after archiving it."""
        versement_id = self._positive_payment_id(versement_id)
        if not versement_id:
            return False

        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT * FROM ClientVersements WHERE id = %s FOR UPDATE", (versement_id,))
            versement = cursor.fetchone()
            if not versement:
                conn.rollback()
                return False

            cursor.execute("""
                SELECT id
                FROM Sales
                WHERE source_versement_id = %s
                ORDER BY sale_date DESC, id DESC
                LIMIT 1
                FOR UPDATE
            """, (versement_id,))
            source_facture = cursor.fetchone()
            if versement.get("linked_sale_id") or source_facture:
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "delete_versement rejected because a facture is linked",
                    versement_id=versement_id,
                    linked_sale_id=versement.get("linked_sale_id"),
                    source_facture_sale_id=(source_facture or {}).get("id"),
                )
                return False

            versement_type = str(versement.get("versement_type") or "").upper()
            if versement_type == VERSEMENT_LIBRE and Decimal(str(versement.get("used_amount") or 0)) > Decimal("0.05"):
                conn.rollback()
                _log_versement_workflow_event(
                    "warning",
                    "delete_versement rejected because free balance is consumed",
                    versement_id=versement_id,
                    used_amount=versement.get("used_amount"),
                )
                return False

            cursor.execute("""
                SELECT *
                FROM ClientVersementItems
                WHERE versement_id = %s
                ORDER BY id
            """, (versement_id,))
            items = cursor.fetchall() or []
            cursor.execute("""
                SELECT *
                FROM ClientVersementPayments
                WHERE versement_id = %s
                ORDER BY id
            """, (versement_id,))
            payments = cursor.fetchall() or []
            payment_ids = [int(row["id"]) for row in payments if row.get("id")]

            money_params = [versement_id]
            money_filter = "related_client_versement_id = %s"
            if payment_ids:
                placeholders = ", ".join(["%s"] * len(payment_ids))
                money_filter = f"({money_filter} OR related_client_versement_payment_id IN ({placeholders}))"
                money_params.extend(payment_ids)
            cursor.execute(
                f"SELECT * FROM MoneyTransactions WHERE {money_filter} ORDER BY id",
                tuple(money_params),
            )
            money_transactions = cursor.fetchall() or []

            archive_operational_deletion(
                cursor,
                "CLIENT_VERSEMENT",
                versement_id,
                {
                    "ClientVersements": [versement],
                    "ClientVersementItems": items,
                    "ClientVersementPayments": payments,
                    "MoneyTransactions": money_transactions,
                },
                document_number=versement.get("versement_number") or f"V-{versement_id}",
                client_id=versement.get("client_id"),
                deleted_by_user_id=user_id or versement.get("user_id"),
                reason=reason or "delete_versement",
                metadata={
                    "mode": "archived_hard_delete",
                    "visual_trace_policy": "remove_active_rows",
                },
            )

            self._release_deleted_versement_sources(cursor, payments)
            self._release_deleted_versement_inventory(cursor, versement, items)

            money_ids = [int(row["id"]) for row in money_transactions if row.get("id")]
            if money_ids:
                placeholders = ", ".join(["%s"] * len(money_ids))
                cursor.execute(
                    f"DELETE FROM MoneyTransactions WHERE id IN ({placeholders})",
                    tuple(money_ids),
                )
            cursor.execute("DELETE FROM ClientVersements WHERE id = %s", (versement_id,))

            conn.commit()
            return True
        except Exception as exc:
            if conn:
                conn.rollback()
            _log_versement_workflow_event(
                "error",
                "delete_versement failed",
                versement_id=versement_id,
                error=str(exc),
            )
            logger.exception("delete_versement traceback")
            return False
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
                        COALESCE(
                            (
                                SELECT SUM(COALESCE(cvp_item.amount_base, cvp_item.amount, 0))
                                FROM ClientVersementPayments cvp_item
                                WHERE cvp_item.versement_id = i.versement_id
                                  AND cvp_item.inventory_id = i.inventory_id
                            ),
                            CASE
                                WHEN COALESCE(i.total_weight, 0) > 0
                                     AND COALESCE(i.paid_weight, 0) > 0
                                    THEN ROUND(
                                        COALESCE(i.total_amount, 0)
                                        * COALESCE(i.paid_weight, 0)
                                        / i.total_weight,
                                        2
                                    )
                                ELSE 0
                            END
                        ) AS item_paid_amount,
                        GREATEST(
                            COALESCE(i.total_amount, 0)
                            - COALESCE(
                                (
                                    SELECT SUM(COALESCE(cvp_item.amount_base, cvp_item.amount, 0))
                                    FROM ClientVersementPayments cvp_item
                                    WHERE cvp_item.versement_id = i.versement_id
                                      AND cvp_item.inventory_id = i.inventory_id
                                ),
                                CASE
                                    WHEN COALESCE(i.total_weight, 0) > 0
                                         AND COALESCE(i.paid_weight, 0) > 0
                                        THEN ROUND(
                                            COALESCE(i.total_amount, 0)
                                            * COALESCE(i.paid_weight, 0)
                                            / i.total_weight,
                                            2
                                        )
                                    ELSE 0
                                END
                            ),
                            0
                        ) AS item_remaining_amount,
                        i.paid_weight AS item_paid_weight,
                        i.total_weight AS item_total_weight,
                        i.remaining_weight AS item_remaining_weight,
                        i.status AS item_status
                    FROM ClientVersementItems i
                    JOIN ClientVersements v ON v.id = i.versement_id
                    WHERE i.inventory_id = %s
                      {client_filter}
                      AND v.versement_type = 'VERSEMENT_PRODUIT'
                      AND v.status IN ('OPEN', 'PAID')
                      AND v.linked_sale_id IS NULL
                      AND COALESCE(i.status, 'OPEN') <> 'CANCELLED'
                      AND (
                          COALESCE(i.remaining_weight, 0) > 0.005
                          OR COALESCE(v.remaining_amount, 0) > 0.05
                          OR COALESCE(v.remaining_weight, 0) > 0.005
                          OR v.status = 'PAID'
                      )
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
                        GREATEST(
                            COALESCE(v.total_amount, 0) - COALESCE(v.used_amount, 0),
                            0
                        ) AS remaining_amount,
                        CASE
                            WHEN COALESCE(v.total_weight, 0) > 0
                                 AND COALESCE(v.total_amount, 0) > 0
                                 AND GREATEST(COALESCE(v.total_amount, 0) - COALESCE(v.used_amount, 0), 0) > 0
                            THEN ROUND(
                                v.total_weight
                                * (
                                    GREATEST(COALESCE(v.total_amount, 0) - COALESCE(v.used_amount, 0), 0)
                                    / v.total_amount
                                ),
                                3
                            )
                            ELSE 0
                        END AS available_weight
                    FROM ClientVersements v
                    WHERE v.client_id = %s
                      AND v.versement_type = 'VERSEMENT_LIBRE'
                      AND v.status IN ('OPEN', 'PAID')
                      AND v.linked_sale_id IS NULL
                      AND v.source_free_versement_id IS NULL
                      AND GREATEST(COALESCE(v.total_amount, 0) - COALESCE(v.used_amount, 0), 0) > 0.05
                      AND EXISTS (
                          SELECT 1
                          FROM ClientVersementPayments cvp_visible
                          WHERE cvp_visible.versement_id = v.id
                            AND (
                                GREATEST(COALESCE(cvp_visible.amount_base, 0), COALESCE(cvp_visible.amount, 0)) > 0.05
                                OR COALESCE(cvp_visible.paid_weight, 0) > 0.005
                            )
                            AND COALESCE(cvp_visible.source_type, '') <> 'CORRECTION'
                            AND COALESCE(cvp_visible.payment_method, '') <> 'REVERSAL'
                            AND NOT EXISTS (
                                SELECT 1
                                FROM ClientVersementPayments cvp_reversal
                                WHERE cvp_reversal.versement_id = cvp_visible.versement_id
                                  AND cvp_reversal.source_type = 'CORRECTION'
                                  AND cvp_reversal.payment_method = 'REVERSAL'
                                  AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_visible.id, '%')
                                LIMIT 1
                            )
                          LIMIT 1
                      )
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

    def consume_free_versement(self, versement_id: int, amount_to_use: float,
                               client_id: Optional[int] = None,
                               user_id: Optional[int] = None,
                               notes: str = "") -> bool:
        conn = None
        try:
            amount_dec = self._money(amount_to_use)
            if amount_dec <= 0:
                return False
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            if not self._reserve_source_free_versement(
                cursor,
                versement_id,
                float(amount_dec),
                expected_client_id=client_id,
            ):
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

    @staticmethod
    def _load_versement_payment_for_reversal(cursor, payment_id: int) -> Optional[Dict]:
        cursor.execute("""
            SELECT
                cvp.*,
                v.client_id AS versement_client_id,
                v.versement_type,
                v.status AS versement_status,
                v.total_amount AS versement_total_amount,
                v.paid_amount AS versement_paid_amount,
                v.used_amount AS versement_used_amount,
                v.total_weight AS versement_total_weight,
                v.paid_weight AS versement_paid_weight,
                v.linked_sale_id,
                (
                    SELECT s2.id
                    FROM Sales s2
                    WHERE s2.source_versement_id = v.id
                    ORDER BY s2.sale_date DESC, s2.id DESC
                    LIMIT 1
                ) AS source_facture_sale_id
            FROM ClientVersementPayments cvp
            JOIN ClientVersements v ON v.id = cvp.versement_id
            WHERE cvp.id = %s
            FOR UPDATE
        """, (payment_id,))
        return cursor.fetchone()

    @staticmethod
    def _versement_payment_reversal_snapshot(payment: Optional[Dict]) -> Optional[Dict]:
        if not payment:
            return None
        notes = str(payment.get("notes") or "")
        return {
            "id": payment.get("id"),
            "versement_id": payment.get("versement_id"),
            "versement_type": payment.get("versement_type"),
            "versement_status": payment.get("versement_status"),
            "linked_sale_id": payment.get("linked_sale_id"),
            "source_facture_sale_id": payment.get("source_facture_sale_id"),
            "amount": payment.get("amount"),
            "amount_base": payment.get("amount_base"),
            "paid_weight": payment.get("paid_weight"),
            "metal_rate_reference": payment.get("metal_rate_reference"),
            "inventory_id": payment.get("inventory_id"),
            "currency_id": payment.get("currency_id"),
            "payment_method": payment.get("payment_method"),
            "source_type": payment.get("source_type"),
            "source_free_versement_id": payment.get("source_free_versement_id"),
            "source_client_payment_id": payment.get("source_client_payment_id"),
            "legacy_client_payment_id": payment.get("legacy_client_payment_id"),
            "money_transaction_id": payment.get("money_transaction_id"),
            "versement_total_amount": payment.get("versement_total_amount"),
            "versement_paid_amount": payment.get("versement_paid_amount"),
            "versement_used_amount": payment.get("versement_used_amount"),
            "versement_total_weight": payment.get("versement_total_weight"),
            "versement_paid_weight": payment.get("versement_paid_weight"),
            "notes_preview": notes[:180],
        }

    @staticmethod
    def _versement_payment_reversal_blocker(payment: Optional[Dict]) -> str:
        if not payment:
            return "payment_not_found"
        status = str(payment.get("versement_status") or "").upper()
        if status in {"CANCELLED", "ABANDONED"}:
            return "blocked_status"
        if payment.get("linked_sale_id") or payment.get("source_facture_sale_id"):
            return "linked_sale_id_present"
        source_type = str(payment.get("source_type") or "").upper()
        payment_method = str(payment.get("payment_method") or "").upper()
        if source_type == "CORRECTION" or payment_method == "REVERSAL":
            return "correction_or_reversal_row"
        amount = Decimal(str(payment.get("amount_base") or payment.get("amount") or 0))
        paid_weight = Decimal(str(payment.get("paid_weight") or 0))
        if amount <= 0 and paid_weight <= 0:
            return "non_positive_amount_and_weight"
        return ""

    @classmethod
    def _is_reversible_versement_payment(cls, payment: Optional[Dict]) -> bool:
        return not cls._versement_payment_reversal_blocker(payment)

    @staticmethod
    def _versement_payment_reversal_exists(cursor, payment: Dict, marker: str) -> bool:
        cursor.execute("""
            SELECT id
            FROM ClientVersementPayments
            WHERE versement_id = %s
              AND source_type = 'CORRECTION'
              AND payment_method = 'REVERSAL'
              AND notes LIKE %s
            LIMIT 1
            FOR UPDATE
        """, (payment.get("versement_id"), f"%{marker}%"))
        return bool(cursor.fetchone())

    @staticmethod
    def _free_versement_can_release(payment: Dict, amount_dec: Decimal) -> bool:
        total_amount = Decimal(str(payment.get("versement_total_amount") or 0))
        used_amount = Decimal(str(payment.get("versement_used_amount") or 0))
        new_total = max(Decimal("0.00"), total_amount - amount_dec)
        can_release = used_amount <= (new_total + Decimal("0.05"))
        _log_versement_workflow_event(
            "info",
            "reverse_versement_payment free release checked",
            payment_id=payment.get("id"),
            versement_id=payment.get("versement_id"),
            total_amount=str(total_amount),
            used_amount=str(used_amount),
            amount_to_reverse=str(amount_dec),
            new_total=str(new_total),
            can_release=can_release,
        )
        return can_release

    @classmethod
    def _release_versement_payment_source(cls, cursor, payment: Dict, amount_dec: Decimal) -> bool:
        source_free_versement_id = cls._positive_payment_id(payment.get("source_free_versement_id"))
        source_client_payment_id = cls._positive_payment_id(payment.get("source_client_payment_id"))
        source_type = str(payment.get("source_type") or "").upper()
        amount = float(amount_dec)

        if source_free_versement_id:
            cursor.execute("""
                SELECT id
                FROM ClientVersements
                WHERE id = %s
                FOR UPDATE
            """, (source_free_versement_id,))
            if not cursor.fetchone():
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment source free versement not found",
                    payment_id=payment.get("id"),
                    versement_id=payment.get("versement_id"),
                    source_free_versement_id=source_free_versement_id,
                )
                return False
            cursor.execute("""
                UPDATE ClientVersements
                SET used_amount = GREATEST(0, used_amount - %s),
                    updated_at = NOW()
                WHERE id = %s
            """, (amount, source_free_versement_id))
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment source free versement released",
                payment_id=payment.get("id"),
                versement_id=payment.get("versement_id"),
                source_free_versement_id=source_free_versement_id,
                released_amount=amount,
            )
            return True

        if source_client_payment_id:
            cursor.execute("""
                SELECT id
                FROM ClientPayments
                WHERE id = %s
                FOR UPDATE
            """, (source_client_payment_id,))
            if not cursor.fetchone():
                _log_versement_workflow_event(
                    "warning",
                    "reverse_versement_payment source client payment not found",
                    payment_id=payment.get("id"),
                    versement_id=payment.get("versement_id"),
                    source_client_payment_id=source_client_payment_id,
                )
                return False
            cursor.execute("""
                UPDATE ClientPayments
                SET used_amount = GREATEST(0, used_amount - %s)
                WHERE id = %s
            """, (amount, source_client_payment_id))
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment source client payment released",
                payment_id=payment.get("id"),
                versement_id=payment.get("versement_id"),
                source_client_payment_id=source_client_payment_id,
                released_amount=amount,
            )
            return True

        allowed_without_source = source_type != VERSEMENT_LIBRE
        _log_versement_workflow_event(
            "info",
            "reverse_versement_payment source release checked without linked source",
            payment_id=payment.get("id"),
            versement_id=payment.get("versement_id"),
            source_type=source_type,
            allowed_without_source=allowed_without_source,
        )
        return allowed_without_source

    @staticmethod
    def _insert_versement_payment_reversal_row(cursor, payment: Dict,
                                               amount_dec: Decimal,
                                               paid_weight_dec: Decimal,
                                               user_id: Optional[int],
                                               reason: str,
                                               marker: str) -> int:
        reason = str(reason or "").strip()
        original_notes = str(payment.get("notes") or "").strip()
        notes = f"{marker} | Annulation paiement #{payment.get('id')}"
        if reason:
            notes = f"{notes} | {reason}"
        if original_notes:
            notes = f"{notes} | Original: {original_notes}"

        cursor.execute("""
            INSERT INTO ClientVersementPayments
            (versement_id, inventory_id, payment_date, amount, currency_id, exchange_rate_at_time,
             amount_base, paid_weight, metal_rate_reference, payment_method, source_type,
             source_free_versement_id, source_client_payment_id, legacy_client_payment_id,
             notes, user_id, created_at, updated_at)
            VALUES (%s, %s, NOW(), %s, %s, 1.0000, %s, %s, %s, 'REVERSAL',
                    'CORRECTION', %s, %s, %s, %s, %s, NOW(), NOW())
        """, (
            payment.get("versement_id"),
            payment.get("inventory_id"),
            -float(amount_dec),
            payment.get("currency_id") or 1,
            -float(amount_dec),
            -float(paid_weight_dec),
            float(payment.get("metal_rate_reference") or 0),
            payment.get("source_free_versement_id"),
            payment.get("source_client_payment_id"),
            payment.get("legacy_client_payment_id"),
            notes,
            user_id,
        ))
        return int(cursor.lastrowid or 0)

    def _apply_versement_payment_reversal_totals(self, cursor, payment: Dict,
                                                amount_dec: Decimal,
                                                paid_weight_dec: Decimal) -> None:
        versement_id = payment.get("versement_id")
        versement_type = str(payment.get("versement_type") or "").upper()
        current_paid_amount = Decimal(str(payment.get("versement_paid_amount") or 0))
        current_paid_weight = Decimal(str(payment.get("versement_paid_weight") or 0))
        total_amount = Decimal(str(payment.get("versement_total_amount") or 0))
        total_weight = Decimal(str(payment.get("versement_total_weight") or 0))

        new_paid_amount = max(Decimal("0.00"), current_paid_amount - amount_dec)
        new_paid_weight = max(Decimal("0.000"), current_paid_weight - paid_weight_dec)

        if versement_type == VERSEMENT_LIBRE:
            new_total_amount = max(Decimal("0.00"), total_amount - amount_dec)
            new_total_weight = max(Decimal("0.000"), total_weight - paid_weight_dec)
            status = "CANCELLED" if (
                new_total_amount <= Decimal("0.05")
                and new_total_weight <= Decimal("0.005")
            ) else "PAID"
            cursor.execute("""
                UPDATE ClientVersements
                SET total_amount = %s,
                    paid_amount = %s,
                    total_weight = %s,
                    paid_weight = %s,
                    status = %s,
                    completed_at = IF(%s = 'PAID', COALESCE(completed_at, NOW()), NULL),
                    cancelled_at = IF(%s = 'CANCELLED', COALESCE(cancelled_at, NOW()), cancelled_at),
                    updated_at = NOW()
                WHERE id = %s
            """, (
                float(new_total_amount),
                float(new_paid_amount),
                float(new_total_weight),
                float(new_paid_weight),
                status,
                status,
                status,
                versement_id,
            ))
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment free versement totals updated",
                versement_id=versement_id,
                new_total_amount=str(new_total_amount),
                new_paid_amount=str(new_paid_amount),
                new_total_weight=str(new_total_weight),
                new_paid_weight=str(new_paid_weight),
                status=status,
            )
            return

        complete_by_amount = (
            total_amount <= 0
            or new_paid_amount >= (total_amount - Decimal("0.05"))
        )
        complete_by_weight = (
            total_weight <= 0
            or new_paid_weight >= (total_weight - Decimal("0.005"))
        )
        status = "PAID" if complete_by_amount and complete_by_weight else "OPEN"
        cursor.execute("""
            UPDATE ClientVersements
            SET paid_amount = %s,
                paid_weight = %s,
                status = %s,
                completed_at = IF(%s = 'PAID', COALESCE(completed_at, NOW()), NULL),
                updated_at = NOW()
            WHERE id = %s
        """, (
            float(new_paid_amount),
            float(new_paid_weight),
            status,
            status,
            versement_id,
        ))
        _log_versement_workflow_event(
            "info",
            "reverse_versement_payment product versement totals updated",
            versement_id=versement_id,
            new_paid_amount=str(new_paid_amount),
            new_paid_weight=str(new_paid_weight),
            total_amount=str(total_amount),
            total_weight=str(total_weight),
            complete_by_amount=complete_by_amount,
            complete_by_weight=complete_by_weight,
            status=status,
        )

    def _release_versement_item_weight(self, cursor, payment: Dict,
                                       paid_weight_dec: Decimal) -> None:
        remaining_to_release = paid_weight_dec
        target_inventory_id = self._positive_payment_id(payment.get("inventory_id"))
        _log_versement_workflow_event(
            "info",
            "reverse_versement_payment item weight release started",
            payment_id=payment.get("id"),
            versement_id=payment.get("versement_id"),
            paid_weight_to_release=str(paid_weight_dec),
            target_inventory_id=target_inventory_id,
        )
        if target_inventory_id:
            cursor.execute("""
                SELECT id, inventory_id, total_weight, paid_weight
                FROM ClientVersementItems
                WHERE versement_id = %s
                  AND inventory_id = %s
                  AND paid_weight > 0
                ORDER BY id DESC
                FOR UPDATE
            """, (payment.get("versement_id"), target_inventory_id))
        else:
            cursor.execute("""
                SELECT id, inventory_id, total_weight, paid_weight
                FROM ClientVersementItems
                WHERE versement_id = %s
                  AND paid_weight > 0
                ORDER BY updated_at DESC, id DESC
                FOR UPDATE
            """, (payment.get("versement_id"),))
        items = cursor.fetchall()
        for item in items:
            if remaining_to_release <= Decimal("0.000"):
                break
            current_item_paid = Decimal(str(item.get("paid_weight") or 0))
            release = min(current_item_paid, remaining_to_release)
            if release <= Decimal("0.000"):
                continue
            new_item_paid = max(Decimal("0.000"), current_item_paid - release)
            item_total_weight = Decimal(str(item.get("total_weight") or 0))
            item_status = (
                "DELIVERED"
                if item_total_weight > 0 and new_item_paid >= (item_total_weight - Decimal("0.005"))
                else "OPEN"
            )
            cursor.execute("""
                UPDATE ClientVersementItems
                SET paid_weight = %s,
                    status = %s,
                    updated_at = NOW()
                WHERE id = %s
            """, (float(new_item_paid), item_status, item.get("id")))
            _log_versement_workflow_event(
                "info",
                "reverse_versement_payment item weight released",
                payment_id=payment.get("id"),
                versement_id=payment.get("versement_id"),
                item_id=item.get("id"),
                inventory_id=item.get("inventory_id"),
                release=str(release),
                new_item_paid=str(new_item_paid),
                item_status=item_status,
            )

            inventory_id = self._positive_payment_id(item.get("inventory_id"))
            if inventory_id:
                cursor.execute("""
                    UPDATE Inventory
                    SET remaining_weight = CASE
                            WHEN item_type = 'WEIGHT'
                                THEN LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                            ELSE remaining_weight
                        END,
                        status = CASE
                            WHEN item_type = 'WEIGHT'
                                 AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                     >= COALESCE(weight, 0) - 0.005
                                THEN 'Reserved'
                            WHEN item_type = 'WEIGHT'
                                 AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                     <= 0.005
                                THEN 'Sold'
                            WHEN item_type = 'WEIGHT' THEN 'Partially_Sold'
                            ELSE status
                        END,
                        sold_at = CASE
                            WHEN item_type = 'WEIGHT'
                                 AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                     >= COALESCE(weight, 0) - 0.005
                                THEN NULL
                            ELSE sold_at
                        END,
                        sold_price = CASE
                            WHEN item_type = 'WEIGHT'
                                 AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                     >= COALESCE(weight, 0) - 0.005
                                THEN NULL
                            ELSE sold_price
                        END,
                        reserved_for_client_id = CASE
                            WHEN item_type = 'WEIGHT' THEN COALESCE(reserved_for_client_id, %s)
                            ELSE reserved_for_client_id
                        END
                    WHERE id = %s
                """, (
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    float(release),
                    payment.get("versement_client_id"),
                    inventory_id,
                ))
            remaining_to_release -= release

        if remaining_to_release > Decimal("0.005"):
            _log_versement_workflow_event(
                "error",
                "reverse_versement_payment item weight release insufficient",
                payment_id=payment.get("id"),
                versement_id=payment.get("versement_id"),
                remaining_to_release=str(remaining_to_release),
            )
            raise ValueError("Versement item paid weight is lower than the reversed payment weight.")
        _log_versement_workflow_event(
            "info",
            "reverse_versement_payment item weight release completed",
            payment_id=payment.get("id"),
            versement_id=payment.get("versement_id"),
            remaining_to_release=str(remaining_to_release),
        )

    @classmethod
    def _release_deleted_versement_sources(cls, cursor, payments: List[Dict]) -> None:
        free_releases = {}
        client_payment_releases = {}
        for payment in payments or []:
            amount_dec = Decimal(str(payment.get("amount_base") or payment.get("amount") or 0))
            source_free_versement_id = cls._positive_payment_id(payment.get("source_free_versement_id"))
            source_client_payment_id = cls._positive_payment_id(payment.get("source_client_payment_id"))
            if source_free_versement_id:
                free_releases[source_free_versement_id] = (
                    free_releases.get(source_free_versement_id, Decimal("0.00")) + amount_dec
                )
            if source_client_payment_id:
                client_payment_releases[source_client_payment_id] = (
                    client_payment_releases.get(source_client_payment_id, Decimal("0.00")) + amount_dec
                )

        for source_id, amount_dec in free_releases.items():
            if amount_dec <= Decimal("0.005"):
                continue
            cursor.execute(
                "SELECT id FROM ClientVersements WHERE id = %s FOR UPDATE",
                (source_id,),
            )
            if cursor.fetchone():
                cursor.execute("""
                    UPDATE ClientVersements
                    SET used_amount = GREATEST(0, used_amount - %s),
                        updated_at = NOW()
                    WHERE id = %s
                """, (float(amount_dec), source_id))

        for source_id, amount_dec in client_payment_releases.items():
            if amount_dec <= Decimal("0.005"):
                continue
            cursor.execute(
                "SELECT id FROM ClientPayments WHERE id = %s FOR UPDATE",
                (source_id,),
            )
            if cursor.fetchone():
                cursor.execute("""
                    UPDATE ClientPayments
                    SET used_amount = GREATEST(0, used_amount - %s)
                    WHERE id = %s
                """, (float(amount_dec), source_id))

    def _release_deleted_versement_inventory(self, cursor, versement: Dict,
                                             items: List[Dict]) -> None:
        client_id = (versement or {}).get("client_id")
        for item in items or []:
            inventory_id = self._positive_payment_id(item.get("inventory_id"))
            paid_weight_dec = Decimal(str(item.get("paid_weight") or 0))
            if not inventory_id or paid_weight_dec <= Decimal("0.005"):
                continue
            release = float(paid_weight_dec)
            cursor.execute("""
                UPDATE Inventory
                SET remaining_weight = CASE
                        WHEN item_type = 'WEIGHT'
                            THEN LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                        ELSE remaining_weight
                    END,
                    status = CASE
                        WHEN item_type = 'WEIGHT'
                             AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                 >= COALESCE(weight, 0) - 0.005
                            THEN 'Available'
                        WHEN item_type = 'WEIGHT' THEN 'Partially_Sold'
                        ELSE status
                    END,
                    sold_at = CASE
                        WHEN item_type = 'WEIGHT'
                             AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                 >= COALESCE(weight, 0) - 0.005
                            THEN NULL
                        ELSE sold_at
                    END,
                    sold_price = CASE
                        WHEN item_type = 'WEIGHT'
                             AND LEAST(COALESCE(weight, remaining_weight + %s), remaining_weight + %s)
                                 >= COALESCE(weight, 0) - 0.005
                            THEN NULL
                        ELSE sold_price
                    END,
                    reserved_for_client_id = CASE
                        WHEN reserved_for_client_id = %s THEN NULL
                        ELSE reserved_for_client_id
                    END
                WHERE id = %s
            """, (
                release,
                release,
                release,
                release,
                release,
                release,
                release,
                release,
                client_id,
                inventory_id,
            ))

    @classmethod
    def _reserve_source_free_versement(cls, cursor, versement_id: Optional[int],
                                       amount_to_use: float,
                                       expected_client_id: Optional[int] = None) -> bool:
        versement_id = cls._positive_payment_id(versement_id)
        if not versement_id:
            return True
        amount_needed = Decimal(str(amount_to_use or 0))
        if amount_needed <= Decimal("0"):
            return False
        cursor.execute("""
            SELECT id, client_id, versement_type, total_amount, used_amount,
                   available_amount, status, linked_sale_id, source_free_versement_id
            FROM ClientVersements
            WHERE id = %s
            FOR UPDATE
        """, (versement_id,))
        source = cursor.fetchone()
        if not source:
            return False

        source_client_id = cls._row_value(source, "client_id", 1)
        if expected_client_id is not None:
            try:
                if int(source_client_id or 0) != int(expected_client_id or 0):
                    return False
            except (TypeError, ValueError):
                return False

        versement_type = str(cls._row_value(source, "versement_type", 2, "") or "").upper()
        status = str(cls._row_value(source, "status", 6, "") or "").upper()
        linked_sale_id = cls._row_value(source, "linked_sale_id", 7)
        parent_free_versement_id = cls._row_value(source, "source_free_versement_id", 8)
        if (
            versement_type != VERSEMENT_LIBRE
            or status not in {"OPEN", "PAID"}
            or linked_sale_id
            or parent_free_versement_id
        ):
            return False

        available_raw = cls._row_value(source, "available_amount", 5)
        if available_raw not in (None, ""):
            available = Decimal(str(available_raw or 0))
        else:
            total_amount = Decimal(str(cls._row_value(source, "total_amount", 3, 0) or 0))
            used_amount = Decimal(str(cls._row_value(source, "used_amount", 4, 0) or 0))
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
                                  metal_rate_reference: Optional[float] = None,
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
        rate_dec = self._money(metal_rate_reference)
        if rate_dec <= 0 and paid_weight_dec > 0 and amount_dec > 0:
            rate_dec = (amount_dec / paid_weight_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        inventory_id = self._positive_payment_id(inventory_id)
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
            expected_client_id=versement.get("client_id"),
        ):
            raise ValueError(f"Free versement balance is not available: {source_free_versement_id}")

        source_type = "VERSEMENT_LIBRE" if source_free_versement_id else "CASH"
        cursor.execute("""
            INSERT INTO ClientVersementPayments
            (versement_id, inventory_id, payment_date, amount, currency_id, exchange_rate_at_time,
             amount_base, paid_weight, metal_rate_reference, payment_method, source_type,
             source_free_versement_id, source_client_payment_id, notes, user_id,
             created_at, updated_at)
            VALUES (%s, %s, NOW(), %s, %s, 1.0000, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
        """, (
            versement_id,
            inventory_id,
            float(amount_dec),
            currency_id or 1,
            float(amount_dec),
            float(paid_weight_dec),
            float(rate_dec),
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
                    status = 'Partially_Sold',
                    reserved_for_client_id = COALESCE(reserved_for_client_id, %s)
                WHERE id = %s
            """, (
                float(paid_weight_dec),
                versement.get("client_id"),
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
                    status = 'Partially_Sold',
                    reserved_for_client_id = COALESCE(reserved_for_client_id, %s)
                WHERE id = %s
            """, (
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
    def get_versement_remaining(self, versement_id: int) -> Optional[float]:
        try:
            with self.db.get_db_connection() as conn:
                # 🟢 إضافة buffered=True لتجنب خطأ Unread result found
                cursor = conn.cursor(dictionary=True, buffered=True)
                cursor.execute("""
                    SELECT total_amount - COALESCE(paid_amount, 0) as remaining
                    FROM ClientVersements
                    WHERE id = %s
                """, (versement_id,))
                
                row = cursor.fetchone()
                cursor.fetchall()  # تنظيف أي نتائج متبقية في الذاكرة
                cursor.close()     # إغلاق المؤشر
                
                if row:
                    return float(row['remaining'])
        except Exception as e:
            import logging
            logging.error(f"Error getting remaining for versement {versement_id}: {e}")
        return None