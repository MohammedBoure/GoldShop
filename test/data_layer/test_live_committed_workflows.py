"""Opt-in committed workflow checks against the configured MySQL database.

Run with ``GOLDSHOP_RUN_LIVE_DB_TESTS=1``. These tests intentionally commit
marked test records to validate real persistence, then remove those records.
MySQL AUTO_INCREMENT counters may advance during the round trips.
"""

import datetime
import json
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
from database.legacy_supplier_publish_manager import LegacySupplierPublishManager
from database.reconciliation_manager import ReconciliationManager
from database.repair_manager import RepairManager
from database.session_manager import SessionManager
from database.storage_location_manager import StorageLocationManager
from database.supplier_manager import SupplierManager
from database.system_logger import active_user_id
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


class SqlFailureCursor:
    def __init__(self, cursor, rejected_fragment):
        self.cursor = cursor
        self.rejected_fragment = rejected_fragment

    def execute(self, query, params=None):
        normalized_query = " ".join(query.split())
        if self.rejected_fragment in normalized_query:
            raise RuntimeError(f"forced failure for {self.rejected_fragment}")
        return self.cursor.execute(query, params)

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class SqlFailureConnection:
    def __init__(self, connection, rejected_fragment):
        self.connection = connection
        self.rejected_fragment = rejected_fragment

    def cursor(self, *args, **kwargs):
        return SqlFailureCursor(
            self.connection.cursor(*args, **kwargs),
            self.rejected_fragment,
        )

    def __getattr__(self, name):
        return getattr(self.connection, name)


class FailingCommittedDatabase(CommittedDatabase):
    def __init__(self, rejected_fragment):
        self.rejected_fragment = rejected_fragment

    def get_raw_connection(self):
        return SqlFailureConnection(
            mysql.connector.connect(**load_db_config()),
            self.rejected_fragment,
        )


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
        self.supplier_account_ids = []
        self.supplier_operation_ids = []
        self.legacy_batch_ids = []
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
            cursor.execute("SELECT id FROM Suppliers WHERE name LIKE %s", (like_marker,))
            for (supplier_id,) in cursor.fetchall():
                if supplier_id not in self.supplier_ids:
                    self.supplier_ids.append(supplier_id)
            for operation_id in self._dependent_ids(
                cursor, "SupplierOperations", "legacy_batch_id", self.legacy_batch_ids
            ):
                if operation_id not in self.supplier_operation_ids:
                    self.supplier_operation_ids.append(operation_id)
            for account_id in self._dependent_ids(
                cursor, "SupplierAccounts", "supplier_id", self.supplier_ids
            ):
                if account_id not in self.supplier_account_ids:
                    self.supplier_account_ids.append(account_id)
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
            self._delete_ids(cursor, "SupplierOperationLines", self._dependent_ids(cursor, "SupplierOperationLines", "operation_id", self.supplier_operation_ids))
            self._delete_ids(cursor, "SupplierOperations", self.supplier_operation_ids)
            self._delete_ids(cursor, "LegacyImportRows", self._dependent_ids(cursor, "LegacyImportRows", "batch_id", self.legacy_batch_ids))
            self._delete_ids(cursor, "LegacyImportBatches", self.legacy_batch_ids)
            self._delete_ids(cursor, "SupplierAccounts", self.supplier_account_ids)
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

    def test_reconciled_legacy_supplier_batch_publishes_operational_ledger(self):
        publisher = LegacySupplierPublishManager(self.db)
        metal_id = self._reference_id("MetalTypes", "metal_category = 'GOLD'")
        user_id = self._reference_id("Users", "role = 'Admin' AND is_active = 1")
        supplier_name = f"{self.marker}_LEGACY_SUPPLIER"
        checksum = uuid.uuid4().hex + uuid.uuid4().hex
        normalized = json.dumps({
            "operation_date": "2026-01-02",
            "raw_weight": "2.000",
            "labor_price_per_gram": "8.00",
            "money_amount": "16.00",
        })
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO LegacyImportBatches
                (source_file_name, source_checksum, analyzed_by_user_id, status, total_rows)
                VALUES (%s, %s, %s, 'STAGED', 1)
                """,
                (f"{self.marker}.xls", checksum, user_id),
            )
            batch_id = cursor.lastrowid
            self.legacy_batch_ids.append(batch_id)
            cursor.execute(
                """
                INSERT INTO LegacyImportRows
                (
                    batch_id, sheet_name, sheet_classification, section_hint,
                    row_number, row_identity, normalized_values_json,
                    proposed_operation_type, proposed_supplier_name,
                    proposed_account_code, proposed_reference_metal_type_id,
                    proposed_reference_purity, validation_status
                )
                VALUES (%s, %s, 'SUPPLIER_CANDIDATE', 'LOCAL', 2, %s, %s,
                        'GOODS_RECEIPT', %s, 'LOCAL', %s, 750, 'READY')
                """,
                (batch_id, self.marker, uuid.uuid4().hex, normalized, supplier_name, metal_id),
            )
            connection.commit()

        success, message, report = publisher.publish_batch(batch_id, user_id, "HISTORICAL_ROWS")

        self.assertTrue(success, message)
        self.assertEqual(report["accepted_row_count"], 1)
        supplier = self._read_one("SELECT id FROM Suppliers WHERE name = %s", (supplier_name,))
        self.assertIsNotNone(supplier)
        self.supplier_ids.append(supplier["id"])
        account = self._read_one(
            "SELECT id FROM SupplierAccounts WHERE supplier_id = %s AND code = 'LOCAL'",
            (supplier["id"],),
        )
        self.supplier_account_ids.append(account["id"])
        operation = self._read_one(
            "SELECT id FROM SupplierOperations WHERE legacy_batch_id = %s",
            (batch_id,),
        )
        self.supplier_operation_ids.append(operation["id"])
        transaction_count = self._read_one(
            "SELECT COUNT(*) AS count FROM SupplierTransactions WHERE operation_id = %s",
            (operation["id"],),
        )
        stored_batch = self._read_one(
            "SELECT status, publication_mode FROM LegacyImportBatches WHERE id = %s",
            (batch_id,),
        )
        self.assertEqual(transaction_count["count"], 2)
        self.assertEqual(stored_batch["status"], "PUBLISHED")
        self.assertEqual(stored_batch["publication_mode"], "HISTORICAL_ROWS")

    def test_artisan_cash_payment_is_committed_as_negative_treasury_movement(self):
        suppliers = SupplierManager(self.db)
        cash = CashBoxManager(self.db)
        location_id = self._reference_id("TreasuryLocations", "is_active = 1")
        currency_id = self._reference_id("Currencies", "code = 'DZD'")
        user_id = self._reference_id("Users", "is_active = 1")
        artisan_id = suppliers.add_supplier(self.marker, "000", "live artisan", 1)
        self.supplier_ids.append(artisan_id)
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE Suppliers SET supplier_type='ARTISAN', specialization=%s WHERE id=%s",
                (self.marker, artisan_id),
            )
            connection.commit()

        balance_before = cash.get_balance(location_id, currency_id)
        success, _message = suppliers.process_multi_mode_settlement(
            artisan_id,
            {
                "items": [{
                    "mode": "MONEY",
                    "source_id": currency_id,
                    "source_name": "DZD",
                    "value": 12.5,
                    "paid_value": 12.5,
                    "note": self.marker,
                }],
                "coffre_id": location_id,
                "apply_to_coffre": True,
                "is_purchase": False,
            },
            user_id=user_id,
            artisan_compatibility=True,
        )

        self.assertTrue(success)
        self.assertAlmostEqual(cash.get_balance(location_id, currency_id), balance_before - 12.5)
        history = suppliers.get_supplier_history(artisan_id)
        payment = next(row for row in history if row["description"] == self.marker)
        self.assertEqual(payment["money_delta"], -12.5)
        cash_row = self._read_one(
            """
                SELECT amount, transaction_type
                FROM MoneyTransactions
                WHERE description LIKE %s AND transaction_type = 'SUPPLIER_PAYMENT'
            """,
            (f"%{self.marker}%",),
        )
        self.assertEqual(float(cash_row["amount"]), -12.5)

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


@unittest.skipUnless(
    LIVE_DB_ENABLED,
    "Set GOLDSHOP_RUN_LIVE_DB_TESTS=1 to exercise legacy payment regularization.",
)
class LiveLegacyPaymentRegularizationTests(unittest.TestCase):
    def setUp(self):
        self.db = CommittedDatabase()
        self.marker = f"__CODEX_LEGACY_{uuid.uuid4().hex[:10]}"
        self.client_ids = []
        self.sale_ids = []
        self.payment_ids = []
        self.location_ids = []
        self.user_ids = []
        self.currency_id = self._reference_id("Currencies", "code = 'DZD'")

    def tearDown(self):
        connection = mysql.connector.connect(**load_db_config())
        try:
            cursor = connection.cursor()
            like_marker = f"%{self.marker}%"
            cursor.execute("DELETE FROM SystemLogs WHERE details LIKE %s", (like_marker,))
            cursor.execute("DELETE FROM MoneyTransactions WHERE description LIKE %s", (like_marker,))
            self._delete_ids(cursor, "ClientPayments", self.payment_ids)
            self._delete_ids(cursor, "Sales", self.sale_ids)
            self._delete_ids(cursor, "Clients", self.client_ids)
            self._delete_ids(cursor, "TreasuryLocations", self.location_ids)
            self._delete_ids(cursor, "Users", self.user_ids)
            connection.commit()
        finally:
            connection.close()

    @staticmethod
    def _delete_ids(cursor, table, identifiers):
        if not identifiers:
            return
        placeholders = ",".join(["%s"] * len(identifiers))
        cursor.execute(f"DELETE FROM {table} WHERE id IN ({placeholders})", tuple(identifiers))

    def _read_one(self, query, params=()):
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            return cursor.fetchone()

    def _read_all(self, query, params=()):
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            return cursor.fetchall()

    def _reference_id(self, table, where_clause):
        row = self._read_one(f"SELECT id FROM {table} WHERE {where_clause} LIMIT 1")
        if not row:
            self.skipTest(f"Required reference row is unavailable: {table} {where_clause}")
        return row["id"]

    def _insert(self, query, params):
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(query, params)
            inserted_id = cursor.lastrowid
            connection.commit()
            return inserted_id

    def _create_operator(self, role="Admin", permissions="[]"):
        suffix = len(self.user_ids)
        operator_id = self._insert(
            """
                INSERT INTO Users (username, password_hash, full_name, role, is_active, permissions)
                VALUES (%s, %s, %s, %s, 1, %s)
            """,
            (
                f"{self.marker}_{suffix}",
                self.marker,
                self.marker,
                role,
                permissions,
            ),
        )
        self.user_ids.append(operator_id)
        return operator_id

    def _create_location(self, is_active=True):
        location_id = self._insert(
            """
                INSERT INTO TreasuryLocations (name, type, description, is_active)
                VALUES (%s, 'REGISTER', %s, %s)
            """,
            (self.marker, self.marker, int(is_active)),
        )
        self.location_ids.append(location_id)
        return location_id

    def _create_legacy_sale(self, payment_values):
        client_id = self._insert(
            "INSERT INTO Clients (name, notes) VALUES (%s, %s)",
            (self.marker, self.marker),
        )
        self.client_ids.append(client_id)
        paid_amount = sum(amount for amount, _weight in payment_values)
        paid_weight = sum(weight for _amount, weight in payment_values)
        sale_id = self._insert(
            """
                INSERT INTO Sales
                (client_id, currency_id, total_weight, total_amount, final_amount,
                 paid_amount, paid_weight, remaining_weight, payment_status)
                VALUES (%s, %s, 10, 100, 100, %s, %s, %s, 'Partial')
            """,
            (client_id, self.currency_id, paid_amount, paid_weight, 10 - paid_weight),
        )
        self.sale_ids.append(sale_id)
        payment_ids = []
        for position, (amount, purchased_weight) in enumerate(payment_values):
            payment_id = self._insert(
                """
                    INSERT INTO ClientPayments
                    (client_id, sale_id, amount, used_amount, payment_type,
                     purchased_weight, notes, currency_id)
                    VALUES (%s, %s, %s, %s, 'ACOMPTE_PRODUIT', %s, %s, %s)
                """,
                (
                    client_id,
                    sale_id,
                    amount,
                    amount,
                    purchased_weight,
                    f"{self.marker}_legacy_payment_{position}",
                    self.currency_id,
                ),
            )
            self.payment_ids.append(payment_id)
            payment_ids.append(payment_id)
        return sale_id, payment_ids

    def _refund_request(self, location_id):
        return {
            "location_id": location_id,
            "reason": f"{self.marker} archived receipt checked",
        }

    def _delete_as(self, operator_id, payment_id, manual_refund=None, db=None):
        token = active_user_id.set(operator_id)
        try:
            return ClientPaymentManager(db or self.db).delete_payment(payment_id, manual_refund=manual_refund)
        finally:
            active_user_id.reset(token)

    def test_unlinked_legacy_sale_payment_is_refused_without_any_mutation(self):
        sale_id, (payment_id,) = self._create_legacy_sale([(30, 3)])
        before = self._read_one(
            "SELECT paid_amount, paid_weight, payment_status FROM Sales WHERE id = %s",
            (sale_id,),
        )

        self.assertFalse(ClientPaymentManager(self.db).delete_payment(payment_id))

        after = self._read_one(
            "SELECT paid_amount, paid_weight, payment_status FROM Sales WHERE id = %s",
            (sale_id,),
        )
        self.assertEqual(after, before)
        self.assertIsNotNone(self._read_one("SELECT id FROM ClientPayments WHERE id = %s", (payment_id,)))
        self.assertEqual(
            self._read_all("SELECT id FROM MoneyTransactions WHERE related_sale_id = %s", (sale_id,)),
            [],
        )

    def test_admin_regularization_persists_refund_audit_and_recalculates_sale(self):
        admin_id = self._create_operator()
        location_id = self._create_location()
        sale_id, (payment_id,) = self._create_legacy_sale([(30, 3)])

        self.assertTrue(
            self._delete_as(admin_id, payment_id, self._refund_request(location_id))
        )

        self.assertIsNone(self._read_one("SELECT id FROM ClientPayments WHERE id = %s", (payment_id,)))
        sale = self._read_one(
            "SELECT paid_amount, paid_weight, remaining_weight, payment_status FROM Sales WHERE id = %s",
            (sale_id,),
        )
        self.assertEqual(float(sale["paid_amount"]), 0.0)
        self.assertEqual(float(sale["paid_weight"]), 0.0)
        self.assertEqual(float(sale["remaining_weight"]), 10.0)
        self.assertEqual(sale["payment_status"], "Unpaid")

        refund = self._read_one(
            """
                SELECT amount, transaction_type, description, related_payment_id,
                       related_sale_id, location_id, user_id
                FROM MoneyTransactions
                WHERE description LIKE %s
            """,
            (f"%{self.marker}%",),
        )
        self.assertEqual(float(refund["amount"]), -30.0)
        self.assertEqual(refund["transaction_type"], "REFUND")
        self.assertIsNone(refund["related_payment_id"])
        self.assertEqual(refund["related_sale_id"], sale_id)
        self.assertEqual(refund["location_id"], location_id)
        self.assertEqual(refund["user_id"], admin_id)
        self.assertIn(str(payment_id), refund["description"])

        audit = self._read_one(
            """
                SELECT user_id, details
                FROM SystemLogs
                WHERE action = 'LEGACY_PAYMENT_REFUND' AND details LIKE %s
            """,
            (f"%{self.marker}%",),
        )
        details = json.loads(audit["details"])
        self.assertEqual(audit["user_id"], admin_id)
        self.assertEqual(details["payment_id"], payment_id)
        self.assertEqual(details["sale_id"], sale_id)
        self.assertEqual(details["operator_id"], admin_id)
        self.assertEqual(details["reason"], self._refund_request(location_id)["reason"])

    def test_unprivileged_operator_cannot_regularize_unlinked_sale_payment(self):
        sales_user_id = self._create_operator(role="Sales")
        location_id = self._create_location()
        sale_id, (payment_id,) = self._create_legacy_sale([(30, 3)])

        self.assertFalse(
            self._delete_as(sales_user_id, payment_id, self._refund_request(location_id))
        )

        sale = self._read_one(
            "SELECT paid_amount, payment_status FROM Sales WHERE id = %s",
            (sale_id,),
        )
        self.assertEqual(float(sale["paid_amount"]), 30.0)
        self.assertEqual(sale["payment_status"], "Partial")
        self.assertIsNotNone(self._read_one("SELECT id FROM ClientPayments WHERE id = %s", (payment_id,)))
        self.assertEqual(
            self._read_all("SELECT id FROM MoneyTransactions WHERE description LIKE %s", (f"%{self.marker}%",)),
            [],
        )

    def test_inactive_location_cannot_be_used_for_legacy_regularization(self):
        admin_id = self._create_operator()
        inactive_location_id = self._create_location(is_active=False)
        sale_id, (payment_id,) = self._create_legacy_sale([(30, 3)])

        self.assertFalse(
            self._delete_as(admin_id, payment_id, self._refund_request(inactive_location_id))
        )

        sale = self._read_one(
            "SELECT paid_amount, payment_status FROM Sales WHERE id = %s",
            (sale_id,),
        )
        self.assertEqual(float(sale["paid_amount"]), 30.0)
        self.assertEqual(sale["payment_status"], "Partial")
        self.assertIsNotNone(self._read_one("SELECT id FROM ClientPayments WHERE id = %s", (payment_id,)))
        self.assertEqual(
            self._read_all("SELECT id FROM MoneyTransactions WHERE description LIKE %s", (f"%{self.marker}%",)),
            [],
        )

    def test_regularization_rolls_back_if_cash_or_audit_insert_fails(self):
        for rejected_fragment in ("INSERT INTO MoneyTransactions", "INSERT INTO SystemLogs"):
            with self.subTest(rejected_fragment=rejected_fragment):
                admin_id = self._create_operator()
                location_id = self._create_location()
                sale_id, (payment_id,) = self._create_legacy_sale([(30, 3)])
                failing_db = FailingCommittedDatabase(rejected_fragment)

                self.assertFalse(
                    self._delete_as(
                        admin_id,
                        payment_id,
                        self._refund_request(location_id),
                        db=failing_db,
                    )
                )

                sale = self._read_one(
                    "SELECT paid_amount, paid_weight, payment_status FROM Sales WHERE id = %s",
                    (sale_id,),
                )
                self.assertEqual(float(sale["paid_amount"]), 30.0)
                self.assertEqual(float(sale["paid_weight"]), 3.0)
                self.assertEqual(sale["payment_status"], "Partial")
                self.assertIsNotNone(
                    self._read_one("SELECT id FROM ClientPayments WHERE id = %s", (payment_id,))
                )
                self.assertEqual(
                    self._read_all("SELECT id FROM MoneyTransactions WHERE related_sale_id = %s", (sale_id,)),
                    [],
                )
                self.assertEqual(
                    self._read_all(
                        "SELECT id FROM SystemLogs WHERE action = 'LEGACY_PAYMENT_REFUND' AND details LIKE %s",
                        (f"%{self.marker}%",),
                    ),
                    [],
                )

    def test_regularizing_one_of_multiple_payments_leaves_other_balance_intact(self):
        admin_id = self._create_operator()
        location_id = self._create_location()
        sale_id, payment_ids = self._create_legacy_sale([(30, 3), (20, 2)])
        deleted_id, remaining_id = payment_ids

        self.assertTrue(
            self._delete_as(admin_id, deleted_id, self._refund_request(location_id))
        )

        remaining = self._read_one(
            "SELECT id, amount FROM ClientPayments WHERE id = %s",
            (remaining_id,),
        )
        self.assertEqual(remaining["id"], remaining_id)
        self.assertEqual(float(remaining["amount"]), 20.0)
        self.assertIsNone(self._read_one("SELECT id FROM ClientPayments WHERE id = %s", (deleted_id,)))
        sale = self._read_one(
            "SELECT paid_amount, paid_weight, remaining_weight, payment_status FROM Sales WHERE id = %s",
            (sale_id,),
        )
        self.assertEqual(float(sale["paid_amount"]), 20.0)
        self.assertEqual(float(sale["paid_weight"]), 2.0)
        self.assertEqual(float(sale["remaining_weight"]), 8.0)
        self.assertEqual(sale["payment_status"], "Partial")
        refunds = self._read_all(
            "SELECT amount FROM MoneyTransactions WHERE description LIKE %s",
            (f"%{self.marker}%",),
        )
        self.assertEqual([float(row["amount"]) for row in refunds], [-30.0])


if __name__ == "__main__":
    unittest.main()
