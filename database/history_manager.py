# database/managers/history_manager.py
import logging
from .system_logger import log_methods 

@log_methods("HistoryManager")
class HistoryManager:
    """
    مدير سجلات التتبع (History).
    مهمته تقتصر على تسجيل حركات المنتجات وقراءة سجلاتها، ولا يتدخل في تغيير الأسعار.
    """
    def __init__(self, db_instance):
        self.db = db_instance

    def log_product_event(self, inventory_id, user_id, action_type, old_val="", new_val="", notes=""):
        """تسجيل حدث خاص بمنتج معين"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO ProductHistory (inventory_id, user_id, action_type, old_value, new_value, notes, action_date)
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                """
                cursor.execute(sql, (inventory_id, user_id, action_type, str(old_val), str(new_val), notes))
                conn.commit()
        except Exception as e:
            logging.error(f"Error logging product event: {e}")

    def get_product_history(self, inventory_id):
        """جلب سجل التتبع لقطعة معينة"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                sql = """
                    SELECT h.*, u.username 
                    FROM ProductHistory h
                    LEFT JOIN Users u ON h.user_id = u.id
                    WHERE h.inventory_id = %s
                    ORDER BY h.action_date DESC
                """
                cursor.execute(sql, (inventory_id,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error fetching history: {e}")
            return []

    def get_global_history(self, limit=500):
        """جلب السجل العام لكل الحركات"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                sql = """
                    SELECT 
                        h.action_date, 
                        h.action_type, 
                        h.old_value, 
                        h.new_value, 
                        h.notes, 
                        i.name as product_name, 
                        i.barcode, 
                        u.username
                    FROM ProductHistory h
                    LEFT JOIN Inventory i ON h.inventory_id = i.id
                    LEFT JOIN Users u ON h.user_id = u.id
                    ORDER BY h.action_date DESC
                    LIMIT %s
                """
                cursor.execute(sql, (limit,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error fetching global history: {e}")
            return []