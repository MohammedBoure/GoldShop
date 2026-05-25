"""Opt-in committed workflow checks against the configured MySQL database.

Run with ``GOLDSHOP_RUN_LIVE_DB_TESTS=1``. These tests intentionally commit
marked test records to validate real persistence, then remove those records.
MySQL AUTO_INCREMENT counters may advance during the round trips.
"""

import datetime
import os
import unittest
import uuid

import mysql.connector

from database.base.connection import load_db_config
from database.cash_box_manager import CashBoxManager
from database.category_manager import CategoryManager
from database.client_manager import ClientManager
from database.client_payment_manager import ClientPaymentManager
from database.expense_category_manager import ExpenseCategoryManager
from database.expense_manager import ExpenseManager
from database.inventory_manager import InventoryManager
from database.reconciliation_manager import ReconciliationManager
from database.repair_manager import RepairManager
from database.session_manager import SessionManager
from database.storage_location_manager import StorageLocationManager
from database.supplier_manager import SupplierManager
from database.treasury_manager import TreasuryManager
from database.treasury_metals_manager import TreasuryMetalsManager


LIVE_DB_ENABLED = os.environ.get("GOLDSHOP_RUN_LIVE_DB_TESTS") == "1"


class ClosingConnectionContext:
    def __init__(self):
        self.connection = mysql.connector.connect(**load_db_config())

    def __enter__(self):
        return self.connection

    def __exit__(self, exc_type, exc_value, traceback):
        self.connection.close()
        return False


class CommittedDatabase:
    def get_db_connection(self):
        return ClosingConnectionContext()

    def get_raw_connection(self):
        return mysql.connector.connect(**load_db_config())


@unittest.skipUnless(
    LIVE_DB_ENABLED,
    "Set GOLDSHOP_RUN_LIVE_DB_TESTS=1 to exercise committed MySQL workflows.",
)
class LiveCommittedWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db = CommittedDatabase()
        self.marker = f"__CODEX_COMMIT_{uuid.uuid4().hex[:10]}"
        self.client_ids = []
        self.supplier_ids = []
        self.inventory_ids = []
        self.category_ids = []
        self.storage_ids = []
        self.expense_category_ids = []
        self.expense_ids = []
        self.repair_ids = []
        self.location_ids = []
        self.session_ids = []
        self.metal_ids = []

    def tearDown(self):
        connection = mysql.connector.connect(**load_db_config())
        try:
            cursor = connection.cursor()
            like_marker = f"%{self.marker}%"
            cursor.execute("DELETE FROM SystemLogs WHERE details LIKE %s", (like_marker,))
            cursor.execute("DELETE FROM MoneyTransactions WHERE description LIKE %s", (like_marker,))
            self._delete_ids(cursor, "TreasuryMetals", self.metal_ids)
            self._delete_ids(cursor, "SessionReconciliations", self._dependent_ids(cursor, "SessionReconciliations", "session_id", self.session_ids))
            self._delete_ids(cursor, "RegisterSessions", self.session_ids)
            self._delete_ids(cursor, "ClientPayments", self._dependent_ids(cursor, "ClientPayments", "client_id", self.client_ids))
            self._delete_ids(cursor, "VersementOperations", self._dependent_ids(cursor, "VersementOperations", "client_id", self.client_ids))
            self._delete_ids(cursor, "Expenses", self.expense_ids)
            self._delete_ids(cursor, "Repairs", self.repair_ids)
            self._delete_ids(cursor, "Inventory", self.inventory_ids)
            if self.supplier_ids:
                self._delete_ids(
                    cursor,
                    "SupplierTransactions",
                    self._dependent_ids(cursor, "SupplierTransactions", "supplier_id", self.supplier_ids),
                )
            if self.client_ids:
                cursor.execute(
                    "DELETE FROM PartnerInitialBalances WHERE partner_type = 'CLIENT' AND partner_id IN ({})".format(
                        ",".join(["%s"] * len(self.client_ids))
                    ),
                    tuple(self.client_ids),
                )
            if self.supplier_ids:
                cursor.execute(
                    "DELETE FROM PartnerInitialBalances WHERE partner_type = 'SUPPLIER' AND partner_id IN ({})".format(
                        ",".join(["%s"] * len(self.supplier_ids))
                    ),
                    tuple(self.supplier_ids),
                )
            self._delete_ids(cursor, "Clients", self.client_ids)
            self._delete_ids(cursor, "Suppliers", self.supplier_ids)
            self._delete_ids(cursor, "TreasuryLocations", self.location_ids)
            self._delete_ids(cursor, "StorageLocations", self.storage_ids)
            self._delete_ids(cursor, "Categories", self.category_ids)
            self._delete_ids(cursor, "ExpenseCategories", self.expense_category_ids)
            connection.commit()
        finally:
            connection.close()

    @staticmethod
    def _delete_ids(cursor, table, ids):
        if not ids:
            return
        placeholders = ",".join(["%s"] * len(ids))
        cursor.execute(f"DELETE FROM {table} WHERE id IN ({placeholders})", tuple(ids))

    @staticmethod
    def _dependent_ids(cursor, table, column, ids):
        if not ids:
            return []
        placeholders = ",".join(["%s"] * len(ids))
        cursor.execute(f"SELECT id FROM {table} WHERE {column} IN ({placeholders})", tuple(ids))
        return [row[0] for row in cursor.fetchall()]

    def _read_one(self, query, params=()):
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            return cursor.fetchone()

    def _reference_id(self, table, where_clause):
        row = self._read_one(f"SELECT id FROM {table} WHERE {where_clause} LIMIT 1")
        if not row:
            self.skipTest(f"Required reference row is unavailable: {table} {where_clause}")
        return row["id"]

    def test_client_free_versement_is_committed_consumed_and_numbered(self):
        client = ClientManager(self.db)
        payments = ClientPaymentManager(self.db)
        client_id = client.add_client(self.marker, "000", "live", "committed workflow")
        self.client_ids.append(client_id)

        payment_id = payments.add_payment(client_id, 75, notes=self.marker)
        self.assertIsNotNone(payment_id)
        available = payments.get_available_deposits(client_id)
        created = next(row for row in available if row["id"] == payment_id)
        self.assertTrue(created["operation_number"].startswith("VRS-"))

        self.assertTrue(payments.consume_payment(payment_id, 25))
        updated = next(row for row in payments.get_available_deposits(client_id) if row["id"] == payment_id)
        self.assertEqual(float(updated["remaining_amount"]), 50.0)
        self.assertFalse(payments.delete_payment(payment_id))

    def test_supplier_inventory_reference_rows_commit_and_can_be_read_back(self):
        category = CategoryManager(self.db)
        storage = StorageLocationManager(self.db)
        supplier = SupplierManager(self.db)
        inventory = InventoryManager(self.db)
        metal_id = self._reference_id("MetalTypes", "metal_category = 'GOLD'")

        category_id = category.add_category(self.marker, "Integration")
        self.category_ids.append(category_id)
        storage_id = storage.add_location(self.marker)
        self.storage_ids.append(storage_id)
        supplier_id = supplier.add_supplier(self.marker, base_metal_id=metal_id, bal_gold=1.5, bal_money=200)
        self.supplier_ids.append(supplier_id)
        barcode = f"COD-{uuid.uuid4().hex[:16]}"
        item_id = inventory.add_item(
            self.marker,
            metal_type_id=metal_id,
            weight=2.0,
            category_id=category_id,
            barcode=barcode,
            metal_cost_per_gram=100,
            labor_cost_per_gram=10,
            profit_margin=20,
            location_id=storage_id,
            supplier_id=supplier_id,
        )
        self.inventory_ids.append(item_id)

        stored = inventory.get_item_by_barcode(barcode)
        balances = {row["code"]: row["balance"] for row in supplier.get_supplier_current_balances(supplier_id)}
        self.assertEqual(stored["id"], item_id)
        self.assertEqual(balances["DZD"], 200.0)
        self.assertEqual(balances["OR"], 1.5)
        self.assertTrue(inventory.update_remaining_stock(item_id, sold_weight=0.5))
        self.assertEqual(float(inventory.get_item_by_id(item_id)["remaining_weight"]), 1.5)

    def test_expense_and_repair_commit_workflows_are_reportable(self):
        expense_categories = ExpenseCategoryManager(self.db)
        expenses = ExpenseManager(self.db)
        repairs = RepairManager(self.db)
        location_id = self._reference_id("TreasuryLocations", "is_active = 1")
        currency_id = self._reference_id("Currencies", "code = 'DZD'")

        self.assertTrue(expense_categories.add_category(self.marker)[0])
        category_id = self._read_one("SELECT id FROM ExpenseCategories WHERE name = %s", (self.marker,))["id"]
        self.expense_category_ids.append(category_id)
        expense_id = expenses.add_expense(
            42,
            category_id,
            self.marker,
            "OPERATIONAL",
            "Integration",
            location_id,
            currency_id,
        )
        self.expense_ids.append(expense_id)
        today = datetime.date.today()
        rows = expenses.get_expenses_history(today, today, "OPERATIONAL", location_id, currency_id)
        self.assertTrue(any(row["id"] == expense_id for row in rows))

        repair_id = repairs.add_repair(self.marker, "Ring", task_type="Reparation", client_price=150)
        self.repair_ids.append(repair_id)
        self.assertTrue(repairs.update_repair(repair_id, self.marker, "000", "Ring", "Nettoyage", "clean", 2, 1.9, 20, 150))
        self.assertEqual(repairs.get_repair_by_id(repair_id)["task_type"], "Nettoyage")

    def test_closed_session_reconciliation_and_cash_entry_are_persisted(self):
        treasury = TreasuryManager(self.db)
        sessions = SessionManager(self.db)
        cash = CashBoxManager(self.db)
        reconciliation = ReconciliationManager(self.db)
        currency_id = self._reference_id("Currencies", "code = 'DZD'")
        user_id = self._reference_id("Users", "is_active = 1")

        self.assertTrue(treasury.create_location(self.marker, "REGISTER", "integration"))
        location_id = self._read_one("SELECT id FROM TreasuryLocations WHERE name = %s", (self.marker,))["id"]
        self.location_ids.append(location_id)
        session_id = sessions.open_session(location_id, user_id, 100, self.marker)
        self.session_ids.append(session_id)
        transaction_id = cash.add_transaction(
            location_id,
            currency_id,
            25,
            "TEST_SESSION",
            self.marker,
            session_id=session_id,
        )
        self.assertIsNotNone(transaction_id)
        self.assertEqual(sessions.get_session_expected_totals_all_currencies(session_id)[currency_id], 125.0)
        self.assertTrue(sessions.close_session_multi_currency(session_id, user_id, {currency_id: 124}, self.marker))

        details = reconciliation.get_session_details(session_id)
        self.assertEqual(float(details[0]["difference"]), -1.0)

    def test_committed_physical_metal_lifecycle_disappears_from_available_list(self):
        metals = TreasuryMetalsManager(self.db)
        gold_id = self._reference_id("Currencies", "code = 'OR'")
        source_id = self._reference_id("TreasuryLocations", "is_active = 1")

        ok, inserted_id = metals.add_metal(source_id, gold_id, 2.0, 0.1, 750, False, self.marker)
        self.assertTrue(ok)
        metal_id = int(inserted_id)
        self.metal_ids.append(metal_id)
        self.assertTrue(any(row["id"] == metal_id for row in metals.get_available_metals(source_id, gold_id)))
        self.assertTrue(metals.update_assay_status(metal_id, 875, 1.95, 0.05)[0])
        self.assertTrue(metals.consume_metal(metal_id)[0])
        self.assertFalse(any(row["id"] == metal_id for row in metals.get_available_metals(source_id, gold_id)))


if __name__ == "__main__":
    unittest.main()
