# database/cash_box_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime

class CashBoxManager:
    """
    Gère le flux de trésorerie physique (Caisse).
    Enregistre toutes les entrées (Ventes, Apports) et sorties (Achats, Dépenses, Retraits).
    Permet de calculer le solde réel de la caisse à tout moment.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_transaction(self, t_type: str, amount: float, description: str,
                        related_sale_id: int = None,
                        related_payment_id: int = None,
                        related_expense_id: int = None,
                        related_supplier_transaction_id: int = None) -> Optional[int]:
        """
        Enregistre un mouvement de caisse.
        
        Args:
            t_type: 'IN' (Entrée) ou 'OUT' (Sortie).
            amount: Montant en DZD.
            description: Libellé de l'opération.
            related_*: IDs optionnels pour lier l'opération à sa source.
        """
        if t_type not in ['IN', 'OUT']:
            logging.error(f"Type de transaction caisse invalide: {t_type}")
            return None

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO CashBox 
                    (transaction_date, type, amount, description, 
                     related_sale_id, related_payment_id, 
                     related_expense_id, related_supplier_transaction_id)
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s)
                """
                params = (t_type, amount, description, 
                          related_sale_id, related_payment_id, 
                          related_expense_id, related_supplier_transaction_id)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Mouvement Caisse {t_type} : {amount} DZD (ID: {new_id})")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur ajout transaction caisse : {e}")
            return None

    def get_current_balance(self) -> float:
        """
        Calcule le solde actuel de la caisse (Total Entrées - Total Sorties).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    SELECT 
                        SUM(CASE WHEN type = 'IN' THEN amount ELSE 0 END) - 
                        SUM(CASE WHEN type = 'OUT' THEN amount ELSE 0 END)
                    FROM CashBox
                """
                cursor.execute(query)
                result = cursor.fetchone()
                return float(result[0]) if result and result[0] is not None else 0.0
        except Exception as e:
            logging.error(f"Erreur calcul solde caisse : {e}")
            return 0.0

    def get_transactions(self, start_date=None, end_date=None, limit=100) -> List[Dict]:
        """
        Récupère l'historique des mouvements de caisse.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = "SELECT * FROM CashBox WHERE 1=1"
                params = []

                if start_date and end_date:
                    query += " AND transaction_date BETWEEN %s AND %s"
                    params.append(start_date)
                    params.append(end_date)
                
                query += " ORDER BY transaction_date DESC LIMIT %s"
                params.append(limit)

                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique caisse : {e}")
            return []

    def get_daily_summary(self, date_obj) -> Dict:
        """
        Récupère le résumé (Total IN, Total OUT) pour une journée spécifique.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        SUM(CASE WHEN type = 'IN' THEN amount ELSE 0 END) as total_in,
                        SUM(CASE WHEN type = 'OUT' THEN amount ELSE 0 END) as total_out
                    FROM CashBox
                    WHERE DATE(transaction_date) = %s
                """
                cursor.execute(query, (date_obj,))
                result = cursor.fetchone()
                
                return {
                    'total_in': float(result['total_in'] or 0),
                    'total_out': float(result['total_out'] or 0),
                    'net': float(result['total_in'] or 0) - float(result['total_out'] or 0)
                }
        except Exception as e:
            logging.error(f"Erreur résumé journalier : {e}")
            return {'total_in': 0.0, 'total_out': 0.0, 'net': 0.0}

    # --- Wrappers spécifiques pour faciliter l'intégration ---

    def register_sale_cash(self, sale_id: int, amount: float):
        """Helper pour enregistrer une entrée issue d'une vente (Vente Comptant)."""
        return self.add_transaction('IN', amount, f"Vente #{sale_id}", related_sale_id=sale_id)

    def register_payment_in(self, payment_id: int, amount: float, client_name: str):
        """Helper pour enregistrer un paiement client (Dette)."""
        return self.add_transaction('IN', amount, f"Paiement Client: {client_name}", related_payment_id=payment_id)

    def register_expense_out(self, expense_id: int, amount: float, category: str):
        """Helper pour enregistrer une sortie (Dépense)."""
        return self.add_transaction('OUT', amount, f"Dépense: {category}", related_expense_id=expense_id)

    def register_supplier_payment(self, trans_id: int, amount: float, supplier_name: str):
        """Helper pour enregistrer un paiement fournisseur."""
        return self.add_transaction('OUT', amount, f"Paiement Fournisseur: {supplier_name}", related_supplier_transaction_id=trans_id)