import json
import logging
import math
from typing import Dict, Optional

from ..deletion_archive import archive_operational_deletion
from ..system_logger import active_user_id


class ClientPaymentDeletionMixin:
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

            sale_snapshot = None
            if sale_id:
                cursor.execute("SELECT * FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
                sale_snapshot = cursor.fetchone()

            cursor.execute("""
                SELECT *
                FROM MoneyTransactions
                WHERE related_payment_id = %s
                ORDER BY id
            """, (payment_id,))
            linked_cash_transactions = cursor.fetchall() or []
            try:
                deleted_by_user_id = int(active_user_id.get() or 0) or payment.get('user_id')
            except (TypeError, ValueError):
                deleted_by_user_id = payment.get('user_id')
            archive_operational_deletion(
                cursor,
                "CLIENT_PAYMENT",
                payment_id,
                {
                    "ClientPayments": [payment],
                    "MoneyTransactions": linked_cash_transactions,
                    "Sales": [sale_snapshot] if sale_snapshot else [],
                },
                document_number=payment.get('receipt_number') or f"PAY-{payment_id}",
                client_id=payment.get('client_id'),
                deleted_by_user_id=deleted_by_user_id,
                reason="delete_payment",
                metadata={
                    "mode": "archived_hard_delete",
                    "visual_trace_policy": "remove_active_rows",
                },
            )

            source_payment_id = int(payment.get('source_payment_id') or 0)
            self._delete_linked_cash_transactions(cursor, payment)
            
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
    def _delete_linked_cash_transactions(cursor, payment: Dict) -> int:
        payment_id = payment['id']
        cursor.execute(
            "DELETE FROM MoneyTransactions WHERE related_payment_id = %s",
            (payment_id,),
        )
        return int(cursor.rowcount or 0)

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
