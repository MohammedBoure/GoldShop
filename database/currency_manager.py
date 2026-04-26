# database/managers/currency_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from .system_logger import log_methods 

@log_methods("CurrencyManager")
class CurrencyManager:
    """
    Gestionnaire des devises.
    Nouveau : L'Or (OR) est désormais traité comme une devise officielle (Unité: g).
    """

    def __init__(self, db_instance):
        self.db = db_instance
        self._ensure_default_currencies() # 🆕 التأكد التلقائي عند التشغيل

    def _ensure_default_currencies(self):
        """التحقق وإضافة الدينار والذهب كعملات أساسية في النظام تلقائياً"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. التأكد من وجود الدينار (العملة المرجعية)
                cursor.execute("SELECT id FROM Currencies WHERE code='DZD'")
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base) 
                        VALUES ('DZD', 'Dinar Algérien', 'DA', 1.0000, TRUE)
                    """)
                
                # 2. التأكد من وجود الذهب كعملة (Or Global)
                cursor.execute("SELECT id FROM Currencies WHERE code='OR'")
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base) 
                        VALUES ('OR', 'Or (Global)', 'g', 12000.0000, FALSE)
                    """)
                
                conn.commit()
                logging.info("✅ Devises par défaut (DZD, OR) vérifiées et chargées.")
        except Exception as e:
            logging.error(f"❌ Erreur lors de la vérification des devises: {e}")

    def add_currency(self, code: str, name: str, symbol: str, exchange_rate: float, is_base: bool = False) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                if is_base:
                    cursor.execute("UPDATE Currencies SET is_base = FALSE")

                query = """
                    INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base)
                    VALUES (%s, %s, %s, %s, %s)
                """
                cursor.execute(query, (code.upper(), name, symbol, exchange_rate, is_base))
                conn.commit()
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error adding currency {code}: {e}")
            return False

    def update_currency(self, currency_id: int, name: str, symbol: str, exchange_rate: float, is_base: bool = False) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                if is_base:
                    cursor.execute("UPDATE Currencies SET is_base = FALSE")
                    
                query = """
                    UPDATE Currencies 
                    SET name=%s, symbol=%s, exchange_rate=%s, is_base=%s
                    WHERE id=%s
                """
                cursor.execute(query, (name, symbol, exchange_rate, is_base, currency_id))
                conn.commit()
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error updating currency {currency_id}: {e}")
            return False

    def delete_currency(self, currency_id: int) -> tuple:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT code FROM Currencies WHERE id = %s", (currency_id,))
                res = cursor.fetchone()
                if res and res[0] in ('DZD', 'OR'):
                    return False, "Impossible de supprimer la devise système (DZD ou OR)."

                cursor.execute("SELECT COUNT(*) FROM MoneyTransactions WHERE currency_id = %s", (currency_id,))
                if cursor.fetchone()[0] > 0:
                    return False, "Cette devise est utilisée dans des transactions. Suppression interdite."

                cursor.execute("DELETE FROM Currencies WHERE id = %s", (currency_id,))
                conn.commit()
                return True, "Devise supprimée avec succès."
        except mysql.connector.Error as e:
            return False, f"Erreur SQL: {e}"

    def get_all_currencies(self) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Currencies ORDER BY is_base DESC, id ASC")
                return cursor.fetchall()
        except mysql.connector.Error as e:
            logging.error(f"❌ Error fetching currencies: {e}")
            return []

    def get_currency_by_id(self, currency_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Currencies WHERE id = %s", (currency_id,))
                return cursor.fetchone()
        except mysql.connector.Error as e:
            return None

    def convert_amount(self, amount: float, from_currency_id: int, to_currency_id: int) -> float:
        if from_currency_id == to_currency_id: return amount
        try:
            curr_from = self.get_currency_by_id(from_currency_id)
            curr_to = self.get_currency_by_id(to_currency_id)
            if not curr_from or not curr_to: return 0.0

            rate_from = float(curr_from['exchange_rate'])
            rate_to = float(curr_to['exchange_rate'])
            if rate_to == 0: return 0.0

            value_in_base = amount * rate_from
            value_in_target = value_in_base / rate_to
            return round(value_in_target, 3) # 3 فواصل لدعم غرامات الذهب
        except Exception:
            return 0.0
        
    def update_exchange_rate(self, currency_id: int, new_rate: float) -> bool:
        """
        تحديث سعر الصرف لعملة معينة في قاعدة البيانات مباشرة 
        (يتم استدعاؤها من واجهات الدفع عند تعديل السعر يدوياً)
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE Currencies SET exchange_rate=%s WHERE id=%s"
                cursor.execute(query, (new_rate, currency_id))
                conn.commit()
                logging.info(f"✅ Taux de change mis à jour pour la devise {currency_id} : {new_rate}")
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error updating exchange rate for currency {currency_id}: {e}")
            return False