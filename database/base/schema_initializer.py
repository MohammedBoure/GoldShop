"""
schema_initializer.py
---------------------
يُشغّل جميع استعلامات CREATE / ALTER / INSERT / VIEW / INDEX
لتهيئة قاعدة البيانات، ويُنشئ المستخدم الافتراضي Admin.
"""

import json
import hashlib
import logging
import mysql.connector

from .tables import (
    REFERENCE_TABLE_QUERIES,
    PARTNER_TABLE_QUERIES,
    TREASURY_SESSION_TABLE_QUERIES,
    INVENTORY_SALES_TABLE_QUERIES,
    PAYMENT_TABLE_QUERIES,
    FINANCIAL_TABLE_QUERIES,
    SERVICES_LOG_TABLE_QUERIES,
)
from .views_indexes import VIEW_QUERIES, INDEX_QUERIES

logger = logging.getLogger("JEWELLERY_SYS")

ALL_SCHEMA_QUERIES = (
    REFERENCE_TABLE_QUERIES
    + PARTNER_TABLE_QUERIES
    + TREASURY_SESSION_TABLE_QUERIES
    + INVENTORY_SALES_TABLE_QUERIES
    + PAYMENT_TABLE_QUERIES
    + FINANCIAL_TABLE_QUERIES
    + SERVICES_LOG_TABLE_QUERIES
)

SCHEMA_FINGERPRINT_KEY = "schema_fingerprint"

_ALL_PERMISSIONS = [
    "nav_dashboard", "nav_inventory", "nav_sales", "nav_pos", "nav_versement",
    "nav_partners", "nav_services", "nav_finance", "nav_reports", "nav_history",
    "nav_data", "nav_settings", "nav_market",
    "nav_data_view", "nav_reports_view", "nav_history_view", "nav_market_view",
    "tab_clients", "tab_suppliers", "tab_repairs", "tab_artisans", "finance_view", "tab_treasury",
    "tab_cashbox", "tab_expenses", "tab_hist_sessions", "tab_hist_sales", "tab_hist_products",
    "tab_config", "tab_system_logs", "tab_users", "tab_metals", "tab_categories", "tab_product_names",
    "tab_invoice_notes", "tab_locations", "tab_currencies", "tab_treasury_locs",
    "tab_exp_cats", "tab_inv_list", "tab_inv_form", "tab_treasury_ops",
    "tool_calculator", "tool_audit", "tool_zakat", "tool_market_prices",
    "act_pos_discount", "act_pos_cancel", "act_client_manage", "act_sup_manage",
    "act_repair_manage", "act_artisan_manage", "act_cash_manage", "act_expense_manage",
    "act_master_manage", "act_user_manage", "act_sys_settings", "act_report_export",
    "act_hist_view", "act_inv_edit", "act_inv_cost", "dashboard_view", "act_view_stats",
    "inventory_view", "act_inv_add", "act_inv_delete", "act_inv_print", "sales_view",
    "act_session_open", "act_session_close", "act_client_add", "act_client_edit",
    "act_client_delete", "act_sup_add", "act_sup_edit", "act_sup_delete", "act_repair_add",
    "act_repair_update", "act_artisan_pay", "act_cash_transfer", "act_expense_add",
    "act_expense_delete", "act_master_edit",
    "act_sale_correction",
]


class SchemaInitializer:
    """ينفّذ تهيئة المخطط الكاملة على اتصال معطى."""

    def __init__(self, connection_manager):
        self._cm = connection_manager

    def initialize(self, force: bool = False) -> None:
        try:
            fingerprint = self._schema_fingerprint()
            with self._cm.get_db_connection() as conn:
                cursor = conn.cursor()
                if not force and self._is_schema_current(cursor, fingerprint):
                    self._create_default_admin(cursor)
                    logger.info("Schema already current; skipped startup checks.")
                    return
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
                try:

                    self._run_queries(cursor, ALL_SCHEMA_QUERIES, "Schema")
                    self._run_queries(cursor, VIEW_QUERIES, "Views")
                    self._run_queries(cursor, INDEX_QUERIES, "Indexes", ignore_errors=True)

                    self._create_default_admin(cursor)
                    self._store_schema_fingerprint(cursor, fingerprint)

                finally:
                    cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
                logger.info("✅ Schema initialized successfully.")

        except mysql.connector.Error as err:
            logger.error(f"❌ Failed to initialize schema: {err}")

    @staticmethod
    def _schema_fingerprint() -> str:
        payload = "\n".join(
            ALL_SCHEMA_QUERIES
            + VIEW_QUERIES
            + INDEX_QUERIES
            + _ALL_PERMISSIONS
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _is_schema_current(self, cursor, fingerprint: str) -> bool:
        self._ensure_metadata_table(cursor)
        cursor.execute(
            "SELECT meta_value FROM AppMetadata WHERE meta_key = %s",
            (SCHEMA_FINGERPRINT_KEY,),
        )
        row = cursor.fetchone()
        return bool(row and row[0] == fingerprint)

    @staticmethod
    def _ensure_metadata_table(cursor) -> None:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS AppMetadata (
                meta_key VARCHAR(100) PRIMARY KEY,
                meta_value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """
        )

    @staticmethod
    def _store_schema_fingerprint(cursor, fingerprint: str) -> None:
        cursor.execute(
            """
            INSERT INTO AppMetadata (meta_key, meta_value)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE
                meta_value = VALUES(meta_value),
                updated_at = CURRENT_TIMESTAMP
            """,
            (SCHEMA_FINGERPRINT_KEY, fingerprint),
        )

    @staticmethod
    def _run_queries(cursor, queries: list, label: str, ignore_errors: bool = False) -> None:
        logger.info(f"Running {label} queries ({len(queries)} total)…")
        for query in queries:
            try:
                cursor.execute(query)
                while cursor.nextset():
                    pass
            except mysql.connector.Error as err:
                if ignore_errors:
                    continue
                logger.warning(f"{label} warning (safe to ignore for ALTER): {err}")

    def _create_default_admin(self, cursor) -> None:
        try:
            password_hash = hashlib.sha256("admin123".encode()).hexdigest()
            cursor.execute(
                """
                INSERT INTO Users (username, password_hash, full_name, role, permissions)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    role = VALUES(role),
                    permissions = VALUES(permissions)
                """,
                ('admin', password_hash, 'Administrator', 'Admin', json.dumps(_ALL_PERMISSIONS)),
            )
        except Exception as e:
            logger.error(f"Error creating default admin: {e}")
