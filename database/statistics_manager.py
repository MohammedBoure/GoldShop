# database/statistics_manager.py

import logging
from datetime import datetime, timedelta, date
from .system_logger import log_methods 

@log_methods("StatisticsManager")
class StatisticsManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def get_dashboard_metrics(self):
        metrics = {
            'gold_inventory_by_karat': [],    
            'silver_inventory_by_karat': [],  
            'coffre_gold_by_location': [],
            'coffre_silver_by_location': [], 
            'total_cash_dzd': 0.0,
            'client_debts': 0.0,
            'supplier_debts': 0.0,
            'supplier_debts_gold': 0.0,      
            'supplier_debts_silver': 0.0     
        }
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)

                # 1. ذهب الواجهة (تجاهل الفضة حتى لو تم تصنيفها كذهب بالخطأ في قاعدة البيانات)
                query_gold = """
                    SELECT COALESCE(mt.name, 'Or Inconnu') as name, 
                           SUM(CASE WHEN i.item_type = 'WEIGHT' THEN i.remaining_weight ELSE (i.weight * i.remaining_quantity) END) as weight
                    FROM Inventory i
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    WHERE i.status IN ('Available', 'Partially_Sold') 
                      AND (i.remaining_weight > 0 OR i.remaining_quantity > 0)
                      AND (mt.metal_category = 'GOLD' OR mt.metal_category IS NULL)
                      AND LOWER(COALESCE(mt.name, '')) NOT LIKE '%argent%'
                    GROUP BY mt.name
                """
                cursor.execute(query_gold)
                metrics['gold_inventory_by_karat'] = cursor.fetchall()

                # 2. فضة الواجهة (جلب الفضة بناءً على الفئة أو الاسم كإجراء وقائي)
                query_silver = """
                    SELECT COALESCE(mt.name, 'Argent Inconnu') as name, 
                           SUM(CASE WHEN i.item_type = 'WEIGHT' THEN i.remaining_weight ELSE (i.weight * i.remaining_quantity) END) as weight
                    FROM Inventory i
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    WHERE i.status IN ('Available', 'Partially_Sold') 
                      AND (i.remaining_weight > 0 OR i.remaining_quantity > 0)
                      AND (mt.metal_category = 'SILVER' OR LOWER(COALESCE(mt.name, '')) LIKE '%argent%')
                    GROUP BY mt.name
                """
                cursor.execute(query_silver)
                metrics['silver_inventory_by_karat'] = cursor.fetchall()

                # 3. ذهب الخزنة والمصادر
                query_oc = """
                    SELECT CONCAT(loc.name, ' (OR)') as name, SUM(t.amount) as weight
                    FROM MoneyTransactions t
                    JOIN Currencies c ON t.currency_id = c.id
                    JOIN TreasuryLocations loc ON t.location_id = loc.id
                    WHERE c.code IN ('OC', 'OR', 'Or')
                    GROUP BY loc.name HAVING SUM(t.amount) != 0
                """
                cursor.execute(query_oc)
                metrics['coffre_gold_by_location'] = cursor.fetchall()

                # 4. فضة الخزنة والمصادر
                query_arg = """
                    SELECT CONCAT(loc.name, ' (ARG)') as name, SUM(t.amount) as weight
                    FROM MoneyTransactions t
                    JOIN Currencies c ON t.currency_id = c.id
                    JOIN TreasuryLocations loc ON t.location_id = loc.id
                    WHERE c.code IN ('ARG', 'Argent')
                    GROUP BY loc.name HAVING SUM(t.amount) != 0
                """
                cursor.execute(query_arg)
                metrics['coffre_silver_by_location'] = cursor.fetchall()

                # 5. السيولة النقدية DZD
                query_cash = """
                    SELECT SUM(t.amount) as balance
                    FROM MoneyTransactions t
                    JOIN Currencies c ON t.currency_id = c.id
                    WHERE c.code IN ('DZD', 'DA')
                """
                cursor.execute(query_cash)
                cash_res = cursor.fetchone()
                metrics['total_cash_dzd'] = float(cash_res['balance'] or 0) if cash_res else 0.0

                # 6. ديون الزبائن
                query_client_debts = """
                    SELECT 
                        COALESCE((SELECT SUM(remaining_amount) FROM Sales WHERE payment_status != 'Paid'), 0) +
                        COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_type='CLIENT' AND currency_id=1), 0) +
                        COALESCE((SELECT SUM(amount) * -1 FROM ClientWalletTransactions WHERE currency_id=1 AND amount < 0), 0)
                    AS debts
                """
                cursor.execute(query_client_debts)
                res_c_debts = cursor.fetchone()
                metrics['client_debts'] = float(res_c_debts['debts'] or 0) if res_c_debts else 0.0

                # 7. ديون الموردين (DZD, GOLD, SILVER) - تم تصحيح أسماء الأعمدة لتطابق قاعدة البيانات!
                query_supp_money = """
                    SELECT SUM(bal) as total_debt FROM (
                        SELECT 
                            (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=s.id AND partner_type='SUPPLIER' AND currency_id = 1), 0) +
                             COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND type='PURCHASE' AND currency_id=1), 0) -
                             COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND type='PAYMENT' AND currency_id=1), 0)) as bal
                        FROM Suppliers s
                    ) as sub WHERE bal > 0
                """
                cursor.execute(query_supp_money)
                metrics['supplier_debts'] = float(cursor.fetchone()['total_debt'] or 0)

                query_supp_gold = """
                    SELECT SUM(bal) as total_debt FROM (
                        SELECT 
                            (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=s.id AND partner_type='SUPPLIER' AND metal_type_id IN (SELECT id FROM MetalTypes WHERE metal_category='GOLD' AND LOWER(name) NOT LIKE '%argent%')), 0) +
                             COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND type='PURCHASE' AND metal_type_id IN (SELECT id FROM MetalTypes WHERE metal_category='GOLD' AND LOWER(name) NOT LIKE '%argent%')), 0) -
                             COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND type='PAYMENT' AND metal_type_id IN (SELECT id FROM MetalTypes WHERE metal_category='GOLD' AND LOWER(name) NOT LIKE '%argent%')), 0)) as bal
                        FROM Suppliers s
                    ) as sub WHERE bal > 0
                """
                cursor.execute(query_supp_gold)
                metrics['supplier_debts_gold'] = float(cursor.fetchone()['total_debt'] or 0)

                query_supp_silver = """
                    SELECT SUM(bal) as total_debt FROM (
                        SELECT 
                            (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=s.id AND partner_type='SUPPLIER' AND metal_type_id IN (SELECT id FROM MetalTypes WHERE metal_category='SILVER' OR LOWER(name) LIKE '%argent%')), 0) +
                             COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND type='PURCHASE' AND metal_type_id IN (SELECT id FROM MetalTypes WHERE metal_category='SILVER' OR LOWER(name) LIKE '%argent%')), 0) -
                             COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND type='PAYMENT' AND metal_type_id IN (SELECT id FROM MetalTypes WHERE metal_category='SILVER' OR LOWER(name) LIKE '%argent%')), 0)) as bal
                        FROM Suppliers s
                    ) as sub WHERE bal > 0
                """
                cursor.execute(query_supp_silver)
                metrics['supplier_debts_silver'] = float(cursor.fetchone()['total_debt'] or 0)

        except Exception as e:
            import logging
            logging.error(f"Dashboard Metrics Error: {e}", exc_info=True)
            
        return metrics
    
    def get_sales_trend(self, days=30):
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

    def get_purchases_trend(self, days=30):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT DATE(transaction_date) as date, SUM(amount) as daily_cost
                    FROM SupplierTransactions
                    WHERE type = 'PURCHASE' AND transaction_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
                    GROUP BY DATE(transaction_date)
                    ORDER BY DATE(transaction_date) ASC
                """
                cursor.execute(query, (days,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error getting purchases trend: {e}")
            return []

    def get_active_alerts(self):
        alerts = []
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query_low = "SELECT i.id, i.name as Product, c.name as Family, i.quantity as Val, 'Urgente' as Type, 'Stock Épuisé' as Details FROM Inventory i LEFT JOIN Categories c ON i.category_id = c.id WHERE i.status = 'Available' AND i.quantity <= 0 LIMIT 20"
                cursor.execute(query_low)
                alerts.extend(cursor.fetchall())

                query_old = "SELECT i.id, i.name as Product, c.name as Family, DATEDIFF(NOW(), i.entry_date) as Val, 'Stock' as Type, 'Invendu' as Details FROM Inventory i LEFT JOIN Categories c ON i.category_id = c.id WHERE i.status = 'Available' AND i.entry_date < DATE_SUB(NOW(), INTERVAL 6 MONTH) LIMIT 20"
                cursor.execute(query_old)
                for item in cursor.fetchall():
                    item['Details'] = f"Depuis {item['Val']} jours"
                    item['Val'] = "Dormant"
                    alerts.append(item)
        except Exception as e: pass
        return alerts