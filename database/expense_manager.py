# database/expense_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime

class ExpenseManager:
    """
    Gère les dépenses et sorties d'argent (Table Expenses).
    Permet de distinguer les frais opérationnels (électricité, repas) 
    des retraits personnels (Masrouf) et de la Zakat.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_expense(self, amount: float, category: str, 
                    description: str = "", 
                    expense_type: str = 'OPERATIONAL', 
                    beneficiary_name: str = None) -> Optional[int]:
        """
        Enregistre une nouvelle dépense.
        
        Args:
            amount: Montant en DZD.
            category: Catégorie (ex: 'Transport', 'Loyer', 'Maison').
            expense_type: 'OPERATIONAL' (Frais magasin), 'PERSONAL_DRAWING' (Masrouf), 'ZAKAT'.
            beneficiary_name: Obligatoire si PERSONAL_DRAWING (ex: 'Soheib', 'Père').
        """
        # Validation du type
        valid_types = ['OPERATIONAL', 'PERSONAL_DRAWING', 'ZAKAT']
        if expense_type not in valid_types:
            logging.error(f"Type de dépense invalide: {expense_type}")
            return None

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Expenses 
                    (expense_date, category, amount, description, expense_type, beneficiary_name)
                    VALUES (NOW(), %s, %s, %s, %s, %s)
                """
                params = (category, amount, description, expense_type, beneficiary_name)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Dépense de {amount} ({expense_type}) ajoutée. ID: {new_id}")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur ajout dépense : {e}")
            return None

    def delete_expense(self, expense_id: int) -> bool:
        """Supprime une dépense (Correction)."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM Expenses WHERE id = %s", (expense_id,))
                conn.commit()
                logging.info(f"Dépense {expense_id} supprimée.")
                return True
        except Exception as e:
            logging.error(f"Erreur suppression dépense {expense_id}: {e}")
            return False

    def update_expense(self, expense_id: int, amount: float, category: str, description: str, expense_type: str, beneficiary_name: str) -> bool:
        """Met à jour une dépense existante."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Expenses 
                    SET amount = %s, category = %s, description = %s, 
                        expense_type = %s, beneficiary_name = %s
                    WHERE id = %s
                """
                cursor.execute(query, (amount, category, description, expense_type, beneficiary_name, expense_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur modification dépense {expense_id}: {e}")
            return False

    def get_expenses_history(self, start_date=None, end_date=None, expense_type=None) -> List[Dict]:
        """
        Récupère l'historique des dépenses avec filtres.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = "SELECT * FROM Expenses WHERE 1=1"
                params = []
                
                if start_date and end_date:
                    query += " AND expense_date BETWEEN %s AND %s"
                    params.append(start_date)
                    params.append(end_date)
                
                if expense_type and expense_type != "All":
                    query += " AND expense_type = %s"
                    params.append(expense_type)
                
                query += " ORDER BY expense_date DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique dépenses : {e}")
            return []

    def get_total_expenses_by_type(self, start_date, end_date) -> Dict[str, float]:
        """
        Récupère les totaux groupés par type (Utile pour le Dashboard).
        Retourne : {'OPERATIONAL': 50000, 'PERSONAL_DRAWING': 20000, ...}
        """
        totals = {'OPERATIONAL': 0.0, 'PERSONAL_DRAWING': 0.0, 'ZAKAT': 0.0}
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    SELECT expense_type, SUM(amount) 
                    FROM Expenses 
                    WHERE expense_date BETWEEN %s AND %s
                    GROUP BY expense_type
                """
                cursor.execute(query, (start_date, end_date))
                rows = cursor.fetchall()
                
                for row in rows:
                    if row[0] in totals:
                        totals[row[0]] = float(row[1])
                
                return totals
        except Exception as e:
            logging.error(f"Erreur totaux dépenses : {e}")
            return totals