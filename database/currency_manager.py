# database/currency_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional

class CurrencyManager:
    """
    Manager to handle multi-currency support.
    Manages the 'Currencies' table defined in base.py.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_currency(self, code: str, name: str, symbol: str, exchange_rate: float, is_base: bool = False) -> bool:
        """
        Add a new currency.
        If is_base is True, it will set all other currencies' is_base to False.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()

                # If this is the new base currency, unset others
                if is_base:
                    cursor.execute("UPDATE Currencies SET is_base = FALSE")

                query = """
                    INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base)
                    VALUES (%s, %s, %s, %s, %s)
                """
                cursor.execute(query, (code.upper(), name, symbol, exchange_rate, is_base))
                conn.commit()
                logging.info(f"✅ Currency added: {code} (Rate: {exchange_rate})")
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error adding currency: {e}")
            return False

    def update_exchange_rate(self, currency_id: int, new_rate: float):
        """
        Update the exchange rate for a specific currency.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE Currencies SET exchange_rate = %s WHERE id = %s"
                cursor.execute(query, (new_rate, currency_id))
                conn.commit()
                logging.info(f"🔄 Exchange rate updated for ID {currency_id}: {new_rate}")
                return True
        except mysql.connector.Error as e:
            logging.error(f"❌ Error updating rate: {e}")
            return False

    def get_all_currencies(self) -> List[Dict]:
        """
        Get list of all currencies.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Currencies ORDER BY is_base DESC, code ASC")
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"❌ Error fetching currencies: {e}")
            return []

    def get_base_currency(self) -> Optional[Dict]:
        """
        Get the system's base currency (e.g., DZD).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Currencies WHERE is_base = TRUE LIMIT 1")
                result = cursor.fetchone()
                return result
        except Exception as e:
            logging.error(f"❌ Error fetching base currency: {e}")
            return None

    def get_currency_by_id(self, currency_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Currencies WHERE id = %s", (currency_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"❌ Error fetching currency {currency_id}: {e}")
            return None

    def convert_amount(self, amount: float, from_currency_id: int, to_currency_id: int) -> float:
        """
        Convert an amount between two currencies based on their rates relative to the Base currency.
        Math: (Amount * FromRate) / ToRate
        """
        if from_currency_id == to_currency_id:
            return amount

        try:
            curr_from = self.get_currency_by_id(from_currency_id)
            curr_to = self.get_currency_by_id(to_currency_id)

            if not curr_from or not curr_to:
                return 0.0

            # Assuming exchange_rate is stored as "Value in Base Currency" or "Base Currency per Unit"
            # Adjust logic based on how you enter rates (e.g., 1 USD = 200 DZD, assuming DZD is base 1.0)
            rate_from = float(curr_from['exchange_rate'])
            rate_to = float(curr_to['exchange_rate'])

            if rate_to == 0: return 0.0

            # Conversion logic:
            # Example: 100 USD (rate 200) to EUR (rate 220)
            # Value in Base (DZD) = 100 * 200 = 20000 DZD
            # Value in Target (EUR) = 20000 / 220 = 90.90 EUR
            base_value = amount * rate_from
            final_value = base_value / rate_to
            
            return round(final_value, 2)

        except Exception as e:
            logging.error(f"❌ Error converting currency: {e}")
            return 0.0