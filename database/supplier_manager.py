# database/managers/supplier_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional

class SupplierManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def add_supplier(self, name, phone, address, base_metal, bal_gold, bal_money):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO Suppliers (name, phone, address, base_metal_type_id, initial_balance_gold, initial_balance_money)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (name, phone, address, base_metal, bal_gold, bal_money))
                conn.commit()
                return cursor.lastrowid
        except: return None

    def update_supplier(self, sid, name, phone, address, base_metal, bal_gold, bal_money):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE Suppliers SET name=%s, phone=%s, address=%s, base_metal_type_id=%s, 
                    initial_balance_gold=%s, initial_balance_money=%s WHERE id=%s
                """, (name, phone, address, base_metal, bal_gold, bal_money, sid))
                conn.commit()
                return True
        except: return False

    def delete_supplier(self, sid):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM SupplierTransactions WHERE supplier_id=%s", (sid,))
                if cursor.fetchone()[0] > 0: return False
                cursor.execute("DELETE FROM Suppliers WHERE id=%s", (sid,))
                conn.commit()
                return True
        except: return False

    def get_all_suppliers(self):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT s.*, m.name as base_metal_name 
                    FROM Suppliers s LEFT JOIN MetalTypes m ON s.base_metal_type_id = m.id
                    ORDER BY s.name ASC
                """)
                return cursor.fetchall()
        except: return []

    def get_supplier_current_balance(self, supplier_id):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT money_balance_dzd, gold_balance_grams 
                    FROM SupplierBalanceView WHERE supplier_id = %s
                """, (supplier_id,))
                return cursor.fetchone()
        except: return None

    # =========================================================================
    #  Gestion des Paiements Fournisseur (تسديد المورد)
    # =========================================================================
    def add_transaction(self, supplier_id, trans_type, amount_money=0, weight_gold=0, description=""):
        """
        تسجيل عملية مالية أو ذهبية مع المورد (تسجيل الدين/الاستحقاق فقط).
        ملاحظة: الخصم الفعلي من الصندوق يتم عبر CashBoxManager في الواجهة.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                amount_debit = 0; amount_credit = 0
                weight_debit = 0; weight_credit = 0
                
                if trans_type in ['PAYMENT_CASH']:
                    amount_debit = amount_money
                    # تمت إزالة الكود الذي يحاول الكتابة في CashBox القديم
                    
                elif trans_type in ['PAYMENT_GOLD']:
                    weight_debit = weight_gold

                elif trans_type == 'PURCHASE_GOODS':
                    amount_credit = amount_money
                    weight_credit = weight_gold

                cursor.execute("""
                    INSERT INTO SupplierTransactions 
                    (supplier_id, type, description, amount_debit, amount_credit, accounted_weight_debit, accounted_weight_credit, transaction_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                """, (supplier_id, trans_type, description, amount_debit, amount_credit, weight_debit, weight_credit))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur transaction fournisseur: {e}")
            return False
        
    def add_flexible_transaction(self, supplier_id, action, method, money, gold, desc):
        """
        دالة مرنة للتعامل مع الزيادة والنقصان في ديون الموردين.
        تسجل الحركة في SupplierTransactions فقط لتتبع الديون.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                amount_debit = 0; amount_credit = 0
                weight_debit = 0; weight_credit = 0
                
                # تحديد نوع العملية
                db_trans_type = "PURCHASE" if action == "CREDIT" else "PAYMENT"

                # 1. حالة التعامل بالمال (MONEY)
                if method == "MONEY":
                    if action == "CREDIT": 
                        amount_credit = money
                    else: 
                        amount_debit = money
                        # تمت إزالة الكود الذي يسبب الخطأ (INSERT INTO CashBox)

                # 2. حالة التعامل بالذهب (GOLD)
                elif method == "GOLD":
                    if action == "CREDIT": 
                        weight_credit = gold
                    else: 
                        weight_debit = gold

                # تنفيذ الإضافة في سجل الموردين
                cursor.execute("""
                    INSERT INTO SupplierTransactions 
                    (supplier_id, type, description, amount_debit, amount_credit, accounted_weight_debit, accounted_weight_credit, transaction_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                """, (supplier_id, db_trans_type, desc, amount_debit, amount_credit, weight_debit, weight_credit))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Transaction error: {e}")
            return False
        
    def get_supplier_history(self, supplier_id):
        """جلب جميع حركات المورد مرتبة بالتاريخ"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT * FROM SupplierTransactions 
                    WHERE supplier_id = %s 
                    ORDER BY transaction_date DESC
                """
                cursor.execute(query, (supplier_id,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"History error: {e}")
            return []

    def delete_transaction(self, trans_id):
        """حذف معاملة (مع عكس تأثيرها في الأرصدة تلقائياً عند إعادة الحساب)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # 1. حذف من المعاملات المالية (الجديدة) إذا كانت مرتبطة به
                # نستهدف MoneyTransactions بدلاً من CashBox القديم
                cursor.execute("DELETE FROM MoneyTransactions WHERE related_supplier_transaction_id = %s", (trans_id,))
                
                # 2. حذف المعاملة نفسها من سجل الموردين
                cursor.execute("DELETE FROM SupplierTransactions WHERE id = %s", (trans_id,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Delete transaction error: {e}")
            return False

    def update_transaction_notes(self, trans_id, new_notes, new_money, new_weight):
        """تعديل معاملة (الملاحظات والقيم)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE SupplierTransactions 
                    SET description = %s, 
                        amount_credit = CASE WHEN type LIKE 'PURCHASE%%' THEN %s ELSE amount_credit END,
                        amount_debit = CASE WHEN type LIKE 'PAYMENT%%' OR type LIKE 'RETURN%%' THEN %s ELSE amount_debit END,
                        raw_weight = %s
                    WHERE id = %s
                """, (new_notes, new_money, new_money, new_weight, trans_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Update error: {e}")
            return False