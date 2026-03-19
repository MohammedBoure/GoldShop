# database/sale_item_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple

class SaleItemManager:
    """
    Gère les opérations sur les lignes de vente (SaleItems).
    Utile pour récupérer les détails d'une vente ou gérer les retours partiels (une seule pièce).
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def get_items_by_sale_id(self, sale_id: int) -> List[Dict]:
        """
        Récupère tous les articles liés à une vente spécifique.
        Jointure avec Inventory, MetalTypes et Categories pour un affichage complet.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        si.id as sale_item_id,
                        si.sale_id,
                        si.sold_price,
                        si.sold_weight,
                        
                        i.id as inventory_id,
                        i.barcode,
                        i.name as product_name,
                        
                        mt.name as metal_type,
                        c.name as category_name
                        
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Categories c ON i.category_id = c.id
                    
                    WHERE si.sale_id = %s
                    ORDER BY i.name ASC
                """
                cursor.execute(query, (sale_id,))
                items = cursor.fetchall()
                logging.info(f"{len(items)} articles trouvés pour la vente #{sale_id}.")
                return items
        except Exception as e:
            logging.error(f"Erreur récupération articles vente {sale_id}: {e}")
            return []

    def return_single_item(self, sale_item_id: int) -> Tuple[bool, str]:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT * FROM SaleItems WHERE id = %s FOR UPDATE", (sale_item_id,))
            item = cursor.fetchone()
            
            if not item:
                conn.rollback()
                return False, "Article introuvable."

            sale_id = item['sale_id']
            inv_id = item['inventory_id']
            price = float(item['sold_price'])
            weight = float(item['sold_weight'])
            cost = float(item['cost_price'] or 0) 

            # استنتاج الكمية المرجعة
            cursor.execute("SELECT weight, selling_price FROM Inventory WHERE id = %s", (inv_id,))
            inv_data = cursor.fetchone()
            
            qty_to_restore = 1
            if inv_data:
                inv_w = float(inv_data['weight'] or 0)
                inv_p = float(inv_data['selling_price'] or 0)
                if weight > 0.005 and inv_w > 0.005:
                    qty_to_restore = max(1, int(round(weight / inv_w)))
                elif weight <= 0.005 and inv_p > 0.005:
                    qty_to_restore = max(1, int(round(price / inv_p)))

            # 1. تسجيل الحدث في Historique
            cursor.execute("""
                INSERT INTO ProductHistory (inventory_id, user_id, action_type, old_value, new_value, notes, action_date)
                VALUES (%s, 1, 'RETOUR_PARTIEL', 'Vendu', 'Disponible', %s, NOW())
            """, (inv_id, f"Retour d'un article de la Vente #{sale_id}"))

            # 2. إرجاع الوزن والكمية للمخزون مع وضع سقف يمنع التراكم
            cursor.execute("""
                UPDATE Inventory 
                SET status = 'Available',
                    remaining_weight = CASE WHEN weight IS NOT NULL THEN LEAST(weight, remaining_weight + %s) ELSE remaining_weight + %s END,
                    remaining_quantity = CASE WHEN quantity IS NOT NULL THEN LEAST(quantity, remaining_quantity + %s) ELSE remaining_quantity + %s END,
                    reserved_for_client_id = NULL
                WHERE id = %s
            """, (weight, weight, qty_to_restore, qty_to_restore, inv_id))

            # 3. 🟢 تحديث الفاتورة الأم بشكل شامل (المال والذهب معاً)
            cursor.execute("SELECT client_id, final_amount, paid_amount, total_weight, paid_weight, remaining_weight, total_cost, total_facon FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            sale_data = cursor.fetchone()

            if sale_data:
                client_id = sale_data['client_id']
                old_final = float(sale_data['final_amount'] or 0)
                old_paid = float(sale_data['paid_amount'] or 0)
                old_total_w = float(sale_data['total_weight'] or 0)
                old_paid_w = float(sale_data['paid_weight'] or 0)
                
                new_final = max(0.0, old_final - price)
                new_total_w = max(0.0, old_total_w - weight)
                
                # حساب الإرجاع المالي (الدينار)
                refund_amt = 0.0
                new_paid = old_paid
                if old_paid > new_final:
                    refund_amt = old_paid - new_final
                    new_paid = new_final
                    
                # حساب إرجاع الذهب (الغرامات)
                refund_weight = 0.0
                new_paid_w = old_paid_w
                if old_paid_w > new_total_w:
                    refund_weight = old_paid_w - new_total_w
                    new_paid_w = new_total_w
                    
                new_remaining_w = max(0.0, new_total_w - new_paid_w)
                
                new_status = 'Paid' if (new_paid >= new_final - 0.05 and new_remaining_w <= 0.005) else 'Partial'
                if new_paid <= 0.01 and new_paid_w <= 0.005: new_status = 'Unpaid'

                update_sale_query = """
                    UPDATE Sales 
                    SET total_amount = GREATEST(0, total_amount - %s),
                        total_weight = %s,
                        total_cost = GREATEST(0, total_cost - %s),
                        final_amount = %s,
                        total_facon = GREATEST(0, total_facon - %s),
                        paid_amount = %s,
                        paid_weight = %s,
                        remaining_weight = %s,
                        payment_status = %s
                    WHERE id = %s
                """
                cursor.execute(update_sale_query, (price, new_total_w, cost, new_final, price, new_paid, new_paid_w, new_remaining_w, new_status, sale_id))

                # 4. 🟢 إرجاع المال/الذهب وإصدار وصولات السحب وتحديث محفظة الزبون بذكاء
                if refund_amt > 0 or refund_weight > 0:
                    cursor.execute("SELECT location_id, currency_id, session_id FROM MoneyTransactions WHERE related_sale_id = %s LIMIT 1", (sale_id,))
                    payment_info = cursor.fetchone()
                    
                    loc_id = payment_info['location_id'] if payment_info else 1
                    curr_id = payment_info['currency_id'] if payment_info else 1
                    orig_sess = payment_info['session_id'] if payment_info else None
                        
                    cursor.execute("SELECT id FROM RegisterSessions WHERE location_id = %s AND status = 'OPEN' ORDER BY opened_at DESC LIMIT 1", (loc_id,))
                    active_sess = cursor.fetchone()
                    target_sess_id = active_sess['id'] if active_sess else orig_sess
                    
                    if refund_amt > 0:
                        cursor.execute("""
                            INSERT INTO MoneyTransactions 
                            (transaction_date, location_id, currency_id, amount, transaction_type, description, related_sale_id, session_id)
                            VALUES (NOW(), %s, %s, %s, 'REFUND', %s, %s, %s)
                        """, (loc_id, curr_id, -refund_amt, f"Remboursement Retour Article Vente #{sale_id}", sale_id, target_sess_id))
                        
                        # سحب من محفظة الزبون (إلغاء الأمانة)
                        if client_id and client_id != 1:
                            cursor.execute("""
                                INSERT INTO ClientWalletTransactions 
                                (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                                VALUES (%s, %s, 'WITHDRAWAL', %s, %s, 1, NOW())
                            """, (client_id, curr_id, refund_amt, f"Retrait (Remboursement Retour Article Vente #{sale_id})"))

                    if refund_weight > 0:
                        cursor.execute("SELECT id FROM Currencies WHERE code='OR' OR symbol='g' LIMIT 1")
                        gold_curr = cursor.fetchone()
                        g_curr_id = gold_curr['id'] if gold_curr else 4
                        
                        cursor.execute("""
                            INSERT INTO MoneyTransactions 
                            (transaction_date, location_id, currency_id, amount, transaction_type, description, related_sale_id, session_id)
                            VALUES (NOW(), %s, %s, %s, 'REFUND', %s, %s, %s)
                        """, (loc_id, g_curr_id, -refund_weight, f"Remboursement Or Retour Article Vente #{sale_id}", sale_id, target_sess_id))
                        
                        # سحب الذهب من محفظة الزبون (إلغاء أمانة الذهب)
                        if client_id and client_id != 1:
                            cursor.execute("""
                                INSERT INTO ClientWalletTransactions 
                                (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                                VALUES (%s, %s, 'WITHDRAWAL', %s, %s, 1, NOW())
                            """, (client_id, g_curr_id, refund_weight, f"Retrait Or (Remboursement Retour Article Vente #{sale_id})"))

            # 5. حذف السطر من جدول المبيعات
            cursor.execute("DELETE FROM SaleItems WHERE id = %s", (sale_item_id,))

            conn.commit()
            logging.info(f"Article {sale_item_id} retourné. Historique enregistré et soldes ajustés.")
            return True, "Article retourné, argent remboursé et historique enregistré."

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur retour article {sale_item_id}: {e}")
            return False, str(e)
        finally:
            if conn: conn.close()