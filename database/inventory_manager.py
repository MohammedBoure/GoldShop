# database/inventory_manager.py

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
                 category_id: int = None, barcode: str = None,
                 labor_cost: float = 0.0, total_cost: float = 0.0, selling_price: float = 0.0,
                 location_id: int = None, supplier_id: int = None, image_url: str = None) -> Optional[int]:
        """
        Ajoute une nouvelle pièce au stock.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Inventory 
                    (barcode, name, category_id, metal_type_id, weight, 
                     labor_cost_per_gram, total_cost, selling_price, 
                     location_id, supplier_id, image_url, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Available')
                """
                params = (barcode, name, category_id, metal_type_id, weight,
                          labor_cost, total_cost, selling_price,
                          location_id, supplier_id, image_url)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Article '{name}' ajouté au stock avec succès (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            if e.errno == 1062: # Duplicate entry for key 'barcode'
                logging.warning(f"Impossible d'ajouter l'article : Le code-barres '{barcode}' existe déjà.")
            else:
                logging.error(f"Erreur lors de l'ajout de l'article '{name}': {e}")
            return None

    def update_item(self, item_id: int, name: str, metal_type_id: int, weight: float,
                    category_id: int = None, barcode: str = None,
                    labor_cost: float = 0.0, total_cost: float = 0.0, selling_price: float = 0.0,
                    location_id: int = None, supplier_id: int = None, image_url: str = None) -> bool:
        """
        Met à jour les informations d'une pièce.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Inventory 
                    SET barcode = %s, name = %s, category_id = %s, metal_type_id = %s, 
                        weight = %s, labor_cost_per_gram = %s, total_cost = %s, selling_price = %s,
                        location_id = %s, supplier_id = %s, image_url = %s
                    WHERE id = %s
                """
                params = (barcode, name, category_id, metal_type_id, weight,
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
        ATTENTION : Impossible si la pièce a déjà été vendue (liée à SalesItems).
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
        Si status="All", ignore le filtre de statut.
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