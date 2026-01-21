# database/client_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from decimal import Decimal

class ClientManager:
    """
    Gère les opérations pour la table Clients.
    Permet de gérer les coordonnées des clients et de consulter leurs dettes.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_client(self, name: str, phone: str = None, address: str = None, notes: str = None) -> Optional[int]:
        """
        Ajoute un nouveau client.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Clients (name, phone, address, notes)
                    VALUES (%s, %s, %s, %s)
                """
                cursor.execute(query, (name, phone, address, notes))
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Client '{name}' ajouté avec succès (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de l'ajout du client '{name}': {e}")
            return None

    def update_client(self, client_id: int, name: str, phone: str = None, address: str = None, notes: str = None) -> bool:
        """
        Met à jour les informations d'un client existant.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Clients 
                    SET name = %s, phone = %s, address = %s, notes = %s
                    WHERE id = %s
                """
                cursor.execute(query, (name, phone, address, notes, client_id))
                conn.commit()
                
                logging.info(f"Client {client_id} mis à jour avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de la mise à jour du client {client_id}: {e}")
            return False

    def delete_client(self, client_id: int) -> bool:
        """
        Supprime un client.
        ATTENTION : Échouera si le client a des ventes (Sales) ou des paiements (ClientPayments).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. Vérifier s'il a des achats (Sales)
                cursor.execute("SELECT COUNT(*) FROM Sales WHERE client_id = %s", (client_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer le client {client_id}: Il a effectué des achats.")
                    return False

                # 2. Vérifier s'il a des paiements enregistrés
                cursor.execute("SELECT COUNT(*) FROM ClientPayments WHERE client_id = %s", (client_id,))
                if cursor.fetchone()[0] > 0:
                    logging.warning(f"Impossible de supprimer le client {client_id}: Il a des historiques de paiements.")
                    return False

                query = "DELETE FROM Clients WHERE id = %s"
                cursor.execute(query, (client_id,))
                conn.commit()
                
                logging.info(f"Client {client_id} supprimé avec succès.")
                return True

        except mysql.connector.Error as e:
            logging.error(f"Erreur technique lors de la suppression du client {client_id}: {e}")
            return False

    def get_all_clients(self) -> List[Dict]:
        """
        Récupère tous les clients triés par nom.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM Clients ORDER BY name ASC"
                cursor.execute(query)
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération des clients: {e}")
            return []

    def get_client_by_id(self, client_id: int) -> Optional[Dict]:
        """
        Récupère un client spécifique par son ID.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM Clients WHERE id = %s"
                cursor.execute(query, (client_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur lors de la récupération du client {client_id}: {e}")
            return None

    def get_client_total_debt(self, client_id: int) -> float:
        """
        Calcule la dette totale restante (Crédit) pour ce client.
        Somme des 'remaining_amount' de toutes ses ventes non soldées.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    SELECT COALESCE(SUM(remaining_amount), 0) 
                    FROM Sales 
                    WHERE client_id = %s AND payment_status != 'Paid'
                """
                cursor.execute(query, (client_id,))
                result = cursor.fetchone()
                return float(result[0]) if result else 0.0
        except Exception as e:
            logging.error(f"Erreur lors du calcul de la dette du client {client_id}: {e}")
            return 0.0