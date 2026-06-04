import logging
from datetime import datetime
from decimal import Decimal
from importlib import import_module
from typing import Dict, List, Optional

import mysql.connector

from .operations import VERSEMENT_LIBRE, VERSEMENT_PRODUIT


def _compat_exports():
    return import_module("database.client_payment_manager")


class ClientPaymentWriteMixin:
    def add_payment(self, client_id: int, amount: float, payment_type: str = 'VERSEMENT_LIBRE', 
                    sale_id: Optional[int] = None, inventory_id: Optional[int] = None, 
                    user_id: Optional[int] = None, notes: str = "",
                    metal_rate_at_payment: float = 0.0, purchased_weight: float = 0.0,
                    metal_purity_at_payment: float = 0.0,
                    source_payment_id: Optional[int] = None,
                    versement_operation_id: Optional[int] = None,
                    client_versement_id: Optional[int] = None,
                    source_free_versement_id: Optional[int] = None,
                    source_amount_to_use: Optional[float] = None) -> Optional[int]:
        try:
            amount = float(amount or 0)
            if amount <= 0:
                logging.warning(f"Rejected non-positive payment for client {client_id}: {amount}")
                return None
            if client_versement_id:
                return self.add_versement_payment(
                    client_versement_id,
                    amount,
                    paid_weight=purchased_weight,
                    user_id=user_id,
                    notes=notes,
                    source_free_versement_id=source_free_versement_id,
                    source_client_payment_id=source_payment_id,
                    source_amount_to_use=source_amount_to_use,
                )

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                effective_payment_type = self._effective_payment_type(
                    payment_type,
                    sale_id=sale_id,
                    inventory_id=inventory_id,
                )
                source_payment_id = self._positive_payment_id(source_payment_id)
                source_amount_dec = self._money(source_amount_to_use) if source_amount_to_use is not None else Decimal(str(amount))
                if source_payment_id and not self._reserve_source_free_payment(
                    cursor,
                    source_payment_id,
                    float(source_amount_dec),
                ):
                    conn.rollback()
                    logging.warning(
                        "Unable to reserve source free payment %s for product payment of %s.",
                        source_payment_id,
                        amount,
                    )
                    return None
                exports = _compat_exports()
                operation_id = exports.ensure_versement_operation(
                    cursor,
                    client_id=client_id,
                    sale_id=sale_id,
                    payment_type=effective_payment_type,
                    source_payment_id=source_payment_id,
                    versement_operation_id=versement_operation_id,
                )
                document_type = exports.classify_payment_document_type(effective_payment_type, sale_id=sale_id)
                receipt_sequence, receipt_number = exports.ensure_client_payment_receipt(cursor, document_type)
                query = """
                    INSERT INTO ClientPayments 
                    (client_id, sale_id, versement_operation_id, inventory_id, amount,
                     payment_type, document_type, receipt_sequence, receipt_number, user_id, notes,
                     metal_rate_at_payment, purchased_weight, metal_purity_at_payment, source_payment_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(query, (
                    client_id, sale_id, operation_id, inventory_id, amount,
                    effective_payment_type, document_type, receipt_sequence, receipt_number,
                    user_id, notes, metal_rate_at_payment, purchased_weight,
                    metal_purity_at_payment, source_payment_id
                ))
                new_id = cursor.lastrowid
                exports.attach_source_payment_to_operation(cursor, operation_id, new_id)
                conn.commit()
                
                logging.info(f"Payment of {amount} ({effective_payment_type}) added for client {client_id} (ID: {new_id}).")
                return new_id
        except mysql.connector.Error as e:
            logging.error(f"Error adding payment for client {client_id}: {e}")
            return None

    def add_free_deposit(self, client_id: int, amount: float, user_id: Optional[int] = None,
                         notes: str = "", metal_rate_at_payment: float = 0.0,
                         purchased_weight: float = 0.0,
                         metal_purity_at_payment: float = 0.0,
                         cash_transaction: Optional[Dict] = None) -> Optional[int]:
        """
        Records a free versement and its optional cash-box movement atomically.

        When a cash movement is requested, neither record is committed unless
        both writes succeed. This prevents available client credit without the
        corresponding physical receipt in the register.
        """
        conn = None
        try:
            amount = float(amount or 0)
            if amount <= 0:
                logging.warning(f"Rejected non-positive free deposit for client {client_id}: {amount}")
                return None

            if cash_transaction is not None and not cash_transaction.get('location_id'):
                logging.warning(f"Rejected cash-linked free deposit without location for client {client_id}.")
                return None

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()
            exports = _compat_exports()
            operation_id = exports.ensure_versement_operation(
                cursor,
                client_id=client_id,
                payment_type='VERSEMENT_LIBRE',
            )
            if not operation_id:
                conn.rollback()
                logging.error(f"Unable to create versement operation for free deposit of client {client_id}.")
                return None
            document_type = VERSEMENT_LIBRE
            receipt_sequence, receipt_number = exports.ensure_client_payment_receipt(cursor, document_type)
            cursor.execute("""
                INSERT INTO ClientPayments
                (client_id, versement_operation_id, amount, payment_type, document_type,
                 receipt_sequence, receipt_number, user_id, notes,
                 metal_rate_at_payment, purchased_weight, metal_purity_at_payment)
                VALUES (%s, %s, %s, 'VERSEMENT_LIBRE', %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                client_id, operation_id, amount, document_type,
                receipt_sequence, receipt_number, user_id, notes,
                metal_rate_at_payment, purchased_weight, metal_purity_at_payment
            ))
            payment_id = cursor.lastrowid
            exports.attach_source_payment_to_operation(cursor, operation_id, payment_id)

            if cash_transaction is not None:
                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (transaction_date, location_id, currency_id, amount, transaction_type, client_operation_type,
                     description, session_id, related_payment_id, client_id, user_id)
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    cash_transaction['location_id'],
                    cash_transaction.get('currency_id') or 1,
                    amount,
                    cash_transaction.get('transaction_type') or 'PAYMENT',
                    document_type,
                    cash_transaction.get('description') or f"Versement Libre | {notes}",
                    cash_transaction.get('session_id'),
                    payment_id,
                    client_id,
                    user_id,
                ))

            conn.commit()
            logging.info(f"Free deposit of {amount} added atomically for client {client_id} (ID: {payment_id}).")
            return payment_id
        except Exception as e:
            if conn:
                conn.rollback()
            logging.error(f"Error adding free deposit for client {client_id}: {e}")
            return None
        finally:
            if conn:
                conn.close()

    def consume_payment(self, payment_id: int, amount_to_use: float) -> bool:
        """
        Consumes part or all of an available deposit Safely using Row Locking (FOR UPDATE).
        """
        if amount_to_use <= 0:
            return False

        if payment_id < 0:
            return True 

        conn = None
        try:
            # نستخدم raw_connection لضمان التحكم اليدوي في الـ Transaction
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. قفل السطر الخاص بالدفعة لمنع أي تعديل متزامن
            cursor.execute("""
                SELECT amount, used_amount 
                FROM ClientPayments 
                WHERE id = %s 
                FOR UPDATE
            """, (payment_id,))
            
            row = cursor.fetchone()
            
            if not row:
                conn.rollback()
                return False

            # 2. تحويل القيم إلى Decimal لتفادي أخطاء التقريب
            amount_total = Decimal(str(row['amount'] or 0))
            used_so_far = Decimal(str(row['used_amount'] or 0))
            amount_needed = Decimal(str(amount_to_use))
            
            remaining = amount_total - used_so_far

            # 3. التحقق من الرصيد مع هامش تسامح بسيط جداً لتفادي البقايا الوهمية
            if remaining > Decimal('0.00') and remaining >= (amount_needed - Decimal('0.05')):
                amount_to_apply = min(amount_needed, remaining)
                # 4. التحديث الآن آمن 100%
                cursor.execute("""
                    UPDATE ClientPayments 
                    SET used_amount = used_amount + %s 
                    WHERE id = %s
                """, (float(amount_to_apply), payment_id))
                
                conn.commit()
                return True
            else:
                # الرصيد الفعلي لا يكفي (ربما استهلكه مستخدم آخر في نفس اللحظة)
                conn.rollback()
                return False

        except Exception as e:
            if conn: conn.rollback()
            import logging
            logging.error(f"Error consuming deposit {payment_id}: {e}")
            return False
        finally:
            if conn: conn.close()

    def withdraw_deposits(self, client_id: int, selected_deposits: List[Dict], amount: float,
                          user_id: Optional[int] = None, notes: str = "",
                          cash_transaction: Optional[Dict] = None) -> Optional[int]:
        """
        Withdraws selected free balances and posts an optional cash movement atomically.

        Selected balances are re-read under lock; the requested amount must match
        the actual remaining selected balance. Cash withdrawal amounts are posted
        as negative values because they reduce the register balance.
        """
        conn = None
        try:
            requested_amount = Decimal(str(amount or 0))
            if requested_amount <= 0 or not selected_deposits:
                return None
            if cash_transaction is not None and not cash_transaction.get('location_id'):
                logging.warning(f"Rejected cash-linked withdrawal without location for client {client_id}.")
                return None

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            consumed_total = Decimal('0.00')
            seen_payment_ids = set()
            seen_versement_ids = set()
            wallet_selected = False

            for selected in selected_deposits:
                payment_id = int(selected.get('id') or 0)
                if payment_id == -999999:
                    if wallet_selected:
                        conn.rollback()
                        return None
                    wallet_selected = True
                    cursor.execute("""
                        SELECT transaction_type, amount
                        FROM ClientWalletTransactions
                        WHERE client_id = %s AND currency_id = 1
                          AND description NOT LIKE 'ACOMPTE_VENTE|%%'
                        FOR UPDATE
                    """, (client_id,))
                    wallet_balance = Decimal('0.00')
                    for row in cursor.fetchall():
                        row_amount = Decimal(str(row.get('amount') or 0))
                        if row.get('transaction_type') == 'DEPOSIT':
                            wallet_balance += row_amount
                        else:
                            wallet_balance -= row_amount
                    if wallet_balance <= 0:
                        conn.rollback()
                        return None
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, 1, 'WITHDRAWAL', %s, %s, %s, NOW())
                    """, (
                        client_id,
                        float(wallet_balance),
                        f"Retrait manuel: {notes}",
                        user_id,
                    ))
                    consumed_total += wallet_balance
                    continue

                selected_source = str(selected.get('source_kind') or '').upper()
                selected_document_type = str(selected.get('document_type') or '').upper()
                selected_versement_type = str(
                    selected.get('client_document_type')
                    or selected.get('versement_type')
                    or ''
                ).upper()
                if (
                    selected_source == "CLIENT_VERSEMENT"
                    or selected_document_type == "VERSEMENT"
                    or selected.get("client_versement_id")
                ):
                    versement_id = int(
                        selected.get("client_versement_id")
                        or selected.get("source_id")
                        or selected.get("id")
                        or 0
                    )
                    if versement_id <= 0 or versement_id in seen_versement_ids:
                        conn.rollback()
                        return None
                    seen_versement_ids.add(versement_id)
                    cursor.execute("""
                        SELECT id, client_id, versement_type, status, total_amount, paid_amount,
                               used_amount, available_amount, linked_sale_id, source_free_versement_id
                        FROM ClientVersements
                        WHERE id = %s
                        FOR UPDATE
                    """, (versement_id,))
                    versement = cursor.fetchone()
                    versement_type = str((versement or {}).get('versement_type') or selected_versement_type).upper()
                    if (
                        not versement
                        or versement.get('client_id') != client_id
                        or versement_type != VERSEMENT_LIBRE
                        or str(versement.get('status') or '').upper() not in {'OPEN', 'PAID'}
                        or versement.get('linked_sale_id')
                        or versement.get('source_free_versement_id')
                    ):
                        logging.warning(
                            "Rejected top-level free versement withdrawal row %s for client %s: row=%s.",
                            versement_id,
                            client_id,
                            {
                                "exists": bool(versement),
                                "client_id": versement.get('client_id') if versement else None,
                                "versement_type": versement_type,
                                "status": versement.get('status') if versement else None,
                                "linked_sale_id": versement.get('linked_sale_id') if versement else None,
                            },
                        )
                        conn.rollback()
                        return None
                    raw_available = versement.get('available_amount')
                    if raw_available not in (None, ""):
                        remaining = Decimal(str(raw_available or 0))
                    else:
                        total_amount = Decimal(str(versement.get('paid_amount') or versement.get('total_amount') or 0))
                        used_so_far = Decimal(str(versement.get('used_amount') or 0))
                        remaining = max(Decimal('0.00'), total_amount - used_so_far)
                    if remaining <= 0:
                        conn.rollback()
                        return None
                    cursor.execute("""
                        UPDATE ClientVersements
                        SET used_amount = used_amount + %s,
                            updated_at = NOW()
                        WHERE id = %s
                    """, (float(remaining), versement_id))
                    consumed_total += remaining
                    continue

                if payment_id <= 0 or payment_id in seen_payment_ids:
                    conn.rollback()
                    return None
                seen_payment_ids.add(payment_id)
                cursor.execute("""
                    SELECT client_id, sale_id, inventory_id, amount, used_amount,
                           remaining_amount, payment_type, document_type
                    FROM ClientPayments
                    WHERE id = %s
                    FOR UPDATE
                """, (payment_id,))
                payment = cursor.fetchone()
                document_type = str(payment.get('document_type') or '').upper() if payment else ''
                if (
                    not payment
                    or payment.get('client_id') != client_id
                    or payment.get('payment_type') != 'VERSEMENT_LIBRE'
                    or (document_type and document_type != VERSEMENT_LIBRE)
                    or payment.get('sale_id')
                    or payment.get('inventory_id')
                ):
                    logging.warning(
                        "Rejected free deposit withdrawal row %s for client %s: row=%s document_type=%s.",
                        payment_id,
                        client_id,
                        {
                            "exists": bool(payment),
                            "client_id": payment.get('client_id') if payment else None,
                            "payment_type": payment.get('payment_type') if payment else None,
                            "sale_id": payment.get('sale_id') if payment else None,
                            "inventory_id": payment.get('inventory_id') if payment else None,
                        },
                        document_type,
                    )
                    conn.rollback()
                    return None
                amount_total = Decimal(str(payment.get('amount') or 0))
                used_so_far = Decimal(str(payment.get('used_amount') or 0))
                remaining_by_usage = max(Decimal('0.00'), amount_total - used_so_far)
                raw_remaining = payment.get('remaining_amount')
                if raw_remaining not in (None, ""):
                    remaining = Decimal(str(raw_remaining or 0))
                    if remaining <= 0 and remaining_by_usage > 0:
                        remaining = remaining_by_usage
                else:
                    remaining = remaining_by_usage
                if remaining <= 0:
                    logging.warning(
                        "Rejected free deposit withdrawal row %s for client %s: no remaining balance "
                        "(amount=%s, used=%s, remaining_amount=%s).",
                        payment_id,
                        client_id,
                        payment.get('amount'),
                        payment.get('used_amount'),
                        payment.get('remaining_amount'),
                    )
                    conn.rollback()
                    return None
                try:
                    cursor.execute("""
                        UPDATE ClientPayments
                        SET remaining_amount = GREATEST(0, COALESCE(remaining_amount, amount - used_amount) - %s),
                            payment_state = CASE
                                WHEN GREATEST(0, COALESCE(remaining_amount, amount - used_amount) - %s) <= 0.05
                                    THEN 'FULLY_USED'
                                ELSE 'PARTIALLY_USED'
                            END
                        WHERE id = %s
                    """, (float(remaining), float(remaining), payment_id))
                except mysql.connector.Error as exc:
                    message = str(exc).lower()
                    generated_error_codes = {1905, 1906, 3105}
                    if (
                        getattr(exc, "errno", None) not in generated_error_codes
                        and "generated" not in message
                        and "read only" not in message
                        and "read-only" not in message
                    ):
                        raise
                cursor.execute("""
                    UPDATE ClientPayments
                    SET used_amount = CASE
                        WHEN COALESCE(amount, 0) > 0
                            THEN LEAST(COALESCE(amount, 0), COALESCE(used_amount, 0) + %s)
                        ELSE COALESCE(used_amount, 0) + %s
                    END
                    WHERE id = %s
                """, (float(remaining), float(remaining), payment_id))
                consumed_total += remaining

            if abs(consumed_total - requested_amount) > Decimal('0.05'):
                logging.warning(
                    "Rejected free deposit withdrawal for client %s: selected remaining total %s "
                    "does not match requested amount %s.",
                    client_id,
                    consumed_total,
                    requested_amount,
                )
                conn.rollback()
                return None

            withdrawal_amount = float(consumed_total)
            cursor.execute("""
                INSERT INTO ClientPayments
                (client_id, amount, used_amount, payment_type, document_type, user_id, notes)
                VALUES (%s, %s, %s, 'WALLET_USE', 'WALLET_USE', %s, %s)
            """, (
                client_id,
                withdrawal_amount,
                withdrawal_amount,
                user_id,
                f"Restitution Dépôt: {notes}",
            ))
            withdrawal_id = cursor.lastrowid

            if cash_transaction is not None:
                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (transaction_date, location_id, currency_id, amount, transaction_type, client_operation_type,
                     description, session_id, related_payment_id, client_id, user_id)
                    VALUES (NOW(), %s, %s, %s, 'WITHDRAWAL', 'WALLET_USE', %s, %s, %s, %s, %s)
                """, (
                    cash_transaction['location_id'],
                    cash_transaction.get('currency_id') or 1,
                    -withdrawal_amount,
                    cash_transaction.get('description') or f"Restitution Versement | {notes}",
                    cash_transaction.get('session_id'),
                    withdrawal_id,
                    client_id,
                    user_id,
                ))

            conn.commit()
            return withdrawal_id
        except Exception as e:
            if conn:
                conn.rollback()
            logging.error(f"Error withdrawing free deposits for client {client_id}: {e}")
            return None
        finally:
            if conn:
                conn.close()
