# database/managers/expense_category_manager.py

import logging
import mysql.connector
from .system_logger import log_methods 

@log_methods("ExpenseCategoryManager")
class ExpenseCategoryManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def add_category(self, name):
        """إضافة تصنيف مصروف جديد"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "INSERT INTO ExpenseCategories (name) VALUES (%s)"
                cursor.execute(query, (name,))
                conn.commit()
                return True, "Catégorie ajoutée."
        except mysql.connector.Error as e:
            return False, f"Erreur: {e}"

    def update_category(self, cat_id, name):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE ExpenseCategories SET name=%s WHERE id=%s"
                cursor.execute(query, (name, cat_id))
                conn.commit()
                return True, "Mise à jour réussie."
        except Exception as e:
            return False, str(e)

    def delete_category(self, cat_id):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # التحقق من الاستخدام
                cursor.execute("SELECT COUNT(*) FROM Expenses WHERE expense_category_id=%s", (cat_id,))
                if cursor.fetchone()[0] > 0:
                    return False, "Impossible: Cette catégorie est utilisée dans des dépenses."
                
                cursor.execute("DELETE FROM ExpenseCategories WHERE id=%s", (cat_id,))
                conn.commit()
                return True, "Supprimé."
        except Exception as e:
            return False, str(e)

    def get_all(self):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM ExpenseCategories ORDER BY name ASC")
                return cursor.fetchall()
        except: return []