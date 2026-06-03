# database/treasury_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from .system_logger import log_methods 

@log_methods("TreasuryManager")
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
        

    def add_treasury_metal(self, location_id: int, currency_id: int, 
                           description: str, is_assayed: bool = False, 
                           gross_weight: float = 0.0, loss_weight: float = 0.0, 
                           purity: float = 0.0) -> Optional[int]: # Change None to 0.0
        """
        إضافة قطعة فيزيائية مع تجنب إدخال القيمة يدوياً في الأعمدة المولدة (net_weight).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # 🟢 إزالة net_weight من الاستعلام لأن قاعدة البيانات تحسبه تلقائياً
                query = """
                    INSERT INTO TreasuryMetals 
                    (location_id, currency_id, description, gross_weight, loss_weight, purity, is_assayed, status, added_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'AVAILABLE', NOW())
                """
                # نرسل الإجمالي والخسارة، وسيقوم الجدول بحساب الصافي: net = gross - loss
                params = (location_id, currency_id, description, gross_weight, loss_weight, purity, is_assayed)
                cursor.execute(query, params)
                metal_id = cursor.lastrowid
                conn.commit()
                
                import logging
                logging.info(f"✅ Pièce physique ajoutée: Loc {location_id}, Gross {gross_weight}g")
                return metal_id
                
        except Exception as e:
            import logging
            logging.error(f"❌ Erreur lors de l'ajout du métal physique: {e}")
            return None

    def add_treasury_metal_with_ledger(self, location_id: int, currency_id: int,
                                       gross_weight: float, loss_weight: float,
                                       purity: float, is_assayed: bool,
                                       description: str = ""):
        conn = None
        try:
            net_weight = max(0.0, float(gross_weight or 0) - float(loss_weight or 0))
            if net_weight <= 0:
                return False, "Le poids net doit être supérieur à zéro.", None

            conn = self.db.get_raw_connection()
            if hasattr(conn, 'start_transaction'):
                conn.start_transaction()
            cursor = conn.cursor()

            cursor.execute(
                """
                    INSERT INTO TreasuryMetals
                    (location_id, currency_id, description, gross_weight, loss_weight, purity, is_assayed, status, added_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'AVAILABLE', NOW())
                """,
                (location_id, currency_id, description, gross_weight, loss_weight, purity, is_assayed),
            )
            metal_id = cursor.lastrowid
            ledger_desc = (
                f"Entrée pièce #{metal_id}: Brut {float(gross_weight):.3f}g, "
                f"Perte {float(loss_weight or 0):.3f}g, Net {net_weight:.3f}g, "
                f"Titre {float(purity or 0):.1f}‰"
            )
            if description:
                ledger_desc = f"{ledger_desc} | {description}"
            cursor.execute(
                """
                    INSERT INTO MoneyTransactions
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'DEPOSIT', %s, NOW())
                """,
                (location_id, currency_id, net_weight, ledger_desc),
            )
            conn.commit()
            return True, "Pièce ajoutée et enregistrée dans le journal.", metal_id
        except Exception as e:
            if conn:
                conn.rollback()
            logging.error(f"Erreur add_treasury_metal_with_ledger: {e}")
            return False, str(e), None
        finally:
            if conn:
                conn.close()

    def assay_direct_metal_with_ledger(self, location_id: int, source_currency_id: int,
                                       result_currency_id: int, gross_weight: float,
                                       loss_weight: float, purity: float,
                                       description: str = ""):
        conn = None
        try:
            gross = float(gross_weight or 0)
            loss = float(loss_weight or 0)
            title = float(purity or 0)
            if gross <= 0 or loss < 0 or loss >= gross:
                return False, "Verifiez le poids brut et la perte.", None
            if title <= 0:
                return False, "Le titre apres titrage est obligatoire.", None

            net_weight = gross - loss
            conn = self.db.get_raw_connection()
            if hasattr(conn, 'start_transaction'):
                conn.start_transaction()
            cursor = conn.cursor()

            base_desc = (
                f"Titrage direct: Brut {gross:.3f}g, Perte {loss:.3f}g, "
                f"Net {net_weight:.3f}g, Titre {title:.1f}‰"
            )
            if description:
                base_desc = f"{base_desc} | {description}"

            cursor.execute(
                """
                    INSERT INTO MoneyTransactions
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'WITHDRAWAL', %s, NOW())
                """,
                (location_id, source_currency_id, -abs(gross), f"{base_desc} | Sortie brut"),
            )
            cursor.execute(
                """
                    INSERT INTO TreasuryMetals
                    (location_id, currency_id, description, gross_weight, loss_weight, purity, is_assayed, status, added_at)
                    VALUES (%s, %s, %s, %s, %s, %s, TRUE, 'AVAILABLE', NOW())
                """,
                (location_id, result_currency_id, base_desc, gross, loss, title),
            )
            metal_id = cursor.lastrowid
            cursor.execute(
                """
                    INSERT INTO MoneyTransactions
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'DEPOSIT', %s, NOW())
                """,
                (location_id, result_currency_id, net_weight, f"{base_desc} | Entree lot titre #{metal_id}"),
            )
            conn.commit()
            return True, "Titrage enregistre dans le journal.", metal_id
        except Exception as e:
            if conn:
                conn.rollback()
            logging.error(f"Erreur assay_direct_metal_with_ledger: {e}")
            return False, str(e), None
        finally:
            if conn:
                conn.close()

    def withdraw_treasury_metals_with_ledger(self, location_id: int, currency_id: int,
                                             metal_ids, description: str = ""):
        conn = None
        try:
            ids = [int(metal_id) for metal_id in (metal_ids or [])]
            if not ids:
                return False, "Aucune pièce sélectionnée."

            conn = self.db.get_raw_connection()
            if hasattr(conn, 'start_transaction'):
                conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            placeholders = ",".join(["%s"] * len(ids))
            cursor.execute(
                f"""
                    SELECT id, net_weight
                    FROM TreasuryMetals
                    WHERE id IN ({placeholders})
                      AND location_id = %s
                      AND currency_id = %s
                      AND status = 'AVAILABLE'
                    FOR UPDATE
                """,
                ids + [location_id, currency_id],
            )
            pieces = cursor.fetchall()
            if len(pieces) != len(ids):
                conn.rollback()
                return False, "Certaines pièces ne sont plus disponibles dans cet emplacement."

            total_weight = sum(float(piece.get('net_weight') or 0) for piece in pieces)
            cursor.execute(
                f"""
                    UPDATE TreasuryMetals
                    SET status = 'CONSUMED', consumed_at = NOW()
                    WHERE id IN ({placeholders})
                """,
                ids,
            )
            ledger_desc = f"Sortie pièces: {','.join(str(metal_id) for metal_id in ids)} | Net {total_weight:.3f}g"
            if description:
                ledger_desc = f"{ledger_desc} | {description}"
            cursor.execute(
                """
                    INSERT INTO MoneyTransactions
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'WITHDRAWAL', %s, NOW())
                """,
                (location_id, currency_id, -abs(total_weight), ledger_desc),
            )
            conn.commit()
            return True, "Pièces sorties et enregistrées dans le journal."
        except Exception as e:
            if conn:
                conn.rollback()
            logging.error(f"Erreur withdraw_treasury_metals_with_ledger: {e}")
            return False, str(e)
        finally:
            if conn:
                conn.close()


    def withdraw_unassayed_metal(self, location_id: int, currency_id: int, weight_to_withdraw: float) -> bool:
        """
        تقوم بخصم وزن محدد من الذهب "غير المعاير" (الكسر) من موقع معين.
        تعمل بنظام (FIFO)، تستهلك القطع الأقدم فالأحدث حتى تصل للوزن المطلوب.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. جلب كل قطع الذهب غير المعاير المتاحة في هذا الصندوق
                query = """
                    SELECT id, gross_weight, loss_weight, net_weight 
                    FROM TreasuryMetals 
                    WHERE location_id = %s AND currency_id = %s AND is_assayed = 0 AND status = 'AVAILABLE'
                    ORDER BY added_at ASC
                """
                cursor.execute(query, (location_id, currency_id))
                available_metals = cursor.fetchall()
                
                remaining_to_withdraw = weight_to_withdraw
                
                # التحقق من وجود رصيد كافٍ
                total_available = sum(float(m['net_weight'] or 0) for m in available_metals)
                if total_available < remaining_to_withdraw:
                    return False, f"Solde insuffisant. Disponible: {total_available:.3f}g"

                for metal in available_metals:
                    if remaining_to_withdraw <= 0:
                        break
                        
                    metal_id = metal['id']
                    current_net = float(metal['net_weight'] or 0)
                    current_gross = float(metal['gross_weight'] or 0)
                    
                    if current_net <= remaining_to_withdraw:
                        # استهلاك القطعة بالكامل
                        cursor.execute("UPDATE TreasuryMetals SET status = 'CONSUMED', consumed_at = NOW() WHERE id = %s", (metal_id,))
                        remaining_to_withdraw -= current_net
                    else:
                        # استهلاك جزئي للقطعة (تخفيض وزنها)
                        # نسبة الخصم للحفاظ على نسبة الخسارة (Loss)
                        ratio = remaining_to_withdraw / current_net
                        deduct_gross = current_gross * ratio
                        
                        update_query = """
                            UPDATE TreasuryMetals 
                            SET gross_weight = gross_weight - %s,
                                loss_weight = loss_weight - (loss_weight * %s)
                            WHERE id = %s
                        """
                        cursor.execute(update_query, (deduct_gross, ratio, metal_id))
                        remaining_to_withdraw = 0

                conn.commit()
                return True, "Retrait effectué avec succès."
                
        except Exception as e:
            import logging
            logging.error(f"Erreur withdraw_unassayed_metal: {e}")
            return False, str(e)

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
        جرد شامل لكل الصناديق والخزنات.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT 
                        l.id AS location_id, l.name AS location_name, l.type AS location_type,
                        c.id AS currency_id, -- 🟢 تم إضافة استدعاء رقم العملة (ID) هنا
                        c.code AS code, c.symbol AS symbol, c.is_base AS is_base,
                        COALESCE(SUM(mt.amount), 0) AS balance
                    FROM TreasuryLocations l
                    CROSS JOIN Currencies c 
                    LEFT JOIN MoneyTransactions mt 
                        ON l.id = mt.location_id AND c.id = mt.currency_id
                    WHERE l.is_active = 1
                    GROUP BY l.id, c.id
                    ORDER BY location_type DESC, location_name, is_base DESC
                """
                cursor.execute(query)
                rows = cursor.fetchall()
                
                grouped_data = {}
                for row in rows:
                    loc_id = row['location_id']
                    if loc_id not in grouped_data:
                        grouped_data[loc_id] = {'id': loc_id, 'name': row['location_name'], 'type': row['location_type'], 'balances': []}
                    
                    grouped_data[loc_id]['balances'].append({
                        'currency_id': row['currency_id'], # 🟢 وتمريره إلى الواجهة هنا
                        'code': row['code'], 'symbol': row['symbol'],
                        'amount': float(row['balance']), 'is_base': bool(row['is_base'])
                    })
                
                return list(grouped_data.values())
        except Exception as e:
            import logging
            logging.error(f"Error fetching balances: {e}")
            return []
        
    def transfer_internal(self, from_loc_id, to_loc_id, currency_id, amount, user_id, notes=""):
        """
        نقل الأموال من صندوق لآخر (Internal Transfer).
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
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
        يدعم التحويل المالي والنقل الفيزيائي لقطع الذهب والفضة.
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
                metal_ids = item.get('metal_ids', [])
                transfer_details = []
                if metal_ids:
                    transfer_details.append(f"Pieces: {','.join(str(m_id) for m_id in metal_ids)}")
                else:
                    currency_code = str(item.get('currency_code') or '').split('-')[0].strip()
                    is_direct_metal = item.get('movement_kind') in {'DIRECT', 'DIRECT_METAL'} or currency_code in {'OR', 'ARG', 'OC'}
                    if is_direct_metal:
                        transfer_details.append("Mouvement direct")
                if notes:
                    transfer_details.append(str(notes))
                transfer_note = " | ".join(transfer_details)
                
                # =========================================================
                # 🟢 1. نقل القطع الفيزيائية بشكل حقيقي بين المواقع (إن وجدت)
                # =========================================================
                if metal_ids:
                    # تحضير علامات الاستفهام (?) لحقن أرقام الـ IDs بشكل آمن
                    format_strings = ','.join(['%s'] * len(metal_ids))
                    
                    query_update_metals = f"""
                        UPDATE TreasuryMetals 
                        SET location_id = %s 
                        WHERE id IN ({format_strings}) AND location_id = %s AND status = 'AVAILABLE'
                    """
                    
                    # دمج المتغيرات بالترتيب: (الوجهة، [أرقام القطع]، المصدر)
                    params = [to_loc] + metal_ids + [from_loc]
                    cursor.execute(query_update_metals, params)
                    
                    # التأكد من أن جميع القطع قد نُقلت ولم تختفِ أي منها أو يتم سحبها من مستخدم آخر
                    if cursor.rowcount != len(metal_ids):
                        raise Exception("Erreur: Certaines pièces sélectionnées ne sont plus disponibles dans la source.")

                # =========================================================
                # 🔵 2. تسجيل التحويل المالي/الدفتر للمطابقة (Debit & Credit)
                # =========================================================
                
                # أ. تسجيل الخروج من المصدر (Debit) - مبلغ سالب
                query_out = """
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, transaction_date)
                    VALUES (%s, %s, %s, 'TRANSFER_OUT', %s, NOW())
                """
                desc_out = f"Transfert VERS loc #{to_loc}. {transfer_note}".strip()
                cursor.execute(query_out, (from_loc, curr_id, -abs(amount), desc_out))
                id_out = cursor.lastrowid

                # ب. تسجيل الدخول في الوجهة (Credit) - مبلغ موجب
                query_in = """
                    INSERT INTO MoneyTransactions 
                    (location_id, currency_id, amount, transaction_type, description, transaction_date, transfer_related_id)
                    VALUES (%s, %s, %s, 'TRANSFER_IN', %s, NOW(), %s)
                """
                desc_in = f"Transfert DEPUIS loc #{from_loc}. {transfer_note}".strip()
                cursor.execute(query_in, (to_loc, curr_id, abs(amount), desc_in, id_out))
                id_in = cursor.lastrowid
                
                # ربط السجل الخارج بالسجل الداخل لسهولة تتبع التحويل لاحقاً
                cursor.execute("UPDATE MoneyTransactions SET transfer_related_id = %s WHERE id = %s", (id_in, id_out))

            conn.commit()
            return True, "Transfert en lot effectué avec succès."

        except Exception as e:
            if conn: conn.rollback()
            import logging
            logging.error(f"Erreur Batch Transfer: {e}")
            return False, f"Erreur lors du transfert: {e}"
        finally:
            if conn: conn.close()

    def get_balance_transactions(self, location_id: int, currency_id: int) -> List[Dict]:
        """
        جلب تفاصيل جميع العمليات (التاريخ، النوع، الكمية، الخسارة، العيار، الوصف)
        التي شكلت الرصيد الحالي لمكان وعملة محددين.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # جلب السجلات من قاعدة البيانات
                query = """
                    SELECT *
                    FROM MoneyTransactions
                    WHERE location_id = %s AND currency_id = %s
                    ORDER BY transaction_date DESC
                """
                cursor.execute(query, (location_id, currency_id))
                rows = cursor.fetchall()
                
                # تنسيق البيانات لتتوافق مع واجهة BalanceDetailsDialog
                formatted_transactions = []
                for row in rows:
                    # تحديد ما إذا كانت العملية دخول (IN) أو خروج (OUT)
                    amount = float(row.get('amount', 0))
                    t_type = 'IN' if amount > 0 else 'OUT'
                    
                    # تجهيز القاموس بالبيانات (مع افتراض وجود أعمدة brut و perte إذا كانت مضافة لقاعدة البيانات)
                    # إذا لم تكن هذه الأعمدة موجودة في قاعدة بياناتك، ستأخذ القيمة 0 كافتراضي
                    formatted_transactions.append({
                        'date': row.get('transaction_date', ''),
                        'type': t_type,
                        'amount': amount,
                        'desc': row.get('description', ''),
                        'brut': float(row.get('brut', row.get('orig_brut', 0))),
                        'perte': float(row.get('perte', row.get('orig_perte', 0))),
                        'target_purity': float(row.get('target_purity', row.get('titre_out', 0)))
                    })
                    
                return formatted_transactions
                
        except Exception as e:
            import logging
            logging.error(f"❌ Error fetching transactions for balance: {e}")
            return []
