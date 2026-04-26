# database/managers/expense_manager.py

import logging
from .system_logger import log_methods 

@log_methods("ExpenseManager")
class ExpenseManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def add_expense(self, amount, category_id, description, expense_type, beneficiary=None, location_id=None, currency_id=1):
        """
        إضافة مصروف جديد وتجميد سعر الصرف/المعدن في نفس اللحظة 
        لضمان بقاء التقارير دقيقة للأبد.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # جلب السعر الحالي وتجميده قبل الإدخال
                cursor.execute("SELECT exchange_rate FROM Currencies WHERE id=%s", (currency_id,))
                res = cursor.fetchone()
                cursor.fetchall()
                
                rate = float(res[0]) if res else 1.0

                query = """
                    INSERT INTO Expenses (amount, expense_category_id, description, expense_type, 
                                          beneficiary_name, location_id, currency_id, exchange_rate_at_time, expense_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """
                cursor.execute(query, (amount, category_id, description, expense_type, beneficiary, location_id, currency_id, rate))
                exp_id = cursor.lastrowid
                
                cat_name = "?"
                try:
                    cursor.execute("SELECT name FROM ExpenseCategories WHERE id=%s", (category_id,))
                    result = cursor.fetchone()
                    cursor.fetchall() 
                    if result:
                        cat_name = result[0]
                except Exception:
                    pass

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
                
                cursor.execute("SELECT exchange_rate FROM Currencies WHERE id=%s", (currency_id,))
                res = cursor.fetchone()
                cursor.fetchall()
                rate = float(res[0]) if res else 1.0
                
                query = """
                    UPDATE Expenses 
                    SET amount=%s, expense_category_id=%s, description=%s, expense_type=%s, 
                        beneficiary_name=%s, location_id=%s, currency_id=%s, exchange_rate_at_time=%s
                    WHERE id=%s
                """
                cursor.execute(query, (amount, category_id, description, expense_type, beneficiary, location_id, currency_id, rate, expense_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur update dépense: {e}")
            return False

    def delete_expense(self, expense_id):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute("DELETE FROM MoneyTransactions WHERE related_expense_id=%s", (expense_id,))
                
                cursor.execute("DELETE FROM Expenses WHERE id=%s", (expense_id,))
                
                conn.commit()
                return True
        except Exception as e:
            import logging
            logging.error(f"Erreur delete dépense: {e}")
            return False

    def get_expenses_history(self, start_date, end_date, expense_type="All", location_id=None, currency_id=None, limit=None, offset=0):
        """
        🟢 تم التحديث لدعم الـ Lazy Loading عبر limit و offset
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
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
                
                # 🟢 دعم جلب البيانات على دفعات
                if limit is not None:
                    query += " LIMIT %s OFFSET %s"
                    params.extend([limit, offset])
                    
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur get expenses: {e}")
            return []
        
    def get_unique_categories(self):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT DISTINCT ec.name 
                    FROM Expenses e
                    JOIN ExpenseCategories ec ON e.expense_category_id = ec.id
                """)
                return [row[0] for row in cursor.fetchall()]
        except Exception as e:
            logging.error(f"Erreur get categories: {e}")
            return []