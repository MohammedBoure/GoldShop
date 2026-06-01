import logging
from datetime import datetime
from typing import Dict, List

from .operations import normalize_client_payment_number


class ClientPaymentReadMixin:
    def get_available_deposits(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query_cp = """
                    SELECT cp.*, i.name as product_name,
                           vo.operation_number,
                           vo.id as versement_operation_id,
                           CASE
                               WHEN COALESCE(cp.purchased_weight, 0) > 0
                                    AND COALESCE(cp.amount, 0) > 0
                                    AND COALESCE(cp.remaining_amount, 0) > 0
                               THEN ROUND(cp.purchased_weight * (cp.remaining_amount / cp.amount), 3)
                               ELSE 0
                           END as available_weight
                    FROM ClientPayments cp
                    LEFT JOIN Inventory i ON cp.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE cp.client_id = %s 
                    AND cp.payment_state IN ('UNUSED', 'PARTIALLY_USED')
                    AND cp.payment_type = 'VERSEMENT_LIBRE'
                    AND cp.sale_id IS NULL
                    AND cp.inventory_id IS NULL
                    AND (
                        cp.document_type = 'VERSEMENT_LIBRE'
                        OR cp.document_type IS NULL
                        OR cp.document_type = ''
                    )
                    ORDER BY cp.payment_date ASC
                """
                cursor.execute(query_cp, (client_id,))
                deposits = cursor.fetchall()

                query_wallet = """
                    SELECT SUM(CASE WHEN transaction_type = 'DEPOSIT' THEN amount ELSE -amount END) as net
                    FROM ClientWalletTransactions
                    WHERE client_id = %s AND currency_id = 1
                    AND description NOT LIKE 'ACOMPTE_VENTE|%'
                """
                cursor.execute(query_wallet, (client_id,))
                wallet_res = cursor.fetchone()
                net_wallet = float(wallet_res['net'] or 0.0)

                if net_wallet > 0:
                    deposits.append({
                        'id': -999999,
                        'client_id': client_id,
                        'sale_id': None,
                        'inventory_id': None,
                        'amount': net_wallet,
                        'used_amount': 0.0,
                        'remaining_amount': net_wallet,
                        'metal_rate_at_payment': 0.0,
                        'purchased_weight': 0.0,
                        'metal_purity_at_payment': 0.0,
                        'source_payment_id': None,
                        'versement_operation_id': None,
                        'operation_number': '',
                        'payment_type': 'VERSEMENT_LIBRE',
                        'payment_date': datetime.now(),
                        'product_name': 'Solde Portefeuille (Amanat)',
                        'notes': 'Cumul Automatique'
                    })

                return self._normalize_operation_numbers(deposits)
        except Exception as e:
            logging.error(f"Error retrieving available deposits: {e}")
            return []

    def get_ongoing_product_acomptes(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        s.sale_date as payment_date,
                        i.name as product_name,
                        i.barcode,
                        s.id as sale_id,
                        vo.operation_number,
                        vo.id as versement_operation_id,
                        'VERSEMENT_PRODUIT' as document_type,
                        (SELECT cp_last.receipt_sequence
                         FROM ClientPayments cp_last
                         WHERE cp_last.sale_id = s.id
                           AND (cp_last.inventory_id = i.id OR cp_last.inventory_id IS NULL)
                           AND cp_last.document_type = 'VERSEMENT_PRODUIT'
                         ORDER BY cp_last.payment_date DESC, cp_last.id DESC
                         LIMIT 1) as receipt_sequence,
                        (SELECT cp_last.receipt_number
                         FROM ClientPayments cp_last
                         WHERE cp_last.sale_id = s.id
                           AND (cp_last.inventory_id = i.id OR cp_last.inventory_id IS NULL)
                           AND cp_last.document_type = 'VERSEMENT_PRODUIT'
                         ORDER BY cp_last.payment_date DESC, cp_last.id DESC
                         LIMIT 1) as receipt_number,
                        si.item_paid_weight as purchased_weight,
                        si.sold_price,
                        si.sold_weight,
                        si.inventory_id,
                        s.total_amount,
                        s.final_amount,
                        (SELECT COALESCE(SUM(amount), 0) 
                         FROM ClientPayments 
                         WHERE sale_id = s.id AND (inventory_id = i.id OR inventory_id IS NULL)
                         AND payment_type IN ('ACOMPTE_PRODUIT', 'PAIEMENT_FACTURE')
                        ) as exact_item_payment
                    FROM SaleItems si
                    JOIN Sales s ON si.sale_id = s.id
                    JOIN Inventory i ON si.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON vo.client_id = s.client_id AND vo.sale_id = s.id
                    WHERE s.client_id = %s 
                    AND (si.is_delivered = FALSE OR si.is_delivered IS NULL)
                    AND s.payment_status != 'Paid'
                    ORDER BY s.sale_date ASC
                """
                cursor.execute(query, (client_id,))
                results = cursor.fetchall()
                
                for r in results:
                    exact_payment = float(r.get('exact_item_payment') or 0)
                    if exact_payment > 0:
                        r['amount'] = exact_payment
                    else:
                        sold_price = float(r.get('sold_price') or 0)
                        sold_weight = float(r.get('sold_weight') or 1)
                        paid_w = float(r.get('purchased_weight') or 0)
                        total_amt = float(r.get('total_amount') or 1)
                        final_amt = float(r.get('final_amount') or 1)
                        
                        discount_ratio = final_amt / total_amt if total_amt > 0 else 1.0
                        net_sold_price = sold_price * discount_ratio
                        rate = net_sold_price / sold_weight if sold_weight > 0 else 0
                        r['amount'] = paid_w * rate
                        
                    r['payment_type'] = 'ACOMPTE_PRODUIT'
                return self._normalize_operation_numbers(results)
        except Exception as e:
            import logging
            logging.error(f"Error ongoing acomptes: {e}")
            return []

    def get_payments_by_client(self, client_id: int) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        cp.id, cp.sale_id, cp.versement_operation_id,
                        vo.operation_number,
                        cp.document_type, cp.receipt_sequence, cp.receipt_number,
                        cp.inventory_id, cp.amount, cp.payment_type, cp.notes,
                        cp.payment_date, cp.used_amount, cp.remaining_amount,
                        cp.metal_rate_at_payment, cp.purchased_weight,
                        cp.metal_purity_at_payment, cp.source_payment_id,
                        i.name as product_name, i.barcode
                    FROM ClientPayments cp
                    LEFT JOIN Inventory i ON cp.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE cp.client_id = %s 

                    UNION ALL

                    SELECT 
                        -cwt.id as id, 
                        NULL as sale_id, 
                        NULL as versement_operation_id,
                        '' as operation_number,
                        CASE
                            WHEN cwt.transaction_type = 'DEPOSIT' THEN 'VERSEMENT_LIBRE'
                            WHEN cwt.transaction_type = 'WITHDRAWAL' THEN 'WALLET_USE'
                            ELSE cwt.transaction_type
                        END as document_type,
                        NULL as receipt_sequence,
                        '' as receipt_number,
                        NULL as inventory_id,
                        cwt.amount, 
                        CASE 
                            WHEN cwt.transaction_type = 'DEPOSIT' THEN 'VERSEMENT_LIBRE'
                            WHEN cwt.transaction_type = 'WITHDRAWAL' THEN 'WALLET_USE'
                            ELSE cwt.transaction_type 
                        END as payment_type, 
                        cwt.description as notes, 
                        cwt.transaction_date as payment_date, 
                        0.0 as used_amount,
                        cwt.amount as remaining_amount,
                        0.0 as metal_rate_at_payment,
                        0.0 as purchased_weight, 
                        0.0 as metal_purity_at_payment,
                        NULL as source_payment_id,
                        'Opération Portefeuille' as product_name,
                        NULL as barcode
                    FROM ClientWalletTransactions cwt
                    WHERE cwt.client_id = %s
                    AND cwt.description NOT LIKE 'ACOMPTE_VENTE|%'

                    UNION ALL

                    SELECT
                        (-1000000000 - s.id) as id,
                        s.id as sale_id,
                        NULL as versement_operation_id,
                        '' as operation_number,
                        'CREDIT_CLIENT' as document_type,
                        NULL as receipt_sequence,
                        '' as receipt_number,
                        NULL as inventory_id,
                        COALESCE(NULLIF(s.final_amount, 0), NULLIF(s.total_amount, 0), NULLIF(s.total_facon, 0), s.remaining_amount, 0) as amount,
                        CASE
                            WHEN s.source_type = 'LEGACY_OPENING_BALANCE' THEN 'LEGACY_OPENING_BALANCE'
                            ELSE 'LEGACY_CLIENT_CREDIT'
                        END as payment_type,
                        CONCAT(
                            CASE WHEN COALESCE(s.legacy_source_ref, '') <> '' THEN CONCAT(s.legacy_source_ref, ' | ') ELSE '' END,
                            COALESCE(NULLIF(s.legacy_description, ''), 'Crédit client ancien')
                        ) as notes,
                        s.sale_date as payment_date,
                        COALESCE(s.paid_amount, 0.0) as used_amount,
                        COALESCE(s.remaining_amount, 0.0) as remaining_amount,
                        0.0 as metal_rate_at_payment,
                        COALESCE(NULLIF(s.total_weight, 0), s.remaining_weight, 0.0) as purchased_weight,
                        0.0 as metal_purity_at_payment,
                        NULL as source_payment_id,
                        COALESCE(NULLIF(s.legacy_description, ''), 'Crédit client ancien') as product_name,
                        NULL as barcode
                    FROM Sales s
                    WHERE s.client_id = %s
                      AND s.source_type IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')
                    
                    ORDER BY payment_date DESC
                """
                cursor.execute(query, (client_id, client_id, client_id))
                return self._normalize_operation_numbers(cursor.fetchall())
        except Exception as e:
            logging.error(f"Error retrieving client payments {client_id}: {e}")
            return []

    def get_all_payments_history(self, start_date=None, end_date=None) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT cp.*, c.name as client_name, i.name as product_name,
                           vo.operation_number
                    FROM ClientPayments cp
                    JOIN Clients c ON cp.client_id = c.id
                    LEFT JOIN Inventory i ON cp.inventory_id = i.id
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE 1=1
                """
                params = []
                if start_date and end_date:
                    query += " AND DATE(cp.payment_date) BETWEEN %s AND %s"
                    params.extend([start_date, end_date])
                query += " ORDER BY cp.payment_date DESC"
                cursor.execute(query, tuple(params))
                return self._normalize_operation_numbers(cursor.fetchall())
        except Exception as e:
            return []

    @staticmethod
    def _normalize_operation_numbers(rows):
        for row in rows or []:
            normalize_client_payment_number(row)
        return rows
