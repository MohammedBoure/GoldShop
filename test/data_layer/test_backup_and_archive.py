import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import mysql.connector
import pandas as pd

from database.auto_backup_worker import AutoBackupWorker
from database.base import archive_view_manager as archive_module
from database.base import backup_manager as backup_module
from database.base import connection as connection_module
from database.base.archive_view_manager import ArchiveViewManager
from database.base.backup_manager import BackupManager
from database.base.connection import ConnectionManager, ensure_database_exists, load_db_config
from database.base.config import TABLE_IMPORT_ORDER
from database.base.schema_initializer import SchemaInitializer
from database.base.tables import (
    FINANCIAL_TABLE_QUERIES,
    INVENTORY_SALES_TABLE_QUERIES,
    PARTNER_TABLE_QUERIES,
    PAYMENT_TABLE_QUERIES,
    TREASURY_SESSION_TABLE_QUERIES,
)
from database.base.views_indexes import INDEX_QUERIES, VIEW_QUERIES
from test.support import FakeConnection, FakeDB, ScriptedCursor


class ConnectedRaw(FakeConnection):
    def is_connected(self):
        return not self.closed


class SchemaCursor(ScriptedCursor):
    def nextset(self):
        return False


class RestoreChainCursor(ScriptedCursor):
    def __init__(self, columns):
        super().__init__()
        self.columns = columns
        self.inserts = {}

    def execute(self, query, params=None):
        self.executed.append((query, params))
        if query == "SHOW TABLES":
            self._active = [(table,) for table in self.columns]
        elif query.startswith("SHOW COLUMNS FROM `"):
            table = query.split("`")[1]
            self._active = [(column,) for column in self.columns[table]]
        elif "information_schema.COLUMNS" in query:
            self._active = [("",)]
        else:
            self._active = []

    def executemany(self, query, params):
        rows = list(params)
        self.executed.append((query, rows))
        table = query.split("`")[1]
        self.inserts[table] = rows


class FakeEngineConnection:
    def __init__(self):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False

    def close(self):
        self.closed = True


class FakeEngine:
    def __init__(self, connection=None):
        self.connection = connection or FakeEngineConnection()

    def connect(self):
        return self.connection


class TemporaryWorkingDirectoryTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.original_cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.original_cwd)
        self.temp_dir.cleanup()

    def make_csv_zip(self, zip_name, files):
        zip_path = self.root / zip_name
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for table_name, frame in files.items():
                csv_path = self.root / f"{table_name}.csv"
                frame.to_csv(csv_path, index=False)
                archive.write(csv_path, csv_path.name)
                csv_path.unlink()
        return zip_path


class BackupCsvWorkflowTests(TemporaryWorkingDirectoryTestCase):
    def test_csv_backup_exports_schema_order_and_removes_temporary_files(self):
        connection = FakeEngineConnection()
        db = SimpleNamespace(engine=FakeEngine(connection))
        manager = BackupManager(db)
        exported_tables = []

        def read_table(statement, _connection):
            query = str(statement)
            table_name = "Users" if "`Users`" in query else "CustomEvents"
            exported_tables.append(table_name)
            return pd.DataFrame([{"id": 1, "name": table_name}])

        output = self.root / "backup.zip"
        inspector = SimpleNamespace(get_table_names=lambda: ["CustomEvents", "Users"])
        with patch.object(backup_module.sqlalchemy, "inspect", return_value=inspector), patch.object(
            pd, "read_sql_query", side_effect=read_table
        ):
            ok, message = manager.backup_database_csv(str(output))

        self.assertTrue(ok)
        self.assertIn("backup.zip", message)
        self.assertEqual(exported_tables, ["Users", "CustomEvents"])
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(set(archive.namelist()), {"Users.csv", "CustomEvents.csv"})
        self.assertTrue(connection.closed)
        self.assertFalse((self.root / "temp_backup_csv").exists())

    def test_csv_backup_reports_engine_connection_failure_and_cleans_up(self):
        engine = MagicMock()
        engine.connect.side_effect = RuntimeError("engine unavailable")
        manager = BackupManager(SimpleNamespace(engine=engine))

        ok, message = manager.backup_database_csv(str(self.root / "failure.zip"))

        self.assertFalse(ok)
        self.assertIn("engine unavailable", message)
        self.assertFalse((self.root / "temp_backup_csv").exists())

    def test_csv_restore_inserts_valid_columns_and_closes_connection(self):
        input_zip = self.make_csv_zip(
            "restore.zip", {"Users": pd.DataFrame([{"id": 1, "username": "admin"}])}
        )
        cursor = ScriptedCursor(
            responses=[
                [],
                [("Users",)],
                [],
                [("id",), ("username",)],
                [("",)],
                [("",)],
                [],
            ]
        )
        connection = ConnectedRaw(cursor)
        manager = BackupManager(FakeDB(connection))

        ok, message = manager.restore_database_csv(str(input_zip))

        self.assertTrue(ok)
        self.assertEqual(message, "CSV Restore Success.")
        insert_calls = [
            params for sql, params in cursor.executed if sql.startswith("INSERT INTO `Users`")
        ]
        self.assertEqual(insert_calls, [[(1, "admin")]])
        self.assertEqual(connection.transactions, 1)
        self.assertEqual(connection.commits, 1)
        self.assertTrue(connection.closed)
        self.assertFalse((self.root / "temp_restore_csv").exists())

    def test_csv_restore_preserves_linked_facture_versement_and_treasury_chain(self):
        input_zip = self.make_csv_zip(
            "operational_restore.zip",
            {
                "Clients": pd.DataFrame([{"id": 41, "name": "__CODEX_RESTORE_CLIENT"}]),
                "TreasuryLocations": pd.DataFrame([{"id": 7, "name": "__CODEX_SAFE", "type": "SAFE"}]),
                "Sales": pd.DataFrame([{"id": 321, "client_id": 41, "total_amount": 100, "final_amount": 100}]),
                "VersementOperations": pd.DataFrame([{
                    "id": 1,
                    "operation_number": "VRS-000001",
                    "client_id": 41,
                    "sale_id": 321,
                    "operation_type": "PRODUCT",
                }]),
                "ClientPayments": pd.DataFrame([{
                    "id": 55,
                    "client_id": 41,
                    "sale_id": 321,
                    "versement_operation_id": 1,
                    "amount": 25,
                }]),
                "MoneyTransactions": pd.DataFrame([{
                    "id": 77,
                    "location_id": 7,
                    "currency_id": 1,
                    "amount": 25,
                    "transaction_type": "VERSEMENT_CLIENT",
                    "related_sale_id": 321,
                    "related_payment_id": 55,
                }]),
            },
        )
        columns = {
            "Clients": ["id", "name"],
            "TreasuryLocations": ["id", "name", "type"],
            "Sales": ["id", "client_id", "total_amount", "final_amount"],
            "VersementOperations": ["id", "operation_number", "client_id", "sale_id", "operation_type"],
            "ClientPayments": ["id", "client_id", "sale_id", "versement_operation_id", "amount"],
            "MoneyTransactions": [
                "id", "location_id", "currency_id", "amount", "transaction_type",
                "related_sale_id", "related_payment_id",
            ],
        }
        cursor = RestoreChainCursor(columns)
        connection = ConnectedRaw(cursor)

        ok, _message = BackupManager(FakeDB(connection)).restore_database_csv(str(input_zip))

        self.assertTrue(ok)
        insert_order = [
            query.split("`")[1]
            for query, _params in cursor.executed
            if query.startswith("INSERT INTO `")
        ]
        self.assertEqual(
            insert_order,
            ["TreasuryLocations", "Clients", "Sales", "VersementOperations", "ClientPayments", "MoneyTransactions"],
        )
        self.assertEqual(cursor.inserts["VersementOperations"][0][1], "VRS-000001")
        self.assertEqual(cursor.inserts["ClientPayments"][0][3], 1)
        self.assertEqual(cursor.inserts["MoneyTransactions"][0][-1], 55)

    def test_csv_restore_rejects_backup_with_only_empty_tables(self):
        input_zip = self.make_csv_zip(
            "empty.zip", {"Users": pd.DataFrame(columns=["id", "username"])}
        )
        connection = ConnectedRaw(ScriptedCursor(responses=[[], []]))

        ok, message = BackupManager(FakeDB(connection)).restore_database_csv(str(input_zip))

        self.assertFalse(ok)
        self.assertEqual(message, "Backup file is empty.")
        self.assertEqual(connection.commits, 0)
        self.assertTrue(connection.closed)

    def test_csv_restore_reports_invalid_archive_before_database_access(self):
        invalid_zip = self.root / "invalid.zip"
        invalid_zip.write_text("not a zip file", encoding="utf-8")
        db = FakeDB()

        ok, message = BackupManager(db).restore_database_csv(str(invalid_zip))

        self.assertFalse(ok)
        self.assertIn("Restore failed:", message)
        self.assertEqual(db.connection_calls, 0)

    def test_export_and_purge_archives_old_rows_before_deleting_them(self):
        engine = FakeEngine()
        delete_connection = FakeConnection(ScriptedCursor())
        db = FakeDB(delete_connection)
        db.engine = engine
        output = self.root / "old_logs.zip"
        old_transactions = pd.DataFrame([{"id": 4, "transaction_date": "2020-01-01"}])

        with patch.object(pd, "read_sql", side_effect=[old_transactions, pd.DataFrame()]):
            ok, message = BackupManager(db).export_and_purge_tables(str(output), days_to_keep=90)

        self.assertTrue(ok)
        self.assertIn(str(output), message)
        self.assertEqual(len(delete_connection.cursor_instance.executed), 2)
        self.assertEqual(delete_connection.commits, 1)
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(archive.namelist(), ["SupplierTransactions.csv"])

    def test_auto_backup_replaces_previous_archive_and_writes_csv_zip(self):
        target = self.root / "safe"
        previous_dir = target / "Auto_Backups"
        previous_dir.mkdir(parents=True)
        (previous_dir / "old.zip").write_bytes(b"old")
        db = SimpleNamespace(engine=FakeEngine())
        inspector = SimpleNamespace(get_table_names=lambda: ["Users"])

        with patch.object(backup_module.sqlalchemy, "inspect", return_value=inspector), patch.object(
            pd, "read_sql_query", return_value=pd.DataFrame([{"id": 1}])
        ):
            ok = BackupManager(db).create_auto_backup(str(target))

        self.assertTrue(ok)
        archives = list(previous_dir.glob("*.zip"))
        self.assertEqual(len(archives), 1)
        self.assertNotEqual(archives[0].name, "old.zip")
        with zipfile.ZipFile(archives[0]) as archive:
            self.assertEqual(archive.namelist(), ["Users.csv"])
        self.assertFalse((self.root / "temp_auto_backup_csv").exists())


class LegacySchemaUpgradeTests(unittest.TestCase):
    def test_forced_upgrade_issues_versement_backfill_and_cash_link_migrations(self):
        cursor = SchemaCursor()

        SchemaInitializer(FakeDB(FakeConnection(cursor))).initialize(force=True)

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("CREATE TABLE IF NOT EXISTS VersementOperations", statements)
        self.assertIn("ALTER TABLE VersementOperations ADD COLUMN operation_number", statements)
        self.assertIn("uq_versement_operation_source_payment", statements)
        self.assertIn("INSERT IGNORE INTO VersementOperations", statements)
        self.assertIn("SET cp.versement_operation_id = vo.id", statements)
        self.assertIn("ADD COLUMN related_payment_id", statements)
        self.assertIn("fk_money_transactions_payment", statements)

    def test_initializer_second_run_with_current_fingerprint_skips_backfill(self):
        initial_cursor = SchemaCursor()
        fingerprint = SchemaInitializer._schema_fingerprint()
        current_cursor = SchemaCursor(responses=[[], (fingerprint,), []])
        manager = SchemaInitializer(
            FakeDB(FakeConnection(initial_cursor), FakeConnection(current_cursor))
        )

        manager.initialize(force=True)
        manager.initialize()

        first_statements = "\n".join(query for query, _params in initial_cursor.executed)
        second_statements = "\n".join(query for query, _params in current_cursor.executed)
        self.assertIn("INSERT IGNORE INTO VersementOperations", first_statements)
        self.assertNotIn("INSERT IGNORE INTO VersementOperations", second_statements)
        self.assertIn("SELECT meta_value FROM AppMetadata", second_statements)

    def test_legacy_payment_upgrade_links_rows_without_automatic_deletion(self):
        payment_sql = "\n".join(PAYMENT_TABLE_QUERIES)
        financial_sql = "\n".join(FINANCIAL_TABLE_QUERIES)

        self.assertIn("INSERT IGNORE INTO VersementOperations", payment_sql)
        self.assertIn("WHERE cp.versement_operation_id IS NULL", payment_sql)
        self.assertNotIn("DELETE FROM ClientPayments", payment_sql)
        self.assertIn("related_payment_id", financial_sql)
        self.assertIn("REFERENCES ClientPayments", financial_sql)

    def test_client_credit_receipt_sequence_is_separate_from_versement_sequence(self):
        payment_sql = "\n".join(PAYMENT_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS ClientVersementReceiptSequence", payment_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS ClientCreditReceiptSequence", payment_sql)
        self.assertIn("INSERT IGNORE INTO ClientCreditReceiptSequence", payment_sql)
        self.assertIn("document_type IN ('VERSEMENT_LIBRE', 'VERSEMENT_PRODUIT')", payment_sql)
        self.assertIn("document_type = 'CREDIT_CLIENT'", payment_sql)
        self.assertIn("AND document_type = 'VERSEMENT_PRODUIT'", payment_sql)


class ClientCreditSchemaTests(unittest.TestCase):
    def test_sales_schema_defines_legacy_credit_columns_for_new_and_existing_databases(self):
        sales_sql = "\n".join(INVENTORY_SALES_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS Sales", sales_sql)
        self.assertIn("source_type ENUM('NORMAL', 'LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')", sales_sql)
        self.assertIn("source_type", sales_sql)
        self.assertIn("NOT NULL DEFAULT 'NORMAL'", sales_sql)
        for column in (
            "legacy_import_batch_id",
            "legacy_import_row_id",
            "legacy_source_ref",
            "legacy_description",
            "legacy_imported_at",
        ):
            self.assertIn(column, sales_sql)
            self.assertIn(f"ALTER TABLE Sales ADD COLUMN {column}", sales_sql)
        self.assertIn("ALTER TABLE Sales ADD COLUMN source_type", sales_sql)
        self.assertIn("idx_sales_source_date", sales_sql)
        self.assertIn("(source_type, sale_date)", sales_sql)
        self.assertIn("idx_sales_legacy_import_batch", sales_sql)
        self.assertIn("(legacy_import_batch_id)", sales_sql)

    def test_legacy_import_rows_can_stage_and_publish_client_credit_excel_rows(self):
        partner_sql = "\n".join(PARTNER_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS LegacyImportRows", partner_sql)
        self.assertIn("import_domain ENUM('SUPPLIER_CREDIT', 'CLIENT_CREDIT'", partner_sql)
        self.assertIn("ALTER TABLE LegacyImportBatches ADD COLUMN import_domain", partner_sql)
        self.assertIn("workbook_year", partner_sql)
        self.assertIn("source_sheet_count", partner_sql)
        for column in (
            "proposed_client_id",
            "proposed_client_name",
            "published_sale_id",
            "published_payment_id",
        ):
            self.assertIn(column, partner_sql)
            self.assertIn(f"ALTER TABLE LegacyImportRows ADD COLUMN {column}", partner_sql)
        self.assertIn("fk_legacy_import_rows_client", partner_sql)
        self.assertIn("REFERENCES Clients(id)", partner_sql)
        self.assertIn("idx_legacy_import_rows_client_status", partner_sql)
        self.assertIn("idx_legacy_import_rows_published_client", partner_sql)

    def test_schema_has_structured_credit_client_excel_rows_with_migrations(self):
        partner_sql = "\n".join(PARTNER_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS LegacyClientCreditRows", partner_sql)
        for column in (
            "client_name",
            "credit_date",
            "object_description",
            "weight_g",
            "amount_da",
            "paid_amount_da",
            "remaining_amount_da",
            "observation",
            "published_sale_id",
            "published_payment_id",
        ):
            self.assertIn(column, partner_sql)
            self.assertIn(f"ALTER TABLE LegacyClientCreditRows ADD COLUMN {column}", partner_sql)
        self.assertIn("uq_legacy_client_credit_row_identity", partner_sql)
        self.assertIn("idx_legacy_client_credit_batch_status", partner_sql)
        self.assertIn("fk_legacy_client_credit_batch", partner_sql)
        self.assertIn("fk_legacy_client_credit_client", partner_sql)

    def test_schema_has_structured_credit_supplier_excel_rows_with_migrations(self):
        partner_sql = "\n".join(PARTNER_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS LegacySupplierCreditRows", partner_sql)
        for column in (
            "ledger_domain",
            "sheet_name",
            "operation_date",
            "article_description",
            "raw_weight",
            "input_purity",
            "accounted_weight",
            "labor_price_per_gram",
            "money_amount",
            "tpe_amount",
            "card_number",
            "purchase_price",
            "sale_price",
            "loss_weight",
            "visible_total_weight",
            "visible_total_amount",
            "weight_difference",
            "amount_difference",
            "observation",
            "published_operation_id",
            "published_transaction_id",
        ):
            self.assertIn(column, partner_sql)
            self.assertIn(f"ALTER TABLE LegacySupplierCreditRows ADD COLUMN {column}", partner_sql)
        self.assertIn("'TPE'", partner_sql)
        self.assertIn("'SCRAP_GOLD'", partner_sql)
        self.assertIn("idx_legacy_supplier_credit_sheet_domain", partner_sql)
        self.assertIn("fk_legacy_supplier_credit_batch", partner_sql)
        self.assertIn("fk_legacy_supplier_credit_account", partner_sql)

    def test_forced_schema_initialization_runs_client_credit_migrations(self):
        cursor = SchemaCursor()

        SchemaInitializer(FakeDB(FakeConnection(cursor))).initialize(force=True)

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("ALTER TABLE Sales ADD COLUMN source_type", statements)
        self.assertIn("ALTER TABLE Sales ADD COLUMN legacy_source_ref", statements)
        self.assertIn("ALTER TABLE Sales ADD INDEX idx_sales_source_date", statements)
        self.assertIn("ALTER TABLE Sales ADD INDEX idx_sales_legacy_import_batch", statements)
        self.assertIn("ALTER TABLE LegacyImportBatches ADD COLUMN import_domain", statements)
        self.assertIn("ALTER TABLE LegacyImportRows ADD COLUMN proposed_client_id", statements)
        self.assertIn("ALTER TABLE LegacyImportRows ADD COLUMN published_sale_id", statements)
        self.assertIn("ALTER TABLE LegacyImportRows ADD INDEX idx_legacy_import_rows_client_status", statements)
        self.assertIn("CREATE TABLE IF NOT EXISTS LegacyClientCreditRows", statements)
        self.assertIn("ALTER TABLE LegacyClientCreditRows ADD COLUMN object_description", statements)
        self.assertIn("CREATE TABLE IF NOT EXISTS LegacySupplierCreditRows", statements)
        self.assertIn("ALTER TABLE LegacySupplierCreditRows ADD COLUMN ledger_domain", statements)


class InventoryCountSchemaTests(unittest.TestCase):
    def test_schema_defines_full_inventory_count_tables(self):
        sales_sql = "\n".join(INVENTORY_SALES_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS InventoryCountDocumentSequence", sales_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS InventoryCountSessions", sales_sql)
        self.assertIn("scope ENUM('FULL') NOT NULL DEFAULT 'FULL'", sales_sql)
        self.assertIn("status ENUM('DRAFT', 'COUNTING', 'REVIEW', 'CLOSED', 'CANCELLED')", sales_sql)
        self.assertIn("expected_item_count INT NOT NULL DEFAULT 0", sales_sql)
        self.assertIn("weight_difference DECIMAL(15, 3)", sales_sql)

        self.assertIn("CREATE TABLE IF NOT EXISTS InventoryCountItems", sales_sql)
        self.assertIn("inventory_id INT NULL", sales_sql)
        self.assertIn("snapshot_barcode VARCHAR(50) NULL", sales_sql)
        self.assertIn("snapshot_item_type ENUM('WEIGHT', 'PIECE') NOT NULL DEFAULT 'WEIGHT'", sales_sql)
        self.assertIn("count_status ENUM('NOT_COUNTED', 'FOUND', 'MISSING', 'DIFFERENT', 'IGNORED')", sales_sql)
        self.assertIn("UNIQUE KEY uq_inventory_count_item (count_id, inventory_id)", sales_sql)
        self.assertIn("FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL", sales_sql)
        self.assertIn("ALTER TABLE InventoryCountItems MODIFY COLUMN inventory_id INT NULL", sales_sql)

        self.assertIn("CREATE TABLE IF NOT EXISTS InventoryCountExtraItems", sales_sql)
        self.assertIn("UNIQUE KEY uq_inventory_count_extra_barcode (count_id, observed_barcode)", sales_sql)
        self.assertIn("linked_inventory_id INT NULL", sales_sql)

        self.assertIn("CREATE TABLE IF NOT EXISTS InventoryCountAdjustments", sales_sql)
        self.assertIn("'MARK_LOST'", sales_sql)
        self.assertIn("'CREATE_INVENTORY'", sales_sql)
        self.assertIn("previous_payload_json JSON NULL", sales_sql)
        self.assertIn("new_payload_json JSON NULL", sales_sql)

    def test_backup_restore_order_respects_inventory_count_dependencies(self):
        self.assertLess(TABLE_IMPORT_ORDER.index("Inventory"), TABLE_IMPORT_ORDER.index("InventoryCountSessions"))
        self.assertLess(
            TABLE_IMPORT_ORDER.index("InventoryCountDocumentSequence"),
            TABLE_IMPORT_ORDER.index("InventoryCountSessions"),
        )
        self.assertLess(TABLE_IMPORT_ORDER.index("InventoryCountSessions"), TABLE_IMPORT_ORDER.index("InventoryCountItems"))
        self.assertLess(TABLE_IMPORT_ORDER.index("InventoryCountSessions"), TABLE_IMPORT_ORDER.index("InventoryCountExtraItems"))
        self.assertLess(TABLE_IMPORT_ORDER.index("InventoryCountItems"), TABLE_IMPORT_ORDER.index("InventoryCountAdjustments"))
        self.assertLess(TABLE_IMPORT_ORDER.index("InventoryCountExtraItems"), TABLE_IMPORT_ORDER.index("InventoryCountAdjustments"))
        self.assertLess(TABLE_IMPORT_ORDER.index("InventoryCountAdjustments"), TABLE_IMPORT_ORDER.index("Sales"))


class ClientCommandSchemaTests(unittest.TestCase):
    def test_schema_defines_client_commands_for_future_product_orders(self):
        sales_sql = "\n".join(INVENTORY_SALES_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS ClientCommandDocumentSequence", sales_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS ClientCommands", sales_sql)
        for column in (
            "client_id INT NOT NULL",
            "command_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
            "expected_delivery_date DATE NULL",
            "status ENUM('PENDING', 'CONFIRMED', 'IN_PROGRESS', 'READY', 'DELIVERED', 'CANCELLED')",
            "total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0",
            "paid_amount DECIMAL(15, 2) NOT NULL DEFAULT 0",
            "remaining_amount DECIMAL(15, 2)",
            "payment_status ENUM('UNPAID', 'PARTIAL', 'PAID')",
            "product_name VARCHAR(200) NOT NULL",
            "item_type ENUM('WEIGHT', 'PIECE') NOT NULL DEFAULT 'WEIGHT'",
            "metal_cost_per_gram DECIMAL(10, 2) DEFAULT 0",
            "labor_cost_per_gram DECIMAL(10, 2) DEFAULT 0",
            "profit_margin DECIMAL(10, 2) DEFAULT 0",
            "margin_type ENUM('FIXED', 'PERCENTAGE') DEFAULT 'FIXED'",
            "selling_price DECIMAL(15, 2) DEFAULT 0",
            "product_payload_json JSON NULL",
            "linked_inventory_id INT NULL",
            "linked_sale_id INT NULL",
        ):
            self.assertIn(column, sales_sql)

        self.assertIn("FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE", sales_sql)
        self.assertIn("FOREIGN KEY (linked_inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL", sales_sql)
        self.assertIn("FOREIGN KEY (linked_sale_id) REFERENCES Sales(id) ON DELETE SET NULL", sales_sql)
        self.assertIn("idx_client_commands_client_status", sales_sql)
        self.assertIn("idx_client_commands_expected_delivery", sales_sql)
        self.assertIn("ALTER TABLE ClientCommands ADD COLUMN product_payload_json", sales_sql)

    def test_schema_defines_command_payments_and_cashbox_links(self):
        payment_sql = "\n".join(PAYMENT_TABLE_QUERIES)
        financial_sql = "\n".join(FINANCIAL_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS ClientCommandPayments", payment_sql)
        for column in (
            "command_id INT NOT NULL",
            "payment_date DATETIME DEFAULT CURRENT_TIMESTAMP",
            "amount DECIMAL(15, 2) NOT NULL DEFAULT 0",
            "currency_id INT NOT NULL DEFAULT 1",
            "exchange_rate_at_time DECIMAL(15, 4) NOT NULL DEFAULT 1.0000",
            "amount_base DECIMAL(15, 2) NOT NULL DEFAULT 0",
            "payment_method VARCHAR(50) NULL",
            "source_type ENUM('CASH', 'MULTI_CURRENCY', 'VERSEMENT_LIBRE', 'TPE', 'CORRECTION', 'OTHER')",
            "source_free_versement_id INT NULL",
            "source_client_payment_id INT NULL",
            "money_transaction_id INT NULL",
        ):
            self.assertIn(column, payment_sql)

        self.assertIn("REFERENCES ClientCommands(id) ON DELETE CASCADE", payment_sql)
        self.assertIn("REFERENCES ClientVersements(id) ON DELETE SET NULL", payment_sql)
        self.assertIn("REFERENCES ClientPayments(id) ON DELETE SET NULL", payment_sql)
        self.assertIn("idx_client_command_payments_command", payment_sql)

        self.assertIn("related_client_command_id INT NULL", financial_sql)
        self.assertIn("related_client_command_payment_id INT NULL", financial_sql)
        self.assertIn("fk_money_transactions_client_command", financial_sql)
        self.assertIn("fk_money_transactions_client_command_payment", financial_sql)
        self.assertIn("fk_client_command_payments_money_transaction", financial_sql)
        self.assertIn("WHEN cc.id IS NOT NULL THEN 'CLIENT_COMMAND'", financial_sql)

    def test_backup_restore_order_keeps_client_commands_after_sales_entities(self):
        self.assertLess(TABLE_IMPORT_ORDER.index("Clients"), TABLE_IMPORT_ORDER.index("ClientCommands"))
        self.assertLess(TABLE_IMPORT_ORDER.index("Inventory"), TABLE_IMPORT_ORDER.index("ClientCommands"))
        self.assertLess(TABLE_IMPORT_ORDER.index("Sales"), TABLE_IMPORT_ORDER.index("ClientCommands"))
        self.assertLess(TABLE_IMPORT_ORDER.index("ClientCommands"), TABLE_IMPORT_ORDER.index("ClientCommandPayments"))
        self.assertLess(TABLE_IMPORT_ORDER.index("ClientCommands"), TABLE_IMPORT_ORDER.index("VersementOperations"))
        self.assertLess(TABLE_IMPORT_ORDER.index("ClientPayments"), TABLE_IMPORT_ORDER.index("ClientCommandPayments"))


class SupplierOperationLedgerSchemaTests(unittest.TestCase):
    def test_schema_defines_official_supplier_operations(self):
        partner_sql = "\n".join(PARTNER_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS OfficialSuppliers", partner_sql)
        self.assertIn("supplier_id INT NULL", partner_sql)
        self.assertIn("official_code VARCHAR(50) NULL", partner_sql)
        self.assertIn("tax_identifier VARCHAR(80) NULL", partner_sql)
        self.assertIn("uq_official_suppliers_code", partner_sql)

        self.assertIn("CREATE TABLE IF NOT EXISTS OfficialSupplierOperations", partner_sql)
        self.assertIn("official_supplier_id INT NULL", partner_sql)
        self.assertIn("MODIFY COLUMN official_supplier_id INT NULL", partner_sql)
        self.assertIn("operation_type ENUM('INCOMING', 'OUTGOING') NOT NULL", partner_sql)
        self.assertIn("weight_g DECIMAL(15, 3) NOT NULL DEFAULT 0", partner_sql)
        self.assertIn("amount_da DECIMAL(15, 2) NOT NULL DEFAULT 0", partner_sql)
        self.assertIn("unit_price_per_gram DECIMAL(15, 2)", partner_sql)
        self.assertIn("source_kind ENUM('MANUAL', 'IMPORT', 'SALE', 'ADJUSTMENT')", partner_sql)
        self.assertIn("idx_official_supplier_ops_supplier_date", partner_sql)
        self.assertIn("idx_official_supplier_ops_type_date", partner_sql)
        self.assertIn("idx_official_supplier_ops_month", partner_sql)

    def test_backup_restore_order_respects_official_supplier_dependencies(self):
        self.assertLess(TABLE_IMPORT_ORDER.index("Suppliers"), TABLE_IMPORT_ORDER.index("OfficialSuppliers"))
        self.assertLess(
            TABLE_IMPORT_ORDER.index("OfficialSuppliers"),
            TABLE_IMPORT_ORDER.index("OfficialSupplierOperations"),
        )

    def test_schema_defines_account_operation_lines_and_non_destructive_transaction_links(self):
        partner_sql = "\n".join(PARTNER_TABLE_QUERIES)
        treasury_sql = "\n".join(TREASURY_SESSION_TABLE_QUERIES)
        financial_sql = "\n".join(FINANCIAL_TABLE_QUERIES)

        self.assertIn("CREATE TABLE IF NOT EXISTS SupplierAccounts", partner_sql)
        self.assertIn("uq_supplier_accounts_supplier_code", partner_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS SupplierOperations", partner_sql)
        self.assertIn("posted_by_user_id", partner_sql)
        self.assertIn("posted_at", partner_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS SupplierOperationLines", partner_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS LegacyImportBatches", partner_sql)
        self.assertIn("uq_legacy_import_batch_checksum", partner_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS LegacyImportRows", partner_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS LegacySupplierCreditRows", partner_sql)
        self.assertIn("uq_legacy_import_row_identity", partner_sql)
        self.assertIn("segment_start_column", partner_sql)
        self.assertIn("publication_mode", partner_sql)
        self.assertIn("reconciliation_report_json", partner_sql)
        self.assertIn("published_operation_id", partner_sql)
        self.assertIn("amount_difference", partner_sql)
        self.assertIn("requires_review", partner_sql)
        self.assertIn("inventory_id INT NULL", partner_sql)
        self.assertIn("fk_supplier_operation_lines_inventory", financial_sql)
        self.assertIn("supplier_account_id INT NULL", financial_sql)
        self.assertIn("operation_id INT NULL", financial_sql)
        self.assertIn("fixing_price_per_gram", financial_sql)
        self.assertIn("supplier_operation_id INT NULL", financial_sql)
        self.assertIn("fk_money_transactions_supplier_operation", financial_sql)
        self.assertIn("received_supplier_operation_id", treasury_sql)
        self.assertIn("consumed_by_supplier_operation_id", treasury_sql)
        self.assertNotIn("DELETE FROM SupplierTransactions", financial_sql)

    def test_backup_restore_order_respects_supplier_ledger_dependencies(self):
        self.assertLess(TABLE_IMPORT_ORDER.index("Suppliers"), TABLE_IMPORT_ORDER.index("SupplierAccounts"))
        self.assertLess(TABLE_IMPORT_ORDER.index("SupplierAccounts"), TABLE_IMPORT_ORDER.index("LegacyImportBatches"))
        self.assertLess(TABLE_IMPORT_ORDER.index("LegacyImportBatches"), TABLE_IMPORT_ORDER.index("LegacyImportRows"))
        self.assertLess(TABLE_IMPORT_ORDER.index("LegacyImportRows"), TABLE_IMPORT_ORDER.index("LegacyClientCreditRows"))
        self.assertLess(TABLE_IMPORT_ORDER.index("LegacyImportRows"), TABLE_IMPORT_ORDER.index("LegacySupplierCreditRows"))
        self.assertLess(TABLE_IMPORT_ORDER.index("LegacySupplierCreditRows"), TABLE_IMPORT_ORDER.index("SupplierOperations"))
        self.assertLess(TABLE_IMPORT_ORDER.index("SupplierAccounts"), TABLE_IMPORT_ORDER.index("SupplierOperations"))
        self.assertLess(TABLE_IMPORT_ORDER.index("SupplierOperations"), TABLE_IMPORT_ORDER.index("SupplierOperationLines"))
        self.assertLess(TABLE_IMPORT_ORDER.index("SupplierOperations"), TABLE_IMPORT_ORDER.index("TreasuryMetals"))
        self.assertLess(TABLE_IMPORT_ORDER.index("SupplierOperations"), TABLE_IMPORT_ORDER.index("SupplierTransactions"))

    def test_indexes_cover_account_operation_and_legacy_opening_balance_links(self):
        index_sql = "\n".join(INDEX_QUERIES)

        self.assertIn("idx_supplier_accounts_supplier_type", index_sql)
        self.assertIn("idx_supplier_operations_account_date", index_sql)
        self.assertIn("idx_supplier_operation_lines_operation", index_sql)
        self.assertIn("idx_supplier_trans_account_date", index_sql)
        self.assertIn("idx_partner_initial_supplier_account", index_sql)

    def test_supplier_total_view_counts_posted_operations_and_legacy_rows(self):
        supplier_view_sql = VIEW_QUERIES[0]

        self.assertIn("t.operation_id IS NULL", supplier_view_sql)
        self.assertIn("so.status = 'POSTED'", supplier_view_sql)

    def test_forced_reinitialization_does_not_backfill_or_duplicate_default_accounts(self):
        first_cursor = SchemaCursor()
        second_cursor = SchemaCursor()
        initializer = SchemaInitializer(
            FakeDB(FakeConnection(first_cursor), FakeConnection(second_cursor))
        )

        initializer.initialize(force=True)
        initializer.initialize(force=True)

        for cursor in (first_cursor, second_cursor):
            statements = "\n".join(query for query, _params in cursor.executed)
            self.assertIn("CREATE TABLE IF NOT EXISTS SupplierAccounts", statements)
            self.assertNotIn("INSERT INTO SupplierAccounts", statements)


class ArchiveViewWorkflowTests(TemporaryWorkingDirectoryTestCase):
    def test_activate_and_deactivate_routes_tables_through_archive_copy(self):
        input_zip = self.make_csv_zip(
            "history.zip", {"Sales": pd.DataFrame([{"id": 12, "total_amount": 30.0}])}
        )
        activation_connection = ConnectedRaw(ScriptedCursor())
        deactivation_connection = ConnectedRaw(
            ScriptedCursor(responses=[[("ARCHIVE_VIEW_Sales",)]])
        )
        manager = ArchiveViewManager(FakeDB(activation_connection, deactivation_connection))
        flag_path = self.root / "archive.flag"

        with patch.object(archive_module, "ARCHIVE_VIEW_FLAG_FILE", str(flag_path)):
            ok, message = manager.activate_archive_view(str(input_zip))

            self.assertTrue(ok)
            self.assertIn("Activated", message)
            self.assertTrue(flag_path.exists())
            self.assertTrue(manager.is_archive_view_mode())
            self.assertEqual(manager.get_table("Sales"), "ARCHIVE_VIEW_Sales")
            self.assertEqual(
                manager.get_archive_view_tables(), {"Sales": "ARCHIVE_VIEW_Sales"}
            )

            ok, message = manager.deactivate_archive_view()

        self.assertTrue(ok)
        self.assertEqual(message, "Archive closed.")
        self.assertFalse(flag_path.exists())
        self.assertEqual(manager.get_table("Sales"), "Sales")
        executed_sql = [sql for sql, _params in activation_connection.cursor_instance.executed]
        self.assertIn("CREATE TABLE ARCHIVE_VIEW_Sales LIKE Sales", executed_sql)
        self.assertTrue(any(sql.startswith("INSERT INTO ARCHIVE_VIEW_Sales") for sql in executed_sql))
        self.assertEqual(activation_connection.commits, 1)
        self.assertEqual(deactivation_connection.commits, 1)

    def test_archive_view_rejects_second_activation_without_database_access(self):
        manager = ArchiveViewManager(FakeDB())
        manager.is_archive_mode = True

        ok, message = manager.activate_archive_view(str(self.root / "unused.zip"))

        self.assertFalse(ok)
        self.assertEqual(message, "Archive mode already active.")


class ConnectionManagerUnitTests(unittest.TestCase):
    def setUp(self):
        self.original_pool = ConnectionManager._pool
        self.original_engine = ConnectionManager._engine
        ConnectionManager._pool = None
        ConnectionManager._engine = None

    def tearDown(self):
        ConnectionManager._pool = self.original_pool
        ConnectionManager._engine = self.original_engine

    @staticmethod
    def db_config():
        return {
            "host": "server",
            "user": "gold",
            "password": "p@ss/word",
            "database": "Jewellery",
            "port": 3307,
        }

    def test_initialization_creates_shared_pool_and_encoded_engine_url_once(self):
        pool = MagicMock()
        engine = object()
        with patch.object(
            connection_module.pooling, "MySQLConnectionPool", return_value=pool
        ) as pool_factory, patch.object(
            connection_module, "create_engine", return_value=engine
        ) as engine_factory:
            first = ConnectionManager(self.db_config())
            second = ConnectionManager(self.db_config())

        self.assertIs(first.engine, engine)
        self.assertIs(second.engine, engine)
        pool_factory.assert_called_once()
        self.assertEqual(pool_factory.call_args.kwargs["database"], "Jewellery")
        engine_factory.assert_called_once()
        self.assertIn("p%40ss%2Fword", engine_factory.call_args.args[0])

    def test_connection_context_commits_and_closes_successful_work(self):
        connection = ConnectedRaw(ScriptedCursor())
        ConnectionManager._pool = SimpleNamespace(get_connection=lambda: connection)
        manager = ConnectionManager.__new__(ConnectionManager)

        with manager.get_db_connection() as acquired:
            self.assertIs(acquired, connection)

        self.assertEqual(connection.commits, 1)
        self.assertEqual(connection.rollbacks, 0)
        self.assertTrue(connection.closed)

    def test_connection_context_rolls_back_connector_errors(self):
        connection = ConnectedRaw(ScriptedCursor())
        ConnectionManager._pool = SimpleNamespace(get_connection=lambda: connection)
        manager = ConnectionManager.__new__(ConnectionManager)

        with self.assertRaises(mysql.connector.Error):
            with manager.get_db_connection():
                raise mysql.connector.Error("database unavailable")

        self.assertEqual(connection.commits, 0)
        self.assertEqual(connection.rollbacks, 1)
        self.assertTrue(connection.closed)

    def test_load_db_config_reads_environment_values_and_port(self):
        values = {
            "DB_HOST": "db-host",
            "DB_USER": "operator",
            "DB_PASSWORD": "secret",
            "DB_NAME": "shop",
            "DB_PORT": "3310",
        }
        with patch.dict(os.environ, values, clear=True), patch.object(
            connection_module, "get_external_path", return_value="isolated.env"
        ), patch.object(connection_module, "load_dotenv") as load_dotenv:
            config = load_db_config()

        load_dotenv.assert_called_once_with("isolated.env")
        self.assertEqual(
            config,
            {
                "host": "db-host",
                "user": "operator",
                "password": "secret",
                "database": "shop",
                "port": 3310,
            },
        )

    def test_ensure_database_exists_connects_without_database_name(self):
        connection = MagicMock()
        cursor = MagicMock()
        connection.__enter__.return_value = connection
        connection.cursor.return_value = cursor

        with patch.object(
            connection_module.mysql.connector, "connect", return_value=connection
        ) as connect:
            ensure_database_exists(self.db_config())

        self.assertNotIn("database", connect.call_args.kwargs)
        self.assertTrue(connect.call_args.kwargs["use_pure"])
        statement = cursor.execute.call_args.args[0]
        self.assertIn("CREATE DATABASE IF NOT EXISTS Jewellery", statement)


class ViewsAndIndexesTests(unittest.TestCase):
    def test_zakat_view_uses_remaining_stock_for_weight_and_piece_inventory(self):
        zakat_view = next(query for query in VIEW_QUERIES if "ZakatEstimationView" in query)

        self.assertIn("remaining_weight", zakat_view)
        self.assertIn("remaining_quantity", zakat_view)
        self.assertIn("Partially_Sold", zakat_view)

    def test_inventory_filter_indexes_support_real_stock_queries(self):
        statements = "\n".join(INDEX_QUERIES)

        self.assertIn("idx_inv_real_stock_weight", statements)
        self.assertIn("idx_inv_real_stock_piece", statements)
        self.assertIn("idx_inv_category_status", statements)
        self.assertIn("idx_inv_metal_status", statements)
        self.assertIn("idx_inv_location_status", statements)


class AutoBackupWorkerTests(TemporaryWorkingDirectoryTestCase):
    def make_worker(self, file_name="config.json"):
        backup = MagicMock()
        data_manager = SimpleNamespace(db=SimpleNamespace(_backup=backup))
        worker = AutoBackupWorker(data_manager, str(self.root / file_name))
        return worker, backup

    def test_missing_configuration_sleeps_then_can_stop_cleanly(self):
        worker, backup = self.make_worker()
        sleep_calls = []

        def stop_after_sleep(seconds):
            sleep_calls.append(seconds)
            worker.running = False

        worker._sleep_check = stop_after_sleep
        worker.run()

        self.assertEqual(sleep_calls, [60])
        backup.create_multi_backup.assert_not_called()

    def test_legacy_backup_path_is_converted_to_list_and_uses_interval(self):
        config_path = self.root / "auto.json"
        config_path.write_text(
            json.dumps(
                {
                    "auto_backup_enabled": True,
                    "auto_backup_interval": 1.5,
                    "auto_backup_password": "pw",
                    "backup_path": "safe-folder",
                }
            ),
            encoding="utf-8",
        )
        worker, backup = self.make_worker("auto.json")
        sleep_calls = []

        def stop_after_sleep(seconds):
            sleep_calls.append(seconds)
            worker.running = False

        worker._sleep_check = stop_after_sleep
        worker.run()

        backup.create_multi_backup.assert_called_once_with(
            ["safe-folder"], "pw", is_auto=True
        )
        self.assertEqual(sleep_calls, [90])

    def test_invalid_configuration_is_logged_and_retried_later(self):
        (self.root / "broken.json").write_text("{", encoding="utf-8")
        worker, backup = self.make_worker("broken.json")

        def stop_after_sleep(_seconds):
            worker.running = False

        worker._sleep_check = stop_after_sleep
        with self.assertLogs(level="ERROR") as captured:
            worker.run()

        backup.create_multi_backup.assert_not_called()
        self.assertTrue(any("auto-backup" in entry for entry in captured.output))

    def test_stop_waits_for_running_background_thread_with_timeout(self):
        worker, _backup = self.make_worker()

        with patch.object(worker, "isRunning", return_value=True), patch.object(
            worker, "wait"
        ) as wait:
            worker.stop()

        self.assertFalse(worker.running)
        wait.assert_called_once_with(5000)


if __name__ == "__main__":
    unittest.main()
