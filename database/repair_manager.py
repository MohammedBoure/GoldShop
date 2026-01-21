# database/repair_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime

class RepairManager:
    """
    Gère le cycle de vie des réparations (Atelier).
    Suit l'objet du client à l'artisan et retour.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_repair(self, client_name: str, item_description: str,
                   client_phone: str = None, weight_in: float = 0.0,
                   client_price: float = 0.0, expected_delivery: datetime = None) -> Optional[int]:
        """
        Crée une nouvelle fiche de réparation (Status: Received, Location: IN_STORE).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Repairs 
                    (client_name, client_phone, item_description, weight_in, 
                     client_price, delivery_date, status, current_location)
                    VALUES (%s, %s, %s, %s, %s, %s, 'Received', 'IN_STORE')
                """
                params = (client_name, client_phone, item_description, weight_in, 
                          client_price, expected_delivery)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Réparation ajoutée pour {client_name} (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur ajout réparation : {e}")
            return None

    def send_to_artisan(self, repair_id: int, artisan_id: int) -> bool:
        """
        Marque la réparation comme envoyée à l'artisan.
        Change Status -> SentToArtisan et Location -> WITH_ARTISAN.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET status = 'SentToArtisan', 
                        current_location = 'WITH_ARTISAN',
                        artisan_id = %s
                    WHERE id = %s
                """
                cursor.execute(query, (artisan_id, repair_id))
                conn.commit()
                logging.info(f"Réparation {repair_id} envoyée à l'artisan {artisan_id}.")
                return True
        except Exception as e:
            logging.error(f"Erreur envoi artisan réparation {repair_id}: {e}")
            return False

    def receive_from_artisan(self, repair_id: int, weight_out: float, cost_price: float) -> bool:
        """
        Marque la réparation comme revenue de l'artisan (Prête).
        Change Status -> Ready et Location -> IN_STORE.
        Enregistre le poids final (perte/gain) et le coût de revient (Afacon).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET status = 'Ready', 
                        current_location = 'IN_STORE',
                        weight_out = %s,
                        cost_price = %s
                    WHERE id = %s
                """
                cursor.execute(query, (weight_out, cost_price, repair_id))
                conn.commit()
                logging.info(f"Réparation {repair_id} reçue de l'artisan (Prête).")
                return True
        except Exception as e:
            logging.error(f"Erreur réception artisan réparation {repair_id}: {e}")
            return False

    def deliver_to_client(self, repair_id: int) -> bool:
        """
        Marque la réparation comme livrée au client (Terminée).
        Status -> Delivered.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET status = 'Delivered'
                    WHERE id = %s
                """
                cursor.execute(query, (repair_id,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur livraison réparation {repair_id}: {e}")
            return False

    def update_repair_info(self, repair_id: int, description: str, client_price: float, delivery_date: datetime) -> bool:
        """
        Mise à jour simple des infos (Description, Prix Client, Date prévue).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET item_description = %s, client_price = %s, delivery_date = %s
                    WHERE id = %s
                """
                cursor.execute(query, (description, client_price, delivery_date, repair_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur update info réparation {repair_id}: {e}")
            return False

    def delete_repair(self, repair_id: int) -> bool:
        """Supprime une fiche de réparation."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM Repairs WHERE id = %s", (repair_id,))
                conn.commit()
                logging.info(f"Réparation {repair_id} supprimée.")
                return True
        except Exception as e:
            logging.error(f"Erreur suppression réparation {repair_id}: {e}")
            return False

    def get_all_repairs(self, status_filter: str = None) -> List[Dict]:
        """
        Récupère la liste des réparations.
        Optionnel : Filtrer par statut ('Active' pour tout sauf Delivered/Cancelled).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT r.*, s.name as artisan_name
                    FROM Repairs r
                    LEFT JOIN Suppliers s ON r.artisan_id = s.id
                    WHERE 1=1
                """
                params = []
                
                if status_filter == 'Active':
                    query += " AND r.status NOT IN ('Delivered', 'Cancelled')"
                elif status_filter:
                    query += " AND r.status = %s"
                    params.append(status_filter)
                
                query += " ORDER BY r.received_date DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur liste réparations : {e}")
            return []
            
    def get_repair_by_id(self, repair_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT r.*, s.name as artisan_name
                    FROM Repairs r
                    LEFT JOIN Suppliers s ON r.artisan_id = s.id
                    WHERE r.id = %s
                """
                cursor.execute(query, (repair_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur get réparation {repair_id}: {e}")
            return None