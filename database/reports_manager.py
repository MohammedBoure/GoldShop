# database/managers/reports_manager.py

import logging
from datetime import datetime, timedelta

class ReportsManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def get_daily_summary(self, day_date):
        """تقرير ملخص ليوم محدد (للوحة القيادة)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # المبيعات
                cursor.execute("SELECT COUNT(*) as count, COALESCE(SUM(final_amount), 0) as total FROM Sales WHERE DATE(sale_date) = %s", (day_date,))
                sales = cursor.fetchone()

                # المصاريف
                cursor.execute("SELECT COALESCE(SUM(amount), 0) as total FROM Expenses WHERE DATE(expense_date) = %s", (day_date,))
                expenses = cursor.fetchone()

                # الدفعات المستلمة
                cursor.execute("SELECT COALESCE(SUM(amount), 0) as total FROM ClientPayments WHERE DATE(payment_date) = %s", (day_date,))
                payments = cursor.fetchone()

                return {
                    'sales_count': sales['count'],
                    'sales_total': float(sales['total']),
                    'expenses_total': float(expenses['total']),
                    'payments_total': float(payments['total']),
                    'net_cash': float(sales['total']) + float(payments['total']) - float(expenses['total'])
                }
        except Exception as e:
            logging.error(f"Error daily report: {e}")
            return {}

    def get_monthly_report(self, month: int, year: int):
        """
        تقرير شهري مفصل (HLM) يشمل التكاليف والأرباح.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. إجمالي المبيعات (Sales Revenue)
                cursor.execute("""
                    SELECT COALESCE(SUM(final_amount), 0) as total 
                    FROM Sales 
                    WHERE MONTH(sale_date) = %s AND YEAR(sale_date) = %s
                """, (month, year))
                sales_total = float(cursor.fetchone()['total'])

                # 2. تكلفة البضاعة المباعة (COGS)
                # نحسب مجموع 'total_cost' من جدول المخزون للعناصر المباعة في هذا الشهر
                cursor.execute("""
                    SELECT COALESCE(SUM(i.total_cost), 0) as cost_total
                    FROM SaleItems si
                    JOIN Sales s ON si.sale_id = s.id
                    JOIN Inventory i ON si.inventory_id = i.id
                    WHERE MONTH(s.sale_date) = %s AND YEAR(s.sale_date) = %s
                """, (month, year))
                cogs_total = float(cursor.fetchone()['cost_total'])

                # 3. إجمالي المصاريف (Expenses)
                cursor.execute("""
                    SELECT COALESCE(SUM(amount), 0) as total 
                    FROM Expenses 
                    WHERE MONTH(expense_date) = %s AND YEAR(expense_date) = %s
                """, (month, year))
                expenses_total = float(cursor.fetchone()['total'])

                # 4. تفاصيل المصاريف حسب التصنيف (للجدول)
                cursor.execute("""
                    SELECT COALESCE(ec.name, 'Autre') as category, SUM(e.amount) as amount
                    FROM Expenses e
                    LEFT JOIN ExpenseCategories ec ON e.expense_category_id = ec.id
                    WHERE MONTH(e.expense_date) = %s AND YEAR(e.expense_date) = %s
                    GROUP BY ec.name
                    ORDER BY amount DESC
                """, (month, year))
                exp_details = cursor.fetchall()
                
                # تحويل القائمة إلى قاموس {category: amount}
                expenses_by_cat = {row['category']: float(row['amount']) for row in exp_details}

                # 5. الحسابات النهائية
                gross_profit = sales_total - cogs_total      # الربح الإجمالي (مبيعات - تكلفة شراء)
                net_profit = gross_profit - expenses_total   # الربح الصافي (بعد المصاريف)

                return {
                    'sales_total': sales_total,
                    'cogs_total': cogs_total,
                    'gross_profit': gross_profit,
                    'expenses_total': expenses_total,
                    'net_profit': net_profit,
                    'expenses_by_cat': expenses_by_cat # مهم جداً للجدول
                }

        except Exception as e:
            logging.error(f"Error getting monthly report: {e}")
            # إرجاع قيم صفرية لتجنب انهيار البرنامج
            return {
                'sales_total': 0.0,
                'cogs_total': 0.0,
                'gross_profit': 0.0,
                'expenses_total': 0.0,
                'net_profit': 0.0,
                'expenses_by_cat': {}
            }

    def get_expenses_by_category(self, start_date, end_date):
        """توزيع المصاريف حسب التصنيف (للرسم البياني في Dashboard)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        COALESCE(ec.name, 'Non classé') as category, 
                        SUM(e.amount) as total
                    FROM Expenses e
                    LEFT JOIN ExpenseCategories ec ON e.expense_category_id = ec.id
                    WHERE DATE(e.expense_date) BETWEEN %s AND %s
                    GROUP BY ec.name
                    ORDER BY total DESC
                """
                cursor.execute(query, (start_date, end_date))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error generating report: {e}")
            return []

    def get_sales_trend(self, days=7):
        """اتجاه المبيعات لآخر X أيام"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                end_date = datetime.now().date()
                start_date = end_date - timedelta(days=days)
                
                query = """
                    SELECT DATE(sale_date) as day, SUM(final_amount) as total
                    FROM Sales
                    WHERE DATE(sale_date) BETWEEN %s AND %s
                    GROUP BY DATE(sale_date)
                    ORDER BY day ASC
                """
                cursor.execute(query, (start_date, end_date))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error sales trend: {e}")
            return []

    def get_top_selling_items(self, limit=5):
        """أكثر الأصناف مبيعاً"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        c.name as category_name, 
                        COUNT(*) as units_sold,
                        SUM(si.sold_price) as revenue
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id
                    JOIN Categories c ON i.category_id = c.id
                    GROUP BY c.name
                    ORDER BY revenue DESC
                    LIMIT %s
                """
                cursor.execute(query, (limit,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error top items: {e}")
            return []