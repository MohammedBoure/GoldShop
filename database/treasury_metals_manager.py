# database/treasury_metals_manager.py

import mysql.connector
import logging
from typing import List, Dict, Tuple, Optional
from .system_logger import log_methods 

@log_methods("TreasuryMetalsManager")
class TreasuryMetalsManager:
    """
    Manager to handle Physical Metals (Gold & Silver pieces) in the Treasury.
    Manages the 'TreasuryMetals' table.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_metal(self, location_id: int, currency_id: int, gross_weight: float, 
                  loss_weight: float, purity: float, is_assayed: bool, 
                  description: str, user_id: Optional[int] = None) -> Tuple[bool, str]:
        """
        Add a new physical piece of metal to a specific location.
        - currency_id: Typically 4 for OR (Gold), 5 for ARG (Silver).
        - is_assayed: True if purity is confirmed, False if estimated.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO TreasuryMetals 
                    (location_id, currency_id, gross_weight, loss_weight, 
                     purity, is_assayed, description, status, added_by_user_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'AVAILABLE', %s)
                """
                cursor.execute(query, (
                    location_id, currency_id, gross_weight, loss_weight, 
                    purity, is_assayed, description, user_id
                ))
                conn.commit()
                metal_id = cursor.lastrowid
                logging.info(f"✅ Physical Metal added (ID: {metal_id}) at Location {location_id}.")
                return True, str(metal_id)
        except mysql.connector.Error as e:
            logging.error(f"❌ Error adding physical metal: {e}")
            return False, str(e)

    def get_available_metals(self, location_id: Optional[int] = None, currency_id: Optional[int] = None) -> List[Dict]:
        """
        Get all physical pieces that are currently 'AVAILABLE'.
        Can be filtered by location and/or currency (Gold/Silver).
        """
        return self.get_metals(location_id=location_id, currency_id=currency_id, status='AVAILABLE')

    def get_metals(self, location_id: Optional[int] = None,
                   currency_id: Optional[int] = None,
                   status: Optional[str] = None) -> List[Dict]:
        """
        Get physical metal pieces with optional location, currency and status filters.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT m.*, l.name as location_name, c.code as currency_code
                    FROM TreasuryMetals m
                    JOIN TreasuryLocations l ON m.location_id = l.id
                    JOIN Currencies c ON m.currency_id = c.id
                    WHERE 1=1
                """
                params = []
                
                if location_id:
                    query += " AND m.location_id = %s"
                    params.append(location_id)
                    
                if currency_id:
                    query += " AND m.currency_id = %s"
                    params.append(currency_id)

                normalized_status = str(status or "").strip().upper()
                if normalized_status:
                    query += " AND m.status = %s"
                    params.append(normalized_status)
                    
                query += " ORDER BY m.status ASC, m.added_at DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"❌ Error fetching physical metals: {e}")
            return []

    def consume_metal(self, metal_id: int) -> Tuple[bool, str]:
        """
        Mark a physical piece as 'CONSUMED' (e.g., melted, sold, or extracted).
        It will no longer appear in the available stock.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # Check if it's already consumed to prevent double extraction
                cursor.execute("SELECT status FROM TreasuryMetals WHERE id = %s", (metal_id,))
                result = cursor.fetchone()
                if not result or result[0] != 'AVAILABLE':
                    return False, "Metal piece is not available or does not exist."

                query = """
                    UPDATE TreasuryMetals 
                    SET status = 'CONSUMED', consumed_at = CURRENT_TIMESTAMP
                    WHERE id = %s
                """
                cursor.execute(query, (metal_id,))
                conn.commit()
                logging.info(f"🔄 Metal ID {metal_id} marked as CONSUMED.")
                return True, "Metal piece successfully consumed."
        except mysql.connector.Error as e:
            logging.error(f"❌ Error consuming metal: {e}")
            return False, str(e)

    def transfer_metal(self, metal_id: int, new_location_id: int) -> Tuple[bool, str]:
        """
        Transfer a physical piece of metal from its current location to a new one.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                query = """
                    UPDATE TreasuryMetals 
                    SET location_id = %s 
                    WHERE id = %s AND status = 'AVAILABLE'
                """
                cursor.execute(query, (new_location_id, metal_id))
                
                if cursor.rowcount == 0:
                    return False, "Metal piece not found or not available for transfer."
                
                conn.commit()
                logging.info(f"🔄 Metal ID {metal_id} transferred to Location {new_location_id}.")
                return True, "Metal piece successfully transferred."
        except mysql.connector.Error as e:
            logging.error(f"❌ Error transferring metal: {e}")
            return False, str(e)

    def update_assay_status(self, metal_id: int, new_purity: float, new_gross_weight: float, new_loss: float) -> Tuple[bool, str]:
        """
        Update a piece after it has been properly assayed (معايرة).
        Changes 'is_assayed' to TRUE and updates the exact purity and weights.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                query = """
                    UPDATE TreasuryMetals 
                    SET purity = %s, gross_weight = %s, loss_weight = %s, is_assayed = TRUE
                    WHERE id = %s AND status = 'AVAILABLE'
                """
                cursor.execute(query, (new_purity, new_gross_weight, new_loss, metal_id))
                
                if cursor.rowcount == 0:
                    return False, "Metal piece not found or not available for update."
                
                conn.commit()
                logging.info(f"🔄 Metal ID {metal_id} assay status updated (Purity: {new_purity}).")
                return True, "Assay status successfully updated."
        except mysql.connector.Error as e:
            logging.error(f"❌ Error updating assay status: {e}")
            return False, str(e)
