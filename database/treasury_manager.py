# database/treasury_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional

class TreasuryManager:
    """
    Manager to handle Treasury Locations (Safes & Registers).
    Manages the 'TreasuryLocations' table defined in base.py.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def create_location(self, name: str, location_type: str, description: str = "") -> bool:
        """
        Create a new treasury location (Safe or Register).
        location_type must be 'SAFE' or 'REGISTER'.
        """
        if location_type not in ['SAFE', 'REGISTER']:
            logging.error(f"❌ Invalid location type: {location_type}")
            return False

        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO TreasuryLocations (name, type, description, is_active)
                    VALUES (%s, %s, %s, TRUE)
                """
                cursor.execute(query, (name, location_type, description))
                conn.commit()
                logging.info(f"✅ Treasury Location created: {name} ({location_type})")
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error creating location: {e}")
            return False

    def get_all_locations(self, type_filter: str = None, only_active: bool = True) -> List[Dict]:
        """
        Get list of treasury locations.
        - type_filter: Optional ('SAFE' or 'REGISTER') to filter by type.
        - only_active: If True, returns only active locations.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = "SELECT * FROM TreasuryLocations WHERE 1=1"
                params = []

                if only_active:
                    query += " AND is_active = TRUE"
                
                if type_filter in ['SAFE', 'REGISTER']:
                    query += " AND type = %s"
                    params.append(type_filter)

                query += " ORDER BY type ASC, name ASC"

                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"❌ Error fetching locations: {e}")
            return []

    def get_location_by_id(self, location_id: int) -> Optional[Dict]:
        """
        Get details of a specific location by ID.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = "SELECT * FROM TreasuryLocations WHERE id = %s"
                cursor.execute(query, (location_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"❌ Error fetching location {location_id}: {e}")
            return None

    def update_location(self, location_id: int, name: str, description: str) -> bool:
        """
        Update name and description of a location.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE TreasuryLocations 
                    SET name = %s, description = %s 
                    WHERE id = %s
                """
                cursor.execute(query, (name, description, location_id))
                conn.commit()
                logging.info(f"🔄 Location {location_id} updated.")
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error updating location: {e}")
            return False

    def toggle_active_status(self, location_id: int, is_active: bool) -> bool:
        """
        Activate or Deactivate a location (Soft Delete).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE TreasuryLocations SET is_active = %s WHERE id = %s"
                cursor.execute(query, (is_active, location_id))
                conn.commit()
                status_str = "Activated" if is_active else "Deactivated"
                logging.info(f"🔄 Location {location_id} {status_str}.")
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error changing status: {e}")
            return False

    def get_safes(self) -> List[Dict]:
        """Shortcut to get all active Safes (Coffres)."""
        return self.get_all_locations(type_filter='SAFE', only_active=True)

    def get_registers(self) -> List[Dict]:
        """Shortcut to get all active Registers (Caisses)."""
        return self.get_all_locations(type_filter='REGISTER', only_active=True)

    def get_all_balances(self):
        """
        جرد شامل لكل الصناديق والخزنات مع أرصدتها بجميع العملات.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # استعلام ذكي يجمع كل المواقع مع كل العملات ويحسب الرصيد
                query = """
                    SELECT 
                        l.id AS location_id, 
                        l.name AS location_name, 
                        l.type AS location_type,
                        c.id AS currency_id, 
                        c.code, 
                        c.symbol, 
                        c.is_base,
                        COALESCE(SUM(mt.amount), 0) AS balance
                    FROM TreasuryLocations l
                    CROSS JOIN Currencies c -- لضمان ظهور كل العملات حتى لو الرصيد صفر
                    LEFT JOIN MoneyTransactions mt 
                        ON l.id = mt.location_id AND c.id = mt.currency_id
                    WHERE l.is_active = 1
                    GROUP BY l.id, c.id
                    ORDER BY l.type DESC, l.name, c.is_base DESC
                """
                cursor.execute(query)
                rows = cursor.fetchall()
                
                # تجميع البيانات هيكلياً
                grouped_data = {}
                
                for row in rows:
                    loc_id = row['location_id']
                    if loc_id not in grouped_data:
                        grouped_data[loc_id] = {
                            'id': loc_id,
                            'name': row['location_name'],
                            'type': row['location_type'], # SAFE or REGISTER
                            'balances': []
                        }
                    
                    # إضافة العملة ورصيدها
                    grouped_data[loc_id]['balances'].append({
                        'code': row['code'],
                        'symbol': row['symbol'],
                        'amount': float(row['balance']),
                        'is_base': bool(row['is_base'])
                    })
                
                return list(grouped_data.values())

        except Exception as e:
            logging.error(f"Erreur get_all_balances: {e}")
            return []
        
    def transfer_internal(self, from_loc_id, to_loc_id, currency_id, amount, user_id, notes=""):
        """
        نقل الأموال من صندوق لآخر (Internal Transfer).
        """
        conn = None
        try:
            conn = self.db.get_db_connection()
            if hasattr(conn, 'start_transaction'):
                conn.start_transaction()
            cursor = conn.cursor()

            # 1. تسجيل الخروج من المصدر (Debit) - مبلغ سالب
            query_out = """
                INSERT INTO MoneyTransactions 
                (location_id, currency_id, amount, transaction_type, description, transaction_date)
                VALUES (%s, %s, %s, 'TRANSFER_OUT', %s, NOW())
            """
            desc_out = f"Transfert VERS loc #{to_loc_id}. {notes}"
            cursor.execute(query_out, (from_loc_id, currency_id, -abs(amount), desc_out))
            id_out = cursor.lastrowid

            # 2. تسجيل الدخول في الوجهة (Credit) - مبلغ موجب
            query_in = """
                INSERT INTO MoneyTransactions 
                (location_id, currency_id, amount, transaction_type, description, transaction_date, transfer_related_id)
                VALUES (%s, %s, %s, 'TRANSFER_IN', %s, NOW(), %s)
            """
            desc_in = f"Transfert DEPUIS loc #{from_loc_id}. {notes}"
            cursor.execute(query_in, (to_loc_id, currency_id, abs(amount), desc_in, id_out))
            id_in = cursor.lastrowid
            
            # تحديث الرابط العكسي (اختياري)
            cursor.execute("UPDATE MoneyTransactions SET transfer_related_id = %s WHERE id = %s", (id_in, id_out))

            conn.commit()
            return True, "Transfert effectué avec succès."

        except Exception as e:
            if conn: conn.rollback()
            return False, f"Erreur de transfert: {e}"
        finally:
            if conn: conn.close()

    def process_batch_transfer(self, transfer_list, user_id, notes=""):
        """
        تنفيذ مجموعة تحويلات دفعة واحدة (Batch Transfer).
        transfer_list = [
            {'from_id': 1, 'to_id': 2, 'currency_id': 1, 'amount': 1000},
            ...
        ]
        """
        conn = None
        try:
            # استخدام get_raw_connection للتحكم اليدوي في الـ Transaction
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()

            for item in transfer_list:
                from_loc = item['from_id']
                to_loc = item['to_id']
                curr_id = item['currency_id']
                amount = float(item['amount'])
                
                # 1. تسجيل الخروج من المصدر (Debit)
                query_out = """
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'TRANSFER_OUT', %s, NOW())
                """
                desc_out = f"Transfert VERS loc #{to_loc}. {notes}"
                cursor.execute(query_out, (from_loc, curr_id, -abs(amount), desc_out))
                id_out = cursor.lastrowid

                # 2. تسجيل الدخول في الوجهة (Credit)
                query_in = """
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, transaction_date, transfer_related_id)
                    VALUES (%s, %s, %s, 'TRANSFER_IN', %s, NOW(), %s)
                """
                desc_in = f"Transfert DEPUIS loc #{from_loc}. {notes}"
                cursor.execute(query_in, (to_loc, curr_id, abs(amount), desc_in, id_out))
                id_in = cursor.lastrowid
                
                # ربط السجل الخارج بالسجل الداخل
                cursor.execute("UPDATE MoneyTransactions SET transfer_related_id = %s WHERE id = %s", (id_in, id_out))

            conn.commit()
            return True, "Transfert en lot effectué avec succès."

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur Batch Transfer: {e}")
            return False, f"Erreur: {e}"
        finally:
            if conn: conn.close()