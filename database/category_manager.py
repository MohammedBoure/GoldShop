# database/category_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional

class CategoryManager:
    """
    Gère les opérations pour la table Categories.
    Permet de gérer les classifications des articles (ex: Bagues, Colliers, Bracelets).
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_category(self, name: str) -> Optional[int]:
        """
        Ajoute une nouvelle catégorie (ex: 'Bagues Solitaire').
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "INSERT INTO Categories (name) VALUES (%s)"
                cursor.execute(query, (name,))
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Catégorie '{name}' ajoutée avec succès (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de l'ajout de la catégorie '{name}': {e}")
            return None

    def update_category(self, category_id: int, name: str) -> bool:
        """
        Met à jour le nom d'une catégorie existante.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE Categories SET name = %s WHERE id = %s"
                cursor.execute(query, (name, category_id))
                conn.commit()
                
                logging.info(f"Catégorie {category_id} mise à jour avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la mise à jour de la catégorie {category_id}: {e}")
            return False

    def delete_category(self, category_id: int) -> bool:
        """
        Supprime une catégorie.
        ATTENTION : Échouera si cette catégorie est utilisée dans Inventory (Foreign Key).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # Vérification préventive (optionnelle)
                cursor.execute("SELECT COUNT(*) FROM Inventory WHERE category_id = %s", (category_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer la catégorie {category_id}: Elle contient des articles.")
                    return False

                query = "DELETE FROM Categories WHERE id = %s"
                cursor.execute(query, (category_id,))
                conn.commit()
                
                logging.info(f"Catégorie {category_id} supprimée avec succès.")
                return True

        except mysql.connector.Error as e:
            if e.errno == 1451: # Foreign key constraint fails
                logging.error(f"Impossible de supprimer la catégorie {category_id} car elle est liée à des articles existants.")
            else:
                logging.error(f"Erreur lors de la suppression de la catégorie {category_id}: {e}")
            return False

    def get_all_categories(self) -> List[Dict]:
        """
        Récupère toutes les catégories triées par nom.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM Categories ORDER BY name ASC"
                cursor.execute(query)
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération des catégories: {e}")
            return []

    def get_category_by_id(self, category_id: int) -> Optional[Dict]:
        """
        Récupère une catégorie spécifique par son ID.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM Categories WHERE id = %s"
                cursor.execute(query, (category_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération de la catégorie {category_id}: {e}")
            return None