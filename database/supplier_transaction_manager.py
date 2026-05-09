# database/supplier_transaction_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal 
from .system_logger import log_methods 

@log_methods("SupplierTransactionManager")
class SupplierTransactionManager:
    """
    Gère les transactions financières et or avec les fournisseurs.
    Responsable de la conversion automatique des poids selon le titre du métal (Purity Conversion).
    """

    def __init__(self, db_instance):
        self.db = db_instance
        self._ensure_columns_exist()

    def _get_metal_purity(self, cursor, metal_id: int) -> float:
        """Helper pour récupérer la valeur de pureté d'un métal."""
        cursor.execute("SELECT purity_value FROM MetalTypes WHERE id = %s", (metal_id,))
        result = cursor.fetchone()
        return float(result[0]) if result else 0.0

    def _calculate_converted_weight(self, cursor, supplier_id: int, raw_weight: float, raw_metal_id: int) -> float:
        """
        Calcule le poids comptable (Accounted Weight) basé sur le métal de base du fournisseur.
        Formule : (Poids Brut * Pureté Brute) / Pureté Base Fournisseur
        """
        if raw_weight == 0 or not raw_metal_id:
            return 0.0

        # 1. Récupérer le métal de base du fournisseur
        cursor.execute("SELECT base_metal_type_id FROM Suppliers WHERE id = %s", (supplier_id,))
        supplier_res = cursor.fetchone()
        if not supplier_res or not supplier_res[0]:
            logging.warning(f"Le fournisseur {supplier_id} n'a pas de métal de base configuré. Pas de conversion.")
            return raw_weight # Fallback

        base_metal_id = supplier_res[0]

        # 2. Récupérer les puretés
        raw_purity = self._get_metal_purity(cursor, raw_metal_id)
        base_purity = self._get_metal_purity(cursor, base_metal_id)

        if base_purity == 0:
            return raw_weight

        # 3. Calculer
        converted = (raw_weight * raw_purity) / base_purity
        return round(converted, 3)
    
    def _ensure_columns_exist(self):
        """تحديث جدول المعاملات لإضافة جميع الأعمدة اللازمة للنظام المزدوج إذا لم تكن موجودة"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # قائمة بالأعمدة المفقودة في base.py والتي تحتاجها الواجهة
                columns_to_add = [
                    ("labor_price_per_gram", "DECIMAL(10, 2) DEFAULT 0"),
                    ("input_metal_type_id", "INT NULL"),
                    ("raw_weight", "DECIMAL(15, 3) DEFAULT 0"),
                    ("amount_debit", "DECIMAL(15, 2) DEFAULT 0"),
                    ("amount_credit", "DECIMAL(15, 2) DEFAULT 0"),
                    ("accounted_weight_debit", "DECIMAL(15, 3) DEFAULT 0"),
                    ("accounted_weight_credit", "DECIMAL(15, 3) DEFAULT 0")
                ]
                for col_name, col_def in columns_to_add:
                    try:
                        cursor.execute(f"ALTER TABLE SupplierTransactions ADD COLUMN {col_name} {col_def}")
                    except:
                        pass # العمود موجود مسبقاً
                conn.commit()
        except Exception as e:
            logging.error(f"Error updating schema: {e}")

    def add_transaction(self, supplier_id, trans_type, amount_money, 
                        weight_gold, metal_id, labor_price, notes):
        """
        إضافة معاملة مورد (شراء، دفع، إرجاع) مع دعم العمليات المختلطة.
        """
        try:
            w_gold = Decimal(str(weight_gold)) if weight_gold else Decimal('0.0')
            labor_p = Decimal(str(labor_price)) if labor_price else Decimal('0.0')
            money = Decimal(str(amount_money)) if amount_money else Decimal('0.0')

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()

                # 1. جلب بيانات المورد ونوع الذهب للتحويل
                cursor.execute("SELECT base_metal_type_id FROM Suppliers WHERE id = %s", (supplier_id,))
                res_sup = cursor.fetchone()
                base_metal_id = res_sup[0] if res_sup else None

                # حساب الوزن المحاسبي (Purity Conversion)
                accounted_weight = w_gold
                
                if w_gold > 0 and base_metal_id and metal_id and base_metal_id != metal_id:
                    cursor.execute("SELECT purity_value FROM MetalTypes WHERE id = %s", (base_metal_id,))
                    base_res = cursor.fetchone()
                    base_purity = Decimal(str(base_res[0])) if base_res else Decimal('0.0')
                    
                    cursor.execute("SELECT purity_value FROM MetalTypes WHERE id = %s", (metal_id,))
                    input_res = cursor.fetchone()
                    input_purity = Decimal(str(input_res[0])) if input_res else Decimal('0.0')
                    
                    if base_purity > 0:
                        accounted_weight = w_gold * (input_purity / base_purity)

                # 2. تحديد الدائن والمدين
                amount_debit = Decimal('0.0')
                amount_credit = Decimal('0.0')
                weight_debit = Decimal('0.0') 
                weight_credit = Decimal('0.0') 
                
                total_labor_cost = w_gold * labor_p
                final_description = f"{notes} | {w_gold}g"

                if trans_type == "PURCHASE" or trans_type == "PURCHASE_GOODS": 
                    weight_credit = accounted_weight
                    amount_credit = total_labor_cost + money
                    db_type = "PURCHASE_GOODS"
                    
                elif trans_type == "PAYMENT" or trans_type == "PAYMENT_MIXED" or trans_type == "PAYMENT_GOLD" or trans_type == "PAYMENT_CASH":
                    weight_debit = accounted_weight 
                    amount_debit = money            
                    
                    if w_gold > 0 and money > 0: db_type = "PAYMENT_MIXED"
                    elif w_gold > 0: db_type = "PAYMENT_GOLD"
                    else: db_type = "PAYMENT_CASH"

                elif trans_type == "RETURN" or trans_type == "RETURN_GOODS":
                    weight_debit = accounted_weight
                    amount_debit = total_labor_cost + money 
                    db_type = "RETURN_GOODS"
                    final_description = f"RETOURE: {notes}"
                else:
                    db_type = trans_type

                # تنفيذ الإضافة في سجل الموردين
                cursor.execute("""
                    INSERT INTO SupplierTransactions 
                    (supplier_id, type, description, 
                     amount_debit, amount_credit, 
                     accounted_weight_debit, accounted_weight_credit, 
                     labor_price_per_gram, input_metal_type_id,
                     raw_weight, transaction_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """, (supplier_id, db_type, final_description, 
                      amount_debit, amount_credit, 
                      weight_debit, weight_credit,
                      labor_p, metal_id, w_gold))
                
                # التعامل مع الصندوق (CashBox) - إذا كان الجدول موجوداً
                if trans_type == "PAYMENT" and money > 0:
                    try:
                        cursor.execute("""
                            INSERT INTO CashBox (type, amount, description, transaction_date)
                            VALUES ('OUT', %s, %s, NOW())
                        """, (money, f"Paiement Fournisseur {supplier_id}"))
                    except:
                        pass # تجاهل إذا لم يكن جدول CashBox مستخدماً في النسخة الحالية

                conn.commit()
                return True

        except Exception as e:
            logging.error(f"Transaction Error: {e}")
            return False
        
    def get_supplier_current_balance(self, supplier_id):
        """حساب الرصيد الحالي (المحدث)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM SupplierBalanceView WHERE supplier_id = %s", (supplier_id,))
                return cursor.fetchone() or {'money_balance_dzd': 0, 'gold_balance_grams': 0}
        except:
            return {'money_balance_dzd': 0, 'gold_balance_grams': 0}

    def get_supplier_balance(self, supplier_id):
        """حساب الرصيد الحالي للمورد (ذهب ومال)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT 
                        SUM(accounted_weight_credit) - SUM(accounted_weight_debit) as gold_balance,
                        SUM(amount_credit) - SUM(amount_debit) as money_balance
                    FROM SupplierTransactions
                    WHERE supplier_id = %s
                """, (supplier_id,))
                res = cursor.fetchone()
                cursor.execute("SELECT initial_balance_gold, initial_balance_money FROM Suppliers WHERE id=%s", (supplier_id,))
                init = cursor.fetchone()
                
                gold = (res[0] or 0) + (init[0] or 0)
                money = (res[1] or 0) + (init[1] or 0)
                
                return gold, money
        except:
            return 0.0, 0.0
        
    # --- Wrappers simplifiés pour l'UI ---

    def record_purchase(self, supplier_id: int, total_cost: float, weight: float, metal_type_id: int, description: str):
        """Achat de marchandise (Augmente la dette Or et Argent)."""
        return self.add_transaction(
            supplier_id=supplier_id, 
            trans_type='PURCHASE', 
            amount_money=total_cost, 
            weight_gold=weight, 
            metal_id=metal_type_id, 
            labor_price=0.0, 
            notes=description
        )

    def record_payment_cash(self, supplier_id: int, amount: float, description: str):
        """Paiement Espèces (Diminue la dette Argent)."""
        return self.add_transaction(
            supplier_id=supplier_id, 
            trans_type='PAYMENT', 
            amount_money=amount, 
            weight_gold=0.0, 
            metal_id=None, 
            labor_price=0.0, 
            notes=description
        )

    def record_payment_gold(self, supplier_id: int, weight: float, metal_type_id: int, description: str):
        """Paiement en Or/Casse (Diminue la dette Or)."""
        return self.add_transaction(
            supplier_id=supplier_id, 
            trans_type='PAYMENT', 
            amount_money=0.0, 
            weight_gold=weight, 
            metal_id=metal_type_id, 
            labor_price=0.0, 
            notes=description
        )

    def record_labor_cost(self, supplier_id: int, amount: float, description: str):
        """Frais de façon (Afacon) (Augmente la dette Argent uniquement)."""
        return self.add_transaction(
            supplier_id=supplier_id, 
            trans_type='PURCHASE', 
            amount_money=amount, 
            weight_gold=0.0, 
            metal_id=None, 
            labor_price=0.0, 
            notes=description
        )

    # --- Lecture et Historique ---
    def get_supplier_history(self, supplier_id, start_date=None, end_date=None):
        """جلب السجل مع فلترة التاريخ (مصحح لتجنب خطأ raw_metal_type_id)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT t.*, mt.name as metal_name
                    FROM SupplierTransactions t
                    LEFT JOIN MetalTypes mt ON t.input_metal_type_id = mt.id
                    WHERE t.supplier_id = %s
                """
                params = [supplier_id]

                if start_date and end_date:
                    query += " AND DATE(t.transaction_date) BETWEEN %s AND %s"
                    params.append(start_date)
                    params.append(end_date)

                query += " ORDER BY t.transaction_date DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"History error: {e}")
            return []
        
    def update_transaction(self, trans_id, new_weight=None, new_money=None, new_notes=None):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. جلب البيانات الحالية للمعاملة
                cursor.execute("""
                    SELECT type, input_metal_type_id, supplier_id, raw_weight, 
                           amount_debit, amount_credit, description 
                    FROM SupplierTransactions WHERE id = %s
                """, (trans_id,))
                res = cursor.fetchone()
                if not res: return False
                
                t_type, metal_id, supplier_id, old_weight, old_debit, old_credit, old_desc = res

                # 2. تحديد القيم النهائية (إذا لم يتم تمرير قيمة جديدة، نحتفظ بالقديمة)
                final_weight = new_weight if new_weight is not None else old_weight
                final_money = new_money if new_money is not None else (old_debit if "PAYMENT" in t_type else old_credit)
                final_notes = new_notes if new_notes is not None else old_desc

                # 3. حساب الوزن المحاسبي الجديد (Purity Conversion) 🟢 التعديل الأهم 🟢
                new_accounted_weight = self._calculate_converted_weight(cursor, supplier_id, final_weight, metal_id)

                # 4. التحديث بناءً على نوع المعاملة
                sql = ""
                if "PURCHASE" in t_type or "RETURN" in t_type: # الدائن
                    sql = """
                        UPDATE SupplierTransactions 
                        SET raw_weight = %s, accounted_weight_credit = %s, 
                            amount_credit = %s, description = %s
                        WHERE id = %s
                    """
                else: # المدين (PAYMENT)
                    sql = """
                        UPDATE SupplierTransactions 
                        SET raw_weight = %s, accounted_weight_debit = %s, 
                            amount_debit = %s, description = %s
                        WHERE id = %s
                    """
                
                cursor.execute(sql, (final_weight, new_accounted_weight, final_money, final_notes, trans_id))
                
                # 5. تحديث الصندوق إذا كان مرتبطاً
                try:
                    cursor.execute("""
                        UPDATE CashBox SET amount = %s 
                        WHERE related_supplier_transaction_id = %s
                    """, (final_money, trans_id))
                except:
                    pass

                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Update transaction error: {e}")
            return False
        
    def delete_transaction(self, trans_id: int) -> bool:
        """Supprime une transaction (Correction d'erreur)."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM SupplierTransactions WHERE id = %s", (trans_id,))
                conn.commit()
                logging.info(f"Transaction {trans_id} supprimée.")
                return True
        except Exception as e:
            logging.error(f"Erreur suppression transaction {trans_id}: {e}")
            return False