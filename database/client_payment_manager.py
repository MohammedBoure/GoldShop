# database/client_payment_manager.py

import mysql.connector
import logging
import json
import math
from typing import List, Dict, Optional
from decimal import Decimal
from datetime import datetime
from .system_logger import active_user_id, log_methods
from .versement_operations import (
    attach_source_payment_to_operation,
    fetch_manual_receipt_number,
    ensure_versement_operation,
    format_versement_operation_number,
    set_manual_receipt_number,
)

@log_methods("ClientPaymentManager")
class ClientPaymentManager:
    """
    Manages client payment history merging both ClientPayments and ClientWalletTransactions.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def update_versement_manual_receipt_number(self, versement_operation_id: int, manual_receipt_number: str) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                if not set_manual_receipt_number(cursor, versement_operation_id, manual_receipt_number):
                    return False
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error updating manual receipt number for versement {versement_operation_id}: {e}")
            return False

    def get_versement_manual_receipt_number(self, versement_operation_id: int) -> str:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                return fetch_manual_receipt_number(cursor, versement_operation_id)
        except Exception as e:
            logging.error(f"Error reading manual receipt number for versement {versement_operation_id}: {e}")
            return ""

    def add_payment(self, client_id: int, amount: float, payment_type: str = 'VERSEMENT_LIBRE', 
                    sale_id: Optional[int] = None, inventory_id: Optional[int] = None, 
                    user_id: Optional[int] = None, notes: str = "",
                    metal_rate_at_payment: float = 0.0, purchased_weight: float = 0.0,
                    metal_purity_at_payment: float = 0.0,
                    source_payment_id: Optional[int] = None,
                    versement_operation_id: Optional[int] = None) -> Optional[int]:
        try:
            amount = float(amount or 0)
            if amount <= 0:
                logging.warning(f"Rejected non-positive payment for client {client_id}: {amount}")
                return None

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                operation_id = ensure_versement_operation(
                    cursor,
                    client_id=client_id,
                    sale_id=sale_id,
                    payment_type=payment_type,
                    source_payment_id=source_payment_id,
                    versement_operation_id=versement_operation_id,
                )
                query = """
                    INSERT INTO ClientPayments 
                    (client_id, sale_id, versement_operation_id, inventory_id, amount, payment_type, user_id, notes,
                     metal_rate_at_payment, purchased_weight, metal_purity_at_payment, source_payment_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(query, (
                    client_id, sale_id, operation_id, inventory_id, amount, payment_type,
                    user_id, notes, metal_rate_at_payment, purchased_weight,
                    metal_purity_at_payment, source_payment_id
                ))
                new_id = cursor.lastrowid
                attach_source_payment_to_operation(cursor, operation_id, new_id)
                conn.commit()
                
                logging.info(f"Payment of {amount} ({payment_type}) added for client {client_id} (ID: {new_id}).")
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
            operation_id = ensure_versement_operation(
                cursor,
                client_id=client_id,
                payment_type='VERSEMENT_LIBRE',
            )
            if not operation_id:
                conn.rollback()
                logging.error(f"Unable to create versement operation for free deposit of client {client_id}.")
                return None
            cursor.execute("""
                INSERT INTO ClientPayments
                (client_id, versement_operation_id, amount, payment_type, user_id, notes,
                 metal_rate_at_payment, purchased_weight, metal_purity_at_payment)
                VALUES (%s, %s, %s, 'VERSEMENT_LIBRE', %s, %s, %s, %s, %s)
            """, (
                client_id, operation_id, amount, user_id, notes,
                metal_rate_at_payment, purchased_weight, metal_purity_at_payment
            ))
            payment_id = cursor.lastrowid
            attach_source_payment_to_operation(cursor, operation_id, payment_id)

            if cash_transaction is not None:
                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (transaction_date, location_id, currency_id, amount, transaction_type,
                     description, session_id, related_payment_id, client_id, user_id)
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    cash_transaction['location_id'],
                    cash_transaction.get('currency_id') or 1,
                    amount,
                    cash_transaction.get('transaction_type') or 'PAYMENT',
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

                if payment_id <= 0 or payment_id in seen_payment_ids:
                    conn.rollback()
                    return None
                seen_payment_ids.add(payment_id)
                cursor.execute("""
                    SELECT client_id, amount, used_amount, payment_type
                    FROM ClientPayments
                    WHERE id = %s
                    FOR UPDATE
                """, (payment_id,))
                payment = cursor.fetchone()
                if (
                    not payment
                    or payment.get('client_id') != client_id
                    or payment.get('payment_type') != 'VERSEMENT_LIBRE'
                ):
                    conn.rollback()
                    return None
                remaining = Decimal(str(payment.get('amount') or 0)) - Decimal(str(payment.get('used_amount') or 0))
                if remaining <= 0:
                    conn.rollback()
                    return None
                cursor.execute("""
                    UPDATE ClientPayments
                    SET used_amount = used_amount + %s
                    WHERE id = %s
                """, (float(remaining), payment_id))
                consumed_total += remaining

            if abs(consumed_total - requested_amount) > Decimal('0.05'):
                conn.rollback()
                return None

            withdrawal_amount = float(consumed_total)
            cursor.execute("""
                INSERT INTO ClientPayments
                (client_id, amount, used_amount, payment_type, user_id, notes)
                VALUES (%s, %s, %s, 'WALLET_USE', %s, %s)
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
                    (transaction_date, location_id, currency_id, amount, transaction_type,
                     description, session_id, related_payment_id, client_id, user_id)
                    VALUES (NOW(), %s, %s, %s, 'WITHDRAWAL', %s, %s, %s, %s, %s)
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

    def get_available_deposits(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query_cp = """
                    SELECT cp.*, i.name as product_name,
                           vo.operation_number, vo.manual_receipt_number,
                           vo.id as versement_operation_id
                    FROM ClientPayments cp
                    LEFT JOIN Inventory i ON cp.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE cp.client_id = %s 
                    AND cp.payment_state IN ('UNUSED', 'PARTIALLY_USED')
                    AND cp.payment_type = 'VERSEMENT_LIBRE'
                    ORDER BY cp.payment_date ASC
                """
                cursor.execute(query_cp, (client_id,))
                deposits = cursor.fetchall()

                query_wallet = """
                    SELECT SUM(CASE WHEN transaction_type = 'DEPOSIT' THEN amount ELSE -amount END) as net
                    FROM ClientWalletTransactions
                    WHERE client_id = %s AND currency_id = 1
                    AND description NOT LIKE 'ACOMPTE_VENTE|%'
                """
                cursor.execute(query_wallet, (client_id,))
                wallet_res = cursor.fetchone()
                net_wallet = float(wallet_res['net'] or 0.0)

                if net_wallet > 0:
                    deposits.append({
                        'id': -999999,
                        'client_id': client_id,
                        'sale_id': None,
                        'inventory_id': None,
                        'amount': net_wallet,
                        'used_amount': 0.0,
                        'remaining_amount': net_wallet,
                        'metal_rate_at_payment': 0.0,
                        'purchased_weight': 0.0,
                        'metal_purity_at_payment': 0.0,
                        'source_payment_id': None,
                        'versement_operation_id': None,
                        'operation_number': '',
                        'manual_receipt_number': '',
                        'payment_type': 'VERSEMENT_LIBRE',
                        'payment_date': datetime.now(),
                        'product_name': 'Solde Portefeuille (Amanat)',
                        'notes': 'Cumul Automatique'
                    })

                return self._normalize_operation_numbers(deposits)
        except Exception as e:
            logging.error(f"Error retrieving available deposits: {e}")
            return []

    def get_ongoing_product_acomptes(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        s.sale_date as payment_date,
                        i.name as product_name,
                        i.barcode,
                        s.id as sale_id,
                        vo.operation_number,
                        vo.manual_receipt_number,
                        vo.id as versement_operation_id,
                        si.item_paid_weight as purchased_weight,
                        si.sold_price,
                        si.sold_weight,
                        si.inventory_id,
                        s.total_amount,
                        s.final_amount,
                        (SELECT COALESCE(SUM(amount), 0) 
                         FROM ClientPayments 
                         WHERE sale_id = s.id AND (inventory_id = i.id OR inventory_id IS NULL)
                         AND payment_type IN ('ACOMPTE_PRODUIT', 'PAIEMENT_FACTURE')
                        ) as exact_item_payment
                    FROM SaleItems si
                    JOIN Sales s ON si.sale_id = s.id
                    JOIN Inventory i ON si.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON vo.client_id = s.client_id AND vo.sale_id = s.id
                    WHERE s.client_id = %s 
                    AND (si.is_delivered = FALSE OR si.is_delivered IS NULL)
                    AND s.payment_status != 'Paid'
                    ORDER BY s.sale_date ASC
                """
                cursor.execute(query, (client_id,))
                results = cursor.fetchall()
                
                for r in results:
                    exact_payment = float(r.get('exact_item_payment') or 0)
                    if exact_payment > 0:
                        r['amount'] = exact_payment
                    else:
                        sold_price = float(r.get('sold_price') or 0)
                        sold_weight = float(r.get('sold_weight') or 1)
                        paid_w = float(r.get('purchased_weight') or 0)
                        total_amt = float(r.get('total_amount') or 1)
                        final_amt = float(r.get('final_amount') or 1)
                        
                        discount_ratio = final_amt / total_amt if total_amt > 0 else 1.0
                        net_sold_price = sold_price * discount_ratio
                        rate = net_sold_price / sold_weight if sold_weight > 0 else 0
                        r['amount'] = paid_w * rate
                        
                    r['payment_type'] = 'ACOMPTE_PRODUIT'
                return self._normalize_operation_numbers(results)
        except Exception as e:
            import logging
            logging.error(f"Error ongoing acomptes: {e}")
            return []
    def get_payments_by_client(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        cp.id, cp.sale_id, cp.versement_operation_id,
                        vo.operation_number, vo.manual_receipt_number,
                        cp.inventory_id, cp.amount, cp.payment_type, cp.notes,
                        cp.payment_date, cp.used_amount, cp.remaining_amount,
                        cp.metal_rate_at_payment, cp.purchased_weight,
                        cp.metal_purity_at_payment, cp.source_payment_id,
                        i.name as product_name, i.barcode
                    FROM ClientPayments cp
                    LEFT JOIN Inventory i ON cp.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE cp.client_id = %s 

                    UNION ALL

                    SELECT 
                        -cwt.id as id, 
                        NULL as sale_id, 
                        NULL as versement_operation_id,
                        '' as operation_number,
                        '' as manual_receipt_number,
                        NULL as inventory_id,
                        cwt.amount, 
                        CASE 
                            WHEN cwt.transaction_type = 'DEPOSIT' THEN 'VERSEMENT_LIBRE'
                            WHEN cwt.transaction_type = 'WITHDRAWAL' THEN 'WALLET_USE'
                            ELSE cwt.transaction_type 
                        END as payment_type, 
                        cwt.description as notes, 
                        cwt.transaction_date as payment_date, 
                        0.0 as used_amount,
                        cwt.amount as remaining_amount,
                        0.0 as metal_rate_at_payment,
                        0.0 as purchased_weight, 
                        0.0 as metal_purity_at_payment,
                        NULL as source_payment_id,
                        'Opération Portefeuille' as product_name,
                        NULL as barcode
                    FROM ClientWalletTransactions cwt
                    WHERE cwt.client_id = %s
                    AND cwt.description NOT LIKE 'ACOMPTE_VENTE|%'

                    UNION ALL

                    SELECT
                        (-1000000000 - s.id) as id,
                        s.id as sale_id,
                        NULL as versement_operation_id,
                        '' as operation_number,
                        '' as manual_receipt_number,
                        NULL as inventory_id,
                        COALESCE(NULLIF(s.final_amount, 0), NULLIF(s.total_amount, 0), NULLIF(s.total_facon, 0), s.remaining_amount, 0) as amount,
                        CASE
                            WHEN s.source_type = 'LEGACY_OPENING_BALANCE' THEN 'LEGACY_OPENING_BALANCE'
                            ELSE 'LEGACY_CLIENT_CREDIT'
                        END as payment_type,
                        CONCAT(
                            CASE WHEN COALESCE(s.legacy_source_ref, '') <> '' THEN CONCAT(s.legacy_source_ref, ' | ') ELSE '' END,
                            COALESCE(NULLIF(s.legacy_description, ''), 'Crédit client ancien')
                        ) as notes,
                        s.sale_date as payment_date,
                        COALESCE(s.paid_amount, 0.0) as used_amount,
                        COALESCE(s.remaining_amount, 0.0) as remaining_amount,
                        0.0 as metal_rate_at_payment,
                        COALESCE(NULLIF(s.total_weight, 0), s.remaining_weight, 0.0) as purchased_weight,
                        0.0 as metal_purity_at_payment,
                        NULL as source_payment_id,
                        COALESCE(NULLIF(s.legacy_description, ''), 'Crédit client ancien') as product_name,
                        NULL as barcode
                    FROM Sales s
                    WHERE s.client_id = %s
                      AND s.source_type IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')
                    
                    ORDER BY payment_date DESC
                """
                cursor.execute(query, (client_id, client_id, client_id))
                return self._normalize_operation_numbers(cursor.fetchall())
        except Exception as e:
            logging.error(f"Error retrieving client payments {client_id}: {e}")
            return []

    def get_all_payments_history(self, start_date=None, end_date=None) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT cp.*, c.name as client_name, i.name as product_name,
                           vo.operation_number, vo.manual_receipt_number
                    FROM ClientPayments cp
                    JOIN Clients c ON cp.client_id = c.id
                    LEFT JOIN Inventory i ON cp.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE 1=1
                """
                params = []
                if start_date and end_date:
                    query += " AND DATE(cp.payment_date) BETWEEN %s AND %s"
                    params.extend([start_date, end_date])
                query += " ORDER BY cp.payment_date DESC"
                cursor.execute(query, tuple(params))
                return self._normalize_operation_numbers(cursor.fetchall())
        except Exception as e:
            return []

    @staticmethod
    def _normalize_operation_numbers(rows):
        for row in rows or []:
            operation_id = row.get('versement_operation_id')
            row['operation_number'] = format_versement_operation_number(
                operation_id,
                row.get('operation_number', ''),
            )
        return rows

    def delete_payment(self, payment_id: int, manual_refund: Optional[Dict] = None) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. جلب بيانات الدفعة
            cursor.execute("SELECT * FROM ClientPayments WHERE id = %s FOR UPDATE", (payment_id,))
            payment = cursor.fetchone()
            if not payment:
                conn.rollback()
                return False

            sale_id = payment.get('sale_id')
            if not sale_id and float(payment.get('used_amount') or 0) > 0.001:
                conn.rollback()
                logging.warning(f"Rejected deletion of consumed free payment {payment_id}.")
                return False

            source_payment_id = int(payment.get('source_payment_id') or 0)
            cash_refund_count = self._reverse_linked_cash_transactions(cursor, payment)
            if sale_id and source_payment_id <= 0 and cash_refund_count == 0:
                if not self._record_manual_legacy_refund(cursor, payment, manual_refund):
                    conn.rollback()
                    logging.warning(
                        f"Rejected deletion of sale payment {payment_id} without a linked cash movement."
                    )
                    return False
            
            # 2. إذا كانت الدفعة مرتبطة بفاتورة مبيعات
            if sale_id:
                cursor.execute("SELECT final_amount, total_weight, paid_amount, paid_weight FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
                sale = cursor.fetchone()
                
                if sale:
                    final_amount = float(sale['final_amount'] or 0)
                    total_weight = float(sale['total_weight'] or 0)
                    current_paid = float(sale['paid_amount'] or 0)
                    current_paid_w = float(sale['paid_weight'] or 0)

                    payment_amount = float(payment['amount'] or 0)
                    payment_weight = float(payment['purchased_weight'] or 0)

                    # حساب المجاميع الجديدة بعد حذف الدفعة
                    new_paid_amount = max(0.0, current_paid - payment_amount)
                    new_paid_weight = max(0.0, current_paid_w - payment_weight)

                    new_remaining_amount = max(0.0, final_amount - new_paid_amount)
                    new_remaining_weight = max(0.0, total_weight - new_paid_weight)

                    if new_remaining_amount <= 0.05 and new_remaining_weight <= 0.005:
                        new_status = 'Paid'
                    elif new_paid_amount > 0:
                        new_status = 'Partial'
                    else:
                        new_status = 'Unpaid'

                    # 🟢 أ. تحديث المبيعات (Sales)
                    cursor.execute("""
                        UPDATE Sales 
                        SET paid_amount = %s, payment_status = %s,
                            paid_weight = %s, remaining_weight = %s
                        WHERE id = %s
                    """, (new_paid_amount, new_status, new_paid_weight, new_remaining_weight, sale_id))

                    # 🟢 ب. تحديث المخزون بدقة (Inventory) باستخدام الدالة الجديدة
                    self._distribute_remaining_weight_to_inventory(cursor, sale_id, new_remaining_weight)

            if source_payment_id > 0:
                cursor.execute("""
                    UPDATE ClientPayments
                    SET used_amount = GREATEST(0, used_amount - %s)
                    WHERE id = %s
                """, (float(payment.get('amount') or 0), source_payment_id))

            # 3. حذف الدفعة من السجل
            cursor.execute("DELETE FROM ClientPayments WHERE id = %s", (payment_id,))
            conn.commit()
            return True

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Error deleting payment {payment_id}: {e}")
            return False
        finally:
            if conn: conn.close()

    @staticmethod
    def _can_regularize_legacy_payment(operator: Dict) -> bool:
        if not operator or not operator.get('is_active'):
            return False
        if operator.get('role') == 'Admin':
            return True
        raw_permissions = operator.get('permissions') or '[]'
        try:
            permissions = json.loads(raw_permissions) if isinstance(raw_permissions, str) else raw_permissions
        except (TypeError, ValueError):
            return False
        return isinstance(permissions, list) and 'act_sale_correction' in permissions

    def _record_manual_legacy_refund(self, cursor, payment: Dict,
                                     manual_refund: Optional[Dict]) -> bool:
        """
        Record an explicit refund for an old sale payment whose cash receipt was
        never linked. This does not guess a historic movement; it records the
        administrator's current, documented cash-out decision.
        """
        if not manual_refund:
            return False
        reason = str(manual_refund.get('reason') or '').strip()
        try:
            location_id = int(manual_refund.get('location_id') or 0)
            operator_id = int(active_user_id.get())
            amount = float(payment.get('amount') or 0)
        except (TypeError, ValueError):
            return False
        if not reason or location_id <= 0 or not math.isfinite(amount) or amount <= 0:
            return False

        cursor.execute("""
            SELECT id, role, is_active, permissions
            FROM Users
            WHERE id = %s
            FOR UPDATE
        """, (operator_id,))
        operator = cursor.fetchone()
        if not self._can_regularize_legacy_payment(operator):
            logging.warning(
                f"Rejected legacy payment regularization for payment {payment['id']} by user {operator_id}."
            )
            return False

        cursor.execute("""
            SELECT id
            FROM TreasuryLocations
            WHERE id = %s AND is_active = TRUE
            FOR UPDATE
        """, (location_id,))
        if not cursor.fetchone():
            logging.warning(
                f"Rejected legacy payment regularization for payment {payment['id']} with location {location_id}."
            )
            return False

        currency_id = int(payment.get('currency_id') or manual_refund.get('currency_id') or 1)
        description = f"Regularisation paiement ancien #{payment['id']} | {reason}"
        cursor.execute("""
            INSERT INTO MoneyTransactions
            (transaction_date, client_id, location_id, currency_id, amount,
             transaction_type, description, session_id, related_sale_id,
             related_payment_id, user_id)
            VALUES (NOW(), %s, %s, %s, %s, 'REFUND', %s, %s, %s, %s, %s)
        """, (
            payment.get('client_id'),
            location_id,
            currency_id,
            -amount,
            description,
            manual_refund.get('session_id'),
            payment.get('sale_id'),
            payment['id'],
            operator_id,
        ))
        details = {
            'payment_id': payment['id'],
            'sale_id': payment.get('sale_id'),
            'client_id': payment.get('client_id'),
            'operator_id': operator_id,
            'operator_role': operator.get('role'),
            'refund_amount': amount,
            'location_id': location_id,
            'reason': reason,
        }
        cursor.execute("""
            INSERT INTO SystemLogs (user_id, module, action, details, ip_address, log_date)
            VALUES (%s, 'Payments', 'LEGACY_PAYMENT_REFUND', %s, '127.0.0.1', NOW())
        """, (operator_id, json.dumps(details, ensure_ascii=False, default=str)))
        return True

    @staticmethod
    def _reverse_linked_cash_transactions(cursor, payment: Dict) -> int:
        """
        Reverse only cash entries explicitly linked to the payment being deleted.
        Payments funded from a stored balance must not create a cash refund.
        """
        payment_id = payment['id']
        cursor.execute("""
            SELECT location_id, currency_id, amount, session_id, related_sale_id, client_id
            FROM MoneyTransactions
            WHERE related_payment_id = %s AND amount > 0
        """, (payment_id,))
        transactions = cursor.fetchall()
        refund_count = 0

        for transaction in transactions:
            amount = float(transaction.get('amount') or 0)
            if amount <= 0:
                continue
            related_sale_id = transaction.get('related_sale_id') or payment.get('sale_id')
            client_id = transaction.get('client_id') or payment.get('client_id')
            cursor.execute("""
                INSERT INTO MoneyTransactions
                (transaction_date, client_id, location_id, currency_id, amount,
                 transaction_type, description, session_id, related_sale_id)
                VALUES (NOW(), %s, %s, %s, %s, 'REFUND', %s, %s, %s)
            """, (
                client_id,
                transaction['location_id'],
                transaction['currency_id'],
                -amount,
                f"Annulation Paiement #{payment_id}",
                transaction.get('session_id'),
                related_sale_id,
            ))
            refund_count += 1
        return refund_count

    def _distribute_remaining_weight_to_inventory(self, cursor, sale_id: int, total_remaining_weight: float):
        """
        يوزع الوزن المتبقي بدقة متناهية على المخزون (Inventory) وتفاصيل الفاتورة (SaleItems)
        لمنع أي تناقض في البيانات بين الواجهات.
        """
        # 🟢 قمنا بإضافة جلب الـ 'id' الخاص بجدول SaleItems
        cursor.execute("SELECT id, inventory_id, sold_weight FROM SaleItems WHERE sale_id = %s", (sale_id,))
        items = cursor.fetchall()
        
        if not items: return
        
        total_sold_weight = sum(float(item['sold_weight'] or 0.0) for item in items)
        distributed_weight = 0.0
        
        for i, item in enumerate(items):
            si_id = item['id']  # معرف سطر التفاصيل
            inv_id = item['inventory_id']
            i_weight = float(item['sold_weight'] or 0.0)
            
            if i == len(items) - 1:
                i_rem_w = max(0.0, total_remaining_weight - distributed_weight)
            else:
                proportion = (i_weight / total_sold_weight) if total_sold_weight > 0 else 0
                i_rem_w = round(total_remaining_weight * proportion, 2)
                distributed_weight += i_rem_w

            # 🟢 حساب الوزن المدفوع لهذه القطعة تحديداً
            i_paid_w = max(0.0, i_weight - i_rem_w)

            # 1. تحديث جدول SaleItems (هذا السطر هو الذي يصحح واجهة التفاصيل!)
            cursor.execute("""
                UPDATE SaleItems 
                SET item_paid_weight = %s 
                WHERE id = %s
            """, (i_paid_w, si_id))
                
            # 2. تحديث جدول Inventory (لتصحيح بيانات المخزون)
            cursor.execute("""
                UPDATE Inventory 
                SET remaining_weight = CASE WHEN weight IS NOT NULL THEN LEAST(weight, %s) ELSE %s END,
                    status = CASE WHEN %s <= 0.005 THEN 'Sold' ELSE 'Partially_Sold' END
                WHERE id = %s AND status != 'Available'
            """, (i_rem_w, i_rem_w, i_rem_w, inv_id))

    def _update_inventory_status_from_sale(self, sale_id: int):
        """
        تحديث حالة المخزون بناءً على الوزن الرسمي المتبقي في الفاتورة
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # جلب الوزن المتبقي الرسمي من المبيعات ليكون هو المصدر المرجعي الأساسي
                cursor.execute("SELECT remaining_weight FROM Sales WHERE id = %s", (sale_id,))
                sale = cursor.fetchone()
                
                if sale:
                    rem_weight = float(sale['remaining_weight'] or 0.0)
                    self._distribute_remaining_weight_to_inventory(cursor, sale_id, rem_weight)
                    
                conn.commit()
        except Exception as e:
            logging.error(f"Error updating inventory status: {e}")
