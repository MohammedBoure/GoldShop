# database/managers/client_manager.py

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
        """Ajoute un nouveau client."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Clients (name, phone, address, notes)
                    VALUES (%s, %s, %s, %s)
                """
                cursor.execute(query, (name, phone, address, notes))
                conn.commit()
                return cursor.lastrowid
        except mysql.connector.Error as e:
            logging.error(f"Erreur ajout client: {e}")
            return None

    def update_client(self, client_id: int, name: str, phone: str = None, address: str = None, notes: str = None) -> bool:
        """Met à jour les informations d'un client."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Clients SET name=%s, phone=%s, address=%s, notes=%s WHERE id=%s
                """
                cursor.execute(query, (name, phone, address, notes, client_id))
                conn.commit()
                return True
        except mysql.connector.Error as e:
            logging.error(f"Erreur update client: {e}")
            return False

    def delete_client(self, client_id: int) -> bool:
        """Supprime un client si pas de dettes."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM Sales WHERE client_id = %s", (client_id,))
                if cursor.fetchone()[0] > 0: return False
                cursor.execute("DELETE FROM Clients WHERE id = %s", (client_id,))
                conn.commit()
                return True
        except mysql.connector.Error as e:
            logging.error(f"Erreur delete client: {e}")
            return False

    def get_all_clients(self) -> List[Dict]:
        """Récupère tous les clients."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Clients ORDER BY name ASC")
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur get clients: {e}")
            return []

    def get_client_total_debt(self, client_id: int) -> float:
        """Calcule la dette totale restante."""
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
            logging.error(f"Erreur calcul dette: {e}")
            return 0.0

    # =========================================================================
    #  NOUVEAU: Gestion des Paiements (تسديد الديون)
    # =========================================================================
    def add_payment(self, client_id: int, amount: float, notes: str = "") -> bool:
        """
        تسجيل دفعة من الزبون وتوزيعها على الفواتير القديمة.
        1. إضافة سجل في ClientPayments.
        2. إضافة المبلغ للصندوق (CashBox).
        3. توزيع المبلغ لغلق الفواتير القديمة (FIFO).
        """
        if amount <= 0: return False
        
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. تسجيل الدفعة
                cursor.execute("""
                    INSERT INTO ClientPayments (client_id, amount, notes, payment_date)
                    VALUES (%s, %s, %s, NOW())
                """, (client_id, amount, notes))
                payment_id = cursor.lastrowid

                # 2. تسجيل دخول المال للصندوق
                # نجلب اسم العميل للوصف
                cursor.execute("SELECT name FROM Clients WHERE id=%s", (client_id,))
                c_name = cursor.fetchone()[0]
                
                cursor.execute("""
                    INSERT INTO CashBox (type, amount, description, transaction_date, related_payment_id)
                    VALUES ('IN', %s, %s, NOW(), %s)
                """, (amount, f"Paiement Client: {c_name}", payment_id))

                # 3. توزيع المبلغ على الفواتير غير المدفوعة (الأقدم فالأحدث)
                # نجلب الفواتير التي فيها دين
                cursor.execute("""
                    SELECT id, final_amount, paid_amount 
                    FROM Sales 
                    WHERE client_id = %s AND payment_status != 'Paid'
                    ORDER BY sale_date ASC
                """, (client_id,))
                
                unpaid_sales = cursor.fetchall()
                remaining_payment = amount

                for sale in unpaid_sales:
                    if remaining_payment <= 0: break
                    
                    sale_id = sale[0]
                    total_bill = float(sale[1])
                    already_paid = float(sale[2])
                    debt_on_bill = total_bill - already_paid
                    
                    # كم سندفع في هذه الفاتورة؟
                    to_pay = min(remaining_payment, debt_on_bill)
                    
                    new_paid = already_paid + to_pay
                    new_status = 'Paid' if new_paid >= total_bill else 'Partial'
                    
                    # تحديث الفاتورة
                    cursor.execute("""
                        UPDATE Sales 
                        SET paid_amount = %s, payment_status = %s 
                        WHERE id = %s
                    """, (new_paid, new_status, sale_id))
                    
                    remaining_payment -= to_pay

                conn.commit()
                logging.info(f"Paiement de {amount} DA enregistré pour le client {client_id}")
                return True

        except Exception as e:
            logging.error(f"Erreur lors du paiement client: {e}")
            return False