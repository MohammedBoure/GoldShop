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

            query_sale = """
                INSERT INTO Sales (
                    client_id, total_cost, total_amount, discount, total_facon,
                    final_amount, paid_amount, paid_weight, remaining_weight, 
                    payment_status, sale_date
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            """
            cursor.execute(query_sale, (
                client_id, total_cost, total_amount, discount, total_facon, 
                final_amount, paid_amount, paid_weight, remaining_weight, payment_status
            ))
            sale_id = cursor.lastrowid

            for item in items:
                inventory_id = item.get('id') or item.get('inventory_id')
                price = float(item.get('selling_price') or item.get('sold_price') or item.get('cart_line_total') or 0)
                weight = float(item.get('weight') or item.get('sold_weight') or item.get('cart_sold_weight') or 0)
                qty = int(item.get('quantity') or item.get('sold_qty') or item.get('cart_sold_qty') or 1)
                
                allocated_payment = float(item.get('allocated_payment', price))
                item_paid_ratio = (allocated_payment / price) if price > 0 else 1.0
                item_paid_weight = weight * item_paid_ratio
                
                item_cost = float(item.get('real_calculated_cost') or 0)
                metal_rate = float(item.get('metal_cost_per_gram') or item.get('metal_rate_at_sale') or 0)
                item_type = item.get('item_type', 'WEIGHT')

                cursor.execute("""
                    INSERT INTO SaleItems (sale_id, inventory_id, sold_price, sold_weight, cost_price, metal_rate_at_sale)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (sale_id, inventory_id, price, weight, item_cost, metal_rate))

                cursor.execute("SELECT remaining_weight, remaining_quantity FROM Inventory WHERE id = %s FOR UPDATE", (inventory_id,))
                inv_data = cursor.fetchone()
                
                if inv_data:
                    old_rem_w = float(inv_data['remaining_weight'] or 0)
                    old_rem_q = int(inv_data['remaining_quantity'] or 0)
                    
                    new_rem_w = max(0.0, old_rem_w - item_paid_weight)
                    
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

            # 🟢 تسجيل التسبيق (Acompte) كـ DEPOSIT مع كود سري في الوصف لتجنب خطأ قاعدة البيانات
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

            # 1. تقريب المبالغ إلى فاصلتين عشريتين (للعملة)
            final_price = round(float(sale.get('final_amount') or 0), 2)
            current_paid = round(float(sale.get('paid_amount') or 0), 2)
            new_paid_amount = round(current_paid + amount, 2)
            
            total_weight = round(float(sale.get('paid_weight') or 0) + float(sale.get('remaining_weight') or 0), 3)
            
            # 2. إضافة هامش تسامح صغير جداً (0.05 دينار) لامتصاص أخطاء الفاصلة
            if new_paid_amount >= (final_price - 0.05):
                new_status = 'Paid'
                new_paid_amount = final_price # إجبار المبلغ ليكون مطابقاً تماماً
                new_paid_weight = total_weight
                new_remaining_weight = 0.0
            else:
                new_status = 'Partial'
                ratio = new_paid_amount / final_price if final_price > 0 else 1.0
                ratio = min(1.0, max(0.0, ratio))
                
                # 3. تقريب الأوزان إلى 3 فواصل عشرية (للذهب)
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
                cursor.execute("SELECT si.*, i.name as item_name, i.barcode, i.weight, m.name as metal_name FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id LEFT JOIN MetalTypes m ON i.metal_type_id = m.id WHERE si.sale_id = %s", (sale_id,))
                sale['items'] = cursor.fetchall()
                return sale
        except Exception as e: return None

    def delete_sale(self, sale_id: int) -> bool:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 🟢 1. جلب معلومات الفاتورة لمعرفة العميل والمبلغ المدفوع
            cursor.execute("SELECT client_id, paid_amount FROM Sales WHERE id = %s", (sale_id,))
            sale_info = cursor.fetchone()
            if not sale_info: return False
            client_id = sale_info['client_id']
            paid_amount = float(sale_info['paid_amount'] or 0)

            # 🟢 2. إرجاع المخزون وتسجيل حركة (Historique) لكل قطعة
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

            # 🟢 3. معالجة الصندوق (إلغاء المداخيل)
            cursor.execute("SELECT location_id, currency_id, amount, session_id FROM MoneyTransactions WHERE related_sale_id = %s AND amount > 0 AND transaction_type = 'SALE'", (sale_id,))
            payments = cursor.fetchall()
            
            target_sess_id = None
            for p in payments:
                loc_id = p['location_id']
                cursor.execute("SELECT id FROM RegisterSessions WHERE location_id = %s AND status = 'OPEN' ORDER BY opened_at DESC LIMIT 1", (loc_id,))
                active_sess = cursor.fetchone()
                target_sess_id = active_sess['id'] if active_sess else p['session_id']

                # إنشاء وصل سحب (Refund) لإلغاء المداخيل من الفاتورة
                cursor.execute("""
                    INSERT INTO MoneyTransactions 
                    (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id)
                    VALUES (NOW(), %s, %s, %s, 'REFUND', %s, %s)
                """, (loc_id, p['currency_id'], -p['amount'], f"Remboursement (Annulation Vente #{sale_id})", target_sess_id))

            # 🟢 4. السر هنا: تحويل المبلغ المدفوع بالكامل إلى أمانات الزبون (إذا لم يكن زبوناً عابراً)
            if client_id and client_id != 1 and paid_amount > 0:
                # أ. تسجيل المبلغ في محفظة الزبون (Client Wallet) كأمانة متاحة للاستخدام!
                cursor.execute("""
                    INSERT INTO ClientWalletTransactions 
                    (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                    VALUES (%s, 1, 'DEPOSIT', %s, %s, 1, NOW())
                """, (client_id, paid_amount, f"Acompte récupéré (Changement d'avis - Vente #{sale_id})"))

                # ب. إدخال وهمي في الصندوق بأن الأموال التي تم استرجاعها دخلت كأمانة (لكي يبقى الصندوق متوازناً)
                if payments:
                    loc_id = payments[0]['location_id']
                    cursor.execute("""
                        INSERT INTO MoneyTransactions 
                        (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id)
                        VALUES (NOW(), %s, 1, %s, 'DEPOSIT', %s, %s)
                    """, (loc_id, paid_amount, f"Transfert vers Amanat (Annulation Vente #{sale_id})", target_sess_id))

            # 🟢 5. مسح الفاتورة والارتباطات
            cursor.execute("UPDATE MoneyTransactions SET related_sale_id = NULL WHERE related_sale_id = %s", (sale_id,))
            cursor.execute("DELETE FROM SaleItems WHERE sale_id = %s", (sale_id,))
            cursor.execute("DELETE FROM Sales WHERE id = %s", (sale_id,))
            
            # مسح أي تسجيل تسبيق قديم مرتبط بهذه الفاتورة في المحفظة منعاً للتكرار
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
        """
        هذه الدالة تعوض نظرتك في ملف الإكسيل للبحث عن المنتجات التي لم يدفع الزبون ثمنها كاملاً.
        """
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

    def process_installment_payment(self, client_id: int, total_paid: float, allocations: list, session_id: int, user_id: int = 1) -> bool:
        """
        هذه الدالة تقوم بتسجيل Versement.
        تأخذ المبلغ، تسدد به الفواتير المحددة، وإذا اكتمل الدفع تحرر المنتج (LIVRÉ).
        وإذا بقي مبلغ زائد، تضعه في حساب الزبون (Avance / Versement Libre).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                total_allocated_to_sales = 0.0

                # 1. تسديد المنتجات المحجوزة
                for alloc in allocations:
                    sale_id = alloc['sale_id']
                    amount_allocated = float(alloc['amount_allocated'])
                    inv_ids = alloc.get('inventory_ids', '').split(',')
                    
                    if amount_allocated <= 0:
                        continue
                        
                    total_allocated_to_sales += amount_allocated

                    # إضافة الدفعة للفاتورة
                    cursor.execute("""
                        UPDATE Sales 
                        SET paid_amount = paid_amount + %s,
                            payment_status = CASE 
                                WHEN (paid_amount + %s) >= (final_amount - 0.01) THEN 'Paid' 
                                ELSE 'Partial' 
                            END
                        WHERE id = %s
                    """, (amount_allocated, amount_allocated, sale_id))
                    
                    # التحقق مما إذا اكتمل الدفع لتحرير المنتج
                    cursor.execute("SELECT payment_status FROM Sales WHERE id = %s", (sale_id,))
                    status_result = cursor.fetchone()
                    
                    if status_result and status_result[0] == 'Paid':
                        for inv_id in inv_ids:
                            if inv_id and inv_id.strip():
                                # تحويل حالة المنتج إلى مُباع نهائياً
                                cursor.execute("UPDATE Inventory SET status = 'Sold' WHERE id = %s", (inv_id.strip(),))

                # 2. تسجيل المبلغ المتبقي كدفعة حرة (Versement Libre)
                remaining_unallocated = total_paid - total_allocated_to_sales
                
                if remaining_unallocated > 0.01:
                    description = "Versement Libre (Avance / Acompte non alloué)"
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions 
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, 1, 'DEPOSIT', %s, %s, %s, NOW())
                    """, (client_id, remaining_unallocated, description, user_id))

                # 3. إدخال إجمالي المبلغ إلى صندوق المحل
                cursor.execute("""
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, session_id, user_id)
                    VALUES (
                        (SELECT location_id FROM RegisterSessions WHERE id = %s),
                        1, %s, 'VERSEMENT_CLIENT', %s, %s, %s
                    )
                """, (session_id, total_paid, f"Versement client ID: {client_id}", session_id, user_id))

                conn.commit()
                return True

        except Exception as e:
            import logging
            logging.error(f"Error processing installment: {e}")
            return False
        
    def get_unpaid_items_for_client(self, client_id: int) -> list:
        """
        هذه الدالة تعوض نظرتك في ملف الإكسيل للبحث عن المنتجات التي لم يدفع الزبون ثمنها كاملاً.
        """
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

    def process_installment_payment(self, client_id: int, total_paid: float, allocations: list, session_id: int, user_id: int = 1) -> bool:
        """
        هذه الدالة تقوم بتسجيل Versement.
        تأخذ المبلغ، تسدد به الفواتير المحددة، وإذا اكتمل الدفع تحرر المنتج (LIVRÉ).
        وإذا بقي مبلغ زائد، تضعه في حساب الزبون (Avance / Versement Libre).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                total_allocated_to_sales = 0.0

                # 1. تسديد المنتجات المحجوزة
                for alloc in allocations:
                    sale_id = alloc['sale_id']
                    amount_allocated = float(alloc['amount_allocated'])
                    inv_ids = alloc.get('inventory_ids', '').split(',')
                    
                    if amount_allocated <= 0:
                        continue
                        
                    total_allocated_to_sales += amount_allocated

                    # إضافة الدفعة للفاتورة
                    cursor.execute("""
                        UPDATE Sales 
                        SET paid_amount = paid_amount + %s,
                            payment_status = CASE 
                                WHEN (paid_amount + %s) >= (final_amount - 0.01) THEN 'Paid' 
                                ELSE 'Partial' 
                            END
                        WHERE id = %s
                    """, (amount_allocated, amount_allocated, sale_id))
                    
                    # التحقق مما إذا اكتمل الدفع لتحرير المنتج
                    cursor.execute("SELECT payment_status FROM Sales WHERE id = %s", (sale_id,))
                    status_result = cursor.fetchone()
                    
                    if status_result and status_result[0] == 'Paid':
                        for inv_id in inv_ids:
                            if inv_id and inv_id.strip():
                                # تحويل حالة المنتج إلى مُباع نهائياً
                                cursor.execute("UPDATE Inventory SET status = 'Sold' WHERE id = %s", (inv_id.strip(),))

                # 2. تسجيل المبلغ المتبقي كدفعة حرة (Versement Libre)
                remaining_unallocated = total_paid - total_allocated_to_sales
                
                if remaining_unallocated > 0.01:
                    description = "Versement Libre (Avance / Acompte non alloué)"
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions 
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, 1, 'DEPOSIT', %s, %s, %s, NOW())
                    """, (client_id, remaining_unallocated, description, user_id))

                # 3. إدخال إجمالي المبلغ إلى صندوق المحل
                cursor.execute("""
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, session_id, user_id)
                    VALUES (
                        (SELECT location_id FROM RegisterSessions WHERE id = %s),
                        1, %s, 'VERSEMENT_CLIENT', %s, %s, %s
                    )
                """, (session_id, total_paid, f"Versement client ID: {client_id}", session_id, user_id))

                conn.commit()
                return True

        except Exception as e:
            import logging
            logging.error(f"Error processing installment: {e}")
            return False