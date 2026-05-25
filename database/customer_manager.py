# database/managers/customer_manager.py

import logging
import math
from typing import List, Dict, Optional
from .system_logger import log_methods 

@log_methods("CustomerManager")
class CustomerManager:
    def __init__(self, db_instance):
        self.db = db_instance

    def add_customer(self, name: str, phone: str = "", address: str = "", notes: str = "") -> Optional[int]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "INSERT INTO Clients (name, phone, address, notes) VALUES (%s, %s, %s, %s)"
                cursor.execute(query, (name, phone, address, notes))
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            return None

    def get_all_customers_with_balances(self) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                cursor.execute("SELECT id, code, symbol FROM Currencies")
                currencies = {c['id']: c for c in cursor.fetchall()}
                dzd_id = next((k for k, v in currencies.items() if v['code'] == 'DZD'), 1)
                gold_id = next((k for k, v in currencies.items() if v['code'] == 'OR' or 'g' in v['symbol'].lower()), 4)

                cursor.execute("SELECT * FROM Clients ORDER BY name ASC")
                clients = cursor.fetchall()
                clients_dict = {c['id']: dict(c, amanat_map={}, debts_map={}) for c in clients}

                # 1. 🟢 حساب الأمانات فقط (إيداعات - سحوبات)
                # تم التعديل: استثناء التسبيقات (ACOMPTE_VENTE) وتسديد الديون (REGLEMENT_DETTE) لتبقى الأمانة صافية
                cursor.execute("""
                    SELECT client_id, currency_id, 
                           SUM(CASE 
                               WHEN transaction_type = 'DEPOSIT' 
                                    AND description NOT LIKE 'REGLEMENT_DETTE|%%' 
                                    AND description NOT LIKE 'ACOMPTE_VENTE|%%' 
                               THEN amount 
                               WHEN transaction_type = 'WITHDRAWAL' THEN -amount 
                               ELSE 0 
                           END) as net_balance
                    FROM ClientWalletTransactions
                    GROUP BY client_id, currency_id
                """)
                for row in cursor.fetchall():
                    cid = row['client_id']
                    if cid in clients_dict:
                        clients_dict[cid]['amanat_map'][row['currency_id']] = float(row['net_balance'])

                # 2. 🔴 حساب الديون الافتتاحية القديمة
                cursor.execute("""
                    SELECT partner_id, currency_id, metal_type_id, SUM(initial_amount) as init_bal
                    FROM PartnerInitialBalances 
                    WHERE partner_type = 'CLIENT'
                    GROUP BY partner_id, currency_id, metal_type_id
                """)
                for row in cursor.fetchall():
                    cid = row['partner_id']
                    if cid in clients_dict:
                        cur_id = row['currency_id'] if row['currency_id'] else gold_id
                        clients_dict[cid]['debts_map'][cur_id] = clients_dict[cid]['debts_map'].get(cur_id, 0.0) + float(row['init_bal'])

                # 3. 🔴 حساب ديون الفواتير المتبقية (مسجلة مع المنتوج)
                cursor.execute("""
                    SELECT client_id, SUM(GREATEST(0, total_facon - paid_amount)) as dzd_debt, SUM(remaining_weight) as gold_debt
                    FROM Sales WHERE payment_status != 'Paid' GROUP BY client_id
                """)
                for row in cursor.fetchall():
                    cid = row['client_id']
                    if cid in clients_dict:
                        dzd_debt = float(row['dzd_debt'] or 0)
                        gold_debt = float(row['gold_debt'] or 0)
                        if dzd_debt > 0: clients_dict[cid]['debts_map'][dzd_id] = clients_dict[cid]['debts_map'].get(dzd_id, 0.0) + dzd_debt
                        if gold_debt > 0: clients_dict[cid]['debts_map'][gold_id] = clients_dict[cid]['debts_map'].get(gold_id, 0.0) + gold_debt

                # 4. تجميع البيانات
                result = []
                for cid, cdata in clients_dict.items():
                    amanat_list = []
                    for cur_id, bal in cdata['amanat_map'].items():
                        if abs(bal) > 0.001:  
                            cur_info = currencies.get(cur_id, {'code': 'UNK', 'symbol': ''})
                            amanat_list.append({'currency_id': cur_id, 'code': cur_info['code'], 'symbol': cur_info['symbol'], 'amount': bal})
                    cdata['amanat'] = amanat_list
                    del cdata['amanat_map']
                    
                    debts_list = []
                    for cur_id, debt in cdata['debts_map'].items():
                        if debt > 0.001:
                            cur_info = currencies.get(cur_id, {'code': 'UNK', 'symbol': ''})
                            debts_list.append({'currency_id': cur_id, 'code': cur_info['code'], 'symbol': cur_info['symbol'], 'amount': debt})
                    cdata['debts'] = debts_list
                    del cdata['debts_map']
                    
                    # دعم رجعي لواجهة المبيعات
                    balances_sim = {}
                    for a in cdata['amanat']: balances_sim[a['currency_id']] = balances_sim.get(a['currency_id'], 0.0) + a['amount']
                    for d in cdata['debts']: balances_sim[d['currency_id']] = balances_sim.get(d['currency_id'], 0.0) - d['amount']
                    
                    cdata['balances'] = []
                    for cur_id, bal in balances_sim.items():
                        if abs(bal) > 0.001:
                            cur_info = currencies.get(cur_id, {'code': 'UNK', 'symbol': ''})
                            cdata['balances'].append({'currency_id': cur_id, 'code': cur_info['code'], 'symbol': cur_info['symbol'], 'balance': bal})

                    result.append(cdata)

                return result
        except Exception as e:
            logging.error(f"Erreur balances: {e}")
            return []

    def get_clients_paginated(self, search_text: str = "", limit: int = 50, offset: int = 0) -> list:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # 🟢 التعديل هنا: جلب رصيد الأمانات/التسبيقات (المبالغ غير المستهلكة)
                query = """
                    SELECT c.*, 
                        COALESCE((SELECT SUM(CASE 
                                WHEN transaction_type = 'DEPOSIT' THEN amount 
                                WHEN transaction_type = 'WITHDRAWAL' THEN -amount 
                                ELSE 0 
                            END) 
                         FROM ClientWalletTransactions 
                         WHERE client_id = c.id AND currency_id = 1), 0) AS total_amanat_dzd,
                         
                        COALESCE((SELECT SUM(CASE 
                                WHEN transaction_type = 'DEPOSIT' THEN amount 
                                WHEN transaction_type = 'WITHDRAWAL' THEN -amount 
                                ELSE 0 
                            END) 
                         FROM ClientWalletTransactions 
                         WHERE client_id = c.id AND currency_id = 4), 0) AS total_amanat_gold
                    FROM Clients c
                """
                params = []
                if search_text:
                    query += " WHERE c.name LIKE %s OR c.phone LIKE %s"
                    search_pattern = f"%{search_text}%"
                    params.extend([search_pattern, search_pattern])
                query += " ORDER BY c.name ASC LIMIT %s OFFSET %s"
                params.extend([limit, offset])
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            return []
        
    def get_customer_by_id(self, client_id):
        """جلب بيانات زبون محدد بواسطة المعرف الخاص به"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Clients WHERE id = %s", (client_id,))
                return cursor.fetchone()
        except Exception as e:
            print(f"Error fetching customer by id: {e}")
            return None

    def add_transaction(self, client_id: int, trans_type: str, amount: float, currency_id: int, description: str, user_id: int = 1) -> Optional[int]:
        if trans_type not in ('DEPOSIT', 'WITHDRAWAL') or amount <= 0: return None 
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT code, symbol FROM Currencies WHERE id = %s", (currency_id,))
                curr = cursor.fetchone()
                is_gold = False
                if curr and (curr['code'] == 'OR' or 'g' in curr['symbol'].lower()):
                    is_gold = True

                # 🟢 التعديل الجوهري: نتحقق هل هذه الدفعة مخصصة لتسديد دين أم أنها مجرد أمانة
                is_debt_payment = description and ("Règlement de dette" in description or "REGLEMENT_DETTE" in description)

                # إذا كان سحباً، أو كان إيداعاً عادياً (أمانة) ولم يُطلب تسديد الدين صراحةً
                if trans_type == 'WITHDRAWAL' or not is_debt_payment:
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions 
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, %s, %s, %s, %s, %s, NOW())
                    """, (client_id, currency_id, trans_type, amount, description, user_id))
                    conn.commit()
                    return cursor.lastrowid

                # =========================================================================
                # كود تسديد الديون (يعمل فقط إذا جاءت الدفعة من زر "Régler Dette")
                # =========================================================================
                remaining_payment = amount
                debt_paid = 0.0

                if is_gold:
                    cursor.execute("SELECT id, remaining_weight, paid_weight FROM Sales WHERE client_id = %s AND remaining_weight > 0 ORDER BY sale_date ASC", (client_id,))
                    for sale in cursor.fetchall():
                        if remaining_payment <= 0.001: break
                        debt_grams = float(sale['remaining_weight'])
                        to_pay = min(remaining_payment, debt_grams)
                        cursor.execute("UPDATE Sales SET remaining_weight = remaining_weight - %s, paid_weight = paid_weight + %s WHERE id = %s", (to_pay, to_pay, sale['id']))
                        remaining_payment -= to_pay
                        debt_paid += to_pay
                else:
                    cursor.execute("SELECT id, final_amount, paid_amount, total_facon FROM Sales WHERE client_id = %s AND paid_amount < total_facon ORDER BY sale_date ASC", (client_id,))
                    for sale in cursor.fetchall():
                        if remaining_payment <= 0.001: break
                        unpaid_facon = max(0.0, float(sale['total_facon']) - float(sale['paid_amount']))
                        if unpaid_facon <= 0: continue
                        to_pay = min(remaining_payment, unpaid_facon)
                        cursor.execute("UPDATE Sales SET paid_amount = paid_amount + %s, payment_status = 'Partial' WHERE id = %s", (to_pay, sale['id']))
                        remaining_payment -= to_pay
                        debt_paid += to_pay

                cursor.execute("UPDATE Sales SET payment_status = 'Paid' WHERE client_id = %s AND remaining_weight <= 0.001 AND paid_amount >= (total_facon - 0.001)", (client_id,))

                first_id = None
                amanat_amount = remaining_payment

                if debt_paid > 0.001:
                    desc = f"REGLEMENT_DETTE|{description} (Règlement Dette)" if description else "REGLEMENT_DETTE|Règlement Dette"
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions 
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, %s, 'DEPOSIT', %s, %s, %s, NOW())
                    """, (client_id, currency_id, debt_paid, desc, user_id))
                    first_id = cursor.lastrowid

                # إذا دفع الزبون مبلغاً أكبر من دينه، الباقي يتحول إلى أمانة صافية
                if amanat_amount > 0.001:
                    desc = f"{description} (Amanat)" if (description and debt_paid > 0) else (description or "Dépôt Amanat")
                    cursor.execute("""
                        INSERT INTO ClientWalletTransactions 
                        (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                        VALUES (%s, %s, 'DEPOSIT', %s, %s, %s, NOW())
                    """, (client_id, currency_id, amanat_amount, desc, user_id))
                    if not first_id: first_id = cursor.lastrowid

                conn.commit()
                return first_id

        except Exception as e:
            return None

    def add_amanat_transaction(self, client_id: int, trans_type: str, amount: float,
                               currency_id: int, description: str = "", user_id: int = 1,
                               cash_transaction: Optional[Dict] = None) -> Optional[int]:
        """
        Stores an amanat movement and its optional treasury movement atomically.

        This is intended for ordinary wallet deposits/withdrawals, including
        non-DZD currencies. Debt-settlement flows remain in add_transaction().
        """
        conn = None
        try:
            amount = float(amount or 0)
            if trans_type not in ('DEPOSIT', 'WITHDRAWAL') or not math.isfinite(amount) or amount <= 0:
                return None
            if cash_transaction is not None and not cash_transaction.get('location_id'):
                logging.warning(f"Rejected cash-linked amanat without location for client {client_id}.")
                return None

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            if trans_type == 'WITHDRAWAL':
                cursor.execute("""
                    SELECT transaction_type, amount, description
                    FROM ClientWalletTransactions
                    WHERE client_id = %s AND currency_id = %s
                    FOR UPDATE
                """, (client_id, currency_id))
                available = 0.0
                for row in cursor.fetchall():
                    row_amount = float(row.get('amount') or 0)
                    row_description = str(row.get('description') or '')
                    if (
                        row.get('transaction_type') == 'DEPOSIT'
                        and not row_description.startswith('REGLEMENT_DETTE|')
                        and not row_description.startswith('ACOMPTE_VENTE|')
                    ):
                        available += row_amount
                    elif row.get('transaction_type') == 'WITHDRAWAL':
                        available -= row_amount
                if amount > available + 0.001:
                    conn.rollback()
                    return None

            cursor.execute("""
                INSERT INTO ClientWalletTransactions
                (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
            """, (client_id, currency_id, trans_type, amount, description, user_id))
            transaction_id = cursor.lastrowid

            if cash_transaction is not None:
                cash_amount = amount if trans_type == 'DEPOSIT' else -amount
                cursor.execute("""
                    INSERT INTO MoneyTransactions
                    (transaction_date, location_id, currency_id, amount, transaction_type,
                     description, session_id, client_id, user_id)
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    cash_transaction['location_id'],
                    currency_id,
                    cash_amount,
                    trans_type,
                    cash_transaction.get('description') or f"Amanat | {description}",
                    cash_transaction.get('session_id'),
                    client_id,
                    user_id,
                ))

            conn.commit()
            return transaction_id
        except Exception as e:
            if conn:
                conn.rollback()
            logging.error(f"Error storing atomic amanat transaction for client {client_id}: {e}")
            return None
        finally:
            if conn:
                conn.close()

    def get_customer_history(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # تم التعديل: تحويل الوصف المخفي إلى حالات برمجية لتلوين الواجهة بشكل صحيح
                query = """
                    SELECT t.id, t.client_id, t.currency_id, t.amount, t.description, t.user_id, t.transaction_date,
                           CASE 
                               WHEN t.description LIKE 'ACOMPTE_VENTE|%%' THEN 'SALE_ACOMPTE'
                               WHEN t.description LIKE 'REGLEMENT_DETTE|%%' THEN 'DEBT_PAYMENT'
                               ELSE t.transaction_type
                           END as transaction_type,
                           u.username as user_name, c.code as currency_code, c.symbol as currency_symbol
                    FROM ClientWalletTransactions t
                    LEFT JOIN Users u ON t.user_id = u.id
                    LEFT JOIN Currencies c ON t.currency_id = c.id
                    WHERE t.client_id = %s ORDER BY t.transaction_date DESC
                """
                cursor.execute(query, (client_id,))
                return cursor.fetchall()
        except Exception as e: return []
            
    def update_customer(self, client_id: int, name: str, phone: str, address: str, notes: str) -> bool:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE Clients SET name=%s, phone=%s, address=%s, notes=%s WHERE id=%s"
                cursor.execute(query, (name, phone, address, notes, client_id))
                conn.commit()
                return True
        except Exception as e: return False

    def delete_wallet_transaction(self, transaction_id):
        """حذف دفعة حرة من سجل الزبون وإرجاع رصيده كما كان"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM ClientWalletTransactions WHERE id = %s", (transaction_id,))
                conn.commit()
                return True
        except Exception as e:
            print(f"Error deleting wallet transaction: {e}")
            return False
        
    def cancel_sale_payment(self, sale_id, amount_to_remove):
        """إلغاء دفعة مسجلة على فاتورة معينة وتحديث حالتها"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE Sales 
                    SET paid_amount = paid_amount - %s,
                        payment_status = 'Partial'
                    WHERE id = %s
                """, (amount_to_remove, sale_id))
                conn.commit()
                return True
        except Exception as e:
            print(f"Error canceling sale payment: {e}")
            return False

    def update_wallet_transaction(self, transaction_id: int, new_amount: float, new_description: str) -> bool:
        """
        لتعديل مبلغ أو تفاصيل دفعة سابقة
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE ClientWalletTransactions 
                    SET amount = %s, description = %s 
                    WHERE id = %s
                """, (new_amount, new_description, transaction_id))
                conn.commit()
                return True
        except Exception as e:
            import logging
            logging.error(f"Error updating transaction: {e}")
            return False
        
    def cancel_versement(self, transaction_id: int):
        """
        حذف دفعة وإلغاء أثرها من الصندوق وحساب الزبون
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. جلب تفاصيل العملية قبل حذفها
                cursor.execute("SELECT * FROM ClientWalletTransactions WHERE id = %s", (transaction_id,))
                trans = cursor.fetchone()
                if not trans: return False

                # 2. حذف العملية من سجل الزبون
                cursor.execute("DELETE FROM ClientWalletTransactions WHERE id = %s", (transaction_id,))
                
                # 3. حذف العملية المقابلة لها في الصندوق (MoneyTransactions)
                # لا يوجد رابط مباشر قديم لهذه العمليات، فنضيق المطابقة قدر الإمكان.
                cash_type = 'DEPOSIT' if trans['transaction_type'] == 'DEPOSIT' else 'WITHDRAWAL'
                cash_amount = float(trans['amount']) if cash_type == 'DEPOSIT' else -float(trans['amount'])
                cursor.execute("""
                    DELETE FROM MoneyTransactions 
                    WHERE client_id = %s
                      AND currency_id = %s
                      AND amount = %s
                      AND transaction_type = %s
                      AND transaction_date >= %s
                    ORDER BY transaction_date ASC
                    LIMIT 1
                """, (
                    trans['client_id'],
                    trans['currency_id'],
                    cash_amount,
                    cash_type,
                    trans['transaction_date'],
                ))
                
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error canceling versement: {e}")
            return False
