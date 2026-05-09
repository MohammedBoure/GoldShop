# database/sale_item_manager.py

import mysql.connector
import logging
import datetime
from typing import List, Dict, Optional, Tuple
from .system_logger import log_methods 

@log_methods("SaleItemManager")
class SaleItemManager:
    """
    Gère les opérations sur les lignes de vente (SaleItems).
    Utile pour récupérer les détails d'une vente, gérer les retours partiels (une seule pièce),
    et gérer les paiements/livraisons par article.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def get_items_by_sale_id(self, sale_id: int) -> List[Dict]:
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

            cursor.execute("""
                INSERT INTO ProductHistory (inventory_id, user_id, action_type, old_value, new_value, notes, action_date)
                VALUES (%s, 1, 'RETOUR_PARTIEL', 'Vendu', 'Disponible', %s, NOW())
            """, (inv_id, f"Retour d'un article de la Vente #{sale_id}"))

            cursor.execute("""
                UPDATE Inventory 
                SET status = 'Available',
                    remaining_weight = CASE WHEN weight IS NOT NULL THEN LEAST(weight, remaining_weight + %s) ELSE remaining_weight + %s END,
                    remaining_quantity = CASE WHEN quantity IS NOT NULL THEN LEAST(quantity, remaining_quantity + %s) ELSE remaining_quantity + %s END,
                    reserved_for_client_id = NULL
                WHERE id = %s
            """, (weight, weight, qty_to_restore, qty_to_restore, inv_id))

            # 🟢 تعديل هام جداً: قراءة نسبة التخفيض للفاتورة الأم لتخصم السعر الصافي وليس الإجمالي
            cursor.execute("SELECT client_id, total_amount, final_amount, paid_amount, total_weight, paid_weight, remaining_weight, total_cost, total_facon FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            sale_data = cursor.fetchone()

            if sale_data:
                client_id = sale_data['client_id']
                old_total_amt = float(sale_data['total_amount'] or 0)
                old_final = float(sale_data['final_amount'] or 0)
                old_paid = float(sale_data['paid_amount'] or 0)
                old_total_w = float(sale_data['total_weight'] or 0)
                old_paid_w = float(sale_data['paid_weight'] or 0)
                
                # حساب نسبة الخصم
                discount_ratio = (old_final / old_total_amt) if old_total_amt > 0 else 1.0
                net_price_of_item = price * discount_ratio # السعر الفعلي الذي دفعه الزبون للقطعة
                
                new_total_amt = max(0.0, old_total_amt - price)
                new_final = max(0.0, old_final - net_price_of_item) # خصم الصافي
                new_total_w = max(0.0, old_total_w - weight)
                
                refund_amt = 0.0
                new_paid = old_paid
                if old_paid > new_final:
                    refund_amt = old_paid - new_final
                    new_paid = new_final
                    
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
                    SET total_amount = %s,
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
                cursor.execute(update_sale_query, (new_total_amt, new_total_w, cost, new_final, price, new_paid, new_paid_w, new_remaining_w, new_status, sale_id))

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
                        
                        if client_id and client_id != 1:
                            cursor.execute("""
                                INSERT INTO ClientWalletTransactions 
                                (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                                VALUES (%s, %s, 'WITHDRAWAL', %s, %s, 1, NOW())
                            """, (client_id, g_curr_id, refund_weight, f"Retrait Or (Remboursement Retour Article Vente #{sale_id})"))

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

    def process_item_payment(self, sale_item_id: int, payment_amount: float, metal_rate: float) -> Dict:
        if metal_rate <= 0:
            raise ValueError("Le taux du métal (metal_rate) doit être supérieur à zéro.")

        purchased_weight = payment_amount / metal_rate

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                update_query = """
                    UPDATE SaleItems 
                    SET item_paid_weight = item_paid_weight + %s
                    WHERE id = %s
                """
                cursor.execute(update_query, (purchased_weight, sale_item_id))
                conn.commit()

            is_ready = self.check_and_deliver_item(sale_item_id)
            
            return {
                "added_weight": purchased_weight,
                "is_delivered": is_ready
            }
        except Exception as e:
            logging.error(f"Erreur lors du traitement du paiement pour l'article {sale_item_id}: {e}")
            raise e

    def check_and_deliver_item(self, sale_item_id: int) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(
                    "SELECT sold_weight, item_paid_weight, is_delivered FROM SaleItems WHERE id = %s", 
                    (sale_item_id,)
                )
                item = cursor.fetchone()

                if not item:
                    raise ValueError("Article introuvable dans la base de données.")

                tolerance = 0.001 
                
                if (item['item_paid_weight'] >= (item['sold_weight'] - tolerance)) and not item['is_delivered']:
                    update_delivery = """
                        UPDATE SaleItems 
                        SET is_delivered = TRUE, delivery_date = %s
                        WHERE id = %s
                    """
                    cursor.execute(update_delivery, (datetime.datetime.now(), sale_item_id))
                    conn.commit()
                    return True 
                
                return False
        except Exception as e:
            logging.error(f"Erreur lors de la vérification/livraison de l'article {sale_item_id}: {e}")
            raise e

    def get_invoice_items_status(self, sale_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        id, inventory_id, sold_weight, item_paid_weight, 
                        is_delivered, delivery_date,
                        (sold_weight - item_paid_weight) AS remaining_weight
                    FROM SaleItems 
                    WHERE sale_id = %s
                """
                cursor.execute(query, (sale_id,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération du statut des articles pour la vente {sale_id}: {e}")
            return []
        
    def get_item_debt_details(self, inventory_id: int) -> Optional[Dict]:
        """
        يجلب تفاصيل الدين المتبقي لمنتج محجوز جزئياً (Partially_Sold).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. جلب بيانات الفاتورة الأصلية للمنتج
                cursor.execute("""
                    SELECT si.sale_id, si.sold_price, si.sold_weight,
                           s.total_amount, s.final_amount
                    FROM SaleItems si
                    JOIN Sales s ON si.sale_id = s.id
                    WHERE si.inventory_id = %s
                    ORDER BY si.id DESC LIMIT 1
                """, (inventory_id,))
                old_sale = cursor.fetchone()

                if not old_sale:
                    return None

                brut_price     = float(old_sale['sold_price'] or 0)
                tot_amt        = float(old_sale['total_amount'] or 1)
                fin_amt        = float(old_sale['final_amount'] or 1)
                
                # حساب نسبة الخصم والسعر الصافي
                discount_ratio = fin_amt / tot_amt if tot_amt > 0 else 1.0
                net_agreed_price = brut_price * discount_ratio

                # 2. جلب مجموع الدفعات التي تمت على هذا المنتج
                cursor.execute("""
                    SELECT COALESCE(SUM(amount), 0) as total_paid_for_item
                    FROM ClientPayments
                    WHERE sale_id = %s
                      AND (inventory_id = %s OR inventory_id IS NULL)
                      AND payment_type IN ('ACOMPTE_PRODUIT','PAIEMENT_FACTURE')
                """, (old_sale['sale_id'], inventory_id))
                paid_res = cursor.fetchone()

                exact_debt = net_agreed_price - float(paid_res['total_paid_for_item'])

                return {
                    'original_sale_id': old_sale['sale_id'],
                    'original_agreed_price': net_agreed_price,
                    'original_sold_weight': float(old_sale['sold_weight'] or 1),
                    'exact_remaining_debt': max(0.0, round(exact_debt, 2))
                }
        except Exception as e:
            logging.error(f"Erreur get_item_debt_details pour inventory_id {inventory_id}: {e}")
            return None
        
    def get_latest_sale_id_for_item(self, inventory_id: int) -> Optional[int]:
        """تجلب رقم آخر فاتورة تم بيع هذا المنتج فيها"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT sale_id 
                    FROM SaleItems 
                    WHERE inventory_id = %s 
                    ORDER BY id DESC 
                    LIMIT 1
                """, (inventory_id,))
                result = cursor.fetchone()
                return result['sale_id'] if result else None
        except Exception as e:
            import logging
            logging.error(f"Erreur get_latest_sale_id_for_item: {e}")
            return None