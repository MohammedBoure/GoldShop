# database/managers/client_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from .system_logger import log_methods 
from .versement_operations import (
    attach_source_payment_to_operation,
    ensure_client_payment_receipt,
    ensure_versement_operation,
    VERSEMENT_LIBRE,
)

@log_methods("ClientManager")
class ClientManager:
    """
    Gère les opérations pour la table Clients.
    Permet de gérer les coordonnées des clients et de consulter leurs dettes (Dinar et Or séparés).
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
                
                # حذف الأرصدة الافتتاحية إن وجدت
                cursor.execute("DELETE FROM PartnerInitialBalances WHERE partner_id = %s AND partner_type = 'CLIENT'", (client_id,))
                # حذف الزبون
                cursor.execute("DELETE FROM Clients WHERE id = %s", (client_id,))
                
                conn.commit()
                return True
        except mysql.connector.Error as e:
            logging.error(f"Erreur delete client: {e}")
            return False


    def get_client_total_debt(self, client_id: int) -> float:
        """Calcule uniquement la dette en DZD (Façon)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    SELECT 
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=%s AND partner_type='CLIENT' AND currency_id=1), 0) +
                         COALESCE((SELECT SUM(GREATEST(0, total_facon - paid_amount)) FROM Sales WHERE client_id=%s AND payment_status != 'Paid'), 0))
                """
                cursor.execute(query, (client_id, client_id))
                result = cursor.fetchone()
                return float(result[0]) if result and result[0] else 0.0
        except Exception as e:
            logging.error(f"Erreur calcul dette: {e}")
            return 0.0

    # =========================================================================
    #  Gestion des Soldes Unifiés (المعادلات الصحيحة لفصل الذهب عن الدينار)
    # =========================================================================
    
    def get_client_current_balances(self, client_id: int) -> List[Dict]:
        """حساب رصيد الزبون الحالي لكل أصل بدقة متناهية"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        'CURRENCY' as type, 'DZD' as name, 1 as asset_id, 'DA' as symbol,
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=%s AND partner_type='CLIENT' AND currency_id=1), 0) +
                         COALESCE((SELECT SUM(GREATEST(0, total_facon - paid_amount)) FROM Sales WHERE client_id=%s AND payment_status != 'Paid'), 0)) as balance
                    UNION ALL
                    SELECT 
                        'METAL' as type, 'OR' as name, 4 as asset_id, 'g' as symbol,
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=%s AND partner_type='CLIENT' AND metal_type_id IS NOT NULL), 0) +
                         COALESCE((SELECT SUM(remaining_weight) FROM Sales WHERE client_id=%s AND payment_status != 'Paid' AND remaining_weight > 0), 0)) as balance
                """
                cursor.execute(query, (client_id, client_id, client_id, client_id))
                return [b for b in cursor.fetchall() if abs(float(b['balance'])) > 0.001]
        except Exception as e:
            logging.error(f"Error calculating client balances: {e}")
            return []

    def set_initial_balances(self, client_id: int, asset_list: List[Dict]) -> bool:
        """تعيين الديون الابتدائية للزبون"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM PartnerInitialBalances WHERE partner_id=%s AND partner_type='CLIENT'", (client_id,))
                for asset in asset_list:
                    curr_id = asset['id'] if asset['type'] == 'CURRENCY' else None
                    metal_id = asset['id'] if asset['type'] == 'METAL' else None
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, currency_id, metal_type_id, initial_amount)
                        VALUES ('CLIENT', %s, %s, %s, %s)
                    """, (client_id, curr_id, metal_id, asset['amount']))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error setting client initial balances: {e}")
            return False

    # =========================================================================
    #  Gestion des Paiements (تسديد الديون - تم إضافة تفريق الذهب والدينار)
    # =========================================================================
    
    def record_payment(self, client_id: int, amount: float, currency_id: int = 1, notes: str = "") -> bool:
        """
        تسجيل دفعة من الزبون.
        تُوزع الدفعة بذكاء: إذا كانت ذهباً تُنقص من وزن الذهب (remaining_weight)،
        وإذا كانت ديناراً تُنقص من المصنعية المعلقة (total_facon - paid_amount).
        """
        if amount <= 0: return False
        
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # التحقق هل الدفع بالذهب (غرامات) أم بالدينار
                cursor.execute("SELECT code, symbol FROM Currencies WHERE id = %s", (currency_id,))
                curr = cursor.fetchone()
                is_gold = False
                if curr and (curr['code'] == 'OR' or curr['symbol'].lower() == 'g'):
                    is_gold = True

                # 1. تسجيل الدفعة في السجل العام
                operation_id = ensure_versement_operation(
                    cursor,
                    client_id=client_id,
                    payment_type=VERSEMENT_LIBRE,
                )
                receipt_sequence, receipt_number = ensure_client_payment_receipt(cursor, VERSEMENT_LIBRE)
                cursor.execute("""
                    INSERT INTO ClientPayments
                        (client_id, versement_operation_id, amount, payment_type, document_type,
                         receipt_sequence, receipt_number, notes, payment_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """, (
                    client_id, operation_id, amount, VERSEMENT_LIBRE, VERSEMENT_LIBRE,
                    receipt_sequence, receipt_number, notes
                ))
                attach_source_payment_to_operation(cursor, operation_id, cursor.lastrowid)

                remaining_payment = amount

                if is_gold:
                    # ---- تسديد ديون الذهب (الغرامات) ----
                    cursor.execute("""
                        SELECT id, remaining_weight, paid_weight, final_amount, paid_amount, total_facon 
                        FROM Sales 
                        WHERE client_id = %s AND remaining_weight > 0
                        ORDER BY sale_date ASC
                    """, (client_id,))
                    
                    for sale in cursor.fetchall():
                        if remaining_payment <= 0: break
                        
                        sale_id = sale['id']
                        debt_grams = float(sale['remaining_weight'])
                        already_paid_grams = float(sale['paid_weight'])
                        
                        to_pay = min(remaining_payment, debt_grams)
                        new_remaining = debt_grams - to_pay
                        new_paid_grams = already_paid_grams + to_pay
                        
                        # التحديث
                        cursor.execute("""
                            UPDATE Sales SET remaining_weight = %s, paid_weight = %s WHERE id = %s
                        """, (new_remaining, new_paid_grams, sale_id))
                        remaining_payment -= to_pay
                        
                    # إذا تبقى ذهب زائد، يُنقص من الرصيد الافتتاحي القديم
                    if remaining_payment > 0:
                        cursor.execute("""
                            UPDATE PartnerInitialBalances SET initial_amount = initial_amount - %s 
                            WHERE partner_id = %s AND partner_type = 'CLIENT' AND metal_type_id IS NOT NULL LIMIT 1
                        """, (remaining_payment, client_id))
                else:
                    # ---- تسديد ديون الدينار (المصنعية) ----
                    cursor.execute("""
                        SELECT id, final_amount, paid_amount, total_facon 
                        FROM Sales 
                        WHERE client_id = %s AND payment_status != 'Paid'
                        ORDER BY sale_date ASC
                    """, (client_id,))
                    
                    for sale in cursor.fetchall():
                        if remaining_payment <= 0: break
                        
                        sale_id = sale['id']
                        already_paid = float(sale['paid_amount'])
                        total_facon = float(sale['total_facon'])
                        
                        unpaid_facon = max(0.0, total_facon - already_paid)
                        if unpaid_facon <= 0: continue
                            
                        to_pay = min(remaining_payment, unpaid_facon)
                        new_paid = already_paid + to_pay
                        
                        cursor.execute("""
                            UPDATE Sales SET paid_amount = %s, payment_status = 'Partial' WHERE id = %s
                        """, (new_paid, sale_id))
                        remaining_payment -= to_pay

                    # إذا تبقى دينار زائد، يُنقص من الرصيد المالي الافتتاحي القديم
                    if remaining_payment > 0:
                        cursor.execute("""
                            UPDATE PartnerInitialBalances SET initial_amount = initial_amount - %s 
                            WHERE partner_id = %s AND partner_type = 'CLIENT' AND currency_id = 1
                        """, (remaining_payment, client_id))

                # خطوة أخيرة للتنظيف: الفاتورة التي لم يتبق عليها دينار ولا ذهب تصبح Paid كلياً
                cursor.execute("""
                    UPDATE Sales SET payment_status = 'Paid'
                    WHERE client_id = %s AND remaining_weight <= 0 AND paid_amount >= total_facon
                """, (client_id,))

                conn.commit()
                logging.info(f"Paiement de {amount} enregistré pour le client {client_id}")
                return True

        except Exception as e:
            logging.error(f"Erreur lors du paiement client: {e}")
            return False
        
    def get_client_balances(self, client_id: int) -> List[Dict]:
        """توحيد مسار جلب الأرصدة."""
        return self.get_client_current_balances(client_id)

    def get_all_clients(self) -> List[Dict]:
        """جلب كافة الزبائن مع ملخص سريع للدينار والذهب لعرضه في الجدول الرئيسي."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT c.*, 
                        -- إجمالي الدين المالي (DZD)
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=c.id AND partner_type='CLIENT' AND currency_id=1), 0) +
                         COALESCE((SELECT SUM(GREATEST(0, total_facon - paid_amount)) FROM Sales WHERE client_id=c.id AND payment_status != 'Paid'), 0)) AS total_debt,
                        
                        -- إجمالي دين الذهب (OR)
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=c.id AND partner_type='CLIENT' AND metal_type_id IS NOT NULL), 0) +
                         COALESCE((SELECT SUM(remaining_weight) FROM Sales WHERE client_id=c.id AND payment_status != 'Paid' AND remaining_weight > 0), 0)) AS total_gold_debt
                    FROM Clients c
                    ORDER BY c.name ASC
                """
                cursor.execute(query)
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur get clients: {e}")
            return []
            
    def get_client_by_id(self, client_id: int) -> Optional[Dict]:
        """جلب بيانات زبون واحد."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Clients WHERE id = %s", (client_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Error get_client_by_id: {e}")
            return None

    def get_clients_paginated(self, search_text: str = "", limit: int = 50, offset: int = 0) -> list:
        """
        جلب الزبائن مع ديونهم بنظام التحميل التدريجي (Lazy Loading) والبحث.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT c.*, 
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=c.id AND partner_type='CLIENT' AND currency_id=1), 0) +
                         COALESCE((SELECT SUM(GREATEST(0, total_facon - paid_amount)) FROM Sales WHERE client_id=c.id AND payment_status != 'Paid'), 0)) AS total_debt,
                        
                        (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=c.id AND partner_type='CLIENT' AND metal_type_id IS NOT NULL), 0) +
                         COALESCE((SELECT SUM(remaining_weight) FROM Sales WHERE client_id=c.id AND payment_status != 'Paid' AND remaining_weight > 0), 0)) AS total_gold_debt
                    FROM Clients c
                """
                params = []

                if search_text:
                    query += " WHERE c.name LIKE %s OR c.phone LIKE %s"
                    search_pattern = f"%{search_text}%"
                    params.extend([search_pattern, search_pattern])

                # دمج الأرقام مباشرة لتجنب خطأ MySQL
                query += f" ORDER BY c.name ASC LIMIT {int(limit)} OFFSET {int(offset)}"

                cursor.execute(query, tuple(params))
                return cursor.fetchall()
                
        except Exception as e:
            import logging
            logging.error(f"Erreur get clients paginated: {e}")
            raise e # 🟢 قمنا بإضافة هذا السطر لكي يرسل الخطأ للواجهة ولا يخفيه
