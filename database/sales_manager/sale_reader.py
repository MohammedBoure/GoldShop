"""
database/sales_manager/sale_reader.py
--------------
جميع عمليات القراءة والاستعلام عن المبيعات:
  - get_all_sales
  - get_sale_details
  - get_sales_history
  - get_unpaid_items_for_client
  - get_excel_style_transactions
  - get_excel_style_transactions_paginated
"""

import json
import logging
from database.versement_operations import normalize_client_payment_number, normalize_document_number

logger = logging.getLogger("JEWELLERY_SYS")


def _log_sale_reader_event(level: str, message: str, **context) -> None:
    try:
        payload = json.dumps(context, default=str, ensure_ascii=True, sort_keys=True)
    except TypeError:
        payload = str(context)
    try:
        log_method = getattr(logger, level, logger.info)
        log_method(f"{message} | {payload}")
    except Exception:
        logging.getLogger(__name__).debug("SaleReader log event dropped: %s", message, exc_info=True)


ACTIVE_VERSEMENT_PAYMENT_EXISTS_SQL = """
EXISTS (
    SELECT 1
    FROM ClientVersementPayments cvp_visible
    WHERE cvp_visible.versement_id = v.id
      AND (
          GREATEST(COALESCE(cvp_visible.amount_base, 0), COALESCE(cvp_visible.amount, 0)) > 0.05
          OR COALESCE(cvp_visible.paid_weight, 0) > 0.005
      )
      AND COALESCE(cvp_visible.source_type, '') <> 'CORRECTION'
      AND COALESCE(cvp_visible.payment_method, '') <> 'REVERSAL'
      AND NOT EXISTS (
          SELECT 1
          FROM ClientVersementPayments cvp_reversal
          WHERE cvp_reversal.versement_id = cvp_visible.versement_id
            AND cvp_reversal.source_type = 'CORRECTION'
            AND cvp_reversal.payment_method = 'REVERSAL'
            AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_visible.id, '%')
          LIMIT 1
      )
    LIMIT 1
)
"""


ACTIVE_PRODUCT_VERSEMENT_ITEM_EXISTS_SQL = """
(
    v.versement_type = 'VERSEMENT_PRODUIT'
    AND COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')
    AND EXISTS (
        SELECT 1
        FROM ClientVersementItems cvi_visible
        WHERE cvi_visible.versement_id = v.id
          AND COALESCE(cvi_visible.status, 'OPEN') <> 'CANCELLED'
          AND (
              COALESCE(cvi_visible.total_amount, 0) > 0.05
              OR COALESCE(cvi_visible.total_weight, 0) > 0.005
              OR COALESCE(cvi_visible.remaining_weight, 0) > 0.005
          )
        LIMIT 1
    )
)
"""


VISIBLE_CLIENT_VERSEMENT_SQL = f"""
(
    COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')
    AND (
        {ACTIVE_VERSEMENT_PAYMENT_EXISTS_SQL}
        OR {ACTIVE_PRODUCT_VERSEMENT_ITEM_EXISTS_SQL}
    )
)
"""


class SaleReader:
    def __init__(self, db):
        self.db = db

    def get_all_sales(self, start_date=None, end_date=None) -> list:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query  = "SELECT s.*, c.name as client_name FROM Sales s LEFT JOIN Clients c ON s.client_id = c.id WHERE 1=1"
                params = []
                if start_date:
                    query += " AND DATE(s.sale_date) >= %s"
                    params.append(start_date)
                if end_date:
                    query += " AND DATE(s.sale_date) <= %s"
                    params.append(end_date)
                query += " ORDER BY s.sale_date DESC"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception:
            return []

    def get_sales_history(self) -> list:
        return self.get_all_sales()

    def get_sale_details(self, sale_id: int) -> dict:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)

                cursor.execute("""
                    SELECT s.*, c.name as client_name, c.phone as client_phone
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE s.id = %s
                """, (sale_id,))
                sale = cursor.fetchone()
                if not sale:
                    return None

                cursor.execute("""
                    SELECT si.*, i.name as item_name, i.barcode, i.item_type,
                           i.weight, i.quantity,
                           c.name as category_name,
                           m.name as metal_name, m.name as metal_type_name,
                           m.purity_value as metal_purity,
                           m.invoice_display_name as metal_invoice_name,
                           sp.name as supplier_name,
                           l.name as location_name
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id
                    LEFT JOIN Categories c ON i.category_id = c.id
                    LEFT JOIN MetalTypes m ON i.metal_type_id = m.id
                    LEFT JOIN Suppliers sp ON i.supplier_id = sp.id
                    LEFT JOIN StorageLocations l ON i.location_id = l.id
                    WHERE si.sale_id = %s
                    ORDER BY si.id ASC
                """, (sale_id,))
                sale['items'] = cursor.fetchall()

                # 🟢 التعديل هنا: جلب المعرف (id) والوزن المكتسب (purchased_weight)
                cursor.execute("""
                    SELECT cp.id, cp.versement_operation_id,
                           vo.operation_number,
                           cp.document_type, cp.receipt_sequence, cp.receipt_number,
                           cp.payment_type,
                           cp.payment_date, cp.amount, cp.notes as note,
                           cp.purchased_weight as weight
                    FROM ClientPayments cp
                    LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                    WHERE cp.sale_id = %s
                    ORDER BY cp.payment_date ASC
                """, (sale_id,))
                sale['payments_history'] = self._normalize_operation_numbers(cursor.fetchall())

                source_versement_id = sale.get("source_versement_id")
                if source_versement_id:
                    cursor.execute("""
                        SELECT
                            cvp.id,
                            cvp.versement_id,
                            v.versement_number AS operation_number,
                            v.versement_number AS receipt_number,
                            'VERSEMENT' AS document_type,
                            'PAIEMENT_VERSEMENT' AS payment_document_type,
                            cvp.payment_date,
                            COALESCE(cvp.amount_base, cvp.amount, 0) AS amount,
                            cvp.amount_base,
                            cvp.amount AS native_amount,
                            cvp.currency_id,
                            cvp.payment_method,
                            cvp.source_type,
                            cvp.paid_weight,
                            cvp.paid_weight AS weight,
                            cvp.metal_rate_reference,
                            cvp.notes AS note,
                            cvp.notes,
                            cvp.money_transaction_id,
                            mt.id AS cash_transaction_id,
                            mt.transaction_type AS cash_transaction_type
                        FROM ClientVersementPayments cvp
                        JOIN ClientVersements v ON v.id = cvp.versement_id
                        LEFT JOIN MoneyTransactions mt ON mt.id = cvp.money_transaction_id
                        WHERE cvp.versement_id = %s
                        ORDER BY cvp.payment_date ASC, cvp.id ASC
                    """, (source_versement_id,))
                    source_payments = cursor.fetchall() or []
                    sale["payments_history"].extend(source_payments)
                    sale["source_versement_payments_history"] = source_payments

                return sale
        except Exception as e:
            logger.error(f"Erreur get_sale_details: {e}")
            return None

    @staticmethod
    def _normalize_operation_numbers(rows):
        for row in rows or []:
            normalize_client_payment_number(row)
        return rows

    @staticmethod
    def _normalize_document_numbers(rows):
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            display_number = normalize_document_number(
                row.get("document_type", ""),
                row.get("document_sequence"),
                row.get("document_number", ""),
                row.get("source_id"),
            )
            if display_number:
                row["document_number"] = display_number
                row["display_number"] = display_number
        return rows

    def get_versement_details(self, versement_id: int) -> dict:
        """Return one top-level VERSEMENT document with its internal payments."""
        _log_sale_reader_event(
            "info",
            "SaleReader get_versement_details requested",
            versement_id=versement_id,
        )
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(f"""
                    SELECT
                        v.*,
                        'VERSEMENT' AS document_type,
                        v.versement_sequence AS document_sequence,
                        v.versement_number AS document_number,
                        c.name AS client_name,
                        c.phone AS client_phone,
                        COALESCE(
                            CASE
                                WHEN NULLIF(s_linked.facture_number, '') LIKE 'F-%'
                                    THEN s_linked.facture_number
                            END,
                            CASE
                                WHEN COALESCE(s_linked.facture_sequence, 0) > 0
                                    THEN CONCAT('F-', LPAD(s_linked.facture_sequence, 6, '0'))
                            END,
                            CASE
                                WHEN NULLIF(s_source.facture_number, '') LIKE 'F-%'
                                    THEN s_source.facture_number
                            END,
                            CASE
                                WHEN COALESCE(s_source.facture_sequence, 0) > 0
                                    THEN CONCAT('F-', LPAD(s_source.facture_sequence, 6, '0'))
                            END
                        ) AS facture_number,
                        COALESCE(s_linked.id, s_source.id) AS sale_id
                    FROM ClientVersements v
                    LEFT JOIN Clients c ON c.id = v.client_id
                    LEFT JOIN Sales s_linked ON s_linked.id = v.linked_sale_id
                    LEFT JOIN Sales s_source ON s_source.id = (
                        SELECT s2.id
                        FROM Sales s2
                        WHERE s2.source_versement_id = v.id
                        ORDER BY s2.sale_date DESC, s2.id DESC
                        LIMIT 1
                    )
                    WHERE v.id = %s
                      AND {VISIBLE_CLIENT_VERSEMENT_SQL}
                """, (versement_id,))
                versement = cursor.fetchone()
                if not versement:
                    _log_sale_reader_event(
                        "warning",
                        "SaleReader get_versement_details not found",
                        versement_id=versement_id,
                    )
                    return None
                if versement.get("sale_id") and not versement.get("linked_sale_id"):
                    versement["source_facture_sale_id"] = versement.get("sale_id")
                self._normalize_document_numbers([versement])

                cursor.execute("""
                    SELECT
                        versement_items.*,
                        GREATEST(
                            COALESCE(versement_items.total_amount, 0)
                            - COALESCE(versement_items.item_paid_amount, 0),
                            0
                        ) AS item_remaining_amount
                    FROM (
                        SELECT
                            cvi.*,
                            inv.name AS item_name,
                            inv.barcode AS item_barcode,
                            inv.barcode AS barcode,
                            inv.item_type,
                            inv.weight,
                            inv.quantity,
                            inv.selling_price,
                            inv.status AS inventory_status,
                            cat.name AS category_name,
                            mt.name AS metal_name,
                            mt.name AS metal_type_name,
                            mt.purity_value AS inventory_metal_purity,
                            mt.invoice_display_name AS metal_invoice_name,
                            sp.name AS supplier_name,
                            loc.name AS location_name,
                            COALESCE(
                                (
                                    SELECT SUM(COALESCE(cvp_item.amount_base, cvp_item.amount, 0))
                                    FROM ClientVersementPayments cvp_item
                                    WHERE cvp_item.versement_id = cvi.versement_id
                                      AND cvp_item.inventory_id = cvi.inventory_id
                                ),
                                CASE
                                    WHEN COALESCE(cvi.total_weight, 0) > 0
                                         AND COALESCE(cvi.paid_weight, 0) > 0
                                        THEN ROUND(
                                            COALESCE(cvi.total_amount, 0)
                                            * COALESCE(cvi.paid_weight, 0)
                                            / cvi.total_weight,
                                            2
                                        )
                                    ELSE 0
                                END
                            ) AS item_paid_amount
                        FROM ClientVersementItems cvi
                        LEFT JOIN Inventory inv ON inv.id = cvi.inventory_id
                        LEFT JOIN Categories cat ON inv.category_id = cat.id
                        LEFT JOIN MetalTypes mt ON inv.metal_type_id = mt.id
                        LEFT JOIN Suppliers sp ON inv.supplier_id = sp.id
                        LEFT JOIN StorageLocations loc ON inv.location_id = loc.id
                        WHERE cvi.versement_id = %s
                    ) AS versement_items
                    ORDER BY versement_items.id ASC
                """, (versement_id,))
                versement["items"] = cursor.fetchall()

                cursor.execute("""
                    SELECT
                        cvp.*,
                        'PAIEMENT_VERSEMENT' AS payment_document_type,
                        mt.id AS cash_transaction_id,
                        mt.transaction_type AS cash_transaction_type
                    FROM ClientVersementPayments cvp
                    LEFT JOIN MoneyTransactions mt ON mt.id = cvp.money_transaction_id
                    WHERE cvp.versement_id = %s
                    ORDER BY cvp.payment_date ASC, cvp.id ASC
                """, (versement_id,))
                versement["payments_history"] = cursor.fetchall()
                payment_summaries = []
                for payment in versement.get("payments_history") or []:
                    notes = str(payment.get("notes") or payment.get("note") or "")
                    payment_summaries.append({
                        "id": payment.get("id"),
                        "amount": payment.get("amount"),
                        "amount_base": payment.get("amount_base"),
                        "paid_weight": payment.get("paid_weight"),
                        "metal_rate_reference": payment.get("metal_rate_reference"),
                        "payment_method": payment.get("payment_method"),
                        "source_type": payment.get("source_type"),
                        "money_transaction_id": payment.get("money_transaction_id"),
                        "cash_transaction_id": payment.get("cash_transaction_id"),
                        "payment_date": payment.get("payment_date"),
                        "notes_preview": notes[:180],
                    })
                _log_sale_reader_event(
                    "info",
                    "SaleReader get_versement_details loaded",
                    versement_id=versement_id,
                    header={
                        "id": versement.get("id"),
                        "client_id": versement.get("client_id"),
                        "document_number": versement.get("document_number"),
                        "display_number": versement.get("display_number"),
                        "versement_type": versement.get("versement_type"),
                        "status": versement.get("status"),
                        "total_amount": versement.get("total_amount"),
                        "paid_amount": versement.get("paid_amount"),
                        "remaining_amount": versement.get("remaining_amount"),
                        "total_weight": versement.get("total_weight"),
                        "paid_weight": versement.get("paid_weight"),
                        "remaining_weight": versement.get("remaining_weight"),
                        "linked_sale_id": versement.get("linked_sale_id"),
                        "sale_id": versement.get("sale_id"),
                        "source_facture_sale_id": versement.get("source_facture_sale_id"),
                        "facture_number": versement.get("facture_number"),
                    },
                    item_count=len(versement.get("items") or []),
                    payment_count=len(versement.get("payments_history") or []),
                    payments=payment_summaries,
                )
                return versement
        except Exception as e:
            _log_sale_reader_event(
                "error",
                "SaleReader get_versement_details failed",
                versement_id=versement_id,
                error=str(e),
            )
            logger.exception("SaleReader get_versement_details traceback")
            return None

    def get_client_versements(self, client_id: int, versement_type: str = None,
                              status: str = None) -> list:
        """Read top-level VERSEMENT documents without mixing them with factures."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                filters = [
                    "v.client_id = %s",
                    VISIBLE_CLIENT_VERSEMENT_SQL,
                ]
                params = [client_id]
                if versement_type:
                    filters.append("v.versement_type = %s")
                    params.append(str(versement_type).upper())
                if status:
                    filters.append("v.status = %s")
                    params.append(str(status).upper())
                query = f"""
                    SELECT
                        v.*,
                        'VERSEMENT' AS document_type,
                        v.versement_sequence AS document_sequence,
                        v.versement_number AS document_number,
                        c.name AS client_name,
                        COALESCE(
                            CASE
                                WHEN NULLIF(s_linked.facture_number, '') LIKE 'F-%'
                                    THEN s_linked.facture_number
                            END,
                            CASE
                                WHEN COALESCE(s_linked.facture_sequence, 0) > 0
                                    THEN CONCAT('F-', LPAD(s_linked.facture_sequence, 6, '0'))
                            END,
                            CASE
                                WHEN NULLIF(s_source.facture_number, '') LIKE 'F-%'
                                    THEN s_source.facture_number
                            END,
                            CASE
                                WHEN COALESCE(s_source.facture_sequence, 0) > 0
                                    THEN CONCAT('F-', LPAD(s_source.facture_sequence, 6, '0'))
                            END
                        ) AS facture_number,
                        COALESCE(s_linked.id, s_source.id) AS sale_id
                    FROM ClientVersements v
                    LEFT JOIN Clients c ON c.id = v.client_id
                    LEFT JOIN Sales s_linked ON s_linked.id = v.linked_sale_id
                    LEFT JOIN Sales s_source ON s_source.id = (
                        SELECT s2.id
                        FROM Sales s2
                        WHERE s2.source_versement_id = v.id
                        ORDER BY s2.sale_date DESC, s2.id DESC
                        LIMIT 1
                    )
                    WHERE {' AND '.join(filters)}
                    ORDER BY v.opened_at DESC, v.id DESC
                """
                cursor.execute(query, tuple(params))
                rows = cursor.fetchall()
                for row in rows or []:
                    if row.get("sale_id") and not row.get("linked_sale_id"):
                        row["source_facture_sale_id"] = row.get("sale_id")
                return self._normalize_document_numbers(rows)
        except Exception as e:
            logger.error(f"Erreur get_client_versements: {e}")
            return []

    def get_client_documents(self, client_id: int = None, document_type: str = "ALL",
                             search_text: str = "", limit: int = 100, offset: int = 0) -> list:
        """Read FACTURE and VERSEMENT top-level documents from the unified view."""
        try:
            limit = max(1, min(int(limit), 500))
            offset = max(0, int(offset))
            document_type = str(document_type or "ALL").upper()
            filters = []
            params = []
            if client_id:
                filters.append("client_id = %s")
                params.append(client_id)
            if document_type in {"FACTURE", "VERSEMENT", "CREDIT_CLIENT"}:
                filters.append("document_type = %s")
                params.append(document_type)
            elif document_type in {"VERSEMENT_PRODUIT", "VERSEMENT_LIBRE", "VERSEMENT_POIDS"}:
                filters.append("document_type = %s")
                filters.append("versement_type = %s")
                params.extend(["VERSEMENT", document_type])
            if search_text:
                search_value = f"%{search_text}%"
                filters.append("""
                    (
                        document_number LIKE %s
                        OR client_name LIKE %s
                    )
                """)
                params.extend([search_value, search_value])
            where_clause = "WHERE " + " AND ".join(filters) if filters else ""
            query = f"""
                SELECT *
                FROM ClientDocumentsView
                {where_clause}
                ORDER BY document_date DESC, document_type ASC, source_id DESC
                LIMIT {limit} OFFSET {offset}
            """
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, tuple(params))
                return self._normalize_document_numbers(cursor.fetchall())
        except Exception as e:
            logger.error(f"Erreur get_client_documents: {e}")
            return []

    def get_unpaid_items_for_client(self, client_id: int) -> list:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT
                        s.id as sale_id,
                        s.final_amount as total_price,
                        s.paid_amount,
                        (s.final_amount - s.paid_amount) as remaining_debt,
                        s.sale_date,
                        GROUP_CONCAT(i.name SEPARATOR ' + ') as name,
                        GROUP_CONCAT(i.id   SEPARATOR ',')   as inventory_ids
                    FROM Sales s
                    LEFT JOIN SaleItems si ON s.id = si.sale_id
                    LEFT JOIN Inventory i  ON si.inventory_id = i.id
                    WHERE s.client_id = %s
                      AND s.payment_status IN ('Unpaid', 'Partial')
                    GROUP BY s.id
                    ORDER BY s.sale_date ASC
                """, (client_id,))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Error getting unpaid sales: {e}")
            return []

    def get_excel_style_transactions(self, search_text="") -> list:
        """جلب العمليات بشكل مسطح (مثل Excel) — آخر 500 عملية."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT
                        s.id        AS NO,
                        c.id        AS client_id,
                        c.name      AS Nom,
                        s.sale_date AS Dates,
                        (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ')
                         FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id
                         WHERE si.sale_id = s.id)               AS Objets,
                        -- Calculate weight dynamically
                        COALESCE(
                            (SELECT SUM(i.weight) 
                             FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                             WHERE si.sale_id = s.id), 
                            s.total_weight, 
                            0.0
                        ) AS Poids,
                        s.final_amount  AS Prix,
                        s.paid_amount   AS Vers,
                        s.remaining_weight AS Reste_g,
                        (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ')
                         FROM ClientPayments cp
                         WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                """
                params = []
                if search_text:
                    query += " WHERE c.name LIKE %s OR s.id LIKE %s"
                    params.extend([f"%{search_text}%", f"%{search_text}%"])
                query += " ORDER BY s.sale_date DESC LIMIT 500"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Erreur get_excel_style_transactions: {e}")
            return []

    @staticmethod
    def _sales_has_legacy_source_fields(cursor) -> bool:
        required_fields = {
            "source_type",
            "legacy_source_ref",
            "legacy_import_batch_id",
            "legacy_description",
        }
        try:
            cursor.execute("""
                SHOW COLUMNS FROM Sales
                WHERE Field IN (
                    'source_type',
                    'legacy_source_ref',
                    'legacy_import_batch_id',
                    'legacy_description'
                )
            """)
            rows = cursor.fetchall() or []
            fields = {
                row.get("Field") if isinstance(row, dict) else row[0]
                for row in rows
                if row
            }
            return required_fields.issubset(fields)
        except Exception:
            return False

    def get_excel_style_transactions_paginated(self, search_text="", debt_status="ALL", payment_type="ALL", start_date=None, end_date=None, limit: int = 50, offset: int = 0, source_filter="ALL") -> list:
        """Return facture and versement documents for the client debt register."""
        try:
            limit = max(1, min(int(limit), 500))
            offset = max(0, int(offset))
            payment_type = str(payment_type or "ALL").upper()
            source_filter = str(source_filter or "ALL").upper()
            if source_filter not in {"ALL", "NORMAL", "LEGACY_CLIENT_CREDIT"}:
                source_filter = "ALL"

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                has_sale_source_fields = self._sales_has_legacy_source_fields(cursor)
                sale_filters = []
                payment_filters = []
                versement_filters = [
                    "COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')",
                    VISIBLE_CLIENT_VERSEMENT_SQL,
                ]
                sale_params = []
                payment_params = []
                versement_params = []
                sale_source_select = (
                    "COALESCE(s.source_type, 'NORMAL') AS source_type,\n"
                    "                            CASE WHEN s.source_type = 'LEGACY_CLIENT_CREDIT' THEN 1 ELSE 0 END AS is_legacy_credit,\n"
                    "                            s.legacy_source_ref AS legacy_source_ref,\n"
                    "                            s.legacy_import_batch_id AS legacy_import_batch_id,\n"
                    "                            s.legacy_description AS legacy_description,"
                    if has_sale_source_fields
                    else
                    "'NORMAL' AS source_type,\n"
                    "                            0 AS is_legacy_credit,\n"
                    "                            NULL AS legacy_source_ref,\n"
                    "                            NULL AS legacy_import_batch_id,\n"
                    "                            NULL AS legacy_description,"
                )
                payment_source_select = (
                    "COALESCE(MAX(s.source_type), 'NORMAL') AS source_type,\n"
                    "                            CASE WHEN MAX(s.source_type) = 'LEGACY_CLIENT_CREDIT' THEN 1 ELSE 0 END AS is_legacy_credit,\n"
                    "                            MAX(s.legacy_source_ref) AS legacy_source_ref,\n"
                    "                            MAX(s.legacy_import_batch_id) AS legacy_import_batch_id,\n"
                    "                            MAX(s.legacy_description) AS legacy_description,"
                    if has_sale_source_fields
                    else
                    "'NORMAL' AS source_type,\n"
                    "                            0 AS is_legacy_credit,\n"
                    "                            NULL AS legacy_source_ref,\n"
                    "                            NULL AS legacy_import_batch_id,\n"
                    "                            NULL AS legacy_description,"
                )
                legacy_facture_reste_g = (
                    "CASE WHEN s.source_type = 'LEGACY_CLIENT_CREDIT' "
                    "AND s.final_amount > 0 AND s.total_weight > 0 "
                    "THEN ROUND(GREATEST(0, s.remaining_amount) / (s.final_amount / s.total_weight), 3) "
                    "ELSE s.remaining_weight END"
                    if has_sale_source_fields
                    else "s.remaining_weight"
                )
                legacy_payment_reste_g = (
                    "MAX(CASE WHEN s.source_type = 'LEGACY_CLIENT_CREDIT' "
                    "AND s.final_amount > 0 AND s.total_weight > 0 "
                    "THEN ROUND(GREATEST(0, s.remaining_amount) / (s.final_amount / s.total_weight), 3) "
                    "ELSE s.remaining_weight END)"
                    if has_sale_source_fields
                    else "COALESCE(MAX(s.remaining_weight), 0.0)"
                )
                sale_client_document_type = (
                    "CASE\n"
                    "                                WHEN COALESCE(s.source_type, 'NORMAL') IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')\n"
                    "                                    THEN 'CREDIT_CLIENT'\n"
                    "                                ELSE 'FACTURE_VENTE'\n"
                    "                            END"
                    if has_sale_source_fields
                    else "'FACTURE_VENTE'"
                )
                payment_client_document_type = (
                    "CASE\n"
                    "                                WHEN MAX(COALESCE(cp.document_type, '')) = 'CREDIT_CLIENT'\n"
                    "                                    THEN 'CREDIT_CLIENT'\n"
                    "                                WHEN COALESCE(MAX(s.source_type), 'NORMAL') IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')\n"
                    "                                    THEN 'CREDIT_CLIENT'\n"
                    "                                WHEN MAX(NULLIF(cp.document_type, '')) IS NOT NULL\n"
                    "                                    THEN MAX(NULLIF(cp.document_type, ''))\n"
                    "                                WHEN cp.sale_id IS NULL THEN 'VERSEMENT_LIBRE'\n"
                    "                                ELSE 'VERSEMENT_PRODUIT'\n"
                    "                            END"
                    if has_sale_source_fields
                    else
                    "COALESCE(\n"
                    "                                MAX(NULLIF(cp.document_type, '')),\n"
                    "                                CASE WHEN cp.sale_id IS NULL THEN 'VERSEMENT_LIBRE' ELSE 'VERSEMENT_PRODUIT' END\n"
                    "                            )"
                )
                sale_facture_number_expr = (
                    "COALESCE(\n"
                    "                                CASE\n"
                    "                                    WHEN NULLIF(s.facture_number, '') LIKE 'F-%'\n"
                    "                                        THEN s.facture_number\n"
                    "                                END,\n"
                    "                                CASE\n"
                    "                                    WHEN COALESCE(s.facture_sequence, 0) > 0\n"
                    "                                        THEN CONCAT('F-', LPAD(s.facture_sequence, 6, '0'))\n"
                    "                                END,\n"
                    "                                NULLIF(s.facture_number, ''),\n"
                    "                                LPAD(s.id, 5, '0')\n"
                    "                            )"
                )
                payment_facture_number_expr = (
                    "COALESCE(\n"
                    "                                    MAX(CASE\n"
                    "                                        WHEN NULLIF(s.facture_number, '') LIKE 'F-%'\n"
                    "                                            THEN s.facture_number\n"
                    "                                    END),\n"
                    "                                    CASE\n"
                    "                                        WHEN COALESCE(MAX(s.facture_sequence), 0) > 0\n"
                    "                                            THEN CONCAT('F-', LPAD(MAX(s.facture_sequence), 6, '0'))\n"
                    "                                    END,\n"
                    "                                    MAX(NULLIF(s.facture_number, '')),\n"
                    "                                    LPAD(MAX(s.id), 5, '0')\n"
                    "                                )"
                )
                versement_number_expr = (
                    "COALESCE(\n"
                    "                                NULLIF(v.versement_number, ''),\n"
                    "                                CASE\n"
                    "                                    WHEN COALESCE(v.versement_sequence, 0) > 0\n"
                    "                                        THEN CONCAT('V-', LPAD(v.versement_sequence, 6, '0'))\n"
                    "                                END,\n"
                    "                                CONCAT('V-', LPAD(v.id, 6, '0'))\n"
                    "                            )"
                )
                versement_facture_number_expr = (
                    "COALESCE(\n"
                    "                                CASE\n"
                    "                                    WHEN NULLIF(s_linked.facture_number, '') LIKE 'F-%'\n"
                    "                                        THEN s_linked.facture_number\n"
                    "                                END,\n"
                    "                                CASE\n"
                    "                                    WHEN COALESCE(s_linked.facture_sequence, 0) > 0\n"
                    "                                        THEN CONCAT('F-', LPAD(s_linked.facture_sequence, 6, '0'))\n"
                    "                                END,\n"
                    "                                CASE\n"
                    "                                    WHEN NULLIF(s_source.facture_number, '') LIKE 'F-%'\n"
                    "                                        THEN s_source.facture_number\n"
                    "                                END,\n"
                    "                                CASE\n"
                    "                                    WHEN COALESCE(s_source.facture_sequence, 0) > 0\n"
                    "                                        THEN CONCAT('F-', LPAD(s_source.facture_sequence, 6, '0'))\n"
                    "                                END,\n"
                    "                                NULLIF(s_source.facture_number, ''),\n"
                    "                                NULLIF(s_linked.facture_number, ''),\n"
                    "                                CASE WHEN s_source.id IS NOT NULL THEN LPAD(s_source.id, 5, '0') END,\n"
                    "                                CASE WHEN s_linked.id IS NOT NULL THEN LPAD(s_linked.id, 5, '0') END\n"
                    "                            )"
                )

                if search_text:
                    search_value = f"%{search_text}%"
                    sale_filters.append(
                        """(
                            c.name LIKE %s OR LPAD(s.id, 5, '0') LIKE %s
                            OR EXISTS (
                                SELECT 1
                                FROM SaleItems si_search
                                JOIN Inventory inv_search ON si_search.inventory_id = inv_search.id
                                WHERE si_search.sale_id = s.id AND inv_search.name LIKE %s
                            )
                            {legacy_sale_search}
                        )""".format(
                            legacy_sale_search=(
                                "OR s.legacy_source_ref LIKE %s OR s.legacy_description LIKE %s"
                                if has_sale_source_fields else ""
                            )
                        )
                    )
                    payment_filters.append(
                        """(
                            c.name LIKE %s OR LPAD(cp.sale_id, 5, '0') LIKE %s
                            OR cp.receipt_number LIKE %s
                            OR vo.operation_number LIKE %s
                            OR EXISTS (
                                SELECT 1
                                FROM SaleItems si_search
                                JOIN Inventory inv_search ON si_search.inventory_id = inv_search.id
                                WHERE si_search.sale_id = cp.sale_id AND inv_search.name LIKE %s
                            )
                            {legacy_payment_search}
                        )""".format(
                            legacy_payment_search=(
                                "OR s.legacy_source_ref LIKE %s OR s.legacy_description LIKE %s"
                                if has_sale_source_fields else ""
                            )
                        )
                    )
                    versement_filters.append(
                        """(
                            c.name LIKE %s
                            OR v.versement_number LIKE %s
                            OR CONCAT('V-', LPAD(v.versement_sequence, 6, '0')) LIKE %s
                            OR CAST(v.id AS CHAR) LIKE %s
                            OR v.notes LIKE %s
                            OR EXISTS (
                                SELECT 1
                                FROM ClientVersementItems cvi_search
                                LEFT JOIN Inventory inv_v_search ON inv_v_search.id = cvi_search.inventory_id
                                WHERE cvi_search.versement_id = v.id
                                  AND (
                                      cvi_search.description LIKE %s
                                      OR inv_v_search.name LIKE %s
                                  )
                            )
                        )"""
                    )
                    sale_params.extend([search_value] * (5 if has_sale_source_fields else 3))
                    payment_params.extend([search_value] * (7 if has_sale_source_fields else 5))
                    versement_params.extend([search_value] * 7)

                if start_date and end_date:
                    sale_filters.append(
                        "s.sale_date >= %s AND s.sale_date < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    payment_filters.append(
                        "COALESCE(vo.created_at, cp.payment_date) >= %s "
                        "AND COALESCE(vo.created_at, cp.payment_date) < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    versement_filters.append(
                        "COALESCE(cvp_last.last_payment_date, v.opened_at) >= %s "
                        "AND COALESCE(cvp_last.last_payment_date, v.opened_at) < DATE_ADD(%s, INTERVAL 1 DAY)"
                    )
                    sale_params.extend([start_date, end_date])
                    payment_params.extend([start_date, end_date])
                    versement_params.extend([start_date, end_date])

                sale_where = "".join(f" AND {condition}" for condition in sale_filters)
                payment_where = "".join(f" AND {condition}" for condition in payment_filters)
                versement_where = "".join(f" AND {condition}" for condition in versement_filters)

                query = f"""
                    SELECT * FROM (
                        -- 1. Facture documents
                        SELECT
                            {sale_facture_number_expr} AS NO,
                            'SALE' AS record_type,
                            'FACTURE' AS document_type,
                            {sale_client_document_type} AS client_document_type,
                            NULL AS versement_type,
                            s.id AS sale_id,
                            {sale_facture_number_expr} AS facture_number,
                            NULL AS payment_id,
                            NULL AS operation_number,
                            NULL AS receipt_number,
                            NULL AS receipt_sequence,
                            c.id AS client_id,
                            c.name AS Nom,
                            s.sale_date AS Dates,
                            (SELECT GROUP_CONCAT(i.name SEPARATOR ' + ')
                             FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id
                             WHERE si.sale_id = s.id) AS Objets,
                            COALESCE(
                                (SELECT SUM(i.weight)
                                 FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id
                                 WHERE si.sale_id = s.id),
                                s.total_weight,
                                0.0
                            ) AS Poids,
                            {sale_source_select}
                            s.final_amount AS Prix,
                            s.paid_amount AS Vers,
                            0.0 AS Disponible,
                            {legacy_facture_reste_g} AS Reste_g,
                            GREATEST(0, s.remaining_amount) AS Reste_DA,
                            s.payment_status AS Etat,
                            NULL AS payment_state,
                            1 AS payment_count,
                            (SELECT GROUP_CONCAT(cp.notes SEPARATOR ' | ')
                             FROM ClientPayments cp
                             WHERE cp.sale_id = s.id AND cp.notes != '') AS Observation
                        FROM Sales s
                        LEFT JOIN Clients c ON s.client_id = c.id
                        WHERE s.client_id IS NOT NULL
                          {sale_where}

                        UNION ALL

                        -- 2. One row per numbered versement document
                        SELECT
                            COALESCE(
                                MAX(NULLIF(cp.receipt_number, '')),
                                MAX(NULLIF(vo.operation_number, '')),
                                CONCAT('VRS-', LPAD(MAX(cp.versement_operation_id), 6, '0')),
                                CONCAT('PAY-', LPAD(MIN(cp.id), 6, '0'))
                            ) AS NO,
                            'PAYMENT' AS record_type,
                            CASE
                                WHEN {payment_client_document_type} = 'CREDIT_CLIENT'
                                    THEN 'CREDIT_CLIENT'
                                ELSE 'VERSEMENT'
                            END AS document_type,
                            {payment_client_document_type} AS client_document_type,
                            CASE
                                WHEN {payment_client_document_type} = 'CREDIT_CLIENT' THEN 'CREDIT_CLIENT'
                                WHEN {payment_client_document_type} = 'VERSEMENT_LIBRE' THEN 'VERSEMENT_LIBRE'
                                WHEN cp.sale_id IS NULL THEN 'VERSEMENT_LIBRE'
                                ELSE 'VERSEMENT_PRODUIT'
                            END AS versement_type,
                            cp.sale_id AS sale_id,
                            CASE
                                WHEN cp.sale_id IS NULL THEN NULL
                                ELSE {payment_facture_number_expr}
                            END AS facture_number,
                            MIN(cp.id) AS payment_id,
                            COALESCE(
                                MAX(NULLIF(cp.receipt_number, '')),
                                MAX(NULLIF(vo.operation_number, '')),
                                CONCAT('VRS-', LPAD(MAX(cp.versement_operation_id), 6, '0')),
                                CONCAT('PAY-', LPAD(MIN(cp.id), 6, '0'))
                            ) AS operation_number,
                            MAX(cp.receipt_number) AS receipt_number,
                            MAX(cp.receipt_sequence) AS receipt_sequence,
                            cp.client_id AS client_id,
                            c.name AS Nom,
                            COALESCE(MAX(vo.created_at), MIN(cp.payment_date)) AS Dates,
                            CASE
                                WHEN {payment_client_document_type} = 'CREDIT_CLIENT' THEN 'Credit client'
                                WHEN cp.sale_id IS NULL THEN 'Versement libre'
                                ELSE CONCAT(
                                    CASE
                                        WHEN {payment_facture_number_expr} IS NULL THEN ''
                                        ELSE CONCAT(
                                            'Facture N° ',
                                            {payment_facture_number_expr},
                                            ' - '
                                        )
                                    END,
                                    COALESCE((
                                        SELECT GROUP_CONCAT(inv.name SEPARATOR ' + ')
                                        FROM SaleItems si JOIN Inventory inv ON si.inventory_id = inv.id
                                        WHERE si.sale_id = cp.sale_id
                                    ), 'Produit')
                                )
                            END AS Objets,
                            CASE
                                WHEN cp.sale_id IS NOT NULL THEN COALESCE((
                                    SELECT SUM(inv.weight)
                                    FROM SaleItems si JOIN Inventory inv ON si.inventory_id = inv.id
                                    WHERE si.sale_id = cp.sale_id
                                ), 0.0)
                                WHEN SUM(COALESCE(cp.purchased_weight, 0.0)) > 0
                                    THEN SUM(cp.purchased_weight)
                                WHEN SUM(COALESCE(cp.metal_rate_at_payment, 0.0)) > 0
                                    THEN SUM(ROUND(cp.amount / NULLIF(cp.metal_rate_at_payment, 0), 3))
                            ELSE 0.0
                            END AS Poids,
                            {payment_source_select}
                            0.0 AS Prix,
                            SUM(cp.amount) AS Vers,
                            CASE
                                WHEN cp.sale_id IS NULL
                                    AND {payment_client_document_type} = 'VERSEMENT_LIBRE'
                                    THEN SUM(COALESCE(cp.remaining_amount, cp.amount))
                                ELSE 0.0
                            END AS Disponible,
                            CASE
                                WHEN cp.sale_id IS NOT NULL THEN COALESCE({legacy_payment_reste_g}, 0.0)
                                ELSE 0.0
                            END AS Reste_g,
                            CASE
                                WHEN cp.sale_id IS NOT NULL
                                    THEN GREATEST(0, COALESCE(MAX(s.remaining_amount), 0.0))
                                ELSE 0.0
                            END AS Reste_DA,
                            COALESCE(MAX(s.payment_status), MAX(cp.payment_state)) AS Etat,
                            MAX(cp.payment_state) AS payment_state,
                            COUNT(cp.id) AS payment_count,
                            GROUP_CONCAT(DISTINCT NULLIF(cp.notes, '') SEPARATOR ' | ') AS Observation
                        FROM ClientPayments cp
                        LEFT JOIN Clients c ON cp.client_id = c.id
                        LEFT JOIN Sales s ON cp.sale_id = s.id
                        LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                        WHERE cp.client_id IS NOT NULL
                          {payment_where}
                        GROUP BY
                            COALESCE(cp.versement_operation_id, -cp.id),
                            cp.sale_id,
                            cp.client_id,
                            c.name

                        UNION ALL

                        -- 3. Top-level ClientVersements documents
                        SELECT
                            {versement_number_expr} AS NO,
                            'PAYMENT' AS record_type,
                            'VERSEMENT' AS document_type,
                            v.versement_type AS client_document_type,
                            v.versement_type AS versement_type,
                            COALESCE(s_linked.id, s_source.id) AS sale_id,
                            {versement_facture_number_expr} AS facture_number,
                            NULL AS payment_id,
                            {versement_number_expr} AS operation_number,
                            NULL AS receipt_number,
                            NULL AS receipt_sequence,
                            v.client_id AS client_id,
                            c.name AS Nom,
                            COALESCE(cvp_last.last_payment_date, v.opened_at) AS Dates,
                            COALESCE(
                                (
                                    SELECT GROUP_CONCAT(
                                        COALESCE(NULLIF(cvi.description, ''), inv.name)
                                        SEPARATOR ' + '
                                    )
                                    FROM ClientVersementItems cvi
                                    LEFT JOIN Inventory inv ON inv.id = cvi.inventory_id
                                    WHERE cvi.versement_id = v.id
                                      AND COALESCE(cvi.status, 'OPEN') <> 'CANCELLED'
                                ),
                                NULLIF(v.notes, ''),
                                CASE
                                    WHEN v.versement_type = 'VERSEMENT_LIBRE' THEN 'Versement libre'
                                    ELSE 'Versement produit'
                                END
                            ) AS Objets,
                            COALESCE(NULLIF(v.total_weight, 0), NULLIF(v.paid_weight, 0), 0.0) AS Poids,
                            'NORMAL' AS source_type,
                            0 AS is_legacy_credit,
                            NULL AS legacy_source_ref,
                            NULL AS legacy_import_batch_id,
                            NULL AS legacy_description,
                            v.total_amount AS Prix,
                            v.paid_amount AS Vers,
                            CASE
                                WHEN v.versement_type = 'VERSEMENT_LIBRE'
                                    THEN GREATEST(0, COALESCE(v.available_amount, v.total_amount - v.used_amount, 0.0))
                                ELSE 0.0
                            END AS Disponible,
                            CASE
                                WHEN v.versement_type = 'VERSEMENT_LIBRE' THEN 0.0
                                ELSE GREATEST(0, COALESCE(v.remaining_weight, v.total_weight - v.paid_weight, 0.0))
                            END AS Reste_g,
                            CASE
                                WHEN v.versement_type = 'VERSEMENT_LIBRE' THEN 0.0
                                ELSE GREATEST(0, COALESCE(v.remaining_amount, v.total_amount - v.paid_amount, 0.0))
                            END AS Reste_DA,
                            v.status AS Etat,
                            v.status AS payment_state,
                            (
                                SELECT COUNT(*)
                                FROM ClientVersementPayments cvp_count
                                WHERE cvp_count.versement_id = v.id
                                  AND (
                                      GREATEST(COALESCE(cvp_count.amount_base, 0), COALESCE(cvp_count.amount, 0)) > 0.05
                                      OR COALESCE(cvp_count.paid_weight, 0) > 0.005
                                  )
                                  AND COALESCE(cvp_count.source_type, '') <> 'CORRECTION'
                                  AND COALESCE(cvp_count.payment_method, '') <> 'REVERSAL'
                                  AND NOT EXISTS (
                                      SELECT 1
                                      FROM ClientVersementPayments cvp_count_reversal
                                      WHERE cvp_count_reversal.versement_id = cvp_count.versement_id
                                        AND cvp_count_reversal.source_type = 'CORRECTION'
                                        AND cvp_count_reversal.payment_method = 'REVERSAL'
                                        AND cvp_count_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_count.id, '%')
                                      LIMIT 1
                                  )
                            ) AS payment_count,
                            v.notes AS Observation
                        FROM ClientVersements v
                        LEFT JOIN Clients c ON c.id = v.client_id
                        LEFT JOIN (
                            SELECT
                                cvp_latest.versement_id,
                                MAX(cvp_latest.payment_date) AS last_payment_date
                            FROM ClientVersementPayments cvp_latest
                            WHERE (
                                  GREATEST(COALESCE(cvp_latest.amount_base, 0), COALESCE(cvp_latest.amount, 0)) > 0.05
                                  OR COALESCE(cvp_latest.paid_weight, 0) > 0.005
                              )
                              AND COALESCE(cvp_latest.source_type, '') <> 'CORRECTION'
                              AND COALESCE(cvp_latest.payment_method, '') <> 'REVERSAL'
                              AND NOT EXISTS (
                                  SELECT 1
                                  FROM ClientVersementPayments cvp_latest_reversal
                                  WHERE cvp_latest_reversal.versement_id = cvp_latest.versement_id
                                    AND cvp_latest_reversal.source_type = 'CORRECTION'
                                    AND cvp_latest_reversal.payment_method = 'REVERSAL'
                                    AND cvp_latest_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_latest.id, '%')
                                  LIMIT 1
                              )
                            GROUP BY cvp_latest.versement_id
                        ) cvp_last ON cvp_last.versement_id = v.id
                        LEFT JOIN Sales s_linked ON s_linked.id = v.linked_sale_id
                        LEFT JOIN Sales s_source ON s_source.id = (
                            SELECT s2.id
                            FROM Sales s2
                            WHERE s2.source_versement_id = v.id
                            ORDER BY s2.sale_date DESC, s2.id DESC
                            LIMIT 1
                        )
                        WHERE v.client_id IS NOT NULL
                          {versement_where}
                    ) AS combined_data
                    WHERE 1=1
                """

                params = sale_params + payment_params + versement_params

                if debt_status == "WITH_DEBT":
                    query += " AND document_type = 'FACTURE' AND (Reste_g > 0.005 OR Reste_DA > 0.05)"
                elif debt_status == "PAID":
                    query += " AND document_type = 'FACTURE' AND (Reste_g <= 0.005 AND Reste_DA <= 0.05)"
                elif debt_status == "AVAILABLE":
                    query += " AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_LIBRE' AND Disponible > 0.05"
                elif debt_status == "CONSUMED":
                    query += " AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_LIBRE' AND Disponible <= 0.05"

                if payment_type in {"INVOICE", "FACTURE", "FACTURE_VENTE"}:
                    query += " AND document_type = 'FACTURE'"
                elif payment_type == "VERSEMENT":
                    query += " AND document_type = 'VERSEMENT'"
                elif payment_type in {"PRODUCT", "VERSEMENT_PRODUIT"}:
                    query += " AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_PRODUIT'"
                elif payment_type in {"WEIGHT", "POIDS", "VERSEMENT_POIDS"}:
                    query += " AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_POIDS'"
                elif payment_type in {"FREE", "VERSEMENT_LIBRE"}:
                    query += " AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_LIBRE'"
                elif payment_type == "CREDIT_CLIENT":
                    query += " AND client_document_type = 'CREDIT_CLIENT'"

                if source_filter == "LEGACY_CLIENT_CREDIT":
                    if not has_sale_source_fields:
                        return []
                    query += " AND source_type = %s"
                    params.append("LEGACY_CLIENT_CREDIT")
                elif source_filter == "NORMAL":
                    query += " AND COALESCE(source_type, 'NORMAL') = %s AND client_document_type <> 'CREDIT_CLIENT'"
                    params.append("NORMAL")

                query += f" ORDER BY Dates DESC, record_type ASC, client_id DESC, NO DESC LIMIT {limit} OFFSET {offset}"
                cursor.execute(query, tuple(params))
                return cursor.fetchall()

        except Exception as e:
            logger.error(f"Erreur get_excel_style_paginated: {e}")
            return []
