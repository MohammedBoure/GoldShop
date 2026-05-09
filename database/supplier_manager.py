# database/managers/supplier_manager.py

import logging
from typing import List, Dict, Optional
from .system_logger import log_methods 

@log_methods("SupplierManager")
class SupplierManager:
    """
    إدارة الموردين والحرفيين بنظام الأصول الموحد.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    @staticmethod
    def _is_silver_asset(metal_id=None, asset_name: str = "", metal_category: str = "") -> bool:
        if str(metal_category or "").upper() == "SILVER":
            return True

        name = str(asset_name or "").upper()
        return "ARG" in name or metal_id in (6, 7, 8, 9)

    def add_supplier(self, name: str, phone: str = "", address: str = "", base_metal_id: int = None, bal_gold: float = 0.0, bal_money: float = 0.0, bal_silver: float = 0.0) -> Optional[int]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                query_sup = """
                    INSERT INTO Suppliers (name, phone, address, base_metal_type_id)
                    VALUES (%s, %s, %s, %s)
                """
                cursor.execute(query_sup, (name, phone, address, base_metal_id))
                supplier_id = cursor.lastrowid
                
                if float(bal_money) != 0:
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, currency_id, initial_amount)
                        VALUES ('SUPPLIER', %s, 1, %s)
                    """, (supplier_id, float(bal_money)))
                
                if float(bal_gold) != 0 and base_metal_id:
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, metal_type_id, initial_amount)
                        VALUES ('SUPPLIER', %s, %s, %s)
                    """, (supplier_id, base_metal_id, float(bal_gold)))

                if float(bal_silver) != 0:
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, metal_type_id, initial_amount)
                        VALUES ('SUPPLIER', %s, 6, %s)
                    """, (supplier_id, float(bal_silver)))

                conn.commit()
                return supplier_id
        except Exception as e:
            logging.error(f"Error adding supplier: {e}")
            return None

    def update_supplier(self, sid: int, name: str, phone: str = "", address: str = "", base_metal_id: int = None, bal_gold: float = 0.0, bal_money: float = 0.0, bal_silver: float = 0.0) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute(
                    """
                    UPDATE Suppliers
                    SET name=%s, phone=%s, address=%s, base_metal_type_id=%s
                    WHERE id=%s
                    """,
                    (name, phone, address, base_metal_id, sid),
                )
                cursor.execute("DELETE FROM PartnerInitialBalances WHERE partner_id=%s AND partner_type='SUPPLIER'", (sid,))
                
                if float(bal_money) != 0:
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, currency_id, initial_amount)
                        VALUES ('SUPPLIER', %s, 1, %s)
                    """, (sid, float(bal_money)))
                
                if float(bal_gold) != 0 and base_metal_id:
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, metal_type_id, initial_amount)
                        VALUES ('SUPPLIER', %s, %s, %s)
                    """, (sid, base_metal_id, float(bal_gold)))

                if float(bal_silver) != 0:
                    cursor.execute("""
                        INSERT INTO PartnerInitialBalances (partner_type, partner_id, metal_type_id, initial_amount)
                        VALUES ('SUPPLIER', %s, 6, %s)
                    """, (sid, float(bal_silver)))

                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error updating supplier: {e}")
            return False

    def delete_supplier(self, sid: int) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM SupplierTransactions WHERE supplier_id=%s", (sid,))
                if cursor.fetchone()[0] > 0:
                    return False
                
                cursor.execute("DELETE FROM PartnerInitialBalances WHERE partner_id=%s AND partner_type='SUPPLIER'", (sid,))
                cursor.execute("DELETE FROM Suppliers WHERE id=%s", (sid,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error deleting supplier: {e}")
            return False

    def get_all_suppliers(self) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT
                        s.*,
                        (
                            SELECT metal_type_id
                            FROM PartnerInitialBalances
                            WHERE partner_id = s.id
                              AND partner_type = 'SUPPLIER'
                              AND metal_type_id IS NOT NULL
                            LIMIT 1
                        ) AS base_metal_type_id_from_initial,
                        (SELECT COALESCE(SUM(initial_amount), 0) FROM PartnerInitialBalances WHERE partner_id = s.id AND partner_type = 'SUPPLIER' AND currency_id IS NOT NULL) AS initial_balance_money,
                        (
                            SELECT COALESCE(SUM(pib.initial_amount), 0)
                            FROM PartnerInitialBalances pib
                            LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                            WHERE pib.partner_id = s.id
                              AND pib.partner_type = 'SUPPLIER'
                              AND pib.metal_type_id IS NOT NULL
                              AND (
                                  mt.metal_category = 'GOLD'
                                  OR (
                                      COALESCE(mt.metal_category, '') <> 'SILVER'
                                      AND LOWER(COALESCE(mt.name, '')) NOT LIKE '%argent%'
                                      AND pib.metal_type_id NOT IN (6,7,8,9)
                                  )
                              )
                        ) AS initial_balance_gold,
                        (
                            SELECT COALESCE(SUM(pib.initial_amount), 0)
                            FROM PartnerInitialBalances pib
                            LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                            WHERE pib.partner_id = s.id
                              AND pib.partner_type = 'SUPPLIER'
                              AND pib.metal_type_id IS NOT NULL
                              AND (
                                  mt.metal_category = 'SILVER'
                                  OR LOWER(COALESCE(mt.name, '')) LIKE '%argent%'
                                  OR pib.metal_type_id IN (6,7,8,9)
                              )
                        ) AS initial_balance_silver
                    FROM Suppliers s
                    ORDER BY s.name ASC
                """
                cursor.execute(query)
                suppliers = cursor.fetchall()
                for supplier in suppliers:
                    fallback_metal_id = supplier.pop('base_metal_type_id_from_initial', None)
                    if not supplier.get('base_metal_type_id'):
                        supplier['base_metal_type_id'] = fallback_metal_id
                return suppliers
        except Exception as e:
            logging.error(f"Error getting suppliers: {e}")
            return []

    def get_supplier_current_balances(self, supplier_id: int) -> List[Dict]:
        money_bal = 0.0
        gold_bal = 0.0
        silver_bal = 0.0
        
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(
                    """
                    SELECT pib.*, mt.name AS metal_name, mt.metal_category
                    FROM PartnerInitialBalances pib
                    LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                    WHERE pib.partner_id=%s AND pib.partner_type='SUPPLIER'
                    """,
                    (supplier_id,),
                )
                for row in cursor.fetchall():
                    if row.get('currency_id'):
                        money_bal += float(row.get('initial_amount') or 0)
                    elif self._is_silver_asset(
                        row.get('metal_type_id'),
                        row.get('metal_name', ''),
                        row.get('metal_category', ''),
                    ):
                        silver_bal += float(row.get('initial_amount') or 0)
                    else:
                        gold_bal += float(row.get('initial_amount') or 0)
        except Exception:
            pass 
            
        try:
            history = self.get_supplier_history(supplier_id)
            for trans in history:
                val = float(trans.get('amount') or 0)
                is_purchase = (trans.get('type') == 'PURCHASE')
                sign = 1 if is_purchase else -1
                
                asset_name = str(trans.get('asset_name', '')).upper()
                metal_id = trans.get('metal_type_id')

                if self._is_silver_asset(metal_id, asset_name, trans.get('metal_category', '')):
                    silver_bal += (val * sign)
                elif 'OR' in asset_name or metal_id:
                    gold_bal += (val * sign)
                else:
                    money_bal += (val * sign)
        except Exception as e:
            logging.error(f"Error calculating supplier balances: {e}")
            
        return [
            {'type': 'CURRENCY', 'name': 'DZD', 'balance': money_bal},
            {'type': 'METAL', 'name': 'OR', 'balance': gold_bal},
            {'type': 'METAL', 'name': 'ARG', 'balance': silver_bal}
        ]

    def get_supplier_history(self, supplier_id, start_date=None, end_date=None):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT t.*, 
                           COALESCE(c.code, m.name, 'Or (Global)') as asset_name,
                           m.metal_category,
                           CASE WHEN t.currency_id IS NOT NULL THEN 'CURRENCY' ELSE 'METAL' END as asset_type
                    FROM SupplierTransactions t
                    LEFT JOIN Currencies c ON t.currency_id = c.id
                    LEFT JOIN MetalTypes m ON t.metal_type_id = m.id
                    WHERE t.supplier_id = %s
                """
                params = [supplier_id]
                
                if start_date and end_date:
                    query += " AND DATE(t.transaction_date) BETWEEN %s AND %s"
                    params.extend([start_date, end_date])
                
                query += " ORDER BY t.transaction_date DESC"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            return []

    def delete_transaction(self, trans_id: int) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM MoneyTransactions WHERE related_supplier_transaction_id = %s", (trans_id,))
                cursor.execute("DELETE FROM SupplierTransactions WHERE id = %s", (trans_id,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error deleting transaction: {e}")
            return False
        
    def update_transaction(self, trans_id: int, new_amount: float, new_notes: str) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                cursor.execute("SELECT type FROM SupplierTransactions WHERE id = %s", (trans_id,))
                trans = cursor.fetchone()
                if not trans: return False
                
                is_purchase = (trans['type'] == 'PURCHASE')

                cursor.execute("""
                    UPDATE SupplierTransactions 
                    SET amount = %s, description = %s
                    WHERE id = %s
                """, (new_amount, new_notes, trans_id))
                
                coffre_amount = new_amount if is_purchase else -new_amount
                cursor.execute("""
                    UPDATE MoneyTransactions 
                    SET amount = %s, description = %s
                    WHERE related_supplier_transaction_id = %s
                """, (coffre_amount, new_notes, trans_id))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error updating transaction: {e}")
            return False

    def process_multi_mode_settlement(self, supplier_id: int, data: Dict, user_id: int) -> tuple:
        """معالجة الدفعات وفصل الفضة، الذهب، والمال بشكل سليم ومحكم (مع دعم التسوية النقدية Fixage)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()

                items = data.get('items', [])
                coffre_id = data.get('coffre_id')
                apply_to_coffre = data.get('apply_to_coffre', True) 
                is_purchase = data.get('is_purchase', False)

                cursor.execute("SELECT id, exchange_rate FROM Currencies WHERE is_base = TRUE LIMIT 1")
                base_curr = cursor.fetchone()
                base_curr_id = base_curr[0] if base_curr else 1
                base_rate = float(base_curr[1]) if base_curr else 1.0

                for item in items:
                    # 🟢 val: الوزن أو المبلغ المعادل (يُسجل في ديون المورد)
                    val = float(item['value'])
                    
                    # 🟢 paid_val: الوزن الحقيقي أو المبلغ النقدي الحقيقي (يُخصم/يُضاف للخزنة)
                    paid_val = float(item.get('paid_value', val))
                    
                    source_id = item['source_id'] 
                    source_name = str(item.get('source_name', '')).upper()
                    mode = str(item.get('mode', '')).upper()
                    custom_note = item.get('note', '')
                    
                    # 🟢 التقاط إشارة التسوية النقدية للذهب (Fixage)
                    is_fixing = item.get('is_fixing', False)
                    
                    trans_type = "PURCHASE" if is_purchase else "PAYMENT"
                    desc = custom_note if custom_note else f"Source: {source_name}"
                    
                    supplier_val = val
                    supplier_curr_id = source_id 

                    is_metal = (mode == 'METAL')
                    
                    if is_metal:
                        if 'ARG' in source_name:
                            metal_id = 6  # الفضة
                        else:
                            metal_id = 1  # الذهب
                        supplier_curr_id = None 
                    else:
                        metal_id = None
                        if source_id != base_curr_id:
                            cursor.execute("SELECT exchange_rate FROM Currencies WHERE id=%s", (source_id,))
                            src_curr = cursor.fetchone()
                            src_rate = float(src_curr[0]) if src_curr else 1.0
                            
                            converted_val = (val * src_rate) / base_rate
                            supplier_val = round(converted_val, 2)
                            supplier_curr_id = base_curr_id 
                            if not custom_note: desc += f" (Équiv: {supplier_val} DA)" 
                    
                    # 1. تسجيل العملية في حساب المورد (ينقص دين الذهب بالوزن val)
                    query_supplier = """
                        INSERT INTO SupplierTransactions 
                        (supplier_id, type, amount, currency_id, metal_type_id, description, transaction_date)
                        VALUES (%s, %s, %s, %s, %s, %s, NOW())
                    """
                    cursor.execute(query_supplier, (
                        supplier_id, trans_type, supplier_val,  
                        supplier_curr_id, metal_id, desc
                    ))
                    trans_id = cursor.lastrowid
                    
                    # 2. تسجيل العملية في الخزنة / الصندوق
                    if apply_to_coffre and coffre_id and paid_val > 0:
                        coffre_amount = paid_val if is_purchase else -paid_val
                        vault_trans_type = 'DEPOSIT' if is_purchase else 'WITHDRAWAL'
                        
                        # 🟢 التعديل الجوهري: تحديد العملة التي ستُسحب من الخزنة
                        # إذا كانت العملية Fixage، فنسحب الدينار (base_curr_id) بدلاً من معدن الذهب
                        vault_currency_id = base_curr_id if is_fixing else source_id
                        
                        query_vault = """
                            INSERT INTO MoneyTransactions 
                            (location_id, currency_id, amount, transaction_type, description, user_id, related_supplier_transaction_id, transaction_date)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                        """
                        cursor.execute(query_vault, (
                            coffre_id, vault_currency_id, coffre_amount, vault_trans_type,
                            f"Fournisseur ID: {supplier_id} | {desc}", user_id, trans_id
                        ))

                conn.commit()
                return True, "L'opération a été enregistrée avec succès."

        except Exception as e:
            if 'conn' in locals() and conn: conn.rollback()
            logging.error(f"Error in multi_mode settlement: {e}")
            return False, f"Erreur de base de données : {str(e)}"
