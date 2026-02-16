# database/statistics_manager.py

import logging
from datetime import datetime, timedelta, date

class StatisticsManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def get_dashboard_kpis(self):
        """
        جلب مؤشرات الأداء الرئيسية (KPIs) لليوم:
        1. مبيعات اليوم (المبلغ).
        2. عدد الفواتير اليوم.
        3. عدد القطع في المخزون.
        4. وزن الذهب الإجمالي في المخزون.
        """
        kpis = {
            'sales_today': 0.0,
            'transactions_today': 0,
            'stock_count': 0,
            'gold_weight': 0.0
        }
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1 & 2. مبيعات اليوم
                query_sales = """
                    SELECT COUNT(*) as trans_count, SUM(final_amount) as total_money 
                    FROM Sales 
                    WHERE DATE(sale_date) = CURDATE()
                """
                cursor.execute(query_sales)
                res_sales = cursor.fetchone()
                if res_sales:
                    kpis['sales_today'] = float(res_sales['total_money'] or 0)
                    kpis['transactions_today'] = int(res_sales['trans_count'] or 0)

                # 3 & 4. حالة المخزون
                query_stock = """
                    SELECT COUNT(*) as item_count, SUM(weight) as total_weight 
                    FROM Inventory 
                    WHERE status = 'Available'
                """
                cursor.execute(query_stock)
                res_stock = cursor.fetchone()
                if res_stock:
                    kpis['stock_count'] = int(res_stock['item_count'] or 0)
                    kpis['gold_weight'] = float(res_stock['total_weight'] or 0)

        except Exception as e:
            logging.error(f"Error getting KPIs: {e}")
        
        return kpis

    def get_active_alerts(self):
        """
        جلب التنبيهات:
        1. Urgente: قطع كميتها 0 أو 1 (توشك على النفاد).
        2. Stock: قطع موجودة في المخزون لفترة طويلة (مثلاً أكثر من سنة).
        """
        alerts = []
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # تنبيه 1: الكمية المنخفضة (للأصناف التي لها كمية)
                query_low = """
                    SELECT i.id, i.name as Product, c.name as Family, i.quantity as Val, 'Urgente' as Type, 'Stock Faible' as Details
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    WHERE i.status = 'Available' AND i.quantity <= 1
                    LIMIT 50
                """
                cursor.execute(query_low)
                low_stock = cursor.fetchall()
                for item in low_stock:
                    item['RawValue'] = item['Val'] # للقيمة الرقمية
                    item['Details'] = f"Reste: {item['Val']} pcs"
                    alerts.append(item)

                # تنبيه 2: المخزون الراكد (أكثر من 365 يوم)
                query_old = """
                    SELECT i.id, i.name as Product, c.name as Family, DATEDIFF(NOW(), i.entry_date) as Val, 'Stock' as Type, 'Stock Dormant' as Details
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    WHERE i.status = 'Available' AND i.entry_date < DATE_SUB(NOW(), INTERVAL 1 YEAR)
                    LIMIT 50
                """
                cursor.execute(query_old)
                old_stock = cursor.fetchall()
                for item in old_stock:
                    item['RawValue'] = item['Val']
                    item['Details'] = f"Depuis {item['Val']} jours"
                    alerts.append(item)

        except Exception as e:
            logging.error(f"Error getting alerts: {e}")
        
        return alerts

    def get_sales_trend(self, days=7):
        """جلب بيانات المبيعات (الرسم البياني) لآخر X يوم"""
        data = []
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT DATE(sale_date) as date, SUM(final_amount) as daily_value
                    FROM Sales
                    WHERE sale_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
                    GROUP BY DATE(sale_date)
                    ORDER BY date ASC
                """
                cursor.execute(query, (days,))
                data = cursor.fetchall()
        except Exception as e:
            logging.error(f"Error getting sales trend: {e}")
        return data

    def get_purchases_trend(self, days=7):
        """جلب بيانات المصاريف/المشتريات (الرسم البياني)"""
        data = []
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # نفترض أن المشتريات هي حركات الموردين من نوع 'PURCHASE_GOODS'
                query = """
                    SELECT DATE(transaction_date) as date, SUM(amount_debit) as daily_cost
                    FROM SupplierTransactions
                    WHERE type = 'PURCHASE_GOODS' 
                    AND transaction_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
                    GROUP BY DATE(transaction_date)
                    ORDER BY date ASC
                """
                cursor.execute(query, (days,))
                data = cursor.fetchall()
        except Exception as e:
            logging.error(f"Error getting purchases trend: {e}")
        return data

    def get_stock_valuation_detailed(self):
        """تقرير تقييم المخزون"""
        data = []
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        c.name as Product_Name, -- نستخدم التصنيف كاسم تجميعي
                        COUNT(i.id) as total_boxes, -- عدد القطع
                        SUM(i.weight) as total_tests, -- نستخدم الوزن هنا
                        'Pièces' as Stock_Unit,
                        'Grammes' as Usage_Unit,
                        SUM(i.total_cost) as total_value_ht
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    WHERE i.status = 'Available'
                    GROUP BY c.name
                """
                cursor.execute(query)
                data = cursor.fetchall()
        except Exception as e:
            logging.error(f"Error valuation: {e}")
        return data