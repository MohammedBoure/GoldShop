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
        Supprime un paiement et ajuste automatiquement la facture (Sales) et le stock (Inventory)
        de manière proportionnelle, en annulant uniquement le poids de cette transaction.
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. جلب تفاصيل الدفعة قبل حذفها
            cursor.execute("SELECT * FROM ClientPayments WHERE id = %s FOR UPDATE", (payment_id,))
            payment = cursor.fetchone()
            
            if not payment:
                conn.rollback()
                return False

            amount_to_remove = float(payment['amount'])
            notes = payment['notes'] or ""

            # 2. استخراج رقم الفاتورة المرتبطة إن وجدت (من الملاحظات)
            import re
            match = re.search(r"Vente #(\d+)", notes)
            if match:
                sale_id = int(match.group(1))

                # 3. تحديث الفاتورة بدقة تامة
                cursor.execute("SELECT id, final_amount, paid_amount, total_weight FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
                sale = cursor.fetchone()

                if sale:
                    final_amount = float(sale['final_amount'] or 0)
                    old_paid_amount = float(sale['paid_amount'] or 0)
                    total_weight = float(sale['total_weight'] or 0)
                    
                    # إنقاص المبلغ المالي
                    new_paid_amount = max(0.0, old_paid_amount - amount_to_remove)
                    
                    # إعادة حساب الوزن: نخصم الوزن الموازي لهذه الدفعة فقط
                    ratio = new_paid_amount / final_amount if final_amount > 0 else 0.0
                    ratio = min(1.0, max(0.0, ratio))
                    
                    new_paid_weight = round(total_weight * ratio, 3)
                    new_remaining_weight = max(0.0, round(total_weight - new_paid_weight, 3))
                    
                    new_status = 'Unpaid' if new_paid_amount <= 0.01 else 'Partial'

                    cursor.execute("""
                        UPDATE Sales 
                        SET paid_amount = %s, payment_status = %s, paid_weight = %s, remaining_weight = %s
                        WHERE id = %s
                    """, (new_paid_amount, new_status, new_paid_weight, new_remaining_weight, sale_id))

                    # 4. تحديث الأوزان المحجوزة في المخزون (Inventory)
                    cursor.execute("SELECT inventory_id, sold_weight FROM SaleItems WHERE sale_id = %s", (sale_id,))
                    for s_item in cursor.fetchall():
                        inv_id = s_item['inventory_id']
                        i_weight = float(s_item['sold_weight'])
                        
                        i_paid_w = i_weight * ratio
                        i_rem_w = max(0.0, i_weight - i_paid_w)
                        
                        cursor.execute("""
                            UPDATE Inventory 
                            SET remaining_weight = CASE WHEN weight IS NOT NULL THEN LEAST(weight, %s) ELSE %s END,
                                status = CASE WHEN %s <= 0.005 THEN 'Sold' ELSE 'Partially_Sold' END
                            WHERE id = %s AND status != 'Available'
                        """, (i_rem_w, i_rem_w, i_rem_w, inv_id))

            # 5. أخيراً، حذف الدفعة
            cursor.execute("DELETE FROM ClientPayments WHERE id = %s", (payment_id,))

            conn.commit()
            logging.info(f"Paiement {payment_id} annulé. Les soldes de la vente ont été mis à jour.")
            return True

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur suppression paiement {payment_id}: {e}")
            return False
        finally:
            if conn: conn.close()