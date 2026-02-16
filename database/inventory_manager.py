# database/managers/inventory_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from decimal import Decimal

class InventoryManager:
    """
    Gère les opérations pour la table Inventory.
    C'est le cœur du système : Ajout de pièces, modification, changement d'état (Vendu, Réservé...),
    et recherche par code-barres.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_item(self, name: str, metal_type_id: int, weight: float,
                 quantity: int = 1,  # <--- إضافة الكمية (الافتراضي 1)
                 category_id: int = None, barcode: str = None,
                 labor_cost: float = 0.0, total_cost: float = 0.0, selling_price: float = 0.0,
                 location_id: int = None, supplier_id: int = None, image_url: str = None) -> Optional[int]:
        """
        Ajoute une nouvelle pièce au stock.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # تمت إضافة quantity في جملة INSERT
                query = """
                    INSERT INTO Inventory 
                    (barcode, name, category_id, metal_type_id, weight, quantity,
                     labor_cost_per_gram, total_cost, selling_price, 
                     location_id, supplier_id, image_url, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Available')
                """
                params = (barcode, name, category_id, metal_type_id, weight, quantity,
                          labor_cost, total_cost, selling_price,
                          location_id, supplier_id, image_url)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Article '{name}' ajouté au stock avec succès (ID: {new_id}, Qté: {quantity}).")
                return new_id

        except mysql.connector.Error as e:
            if e.errno == 1062: # Duplicate entry for key 'barcode'
                logging.warning(f"Impossible d'ajouter l'article : Le code-barres '{barcode}' existe déjà.")
            else:
                logging.error(f"Erreur lors de l'ajout de l'article '{name}': {e}")
            return None

    def update_item(self, item_id: int, name: str, metal_type_id: int, weight: float,
                    quantity: int,  # <--- إضافة الكمية للتحديث
                    category_id: int = None, barcode: str = None,
                    labor_cost: float = 0.0, total_cost: float = 0.0, selling_price: float = 0.0,
                    location_id: int = None, supplier_id: int = None, image_url: str = None) -> bool:
        """
        Met à jour les informations d'une pièce.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # تمت إضافة quantity في جملة UPDATE
                query = """
                    UPDATE Inventory 
                    SET barcode = %s, name = %s, category_id = %s, metal_type_id = %s, 
                        weight = %s, quantity = %s, labor_cost_per_gram = %s, total_cost = %s, selling_price = %s,
                        location_id = %s, supplier_id = %s, image_url = %s
                    WHERE id = %s
                """
                params = (barcode, name, category_id, metal_type_id, weight, quantity,
                          labor_cost, total_cost, selling_price,
                          location_id, supplier_id, image_url, item_id)
                
                cursor.execute(query, params)
                conn.commit()
                
                logging.info(f"Article {item_id} mis à jour avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la mise à jour de l'article {item_id}: {e}")
            return False

    def update_item_status(self, item_id: int, new_status: str) -> bool:
        """
        Change l'état d'une pièce (Available, Sold, Reserved, Scrap, Repair, Lost).
        """
        valid_statuses = ['Available', 'Sold', 'Reserved', 'Scrap', 'Repair', 'Lost']
        if new_status not in valid_statuses:
            logging.error(f"Statut invalide : {new_status}")
            return False

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE Inventory SET status = %s WHERE id = %s"
                cursor.execute(query, (new_status, item_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur lors du changement de statut pour {item_id}: {e}")
            return False

    def delete_item(self, item_id: int) -> bool:
        """
        Supprime une pièce du stock.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # Vérification des ventes
                cursor.execute("SELECT COUNT(*) FROM SaleItems WHERE inventory_id = %s", (item_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer l'article {item_id} : Il figure dans un historique de vente.")
                    return False

                query = "DELETE FROM Inventory WHERE id = %s"
                cursor.execute(query, (item_id,))
                conn.commit()
                
                logging.info(f"Article {item_id} supprimé du stock.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la suppression de l'article {item_id}: {e}")
            return False

    def get_item_by_id(self, item_id: int) -> Optional[Dict]:
        """
        Récupère une pièce par son ID.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT i.*, 
                           c.name as category_name, 
                           mt.name as metal_type_name, 
                           l.name as location_name,
                           s.name as supplier_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN StorageLocations l ON i.location_id = l.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id
                    WHERE i.id = %s
                """
                cursor.execute(query, (item_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération de l'article {item_id}: {e}")
            return None

    def get_item_by_barcode(self, barcode: str) -> Optional[Dict]:
        """
        Récupère une pièce par son Code-Barres (Scan).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT i.*, 
                           c.name as category_name, 
                           mt.name as metal_type_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    WHERE i.barcode = %s
                """
                cursor.execute(query, (barcode,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la recherche par code-barres {barcode}: {e}")
            return None

    def get_inventory_items(self, status: str = 'Available', category_id: int = None, location_id: int = None) -> List[Dict]:
        """
        Récupère la liste des pièces avec des filtres optionnels.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT i.*, 
                           c.name as category_name, 
                           mt.name as metal_type_name, 
                           l.name as location_name,
                           s.name as supplier_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN StorageLocations l ON i.location_id = l.id
                    LEFT JOIN Suppliers s ON i.supplier_id = s.id
                    WHERE 1=1
                """
                params = []

                if status != "All":
                    query += " AND i.status = %s"
                    params.append(status)
                
                if category_id:
                    query += " AND i.category_id = %s"
                    params.append(category_id)
                    
                if location_id:
                    query += " AND i.location_id = %s"
                    params.append(location_id)
                
                query += " ORDER BY i.entry_date DESC"

                cursor.execute(query, tuple(params))
                return cursor.fetchall()

        except Exception as e:
            logging.error(f"Erreur lors de la récupération de l'inventaire: {e}")
            return []
        
    # في ملف database/managers/inventory_manager.py

    def get_inventory_paginated(self, limit, offset, search_text="", show_zero_stock=False, category_id=None):
        """
        جلب المخزون بنظام الصفحات (Lazy Loading) لسرعة الأداء.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. جملة الاستعلام الأساسية
                base_query = """
                    SELECT i.*, 
                           c.name as category_name, 
                           mt.name as metal_type_name
                    FROM Inventory i
                    LEFT JOIN Categories c ON i.category_id = c.id
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    WHERE 1=1
                """
                params = []

                # 2. الفلاتر
                # أ) فلتر البحث بالنص
                if search_text:
                    base_query += " AND (i.name LIKE %s OR i.barcode LIKE %s)"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])
                
                # ب) فلتر الكمية الصفرية (الأهم)
                if not show_zero_stock:
                    # الوضع الافتراضي: عرض فقط ما هو متوفر
                    base_query += " AND i.quantity > 0 AND i.status = 'Available'"
                else:
                    # إذا طلب المستخدم رؤية المنتهي، لا نضع شرط الكمية
                    # لكن يمكننا استثناء العناصر المحذوفة أو المباعة إذا أردت
                    pass

                if category_id:
                    base_query += " AND i.category_id = %s"
                    params.append(category_id)

                # 3. الترتيب والتقسيم
                query = base_query + " ORDER BY i.entry_date DESC LIMIT %s OFFSET %s"
                params.extend([limit, offset])

                # تنفيذ استعلام البيانات
                cursor.execute(query, tuple(params))
                items = cursor.fetchall()

                # 4. حساب العدد الإجمالي (لنعرف عدد الصفحات)
                count_query = f"SELECT COUNT(*) as total FROM Inventory i WHERE 1=1 "
                # إعادة تطبيق نفس الشروط لحساب العدد الصحيح
                count_params = []
                if search_text:
                    count_query += " AND (i.name LIKE %s OR i.barcode LIKE %s)"
                    count_params.extend([f"%{search_text}%", f"%{search_text}%"])
                if not show_zero_stock:
                    count_query += " AND i.quantity > 0 AND i.status = 'Available'"
                if category_id:
                    count_query += " AND i.category_id = %s"
                    count_params.append(category_id)

                cursor.execute(count_query, tuple(count_params))
                total_count = cursor.fetchone()['total']

                return items, total_count

        except Exception as e:
            logging.error(f"Error fetching paginated inventory: {e}")
            return [], 0
        
    def update_gold_price_by_metal(self, metal_type_id, new_price_per_gram):
        """
        تحديث سعر البيع بناءً على نوع المعدن.
        التحسين: يتم تحديث فقط القطع التي لها وزن مسجل لتجنب تصفير الأسعار.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. التحديث فقط للقطع التي وزنها أكبر من 0
                # المعادلة: (الوزن * سعر البورصة) + تكلفة الصياغة
                query = """
                    UPDATE Inventory
                    SET selling_price = (weight * %s) + COALESCE(labor_cost_per_gram, 0)
                    WHERE metal_type_id = %s 
                    AND status = 'Available'
                    AND weight > 0 
                    AND weight IS NOT NULL
                """
                cursor.execute(query, (new_price_per_gram, metal_type_id))
                rows_affected = cursor.rowcount
                
                conn.commit()
                
                if rows_affected == 0:
                    logging.warning(f"Aucun article mis à jour (Vérifiez que les poids sont > 0).")
                    return 0, "Aucun article mis à jour. Vérifiez que vos articles ont un POIDS enregistré."
                
                logging.info(f"Mise à jour prix métal {metal_type_id}: {rows_affected} articles.")
                return rows_affected, "Mise à jour réussie."

        except Exception as e:
            logging.error(f"Erreur update_gold_price: {e}")
            return False, f"Erreur: {e}"