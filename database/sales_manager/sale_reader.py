"""
database/sales_manager/sale_reader.py
--------------
جميع عمليات القراءة والاستعلام عن المبيعات:
  - get_all_sales
  - get_sale_details
  - get_sales_history
  - get_unpaid_items_for_client
  - get_excel_style_transactions
  - get_excel_style_transactions_paginated
"""

import logging

logger = logging.getLogger("JEWELLERY_SYS")


class SaleReader:
    def __init__(self, db):
        self.db = db

    def get_all_sales(self, start_date=None, end_date=None) -> list:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query  = "SELECT s.*, c.name as client_name FROM Sales s LEFT JOIN Clients c ON s.client_id = c.id WHERE 1=1"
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
        except Exception:
            return []

    def get_sales_history(self) -> list:
        return self.get_all_sales()

    def get_sale_details(self, sale_id: int) -> dict:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)

                cursor.execute("""
                    SELECT s.*, c.name as client_name, c.phone as client_phone
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE s.id = %s
                """, (sale_id,))
                sale = cursor.fetchone()
                if not sale:
                    return None

                cursor.execute("""
                    SELECT si.*, i.name as item_name, i.barcode, i.item_type,
                           i.weight, i.quantity,
                           c.name as category_name,
                           m.name as metal_name, m.name as metal_type_name,
                           m.purity_value as metal_purity,
                           m.invoice_display_name as metal_invoice_name,
                           sp.name as supplier_name,
                           l.name as location_name
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes m ON i.metal_type_id = m.id
                    LEFT JOIN Suppliers sp ON i.supplier_id = sp.id
                    LEFT JOIN StorageLocations l ON i.location_id = l.id
                    WHERE si.sale_id = %s
                    ORDER BY si.id ASC
                """, (sale_id,))
                sale['items'] = cursor.fetchall()

                # 🟢 التعديل هنا: جلب المعرف (id) والوزن المكتسب (purchased_weight)
                cursor.execute("""
                    SELECT cp.id, cp.versement_operation_id, vo.operation_number,
                           cp.payment_date, cp.amount, cp.notes as note,
                           cp.purchased_weight as weight
                    FROM ClientPayments cp
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE cp.sale_id = %s
                    ORDER BY cp.payment_date ASC
                """, (sale_id,))
                sale['payments_history'] = self._normalize_operation_numbers(cursor.fetchall())

                return sale
        except Exception as e:
            logger.error(f"Erreur get_sale_details: {e}")
            return None

    @staticmethod
    def _normalize_operation_numbers(rows):
        for row in rows or []:
            operation_id = row.get('versement_operation_id')
            if operation_id and not row.get('operation_number'):
                row['operation_number'] = f"VRS-{int(operation_id):06d}"
        return rows

    def get_unpaid_items_for_client(self, client_id: int) -> list:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT
                        s.id as sale_id,
                        s.final_amount as total_price,
                        s.paid_amount,
                        (s.final_amount - s.paid_amount) as remaining_debt,
                        s.sale_date,
                        GROUP_CONCAT(i.name SEPARATOR ' + ') as name,
                        GROUP_CONCAT(i.id   SEPARATOR ',')   as inventory_ids
                    FROM Sales s
                    LEFT JOIN SaleItems si ON s.id = si.sale_id
                    LEFT JOIN Inventory i  ON si.inventory_id = i.id
                    WHERE s.client_id = %s
                      AND s.payment_status IN ('Unpaid', 'Partial')
                    GROUP BY s.id
                    ORDER BY s.sale_date ASC
                """, (client_id,))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error getting unpaid sales: {e}")
            return []

    def get_excel_style_transactions(self, search_text="") -> list:
        """جلب العمليات بشكل مسطح (مثل Excel) — آخر 500 عملية."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT
                        s.id        AS NO,
                        c.id        AS client_id,
                        c.name      AS Nom,
                        s.sale_date AS Dates,
                        (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ')
                         FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id
                         WHERE si.sale_id = s.id)               AS Objets,
                        -- Calculate weight dynamically
                        COALESCE(
                            (SELECT SUM(i.weight) 
                             FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                             WHERE si.sale_id = s.id), 
                            s.total_weight, 
                            0.0
                        ) AS Poids,
                        s.final_amount  AS Prix,
                        s.paid_amount   AS Vers,
                        s.remaining_weight AS Reste_g,
                        (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ')
                         FROM ClientPayments cp
                         WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                """
                params = []
                if search_text:
                    query += " WHERE c.name LIKE %s OR s.id LIKE %s"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])
                query += " ORDER BY s.sale_date DESC LIMIT 500"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Erreur get_excel_style_transactions: {e}")
            return []

    def get_excel_style_transactions_paginated(self, search_text="", debt_status="ALL", payment_type="ALL", start_date=None, end_date=None, limit: int = 50, offset: int = 0) -> list:
        """Fetch transactions paginated with weight and debt details, including date filters."""
        try:
            limit = max(1, min(int(limit), 500))
            offset = max(0, int(offset))

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)

                sale_filters = []
                payment_filters = []
                sale_params = []
                payment_params = []

                if search_text:
                    search_value = f"%{search_text}%"
                    sale_filters.append("(c.name LIKE %s OR s.id LIKE %s)")
                    payment_filters.append(
                        "(c.name LIKE %s OR cp.id LIKE %s OR vo.operation_number LIKE %s)"
                    )
                    sale_params.extend([search_value, search_value])
                    payment_params.extend([search_value, search_value, search_value])

                if start_date and end_date:
                    sale_filters.append(
                        "s.sale_date >= %s AND s.sale_date < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    payment_filters.append(
                        "cp.payment_date >= %s AND cp.payment_date < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    sale_params.extend([start_date, end_date])
                    payment_params.extend([start_date, end_date])

                sale_where = "".join(f" AND {condition}" for condition in sale_filters)
                payment_where = "".join(f" AND {condition}" for condition in payment_filters)
                
                query = f"""
                    SELECT * FROM (
                        -- 1. Original invoices
                        SELECT 
                            s.id        AS NO,
                            'SALE'      AS record_type,
                            s.id        AS sale_id,
                            NULL        AS payment_id,
                            c.id        AS client_id,
                            c.name      AS Nom,
                            s.sale_date AS Dates,
                            (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ') 
                             FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                             WHERE si.sale_id = s.id)               AS Objets,
                            
                            COALESCE(
                                (SELECT SUM(i.weight) 
                                 FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                                 WHERE si.sale_id = s.id), 
                                s.total_weight, 
                                0.0
                            ) AS Poids,
                            s.final_amount  AS Prix,
                            
                            COALESCE(
                                (SELECT SUM(amount) FROM ClientPayments cp2 
                                 WHERE cp2.sale_id = s.id 
                                 AND ABS(TIMESTAMPDIFF(SECOND, cp2.payment_date, s.sale_date)) <= 5), 
                                s.paid_amount
                            ) AS Vers,
                            
                            s.remaining_weight AS Reste_g,
                            GREATEST(0, s.remaining_amount) AS Reste_DA,
                            s.payment_status AS Etat,
                            (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ') 
                             FROM ClientPayments cp 
                             WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                        FROM Sales s
                        LEFT JOIN Clients c ON s.client_id = c.id
                        WHERE s.client_id IS NOT NULL
                          AND (s.remaining_amount > 0 OR s.remaining_weight > 0 OR EXISTS (SELECT 1 FROM ClientPayments cp WHERE cp.sale_id = s.id))
                          {sale_where}
                          
                        UNION ALL
                        
                        -- 2. Versement documents, including the payment made with a sale
                        SELECT 
                            COALESCE(
                                NULLIF(vo.operation_number, ''),
                                CONCAT('VRS-', LPAD(cp.versement_operation_id, 6, '0')),
                                CONCAT('PAY-', LPAD(cp.id, 6, '0'))
                            )           AS NO,
                            'PAYMENT'   AS record_type,
                            cp.sale_id  AS sale_id,
                            cp.id       AS payment_id,
                            c.id        AS client_id,
                            c.name      AS Nom,
                            cp.payment_date AS Dates,
                            
                            CASE 
                                WHEN cp.payment_type = 'VERSEMENT_LIBRE' THEN 'Versement (Libre)'
                                WHEN cp.sale_id IS NOT NULL THEN (
                                    SELECT CONCAT(
                                        'Versement - Facture N° ',
                                        LPAD(cp.sale_id, 5, '0'),
                                        ' : ',
                                        GROUP_CONCAT(inv.name SEPARATOR ' + ')
                                    )
                                    FROM SaleItems si JOIN Inventory inv ON si.inventory_id = inv.id
                                    WHERE si.sale_id = cp.sale_id
                                )
                                WHEN i.name IS NOT NULL THEN CONCAT('Versement : ', i.name)
                                ELSE 'Versement : Produits'
                            END AS Objets,
                            
                            CASE 
                                WHEN cp.sale_id IS NOT NULL THEN COALESCE((
                                    SELECT SUM(inv.weight)
                                    FROM SaleItems si
                                    JOIN Inventory inv ON si.inventory_id = inv.id
                                    WHERE si.sale_id = cp.sale_id
                                ), 0.0)
                                WHEN COALESCE(cp.purchased_weight, 0.0) > 0 THEN cp.purchased_weight
                                WHEN COALESCE(i.weight, 0.0) > 0 THEN i.weight 
                                WHEN COALESCE(cp.metal_rate_at_payment, 0.0) > 0 THEN ROUND(cp.amount / cp.metal_rate_at_payment, 3)
                                ELSE 0.0
                            END AS Poids, 
                            
                            0.0         AS Prix,
                            cp.amount   AS Vers,
                            
                            CASE 
                                WHEN cp.sale_id IS NOT NULL THEN COALESCE(s.remaining_weight, 0.0)
                                ELSE 0.0
                            END AS Reste_g,
                            CASE
                                WHEN cp.sale_id IS NOT NULL THEN GREATEST(0, COALESCE(s.remaining_amount, 0.0))
                                ELSE 0.0
                            END AS Reste_DA,
                            COALESCE(s.payment_status, cp.payment_state) AS Etat,
                            
                            cp.notes    AS Observation
                        FROM ClientPayments cp
                        LEFT JOIN Clients c ON cp.client_id = c.id
                        LEFT JOIN Inventory i ON cp.inventory_id = i.id
                        LEFT JOIN Sales s ON cp.sale_id = s.id
                        LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                        WHERE cp.client_id IS NOT NULL 
                          {payment_where}
                    ) AS combined_data
                    WHERE 1=1
                """
                
                params = sale_params + payment_params
                    
                if debt_status == "WITH_DEBT":
                    query += " AND (Reste_g > 0.005 OR Reste_DA > 0.05)"
                elif debt_status == "PAID":
                    query += " AND (Reste_g <= 0.005 AND Reste_DA <= 0.05)"
                    
                if payment_type == "PRODUCT":
                    query += " AND Objets NOT LIKE 'Versement (Libre)%'"
                elif payment_type == "FREE":
                    query += " AND Objets LIKE 'Versement (Libre)%'"
                    
                query += f" ORDER BY Dates DESC LIMIT {limit} OFFSET {offset}"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
                
        except Exception as e:
            logger.error(f"Erreur get_excel_style_paginated: {e}")
            return []
