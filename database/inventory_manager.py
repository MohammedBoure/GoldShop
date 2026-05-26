# database/managers/inventory_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal
from .system_logger import log_methods 

@log_methods("InventoryManager")
class InventoryManager:
    """
    Gère les opérations pour la table Inventory.
    C'est le cœur du système : Ajout de pièces, modification, changement d'état (Vendu, Partiellement Vendu, Réservé...),
    et recherche par code-barres. Prend en charge les articles au POIDS (Or) et à la PIÈCE (Montres, Diamants).
    """

    def __init__(self, db_instance):
        self.db = db_instance

    @staticmethod
    def _real_stock_condition(alias: str = "i") -> str:
        return f"""(
            ({alias}.item_type = 'WEIGHT' AND COALESCE({alias}.remaining_weight, 0) > 0)
            OR
            ({alias}.item_type = 'PIECE' AND COALESCE({alias}.remaining_quantity, 0) > 0)
        )"""

    def _insert_item_in_transaction(
        self,
        cursor,
        name: str,
        metal_type_id: int = None,
        weight: float = None,
        quantity: int = 1,
        category_id: int = None,
        barcode: str = None,
        metal_cost_per_gram: float = 0.0,
        labor_cost_per_gram: float = 0.0,
        profit_margin: float = 0.0,
        margin_type: str = 'FIXED',
        total_cost: float = 0.0,
        selling_price: float = 0.0,
        item_type: str = 'WEIGHT',
        location_id: int = None,
        supplier_id: int = None,
        image_url: str = None,
    ) -> int:
        if item_type == 'WEIGHT':
            w = weight if weight else 0.0
            calculated_total_cost = (metal_cost_per_gram + labor_cost_per_gram) * w
            if margin_type == 'PERCENTAGE':
                profit_per_gram = (metal_cost_per_gram + labor_cost_per_gram) * (profit_margin / 100.0)
            else:
                profit_per_gram = profit_margin
            calculated_selling_price = calculated_total_cost + (profit_per_gram * w)
        else:
            calculated_total_cost = total_cost
            calculated_selling_price = selling_price

        cursor.execute(
            """
                INSERT INTO Inventory
                (barcode, name, category_id, metal_type_id, item_type, weight, remaining_weight, quantity, remaining_quantity,
                 metal_cost_per_gram, labor_cost_per_gram, total_cost, initial_cost, profit_margin, margin_type, selling_price,
                 location_id, supplier_id, image_url, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Available')
            """,
            (
                barcode, name, category_id, metal_type_id, item_type, weight, weight, quantity, quantity,
                metal_cost_per_gram, labor_cost_per_gram, calculated_total_cost, calculated_total_cost,
                profit_margin, margin_type, calculated_selling_price, location_id, supplier_id, image_url,
            ),
        )
        return int(cursor.lastrowid)

    def add_item(self, name: str, metal_type_id: int = None, weight: float = None,
                 quantity: int = 1, category_id: int = None, barcode: str = None,
                 metal_cost_per_gram: float = 0.0, labor_cost_per_gram: float = 0.0, 
                 profit_margin: float = 0.0, margin_type: str = 'FIXED', total_cost: float = 0.0, selling_price: float = 0.0,
                 item_type: str = 'WEIGHT',
                 location_id: int = None, supplier_id: int = None, image_url: str = None) -> Optional[int]:
        """
        Ajoute une nouvelle pièce au stock avec calcul automatique et enregistrement du coût initial.
        """
        if item_type == 'WEIGHT':
            w = weight if weight else 0.0
            calculated_total_cost = (metal_cost_per_gram + labor_cost_per_gram) * w
            
            # 🟢 حساب الفائدة بناءً على نوعها (ثابت أو نسبة مئوية)
            if margin_type == 'PERCENTAGE':
                profit_per_gram = (metal_cost_per_gram + labor_cost_per_gram) * (profit_margin / 100.0)
            else:
                profit_per_gram = profit_margin
                
            calculated_selling_price = calculated_total_cost + (profit_per_gram * w)
        else:
            calculated_total_cost = total_cost
            calculated_selling_price = selling_price

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Inventory 
                    (barcode, name, category_id, metal_type_id, item_type, weight, remaining_weight, quantity, remaining_quantity,
                     metal_cost_per_gram, labor_cost_per_gram, total_cost, initial_cost, profit_margin, margin_type, selling_price, 
                     location_id, supplier_id, image_url, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Available')
                """
                params = (barcode, name, category_id, metal_type_id, item_type, weight, weight, quantity, quantity,
                          metal_cost_per_gram, labor_cost_per_gram, calculated_total_cost, calculated_total_cost, 
                          profit_margin, margin_type, calculated_selling_price, location_id, supplier_id, image_url)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Article '{name}' ajouté au stock avec succès (ID: {new_id}, Type: {item_type}, Qté: {quantity}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de l'ajout de l'article '{name}': {e}")
            return None

    def update_item(self, item_id: int, name: str, metal_type_id: int = None, weight: float = None,
                    quantity: int = 1, category_id: int = None, barcode: str = None,
                    metal_cost_per_gram: float = 0.0, labor_cost_per_gram: float = 0.0, 
                    profit_margin: float = 0.0, margin_type: str = 'FIXED', total_cost: float = 0.0, selling_price: float = 0.0,
                    item_type: str = 'WEIGHT',
                    location_id: int = None, supplier_id: int = None, image_url: str = None) -> bool:
        """
        Met à jour les informations d'une pièce avec recalcul automatique.
        """
        if item_type == 'WEIGHT':
            w = weight if weight else 0.0
            calculated_total_cost = (metal_cost_per_gram + labor_cost_per_gram) * w
            
            # 🟢 حساب الفائدة بناءً على نوعها
            if margin_type == 'PERCENTAGE':
                profit_per_gram = (metal_cost_per_gram + labor_cost_per_gram) * (profit_margin / 100.0)
            else:
                profit_per_gram = profit_margin
                
            calculated_selling_price = calculated_total_cost + (profit_per_gram * w)
        else:
            calculated_total_cost = total_cost
            calculated_selling_price = selling_price

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Inventory 
                    SET barcode = %s, name = %s, category_id = %s, metal_type_id = %s, item_type = %s,
                        weight = %s, quantity = %s, 
                        metal_cost_per_gram = %s, labor_cost_per_gram = %s, total_cost = %s, 
                        profit_margin = %s, margin_type = %s, selling_price = %s,
                        location_id = %s, supplier_id = %s, image_url = %s,
                        remaining_weight = IF(status = 'Available', %s, remaining_weight),
                        remaining_quantity = IF(status = 'Available', %s, remaining_quantity)
                    WHERE id = %s
                """
                params = (barcode, name, category_id, metal_type_id, item_type, weight, quantity,
                          metal_cost_per_gram, labor_cost_per_gram, calculated_total_cost, 
                          profit_margin, margin_type, calculated_selling_price,
                          location_id, supplier_id, image_url, 
                          weight, quantity, item_id)
                
                cursor.execute(query, params)
                conn.commit()
                
                logging.info(f"Article {item_id} mis à jour avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la mise à jour de l'article {item_id}: {e}")
            return False

    def update_item_status(self, item_id: int, new_status: str) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE Inventory SET status = %s WHERE id = %s", (new_status, item_id))
                conn.commit()
                return True
        except mysql.connector.Error as e:
            logging.error(f"Erreur update status {item_id}: {e}")
            return False

    def update_remaining_stock(self, item_id: int, sold_weight: float = 0.0, sold_qty: int = 0) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT item_type, remaining_weight, remaining_quantity FROM Inventory WHERE id = %s", (item_id,))
                res = cursor.fetchone()
                if not res: return False

                item_type, rem_w, rem_q = res
                new_status = 'Partially_Sold'
                
                if item_type == 'WEIGHT':
                    new_rem_w = float(rem_w or 0.0) - sold_weight
                    if new_rem_w <= 0:
                        new_rem_w = 0
                        new_status = 'Sold'
                    cursor.execute("UPDATE Inventory SET remaining_weight = %s, status = %s WHERE id = %s", 
                                 (new_rem_w, new_status, item_id))
                else:
                    new_rem_q = int(rem_q or 0) - sold_qty
                    if new_rem_q <= 0:
                        new_rem_q = 0
                        new_status = 'Sold'
                    cursor.execute("UPDATE Inventory SET remaining_quantity = %s, status = %s WHERE id = %s", 
                                 (new_rem_q, new_status, item_id))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error updating remaining stock for item {item_id}: {e}")
            return False

    def delete_item(self, item_id: int) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT COUNT(*) FROM SupplierOperationLines WHERE inventory_id = %s",
                    (item_id,),
                )
                linked = cursor.fetchone()
                if linked and int(linked[0] or 0) > 0:
                    logging.warning(
                        "Rejected deletion of inventory item %s linked to a supplier receipt.",
                        item_id,
                    )
                    return False
                cursor.execute("DELETE FROM Inventory WHERE id = %s", (item_id,))
                conn.commit()
                logging.info(f"Article {item_id} supprimé.")
                return True
        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la suppression de l'article {item_id}: {e}")
            return False

    def get_item_by_id(self, item_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        i.*, 
                        c.name as category_name, 
                        mt.name as metal_type_name,
                        s.name as supplier_name,
                        l.name as location_name,
                        cl.name as reserved_client_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id
                    LEFT JOIN StorageLocations l ON i.location_id = l.id
                    LEFT JOIN Clients cl ON i.reserved_for_client_id = cl.id
                    WHERE i.id = %s
                """
                cursor.execute(query, (item_id,))
                return cursor.fetchone()
        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la récupération de l'article {item_id}: {e}")
            return None

    def get_item_by_barcode(self, barcode: str) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT i.*, 
                           c.name as category_name, 
                           mt.name as metal_type_name,
                           mt.purity_value as metal_purity,
                           cl.name as reserved_client_name,
                           s.name as supplier_name  -- 🟢 تمت الإضافة
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Clients cl ON i.reserved_for_client_id = cl.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id -- 🟢 تمت الإضافة
                    WHERE i.barcode = %s
                """
                cursor.execute(query, (barcode,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la recherche par code-barres {barcode}: {e}")
            return None

    def get_inventory_items(self, status: str = "Available", category_id: int = None, search_text: str = None) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT 
                        i.*, 
                        c.name as category_name, 
                        mt.name as metal_type_name,
                        mt.purity_value as metal_purity,
                        s.name as supplier_name,
                        cl.name as reserved_client_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id
                    LEFT JOIN Clients cl ON i.reserved_for_client_id = cl.id
                    WHERE 1=1
                """
                params = []

                if status == "Available":
                    query += " AND i.status IN ('Available', 'Partially_Sold')"
                    query += f" AND {self._real_stock_condition('i')}"
                elif status:
                    query += " AND i.status = %s"
                    params.append(status)

                if category_id:
                    query += " AND i.category_id = %s"
                    params.append(category_id)

                if search_text:
                    query += " AND (i.barcode LIKE %s OR i.name LIKE %s)"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])
                
                query += " ORDER BY i.id DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except mysql.connector.Error as e:
            logging.error(f"Erreur listage stock: {e}")
            return []
        
    def get_inventory_paginated(self, limit: int, offset: int, search_text: str = None, 
                                show_zero_stock: bool = False, category_id: int = None,
                                metal_type_id: int = None, location_id: int = None,
                                sort_col: int = 0, sort_dir: str = 'DESC',
                                status_filter: str = 'ALL',
                                min_weight: float = None, max_weight: float = None,
                                include_totals: bool = True) -> Tuple[List[Dict], int, float]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                base_query = """
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id
                    LEFT JOIN StorageLocations l ON i.location_id = l.id
                    LEFT JOIN Clients cl ON i.reserved_for_client_id = cl.id
                    WHERE 1=1
                """
                params = []
                status_value = (status_filter or 'ALL').strip()
                normalized_status = status_value.upper()

                if not show_zero_stock:
                    base_query += f" AND {self._real_stock_condition('i')}"

                if normalized_status == 'SELLABLE':
                    base_query += " AND i.status IN ('Available', 'Partially_Sold')"
                elif normalized_status == 'IN_STOCK':
                    base_query += " AND i.status IN ('Available', 'Partially_Sold', 'Reserved')"
                elif normalized_status != 'ALL':
                    base_query += " AND i.status = %s"
                    params.append(status_value)
                elif not show_zero_stock:
                    base_query += " AND i.status IN ('Available', 'Partially_Sold', 'Reserved')"

                if category_id:
                    base_query += " AND i.category_id = %s"
                    params.append(category_id)

                if metal_type_id:
                    base_query += " AND i.metal_type_id = %s"
                    params.append(metal_type_id)

                if location_id:
                    base_query += " AND i.location_id = %s"
                    params.append(location_id)

                if search_text:
                    base_query += " AND (i.barcode LIKE %s OR i.name LIKE %s OR cl.name LIKE %s)"
                    params.extend([f"%{search_text}%", f"%{search_text}%", f"%{search_text}%"])

                # --- إضافة فلتر الوزن ---
                if min_weight is not None:
                    base_query += " AND i.item_type = 'WEIGHT' AND COALESCE(i.remaining_weight, i.weight) >= %s"
                    params.append(min_weight)
                if max_weight is not None:
                    base_query += " AND i.item_type = 'WEIGHT' AND COALESCE(i.remaining_weight, i.weight) <= %s"
                    params.append(max_weight)
                # ------------------------

                sort_mapping = {
                    0: "i.id", 1: "i.barcode", 2: "i.name", 3: "c.name",
                    4: "mt.name", 5: "i.weight", 6: "i.remaining_weight",
                    7: "i.labor_cost_per_gram", 8: "i.margin_type", 9: "i.profit_margin",
                    10: "i.selling_price", 11: "cl.name", 12: "i.status"
                }
                order_by_clause = sort_mapping.get(sort_col, "i.id")
                direction = "ASC" if sort_dir.upper() == "ASC" else "DESC"

                total_count = 0
                total_weight = 0.0
                if include_totals:
                    count_query = """
                        SELECT
                            COUNT(*) as total,
                            SUM(IF(i.item_type = 'WEIGHT', i.remaining_weight, 0)) as total_weight
                    """ + base_query
                    cursor.execute(count_query, tuple(params))
                    count_res = cursor.fetchone()

                    total_count = count_res['total']
                    total_weight = float(count_res['total_weight'] or 0.0)

                data_query = """
                    SELECT 
                        i.*, 
                        c.name as category_name, 
                        mt.name as metal_type_name,
                        mt.purity_value as metal_purity,
                        mt.metal_category as metal_category,
                        s.name as supplier_name,
                        l.name as location_name,
                        cl.name as reserved_client_name
                """ + base_query + f" ORDER BY {order_by_clause} {direction} LIMIT %s OFFSET %s"
                
                params.extend([limit, offset])
                cursor.execute(data_query, tuple(params))
                items = cursor.fetchall()
                
                return items, total_count, total_weight
        except Exception as e:
            import logging
            logging.error(f"Error get_inventory_paginated: {e}")
            return [], 0, 0.0
        
    def update_gold_price_by_metal(self, metal_type_id, new_price_per_gram):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                query = """
                    UPDATE Inventory
                    SET 
                        metal_cost_per_gram = %s,
                        total_cost = (%s + COALESCE(labor_cost_per_gram, 0)) * COALESCE(remaining_weight, weight),
                        
                        -- 🟢 تحديث السعر النهائي بذكاء (يحترم النسبة أو الثابت)
                        selling_price = CASE 
                            WHEN margin_type = 'PERCENTAGE' THEN 
                                ((%s + COALESCE(labor_cost_per_gram, 0)) * (1 + (COALESCE(profit_margin, 0) / 100))) * COALESCE(remaining_weight, weight)
                            ELSE 
                                (%s + COALESCE(labor_cost_per_gram, 0) + COALESCE(profit_margin, 0)) * COALESCE(remaining_weight, weight)
                        END
                    WHERE metal_type_id = %s 
                    AND status IN ('Available', 'Partially_Sold')
                    AND item_type = 'WEIGHT'
                    AND COALESCE(remaining_weight, 0) > 0
                """
                cursor.execute(query, (new_price_per_gram, new_price_per_gram, new_price_per_gram, new_price_per_gram, metal_type_id))
                rows_affected = cursor.rowcount
                
                conn.commit()
                return rows_affected, "Mise à jour réussie."

        except Exception as e:
            logging.error(f"Erreur update_gold_price: {e}")
            return False, f"Erreur: {e}"

    def bulk_update_prices(self, target_type: str, target_id: int, operation_type: int, value: float) -> int:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # الشروط الأساسية
                where_clause = (
                    "WHERE status IN ('Available', 'Partially_Sold') "
                    "AND item_type = 'WEIGHT' "
                    "AND COALESCE(remaining_weight, 0) > 0"
                )
                params = []

                # تحديد الهدف (كل المخزون، فئة معينة، أو معدن معين)
                if target_type == "CATEGORY" and target_id is not None:
                    where_clause += " AND category_id = %s"
                    params.append(target_id)
                elif target_type == "METAL" and target_id is not None:
                    where_clause += " AND metal_type_id = %s"
                    params.append(target_id)
                
                # 🟢 تحديد نوع العملية مع العزل التام
                if operation_type == 0:  # PERCENTAGE (%)
                    where_clause += " AND margin_type = 'PERCENTAGE'" # 🛡️ عزل تام: يمس فقط النسب المئوية
                    update_expr = """
                        profit_margin = profit_margin + %s, 
                        -- حساب سعر البيع الخاص بالنسبة المئوية فقط
                        selling_price = (metal_cost_per_gram + COALESCE(labor_cost_per_gram, 0)) * (1 + (profit_margin / 100)) * COALESCE(remaining_weight, weight)
                    """
                    params.extend([value])
                    
                elif operation_type == 1:  # FIXED AMOUNT (DA)
                    where_clause += " AND margin_type = 'FIXED'" # 🛡️ عزل تام: يمس فقط المبالغ الثابتة
                    update_expr = """
                        profit_margin = profit_margin + %s, 
                        -- حساب سعر البيع الخاص بالمبلغ الثابت فقط
                        selling_price = total_cost + (profit_margin * COALESCE(remaining_weight, weight))
                    """
                    params.extend([value])
                else:
                    return -1

                # دمج الاستعلام النهائي
                full_query = f"UPDATE Inventory SET {update_expr} {where_clause}"
                
                cursor.execute(full_query, tuple(params))
                rows_affected = cursor.rowcount
                conn.commit()
                return rows_affected

        except Exception as e:
            import logging
            logging.error(f"Error in bulk_update_prices: {e}")
            return -1
        
    def update_margin_by_weight_range(self, min_weight: float, max_weight: float, margin_type: str, new_margin: float) -> int:
        """
        تحديث الفائدة لجميع القطع (الذهب) التي يقع وزنها ضمن نطاق محدد.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Inventory
                    SET 
                        profit_margin = %s,
                        -- إعادة حساب السعر النهائي فوراً بعد تغيير الفائدة
                        selling_price = CASE 
                            WHEN margin_type = 'PERCENTAGE' THEN 
                                (metal_cost_per_gram + COALESCE(labor_cost_per_gram, 0)) * (1 + (%s / 100.0)) * COALESCE(remaining_weight, weight)
                            ELSE 
                                (metal_cost_per_gram + COALESCE(labor_cost_per_gram, 0) + %s) * COALESCE(remaining_weight, weight)
                        END
                    WHERE item_type = 'WEIGHT'
                    AND status IN ('Available', 'Partially_Sold')
                    AND margin_type = %s
                    AND COALESCE(remaining_weight, 0) > 0
                    AND remaining_weight >= %s
                    AND remaining_weight <= %s
                """
                # المعاملات: الفائدة الجديدة (للحفظ)، الفائدة للنسبة المئوية، الفائدة للمبلغ الثابت، نوع الفائدة، الوزن الأدنى، الوزن الأقصى
                cursor.execute(query, (new_margin, new_margin, new_margin, margin_type, min_weight, max_weight))
                rows_affected = cursor.rowcount
                conn.commit()
                return rows_affected

        except Exception as e:
            import logging
            logging.error(f"Error update_margin_by_weight_range: {e}")
            return -1

    def update_market_price_by_reference(
        self,
        reference_purity: float,
        new_price: float,
        target_metal_ids: list,
        currency_code: str = None,
    ) -> int:
        """Reprice remaining weighted stock while preserving each item's margin."""
        if not target_metal_ids or reference_purity <= 0 or new_price <= 0:
            return -1

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                placeholders = ",".join(["%s"] * len(target_metal_ids))
                query = f"""
                    UPDATE Inventory i
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    SET
                        i.metal_cost_per_gram = (%s / %s) * mt.purity_value,
                        i.total_cost = (
                            ((%s / %s) * mt.purity_value) + COALESCE(i.labor_cost_per_gram, 0)
                        ) * COALESCE(i.remaining_weight, 0),
                        i.selling_price = CASE
                            WHEN i.margin_type = 'PERCENTAGE' THEN
                                (
                                    ((%s / %s) * mt.purity_value) + COALESCE(i.labor_cost_per_gram, 0)
                                ) * (1 + (COALESCE(i.profit_margin, 0) / 100)) * COALESCE(i.remaining_weight, 0)
                            ELSE
                                (
                                    ((%s / %s) * mt.purity_value)
                                    + COALESCE(i.labor_cost_per_gram, 0)
                                    + COALESCE(i.profit_margin, 0)
                                ) * COALESCE(i.remaining_weight, 0)
                        END
                    WHERE i.status IN ('Available', 'Partially_Sold')
                    AND i.item_type = 'WEIGHT'
                    AND COALESCE(i.remaining_weight, 0) > 0
                    AND mt.id IN ({placeholders})
                """
                params = [
                    new_price, reference_purity,
                    new_price, reference_purity,
                    new_price, reference_purity,
                    new_price, reference_purity,
                    *target_metal_ids,
                ]
                cursor.execute(query, tuple(params))
                affected = cursor.rowcount

                if currency_code:
                    cursor.execute(
                        "SELECT id FROM Currencies WHERE code = %s",
                        (currency_code,),
                    )
                    if cursor.fetchone() is None:
                        raise ValueError(f"System currency {currency_code} was not found.")
                    cursor.execute(
                        "UPDATE Currencies SET exchange_rate = %s WHERE code = %s",
                        (new_price, currency_code),
                    )

                conn.commit()
                return affected
        except Exception as e:
            logging.error(f"Error in update_market_price_by_reference: {e}")
            return -1
        
    def update_prices_by_reference(self, reference_purity: float, new_price: float, target_metal_ids: list, target_margin_type: str = 'PERCENTAGE', margin_adjustment: float = 0.0) -> int:
        """
        يحدث سعر الذهب لجميع القطع المحددة، لكنه يطبق زيادة/نقصان الفائدة 
        فقط على القطع التي تطابق (target_margin_type) لمنع التداخل بين الثابت والمئوي.
        """
        if not target_metal_ids or reference_purity <= 0 or new_price <= 0:
            return 0
            
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                format_strings = ','.join(['%s'] * len(target_metal_ids))
                
                # المعاملات: (نوع الفائدة المستهدفة، قيمة التعديل، نوع الفائدة المستهدفة، قيمة التعديل، سعر الذهب، نقاوة المرجع، ايديهات المعادن)
                params = [
                    target_margin_type, margin_adjustment, 
                    target_margin_type, margin_adjustment,
                    new_price, reference_purity
                ] + target_metal_ids
                
                query = f"""
                    UPDATE Inventory i
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    SET 
                        -- 1. تعديل الفائدة بأمان تام (يُعدل فقط إذا تطابق نوع الفائدة مع الخيار المحدد في الواجهة)
                        i.profit_margin = CASE 
                            WHEN i.margin_type = 'PERCENTAGE' AND %s = 'PERCENTAGE' THEN COALESCE(i.profit_margin, 0) + %s
                            WHEN i.margin_type = 'FIXED' AND %s = 'FIXED' THEN COALESCE(i.profit_margin, 0) + %s
                            ELSE COALESCE(i.profit_margin, 0)
                        END,
                        
                        -- 2. تحديث تكلفة المعدن للجميع بسعر السوق الجديد
                        i.metal_cost_per_gram = (%s / %s) * mt.purity_value,
                        i.total_cost = (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0)) * COALESCE(i.remaining_weight, i.weight, 0),
                        
                        -- 3. إعادة حساب سعر البيع لكل قطعة بناءً على نوع فائدتها الأصلي
                        i.selling_price = CASE 
                            WHEN i.margin_type = 'PERCENTAGE' THEN 
                                (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0)) * (1 + (i.profit_margin / 100)) * COALESCE(i.remaining_weight, i.weight, 0)
                            ELSE 
                                (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0) + i.profit_margin) * COALESCE(i.remaining_weight, i.weight, 0)
                        END
                        
                    WHERE i.status IN ('Available', 'Partially_Sold') 
                    AND i.item_type = 'WEIGHT'
                    AND COALESCE(i.remaining_weight, 0) > 0
                    AND mt.id IN ({format_strings})
                """
                
                cursor.execute(query, tuple(params))
                affected = cursor.rowcount
                conn.commit()
                return affected
                
        except Exception as e:
            import logging
            logging.error(f"Error in update_prices_by_reference: {e}")
            return -1
        
    def reserve_item(self, item_id: int, client_id: int) -> bool:
        """
        يحجز القطعة للزبون دون إنقاص الكمية أو إنشاء فاتورة بيع.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # 🟢 نتحقق أولاً أن القطعة متوفرة
                cursor.execute("SELECT status FROM Inventory WHERE id = %s", (item_id,))
                res = cursor.fetchone()
                
                if res and res[0] in ('Available', 'Partially_Sold'):
                    query = """
                        UPDATE Inventory 
                        SET status = 'Reserved', reserved_for_client_id = %s
                        WHERE id = %s
                    """
                    cursor.execute(query, (client_id, item_id))
                    conn.commit()
                    logging.info(f"Article {item_id} réservé pour le client {client_id}.")
                    return True
                return False
        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la réservation de l'article {item_id}: {e}")
            return False

    def release_item(self, item_id: int) -> bool:
        """
        يلغي حجز القطعة ويعيدها لحالتها المتاحة.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Inventory 
                    SET status = 'Available', reserved_for_client_id = NULL
                    WHERE id = %s AND status = 'Reserved'
                """
                cursor.execute(query, (item_id,))
                conn.commit()
                logging.info(f"Réservation annulée pour l'article {item_id}.")
                return True
        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de l'annulation de la réservation {item_id}: {e}")
            return False
        
    def update_item_extended(self, item_id: int, barcode: str, name: str, item_type: str, 
                             category_id: int, metal_type_id: int, weight: float, quantity: int, 
                             metal_cost_per_gram: float, labor_cost_per_gram: float, 
                             profit_margin: float, margin_type: str, total_cost: float, 
                             selling_price: float, location_id: int, supplier_id: int,
                             remaining_weight: float, remaining_quantity: int, 
                             status: str, reserved_for_client_id: int) -> bool:
        """
        تحديث شامل للمنتج يشمل الحقول الأساسية والحقول الإضافية (الوزن المتبقي، الحالة، حجز العميل).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Inventory 
                    SET barcode = %s, name = %s, item_type = %s, category_id = %s, 
                        metal_type_id = %s, weight = %s, quantity = %s, 
                        metal_cost_per_gram = %s, labor_cost_per_gram = %s, 
                        profit_margin = %s, margin_type = %s, total_cost = %s, 
                        selling_price = %s, location_id = %s, supplier_id = %s,
                        remaining_weight = %s, remaining_quantity = %s, 
                        status = %s, reserved_for_client_id = %s
                    WHERE id = %s
                """
                cursor.execute(query, (
                    barcode, name, item_type, category_id, metal_type_id, 
                    weight, quantity, metal_cost_per_gram, labor_cost_per_gram, 
                    profit_margin, margin_type, total_cost, selling_price, 
                    location_id, supplier_id,
                    remaining_weight, remaining_quantity, status, reserved_for_client_id,
                    item_id
                ))
                conn.commit()
                return True
        except Exception as e:
            import logging
            logging.error(f"Erreur update_item_extended: {e}")
            return False
