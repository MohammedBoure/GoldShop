# database/supplier_transaction_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal 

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
        """تحديث جدول المعاملات لإضافة أعمدة المصنعية إذا لم تكن موجودة"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # إضافة عمود سعر المصنعية للغرام
                try:
                    cursor.execute("ALTER TABLE SupplierTransactions ADD COLUMN labor_price_per_gram DECIMAL(10, 2) DEFAULT 0")
                except: pass
                # إضافة عمود نوع الذهب المدخل (للحفظ التاريخي)
                try:
                    cursor.execute("ALTER TABLE SupplierTransactions ADD COLUMN input_metal_type_id INT NULL")
                except: pass
                conn.commit()
        except Exception as e:
            logging.error(f"Error updating schema: {e}")

    def add_transaction(self, supplier_id, trans_type, amount_money, 
                        weight_gold, metal_id, labor_price, notes):
        """
        إضافة معاملة مورد (شراء، دفع، إرجاع) مع دعم العمليات المختلطة.
        """
        try:
            # تحويل المدخلات إلى Decimal لتجنب خطأ العمليات الحسابية
            # نستخدم str() لضمان دقة التحويل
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
                        # المعادلة: الوزن * (العيار المدخل / عيار المورد)
                        accounted_weight = w_gold * (input_purity / base_purity)

                # 2. تحديد الدائن والمدين
                amount_debit = Decimal('0.0')
                amount_credit = Decimal('0.0')
                weight_debit = Decimal('0.0') # لنا (إنقاص الدين)
                weight_credit = Decimal('0.0') # علينا (زيادة الدين)
                
                # حساب إجمالي المصنعية
                total_labor_cost = w_gold * labor_p

                final_description = f"{notes} | {w_gold}g"

                if trans_type == "PURCHASE": 
                    # شراء: يزيد الدين (وزن ومال)
                    weight_credit = accounted_weight
                    # الدين المالي = المصنعية + المبلغ الإضافي (إن وجد)
                    amount_credit = total_labor_cost + money
                    db_type = "PURCHASE_GOODS"
                    
                elif trans_type == "PAYMENT":
                    # دفع: ينقص الدين (وزن ومال معاً)
                    # هنا التغيير الجوهري: نسمح بخصم الاثنين معاً
                    weight_debit = accounted_weight # خصم الذهب المدفوع
                    amount_debit = money            # خصم المال المدفوع
                    
                    # تحديد النوع للتوضيح في قاعدة البيانات
                    if w_gold > 0 and money > 0: db_type = "PAYMENT_MIXED"
                    elif w_gold > 0: db_type = "PAYMENT_GOLD"
                    else: db_type = "PAYMENT_CASH"

                elif trans_type == "RETURN":
                    # مرتجع: ينقص الدين (عكس الشراء تماماً)
                    weight_debit = accounted_weight
                    amount_debit = total_labor_cost + money # نسترجع المصنعية أيضاً
                    db_type = "RETURN_GOODS"
                    final_description = f"RETOURE: {notes}"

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
                
                # التعامل مع الصندوق (CashBox)
                # 1. إذا كان دفع مال (نقد خرج من الصندوق)
                if trans_type == "PAYMENT" and money > 0:
                     cursor.execute("""
                        INSERT INTO CashBox (type, amount, description, transaction_date)
                        VALUES ('OUT', %s, %s, NOW())
                    """, (money, f"Paiement Fournisseur {supplier_id}"))
                
                # 2. إذا كان شراء ودفعنا عربون (Money في الشراء يعتبر دين علينا وليس دفعاً فورياً في هذا التصميم)
                # ملاحظة: في نظامك الحالي "Achat" تعني شراء بالدين. المبلغ في خانة المال يضاف للدين.
                # إذا كنت تريد اعتبار المبلغ في "الشراء" دفعة مقدمة، أخبرني لتعديلها.
                # حالياً: Achat Money = تكلفة إضافية (مثل الكسر).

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
                # نستخدم الـ View للحصول على أدق نتيجة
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
                # إضافة الأرصدة الافتتاحية من جدول الموردين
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
            supplier_id, 'PURCHASE_GOODS', description,
            amount_credit=total_cost, # On doit l'argent
            raw_weight=weight, raw_metal_type_id=metal_type_id
        )

    def record_payment_cash(self, supplier_id: int, amount: float, description: str):
        """Paiement Espèces (Diminue la dette Argent)."""
        return self.add_transaction(
            supplier_id, 'PAYMENT_CASH', description,
            amount_debit=amount # On a payé
        )

    def record_payment_gold(self, supplier_id: int, weight: float, metal_type_id: int, description: str):
        """Paiement en Or/Casse (Diminue la dette Or)."""
        return self.add_transaction(
            supplier_id, 'PAYMENT_GOLD', description,
            raw_weight=weight, raw_metal_type_id=metal_type_id
            # La conversion se fait dans add_transaction pour remplir accounted_weight_debit
        )

    def record_labor_cost(self, supplier_id: int, amount: float, description: str):
        """Frais de façon (Afacon) (Augmente la dette Argent uniquement)."""
        return self.add_transaction(
            supplier_id, 'LABOR_COST', description,
            amount_credit=amount
        )

    # --- Lecture et Historique ---
    def get_supplier_history(self, supplier_id, start_date=None, end_date=None):
        """جلب السجل مع فلترة التاريخ"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT t.*, mt.name as metal_name
                    FROM SupplierTransactions t
                    LEFT JOIN MetalTypes mt ON t.raw_metal_type_id = mt.id
                    WHERE t.supplier_id = %s
                """
                params = [supplier_id]

                # إضافة شرط التاريخ إذا وجد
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
        
    def update_transaction(self, trans_id, new_weight, new_money, new_notes):
        """تحديث بيانات المعاملة"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # 1. أولاً نعرف نوع العملية لتحديد أي عمود نعدل (Debit أو Credit)
                cursor.execute("SELECT type FROM SupplierTransactions WHERE id = %s", (trans_id,))
                res = cursor.fetchone()
                if not res: return False
                t_type = res[0]

                # تحديث الوزن (Accounted & Raw) والمال
                # ملاحظة: هذا تحديث مبسط. في النظام المعقد جداً يجب إعادة حساب التحويل، 
                # لكن هنا سنفترض أن المستخدم يعدل القيمة الصافية.
                
                sql = ""
                # إذا كانت شراء (دين علينا) -> نعدل Credit
                if "PURCHASE" in t_type:
                    sql = """
                        UPDATE SupplierTransactions 
                        SET raw_weight = %s, accounted_weight_credit = %s, 
                            amount_credit = %s, description = %s
                        WHERE id = %s
                    """
                # إذا كانت دفع أو إرجاع (دين لنا) -> نعدل Debit
                else:
                    sql = """
                        UPDATE SupplierTransactions 
                        SET raw_weight = %s, accounted_weight_debit = %s, 
                            amount_debit = %s, description = %s
                        WHERE id = %s
                    """
                
                cursor.execute(sql, (new_weight, new_weight, new_money, new_notes, trans_id))
                
                # تحديث الصندوق أيضاً إذا كانت المعاملة مرتبطة به
                # (إذا عدلت المبلغ في الدفع، يجب تعديل المبلغ في الصندوق)
                cursor.execute("""
                    UPDATE CashBox SET amount = %s 
                    WHERE related_supplier_transaction_id = %s
                """, (new_money, trans_id))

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