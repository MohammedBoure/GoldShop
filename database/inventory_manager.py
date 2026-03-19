# database/managers/inventory_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal

class InventoryManager:
    """
    Gère les opérations pour la table Inventory.
    C'est le cœur du système : Ajout de pièces, modification, changement d'état (Vendu, Partiellement Vendu, Réservé...),
    et recherche par code-barres. Prend en charge les articles au POIDS (Or) et à la PIÈCE (Montres, Diamants).
    """

    def __init__(self, db_instance):
        self.db = db_instance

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
                           cl.name as reserved_client_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Clients cl ON i.reserved_for_client_id = cl.id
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
                                show_zero_stock: bool = False, category_id: int = None) -> Tuple[List[Dict], int]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                base_query = """
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id
                    LEFT JOIN Clients cl ON i.reserved_for_client_id = cl.id
                    WHERE 1=1
                """
                params = []

                if not show_zero_stock:
                    base_query += " AND i.status IN ('Available', 'Partially_Sold') AND (i.remaining_quantity > 0 OR i.remaining_weight > 0)"

                if category_id:
                    base_query += " AND i.category_id = %s"
                    params.append(category_id)

                if search_text:
                    base_query += " AND (i.barcode LIKE %s OR i.name LIKE %s)"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])

                # Count query
                count_query = "SELECT COUNT(*) as total " + base_query
                cursor.execute(count_query, tuple(params))
                total_count = cursor.fetchone()['total']

                # Data query
                data_query = """
                    SELECT 
                        i.*, 
                        c.name as category_name, 
                        mt.name as metal_type_name,
                        s.name as supplier_name,
                        cl.name as reserved_client_name
                """ + base_query + " ORDER BY i.id DESC LIMIT %s OFFSET %s"
                
                params.extend([limit, offset])
                cursor.execute(data_query, tuple(params))
                items = cursor.fetchall()
                
                return items, total_count
        except Exception as e:
            logging.error(f"Error get_inventory_paginated: {e}")
            return [], 0
        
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
                    AND (remaining_weight > 0 OR weight > 0)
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
                
                where_clause = "WHERE status IN ('Available', 'Partially_Sold') AND item_type = 'WEIGHT'"
                params = []

                if target_type == "CATEGORY" and target_id is not None:
                    where_clause += " AND category_id = %s"
                    params.append(target_id)
                elif target_type == "METAL" and target_id is not None:
                    where_clause += " AND metal_type_id = %s"
                    params.append(target_id)
                
                if operation_type == 0:  # PERCENTAGE (%)
                    factor = 1 + (value / 100.0)
                    update_expr = """
                        profit_margin = profit_margin * %s, 
                        -- 🟢 نستخدم profit_margin مباشرة لأنه تم تحديثه في السطر السابق
                        selling_price = CASE 
                            WHEN margin_type = 'PERCENTAGE' THEN 
                                (metal_cost_per_gram + COALESCE(labor_cost_per_gram, 0)) * (1 + (profit_margin / 100)) * COALESCE(remaining_weight, weight)
                            ELSE 
                                total_cost + (profit_margin * COALESCE(remaining_weight, weight))
                        END
                    """
                    params.extend([factor])
                    
                elif operation_type == 1:  # FIXED AMOUNT (DA)
                    update_expr = """
                        profit_margin = profit_margin + %s, 
                        -- 🟢 نستخدم profit_margin مباشرة لأنه تم تحديثه في السطر السابق (لن يتضاعف الرقم بعد الآن)
                        selling_price = CASE 
                            WHEN margin_type = 'PERCENTAGE' THEN 
                                (metal_cost_per_gram + COALESCE(labor_cost_per_gram, 0)) * (1 + (profit_margin / 100)) * COALESCE(remaining_weight, weight)
                            ELSE 
                                total_cost + (profit_margin * COALESCE(remaining_weight, weight))
                        END
                    """
                    params.extend([value])
                else:
                    return -1

                full_query = f"UPDATE Inventory SET {update_expr} {where_clause}"
                
                cursor.execute(full_query, tuple(params))
                rows_affected = cursor.rowcount
                conn.commit()
                return rows_affected

        except Exception as e:
            import logging
            logging.error(f"Error in bulk_update_prices: {e}")
            return -1
        
    def update_prices_by_reference(self, reference_purity: float, new_price: float, target_metal_ids: list, margin_adjustment: float = 0.0, freeze_margins: bool = False) -> int:
        if not target_metal_ids or reference_purity <= 0 or new_price <= 0:
            return 0
            
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                format_strings = ','.join(['%s'] * len(target_metal_ids))
                
                if freeze_margins:
                    # 🟢 الخيار 1: تجميد الأرباح (Mode Gelé)
                    params = [
                        margin_adjustment, margin_adjustment, 
                        new_price, reference_purity
                    ] + target_metal_ids
                    
                    query = f"""
                        UPDATE Inventory i
                        JOIN MetalTypes mt ON i.metal_type_id = mt.id
                        SET 
                            -- 1. تحديث الفائدة وتحويلها إلى قيمة ثابتة
                            i.profit_margin = CASE 
                                WHEN i.margin_type = 'PERCENTAGE' THEN 
                                    ((i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0)) * (COALESCE(i.profit_margin, 0) / 100)) + %s
                                ELSE 
                                    COALESCE(i.profit_margin, 0) + %s
                            END,
                            i.margin_type = 'FIXED',
                            
                            -- 2. تحديث التكلفة بسعر السوق الجديد
                            i.metal_cost_per_gram = (%s / %s) * mt.purity_value,
                            
                            -- 3. حساب التكلفة الكلية وسعر البيع بناءً على القيم المحدثة أعلاه فقط
                            i.total_cost = (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0)) * COALESCE(i.remaining_weight, i.weight, 0),
                            i.selling_price = (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0) + i.profit_margin) * COALESCE(i.remaining_weight, i.weight, 0)
                            
                        WHERE i.status IN ('Available', 'Partially_Sold') 
                        AND i.item_type = 'WEIGHT'
                        AND (i.remaining_weight > 0 OR i.weight > 0)
                        AND mt.id IN ({format_strings})
                    """
                else:
                    # 🟢 الخيار 2: ديناميكي / مختلط (Mode Dynamique / Mixte)
                    params = [
                        margin_adjustment, 
                        new_price, reference_purity
                    ] + target_metal_ids
                    
                    query = f"""
                        UPDATE Inventory i
                        JOIN MetalTypes mt ON i.metal_type_id = mt.id
                        SET 
                            i.profit_margin = COALESCE(i.profit_margin, 0) + %s,
                            i.metal_cost_per_gram = (%s / %s) * mt.purity_value,
                            i.total_cost = (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0)) * COALESCE(i.remaining_weight, i.weight, 0),
                            
                            -- الاعتماد الكلي على المتغيرات المحدثة في نفس اللحظة
                            i.selling_price = CASE 
                                WHEN i.margin_type = 'PERCENTAGE' THEN 
                                    (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0)) * (1 + (i.profit_margin / 100)) * COALESCE(i.remaining_weight, i.weight, 0)
                                ELSE 
                                    (i.metal_cost_per_gram + COALESCE(i.labor_cost_per_gram, 0) + i.profit_margin) * COALESCE(i.remaining_weight, i.weight, 0)
                            END
                            
                        WHERE i.status IN ('Available', 'Partially_Sold') 
                        AND i.item_type = 'WEIGHT'
                        AND (i.remaining_weight > 0 OR i.weight > 0)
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