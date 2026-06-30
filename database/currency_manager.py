# database/managers/currency_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from .system_logger import log_methods 


CURRENCY_USAGE_TABLES = (
    ("ClientVersementPayments", "currency_id", "Paiements de versements client"),
    ("ClientCommandPayments", "currency_id", "Paiements de commandes client"),
    ("ClientWalletTransactions", "currency_id", "Mouvements portefeuille client"),
    ("MoneyTransactions", "currency_id", "Mouvements de caisse"),
    ("SessionAuditDetails", "currency_id", "Details d'audit de session"),
    ("SessionReconciliations", "currency_id", "Reconciliations de session"),
    ("ClientPayments", "currency_id", "Versements libres client"),
    ("ClientVersements", "currency_id", "Versements client"),
    ("ClientCommands", "currency_id", "Commandes client"),
    ("Sales", "currency_id", "Factures/Ventes"),
    ("SupplierTransactions", "currency_id", "Operations fournisseur"),
    ("SupplierOperationLines", "currency_id", "Lignes operations fournisseur"),
    ("TreasuryMetals", "currency_id", "Pieces/poids en tresorerie"),
    ("Expenses", "currency_id", "Depenses"),
    ("PartnerInitialBalances", "currency_id", "Soldes initiaux partenaires"),
    ("Repairs", "labor_currency_id", "Services/Reparations"),
)

SYSTEM_CURRENCY_CODES = {"DZD", "OR"}

@log_methods("CurrencyManager")
class CurrencyManager:
    """
    Gestionnaire des devises.
    Nouveau : L'Or (OR) est désormais traité comme une devise officielle (Unité: g).
    """

    def __init__(self, db_instance):
        self.db = db_instance
        self._ensure_currency_columns()
        self._ensure_default_currencies() # 🆕 التأكد التلقائي عند التشغيل

    def _ensure_currency_columns(self):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute("ALTER TABLE Currencies ADD COLUMN is_active BOOLEAN DEFAULT TRUE")
                except Exception:
                    pass
                try:
                    cursor.execute("UPDATE Currencies SET is_active = TRUE WHERE is_active IS NULL")
                except Exception:
                    pass
                conn.commit()
        except Exception as e:
            logging.error(f"Erreur lors de la verification des colonnes devises: {e}")

    def _ensure_default_currencies(self):
        """التحقق وإضافة الدينار والذهب كعملات أساسية في النظام تلقائياً"""
        try:
            with self.db.get_db_connection() as conn:
                # 🟢 التعديل الأهم: إضافة buffered=True لتجنب تعليق الاتصال
                cursor = conn.cursor(buffered=True)
                
                # 1. التأكد من وجود الدينار (العملة المرجعية)
                cursor.execute("SELECT id FROM Currencies WHERE code='DZD'")
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base) 
                        VALUES ('DZD', 'Dinar Algérien', 'DA', 1.0000, TRUE)
                    """)
                cursor.fetchall() # 🟢 تنظيف الذاكرة للاستعلام القادم
                
                # 2. التأكد من وجود الذهب كعملة (Or Global)
                cursor.execute("SELECT id FROM Currencies WHERE code='OR'")
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base) 
                        VALUES ('OR', 'Or (Global)', 'g', 12000.0000, FALSE)
                    """)
                cursor.fetchall()

                cursor.execute("UPDATE Currencies SET is_active = TRUE WHERE code IN ('DZD', 'OR')")
                
                conn.commit()
                cursor.close() 
                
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

    @staticmethod
    def _row_value(row, key, index=0, default=None):
        if row is None:
            return default
        if isinstance(row, dict):
            return row.get(key, default)
        try:
            return row[index]
        except (IndexError, TypeError, KeyError):
            return default

    def _currency_identity(self, cursor, currency_id: int) -> Optional[Dict]:
        cursor.execute("SELECT id, code, is_base, is_active FROM Currencies WHERE id = %s", (currency_id,))
        row = cursor.fetchone()
        if not row:
            return None
        if not isinstance(row, dict):
            try:
                if len(row) == 1 and isinstance(row[0], str):
                    return {
                        "id": currency_id,
                        "code": str(row[0] or "").upper(),
                        "is_base": False,
                        "is_active": True,
                    }
            except TypeError:
                pass
        return {
            "id": self._row_value(row, "id", 0),
            "code": str(self._row_value(row, "code", 1, "") or "").upper(),
            "is_base": bool(self._row_value(row, "is_base", 2, False)),
            "is_active": bool(self._row_value(row, "is_active", 3, True)),
        }

    def _currency_usage_with_cursor(self, cursor, currency_id: int) -> List[Dict]:
        usage = []
        for table_name, column_name, label in CURRENCY_USAGE_TABLES:
            cursor.execute(
                f"SELECT COUNT(*) FROM {table_name} WHERE {column_name} = %s",
                (currency_id,),
            )
            count = int(self._row_value(cursor.fetchone(), "count", 0, 0) or 0)
            if count:
                usage.append({
                    "table": table_name,
                    "column": column_name,
                    "label": label,
                    "count": count,
                })
        return usage

    def get_currency_usage(self, currency_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                return self._currency_usage_with_cursor(cursor, currency_id)
        except mysql.connector.Error as e:
            logging.error(f"Erreur lecture utilisation devise {currency_id}: {e}")
        return []

    def currency_usage_total(self, currency_id: int) -> int:
        return sum(int(row.get("count") or 0) for row in self.get_currency_usage(currency_id))

    def deactivate_currency(self, currency_id: int) -> tuple:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                currency = self._currency_identity(cursor, currency_id)
                if not currency:
                    return False, "Devise introuvable."
                if currency["is_base"] or currency["code"] in SYSTEM_CURRENCY_CODES:
                    return False, "Impossible de desactiver une devise systeme ou principale."

                cursor.execute("UPDATE Currencies SET is_active = FALSE WHERE id = %s", (currency_id,))
                conn.commit()
                return True, "Devise desactivee. Les anciennes operations restent conservees."
        except mysql.connector.Error as e:
            return False, f"Erreur SQL: {e}"

    def delete_currency(self, currency_id: int) -> tuple:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                currency = self._currency_identity(cursor, currency_id)
                if not currency:
                    return False, "Devise introuvable."
                if currency["is_base"] or currency["code"] in SYSTEM_CURRENCY_CODES:
                    return False, "Impossible de supprimer la devise système (DZD ou OR)."

                if sum(row["count"] for row in self._currency_usage_with_cursor(cursor, currency_id)) > 0:
                    return False, "Cette devise est utilisée dans des transactions. Suppression interdite."

                cursor.execute("DELETE FROM Currencies WHERE id = %s", (currency_id,))
                conn.commit()
                return True, "Devise supprimée avec succès."
        except mysql.connector.Error as e:
            return False, f"Erreur SQL: {e}"

    def delete_currency_with_operations(self, currency_id: int) -> tuple:
        conn = None
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                currency = self._currency_identity(cursor, currency_id)
                if not currency:
                    return False, "Devise introuvable."
                if currency["is_base"] or currency["code"] in SYSTEM_CURRENCY_CODES:
                    return False, "Impossible de supprimer la devise systeme (DZD ou OR)."

                deleted_counts = {}
                for table_name, column_name, label in CURRENCY_USAGE_TABLES:
                    cursor.execute(
                        f"DELETE FROM {table_name} WHERE {column_name} = %s",
                        (currency_id,),
                    )
                    deleted_counts[label] = max(0, int(getattr(cursor, "rowcount", 0) or 0))

                cursor.execute("DELETE FROM Currencies WHERE id = %s", (currency_id,))
                conn.commit()
                total_deleted = sum(deleted_counts.values())
                return True, f"Devise supprimee avec {total_deleted} operation(s) associee(s)."
        except mysql.connector.Error as e:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
            return False, f"Erreur SQL: {e}"

    def get_all_currencies(self, include_inactive: bool = False) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM Currencies"
                if not include_inactive:
                    query += " WHERE is_active = TRUE"
                query += " ORDER BY is_active DESC, is_base DESC, id ASC"
                cursor.execute(query)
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
