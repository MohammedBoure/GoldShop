# database/expense_manager.py

import logging
from datetime import datetime

class ExpenseManager:
    def __init__(self, db_instance):
        self.db = db_instance

    # database/expense_manager.py

import logging

class ExpenseManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def add_expense(self, amount, category_id, description, expense_type, beneficiary=None, location_id=None, currency_id=1):
        """
        إضافة مصروف جديد.
        تم تصحيح خطأ Unread result found عبر تنظيف المؤشر بعد القراءة.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. إدراج المصروف
                query = """
                    INSERT INTO Expenses (amount, expense_category_id, description, expense_type, 
                                          beneficiary_name, location_id, currency_id, expense_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                """
                cursor.execute(query, (amount, category_id, description, expense_type, beneficiary, location_id, currency_id))
                exp_id = cursor.lastrowid
                
                # 2. جلب اسم التصنيف للسجل (هنا كان يحدث الخطأ)
                cat_name = "?"
                try:
                    cursor.execute("SELECT name FROM ExpenseCategories WHERE id=%s", (category_id,))
                    result = cursor.fetchone()
                    
                    # --- [FIX] تفريغ أي نتائج عالقة لتجنب Unread result found ---
                    cursor.fetchall() 
                    # -----------------------------------------------------------
                    
                    if result:
                        cat_name = result[0]
                except Exception as sub_e:
                    logging.warning(f"Non-critical error fetching category name: {sub_e}")

                # 3. تسجيل في سجل النظام
                log_msg = f"Ajout Dépense: {cat_name} - {amount:,.2f}"
                cursor.execute("INSERT INTO SystemLogs (module, action, details, log_date) VALUES ('Finance', 'ADD_EXPENSE', %s, NOW())", (log_msg,))
                
                conn.commit()
                return exp_id

        except Exception as e:
            logging.error(f"Erreur ajout dépense: {e}")
            return None

    def update_expense(self, expense_id, amount, category_id, description, expense_type, beneficiary=None, location_id=None, currency_id=1):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Expenses 
                    SET amount=%s, expense_category_id=%s, description=%s, expense_type=%s, 
                        beneficiary_name=%s, location_id=%s, currency_id=%s
                    WHERE id=%s
                """
                cursor.execute(query, (amount, category_id, description, expense_type, beneficiary, location_id, currency_id, expense_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur update dépense: {e}")
            return False

    def delete_expense(self, expense_id):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "DELETE FROM Expenses WHERE id=%s"
                cursor.execute(query, (expense_id,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur delete dépense: {e}")
            return False

    def get_expenses_history(self, start_date, end_date, expense_type="All", location_id=None, currency_id=None):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # عمل JOIN لجلب اسم التصنيف (category_name)
                query = """
                    SELECT e.*, 
                           ec.name as category_name,
                           l.name as location_name, 
                           c.code as currency_code
                    FROM Expenses e
                    LEFT JOIN ExpenseCategories ec ON e.expense_category_id = ec.id
                    LEFT JOIN TreasuryLocations l ON e.location_id = l.id
                    LEFT JOIN Currencies c ON e.currency_id = c.id
                    WHERE DATE(e.expense_date) >= %s 
                    AND DATE(e.expense_date) <= %s
                """
                params = [start_date, end_date]

                if expense_type != "All":
                    query += " AND e.expense_type = %s"
                    params.append(expense_type)
                if location_id:
                    query += " AND e.location_id = %s"
                    params.append(location_id)
                if currency_id:
                    query += " AND e.currency_id = %s"
                    params.append(currency_id)
                
                query += " ORDER BY e.expense_date DESC"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur get expenses: {e}")
            return []
        
    def get_unique_categories(self):
        """جلب قائمة التصنيفات الفريدة (Autocomplete)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT DISTINCT category FROM Expenses WHERE category IS NOT NULL AND category != '' ORDER BY category")
                return [row[0] for row in cursor.fetchall()]
        except Exception as e:
            logging.error(f"Erreur get categories: {e}")
            return []