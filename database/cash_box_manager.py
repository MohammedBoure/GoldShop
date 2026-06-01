# database/managers/cash_box_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime
from decimal import Decimal

from .system_logger import log_methods 
from .versement_operations import (
    CREDIT_CLIENT,
    FACTURE_VENTE,
    VERSEMENT_LIBRE,
    VERSEMENT_PRODUIT,
)


CLIENT_COMMAND = "CLIENT_COMMAND"


CLIENT_OPERATION_ALIASES = {
    "FACTURE": FACTURE_VENTE,
    "FACTURE_VENTE": FACTURE_VENTE,
    "SALE": FACTURE_VENTE,
    "LIBRE": VERSEMENT_LIBRE,
    "VERSEMENT_LIBRE": VERSEMENT_LIBRE,
    "FREE_DEPOSIT": VERSEMENT_LIBRE,
    "ACOMPTE_PRODUIT": VERSEMENT_PRODUIT,
    "PAIEMENT_FACTURE": VERSEMENT_PRODUIT,
    "VERSEMENT_PRODUIT": VERSEMENT_PRODUIT,
    "CREDIT_CLIENT": CREDIT_CLIENT,
    "LEGACY_CLIENT_CREDIT": CREDIT_CLIENT,
    "CREDIT_CLIENT_PAYMENT": CREDIT_CLIENT,
    "CLIENT_COMMAND": CLIENT_COMMAND,
    "COMMANDE_CLIENT": CLIENT_COMMAND,
    "COMMAND": CLIENT_COMMAND,
}


DEFAULT_CLIENT_OPERATION_BY_TRANSACTION = {
    "SALE": FACTURE_VENTE,
    "DEBT_PAYMENT": VERSEMENT_PRODUIT,
    "VERSEMENT_LIBRE": VERSEMENT_LIBRE,
    "FREE_DEPOSIT": VERSEMENT_LIBRE,
    "VERSEMENT_PRODUIT": VERSEMENT_PRODUIT,
    "ACOMPTE_PRODUIT": VERSEMENT_PRODUIT,
    "PAIEMENT_FACTURE": VERSEMENT_PRODUIT,
    "CREDIT_CLIENT": CREDIT_CLIENT,
    "LEGACY_CLIENT_CREDIT": CREDIT_CLIENT,
    "CREDIT_CLIENT_PAYMENT": CREDIT_CLIENT,
    "CLIENT_COMMAND": CLIENT_COMMAND,
    "CLIENT_COMMAND_PAYMENT": CLIENT_COMMAND,
    "COMMANDE_CLIENT": CLIENT_COMMAND,
}


@log_methods("CashBoxManager")
class CashBoxManager:
    """
    Gestionnaire avancé de la trésorerie (Multi-Devises & Multi-Emplacements).
    Gère la table 'MoneyTransactions'.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    @staticmethod
    def _normalize_client_operation_type(client_operation_type: str = None) -> Optional[str]:
        if client_operation_type is None:
            return None
        normalized = str(client_operation_type).strip().upper()
        if not normalized:
            return None
        return CLIENT_OPERATION_ALIASES.get(normalized, client_operation_type)

    @classmethod
    def _classify_client_operation_type(cls,
                                        transaction_type: str,
                                        client_operation_type: str = None) -> Optional[str]:
        """
        Classify the cash movement only. Receipt numbers are reserved by the
        client payment managers, never by MoneyTransactions.
        """
        explicit_type = cls._normalize_client_operation_type(client_operation_type)
        if explicit_type:
            return explicit_type

        normalized_transaction_type = str(transaction_type or "").strip().upper()
        return DEFAULT_CLIENT_OPERATION_BY_TRANSACTION.get(normalized_transaction_type)

    def add_transaction(self, 
                        location_id: int,
                        currency_id: int,
                        amount: float,
                        transaction_type: str,
                        description: str,
                        session_id: int = None,
                        related_sale_id: int = None,
                        related_payment_id: int = None,
                        related_client_versement_id: int = None,
                        related_client_versement_payment_id: int = None,
                        related_client_command_id: int = None,
                        related_client_command_payment_id: int = None,
                        related_expense_id: int = None,
                        related_supplier_transaction_id: int = None,
                        transfer_related_id: int = None,
                        client_id: int = None,
                        client_operation_type: str = None) -> Optional[int]: # 🟢 تمت إضافة client_id هنا
        """
        Enregistre une transaction financière.
        NOTE: 'amount' doit être POSITIF pour les entrées, NÉGATIF pour les sorties.
        """
        try:
            client_operation_type = self._classify_client_operation_type(
                transaction_type,
                client_operation_type,
            )
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # 🟢 تمت إضافة client_id إلى الاستعلام
                query = """
                    INSERT INTO MoneyTransactions 
                    (transaction_date, location_id, currency_id, amount, transaction_type, client_operation_type,
                     description, session_id, related_sale_id, related_payment_id,
                     related_client_versement_id, related_client_versement_payment_id,
                     related_client_command_id, related_client_command_payment_id,
                     related_expense_id, related_supplier_transaction_id, transfer_related_id, client_id)
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                params = (location_id, currency_id, amount, transaction_type, 
                          client_operation_type, description, session_id, related_sale_id, related_payment_id,
                          related_client_versement_id, related_client_versement_payment_id,
                          related_client_command_id, related_client_command_payment_id,
                          related_expense_id, related_supplier_transaction_id, transfer_related_id, client_id)
                
                cursor.execute(query, params)
                trans_id = cursor.lastrowid
                conn.commit()
                
                logging.info(f"💰 Transaction [{transaction_type}] Loc:{location_id} Cur:{currency_id} Amt:{amount} Client:{client_id}")
                return trans_id

        except mysql.connector.Error as e:
            logging.error(f"❌ Erreur transaction financière : {e}")
            return None

    def get_balance(self, location_id: int, currency_id: int) -> float:
        """
        Récupère le solde actuel d'un emplacement pour une devise donnée.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    SELECT COALESCE(SUM(amount), 0)
                    FROM MoneyTransactions
                    WHERE location_id = %s AND currency_id = %s
                """
                cursor.execute(query, (location_id, currency_id))
                result = cursor.fetchone()
                return float(result[0]) if result else 0.0
        except Exception as e:
            logging.error(f"Erreur calcul solde : {e}")
            return 0.0
    
    def get_current_balance(self, location_id: int = 2, currency_id: int = 1) -> float:
        """
        Wrapper pour compatibilité avec l'ancien code.
        Par défaut: Caisse 01 (ID 2) et DZD (ID 1).
        """
        return self.get_balance(location_id, currency_id)

    def get_daily_summary(self, date_obj, location_id: int = None, currency_id: int = 1) -> Dict:
        """
        Récupère le résumé journalier (Entrées/Sorties) pour une date donnée.
        Par défaut pour la devise DZD (1).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as total_in,
                        COALESCE(SUM(CASE WHEN amount < 0 THEN amount ELSE 0 END), 0) as total_out
                    FROM MoneyTransactions
                    WHERE DATE(transaction_date) = %s AND currency_id = %s
                """
                params = [date_obj, currency_id]
                
                if location_id:
                    query += " AND location_id = %s"
                    params.append(location_id)
                
                cursor.execute(query, tuple(params))
                result = cursor.fetchone()
                
                total_in = float(result['total_in'] or 0)
                total_out = abs(float(result['total_out'] or 0)) 
                
                return {
                    'total_in': total_in,
                    'total_out': total_out,
                    'net': total_in - total_out
                }
        except Exception as e:
            logging.error(f"Erreur résumé journalier : {e}")
            return {'total_in': 0.0, 'total_out': 0.0, 'net': 0.0}

    def get_transactions(self, start_date=None, end_date=None, limit=100, location_id=None) -> List[Dict]:
        """
        Historique détaillé des transactions avec le nom du client s'il existe.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 🟢 تم إضافة ربط (LEFT JOIN) بجدول العملاء لجلب اسم العميل في السجل
                query = """
                    SELECT mt.*, c.code as currency_code, loc.name as location_name,
                           cl.name as client_name
                    FROM MoneyTransactions mt
                    JOIN Currencies c ON mt.currency_id = c.id
                    JOIN TreasuryLocations loc ON mt.location_id = loc.id
                    LEFT JOIN Clients cl ON mt.client_id = cl.id
                    WHERE 1=1
                """
                params = []

                if location_id:
                    query += " AND mt.location_id = %s"
                    params.append(location_id)

                if start_date and end_date:
                    query += " AND DATE(mt.transaction_date) >= %s AND DATE(mt.transaction_date) <= %s"
                    params.append(start_date)
                    params.append(end_date)
                
                query += " ORDER BY mt.transaction_date DESC LIMIT %s"
                params.append(limit)

                cursor.execute(query, tuple(params))
                results = cursor.fetchall()
                for row in results:
                    row['type'] = 'IN' if row['amount'] > 0 else 'OUT'
                return results
                
        except Exception as e:
            logging.error(f"Erreur historique : {e}")
            return []
    
    def get_history(self, location_id=None, currency_id=None, start_date=None, end_date=None, limit=100):
        """Alias pour get_transactions avec filtrage devise"""
        return self.get_transactions(start_date, end_date, limit, location_id)

    # --- WRAPPERS (Helpers pour faciliter l'usage) ---

    def register_sale(self, location_id: int, currency_id: int, amount: float, sale_id: int, client_id: int = None):
        """Encaissement Vente (Montant POSITIF)"""
        return self.add_transaction(
            location_id, currency_id, abs(amount), 'SALE', 
            f"Vente #{sale_id}", related_sale_id=sale_id, client_id=client_id,
            client_operation_type=FACTURE_VENTE
        )
        
    def register_sale_cash(self, sale_id: int, amount: float, client_id: int = None):
        """Wrapper compatible legacy (DZD, Caisse Default)"""
        return self.register_sale(2, 1, amount, sale_id, client_id=client_id)

    def register_payment_in(self, location_id: int, currency_id: int, amount: float, 
                            client_name: str, payment_id: int, client_id: int = None):
        """Encaissement dette client (Montant POSITIF)"""
        return self.add_transaction(
            location_id, currency_id, abs(amount), 'DEBT_PAYMENT', 
            f"Paiement Client: {client_name}", related_payment_id=payment_id, client_id=client_id,
            client_operation_type=VERSEMENT_PRODUIT
        )

    def register_versement_payment(self, location_id: int, currency_id: int, amount: float,
                                   versement_id: int, versement_payment_id: int,
                                   client_id: int = None,
                                   client_operation_type: str = VERSEMENT_PRODUIT):
        """Encaissement d'un PAIEMENT_VERSEMENT sans reserver de numero document."""
        return self.add_transaction(
            location_id,
            currency_id,
            abs(amount),
            'VERSEMENT_PAYMENT',
            f"Paiement versement #{versement_id}",
            related_client_versement_id=versement_id,
            related_client_versement_payment_id=versement_payment_id,
            client_id=client_id,
            client_operation_type=client_operation_type,
        )

    def register_client_command_payment(self, location_id: int, currency_id: int, amount: float,
                                        command_id: int, command_payment_id: int,
                                        client_id: int = None):
        """Encaissement d'un paiement de commande client."""
        return self.add_transaction(
            location_id,
            currency_id,
            abs(amount),
            'CLIENT_COMMAND_PAYMENT',
            f"Paiement commande client #{command_id}",
            related_client_command_id=command_id,
            related_client_command_payment_id=command_payment_id,
            client_id=client_id,
            client_operation_type=CLIENT_COMMAND,
        )

    def register_expense(self, location_id: int, currency_id: int, amount: float, 
                         category: str, expense_id: int):
        """Décaissement Dépense (Montant NÉGATIF automatiquement)"""
        return self.add_transaction(
            location_id, currency_id, -abs(amount), 'EXPENSE', 
            f"Dépense: {category}", related_expense_id=expense_id
        )
        
    def register_expense_out(self, expense_id: int, amount: float, category: str):
        """Wrapper compatible legacy"""
        return self.register_expense(2, 1, amount, category, expense_id)

    def register_supplier_payment(self, location_id: int, currency_id: int, amount: float, 
                                  supplier_name: str, trans_id: int):
        """Décaissement Fournisseur (Montant NÉGATIF automatiquement)"""
        return self.add_transaction(
            location_id, currency_id, -abs(amount), 'SUPPLIER_PAYMENT', 
            f"Paiement Fournisseur: {supplier_name}", related_supplier_transaction_id=trans_id
        )
    
    def get_treasury_status(self) -> List[Dict]:
        """
        جلب ملخص شامل لكل مواقع الخزينة (صناديق وخزنات) مع أرصدتها بكل العملات.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                cursor.execute("SELECT id, name, type FROM TreasuryLocations WHERE is_active=1")
                locations = cursor.fetchall()
                
                cursor.execute("SELECT id, code, symbol FROM Currencies")
                currencies = {c['id']: c for c in cursor.fetchall()}
                
                result = []
                for loc in locations:
                    loc_data = {
                        'id': loc['id'],
                        'name': loc['name'],
                        'type': loc['type'],
                        'balances': {} 
                    }
                    
                    for curr_id, curr_info in currencies.items():
                        query_bal = """
                            SELECT COALESCE(SUM(amount), 0) as balance 
                            FROM MoneyTransactions 
                            WHERE location_id = %s AND currency_id = %s
                        """
                        cursor.execute(query_bal, (loc['id'], curr_id))
                        res = cursor.fetchone()
                        balance = float(res['balance'])
                        loc_data['balances'][curr_info['code']] = balance
                    
                    result.append(loc_data)
                    
                return result
        except Exception as e:
            logging.error(f"❌ خطأ في جلب حالة الخزينة: {e}")
            return []

    def transfer_funds(self, from_loc_id: int, to_loc_id: int, currency_id: int, 
                       amount: float, description: str, user_id: int) -> bool:
        """
        تحويل الأموال من موقع لآخر (مثلاً من الخزنة للصندوق).
        """
        if amount <= 0: return False
        
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                query_out = """
                    INSERT INTO MoneyTransactions 
                    (transaction_date, location_id, currency_id, amount, transaction_type, description)
                    VALUES (NOW(), %s, %s, %s, 'TRANSFER_OUT', %s)
                """
                desc_out = f"Transfert vers Loc#{to_loc_id}: {description}"
                cursor.execute(query_out, (from_loc_id, currency_id, -amount, desc_out))
                out_id = cursor.lastrowid
                
                query_in = """
                    INSERT INTO MoneyTransactions 
                    (transaction_date, location_id, currency_id, amount, transaction_type, description, transfer_related_id)
                    VALUES (NOW(), %s, %s, %s, 'TRANSFER_IN', %s, %s)
                """
                desc_in = f"Reçu de Loc#{from_loc_id}: {description}"
                cursor.execute(query_in, (to_loc_id, currency_id, amount, desc_in, out_id))
                in_id = cursor.lastrowid
                
                cursor.execute("UPDATE MoneyTransactions SET transfer_related_id=%s WHERE id=%s", (in_id, out_id))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"❌ خطأ في التحويل: {e}")
            return False
        

    def process_batch_transfer(self, transfer_list, user_id, notes=""):
        """
        تنفيذ مجموعة تحويلات دفعة واحدة (Batch Transfer) في معاملة واحدة.
        """
        conn = None
        cursor = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()

            for item in transfer_list:
                from_loc = item['from_id']
                to_loc = item['to_id']
                curr_id = item['currency_id']
                amount = float(item['amount'])
                
                query_out = """
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'TRANSFER_OUT', %s, NOW())
                """
                desc_out = f"Transfert VERS loc #{to_loc}. {notes}"
                cursor.execute(query_out, (from_loc, curr_id, -abs(amount), desc_out))
                id_out = cursor.lastrowid

                query_in = """
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, transaction_date, transfer_related_id)
                    VALUES (%s, %s, %s, 'TRANSFER_IN', %s, NOW(), %s)
                """
                desc_in = f"Transfert DEPUIS loc #{from_loc}. {notes}"
                cursor.execute(query_in, (to_loc, curr_id, abs(amount), desc_in, id_out))
                id_in = cursor.lastrowid
                
                cursor.execute("UPDATE MoneyTransactions SET transfer_related_id = %s WHERE id = %s", (id_in, id_out))

            conn.commit()
            logging.info(f"✅ Transfert en lot effectué par user {user_id}")
            return True, "Transfert en lot effectué avec succès."

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"❌ Erreur Batch Transfer: {e}")
            return False, f"Erreur: {e}"
        finally:
            if cursor: cursor.close()
            if conn: conn.close()
