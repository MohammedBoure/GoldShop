"""
database/sales_manager/sale_payment_processor.py
--------------------------
معالجة جميع أنواع الدفعات المرتبطة بالمبيعات:
  - add_payment                   ← دفعة عادية على فاتورة
  - process_installment_payment   ← توزيع دفعة على فواتير متعددة
  - process_reserved_item_payment ← دفعة على منتج محجوز
  - recalculate_sale_status       ← إعادة حساب حالة الفاتورة
"""

import logging
from decimal import Decimal, ROUND_HALF_UP
from database.versement_operations import ensure_versement_operation

logger = logging.getLogger("JEWELLERY_SYS")


class SalePaymentProcessor:
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _sync_sale_item_paid_weights(cursor, sale_id: int, total_remaining_weight: float) -> None:
        cursor.execute(
            "SELECT id, inventory_id, sold_weight FROM SaleItems WHERE sale_id = %s ORDER BY id ASC",
            (sale_id,),
        )
        items = cursor.fetchall() or []
        if not items:
            return

        total_sold_weight = sum(float(item.get('sold_weight') or 0.0) for item in items)
        if total_sold_weight <= 0:
            return

        remaining_to_distribute = max(0.0, min(float(total_remaining_weight or 0.0), total_sold_weight))
        distributed_weight = 0.0
        for index, item in enumerate(items):
            item_weight = float(item.get('sold_weight') or 0.0)
            if index == len(items) - 1:
                item_remaining_weight = max(0.0, round(remaining_to_distribute - distributed_weight, 3))
            else:
                item_remaining_weight = round(remaining_to_distribute * (item_weight / total_sold_weight), 3)
                distributed_weight += item_remaining_weight

            item_paid_weight = max(0.0, round(item_weight - item_remaining_weight, 3))
            is_delivered = item_remaining_weight <= 0.005
            cursor.execute(
                """
                UPDATE SaleItems
                SET item_paid_weight = %s,
                    is_delivered = %s,
                    delivery_date = IF(%s, COALESCE(delivery_date, NOW()), delivery_date)
                WHERE id = %s
                """,
                (item_paid_weight, is_delivered, is_delivered, item.get('id')),
            )

            inventory_id = item.get('inventory_id')
            if inventory_id:
                cursor.execute(
                    """
                    UPDATE Inventory
                    SET remaining_weight = CASE
                            WHEN weight IS NOT NULL THEN LEAST(weight, %s)
                            ELSE %s
                        END,
                        status = CASE WHEN %s <= 0.005 THEN 'Sold' ELSE 'Partially_Sold' END
                    WHERE id = %s
                    """,
                    (item_remaining_weight, item_remaining_weight, item_remaining_weight, inventory_id),
                )

    @staticmethod
    def _sale_price_per_gram(sale) -> float:
        final_amount = float(sale.get('final_amount') or 0)
        total_weight = float(sale.get('total_weight') or 0)
        return round(final_amount / total_weight, 2) if final_amount > 0 and total_weight > 0 else 0.0

    @staticmethod
    def _legacy_payment_rate(sale, current_gold_rate: float = 0.0) -> float:
        current_rate = float(current_gold_rate or 0)
        if current_rate > 0:
            return current_rate
        return SalePaymentProcessor._sale_price_per_gram(sale)

    @staticmethod
    def _legacy_remaining_amount(paid_amount: float, remaining_weight: float, rate: float) -> float:
        return round(float(paid_amount or 0) + max(0.0, remaining_weight) * max(0.0, rate), 2)

    # ══════════════════════════════════════════════════════════════
    # دفعة عادية على فاتورة واحدة
    # ══════════════════════════════════════════════════════════════
    def add_payment(self, sale_id: int, amount: float,
                    current_gold_rate: float = None, notes: str = "",
                    cash_transaction: dict = None, user_id: int = None) -> bool:
        conn = None
        try:
            amount = float(amount or 0)
            if amount <= 0:
                return False

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT id, client_id, final_amount, paid_amount, total_weight,
                       remaining_weight, paid_weight, source_type
                FROM Sales WHERE id = %s FOR UPDATE
            """, (sale_id,))
            sale = cursor.fetchone()
            if not sale:
                conn.rollback()
                return False

            final_price     = round(float(sale.get('final_amount') or 0), 2)
            current_paid    = round(float(sale.get('paid_amount') or 0), 2)
            current_paid_w  = round(float(sale.get('paid_weight') or 0), 3)
            new_paid_amount = round(current_paid + amount, 2)
            total_weight    = round(float(sale.get('total_weight') or 0), 3)
            if total_weight <= 0:
                total_weight = round(current_paid_w + float(sale.get('remaining_weight') or 0), 3)
            legacy_credit = str(sale.get('source_type') or '').upper() == 'LEGACY_CLIENT_CREDIT'

            if legacy_credit:
                effective_rate = self._legacy_payment_rate(sale, current_gold_rate or 0)
                current_remaining_w = max(0.0, round(float(sale.get('remaining_weight') or 0), 3))
                if current_remaining_w <= 0 and total_weight > 0:
                    current_remaining_w = max(0.0, round(total_weight - current_paid_w, 3))
                if current_remaining_w <= 0.005:
                    conn.rollback()
                    return False
                needed_amount = round(current_remaining_w * effective_rate, 2) if effective_rate > 0 else amount
                if needed_amount <= 0.05:
                    conn.rollback()
                    return False
                amount = min(amount, needed_amount)
                new_paid_amount = round(current_paid + amount, 2)
                payment_weight = (
                    min(current_remaining_w, round(amount / effective_rate, 3))
                    if effective_rate > 0 else 0.0
                )
                new_paid_weight = min(total_weight, round(current_paid_w + payment_weight, 3))
                new_remaining_w = max(0.0, round(total_weight - new_paid_weight, 3))
                final_price = self._legacy_remaining_amount(new_paid_amount, new_remaining_w, effective_rate)
                new_status = 'Paid' if new_remaining_w <= 0.005 else 'Partial'
            elif new_paid_amount >= (final_price - 0.05):
                new_status        = 'Paid'
                new_paid_amount   = final_price
                new_paid_weight   = total_weight
                new_remaining_w   = 0.0
            else:
                new_status      = 'Partial'
                ratio           = min(1.0, max(0.0, (new_paid_amount / final_price) if final_price > 0 else 1.0))
                new_paid_weight = round(total_weight * ratio, 3)
                new_remaining_w = max(0.0, round(total_weight - new_paid_weight, 3))

            cursor.execute("""
                UPDATE Sales
                SET final_amount = %s, paid_amount = %s, payment_status = %s,
                    paid_weight = %s, remaining_weight = %s
                WHERE id = %s
            """, (final_price, new_paid_amount, new_status, new_paid_weight, new_remaining_w, sale_id))
            self._sync_sale_item_paid_weights(cursor, sale_id, new_remaining_w)

            effective_rate = (
                self._legacy_payment_rate(sale, current_gold_rate or 0)
                if legacy_credit else (current_gold_rate or 0)
            )
            rate_note = f" | Taux: {effective_rate} DA/g" if effective_rate else ""
            purchased_weight = max(0.0, round(new_paid_weight - current_paid_w, 3))
            payment_type = 'PAIEMENT_FACTURE' if new_status == 'Paid' else 'ACOMPTE_PRODUIT'
            operation_id = ensure_versement_operation(
                cursor,
                client_id=sale['client_id'],
                sale_id=sale_id,
                payment_type=payment_type,
            )
            cursor.execute("""
                INSERT INTO ClientPayments
                (client_id, sale_id, versement_operation_id, payment_date, amount, used_amount, payment_type,
                 notes, metal_rate_at_payment, purchased_weight, user_id)
                VALUES (%s, %s, %s, NOW(), %s, %s, %s, %s, %s, %s, %s)
            """, (sale['client_id'], sale_id, operation_id, amount, amount, payment_type,
                  f"Reglement Vente #{sale_id}{rate_note}. {notes}",
                  effective_rate, purchased_weight, user_id))
            payment_id = cursor.lastrowid

            if cash_transaction is not None:
                location_id = cash_transaction.get('location_id')
                if not location_id:
                    conn.rollback()
                    return False
                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (transaction_date, location_id, currency_id, amount, transaction_type,
                     description, session_id, related_sale_id, related_payment_id, client_id, user_id)
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    location_id,
                    cash_transaction.get('currency_id') or 1,
                    amount,
                    cash_transaction.get('transaction_type') or 'DEBT_PAYMENT',
                    cash_transaction.get('description') or f"Versement facture #{sale_id}",
                    cash_transaction.get('session_id'),
                    sale_id,
                    payment_id,
                    sale['client_id'],
                    user_id,
                ))

            conn.commit()
            return True

        except Exception as e:
            if conn: conn.rollback()
            return False
        finally:
            if conn: conn.close()

    # ══════════════════════════════════════════════════════════════
    # توزيع دفعة على فواتير متعددة (أقساط)
    # ══════════════════════════════════════════════════════════════
    def process_installment_payment(self, client_id: int, total_paid: float,
                                    allocations: list, session_id: int,
                                    user_id: int = 1, current_gold_rate: float = 0.0) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)

                total_paid_dec          = Decimal(str(total_paid))
                current_gold_rate_dec   = Decimal(str(current_gold_rate)) if current_gold_rate > 0 else Decimal('0')
                total_allocated_to_sales = Decimal('0')
                sale_ids_to_recalculate = []

                for alloc in allocations:
                    sale_id          = alloc['sale_id']
                    amount_allocated = Decimal(str(alloc['amount_allocated']))
                    inv_ids          = alloc.get('inventory_ids', '').split(',')
                    first_inv_id     = inv_ids[0] if inv_ids else None

                    if amount_allocated <= Decimal('0'):
                        continue

                    cursor.execute("""
                        SELECT total_amount, final_amount, total_weight, paid_amount,
                               paid_weight, remaining_weight, source_type
                        FROM Sales WHERE id = %s
                    """, (sale_id,))
                    sale_info      = cursor.fetchone() or {}
                    legacy_credit = str(sale_info.get('source_type') or '').upper() == 'LEGACY_CLIENT_CREDIT'
                    sale_price = Decimal(str(self._legacy_payment_rate(sale_info, current_gold_rate)))
                    effective_rate = (
                        sale_price
                        if legacy_credit and sale_price > Decimal('0')
                        else current_gold_rate_dec
                    )

                    if legacy_credit and effective_rate > Decimal('0'):
                        current_remaining_w = Decimal(str(sale_info.get('remaining_weight') or 0))
                        if current_remaining_w <= Decimal('0'):
                            total_w = Decimal(str(sale_info.get('total_weight') or 0))
                            paid_w = Decimal(str(sale_info.get('paid_weight') or 0))
                            current_remaining_w = max(Decimal('0'), total_w - paid_w)
                        needed_amount = (current_remaining_w * effective_rate).quantize(
                            Decimal('0.01'), rounding=ROUND_HALF_UP
                        )
                        if needed_amount <= Decimal('0.01'):
                            continue
                        amount_allocated = min(amount_allocated, needed_amount)

                    total_allocated_to_sales += amount_allocated

                    purchased_w = (
                        (amount_allocated / effective_rate).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
                        if effective_rate > Decimal('0') else Decimal('0.000')
                    )

                    cursor.execute("""
                        UPDATE Sales
                        SET paid_amount      = paid_amount + %s,
                            paid_weight      = paid_weight + %s,
                            remaining_weight = GREATEST(0, remaining_weight - %s)
                        WHERE id = %s
                    """, (float(amount_allocated), float(purchased_w), float(purchased_w), sale_id))

                    tot_amt        = Decimal(str(sale_info['total_amount'] or 0))
                    fin_amt        = Decimal(str(sale_info['final_amount'] or 0))
                    discount_ratio = (fin_amt / tot_amt) if tot_amt > Decimal('0') else Decimal('1')

                    cursor.execute("""
                        SELECT id as sale_item_id, inventory_id, sold_price, sold_weight, item_paid_weight, is_delivered
                        FROM SaleItems
                        WHERE sale_id = %s AND (is_delivered = FALSE OR is_delivered IS NULL)
                        ORDER BY id ASC
                    """, (sale_id,))
                    unpaid_items = cursor.fetchall()

                    rem_money = amount_allocated
                    for u_item in unpaid_items:
                        if rem_money <= Decimal('0.01'):
                            break

                        item_price_brut = Decimal(str(u_item['sold_price'] or 0))
                        item_price_net  = item_price_brut * discount_ratio
                        item_w          = Decimal(str(u_item['sold_weight'] or 1))
                        paid_so_far_w   = Decimal(str(u_item['item_paid_weight'] or 0))
                        item_rate       = item_price_net / item_w if item_w > Decimal('0') else Decimal('0')
                        money_paid_so_far = paid_so_far_w * item_rate
                        money_needed    = item_price_net - money_paid_so_far

                        if money_needed <= Decimal('0.05'):
                            continue

                        pay_for_this = min(rem_money, money_needed)
                        rem_money   -= pay_for_this

                        weight_for_this = (
                            (pay_for_this / item_rate).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
                            if item_rate > Decimal('0') else Decimal('0.000')
                        )

                        new_paid_w = paid_so_far_w + weight_for_this
                        if new_paid_w > item_w:
                            new_paid_w      = item_w
                            weight_for_this = new_paid_w - paid_so_far_w

                        is_delivered = new_paid_w >= (item_w - Decimal('0.005'))

                        cursor.execute("""
                            UPDATE SaleItems
                            SET item_paid_weight = %s,
                                is_delivered     = %s,
                                delivery_date    = IF(%s, NOW(), delivery_date)
                            WHERE id = %s
                        """, (float(new_paid_w), is_delivered, is_delivered, u_item['sale_item_id']))

                        new_status = 'Sold' if is_delivered else 'Partially_Sold'
                        cursor.execute("""
                            UPDATE Inventory
                            SET remaining_weight = GREATEST(0, remaining_weight - %s), status = %s
                            WHERE id = %s
                        """, (float(weight_for_this), new_status, u_item['inventory_id']))

                    # Recalculate after the ClientPayments rows are inserted and committed.

                    cursor.execute("""
                        SELECT final_amount, paid_amount, remaining_weight
                        FROM Sales
                        WHERE id = %s
                    """, (sale_id,))
                    sale_state = cursor.fetchone() or {}
                    if legacy_credit and effective_rate > Decimal('0'):
                        recalculated_final = self._legacy_remaining_amount(
                            float(sale_state.get('paid_amount') or 0),
                            float(sale_state.get('remaining_weight') or 0),
                            float(effective_rate),
                        )
                        cursor.execute(
                            "UPDATE Sales SET final_amount = %s WHERE id = %s",
                            (recalculated_final, sale_id),
                        )
                        sale_state["final_amount"] = recalculated_final
                    is_paid = (
                        float(sale_state.get('paid_amount') or 0) >= float(sale_state.get('final_amount') or 0) - 0.05
                        and float(sale_state.get('remaining_weight') or 0) <= 0.005
                    )
                    cursor.execute(
                        "UPDATE Sales SET payment_status = %s WHERE id = %s",
                        ('Paid' if is_paid else 'Partial', sale_id)
                    )
                    p_type  = 'PAIEMENT_FACTURE' if is_paid else 'ACOMPTE_PRODUIT'
                    note_txt = "Règlement final de la facture" if is_paid else "Versement sur produit (Acompte)"
                    operation_id = ensure_versement_operation(
                        cursor,
                        client_id=client_id,
                        sale_id=sale_id,
                        payment_type=p_type,
                    )

                    cursor.execute("""
                        INSERT INTO ClientPayments
                        (client_id, sale_id, versement_operation_id, inventory_id, amount, used_amount, payment_type, user_id, notes, metal_rate_at_payment, purchased_weight)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (client_id, sale_id, operation_id, first_inv_id, float(amount_allocated), float(amount_allocated),
                          p_type, user_id, note_txt, float(effective_rate), float(purchased_w)))
                    sale_ids_to_recalculate.append(sale_id)

                remaining_unallocated = total_paid_dec - total_allocated_to_sales
                if remaining_unallocated > Decimal('0.01'):
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, 1, 'DEPOSIT', %s, 'Versement Libre (Avance non alloué)', %s, NOW())
                    """, (client_id, float(remaining_unallocated), user_id))

                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (location_id, currency_id, amount, transaction_type, description, session_id, user_id)
                    VALUES ((SELECT location_id FROM RegisterSessions WHERE id = %s), 1, %s, 'VERSEMENT_CLIENT', %s, %s, %s)
                """, (session_id, float(total_paid_dec), f"Versement client ID: {client_id}", session_id, user_id))

                conn.commit()
                for recalculation_sale_id in set(sale_ids_to_recalculate):
                    self.recalculate_sale_status(recalculation_sale_id)
                return True

        except Exception as e:
            logger.error(f"Error processing installment: {e}")
            return False

    # ══════════════════════════════════════════════════════════════
    # دفعة على منتج محجوز
    # ══════════════════════════════════════════════════════════════
    def process_reserved_item_payment(self, client_id: int, inventory_id: int,
                                      old_sale_id: int, amount_paid: float,
                                      applied_discount: float, paid_weight: float,
                                      metal_rate: float, user_id: int,
                                      item_name: str,
                                      source_payment_id: int = None,
                                      metal_purity_at_payment: float = 0.0) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            operation_id = ensure_versement_operation(
                cursor,
                client_id=client_id,
                sale_id=old_sale_id,
                payment_type='ACOMPTE_PRODUIT',
                source_payment_id=source_payment_id,
            )

            cursor.execute("""
                INSERT INTO ClientPayments
                (client_id, sale_id, versement_operation_id, inventory_id, amount, used_amount, payment_type,
                 user_id, notes, metal_rate_at_payment, purchased_weight,
                 metal_purity_at_payment, source_payment_id)
                VALUES (%s, %s, %s, %s, %s, %s, 'ACOMPTE_PRODUIT', %s, %s, %s, %s, %s, %s)
            """, (client_id, old_sale_id, operation_id, inventory_id, amount_paid, amount_paid,
                  user_id, f"Complément acompte sur: {item_name}", metal_rate, paid_weight,
                  metal_purity_at_payment, source_payment_id))

            payment_id = cursor.lastrowid

            if applied_discount > 0.01:
                cursor.execute("""
                    UPDATE Sales
                    SET discount     = discount + %s,
                        final_amount = GREATEST(0, final_amount - %s)
                    WHERE id = %s
                """, (applied_discount, applied_discount, old_sale_id))

            cursor.execute("""
                SELECT sold_weight, item_paid_weight
                FROM SaleItems
                WHERE sale_id = %s AND inventory_id = %s FOR UPDATE
            """, (old_sale_id, inventory_id))
            db_item = cursor.fetchone()

            if db_item:
                sold_weight_float      = float(db_item['sold_weight'] or 0)
                item_paid_weight_float = float(db_item['item_paid_weight'] or 0)
                new_total_paid_weight  = round(item_paid_weight_float + paid_weight, 3)

                if new_total_paid_weight > sold_weight_float:
                    new_total_paid_weight = sold_weight_float
                    paid_weight           = round(new_total_paid_weight - item_paid_weight_float, 3)

                is_delivered = new_total_paid_weight >= (sold_weight_float - 0.005)

                cursor.execute("""
                    UPDATE SaleItems
                    SET item_paid_weight = %s,
                        is_delivered     = %s,
                        delivery_date    = IF(%s, NOW(), delivery_date)
                    WHERE sale_id = %s AND inventory_id = %s
                """, (new_total_paid_weight, is_delivered, is_delivered, old_sale_id, inventory_id))

                if is_delivered:
                    cursor.execute("UPDATE Inventory SET remaining_weight = 0, status = 'Sold' WHERE id = %s", (inventory_id,))
                else:
                    cursor.execute("""
                        UPDATE Inventory
                        SET remaining_weight = GREATEST(0, remaining_weight - %s), status = 'Partially_Sold'
                        WHERE id = %s
                    """, (paid_weight, inventory_id))

            if payment_id:
                effective_rate = round((amount_paid / paid_weight), 2) if paid_weight > 0 else metal_rate
                cursor.execute("""
                    UPDATE ClientPayments
                    SET metal_rate_at_payment = %s,
                        purchased_weight = %s,
                        metal_purity_at_payment = %s
                    WHERE id = %s
                """, (effective_rate, paid_weight, metal_purity_at_payment, payment_id))

            conn.commit()
            self.recalculate_sale_status(old_sale_id)
            return True

        except Exception as e:
            if conn: conn.rollback()
            logger.error(f"Erreur process_reserved_item_payment: {e}")
            return False
        finally:
            if conn: conn.close()

    # ══════════════════════════════════════════════════════════════
    # إعادة حساب حالة الفاتورة
    # ══════════════════════════════════════════════════════════════
    def recalculate_sale_status(self, sale_id: int) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)

                cursor.execute("SELECT total_amount, final_amount, total_weight, source_type FROM Sales WHERE id = %s", (sale_id,))
                sale = cursor.fetchone()
                if not sale:
                    return False

                total_amount = float(sale['total_amount'] or 0)
                final_amount = float(sale['final_amount'] or 0)
                total_weight = float(sale['total_weight'] or 0)

                cursor.execute("""
                    SELECT SUM(amount) as total_paid, SUM(purchased_weight) as total_paid_weight
                    FROM ClientPayments WHERE sale_id = %s
                """, (sale_id,))
                payments        = cursor.fetchone()
                total_paid      = float(payments['total_paid'] or 0)
                total_paid_w    = float(payments['total_paid_weight'] or 0)
                
                legacy_credit = str(sale.get('source_type') or '').upper() == 'LEGACY_CLIENT_CREDIT'
                if legacy_credit and total_paid_w <= 0.005:
                    sale_price_per_gram = self._sale_price_per_gram(sale)
                    remaining_money_preview = max(0.0, final_amount - total_paid)
                    total_paid_w = (
                        min(total_weight, round(total_paid / sale_price_per_gram, 3))
                        if sale_price_per_gram > 0 else total_paid_w
                    )
                    remaining_w = (
                        min(total_weight, round(remaining_money_preview / sale_price_per_gram, 3))
                        if sale_price_per_gram > 0 else max(0.0, total_weight - total_paid_w)
                    )
                else:
                    remaining_w = max(0.0, total_weight - total_paid_w)

                # -----------------------------------------------------------------
                # 🟢 التصحيح المحاسبي الشامل للذهب:
                # 1. إذا دفع العميل أكثر من الفاتورة (لتفادي الصرف الوهمي).
                # 2. إذا استلم العميل كل ذهبه (الوزن المتبقي 0)، فإن إجمالي الفاتورة 
                #    يجب أن ينغلق تماماً على مجموع ما دفعه فعلياً لكي تتطابق الحسابات.
                # -----------------------------------------------------------------
                if total_paid > final_amount + 0.05 or (remaining_w <= 0.005 and abs(final_amount - total_paid) > 0.05):
                    final_amount = total_paid
                    cursor.execute("""
                        UPDATE Sales 
                        SET final_amount = %s, discount = GREATEST(0, %s - %s) 
                        WHERE id = %s
                    """, (final_amount, total_amount, final_amount, sale_id))
                
                remaining_money = final_amount - total_paid

                if remaining_money <= 0.05 and remaining_w <= 0.005:
                    new_status = 'Paid'
                elif total_paid > 0:
                    new_status = 'Partial'
                else:
                    new_status = 'Unpaid'

                cursor.execute("""
                    UPDATE Sales
                    SET paid_amount = %s, paid_weight = %s, remaining_weight = %s, payment_status = %s
                    WHERE id = %s
                """, (total_paid, total_paid_w, remaining_w, new_status, sale_id))
                self._sync_sale_item_paid_weights(cursor, sale_id, remaining_w)
                conn.commit()
                return True

        except Exception as e:
            logger.error(f"Erreur recalculate_sale_status vente {sale_id}: {e}")
            return False
