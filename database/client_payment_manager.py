# database/client_payment_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime

class ClientPaymentManager:
    """
    Gère l'historique des paiements des clients (Table ClientPayments).
    Utilisé principalement pour consulter l'historique ou ajouter des paiements
    généraux (Acomptes libres) non liés spécifiquement à une vente lors de la saisie.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_payment(self, client_id: int, amount: float, notes: str = "") -> Optional[int]:
        """
        Enregistre un paiement simple (ex: Acompte global ou régularisation).
        Note: Pour payer une vente spécifique, il vaut mieux passer par SalesManager.add_payment
        pour que le statut de la vente se mette à jour.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO ClientPayments (client_id, payment_date, amount, notes)
                    VALUES (%s, NOW(), %s, %s)
                """
                cursor.execute(query, (client_id, amount, notes))
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Paiement de {amount} ajouté pour le client {client_id} (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur lors de l'ajout du paiement pour le client {client_id}: {e}")
            return None

    def get_payments_by_client(self, client_id: int) -> List[Dict]:
        """
        Récupère tout l'historique des paiements d'un client.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT * FROM ClientPayments 
                    WHERE client_id = %s 
                    ORDER BY payment_date DESC
                """
                cursor.execute(query, (client_id,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur récupération paiements client {client_id}: {e}")
            return []

    def get_all_payments_history(self, start_date=None, end_date=None) -> List[Dict]:
        """
        Récupère l'historique global des paiements (Tous les clients).
        Utile pour le journal de caisse (Recettes).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT cp.*, c.name as client_name
                    FROM ClientPayments cp
                    JOIN Clients c ON cp.client_id = c.id
                    WHERE 1=1
                """
                params = []
                if start_date and end_date:
                    query += " AND cp.payment_date BETWEEN %s AND %s"
                    params.append(start_date)
                    params.append(end_date)
                
                query += " ORDER BY cp.payment_date DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique global paiements: {e}")
            return []

    def delete_payment(self, payment_id: int) -> bool:
        """
        Supprime un paiement (Correction d'erreur).
        ATTENTION : Cela n'ajuste pas automatiquement le 'paid_amount' dans la table Sales
        si ce paiement était lié à une vente. À utiliser avec précaution (Admin only).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "DELETE FROM ClientPayments WHERE id = %s"
                cursor.execute(query, (payment_id,))
                conn.commit()
                logging.info(f"Paiement {payment_id} supprimé.")
                return True
        except Exception as e:
            logging.error(f"Erreur suppression paiement {payment_id}: {e}")
            return False