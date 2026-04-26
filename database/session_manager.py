# database/session_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime
from .system_logger import log_methods 

@log_methods("SessionManager")
class SessionManager:
    """
    Gère l'ouverture et la fermeture des sessions de caisse (Shifts).
    Gère aussi la réconciliation (comparaison théorique vs physique) en fin de journée.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def get_active_session(self, location_id: int) -> Optional[Dict]:
        """
        Récupère la session active pour un emplacement donné (Caisse).
        Retourne None si la caisse est fermée.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT * FROM RegisterSessions 
                    WHERE location_id = %s AND status = 'OPEN' 
                    ORDER BY opened_at DESC LIMIT 1
                """
                cursor.execute(query, (location_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"❌ Erreur récupération session active: {e}")
            return None

    def is_register_open(self, location_id: int) -> bool:
        """Vérifie simplement si une caisse est ouverte."""
        return self.get_active_session(location_id) is not None

    def get_last_closed_session_balance(self, location_id: int) -> float:
        """جلب رصيد آخر إغلاق للصندوق (للمقارنة عند الفتح)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # 1. آخر جلسة مغلقة
                query_sess = """
                    SELECT id FROM RegisterSessions 
                    WHERE location_id = %s AND status = 'CLOSED' 
                    ORDER BY closed_at DESC LIMIT 1
                """
                cursor.execute(query_sess, (location_id,))
                last_sess = cursor.fetchone()
                
                if last_sess:
                    # 2. المبلغ الذي تم عده فعلياً (DZD)
                    query_recon = """
                        SELECT counted_amount FROM SessionReconciliations 
                        WHERE session_id = %s AND currency_id = 1
                    """
                    cursor.execute(query_recon, (last_sess['id'],))
                    res = cursor.fetchone()
                    if res: return float(res['counted_amount'])
            return 0.0
        except Exception:
            return 0.0

    def open_session(self, location_id: int, user_id: int, opening_amount: float, note: str = "") -> int:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()

                # 🟢 التعديل هنا: نتحقق فقط إذا كان "نفس المستخدم" لديه جلسة مفتوحة في هذا الصندوق
                # بدلاً من التحقق مما إذا كان الصندوق مغلقاً تماماً
                cursor.execute("SELECT id FROM RegisterSessions WHERE location_id = %s AND user_id = %s AND status = 'OPEN'", (location_id, user_id))
                if cursor.fetchone():
                    raise ValueError("Vous avez déjà une session ouverte sur cette caisse. (لديك بالفعل جلسة مفتوحة هنا)")

                query = """
                    INSERT INTO RegisterSessions (location_id, user_id, opening_amount, opening_note, status, opened_at)
                    VALUES (%s, %s, %s, %s, 'OPEN', NOW())
                """
                cursor.execute(query, (location_id, user_id, opening_amount, note))
                session_id = cursor.lastrowid
                
                conn.commit()
                return session_id

        except Exception as e:
            import logging
            logging.error(f"Error opening session: {e}")
            raise e
        
    def calculate_expected_balance(self, session_id: int) -> float:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # 1. جلب الرصيد الافتتاحي
                cursor.execute("SELECT opening_amount FROM RegisterSessions WHERE id = %s", (session_id,))
                opening = cursor.fetchone()
                opening_val = float(opening[0]) if opening and opening[0] else 0.0
                
                # 2. جلب مجموع العمليات
                cursor.execute("SELECT SUM(amount) FROM MoneyTransactions WHERE session_id = %s AND currency_id = 1", (session_id,))
                result = cursor.fetchone()
                trans_val = float(result[0]) if result and result[0] is not None else 0.0
                
                return opening_val + trans_val
        except Exception as e:
            logging.error(f"❌ Erreur calcul solde théorique: {e}")
            return 0.0

    def close_session_with_reconciliation(self, session_id: int, user_id: int, real_count_dzd: float, notes: str) -> bool:
        """الإغلاق النهائي للجلسة مع تسجيل الفروقات"""
        try:
            expected_dzd = self.calculate_expected_balance(session_id)
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. تحديث حالة الجلسة
                update_sess = """
                    UPDATE RegisterSessions 
                    SET closed_at = NOW(), status = 'CLOSED', closing_note = %s 
                    WHERE id = %s
                """
                cursor.execute(update_sess, (notes, session_id))
                
                # 2. تسجيل المطابقة (DZD فقط للتبسيط هنا)
                insert_recon = """
                    INSERT INTO SessionReconciliations 
                    (session_id, currency_id, expected_amount, counted_amount)
                    VALUES (%s, 1, %s, %s)
                """
                cursor.execute(insert_recon, (session_id, expected_dzd, real_count_dzd))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"❌ Close Session Error: {e}")
            return False

    # --- Méthodes de compatibilité et utilitaires ---

    def get_session_expected_totals(self, session_id: int) -> Dict[int, float]:
        """
        Version multi-devises du calcul théorique (pour compatibilité future).
        """
        totals = {}
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query_trans = """
                    SELECT currency_id, SUM(amount) 
                    FROM MoneyTransactions 
                    WHERE session_id = %s 
                    GROUP BY currency_id
                """
                cursor.execute(query_trans, (session_id,))
                results = cursor.fetchall()
                for currency_id, total_amount in results:
                    c_id = int(currency_id)
                    totals[c_id] = float(total_amount)
            return totals
        except Exception:
            return {}

    def get_session_history(self, location_id: int = None, user_id: int = None, limit: int = 50) -> List[Dict]:
        """Récupère l'historique des sessions pour les rapports."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT rs.*, u.username, loc.name as location_name
                    FROM RegisterSessions rs
                    JOIN Users u ON rs.user_id = u.id
                    JOIN TreasuryLocations loc ON rs.location_id = loc.id
                    WHERE 1=1
                """
                params = []
                if location_id:
                    query += " AND rs.location_id = %s"
                    params.append(location_id)
                if user_id:
                    query += " AND rs.user_id = %s"
                    params.append(user_id)
                    
                query += " ORDER BY rs.opened_at DESC LIMIT %s"
                params.append(limit)
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"❌ Erreur historique sessions: {e}")
            return []

    def get_last_reconciliation_details(self, session_id: int) -> List[Dict]:
        """Récupère les détails de l'écart pour une session spécifique."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT sr.*, c.code as currency_code, c.symbol
                    FROM SessionReconciliations sr
                    JOIN Currencies c ON sr.currency_id = c.id
                    WHERE sr.session_id = %s
                """
                cursor.execute(query, (session_id,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"❌ Erreur détails réconciliation: {e}")
            return []

    def get_active_session_by_user(self, user_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT rs.*, loc.name as location_name 
                    FROM RegisterSessions rs
                    JOIN TreasuryLocations loc ON rs.location_id = loc.id
                    WHERE rs.user_id = %s AND rs.status = 'OPEN' 
                    LIMIT 1
                """
                cursor.execute(query, (user_id,))
                return cursor.fetchone()
        except Exception:
            return None

    def get_all_active_sessions(self) -> List[Dict]:
        """Récupère toutes les sessions ouvertes (Admin)."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT rs.*, u.username, loc.name as location_name 
                    FROM RegisterSessions rs
                    JOIN Users u ON rs.user_id = u.id
                    JOIN TreasuryLocations loc ON rs.location_id = loc.id
                    WHERE rs.status = 'OPEN'
                """
                cursor.execute(query)
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"❌ Erreur get_all_active_sessions: {e}")
            return []
    def perform_audit(self, session_id: int, auditor_id: int, counted_amount: float, notes: str) -> bool:
        """تسجيل عملية فحص (Audit)"""
        try:
            expected = self.calculate_expected_balance(session_id)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO SessionAudits 
                    (session_id, auditor_id, audit_time, expected_amount, counted_amount, notes)
                    VALUES (%s, %s, NOW(), %s, %s, %s)
                """
                cursor.execute(query, (session_id, auditor_id, expected, counted_amount, notes))
                conn.commit()
                logging.info(f"Audit Session #{session_id}: Exp={expected}, Found={counted_amount}")
                return True
        except Exception as e:
            logging.error(f"❌ Audit Error: {e}")
            return False
    def get_last_session_any_status(self, location_id: int) -> Optional[Dict]:
        """
        جلب آخر جلسة (مفتوحة أو مغلقة) لهذا الصندوق.
        تستخدم لربط عملية الفحص (Audit) حتى لو كانت الجلسة مغلقة.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT * FROM RegisterSessions 
                    WHERE location_id = %s 
                    ORDER BY opened_at DESC LIMIT 1
                """
                cursor.execute(query, (location_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"❌ Erreur get_last_session_any_status: {e}")
            return None
        
    def get_session_expected_totals_all_currencies(self, session_id: int) -> Dict[int, float]:
        """
        حساب الرصيد المتوقع لكل العملات للجلسة الحالية.
        يرجع قاموساً: {currency_id: amount}
        """
        totals = {}
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. الرصيد الافتتاحي (عادة بالدينار ID=1)
                query_opening = "SELECT opening_amount FROM RegisterSessions WHERE id = %s"
                cursor.execute(query_opening, (session_id,))
                res = cursor.fetchone()
                if res and res[0]:
                    totals[1] = float(res[0])

                # 2. العمليات المالية
                query_trans = """
                    SELECT currency_id, SUM(amount) 
                    FROM MoneyTransactions 
                    WHERE session_id = %s 
                    GROUP BY currency_id
                """
                cursor.execute(query_trans, (session_id,))
                results = cursor.fetchall()
                
                for curr_id, amount in results:
                    c_id = int(curr_id)
                    totals[c_id] = totals.get(c_id, 0.0) + float(amount)
                    
            return totals
        except Exception as e:
            logging.error(f"❌ Error calc expected totals: {e}")
            return {}

    def perform_multi_currency_audit(self, session_id: int, auditor_id: int, counts: Dict[int, float], notes: str) -> bool:
        """
        حفظ فحص متعدد العملات.
        counts: قاموس يحتوي على {currency_id: counted_amount}
        """
        try:
            # 1. حساب المتوقع لكل العملات
            expected_totals = self.get_session_expected_totals_all_currencies(session_id)
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 2. إنشاء سجل الفحص الرئيسي
                query_header = """
                    INSERT INTO SessionAudits (session_id, auditor_id, audit_time, notes)
                    VALUES (%s, %s, NOW(), %s)
                """
                cursor.execute(query_header, (session_id, auditor_id, notes))
                audit_id = cursor.lastrowid
                
                # 3. إدخال التفاصيل لكل عملة تم عدها أو موجودة في النظام
                all_currencies = set(expected_totals.keys()) | set(counts.keys())
                
                query_detail = """
                    INSERT INTO SessionAuditDetails (audit_id, currency_id, expected_amount, counted_amount)
                    VALUES (%s, %s, %s, %s)
                """
                
                for c_id in all_currencies:
                    exp = expected_totals.get(c_id, 0.0)
                    cnt = counts.get(c_id, 0.0)
                    cursor.execute(query_detail, (audit_id, c_id, exp, cnt))
                
                conn.commit()
                logging.info(f"Audit Multi-Currency saved for Session #{session_id}")
                return True
        except Exception as e:
            logging.error(f"❌ Audit Error: {e}")
            return False
        
    def close_session_multi_currency(self, session_id: int, user_id: int, counts: Dict[int, float], notes: str) -> bool:
        """إغلاق الجلسة مع تسجيل المطابقة لكل العملات المتوفرة"""
        try:
            # 1. جلب المبالغ المتوقعة لكل العملات في هذه الجلسة
            expected_totals = self.get_session_expected_totals_all_currencies(session_id)
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 2. تحديث حالة الجلسة إلى مغلقة
                update_sess = "UPDATE RegisterSessions SET closed_at = NOW(), status = 'CLOSED', closing_note = %s WHERE id = %s"
                cursor.execute(update_sess, (notes, session_id))
                
                # 3. تسجيل المطابقة لكل عملة (DZD, USD, EUR...)
                all_currencies = set(expected_totals.keys()) | set(counts.keys())
                insert_recon = """
                    INSERT INTO SessionReconciliations (session_id, currency_id, expected_amount, counted_amount)
                    VALUES (%s, %s, %s, %s)
                """
                for c_id in all_currencies:
                    exp = expected_totals.get(c_id, 0.0)
                    cnt = counts.get(c_id, 0.0)
                    cursor.execute(insert_recon, (session_id, c_id, exp, cnt))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"❌ Erreur Close Multi-Currency: {e}")
            return False