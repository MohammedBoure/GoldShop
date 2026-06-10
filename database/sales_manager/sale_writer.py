"""
database/sales_manager/sale_writer.py
--------------
عمليات الكتابة الأساسية للمبيعات:
  - create_sale_transaction  ← إنشاء فاتورة جديدة
  - delete_sale              ← حذف فاتورة وإعادة المخزون
  - force_correct_sale_and_item ← تصحيح إداري لفاتورة موجودة
"""

import logging
import math
import json
from database.deletion_archive import archive_operational_deletion
from database.system_logger import active_user_id
from database.versement_operations import (
    VERSEMENT_LIBRE,
    VERSEMENT_PRODUIT,
    ensure_client_payment_receipt,
    ensure_facture_number,
    ensure_versement_operation,
)

logger = logging.getLogger("JEWELLERY_SYS")


class SaleWriter:
    def __init__(self, db):
        self.db = db

    def _release_stale_sale_references(self, cursor, sale_id: int, deleted_by_user_id: int = None) -> bool:
        """Clear active links pointing to a sale row that is already absent."""
        cursor.execute(
            """
            SELECT *
            FROM ClientVersements
            WHERE linked_sale_id = %s
            ORDER BY updated_at DESC, id DESC
            FOR UPDATE
            """,
            (sale_id,),
        )
        versements = cursor.fetchall() or []
        cursor.execute(
            """
            SELECT *
            FROM ClientCommands
            WHERE linked_sale_id = %s
            FOR UPDATE
            """,
            (sale_id,),
        )
        commands = cursor.fetchall() or []
        cursor.execute(
            """
            SELECT *
            FROM VersementOperations
            WHERE sale_id = %s
            FOR UPDATE
            """,
            (sale_id,),
        )
        operations = cursor.fetchall() or []
        cursor.execute(
            """
            SELECT *
            FROM ClientPayments
            WHERE sale_id = %s
            ORDER BY id
            FOR UPDATE
            """,
            (sale_id,),
        )
        payments = cursor.fetchall() or []
        payment_ids = [int(row["id"]) for row in payments if row.get("id")]

        money_filter = "related_sale_id = %s"
        money_params = [sale_id]
        if payment_ids:
            placeholders = ", ".join(["%s"] * len(payment_ids))
            money_filter = f"({money_filter} OR related_payment_id IN ({placeholders}))"
            money_params.extend(payment_ids)
        cursor.execute(
            f"SELECT * FROM MoneyTransactions WHERE {money_filter} ORDER BY id FOR UPDATE",
            tuple(money_params),
        )
        money_transactions = cursor.fetchall() or []
        cursor.execute(
            """
            SELECT *
            FROM ClientWalletTransactions
            WHERE description LIKE %s AND transaction_type = 'DEPOSIT'
            ORDER BY id
            FOR UPDATE
            """,
            (f"ACOMPTE_VENTE|%Vente #{sale_id}%",),
        )
        wallet_transactions = cursor.fetchall() or []

        if not any((versements, commands, operations, payments, money_transactions, wallet_transactions)):
            return False

        client_id = None
        for row in versements + commands + payments:
            if row.get("client_id"):
                client_id = row.get("client_id")
                break
        archive_operational_deletion(
            cursor,
            "FACTURE_STALE_LINK",
            sale_id,
            {
                "ClientVersements": versements,
                "ClientCommands": commands,
                "VersementOperations": operations,
                "ClientPayments": payments,
                "MoneyTransactions": money_transactions,
                "ClientWalletTransactions": wallet_transactions,
            },
            document_number=f"F-{sale_id}",
            client_id=client_id,
            deleted_by_user_id=deleted_by_user_id,
            reason="release_stale_sale_references",
            metadata={
                "mode": "stale_link_release",
                "visual_trace_policy": "clear_active_orphan_links",
            },
        )

        if money_transactions:
            money_ids = [int(row["id"]) for row in money_transactions if row.get("id")]
            if money_ids:
                placeholders = ", ".join(["%s"] * len(money_ids))
                cursor.execute(
                    f"DELETE FROM MoneyTransactions WHERE id IN ({placeholders})",
                    tuple(money_ids),
                )
        cursor.execute("""
            UPDATE ClientCommands
            SET linked_sale_id = NULL,
                updated_at = NOW()
            WHERE linked_sale_id = %s
        """, (sale_id,))
        cursor.execute("""
            UPDATE ClientVersementItems
            SET sale_item_id = NULL,
                updated_at = NOW()
            WHERE sale_item_id IN (
                SELECT id
                FROM SaleItems
                WHERE sale_id = %s
            )
        """, (sale_id,))
        cursor.execute("""
            UPDATE VersementOperations
            SET sale_id = NULL,
                updated_at = NOW()
            WHERE sale_id = %s
        """, (sale_id,))
        cursor.execute("""
            UPDATE ClientVersements
            SET linked_sale_id = NULL,
                status = CASE WHEN status = 'INVOICED' THEN 'PAID' ELSE status END,
                invoiced_at = NULL,
                updated_at = NOW()
            WHERE linked_sale_id = %s
        """, (sale_id,))
        cursor.execute("DELETE FROM ClientPayments WHERE sale_id = %s", (sale_id,))
        cursor.execute("DELETE FROM SaleItems WHERE sale_id = %s", (sale_id,))
        cursor.execute(
            "DELETE FROM ClientWalletTransactions WHERE description LIKE %s AND transaction_type = 'DEPOSIT'",
            (f"ACOMPTE_VENTE|%Vente #{sale_id}%",),
        )
        logger.warning("Released stale active references for missing sale #%s.", sale_id)
        return True

    def create_sale_transaction(self, client_id, items, discount, paid_amount):
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            total_amount = 0.0
            total_cost   = 0.0
            total_weight = 0.0
            total_pure_gold_value = 0.0

            # 1. Calculate totals and costs for each item
            for item in items:
                item_type  = item.get('item_type', 'WEIGHT')
                sell_price = float(item.get('selling_price') or item.get('sold_price') or item.get('cart_line_total') or 0)
                weight     = float(item.get('weight') or item.get('sold_weight') or item.get('cart_sold_weight') or 0)
                qty        = int(item.get('quantity') or item.get('sold_qty') or item.get('cart_sold_qty') or 1)
                allocated_payment = float(item.get('allocated_payment', 0))

                if abs(sell_price - allocated_payment) <= 0.5:
                    allocated_payment = sell_price
                    item['allocated_payment'] = sell_price

                if item_type == 'WEIGHT':
                    metal_rate    = float(item.get('metal_cost_per_gram') or 0)
                    labor_rate    = float(item.get('labor_cost_per_gram') or 0)
                    real_item_cost = (metal_rate + labor_rate) * weight
                    pure_gold     = metal_rate * weight
                else:
                    orig_cost = float(item.get('total_cost') or item.get('initial_cost') or item.get('cost_price') or 0)
                    orig_qty  = int(item.get('cart_max_qty') or item.get('remaining_quantity') or 1)
                    unit_cost = (orig_cost / orig_qty) if orig_qty > 0 else orig_cost
                    real_item_cost = unit_cost * qty
                    pure_gold = 0.0

                item['real_calculated_cost'] = real_item_cost
                total_amount           += sell_price
                total_cost             += real_item_cost
                total_weight           += weight
                total_pure_gold_value  += pure_gold

            # 2. Finalize sale amounts and payment status
            discount     = round(float(discount or 0), 2)
            paid_amount  = round(float(paid_amount or 0), 2)
            final_amount = round(total_amount - discount, 2)
            total_facon  = max(0.0, round(final_amount - total_pure_gold_value, 2))
            total_weight = round(total_weight, 3)

            if paid_amount >= (final_amount - 0.05):
                payment_status   = 'Paid'
                paid_amount      = final_amount
                paid_weight      = total_weight
                remaining_weight = 0.0
            else:
                payment_status   = 'Partial' if paid_amount > 0.01 else 'Unpaid'
                payment_ratio    = min(1.0, max(0.0, (paid_amount / final_amount) if final_amount > 0 else 1.0))
                paid_weight      = round(total_weight * payment_ratio, 3)
                remaining_weight = max(0.0, round(total_weight - paid_weight, 3))

            if not client_id:
                client_id = 1
            if paid_amount < (final_amount - 0.05):
                conn.rollback()
                return False, "Partial purchases must be created as VERSEMENT, not FACTURE."

            # 3. Insert into Sales table
            cursor.execute("""
                INSERT INTO Sales (
                    client_id, total_weight, total_cost, total_amount, discount, total_facon,
                    final_amount, paid_amount, paid_weight, remaining_weight,
                    payment_status, sale_date
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            """, (client_id, total_weight, total_cost, total_amount, discount, total_facon,
                  final_amount, paid_amount, paid_weight, remaining_weight, payment_status))
            sale_id = cursor.lastrowid
            facture_sequence, facture_number = ensure_facture_number(cursor, sale_id)
            if not facture_number:
                conn.rollback()
                return False, "Unable to reserve facture number."

            # 4. Insert Sale Items and Update Inventory
            actual_paid_weight = 0.0
            for item in items:
                inventory_id      = item.get('id') or item.get('inventory_id')
                price             = float(item.get('selling_price') or item.get('sold_price') or item.get('cart_line_total') or 0)
                weight            = float(item.get('weight') or item.get('sold_weight') or item.get('cart_sold_weight') or 0)
                qty               = int(item.get('quantity') or item.get('sold_qty') or item.get('cart_sold_qty') or 1)
                item_type         = item.get('item_type', 'WEIGHT')
                ratio_discount    = (final_amount / total_amount) if total_amount > 0 else 1.0
                net_price         = price * ratio_discount
                allocated_payment = float(item.get('allocated_payment', net_price))
                item_paid_ratio   = min(1.0, max(0.0, (allocated_payment / net_price) if net_price > 0 else 1.0))
                if item_type == 'WEIGHT' and item.get('allocated_paid_weight') is not None:
                    item_paid_weight = round(
                        min(weight, max(0.0, float(item.get('allocated_paid_weight') or 0.0))),
                        3
                    )
                    item_paid_ratio = (item_paid_weight / weight) if weight > 0 else item_paid_ratio
                else:
                    item_paid_weight = round(weight * item_paid_ratio, 3)
                item_cost         = float(item.get('real_calculated_cost') or 0)
                metal_rate        = float(item.get('metal_cost_per_gram') or item.get('metal_rate_at_sale') or 0)
                is_delivered      = item_paid_ratio >= 0.99
                actual_paid_weight += item_paid_weight

                cursor.execute("""
                    INSERT INTO SaleItems
                    (sale_id, inventory_id, sold_price, sold_weight, cost_price, metal_rate_at_sale, item_paid_weight, is_delivered)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (sale_id, inventory_id, price, weight, item_cost, metal_rate, item_paid_weight, is_delivered))

                cursor.execute("SELECT remaining_weight, remaining_quantity FROM Inventory WHERE id = %s FOR UPDATE", (inventory_id,))
                inv_data = cursor.fetchone()

                if inv_data:
                    old_rem_w = float(inv_data['remaining_weight'] or 0)
                    old_rem_q = int(inv_data['remaining_quantity'] or 0)
                    new_rem_w = max(0.0, round(old_rem_w - item_paid_weight, 3))

                    if item_type == 'WEIGHT':
                        is_empty  = (new_rem_w <= 0.005)
                        new_rem_q = 0 if is_empty else 1
                    else:
                        is_empty  = (old_rem_q - qty <= 0)
                        new_rem_q = max(0, old_rem_q - qty) if item_paid_ratio >= 0.99 else old_rem_q

                    new_status = 'Sold' if is_empty else 'Partially_Sold'
                    reserved_client = client_id if (not is_empty and client_id != 1) else None

                    cursor.execute("""
                        UPDATE Inventory
                        SET remaining_weight = %s, remaining_quantity = %s, status = %s,
                            sold_at   = IF(%s = 'Sold', NOW(), sold_at),
                            sold_price = IF(%s = 'Sold', %s, sold_price),
                            reserved_for_client_id = COALESCE(reserved_for_client_id, %s)
                        WHERE id = %s
                    """, (new_rem_w, new_rem_q, new_status, new_status, new_status, price, reserved_client, inventory_id))

            actual_paid_weight = round(min(total_weight, actual_paid_weight), 3)
            remaining_weight = max(0.0, round(total_weight - actual_paid_weight, 3))
            amount_is_paid = paid_amount >= (final_amount - 0.05)
            if amount_is_paid:
                paid_amount = final_amount
            if amount_is_paid and remaining_weight <= 0.005:
                payment_status = 'Paid'
            elif paid_amount > 0.01 or actual_paid_weight > 0.005:
                payment_status = 'Partial'
            else:
                payment_status = 'Unpaid'

            cursor.execute("""
                UPDATE Sales
                SET paid_amount = %s, paid_weight = %s, remaining_weight = %s,
                    payment_status = %s
                WHERE id = %s
            """, (paid_amount, actual_paid_weight, remaining_weight, payment_status, sale_id))

            # Initial sale money is already represented by the Sale row and the
            # cash-box SALE transaction. Partial product deposits are recorded
            # separately by POSCheckoutManager as ClientPayments.

            conn.commit()
            return True, sale_id

        except Exception as e:
            if conn: conn.rollback()
            return False, str(e)
        finally:
            if conn: conn.close()

    def create_facture_from_versement(self, versement_id: int, user_id: int = None, cart_items: List[Dict] = None):
        """
        Create a final FACTURE from a completed top-level VERSEMENT.
        If cart_items is provided, they will be used as the final sale items
        (with allocated_payment and allocated_paid_weight already computed).
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. قراءة الـ Versement
            cursor.execute("SELECT * FROM ClientVersements WHERE id = %s FOR UPDATE", (versement_id,))
            versement = cursor.fetchone()
            if not versement:
                conn.rollback()
                return False, "Versement introuvable."

            # 2. جلب جميع دفعات الـ Versement الصالحة
            cursor.execute("""
                SELECT *
                FROM ClientVersementPayments
                WHERE versement_id = %s
                AND (
                    GREATEST(COALESCE(amount_base, 0), COALESCE(amount, 0)) > 0.05
                    OR COALESCE(paid_weight, 0) > 0.005
                )
                AND COALESCE(source_type, '') NOT IN ('CORRECTION', 'REVERSAL')
                AND NOT EXISTS (
                    SELECT 1
                    FROM ClientVersementPayments rev
                    WHERE rev.versement_id = ClientVersementPayments.versement_id
                        AND rev.source_type = 'CORRECTION'
                        AND rev.payment_method = 'REVERSAL'
                        AND rev.notes LIKE CONCAT('%REVERSAL_OF_CVP:', ClientVersementPayments.id, '%')
                )
                ORDER BY payment_date ASC, id ASC
            """, (versement_id,))
            versement_payments = cursor.fetchall() or []

            total_paid_amount = 0.0
            total_paid_weight = 0.0
            for p in versement_payments:
                total_paid_amount += float(p.get("amount_base") or p.get("amount") or 0)
                total_paid_weight += float(p.get("paid_weight") or 0)

            total_amount = float(versement.get("total_amount") or 0)
            total_weight = float(versement.get("total_weight") or 0)

            if total_paid_amount < total_amount - 0.05 or total_paid_weight < total_weight - 0.005:
                conn.rollback()
                return False, "Le versement n'est pas encore complet."

            # 3. إنشاء الفاتورة
            total_cost = 0.0
            total_facon = max(0.0, total_amount)

            cursor.execute("""
                INSERT INTO Sales (
                    client_id, total_weight, total_cost, total_amount, discount, total_facon,
                    final_amount, paid_amount, paid_weight, remaining_weight,
                    payment_status, source_versement_id, sale_date
                ) VALUES (%s, %s, %s, %s, 0, %s, %s, %s, %s, 0, 'Paid', %s, NOW())
            """, (
                versement.get("client_id"),
                total_weight,
                total_cost,
                total_amount,
                total_facon,
                total_amount,
                total_paid_amount,
                total_paid_weight,
                versement_id,
            ))
            sale_id = cursor.lastrowid

            from database.versement_operations import ensure_facture_number
            facture_sequence, facture_number = ensure_facture_number(cursor, sale_id)
            if not facture_number:
                conn.rollback()
                return False, "Impossible de générer un numéro de facture."

            # 4. إضافة عناصر الفاتورة
            #    إذا تم تمرير cart_items، استخدمها (تحتوي على التوزيع الصحيح للوزن)
            #    وإلا استخدم ClientVersementItems القديمة
            if cart_items:
                # استخدام cart_items الواردة من النافذة (محسوبة مسبقاً)
                for item in cart_items:
                    inv_id = item.get('id') or item.get('inventory_id')
                    if not inv_id:
                        continue
                    sold_price = float(item.get('cart_line_total', 0))
                    sold_weight = float(item.get('cart_sold_weight', 0))
                    item_paid_weight = float(item.get('allocated_paid_weight', 0))
                    if sold_weight > 0 and item_paid_weight > sold_weight + 0.001:
                        item_paid_weight = sold_weight  # sécurité
                    is_delivered = item_paid_weight >= sold_weight - 0.001

                    cursor.execute("""
                        INSERT INTO SaleItems
                        (sale_id, inventory_id, sold_price, sold_weight, cost_price,
                        metal_rate_at_sale, item_paid_weight, is_delivered, delivery_date)
                        VALUES (%s, %s, %s, %s, 0, %s, %s, %s, NOW())
                    """, (
                        sale_id,
                        inv_id,
                        sold_price,
                        sold_weight,
                        float(item.get('metal_cost_per_gram', 0)),
                        item_paid_weight,
                        is_delivered,
                    ))

                    # تحديث المخزون بناءً على الوزن المدفوع فقط
                    cursor.execute("""
                        UPDATE Inventory
                        SET remaining_weight = GREATEST(0, remaining_weight - %s),
                            remaining_quantity = CASE
                                WHEN item_type = 'WEIGHT' AND remaining_weight - %s <= 0.005 THEN 0
                                WHEN item_type = 'PIECE' THEN GREATEST(0, remaining_quantity - 1)
                                ELSE remaining_quantity
                            END,
                            status = CASE
                                WHEN item_type = 'WEIGHT' AND remaining_weight - %s <= 0.005 THEN 'Sold'
                                WHEN item_type = 'PIECE' AND remaining_quantity - 1 <= 0 THEN 'Sold'
                                ELSE 'Partially_Sold'
                            END,
                            sold_at = IF(
                                (item_type = 'WEIGHT' AND remaining_weight - %s <= 0.005) OR
                                (item_type = 'PIECE' AND remaining_quantity - 1 <= 0),
                                COALESCE(sold_at, NOW()),
                                sold_at
                            ),
                            sold_price = IF(
                                (item_type = 'WEIGHT' AND remaining_weight - %s <= 0.005) OR
                                (item_type = 'PIECE' AND remaining_quantity - 1 <= 0),
                                COALESCE(sold_price, %s),
                                sold_price
                            ),
                            reserved_for_client_id = NULL
                        WHERE id = %s
                    """, (item_paid_weight, item_paid_weight, item_paid_weight, item_paid_weight,
                        item_paid_weight, sold_price, inv_id))

            else:
                # Fallback: استخدم ClientVersementItems كما في الكود القديم
                cursor.execute("""
                    SELECT *
                    FROM ClientVersementItems
                    WHERE versement_id = %s
                    ORDER BY id ASC
                """, (versement_id,))
                items = cursor.fetchall() or []
                for item in items:
                    inv_id = item.get("inventory_id")
                    if not inv_id:
                        continue
                    item_amount = float(item.get("total_amount") or 0)
                    item_weight = float(item.get("total_weight") or 0)
                    cursor.execute("""
                        INSERT INTO SaleItems
                        (sale_id, inventory_id, sold_price, sold_weight, cost_price,
                        metal_rate_at_sale, item_paid_weight, is_delivered, delivery_date)
                        VALUES (%s, %s, %s, %s, 0, %s, %s, TRUE, NOW())
                    """, (
                        sale_id,
                        inv_id,
                        item_amount,
                        item_weight,
                        float(item.get("metal_rate_reference") or 0),
                        item_weight,
                    ))
                    cursor.execute("""
                        UPDATE Inventory
                        SET status = 'Sold',
                            remaining_weight = 0,
                            remaining_quantity = 0,
                            sold_at = COALESCE(sold_at, NOW()),
                            sold_price = COALESCE(sold_price, %s),
                            reserved_for_client_id = NULL
                        WHERE id = %s
                    """, (item_amount, inv_id))

            # 5. تحويل كل دفعة إلى ClientPayment مرتبط بالفاتورة الجديدة (نفس الكود القديم)
            from database.versement_operations import ensure_versement_operation, ensure_client_payment_receipt
            for payment in versement_payments:
                pay_amount = float(payment.get("amount_base") or payment.get("amount") or 0)
                pay_weight = float(payment.get("paid_weight") or 0)
                if pay_amount <= 0.005 and pay_weight <= 0.005:
                    continue
                operation_id = ensure_versement_operation(
                    cursor,
                    client_id=versement.get("client_id"),
                    sale_id=sale_id,
                    payment_type='PAIEMENT_FACTURE',
                )
                receipt_sequence, receipt_number = ensure_client_payment_receipt(cursor, 'FACTURE')
                cursor.execute("""
                    INSERT INTO ClientPayments
                    (client_id, sale_id, versement_operation_id, amount, used_amount,
                    payment_type, document_type, receipt_sequence, receipt_number,
                    notes, metal_rate_at_payment, purchased_weight, user_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    versement.get("client_id"),
                    sale_id,
                    operation_id,
                    pay_amount,
                    pay_amount,
                    'PAIEMENT_FACTURE',
                    'FACTURE',
                    receipt_sequence,
                    receipt_number,
                    f"Paiement reporté du versement #{versement_id} (ID paiement {payment.get('id')})",
                    float(payment.get("metal_rate_reference") or 0),
                    pay_weight,
                    user_id,
                ))

            # 6. إغلاق الـ Versement
            cursor.execute("""
                UPDATE ClientVersements
                SET linked_sale_id = %s,
                    status = 'PAID',
                    paid_amount = total_amount,
                    paid_weight = total_weight,
                    completed_at = NOW(),
                    invoiced_at = NOW(),
                    updated_at = NOW()
                WHERE id = %s
            """, (sale_id, versement_id))

            conn.commit()
            return True, sale_id

        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Erreur create_facture_from_versement: {e}", exc_info=True)
            return False, str(e)
        finally:
            if conn:
                conn.close()
                
    def delete_sale(self, sale_id: int) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            try:
                deleted_by_user_id = int(active_user_id.get() or 0) or None
            except (TypeError, ValueError):
                deleted_by_user_id = None

            cursor.execute("SELECT * FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            sale_info = cursor.fetchone()
            if not sale_info:
                if self._release_stale_sale_references(cursor, sale_id, deleted_by_user_id):
                    conn.commit()
                    return True
                conn.rollback()
                return False
            client_id   = sale_info['client_id']
            paid_amount = float(sale_info['paid_amount'] or 0)

            cursor.execute("SELECT * FROM SaleItems WHERE sale_id = %s ORDER BY id", (sale_id,))
            items = cursor.fetchall()
            cursor.execute("SELECT * FROM ClientPayments WHERE sale_id = %s ORDER BY id", (sale_id,))
            sale_payments = cursor.fetchall() or []
            sale_payment_ids = [int(row["id"]) for row in sale_payments if row.get("id")]

            money_params = [sale_id]
            money_filter = "related_sale_id = %s"
            if sale_payment_ids:
                placeholders = ", ".join(["%s"] * len(sale_payment_ids))
                money_filter = f"({money_filter} OR related_payment_id IN ({placeholders}))"
                money_params.extend(sale_payment_ids)
            cursor.execute(
                f"SELECT * FROM MoneyTransactions WHERE {money_filter} ORDER BY id",
                tuple(money_params),
            )
            money_transactions = cursor.fetchall() or []

            cursor.execute(
                """
                SELECT *
                FROM ClientWalletTransactions
                WHERE description LIKE %s AND transaction_type = 'DEPOSIT'
                ORDER BY id
                """,
                (f"ACOMPTE_VENTE|%Vente #{sale_id}%",),
            )
            wallet_transactions = cursor.fetchall() or []

            source_versement = None
            source_versement_id = sale_info.get("source_versement_id")
            if source_versement_id:
                cursor.execute(
                    "SELECT * FROM ClientVersements WHERE id = %s FOR UPDATE",
                    (source_versement_id,),
                )
                source_versement = cursor.fetchone()
            if not source_versement:
                cursor.execute(
                    """
                    SELECT *
                    FROM ClientVersements
                    WHERE linked_sale_id = %s
                    ORDER BY updated_at DESC, id DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    (sale_id,),
                )
                source_versement = cursor.fetchone()
                if source_versement:
                    source_versement_id = source_versement.get("id")

            document_number = (
                sale_info.get("facture_number")
                or sale_info.get("invoice_number")
                or f"F-{sale_id}"
            )
            archive_operational_deletion(
                cursor,
                "FACTURE",
                sale_id,
                {
                    "Sales": [sale_info],
                    "SaleItems": items,
                    "ClientPayments": sale_payments,
                    "MoneyTransactions": money_transactions,
                    "ClientWalletTransactions": wallet_transactions,
                    "SourceClientVersement": [source_versement] if source_versement else [],
                },
                document_number=document_number,
                client_id=client_id,
                deleted_by_user_id=deleted_by_user_id,
                reason="delete_sale",
                metadata={
                    "mode": "archived_hard_delete",
                    "visual_trace_policy": "remove_active_rows",
                },
            )

            for row in items:
                inv_id = row['inventory_id']
                sold_w = float(row['sold_weight'] or 0)
                sold_p = float(row['sold_price'] or 0)

                cursor.execute("SELECT weight, selling_price FROM Inventory WHERE id = %s", (inv_id,))
                inv_data = cursor.fetchone()

                qty_to_restore = 1
                if inv_data:
                    inv_w = float(inv_data['weight'] or 0)
                    inv_p = float(inv_data['selling_price'] or 0)
                    if sold_w > 0.005 and inv_w > 0.005:
                        qty_to_restore = max(1, int(round(sold_w / inv_w)))
                    elif sold_w <= 0.005 and inv_p > 0.005:
                        qty_to_restore = max(1, int(round(sold_p / inv_p)))

                cursor.execute("""
                    UPDATE Inventory
                    SET status = 'Available',
                        remaining_weight   = CASE WHEN weight IS NOT NULL THEN LEAST(weight, remaining_weight + %s) ELSE remaining_weight + %s END,
                        remaining_quantity = CASE WHEN quantity IS NOT NULL THEN LEAST(quantity, remaining_quantity + %s) ELSE remaining_quantity + %s END,
                        sold_at = NULL, sold_price = NULL, reserved_for_client_id = NULL
                    WHERE id = %s
                """, (sold_w, sold_w, qty_to_restore, qty_to_restore, inv_id))

            if client_id and client_id != 1 and paid_amount > 0:
                cursor.execute("""
                    SELECT source_payment_id, amount
                    FROM ClientPayments
                    WHERE sale_id = %s
                      AND source_payment_id IS NOT NULL
                      AND source_payment_id > 0
                """, (sale_id,))
                source_uses = cursor.fetchall()

                for source_use in source_uses:
                    cursor.execute("""
                        UPDATE ClientPayments
                        SET used_amount = GREATEST(0, used_amount - %s)
                        WHERE id = %s
                    """, (float(source_use['amount'] or 0), source_use['source_payment_id']))

                # A cancelled sale is refunded/released here. Product payment
                # rows stay product payments and are removed with the sale by
                # the FK cascade; cancellation must not silently create a free
                # versement or reserve a new VL/VP number.

            if money_transactions:
                money_ids = [int(row["id"]) for row in money_transactions if row.get("id")]
                if money_ids:
                    placeholders = ", ".join(["%s"] * len(money_ids))
                    cursor.execute(
                        f"DELETE FROM MoneyTransactions WHERE id IN ({placeholders})",
                        tuple(money_ids),
                    )
            cursor.execute("""
                UPDATE ClientCommands
                SET linked_sale_id = NULL,
                    updated_at = NOW()
                WHERE linked_sale_id = %s
            """, (sale_id,))
            cursor.execute("""
                UPDATE ClientVersementItems
                SET sale_item_id = NULL,
                    updated_at = NOW()
                WHERE sale_item_id IN (
                    SELECT id
                    FROM SaleItems
                    WHERE sale_id = %s
                )
            """, (sale_id,))
            cursor.execute("""
                UPDATE VersementOperations
                SET sale_id = NULL,
                    updated_at = NOW()
                WHERE sale_id = %s
            """, (sale_id,))
            versement_filters = ["linked_sale_id = %s"]
            versement_params = [sale_id]
            if source_versement_id:
                versement_filters.append("id = %s")
                versement_params.append(source_versement_id)
            cursor.execute(f"""
                UPDATE ClientVersements
                SET linked_sale_id = NULL,
                    status = CASE WHEN status = 'INVOICED' THEN 'PAID' ELSE status END,
                    invoiced_at = NULL,
                    updated_at = NOW()
                WHERE {' OR '.join(versement_filters)}
            """, tuple(versement_params))
            cursor.execute("DELETE FROM ClientPayments WHERE sale_id = %s", (sale_id,))
            cursor.execute("DELETE FROM SaleItems WHERE sale_id = %s", (sale_id,))
            cursor.execute("DELETE FROM Sales WHERE id = %s", (sale_id,))
            cursor.execute("DELETE FROM ClientWalletTransactions WHERE description LIKE %s AND transaction_type = 'DEPOSIT'",
                           (f"ACOMPTE_VENTE|%Vente #{sale_id}%",))

            conn.commit()
            return True

        except Exception as e:
            if conn: conn.rollback()
            logger.error(f"Erreur delete_sale: {e}")
            return False
        finally:
            if conn: conn.close()

    # ══════════════════════════════════════════════════════════════
    # تصحيح إداري لفاتورة موجودة
    # ══════════════════════════════════════════════════════════════
    @staticmethod
    def _can_force_sale_correction(operator: dict) -> bool:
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

    def force_correct_sale_and_item(self, sale_id: int, new_data: dict) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            authenticated_user_id = active_user_id.get()
            try:
                operator_id = int(authenticated_user_id)
            except (TypeError, ValueError):
                conn.rollback()
                logger.warning("Rejected sale correction #%s without an authenticated operator.", sale_id)
                return False

            cursor.execute("""
                SELECT id, role, is_active, permissions
                FROM Users
                WHERE id = %s
                FOR UPDATE
            """, (operator_id,))
            operator = cursor.fetchone()
            if not self._can_force_sale_correction(operator):
                conn.rollback()
                logger.warning("Rejected unauthorized sale correction #%s by user %s.", sale_id, operator_id)
                return False

            cursor.execute("""
                SELECT final_amount, paid_amount, total_weight, paid_weight, payment_status, client_id
                FROM Sales
                WHERE id = %s
                FOR UPDATE
            """, (sale_id,))
            old_sale         = cursor.fetchone()
            if not old_sale:
                conn.rollback()
                return False

            try:
                final_amount = float(new_data['final_amount'])
                paid_amount = float(new_data['paid_amount'])
                total_weight = float(new_data['total_weight'])
                paid_weight = float(new_data['paid_weight'])
            except (KeyError, TypeError, ValueError):
                conn.rollback()
                return False

            numeric_values = (final_amount, paid_amount, total_weight, paid_weight)
            if not all(math.isfinite(value) for value in numeric_values):
                conn.rollback()
                return False
            if min(numeric_values) < 0:
                conn.rollback()
                return False
            if paid_amount > final_amount + 0.05 or paid_weight > total_weight + 0.005:
                conn.rollback()
                return False
            reason = str(new_data.get('correction_reason') or '').strip()
            if not reason:
                conn.rollback()
                return False

            remaining_amount = max(0.0, round(final_amount - paid_amount, 2))
            remaining_weight = max(0.0, round(total_weight - paid_weight, 3))
            if remaining_amount <= 0.05 and remaining_weight <= 0.005:
                payment_status = 'Paid'
            elif paid_amount > 0.01 or paid_weight > 0.005:
                payment_status = 'Partial'
            else:
                payment_status = 'Unpaid'

            new_data = dict(new_data)
            new_data.update({
                'final_amount': final_amount,
                'paid_amount': paid_amount,
                'remaining_amount': remaining_amount,
                'total_weight': total_weight,
                'paid_weight': paid_weight,
                'remaining_weight': remaining_weight,
                'payment_status': payment_status,
            })

            old_paid         = float(old_sale['paid_amount'] or 0)
            new_paid         = float(new_data['paid_amount'])
            client_id        = old_sale['client_id']
            money_difference = new_paid - old_paid

            replacement_item = None
            new_inv_id = new_data.get('new_inventory_id')
            if new_inv_id:
                cursor.execute("""
                    SELECT id, inventory_id
                    FROM SaleItems
                    WHERE sale_id = %s
                    ORDER BY id ASC
                    FOR UPDATE
                """, (sale_id,))
                sale_items = cursor.fetchall()
                if len(sale_items) != 1:
                    conn.rollback()
                    return False
                replacement_item = sale_items[0]
                if new_inv_id != replacement_item['inventory_id']:
                    cursor.execute("""
                        SELECT id, status, reserved_for_client_id
                        FROM Inventory
                        WHERE id = %s
                        FOR UPDATE
                    """, (new_inv_id,))
                    replacement = cursor.fetchone()
                    if (
                        not replacement
                        or replacement.get('status') not in ('Available', 'Reserved')
                        or (
                            replacement.get('status') == 'Reserved'
                            and replacement.get('reserved_for_client_id') not in (None, client_id)
                        )
                    ):
                        conn.rollback()
                        return False

            cursor.execute("""
                UPDATE Sales
                SET final_amount = %s,
                    paid_amount = %s,
                    discount = GREATEST(0, total_amount - %s),
                    total_weight = %s, paid_weight = %s, remaining_weight = %s,
                    payment_status = %s
                WHERE id = %s
            """, (new_data['final_amount'], new_data['paid_amount'], new_data['final_amount'],
                  new_data['total_weight'], new_data['paid_weight'], new_data['remaining_weight'],
                  new_data['payment_status'], sale_id))

            if abs(money_difference) > 0.01:
                trans_type = 'SALE_CORRECTION_DEPOSIT' if money_difference > 0 else 'SALE_CORRECTION_WITHDRAWAL'
                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (location_id, currency_id, amount, transaction_type, client_operation_type,
                     description, related_sale_id, user_id, transaction_date)
                    VALUES (
                        (SELECT id FROM TreasuryLocations WHERE type = 'REGISTER' LIMIT 1),
                        1, %s, %s, %s, %s, %s, %s, NOW()
                    )
                """, (
                    money_difference,
                    trans_type,
                    VERSEMENT_PRODUIT,
                    f"Correction Admin (Ajustement Vente #{sale_id}) | {reason}",
                    sale_id,
                    operator_id,
                ))

                # A payment document represents collected funds; a reduction is
                # audited by the cash withdrawal and SystemLogs, never a negative versement.
                if money_difference > 0:
                    document_type = VERSEMENT_PRODUIT
                    receipt_sequence, receipt_number = ensure_client_payment_receipt(cursor, document_type)
                    operation_id = ensure_versement_operation(
                        cursor,
                        client_id=client_id,
                        sale_id=sale_id,
                        payment_type='CORRECTION_ADMIN',
                    )
                    cursor.execute("""
                        INSERT INTO ClientPayments
                        (client_id, sale_id, versement_operation_id, amount, used_amount,
                         payment_type, document_type, receipt_sequence, receipt_number, notes, user_id)
                        VALUES (%s, %s, %s, %s, %s, 'CORRECTION_ADMIN', %s, %s, %s, %s, %s)
                    """, (
                        client_id,
                        sale_id,
                        operation_id,
                        money_difference,
                        money_difference,
                        document_type,
                        receipt_sequence,
                        receipt_number,
                        f"Correction Admin: {reason}",
                        operator_id,
                    ))

            if replacement_item and new_inv_id != replacement_item['inventory_id']:
                old_inv_id = replacement_item['inventory_id']
                sale_item_id = replacement_item['id']
                cursor.execute("""
                    UPDATE Inventory
                    SET status = 'Available',
                        remaining_weight = CASE WHEN weight IS NOT NULL THEN weight ELSE remaining_weight END,
                        remaining_quantity = CASE WHEN quantity IS NOT NULL THEN quantity ELSE remaining_quantity END,
                        sold_at = NULL,
                        sold_price = NULL,
                        reserved_for_client_id = NULL
                    WHERE id = %s
                """, (old_inv_id,))
                cursor.execute("UPDATE SaleItems SET inventory_id = %s WHERE id = %s", (new_inv_id, sale_item_id))
                for inventory_id, old_value, new_value in (
                    (old_inv_id, "Affecté à vente", "Disponible"),
                    (new_inv_id, "Disponible/Réservé", f"Vente #{sale_id}"),
                ):
                    cursor.execute("""
                        INSERT INTO ProductHistory
                        (inventory_id, user_id, action_type, old_value, new_value, notes, action_date)
                        VALUES (%s, %s, 'CORRECTION_VENTE', %s, %s, %s, NOW())
                    """, (
                        inventory_id,
                        operator_id,
                        old_value,
                        new_value,
                        f"Correction vente #{sale_id}: {reason}",
                    ))

            self._sync_sale_items_and_inventory(
                cursor,
                sale_id,
                float(new_data['total_weight']),
                float(new_data['remaining_weight']),
                new_data['payment_status']
            )

            details = {
                'sale_id': sale_id,
                'operator_id': operator_id,
                'operator_role': operator.get('role'),
                'reason': reason,
                'old': {
                    'final_amount': old_sale.get('final_amount'),
                    'paid_amount': old_sale.get('paid_amount'),
                    'total_weight': old_sale.get('total_weight'),
                    'paid_weight': old_sale.get('paid_weight'),
                    'payment_status': old_sale.get('payment_status'),
                    'inventory_id': replacement_item.get('inventory_id') if replacement_item else None,
                },
                'new': {
                    'final_amount': final_amount,
                    'paid_amount': paid_amount,
                    'total_weight': total_weight,
                    'paid_weight': paid_weight,
                    'payment_status': payment_status,
                    'inventory_id': new_inv_id,
                },
            }
            cursor.execute("""
                INSERT INTO SystemLogs (user_id, module, action, details, ip_address, log_date)
                VALUES (%s, 'Sales', 'CORRECTION_ADMIN', %s, '127.0.0.1', NOW())
            """, (operator_id, json.dumps(details, ensure_ascii=False, default=str)))

            conn.commit()
            return True

        except Exception as e:
            if conn: conn.rollback()
            logger.error(f"Erreur force_correct_sale: {e}")
            return False
        finally:
            if conn: conn.close()

    def _sync_sale_items_and_inventory(self, cursor, sale_id: int,
                                       total_weight: float,
                                       total_remaining_weight: float,
                                       payment_status: str) -> None:
        """
        Keeps SaleItems and Inventory aligned after an administrative correction.
        Sales.remaining_amount is generated by MySQL, so weight/status sync must
        be done explicitly on the item rows.
        """
        cursor.execute("""
            SELECT id, inventory_id, sold_weight
            FROM SaleItems
            WHERE sale_id = %s
            ORDER BY id ASC
        """, (sale_id,))
        items = cursor.fetchall()
        if not items:
            return

        if len(items) == 1:
            item = items[0]
            old_weight = float(item.get('sold_weight') or 0.0)
            if abs(old_weight - total_weight) > 0.001:
                cursor.execute("UPDATE SaleItems SET sold_weight = %s WHERE id = %s", (total_weight, item['id']))
                item['sold_weight'] = total_weight

        total_sold_weight = sum(float(item.get('sold_weight') or 0.0) for item in items)
        remaining_to_distribute = max(0.0, min(float(total_remaining_weight or 0.0), total_sold_weight))
        distributed = 0.0
        sale_is_paid = payment_status == 'Paid'

        for idx, item in enumerate(items):
            sold_weight = float(item.get('sold_weight') or 0.0)

            if total_sold_weight <= 0.005:
                item_remaining = 0.0
                item_status = 'Sold' if sale_is_paid else 'Partially_Sold'
            elif idx == len(items) - 1:
                item_remaining = max(0.0, remaining_to_distribute - distributed)
                item_status = 'Sold' if item_remaining <= 0.005 else 'Partially_Sold'
            else:
                proportion = sold_weight / total_sold_weight
                item_remaining = round(remaining_to_distribute * proportion, 3)
                distributed += item_remaining
                item_status = 'Sold' if item_remaining <= 0.005 else 'Partially_Sold'

            item_remaining = min(sold_weight, item_remaining)
            item_paid_weight = max(0.0, round(sold_weight - item_remaining, 3))

            cursor.execute("""
                UPDATE SaleItems
                SET item_paid_weight = %s,
                    is_delivered = %s,
                    delivery_date = IF(%s, COALESCE(delivery_date, NOW()), NULL)
                WHERE id = %s
            """, (item_paid_weight, item_status == 'Sold', item_status == 'Sold', item['id']))

            cursor.execute("""
                UPDATE Inventory
                SET remaining_weight = CASE
                        WHEN weight IS NOT NULL THEN LEAST(weight, %s)
                        ELSE remaining_weight
                    END,
                    remaining_quantity = CASE
                        WHEN quantity IS NOT NULL AND %s = 'Sold' THEN 0
                        WHEN quantity IS NOT NULL THEN GREATEST(1, remaining_quantity)
                        ELSE remaining_quantity
                    END,
                    status = %s,
                    sold_at = IF(%s = 'Sold', COALESCE(sold_at, NOW()), sold_at)
                WHERE id = %s
            """, (item_remaining, item_status, item_status, item_status, item['inventory_id']))
