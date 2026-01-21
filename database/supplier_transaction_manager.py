# database/supplier_transaction_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal

class SupplierTransactionManager:
    """
    Gère les transactions financières et or avec les fournisseurs.
    Responsable de la conversion automatique des poids selon le titre du métal (Purity Conversion).
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def _get_metal_purity(self, cursor, metal_id: int) -> float:
        """Helper pour récupérer la valeur de pureté d'un métal."""
        cursor.execute("SELECT purity_value FROM MetalTypes WHERE id = %s", (metal_id,))
        result = cursor.fetchone()
        return float(result[0]) if result else 0.0

    def _calculate_converted_weight(self, cursor, supplier_id: int, raw_weight: float, raw_metal_id: int) -> float:
        """
        Calcule le poids comptable (Accounted Weight) basé sur le métal de base du fournisseur.
        Formule : (Poids Brut * Pureté Brute) / Pureté Base Fournisseur
        """
        if raw_weight == 0 or not raw_metal_id:
            return 0.0

        # 1. Récupérer le métal de base du fournisseur
        cursor.execute("SELECT base_metal_type_id FROM Suppliers WHERE id = %s", (supplier_id,))
        supplier_res = cursor.fetchone()
        if not supplier_res or not supplier_res[0]:
            logging.warning(f"Le fournisseur {supplier_id} n'a pas de métal de base configuré. Pas de conversion.")
            return raw_weight # Fallback

        base_metal_id = supplier_res[0]

        # 2. Récupérer les puretés
        raw_purity = self._get_metal_purity(cursor, raw_metal_id)
        base_purity = self._get_metal_purity(cursor, base_metal_id)

        if base_purity == 0:
            return raw_weight

        # 3. Calculer
        converted = (raw_weight * raw_purity) / base_purity
        return round(converted, 3)

    def add_transaction(self, supplier_id: int, trans_type: str, 
                        description: str = "",
                        amount_debit: float = 0.0, amount_credit: float = 0.0,
                        raw_weight: float = 0.0, raw_metal_type_id: int = None) -> Optional[int]:
        """
        Enregistre une transaction générique (Achat, Paiement, Retour...).
        Calcule automatiquement les poids comptables (Accounted Weight).
        """
        # Validation du type
        valid_types = [
            'PURCHASE_GOODS', 'PAYMENT_CASH', 'PAYMENT_GOLD', 
            'RETURN_GOODS', 'LABOR_COST', 'FINANCIAL_LOAN', 'LOAN_REPAYMENT'
        ]
        if trans_type not in valid_types:
            logging.error(f"Type de transaction invalide: {trans_type}")
            return None

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()

                # 1. Calculer la conversion de l'or si nécessaire
                accounted_debit = 0.0
                accounted_credit = 0.0
                
                # Si c'est un paiement en or (C'est un DEBIT pour nous en poids)
                if trans_type == 'PAYMENT_GOLD' and raw_weight > 0:
                    converted = self._calculate_converted_weight(cursor, supplier_id, raw_weight, raw_metal_type_id)
                    accounted_debit = converted
                
                # Si c'est un achat ou un retour (C'est un CREDIT ou DEBIT selon le cas)
                elif trans_type in ['PURCHASE_GOODS', 'RETURN_GOODS'] and raw_weight > 0:
                    converted = self._calculate_converted_weight(cursor, supplier_id, raw_weight, raw_metal_type_id)
                    if trans_type == 'PURCHASE_GOODS':
                        accounted_credit = converted # On doit ce poids
                    else:
                        accounted_debit = converted  # On rend ce poids (donc on le doit moins)

                # 2. Insertion
                query = """
                    INSERT INTO SupplierTransactions 
                    (supplier_id, type, description, 
                     amount_debit, amount_credit, 
                     raw_weight, raw_metal_type_id, 
                     accounted_weight_debit, accounted_weight_credit)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                params = (
                    supplier_id, trans_type, description,
                    amount_debit, amount_credit,
                    raw_weight, raw_metal_type_id,
                    accounted_debit, accounted_credit
                )
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Transaction {trans_type} ajoutée pour Fournisseur {supplier_id} (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur transaction fournisseur : {e}")
            return None

    # --- Wrappers simplifiés pour l'UI ---

    def record_purchase(self, supplier_id: int, total_cost: float, weight: float, metal_type_id: int, description: str):
        """Achat de marchandise (Augmente la dette Or et Argent)."""
        return self.add_transaction(
            supplier_id, 'PURCHASE_GOODS', description,
            amount_credit=total_cost, # On doit l'argent
            raw_weight=weight, raw_metal_type_id=metal_type_id
        )

    def record_payment_cash(self, supplier_id: int, amount: float, description: str):
        """Paiement Espèces (Diminue la dette Argent)."""
        return self.add_transaction(
            supplier_id, 'PAYMENT_CASH', description,
            amount_debit=amount # On a payé
        )

    def record_payment_gold(self, supplier_id: int, weight: float, metal_type_id: int, description: str):
        """Paiement en Or/Casse (Diminue la dette Or)."""
        return self.add_transaction(
            supplier_id, 'PAYMENT_GOLD', description,
            raw_weight=weight, raw_metal_type_id=metal_type_id
            # La conversion se fait dans add_transaction pour remplir accounted_weight_debit
        )

    def record_labor_cost(self, supplier_id: int, amount: float, description: str):
        """Frais de façon (Afacon) (Augmente la dette Argent uniquement)."""
        return self.add_transaction(
            supplier_id, 'LABOR_COST', description,
            amount_credit=amount
        )

    # --- Lecture et Historique ---

    def get_supplier_history(self, supplier_id: int) -> List[Dict]:
        """Récupère l'historique complet d'un fournisseur."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT t.*, mt.name as metal_name
                    FROM SupplierTransactions t
                    LEFT JOIN MetalTypes mt ON t.raw_metal_type_id = mt.id
                    WHERE t.supplier_id = %s
                    ORDER BY t.transaction_date DESC
                """
                cursor.execute(query, (supplier_id,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique fournisseur {supplier_id}: {e}")
            return []

    def delete_transaction(self, trans_id: int) -> bool:
        """Supprime une transaction (Correction d'erreur)."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM SupplierTransactions WHERE id = %s", (trans_id,))
                conn.commit()
                logging.info(f"Transaction {trans_id} supprimée.")
                return True
        except Exception as e:
            logging.error(f"Erreur suppression transaction {trans_id}: {e}")
            return False