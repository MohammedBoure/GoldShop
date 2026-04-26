# database/managers/sales_manager.py

import logging
from typing import List, Dict, Tuple, Optional
from datetime import datetime

class SalesManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def create_sale_transaction(self, client_id, items, discount, paid_amount):
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            
            total_amount = 0.0
            total_cost = 0.0
            total_weight = 0.0
            total_pure_gold_value = 0.0

            for item in items:
                item_type = item.get('item_type', 'WEIGHT')
                sell_price = float(item.get('selling_price') or item.get('sold_price') or item.get('cart_line_total') or 0)
                weight = float(item.get('weight') or item.get('sold_weight') or item.get('cart_sold_weight') or 0)
                qty = int(item.get('quantity') or item.get('sold_qty') or item.get('cart_sold_qty') or 1)
                
                allocated_payment = float(item.get('allocated_payment', 0))
                
                if abs(sell_price - allocated_payment) <= 0.5:
                    allocated_payment = sell_price
                    item['allocated_payment'] = sell_price
                
                if item_type == 'WEIGHT':
                    metal_rate = float(item.get('metal_cost_per_gram') or 0)
                    labor_rate = float(item.get('labor_cost_per_gram') or 0)
                    real_item_cost = (metal_rate + labor_rate) * weight
                    pure_gold = metal_rate * weight
                else:
                    orig_cost = float(item.get('total_cost') or item.get('initial_cost') or item.get('cost_price') or 0)
                    orig_qty = int(item.get('cart_max_qty') or item.get('remaining_quantity') or 1)
                    unit_cost = (orig_cost / orig_qty) if orig_qty > 0 else orig_cost
                    real_item_cost = unit_cost * qty
                    pure_gold = 0.0

                item['real_calculated_cost'] = real_item_cost
                total_amount += sell_price
                total_cost += real_item_cost
                total_weight += weight
                total_pure_gold_value += pure_gold
            
            discount = round(float(discount or 0), 2)
            paid_amount = round(float(paid_amount or 0), 2)
            final_amount = round(total_amount - discount, 2)
            total_facon = max(0.0, round(final_amount - total_pure_gold_value, 2))
            total_weight = round(total_weight, 3)

            if paid_amount >= (final_amount - 0.05):
                payment_status = 'Paid'
                paid_amount = final_amount
                payment_ratio = 1.0
                paid_weight = total_weight
                remaining_weight = 0.0
            else:
                payment_status = 'Partial' if paid_amount > 0.01 else 'Unpaid'
                payment_ratio = (paid_amount / final_amount) if final_amount > 0 else 1.0
                payment_ratio = min(1.0, max(0.0, payment_ratio))
                paid_weight = round(total_weight * payment_ratio, 3)
                remaining_weight = max(0.0, round(total_weight - paid_weight, 3))

            if not client_id: client_id = 1 

            # Added 'total_weight' to the INSERT statement
            query_sale = """
                INSERT INTO Sales (
                    client_id, total_weight, total_cost, total_amount, discount, total_facon,
                    final_amount, paid_amount, paid_weight, remaining_weight, 
                    payment_status, sale_date
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            """
            cursor.execute(query_sale, (
                client_id, total_weight, total_cost, total_amount, discount, total_facon, 
                final_amount, paid_amount, paid_weight, remaining_weight, payment_status
            ))
            sale_id = cursor.lastrowid

            for item in items:
                inventory_id = item.get('id') or item.get('inventory_id')
                price = float(item.get('selling_price') or item.get('sold_price') or item.get('cart_line_total') or 0)
                weight = float(item.get('weight') or item.get('sold_weight') or item.get('cart_sold_weight') or 0)
                qty = int(item.get('quantity') or item.get('sold_qty') or item.get('cart_sold_qty') or 1)
                
                ratio_discount = (final_amount / total_amount) if total_amount > 0 else 1.0
                net_price = price * ratio_discount
                
                allocated_payment = float(item.get('allocated_payment', net_price))
                
                item_paid_ratio = (allocated_payment / net_price) if net_price > 0 else 1.0
                item_paid_ratio = min(1.0, max(0.0, item_paid_ratio)) 
                
                item_paid_weight = round(weight * item_paid_ratio, 3)
                
                item_cost = float(item.get('real_calculated_cost') or 0)
                metal_rate = float(item.get('metal_cost_per_gram') or item.get('metal_rate_at_sale') or 0)
                item_type = item.get('item_type', 'WEIGHT')

                is_delivered = True if item_paid_ratio >= 0.99 else False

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
                        is_empty = (new_rem_w <= 0.005)
                        new_rem_q = 0 if is_empty else 1
                    else:
                        is_empty = (old_rem_q - qty <= 0)
                        new_rem_q = max(0, old_rem_q - qty) if item_paid_ratio >= 0.99 else old_rem_q
                        
                    if not is_empty:
                        if item_paid_ratio < 0.99:
                            new_status = 'Partially_Sold'
                            reserved_client = client_id if client_id != 1 else None
                        else:
                            new_status = 'Available'
                            reserved_client = None
                    else:
                        new_status = 'Sold'
                        reserved_client = None

                    cursor.execute("""
                        UPDATE Inventory 
                        SET remaining_weight = %s, remaining_quantity = %s, status = %s, 
                            sold_at = IF(%s = 'Sold', NOW(), sold_at), 
                            sold_price = IF(%s = 'Sold', %s, sold_price),
                            reserved_for_client_id = COALESCE(reserved_for_client_id, %s)
                        WHERE id = %s
                    """, (new_rem_w, new_rem_q, new_status, new_status, new_status, price, reserved_client, inventory_id))

            if paid_amount > 0.001 and client_id != 1:
                cursor.execute("""
                    INSERT INTO ClientWalletTransactions 
                    (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                    VALUES (%s, 1, 'DEPOSIT', %s, %s, 1, NOW())
                """, (client_id, paid_amount, f"ACOMPTE_VENTE|Acompte à l'achat - Vente #{sale_id}"))
            conn.commit()
            return True, sale_id

        except Exception as e:
            if conn: conn.rollback()
            return False, str(e)
        finally:
            if conn: conn.close()
        
    def add_payment(self, sale_id: int, amount: float, current_gold_rate: float = None, notes: str = "") -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT id, client_id, final_amount, paid_amount, remaining_weight, paid_weight FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            sale = cursor.fetchone()
            if not sale:
                conn.rollback()
                return False

            final_price = round(float(sale.get('final_amount') or 0), 2)
            current_paid = round(float(sale.get('paid_amount') or 0), 2)
            new_paid_amount = round(current_paid + amount, 2)
            
            total_weight = round(float(sale.get('paid_weight') or 0) + float(sale.get('remaining_weight') or 0), 3)
            
            if new_paid_amount >= (final_price - 0.05):
                new_status = 'Paid'
                new_paid_amount = final_price 
                new_paid_weight = total_weight
                new_remaining_weight = 0.0
            else:
                new_status = 'Partial'
                ratio = new_paid_amount / final_price if final_price > 0 else 1.0
                ratio = min(1.0, max(0.0, ratio))
                
                new_paid_weight = round(total_weight * ratio, 3)
                new_remaining_weight = max(0.0, round(total_weight - new_paid_weight, 3))

            cursor.execute("""
                UPDATE Sales 
                SET paid_amount = %s, payment_status = %s, paid_weight = %s, remaining_weight = %s 
                WHERE id = %s
            """, (new_paid_amount, new_status, new_paid_weight, new_remaining_weight, sale_id))

            rate_note = f" | Taux: {current_gold_rate} DA/g" if current_gold_rate else ""
            cursor.execute("INSERT INTO ClientPayments (client_id, payment_date, amount, notes) VALUES (%s, NOW(), %s, %s)", 
                           (sale['client_id'], amount, f"Règlement Vente #{sale_id}{rate_note}. {notes}"))

            conn.commit()
            return True
        except Exception as e:
            if conn: conn.rollback()
            return False
        finally:
            if conn: conn.close()

    def get_all_sales(self, start_date=None, end_date=None) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT s.*, c.name as client_name FROM Sales s LEFT JOIN Clients c ON s.client_id = c.id WHERE 1=1"
                params = []
                if start_date: query += " AND DATE(s.sale_date) >= %s"; params.append(start_date)
                if end_date: query += " AND DATE(s.sale_date) <= %s"; params.append(end_date)
                query += " ORDER BY s.sale_date DESC"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e: return []

    def get_sale_details(self, sale_id: int) -> Dict:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT s.*, c.name as client_name, c.phone as client_phone FROM Sales s LEFT JOIN Clients c ON s.client_id = c.id WHERE s.id = %s", (sale_id,))
                sale = cursor.fetchone()
                if not sale: return None
                
                cursor.execute("SELECT si.*, i.name as item_name, i.barcode, i.weight, m.name as metal_name, m.invoice_display_name FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id LEFT JOIN MetalTypes m ON i.metal_type_id = m.id WHERE si.sale_id = %s", (sale_id,))
                sale['items'] = cursor.fetchall()
                
                # 🟢 قراءة تاريخ الدفعات من جدول المدفوعات فقط لمنع التكرار
                query_payments = """
                    SELECT payment_date, amount, notes as note 
                    FROM ClientPayments 
                    WHERE sale_id = %s
                    ORDER BY payment_date ASC
                """
                cursor.execute(query_payments, (sale_id,))
                sale['payments_history'] = cursor.fetchall()
                
                return sale
        except Exception as e: return None

    def delete_sale(self, sale_id: int) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT client_id, paid_amount FROM Sales WHERE id = %s", (sale_id,))
            sale_info = cursor.fetchone()
            if not sale_info: return False
            client_id = sale_info['client_id']
            paid_amount = float(sale_info['paid_amount'] or 0)

            cursor.execute("SELECT inventory_id, sold_weight, sold_price FROM SaleItems WHERE sale_id = %s", (sale_id,))
            items = cursor.fetchall()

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
                    INSERT INTO ProductHistory (inventory_id, user_id, action_type, old_value, new_value, notes, action_date)
                    VALUES (%s, 1, 'ANNULATION_VENTE', 'Vendu', 'Disponible', %s, NOW())
                """, (inv_id, f"Annulation de la Vente #{sale_id} (Changement d'avis)"))

                cursor.execute("""
                    UPDATE Inventory 
                    SET status = 'Available', 
                        remaining_weight = CASE WHEN weight IS NOT NULL THEN LEAST(weight, remaining_weight + %s) ELSE remaining_weight + %s END,
                        remaining_quantity = CASE WHEN quantity IS NOT NULL THEN LEAST(quantity, remaining_quantity + %s) ELSE remaining_quantity + %s END,
                        sold_at = NULL, sold_price = NULL, reserved_for_client_id = NULL 
                    WHERE id = %s
                """, (sold_w, sold_w, qty_to_restore, qty_to_restore, inv_id))

            cursor.execute("SELECT location_id, currency_id, amount, session_id FROM MoneyTransactions WHERE related_sale_id = %s AND amount > 0 AND transaction_type = 'SALE'", (sale_id,))
            payments = cursor.fetchall()
            
            target_sess_id = None
            for p in payments:
                loc_id = p['location_id']
                cursor.execute("SELECT id FROM RegisterSessions WHERE location_id = %s AND status = 'OPEN' ORDER BY opened_at DESC LIMIT 1", (loc_id,))
                active_sess = cursor.fetchone()
                target_sess_id = active_sess['id'] if active_sess else p['session_id']

                cursor.execute("""
                    INSERT INTO MoneyTransactions 
                    (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id)
                    VALUES (NOW(), %s, %s, %s, 'REFUND', %s, %s)
                """, (loc_id, p['currency_id'], -p['amount'], f"Remboursement (Annulation Vente #{sale_id})", target_sess_id))

            if client_id and client_id != 1 and paid_amount > 0:
                cursor.execute("""
                    INSERT INTO ClientWalletTransactions 
                    (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                    VALUES (%s, 1, 'DEPOSIT', %s, %s, 1, NOW())
                """, (client_id, paid_amount, f"Acompte récupéré (Changement d'avis - Vente #{sale_id})"))

                if payments:
                    loc_id = payments[0]['location_id']
                    cursor.execute("""
                        INSERT INTO MoneyTransactions 
                        (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id)
                        VALUES (NOW(), %s, 1, %s, 'DEPOSIT', %s, %s)
                    """, (loc_id, paid_amount, f"Transfert vers Amanat (Annulation Vente #{sale_id})", target_sess_id))

            cursor.execute("UPDATE MoneyTransactions SET related_sale_id = NULL WHERE related_sale_id = %s", (sale_id,))
            cursor.execute("DELETE FROM SaleItems WHERE sale_id = %s", (sale_id,))
            cursor.execute("DELETE FROM Sales WHERE id = %s", (sale_id,))
            
            cursor.execute("DELETE FROM ClientWalletTransactions WHERE description LIKE %s AND transaction_type = 'DEPOSIT'", (f"ACOMPTE_VENTE|%Vente #{sale_id}%",))

            conn.commit()
            return True
        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur delete_sale: {e}")
            return False
        finally:
            if conn: conn.close()
            
    def get_sales_history(self):
        return self.get_all_sales()
    
    def get_unpaid_items_for_client(self, client_id: int) -> list:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        s.id as sale_id, 
                        s.final_amount as total_price, 
                        s.paid_amount, 
                        (s.final_amount - s.paid_amount) as remaining_debt,
                        s.sale_date,
                        GROUP_CONCAT(i.name SEPARATOR ' + ') as name,
                        GROUP_CONCAT(i.id SEPARATOR ',') as inventory_ids
                    FROM Sales s
                    LEFT JOIN SaleItems si ON s.id = si.sale_id
                    LEFT JOIN Inventory i ON si.inventory_id = i.id
                    WHERE s.client_id = %s 
                      AND s.payment_status IN ('Unpaid', 'Partial')
                    GROUP BY s.id
                    ORDER BY s.sale_date ASC
                """
                cursor.execute(query, (client_id,))
                return cursor.fetchall()
        except Exception as e:
            import logging
            logging.error(f"Error getting unpaid sales: {e}")
            return []

    def process_installment_payment(self, client_id: int, total_paid: float, allocations: list, session_id: int, user_id: int = 1, current_gold_rate: float = 0.0) -> bool:
        from decimal import Decimal, ROUND_HALF_UP
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True) 
                
                # 1. تحويل المدخلات الأساسية إلى Decimal بعد تحويلها إلى نصوص لتجنب بقايا الـ Float
                total_paid_dec = Decimal(str(total_paid))
                current_gold_rate_dec = Decimal(str(current_gold_rate)) if current_gold_rate > 0 else Decimal('0')
                total_allocated_to_sales = Decimal('0')

                for alloc in allocations:
                    sale_id = alloc['sale_id']
                    amount_allocated = Decimal(str(alloc['amount_allocated']))
                    inv_ids = alloc.get('inventory_ids', '').split(',')
                    first_inv_id = inv_ids[0] if inv_ids else None
                    
                    if amount_allocated <= Decimal('0'): continue
                        
                    total_allocated_to_sales += amount_allocated
                    
                    # حساب الوزن المكترى بالتقريب إلى 3 أرقام عشرية
                    if current_gold_rate_dec > Decimal('0'):
                        purchased_w = (amount_allocated / current_gold_rate_dec).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
                    else:
                        purchased_w = Decimal('0.000')

                    cursor.execute("""
                        UPDATE Sales 
                        SET paid_amount = paid_amount + %s,
                            paid_weight = paid_weight + %s,
                            remaining_weight = GREATEST(0, remaining_weight - %s)
                        WHERE id = %s
                    """, (float(amount_allocated), float(purchased_w), float(purchased_w), sale_id))
                    
                    # 🟢 جلب السعر الإجمالي والصافي للفاتورة لمعرفة نسبة الخصم
                    cursor.execute("SELECT total_amount, final_amount FROM Sales WHERE id = %s", (sale_id,))
                    sale_info = cursor.fetchone()
                    tot_amt = Decimal(str(sale_info['total_amount'] or 0))
                    fin_amt = Decimal(str(sale_info['final_amount'] or 0))
                    
                    # احتساب نسبة التخفيض للفاتورة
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
                        if rem_money <= Decimal('0.01'): break
                        
                        item_price_brut = Decimal(str(u_item['sold_price'] or 0))
                        
                        # 🟢 تطبيق نسبة التخفيض على القطعة لمعرفة المبلغ الفعلي المطلوب
                        item_price_net = item_price_brut * discount_ratio 
                        
                        item_w = Decimal(str(u_item['sold_weight'] or 1))
                        paid_so_far_w = Decimal(str(u_item['item_paid_weight'] or 0))
                        
                        # حساب المعدل الصافي وليس الخام
                        item_rate = item_price_net / item_w if item_w > Decimal('0') else Decimal('0')
                        money_paid_so_far = paid_so_far_w * item_rate
                        money_needed = item_price_net - money_paid_so_far
                        
                        if money_needed <= Decimal('0.05'): continue
                        
                        pay_for_this = min(rem_money, money_needed)
                        rem_money -= pay_for_this
                        
                        if item_rate > Decimal('0'):
                            weight_for_this = (pay_for_this / item_rate).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
                        else:
                            weight_for_this = Decimal('0.000')
                            
                        new_paid_w = paid_so_far_w + weight_for_this
                        
                        if new_paid_w > item_w:
                            new_paid_w = item_w
                            weight_for_this = new_paid_w - paid_so_far_w
                            
                        is_delivered = True if new_paid_w >= (item_w - Decimal('0.005')) else False
                        
                        cursor.execute("""
                            UPDATE SaleItems 
                            SET item_paid_weight = %s, 
                                is_delivered = %s,
                                delivery_date = IF(%s, NOW(), delivery_date)
                            WHERE id = %s
                        """, (float(new_paid_w), is_delivered, is_delivered, u_item['sale_item_id']))
                        
                        new_status = 'Sold' if is_delivered else 'Partially_Sold'
                        cursor.execute("""
                            UPDATE Inventory 
                            SET remaining_weight = GREATEST(0, remaining_weight - %s),
                                status = %s
                            WHERE id = %s
                        """, (float(weight_for_this), new_status, u_item['inventory_id']))

                    self.recalculate_sale_status(sale_id)

                    cursor.execute("SELECT payment_status FROM Sales WHERE id = %s", (sale_id,))
                    is_paid = (cursor.fetchone()['payment_status'] == 'Paid')
                    p_type = 'PAIEMENT_FACTURE' if is_paid else 'ACOMPTE_PRODUIT'
                    note_txt = "Règlement final de la facture" if is_paid else "Versement sur produit (Acompte)"

                    cursor.execute("""
                        INSERT INTO ClientPayments 
                        (client_id, sale_id, inventory_id, amount, payment_type, user_id, notes, metal_rate_at_payment, purchased_weight)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (client_id, sale_id, first_inv_id, float(amount_allocated), p_type, user_id, note_txt, float(current_gold_rate_dec), float(purchased_w)))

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
                return True

        except Exception as e:
            import logging
            logging.error(f"Error processing installment: {e}")
            return False

    def recalculate_sale_status(self, sale_id: int) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                cursor.execute("SELECT final_amount, total_weight FROM Sales WHERE id = %s", (sale_id,))
                sale = cursor.fetchone()
                if not sale: return False
                
                final_amount = float(sale['final_amount'] or 0)
                total_weight = float(sale['total_weight'] or 0)
                
                cursor.execute("""
                    SELECT SUM(amount) as total_paid, 
                           SUM(purchased_weight) as total_paid_weight 
                    FROM ClientPayments 
                    WHERE sale_id = %s
                """, (sale_id,))
                payments = cursor.fetchone()
                
                total_paid = float(payments['total_paid'] or 0)
                total_paid_weight = float(payments['total_paid_weight'] or 0)
                
                remaining_money = final_amount - total_paid
                remaining_weight = max(0.0, total_weight - total_paid_weight)
                
                if remaining_money <= 0.05 and remaining_weight <= 0.005:
                    new_status = 'Paid'
                elif total_paid > 0:
                    new_status = 'Partial'
                else:
                    new_status = 'Unpaid'
                    
                cursor.execute("""
                    UPDATE Sales 
                    SET paid_amount = %s, 
                        paid_weight = %s,
                        remaining_weight = %s,
                        payment_status = %s
                    WHERE id = %s
                """, (total_paid, total_paid_weight, remaining_weight, new_status, sale_id))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur recalculate_sale_status pour vente {sale_id}: {e}")
            return False
        
    def get_excel_style_transactions(self, search_text=""):
        """
        تجلب جميع العمليات بشكل مسطح (Flat) يشبه الإكسيل:
        [NO, Nom, Dates, Objets, Poids, Prix, Vers, Reste, Observation]
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT 
                        s.id AS NO,
                        c.id AS client_id,
                        c.name AS Nom,
                        s.sale_date AS Dates,
                        (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ') 
                         FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                         WHERE si.sale_id = s.id) AS Objets,
                        s.total_weight AS Poids,
                        s.final_amount AS Prix,
                        s.paid_amount AS Vers,
                        s.remaining_weight AS Reste_g, 
                        (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ') 
                         FROM ClientPayments cp 
                         WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                """
                params = []
                if search_text:
                    query += " WHERE c.name LIKE %s OR s.id LIKE %s"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])
                    
                query += " ORDER BY s.sale_date DESC LIMIT 500" # جلب آخر 500 عملية لتخفيف الضغط
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            import logging
            logging.error(f"Erreur get_excel_style_transactions: {e}")
            return []
        
    def get_excel_style_transactions_paginated(self, search_text="", limit=50, offset=0):
        """
        جلب العمليات للجدول بشكل مجزأ (Lazy Loading) مع عرض الباقي بالغرام
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT 
                        s.id AS NO,
                        c.id AS client_id,
                        c.name AS Nom,
                        s.sale_date AS Dates,
                        (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ') 
                         FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                         WHERE si.sale_id = s.id) AS Objets,
                        s.total_weight AS Poids,
                        s.final_amount AS Prix,
                        s.paid_amount AS Vers,
                        s.remaining_weight AS Reste_g,  -- 🟢 جلب الباقي بالغرام هنا
                        (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ') 
                         FROM ClientPayments cp 
                         WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                """
                params = []
                
                # 🟢 شرط الفلترة (إخفاء المبيعات النقدية التي ليس بها ديون)
                base_where = """ 
                    WHERE s.client_id IS NOT NULL 
                    AND (
                        s.remaining_amount > 0 
                        OR s.remaining_weight > 0
                        OR EXISTS (SELECT 1 FROM ClientPayments cp WHERE cp.sale_id = s.id)
                    )
                """ 
                
                if search_text:
                    query += base_where + " AND (c.name LIKE %s OR s.id LIKE %s)"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])
                else:
                    query += base_where
                    
                query += f" ORDER BY s.sale_date DESC LIMIT {int(limit)} OFFSET {int(offset)}"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            import logging
            logging.error(f"Erreur get_excel_style_paginated: {e}")
            return []
        
    def force_correct_sale_and_item(self, sale_id: int, new_data: dict) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 🟢 1. جلب البيانات القديمة لمعرفة الفارق المالي والوزني
            cursor.execute("SELECT paid_amount, client_id FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            old_sale = cursor.fetchone()
            
            old_paid = float(old_sale['paid_amount'] or 0)
            new_paid = float(new_data['paid_amount'])
            client_id = old_sale['client_id']
            
            # حساب الفارق في المبلغ المدفوع
            money_difference = new_paid - old_paid

            # 2. تحديث جدول المبيعات (Sales)
            query_sales = """
                UPDATE Sales 
                SET final_amount = %s, paid_amount = %s, remaining_amount = %s,
                    total_weight = %s, paid_weight = %s, remaining_weight = %s,
                    payment_status = %s
                WHERE id = %s
            """
            cursor.execute(query_sales, (
                new_data['final_amount'], new_data['paid_amount'], new_data['remaining_amount'],
                new_data['total_weight'], new_data['paid_weight'], new_data['remaining_weight'],
                new_data['payment_status'], sale_id
            ))

            # 🟢 3. تسجيل التسوية المحاسبية (Adjustment) لتبرير الفارق المالي
            if abs(money_difference) > 0.01:
                # إذا كان الفارق موجباً (الإدمن أضاف مبلغاً)، فهو إيداع في الصندوق. وإلا فهو سحب.
                trans_type = 'SALE_CORRECTION_DEPOSIT' if money_difference > 0 else 'SALE_CORRECTION_WITHDRAWAL'
                
                # إدراج المعاملة في الصندوق (MoneyTransactions)
                cursor.execute("""
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, related_sale_id, user_id, transaction_date)
                    VALUES (
                        (SELECT id FROM TreasuryLocations WHERE type = 'REGISTER' LIMIT 1), 
                        1, %s, %s, %s, %s, 1, NOW()
                    )
                """, (money_difference, trans_type, f"Correction Admin (Ajustement Vente #{sale_id})", sale_id))

                # إدراج المعاملة في سجل دفعات الزبون (ClientPayments) للحفاظ على التناسق
                cursor.execute("""
                    INSERT INTO ClientPayments 
                    (client_id, sale_id, amount, payment_type, notes, user_id)
                    VALUES (%s, %s, %s, 'CORRECTION_ADMIN', 'Ajustement forcé des paiements par l\'administrateur', 1)
                """, (client_id, sale_id, money_difference))

            # 4. هل يوجد تغيير للمنتوج (Inventory Item)؟
            if new_data.get('new_inventory_id'):
                new_inv_id = new_data['new_inventory_id']
                cursor.execute("SELECT id, inventory_id FROM SaleItems WHERE sale_id = %s LIMIT 1", (sale_id,))
                sale_item = cursor.fetchone()
                
                if sale_item:
                    old_inv_id = sale_item['inventory_id']
                    sale_item_id = sale_item['id']
                    
                    # إرجاع المنتوج القديم للمخزون
                    cursor.execute("UPDATE Inventory SET status = 'Available' WHERE id = %s", (old_inv_id,))
                    # ربط المنتوج الجديد
                    cursor.execute("UPDATE SaleItems SET inventory_id = %s WHERE id = %s", (new_inv_id, sale_item_id))
                    # تحديث حالة المنتوج الجديد
                    inv_status = 'Sold' if new_data['remaining_weight'] <= 0.005 else 'Partially_Sold'
                    cursor.execute("UPDATE Inventory SET status = %s WHERE id = %s", (inv_status, new_inv_id))
            else:
                cursor.execute("SELECT inventory_id FROM SaleItems WHERE sale_id = %s LIMIT 1", (sale_id,))
                sale_item = cursor.fetchone()
                if sale_item:
                    inv_status = 'Sold' if new_data['remaining_weight'] <= 0.005 else 'Partially_Sold'
                    cursor.execute("UPDATE Inventory SET status = %s WHERE id = %s", (inv_status, sale_item['inventory_id']))

            conn.commit()
            return True

        except Exception as e:
            if conn: conn.rollback()
            import logging
            logging.error(f"Erreur de correction forcée pour la vente {sale_id}: {e}")
            return False
        finally:
            if conn: conn.close()

    def process_reserved_item_payment(self, client_id: int, inventory_id: int, old_sale_id: int, 
                                      amount_paid: float, applied_discount: float, 
                                      paid_weight: float, metal_rate: float, 
                                      user_id: int, item_name: str) -> bool:
        """
        تطبيق دفعة على منتج محجوز في معاملة واحدة آمنة (Atomic Transaction)
        تتضمن تسجيل الدفعة، تحديث الفاتورة، تفاصيل الفاتورة، والمخزون.
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. تسجيل الدفعة المالية
            cursor.execute("""
                INSERT INTO ClientPayments 
                (client_id, sale_id, inventory_id, amount, used_amount, payment_type, user_id, notes, metal_rate_at_payment, purchased_weight)
                VALUES (%s, %s, %s, %s, %s, 'ACOMPTE_PRODUIT', %s, %s, %s, %s)
            """, (client_id, old_sale_id, inventory_id, amount_paid, amount_paid, user_id, f"Complément acompte sur: {item_name}", metal_rate, paid_weight))

            # 2. تحديث التخفيض في الفاتورة (إذا وجد)
            if applied_discount > 0.01:
                cursor.execute("""
                    UPDATE Sales 
                    SET discount = discount + %s,
                        final_amount = GREATEST(0, final_amount - %s)
                    WHERE id = %s
                """, (applied_discount, applied_discount, old_sale_id))

            # 3. تحديث تفاصيل المبيعات (SaleItems)
            cursor.execute("""
                SELECT sold_weight, item_paid_weight 
                FROM SaleItems 
                WHERE sale_id = %s AND inventory_id = %s FOR UPDATE
            """, (old_sale_id, inventory_id))
            db_item = cursor.fetchone()

            if db_item:
                sold_weight_float = float(db_item['sold_weight'] or 0)
                item_paid_weight_float = float(db_item['item_paid_weight'] or 0)
                new_total_paid_weight = round(item_paid_weight_float + paid_weight, 3)

                if new_total_paid_weight > sold_weight_float:
                    new_total_paid_weight = sold_weight_float
                    paid_weight = round(new_total_paid_weight - item_paid_weight_float, 3)

                is_delivered = new_total_paid_weight >= (sold_weight_float - 0.005)

                cursor.execute("""
                    UPDATE SaleItems 
                    SET item_paid_weight = %s,
                        is_delivered = %s,
                        delivery_date = IF(%s, NOW(), delivery_date)
                    WHERE sale_id = %s AND inventory_id = %s
                """, (new_total_paid_weight, is_delivered, is_delivered, old_sale_id, inventory_id))

                # 4. تحديث المخزون (Inventory)
                if is_delivered:
                    cursor.execute("""
                        UPDATE Inventory 
                        SET remaining_weight = 0, status = 'Sold' 
                        WHERE id = %s
                    """, (inventory_id,))
                else:
                    cursor.execute("""
                        UPDATE Inventory 
                        SET remaining_weight = GREATEST(0, remaining_weight - %s), status = 'Partially_Sold' 
                        WHERE id = %s
                    """, (paid_weight, inventory_id))

            conn.commit()
            
            # 5. إعادة حساب حالة الفاتورة النهائية
            self.recalculate_sale_status(old_sale_id)
            return True

        except Exception as e:
            if conn: conn.rollback()
            import logging
            logging.error(f"Erreur process_reserved_item_payment: {e}")
            return False
        finally:
            if conn: conn.close()