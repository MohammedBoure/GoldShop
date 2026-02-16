# database/managers/artisan_manager.py
import logging

class ArtisanManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def add_artisan(self, name, phone, specialization, address=""):
        """إضافة حرفي جديد"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Suppliers (name, phone, address, supplier_type, specialization)
                    VALUES (%s, %s, %s, 'ARTISAN', %s)
                """
                cursor.execute(query, (name, phone, address, specialization))
                return cursor.lastrowid
        except Exception as e:
            logging.error(f"Erreur add_artisan: {e}")
            return None

    def get_all_artisans(self):
        """جلب الحرفيين مع أرصدتهم الحالية"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Suppliers WHERE supplier_type IN ('ARTISAN', 'BOTH')")
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur get_all_artisans: {e}")
            return []

    def process_repair_return(self, repair_id, artisan_id, weight_added, gold_source, labor_cost, currency_id):
        """
        تسجيل عودة القطعة من الحرفي وتحديث الميزان المالي.
        إذا كان الذهب من 'ARTISAN'، يضاف لكريديت الذهب الخاص به.
        أجرة العمل تضاف دائماً لكريديت المال الخاص به.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. تحديث بيانات التصليح (حساب الوزن النهائي تلقائياً)
                query_update = """
                    UPDATE Repairs SET 
                        weight_added = %s, gold_source = %s, 
                        weight_out = weight_in + %s,
                        labor_cost = %s, labor_currency_id = %s, 
                        status = 'Ready'
                    WHERE id = %s
                """
                cursor.execute(query_update, (weight_added, gold_source, weight_added, labor_cost, currency_id, repair_id))

                # 2. تحديث ديون الذهب (إذا كان الذهب من عند الحرفي)
                if gold_source == 'ARTISAN' and weight_added > 0:
                    cursor.execute("UPDATE Suppliers SET balance_gold_24k = balance_gold_24k + %s WHERE id = %s", 
                                   (weight_added, artisan_id))

                # 3. تحديث ديون المال (إضافة أجرة العمل)
                cursor.execute("UPDATE Suppliers SET balance_money_base = balance_money_base + %s WHERE id = %s", 
                               (labor_cost, artisan_id))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur process_repair_return: {e}")
            return False

    def pay_artisan(self, artisan_id, amount, method='MONEY'):
        """تسديد ديون الحرفي (إنقاص الدين سواء ذهب أو مال)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                if method == 'GOLD':
                    cursor.execute("UPDATE Suppliers SET balance_gold_24k = balance_gold_24k - %s WHERE id = %s", (amount, artisan_id))
                else:
                    cursor.execute("UPDATE Suppliers SET balance_money_base = balance_money_base - %s WHERE id = %s", (amount, artisan_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur pay_artisan: {e}")
            return False
        

    def get_artisan_stats(self, artisan_id):
        """جلب ملخص الأعمال: عدد التصليحات، إجمالي التكلفة"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # [تصحيح] SUM(labor_cost) بدلاً من SUM(cost_price)
                cursor.execute("""
                    SELECT 
                        COUNT(*) as total_tasks,
                        SUM(labor_cost) as total_labor_cost
                    FROM Repairs WHERE artisan_id = %s
                """, (artisan_id,))
                stats = cursor.fetchone()
                return stats
        except Exception as e:
            logging.error(f"Erreur stats artisan: {e}")
            return {'total_tasks': 0, 'total_labor_cost': 0}