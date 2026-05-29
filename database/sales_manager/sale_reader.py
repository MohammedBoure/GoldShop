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
                    SELECT cp.id, cp.versement_operation_id,
                           vo.operation_number, vo.manual_receipt_number,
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

    @staticmethod
    def _sales_has_legacy_source_fields(cursor) -> bool:
        required_fields = {
            "source_type",
            "legacy_source_ref",
            "legacy_import_batch_id",
            "legacy_description",
        }
        try:
            cursor.execute("""
                SHOW COLUMNS FROM Sales
                WHERE Field IN (
                    'source_type',
                    'legacy_source_ref',
                    'legacy_import_batch_id',
                    'legacy_description'
                )
            """)
            rows = cursor.fetchall() or []
            fields = {
                row.get("Field") if isinstance(row, dict) else row[0]
                for row in rows
                if row
            }
            return required_fields.issubset(fields)
        except Exception:
            return False

    def get_excel_style_transactions_paginated(self, search_text="", debt_status="ALL", payment_type="ALL", start_date=None, end_date=None, limit: int = 50, offset: int = 0, source_filter="ALL") -> list:
        """Return facture and versement documents for the client debt register."""
        try:
            limit = max(1, min(int(limit), 500))
            offset = max(0, int(offset))
            source_filter = str(source_filter or "ALL").upper()
            if source_filter not in {"ALL", "NORMAL", "LEGACY_CLIENT_CREDIT"}:
                source_filter = "ALL"

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                has_sale_source_fields = self._sales_has_legacy_source_fields(cursor)
                sale_filters = []
                payment_filters = []
                sale_params = []
                payment_params = []
                sale_source_select = (
                    "COALESCE(s.source_type, 'NORMAL') AS source_type,\n"
                    "                            CASE WHEN s.source_type = 'LEGACY_CLIENT_CREDIT' THEN 1 ELSE 0 END AS is_legacy_credit,\n"
                    "                            s.legacy_source_ref AS legacy_source_ref,\n"
                    "                            s.legacy_import_batch_id AS legacy_import_batch_id,\n"
                    "                            s.legacy_description AS legacy_description,"
                    if has_sale_source_fields
                    else
                    "'NORMAL' AS source_type,\n"
                    "                            0 AS is_legacy_credit,\n"
                    "                            NULL AS legacy_source_ref,\n"
                    "                            NULL AS legacy_import_batch_id,\n"
                    "                            NULL AS legacy_description,"
                )
                payment_source_select = (
                    "COALESCE(MAX(s.source_type), 'NORMAL') AS source_type,\n"
                    "                            CASE WHEN MAX(s.source_type) = 'LEGACY_CLIENT_CREDIT' THEN 1 ELSE 0 END AS is_legacy_credit,\n"
                    "                            MAX(s.legacy_source_ref) AS legacy_source_ref,\n"
                    "                            MAX(s.legacy_import_batch_id) AS legacy_import_batch_id,\n"
                    "                            MAX(s.legacy_description) AS legacy_description,"
                    if has_sale_source_fields
                    else
                    "'NORMAL' AS source_type,\n"
                    "                            0 AS is_legacy_credit,\n"
                    "                            NULL AS legacy_source_ref,\n"
                    "                            NULL AS legacy_import_batch_id,\n"
                    "                            NULL AS legacy_description,"
                )
                legacy_facture_reste_g = (
                    "CASE WHEN s.source_type = 'LEGACY_CLIENT_CREDIT' "
                    "AND s.final_amount > 0 AND s.total_weight > 0 "
                    "THEN ROUND(GREATEST(0, s.remaining_amount) / (s.final_amount / s.total_weight), 3) "
                    "ELSE s.remaining_weight END"
                    if has_sale_source_fields
                    else "s.remaining_weight"
                )
                legacy_payment_reste_g = (
                    "MAX(CASE WHEN s.source_type = 'LEGACY_CLIENT_CREDIT' "
                    "AND s.final_amount > 0 AND s.total_weight > 0 "
                    "THEN ROUND(GREATEST(0, s.remaining_amount) / (s.final_amount / s.total_weight), 3) "
                    "ELSE s.remaining_weight END)"
                    if has_sale_source_fields
                    else "COALESCE(MAX(s.remaining_weight), 0.0)"
                )

                if search_text:
                    search_value = f"%{search_text}%"
                    sale_filters.append(
                        """(
                            c.name LIKE %s OR LPAD(s.id, 5, '0') LIKE %s
                            OR EXISTS (
                                SELECT 1
                                FROM SaleItems si_search
                                JOIN Inventory inv_search ON si_search.inventory_id = inv_search.id
                                WHERE si_search.sale_id = s.id AND inv_search.name LIKE %s
                            )
                            OR EXISTS (
                                SELECT 1
                                FROM VersementOperations vo_search
                                WHERE vo_search.sale_id = s.id
                                  AND vo_search.operation_number LIKE %s
                            )
                            {legacy_sale_search}
                        )""".format(
                            legacy_sale_search=(
                                "OR s.legacy_source_ref LIKE %s OR s.legacy_description LIKE %s"
                                if has_sale_source_fields else ""
                            )
                        )
                    )
                    payment_filters.append(
                        """(
                            c.name LIKE %s OR LPAD(cp.sale_id, 5, '0') LIKE %s
                            OR vo.operation_number LIKE %s
                            OR EXISTS (
                                SELECT 1
                                FROM SaleItems si_search
                                JOIN Inventory inv_search ON si_search.inventory_id = inv_search.id
                                WHERE si_search.sale_id = cp.sale_id AND inv_search.name LIKE %s
                            )
                            {legacy_payment_search}
                        )""".format(
                            legacy_payment_search=(
                                "OR s.legacy_source_ref LIKE %s OR s.legacy_description LIKE %s"
                                if has_sale_source_fields else ""
                            )
                        )
                    )
                    sale_params.extend([search_value] * (6 if has_sale_source_fields else 4))
                    payment_params.extend([search_value] * (6 if has_sale_source_fields else 4))

                if start_date and end_date:
                    sale_filters.append(
                        "s.sale_date >= %s AND s.sale_date < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    payment_filters.append(
                        "COALESCE(vo.created_at, cp.payment_date) >= %s "
                        "AND COALESCE(vo.created_at, cp.payment_date) < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    sale_params.extend([start_date, end_date])
                    payment_params.extend([start_date, end_date])

                sale_where = "".join(f" AND {condition}" for condition in sale_filters)
                payment_where = "".join(f" AND {condition}" for condition in payment_filters)

                query = f"""
                    SELECT * FROM (
                        -- 1. Facture documents
                        SELECT
                            LPAD(s.id, 5, '0') AS NO,
                            'SALE' AS record_type,
                            'FACTURE' AS document_type,
                            NULL AS versement_type,
                            s.id AS sale_id,
                            LPAD(s.id, 5, '0') AS facture_number,
                            NULL AS payment_id,
                            NULL AS operation_number,
                            c.id AS client_id,
                            c.name AS Nom,
                            s.sale_date AS Dates,
                            (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ')
                             FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id
                             WHERE si.sale_id = s.id) AS Objets,
                            COALESCE(
                                (SELECT SUM(i.weight)
                                 FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id
                                 WHERE si.sale_id = s.id),
                                s.total_weight,
                                0.0
                            ) AS Poids,
                            {sale_source_select}
                            s.final_amount AS Prix,
                            s.paid_amount AS Vers,
                            0.0 AS Disponible,
                            {legacy_facture_reste_g} AS Reste_g,
                            GREATEST(0, s.remaining_amount) AS Reste_DA,
                            s.payment_status AS Etat,
                            NULL AS payment_state,
                            1 AS payment_count,
                            (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ')
                             FROM ClientPayments cp
                             WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                        FROM Sales s
                        LEFT JOIN Clients c ON s.client_id = c.id
                        WHERE s.client_id IS NOT NULL
                          AND (
                              s.remaining_amount > 0
                              OR s.remaining_weight > 0
                              OR EXISTS (SELECT 1 FROM ClientPayments cp WHERE cp.sale_id = s.id)
                          )
                          {sale_where}

                        UNION ALL

                        -- 2. One row per numbered versement document
                        SELECT
                            COALESCE(
                                MAX(NULLIF(vo.operation_number, '')),
                                CONCAT('VRS-', LPAD(MAX(cp.versement_operation_id), 6, '0')),
                                CONCAT('PAY-', LPAD(MIN(cp.id), 6, '0'))
                            ) AS NO,
                            'PAYMENT' AS record_type,
                            'VERSEMENT' AS document_type,
                            CASE WHEN cp.sale_id IS NULL THEN 'LIBRE' ELSE 'FACTURE' END AS versement_type,
                            cp.sale_id AS sale_id,
                            CASE WHEN cp.sale_id IS NULL THEN NULL ELSE LPAD(cp.sale_id, 5, '0') END AS facture_number,
                            MIN(cp.id) AS payment_id,
                            COALESCE(
                                MAX(NULLIF(vo.operation_number, '')),
                                CONCAT('VRS-', LPAD(MAX(cp.versement_operation_id), 6, '0')),
                                CONCAT('PAY-', LPAD(MIN(cp.id), 6, '0'))
                            ) AS operation_number,
                            cp.client_id AS client_id,
                            c.name AS Nom,
                            COALESCE(MAX(vo.created_at), MIN(cp.payment_date)) AS Dates,
                            CASE
                                WHEN cp.sale_id IS NULL THEN 'Versement libre'
                                ELSE CONCAT(
                                    'Facture N° ', LPAD(cp.sale_id, 5, '0'), ' - ',
                                    COALESCE((
                                        SELECT GROUP_CONCAT(inv.name SEPARATOR ' + ')
                                        FROM SaleItems si JOIN Inventory inv ON si.inventory_id = inv.id
                                        WHERE si.sale_id = cp.sale_id
                                    ), 'Produit')
                                )
                            END AS Objets,
                            CASE
                                WHEN cp.sale_id IS NOT NULL THEN COALESCE((
                                    SELECT SUM(inv.weight)
                                    FROM SaleItems si JOIN Inventory inv ON si.inventory_id = inv.id
                                    WHERE si.sale_id = cp.sale_id
                                ), 0.0)
                                WHEN SUM(COALESCE(cp.purchased_weight, 0.0)) > 0
                                    THEN SUM(cp.purchased_weight)
                                WHEN SUM(COALESCE(cp.metal_rate_at_payment, 0.0)) > 0
                                    THEN SUM(ROUND(cp.amount / NULLIF(cp.metal_rate_at_payment, 0), 3))
                            ELSE 0.0
                            END AS Poids,
                            {payment_source_select}
                            0.0 AS Prix,
                            SUM(cp.amount) AS Vers,
                            CASE
                                WHEN cp.sale_id IS NULL
                                    THEN SUM(COALESCE(cp.remaining_amount, cp.amount))
                                ELSE 0.0
                            END AS Disponible,
                            CASE
                                WHEN cp.sale_id IS NOT NULL THEN COALESCE({legacy_payment_reste_g}, 0.0)
                                ELSE 0.0
                            END AS Reste_g,
                            CASE
                                WHEN cp.sale_id IS NOT NULL
                                    THEN GREATEST(0, COALESCE(MAX(s.remaining_amount), 0.0))
                                ELSE 0.0
                            END AS Reste_DA,
                            COALESCE(MAX(s.payment_status), MAX(cp.payment_state)) AS Etat,
                            MAX(cp.payment_state) AS payment_state,
                            COUNT(cp.id) AS payment_count,
                            GROUP_CONCAT(DISTINCT NULLIF(cp.notes, '') SEPARATOR ' | ') AS Observation
                        FROM ClientPayments cp
                        LEFT JOIN Clients c ON cp.client_id = c.id
                        LEFT JOIN Sales s ON cp.sale_id = s.id
                        LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                        WHERE cp.client_id IS NOT NULL
                          {payment_where}
                        GROUP BY
                            COALESCE(cp.versement_operation_id, -cp.id),
                            cp.sale_id,
                            cp.client_id,
                            c.name
                    ) AS combined_data
                    WHERE 1=1
                """

                params = sale_params + payment_params

                if debt_status == "WITH_DEBT":
                    query += " AND document_type = 'FACTURE' AND (Reste_g > 0.005 OR Reste_DA > 0.05)"
                elif debt_status == "PAID":
                    query += " AND document_type = 'FACTURE' AND (Reste_g <= 0.005 AND Reste_DA <= 0.05)"
                elif debt_status == "AVAILABLE":
                    query += " AND document_type = 'VERSEMENT' AND versement_type = 'LIBRE' AND Disponible > 0.05"
                elif debt_status == "CONSUMED":
                    query += " AND document_type = 'VERSEMENT' AND versement_type = 'LIBRE' AND Disponible <= 0.05"

                if payment_type == "INVOICE":
                    query += " AND document_type = 'FACTURE'"
                elif payment_type == "VERSEMENT":
                    query += " AND document_type = 'VERSEMENT'"
                elif payment_type == "PRODUCT":
                    query += " AND document_type = 'VERSEMENT' AND versement_type = 'FACTURE'"
                elif payment_type == "FREE":
                    query += " AND document_type = 'VERSEMENT' AND versement_type = 'LIBRE'"

                if source_filter == "LEGACY_CLIENT_CREDIT":
                    if not has_sale_source_fields:
                        return []
                    query += " AND source_type = %s"
                    params.append("LEGACY_CLIENT_CREDIT")
                elif source_filter == "NORMAL":
                    query += " AND COALESCE(source_type, 'NORMAL') = %s"
                    params.append("NORMAL")

                query += f" ORDER BY Dates DESC LIMIT {limit} OFFSET {offset}"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()

        except Exception as e:
            logger.error(f"Erreur get_excel_style_paginated: {e}")
            return []
