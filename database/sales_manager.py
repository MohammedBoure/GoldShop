# database/sales_manager.py

import mysql.connector
import logging
from typing import List, Dict, Tuple, Optional
from datetime import datetime

class SalesManager:
    """
    Gère les opérations de vente (Sales, SaleItems, Paiements).
    C'est le module transactionnel qui transforme le stock en argent.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def create_sale_transaction(self, client_id, items, discount, paid_amount):
        """
        إنشاء عملية بيع كاملة (Transaction).
        مصححة للتعامل مع القيم الفارغة ومسميات المفاتيح المختلفة.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. حساب الإجماليات بأمان
                # نستخدم .get() مع قيمة افتراضية 0 لضمان عدم حدوث خطأ NoneType
                total_amount = sum(float(item.get('selling_price') or item.get('sold_price') or 0) for item in items)
                
                # ضمان أن الخصم والمبلغ المدفوع أرقام وليست None
                discount = float(discount or 0)
                paid_amount = float(paid_amount or 0)
                
                final_amount = total_amount - discount
                
                # تحديد حالة الدفع
                payment_status = 'Paid' if paid_amount >= (final_amount - 0.01) else 'Partial'
                if paid_amount <= 0 and final_amount > 0:
                    payment_status = 'Unpaid'

                # 2. إدخال رأس الفاتورة
                query_sale = """
                    INSERT INTO Sales (client_id, total_amount, discount, final_amount, paid_amount, payment_status, sale_date)
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                """
                cursor.execute(query_sale, (client_id, total_amount, discount, final_amount, paid_amount, payment_status))
                sale_id = cursor.lastrowid

                # 3. إدخال العناصر وتحديث المخزون
                for item in items:
                    # التحقق من مفتاح المعرف (قد يكون 'id' أو 'inventory_id')
                    inventory_id = item.get('id') or item.get('inventory_id')
                    price = float(item.get('selling_price') or item.get('sold_price') or 0)
                    weight = float(item.get('weight') or item.get('sold_weight') or 0)

                    # أ. إضافة للسجل SaleItems
                    query_item = """
                        INSERT INTO SaleItems (sale_id, inventory_id, sold_price, sold_weight)
                        VALUES (%s, %s, %s, %s)
                    """
                    cursor.execute(query_item, (sale_id, inventory_id, price, weight))

                    # ب. تحديث المخزون (إنقاص الكمية)
                    cursor.execute("UPDATE Inventory SET quantity = quantity - 1 WHERE id = %s", (inventory_id,))

                    # ج. وسم المنتج كـ 'Sold' إذا انتهت الكمية
                    cursor.execute("SELECT quantity FROM Inventory WHERE id = %s", (inventory_id,))
                    res = cursor.fetchone()
                    if res and res[0] <= 0:
                        cursor.execute("""
                            UPDATE Inventory 
                            SET status = 'Sold', sold_at = NOW(), sold_price = %s 
                            WHERE id = %s
                        """, (price, inventory_id))

                conn.commit()
                logging.info(f"Vente #{sale_id} enregistrée avec succès.")
                return True, sale_id

        except Exception as e:
            logging.error(f"General Error in create_sale_transaction: {e}")
            return False, str(e)
        
    def get_all_sales(self, start_date=None, end_date=None) -> List[Dict]:
        """
        Récupère l'historique des ventes.
        هذه هي الدالة التي كانت ناقصة وتسبب الخطأ.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT s.*, c.name as client_name 
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE 1=1
                """
                params = []
                
                if start_date:
                    query += " AND DATE(s.sale_date) >= %s"
                    params.append(start_date)
                
                if end_date:
                    query += " AND DATE(s.sale_date) <= %s"
                    params.append(end_date)
                
                query += " ORDER BY s.sale_date DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique ventes: {e}")
            return []

    def get_sale_details(self, sale_id: int) -> Dict:
        """
        Récupère les détails complets d'une vente (Header + Items).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # Header
                query_header = """
                    SELECT s.*, c.name as client_name, c.phone as client_phone
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE s.id = %s
                """
                cursor.execute(query_header, (sale_id,))
                sale = cursor.fetchone()
                
                if not sale: return None

                # Items
                # نستخدم inventory_item_id لأن هذا هو الاسم في Create Tables
                query_items = """
                    SELECT si.*, i.name as item_name, i.barcode, i.weight, m.name as metal_name
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id 
                    LEFT JOIN MetalTypes m ON i.metal_type_id = m.id
                    WHERE si.sale_id = %s
                """
                cursor.execute(query_items, (sale_id,))
                items = cursor.fetchall()
                
                sale['items'] = items
                return sale
        except Exception as e:
            logging.error(f"Erreur détails vente {sale_id}: {e}")
            return None

    def add_payment(self, sale_id: int, amount: float, notes: str = "") -> bool:
        """
        Ajoute un paiement ultérieur pour une vente (Dette).
        """
        conn = None
        try:
            conn = self.db.get_db_connection()
            if hasattr(conn, 'start_transaction'):
                conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. Get Sale info
            cursor.execute("SELECT id, client_id, final_total, paid_amount FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            sale = cursor.fetchone()
            
            if not sale:
                conn.rollback()
                return False

            # لاحظ استخدام final_total لتوافق قاعدة البيانات
            final_price = float(sale.get('final_total') or sale.get('final_price') or 0)
            current_paid = float(sale['paid_amount'])
            new_paid_amount = current_paid + amount

            new_status = 'Paid' if new_paid_amount >= final_price else 'Partial'

            # 2. Update Sales
            cursor.execute("""
                UPDATE Sales 
                SET paid_amount = %s, payment_status = %s 
                WHERE id = %s
            """, (new_paid_amount, new_status, sale_id))

            # 3. Add to ClientPayments
            cursor.execute("""
                INSERT INTO ClientPayments (client_id, payment_date, amount, notes)
                VALUES (%s, NOW(), %s, %s)
            """, (sale['client_id'], amount, f"Règlement Vente #{sale_id}. {notes}"))

            conn.commit()
            return True

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur ajout paiement: {e}")
            return False
        finally:
            if conn: conn.close()

    def delete_sale(self, sale_id: int) -> bool:
        """
        Annule une vente et remet les articles en stock.
        """
        conn = None
        try:
            conn = self.db.get_db_connection()
            if hasattr(conn, 'start_transaction'):
                conn.start_transaction()
            cursor = conn.cursor()

            # 1. Get items to restore
            cursor.execute("SELECT inventory_item_id FROM SaleItems WHERE sale_id = %s", (sale_id,))
            items = cursor.fetchall()

            # 2. Restore Inventory
            for (inv_id,) in items:
                cursor.execute("""
                    UPDATE Inventory 
                    SET status = 'Available', sold_at = NULL, sold_price = NULL 
                    WHERE id = %s
                """, (inv_id,))

            # 3. Delete Sale Items
            cursor.execute("DELETE FROM SaleItems WHERE sale_id = %s", (sale_id,))

            # 4. Delete Sale Header
            cursor.execute("DELETE FROM Sales WHERE id = %s", (sale_id,))

            conn.commit()
            logging.info(f"Vente #{sale_id} annulée.")
            return True

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur annulation vente {sale_id}: {e}")
            return False
        finally:
            if conn: conn.close()

    def get_sales_history(self):
        """
        جلب سجل المبيعات لعرضه في لوحة القيادة والتقارير.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # جلب البيانات مع اسم الزبون
                query = """
                    SELECT s.*, c.name as client_name 
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    ORDER BY s.sale_date DESC
                """
                cursor.execute(query)
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique ventes: {e}")
            return []