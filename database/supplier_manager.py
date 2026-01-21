# database/supplier_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from decimal import Decimal

class SupplierManager:
    """
    Gère les opérations pour la table Suppliers (Fournisseurs / Artisans).
    Gère les informations de contact et les configurations de comptabilité (Type de métal de base).
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_supplier(self, name: str, phone: str = None, address: str = None, 
                     base_metal_type_id: int = None, 
                     initial_balance_gold: float = 0.0, 
                     initial_balance_money: float = 0.0) -> Optional[int]:
        """
        Ajoute un nouveau fournisseur.
        
        Args:
            base_metal_type_id: L'ID du métal utilisé pour la comptabilité (ex: ID du 750).
            initial_balance_gold: Solde de départ en grammes (Positif = on lui doit, Négatif = il nous doit).
            initial_balance_money: Solde de départ en argent.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Suppliers 
                    (name, phone, address, base_metal_type_id, initial_balance_gold, initial_balance_money)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """
                params = (name, phone, address, base_metal_type_id, initial_balance_gold, initial_balance_money)
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Fournisseur '{name}' ajouté avec succès (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de l'ajout du fournisseur '{name}': {e}")
            return None

    def update_supplier(self, supplier_id: int, name: str, phone: str = None, address: str = None,
                        base_metal_type_id: int = None,
                        initial_balance_gold: float = 0.0,
                        initial_balance_money: float = 0.0) -> bool:
        """
        Met à jour les informations d'un fournisseur.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Suppliers 
                    SET name = %s, phone = %s, address = %s, 
                        base_metal_type_id = %s, 
                        initial_balance_gold = %s, initial_balance_money = %s
                    WHERE id = %s
                """
                params = (name, phone, address, base_metal_type_id, 
                          initial_balance_gold, initial_balance_money, supplier_id)
                cursor.execute(query, params)
                conn.commit()
                
                logging.info(f"Fournisseur {supplier_id} mis à jour avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la mise à jour du fournisseur {supplier_id}: {e}")
            return False

    def delete_supplier(self, supplier_id: int) -> bool:
        """
        Supprime un fournisseur.
        Vérifie d'abord s'il a des transactions, du stock ou des réparations liées.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. Vérifier les transactions financières
                cursor.execute("SELECT COUNT(*) FROM SupplierTransactions WHERE supplier_id = %s", (supplier_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer fournisseur {supplier_id}: A des transactions financières.")
                    return False

                # 2. Vérifier le stock actuel
                cursor.execute("SELECT COUNT(*) FROM Inventory WHERE supplier_id = %s", (supplier_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer fournisseur {supplier_id}: A des articles en stock.")
                    return False
                
                # 3. Vérifier les réparations (Artisan)
                cursor.execute("SELECT COUNT(*) FROM Repairs WHERE artisan_id = %s", (supplier_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer fournisseur {supplier_id}: Est lié à des réparations.")
                    return False

                # Suppression
                query = "DELETE FROM Suppliers WHERE id = %s"
                cursor.execute(query, (supplier_id,))
                conn.commit()
                
                logging.info(f"Fournisseur {supplier_id} supprimé avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur technique lors de la suppression du fournisseur {supplier_id}: {e}")
            return False

    def get_all_suppliers(self) -> List[Dict]:
        """
        Récupère tous les fournisseurs avec le nom de leur métal de base (JOIN).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # Jointure pour afficher le nom du métal (ex: 'Loc 705') au lieu juste de l'ID
                query = """
                    SELECT s.*, m.name as base_metal_name
                    FROM Suppliers s
                    LEFT JOIN MetalTypes m ON s.base_metal_type_id = m.id
                    ORDER BY s.name ASC
                """
                cursor.execute(query)
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération des fournisseurs: {e}")
            return []

    def get_supplier_by_id(self, supplier_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM Suppliers WHERE id = %s"
                cursor.execute(query, (supplier_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération du fournisseur {supplier_id}: {e}")
            return None
            
    def get_supplier_current_balance(self, supplier_id: int) -> Optional[Dict]:
        """
        Récupère le solde calculé en temps réel via la View 'SupplierBalanceView'.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT money_balance_dzd, gold_balance_grams 
                    FROM SupplierBalanceView 
                    WHERE supplier_id = %s
                """
                cursor.execute(query, (supplier_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération du solde pour {supplier_id}: {e}")
            return None