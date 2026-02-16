# database/managers/base_manager.py

import logging
import mysql.connector

class BaseManager:
    """
    مدير أساسي ديناميكي يحتوي على دوال التعامل مع قاعدة البيانات
    بشكل عام دون الحاجة لكتابة SQL يدوياً لكل جدول.
    """
    def __init__(self, db_instance):
        self.db = db_instance

    def dynamic_insert(self, table_name, data_dict):
        """
        إضافة صف واحد ديناميكياً.
        :param table_name: اسم الجدول
        :param data_dict: قاموس { 'column_name': value }
        :return: ID الصف الجديد أو None
        """
        if not data_dict:
            return None

        # تنظيف البيانات (حذف القيم None إذا كانت قاعدة البيانات ترفضها، أو تركها حسب التصميم)
        # هنا سنتركها كما هي ونعتمد على تعريف الجدول
        
        columns = list(data_dict.keys())
        # وضع علامات `` حول الأسماء لحمايتها (مثلاً لو كان اسم العمود 'group' أو 'order')
        columns_str = ", ".join([f"`{c}`" for c in columns])
        placeholders = ", ".join(["%s"] * len(columns))
        values = list(data_dict.values())

        query = f"INSERT INTO `{table_name}` ({columns_str}) VALUES ({placeholders})"

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, values)
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logging.error(f"❌ Dynamic Insert Error ({table_name}): {e}")
            return None

    def dynamic_bulk_insert(self, table_name, data_list, chunk_size=1000):
        """
        إضافة كميات كبيرة من البيانات دفعة واحدة (Bulk Insert).
        سريعة جداً وتتكيف مع الأعمدة الموجودة في البيانات.
        
        :param table_name: اسم الجدول
        :param data_list: قائمة من القواميس [ {'col1': 1}, {'col1': 2} ]
        :param chunk_size: عدد الصفوف في كل دفعة (للأداء)
        :return: عدد الصفوف المضافة
        """
        if not data_list:
            return 0

        # نفترض أن جميع العناصر في القائمة لها نفس المفاتيح (مثل العنصر الأول)
        # هذا ضروري لـ executemany
        first_item = data_list[0]
        columns = list(first_item.keys())
        
        columns_str = ", ".join([f"`{c}`" for c in columns])
        placeholders = ", ".join(["%s"] * len(columns))
        
        query = f"INSERT INTO `{table_name}` ({columns_str}) VALUES ({placeholders})"

        # تحويل قائمة القواميس إلى قائمة من Tuples بنفس ترتيب الأعمدة
        values_batch = []
        for item in data_list:
            row_values = [item.get(col) for col in columns]
            values_batch.append(tuple(row_values))

        total_inserted = 0
        
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # تقسيم البيانات إلى دفعات (Chunks) لتجنب امتلاء الذاكرة
                for i in range(0, len(values_batch), chunk_size):
                    chunk = values_batch[i : i + chunk_size]
                    cursor.executemany(query, chunk)
                    total_inserted += cursor.rowcount
                    
                conn.commit()
                logging.info(f"✅ Bulk Insert ({table_name}): {total_inserted} rows added.")
                return total_inserted

        except mysql.connector.Error as e:
            logging.error(f"❌ Bulk Insert Error ({table_name}): {e}")
            return 0

    def dynamic_update(self, table_name, record_id, data_dict, id_column='id'):
        """
        تحديث صف ديناميكياً.
        """
        if not data_dict: return False

        set_clauses = ", ".join([f"`{col}` = %s" for col in data_dict.keys()])
        values = list(data_dict.values())
        values.append(record_id) # للإشارة إلى ID في شرط WHERE

        query = f"UPDATE `{table_name}` SET {set_clauses} WHERE `{id_column}` = %s"

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, values)
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"❌ Dynamic Update Error ({table_name}): {e}")
            return False