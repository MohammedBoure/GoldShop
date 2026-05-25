"""Opt-in integration checks against the configured MySQL database.

Run with ``GOLDSHOP_RUN_LIVE_DB_TESTS=1``. Writes are rolled back, although
MySQL can still advance AUTO_INCREMENT counters for inserted test records.
"""

import datetime
import os
import unittest
import uuid

import mysql.connector

from database.base.connection import ConnectionManager, load_db_config
from database.cash_box_manager import CashBoxManager
from database.client_manager import ClientManager
from database.currency_manager import CurrencyManager
from database.invoice_note_manager import InvoiceNoteManager
from database.inventory_manager import InventoryManager
from database.reconciliation_manager import ReconciliationManager
from database.reports_manager import ReportsManager
from database.sales_manager.sale_reader import SaleReader
from database.session_manager import SessionManager
from database.supplier_manager import SupplierManager
from database.system_log_manager import SystemLogManager
from database.treasury_manager import TreasuryManager
from database.treasury_metals_manager import TreasuryMetalsManager
from database.versement_operations import ensure_versement_operation, format_versement_operation_number


LIVE_DB_ENABLED = os.environ.get("GOLDSHOP_RUN_LIVE_DB_TESTS") == "1"


class RollbackConnection:
    """Expose a real connection while holding manager commits until rollback."""

    def __init__(self, raw_connection):
        self.raw_connection = raw_connection

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self, *args, **kwargs):
        return self.raw_connection.cursor(*args, **kwargs)

    def start_transaction(self):
        return self.raw_connection.start_transaction()

    def commit(self):
        return None

    def rollback(self):
        return self.raw_connection.rollback()

    def close(self):
        return None


class RollbackDatabase:
    """Database adapter for testing live SQL without retaining row changes."""

    def __init__(self, begin_transaction=True):
        self.raw_connection = mysql.connector.connect(**load_db_config())
        self.connection = RollbackConnection(self.raw_connection)
        if begin_transaction:
            self.raw_connection.start_transaction()

    def get_db_connection(self):
        return self.connection

    def get_raw_connection(self):
        return self.connection

    def close(self):
        try:
            self.raw_connection.rollback()
        finally:
            self.raw_connection.close()


@unittest.skipUnless(
    LIVE_DB_ENABLED,
    "Set GOLDSHOP_RUN_LIVE_DB_TESTS=1 to exercise the configured MySQL database.",
)
class LiveDatabaseReadIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = RollbackDatabase()

    def tearDown(self):
        self.db.close()

    def test_configured_connection_contains_required_business_reference_rows(self):
        currency_manager = CurrencyManager.__new__(CurrencyManager)
        currency_manager.db = self.db
        currencies = currency_manager.get_all_currencies()
        locations = TreasuryManager(self.db).get_all_locations(only_active=False)

        self.assertIn("DZD", {row["code"] for row in currencies})
        self.assertIn("OR", {row["code"] for row in currencies})
        self.assertTrue(any(row["type"] in ("SAFE", "REGISTER") for row in locations))

    def test_existing_clients_and_financial_reports_are_queryable(self):
        clients = ClientManager(self.db).get_clients_paginated(limit=5, offset=0)
        daily = ReportsManager(self.db).get_daily_summary(datetime.date.today())
        transactions = SaleReader(self.db).get_all_sales()

        self.assertIsInstance(clients, list)
        self.assertIsInstance(transactions, list)
        self.assertEqual(
            set(daily),
            {"sales_count", "sales_total", "expenses_total", "payments_received"},
        )

    def test_connection_pool_executes_a_real_read_query(self):
        manager = ConnectionManager(load_db_config())
        with manager.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM Currencies")
            count = cursor.fetchone()[0]
        self.assertGreaterEqual(count, 2)

    def test_operational_listing_queries_execute_against_live_schema(self):
        with self.assertNoLogs(level="ERROR"):
            inventory, count, weight = InventoryManager(self.db).get_inventory_paginated(5, 0)
            suppliers = SupplierManager(self.db).get_suppliers_with_current_balances()
            sessions = SessionManager(self.db).get_session_history(limit=5)
            discrepancies = ReconciliationManager(self.db).get_discrepancies(only_problems=False)
            logs = SystemLogManager(self.db).get_logs(limit=5)

        self.assertIsInstance(inventory, list)
        self.assertIsInstance(count, int)
        self.assertIsInstance(weight, float)
        for rows in (suppliers, sessions, discrepancies, logs):
            self.assertIsInstance(rows, list)


@unittest.skipUnless(
    LIVE_DB_ENABLED,
    "Set GOLDSHOP_RUN_LIVE_DB_TESTS=1 to exercise the configured MySQL database.",
)
class LiveDatabaseRollbackWriteIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = RollbackDatabase()
        self.marker = f"__CODEX_TEST_{uuid.uuid4().hex[:12]}"

    def tearDown(self):
        self.db.close()

    def _existing_reference_ids(self):
        cursor = self.db.connection.cursor(dictionary=True)
        cursor.execute("SELECT id FROM Currencies WHERE code = 'DZD' LIMIT 1")
        dzd_id = cursor.fetchone()["id"]
        cursor.execute("SELECT id FROM TreasuryLocations ORDER BY id LIMIT 1")
        location_id = cursor.fetchone()["id"]
        return dzd_id, location_id

    def test_client_create_update_initial_balance_and_delete_are_rolled_back(self):
        manager = ClientManager(self.db)
        client_id = manager.add_client(self.marker, "000", "integration", "rollback")

        self.assertIsNotNone(client_id)
        self.assertTrue(manager.update_client(client_id, f"{self.marker}_updated", "111", "integration", "updated"))
        self.assertTrue(manager.set_initial_balances(
            client_id,
            [{"id": 1, "type": "CURRENCY", "amount": 321.5}],
        ))

        stored = manager.get_client_by_id(client_id)
        balances = manager.get_client_current_balances(client_id)
        self.assertEqual(stored["name"], f"{self.marker}_updated")
        self.assertEqual(next(row["balance"] for row in balances if row["name"] == "DZD"), 321.5)
        self.assertTrue(manager.delete_client(client_id))

    def test_invoice_note_crud_is_visible_inside_transaction_only(self):
        manager = InvoiceNoteManager(self.db)
        self.assertTrue(manager.add_note(self.marker))

        cursor = self.db.connection.cursor(dictionary=True)
        cursor.execute("SELECT id FROM InvoiceNotes WHERE note_text = %s", (self.marker,))
        note_id = cursor.fetchone()["id"]

        self.assertTrue(manager.update_note(note_id, f"{self.marker}_updated"))
        self.assertIn(f"{self.marker}_updated", manager.get_all_notes())
        self.assertTrue(manager.delete_note(note_id))
        self.assertNotIn(f"{self.marker}_updated", manager.get_all_notes())

    def test_cash_movement_and_balance_use_real_relational_constraints(self):
        dzd_id, location_id = self._existing_reference_ids()
        manager = CashBoxManager(self.db)
        initial = manager.get_balance(location_id, dzd_id)

        transaction_id = manager.add_transaction(
            location_id,
            dzd_id,
            12.5,
            "TEST_INTEGRATION",
            self.marker,
        )

        self.assertIsNotNone(transaction_id)
        self.assertAlmostEqual(manager.get_balance(location_id, dzd_id), initial + 12.5)
        rows = manager.get_transactions(location_id=location_id, limit=2000)
        self.assertTrue(any(row["description"] == self.marker for row in rows))

    def test_physical_metal_lifecycle_uses_correct_manager_and_real_columns(self):
        cursor = self.db.connection.cursor(dictionary=True)
        cursor.execute("SELECT id FROM Currencies WHERE code = 'OR' LIMIT 1")
        gold_id = cursor.fetchone()["id"]
        cursor.execute("SELECT id FROM TreasuryLocations ORDER BY id LIMIT 2")
        locations = [row["id"] for row in cursor.fetchall()]
        if not locations:
            self.skipTest("A treasury location is needed for metal validation.")

        manager = TreasuryMetalsManager(self.db)
        ok, inserted_id = manager.add_metal(
            locations[0], gold_id, 3.0, 0.1, 750, False, self.marker
        )
        self.assertTrue(ok)
        metal_id = int(inserted_id)
        self.assertTrue(manager.update_assay_status(metal_id, 875, 2.9, 0.05)[0])
        if len(locations) > 1:
            self.assertTrue(manager.transfer_metal(metal_id, locations[1])[0])
        self.assertTrue(manager.consume_metal(metal_id)[0])

        cursor.execute("SELECT status FROM TreasuryMetals WHERE id = %s", (metal_id,))
        self.assertEqual(cursor.fetchone()["status"], "CONSUMED")

    def test_facture_vrs_and_cash_link_remain_separate_and_queryable(self):
        dzd_id, location_id = self._existing_reference_ids()
        cursor = self.db.connection.cursor(dictionary=True)
        cursor.execute(
            "INSERT INTO Clients (name, notes) VALUES (%s, %s)",
            (self.marker, self.marker),
        )
        client_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO Sales
                (client_id, currency_id, total_amount, final_amount, paid_amount,
                 total_weight, paid_weight, remaining_weight, payment_status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (client_id, dzd_id, 100, 100, 25, 1, 0.25, 0.75, "Partial"),
        )
        sale_id = cursor.lastrowid
        operation_id = ensure_versement_operation(
            cursor,
            client_id=client_id,
            sale_id=sale_id,
            payment_type="ACOMPTE_PRODUIT",
        )
        operation_number = format_versement_operation_number(operation_id)
        cursor.execute(
            """
            INSERT INTO ClientPayments
                (client_id, sale_id, versement_operation_id, amount, used_amount,
                 payment_type, notes, purchased_weight)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (client_id, sale_id, operation_id, 25, 25, "ACOMPTE_PRODUIT", self.marker, 0.25),
        )
        payment_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO MoneyTransactions
                (location_id, currency_id, amount, transaction_type, description,
                 related_sale_id, related_payment_id, client_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (location_id, dzd_id, 25, "VERSEMENT_CLIENT", self.marker, sale_id, payment_id, client_id),
        )

        details = SaleReader(self.db).get_sale_details(sale_id)
        documents = SaleReader(self.db).get_excel_style_transactions_paginated(
            search_text=operation_number,
            start_date="1900-01-01",
            end_date="2999-12-31",
            limit=10,
        )
        cursor.execute(
            "SELECT related_payment_id FROM MoneyTransactions WHERE description = %s",
            (self.marker,),
        )

        self.assertEqual(details["payments_history"][0]["operation_number"], operation_number)
        self.assertNotEqual(operation_number, f"{sale_id:05d}")
        by_type = {row["document_type"]: row["NO"] for row in documents}
        self.assertEqual(by_type["FACTURE"], f"{sale_id:05d}")
        self.assertEqual(by_type["VERSEMENT"], operation_number)
        self.assertEqual(cursor.fetchone()["related_payment_id"], payment_id)


@unittest.skipUnless(
    LIVE_DB_ENABLED,
    "Set GOLDSHOP_RUN_LIVE_DB_TESTS=1 to exercise the configured MySQL database.",
)
class LiveRawTransferRollbackIntegrationTests(unittest.TestCase):
    def test_raw_internal_transfer_executes_then_rolls_back(self):
        read_conn = mysql.connector.connect(**load_db_config())
        try:
            cursor = read_conn.cursor(dictionary=True)
            cursor.execute("SELECT id FROM TreasuryLocations ORDER BY id LIMIT 2")
            location_ids = [row["id"] for row in cursor.fetchall()]
            cursor.execute("SELECT id FROM Currencies WHERE code = 'DZD' LIMIT 1")
            dzd_id = cursor.fetchone()["id"]
        finally:
            read_conn.close()

        if len(location_ids) < 2:
            self.skipTest("Two treasury locations are needed for transfer validation.")

        db = RollbackDatabase(begin_transaction=False)
        marker = f"__CODEX_TRANSFER_{uuid.uuid4().hex[:12]}"
        try:
            manager = TreasuryManager(db)
            ok, _message = manager.transfer_internal(
                location_ids[0], location_ids[1], dzd_id, 1.0, 1, marker
            )
            self.assertTrue(ok)

            cursor = db.connection.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM MoneyTransactions WHERE description LIKE %s",
                (f"%{marker}%",),
            )
            self.assertEqual(cursor.fetchone()[0], 2)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
