"""Opt-in end-to-end check for the anonymous supplier workbook replacement flow.

This test commits invented records and removes them afterward. It is deliberately
gated more tightly than the general live tests: the configured database name must
also contain ``test``.
"""

import os
import tempfile
import unittest
import uuid
from decimal import Decimal
from pathlib import Path

import mysql.connector

from database.base.connection import load_db_config
from database.legacy_supplier_import_manager import LegacySupplierImportManager
from database.legacy_supplier_publish_manager import LegacySupplierPublishManager
from database.supplier_operation_manager import SupplierOperationManager
from database.supplier_statement_manager import SupplierStatementManager
from test.suppliers.anonymous_legacy_fixture import (
    STANDARD_ROW_TYPES,
    anonymous_cutover_workbook,
)


LIVE_CUTOVER_ENABLED = (
    os.environ.get("GOLDSHOP_RUN_LIVE_DB_TESTS") == "1"
    and os.environ.get("GOLDSHOP_RUN_SUPPLIER_CUTOVER_E2E") == "1"
)


class ClosingConnection:
    def __init__(self):
        self.connection = mysql.connector.connect(**load_db_config())

    def __enter__(self):
        return self.connection

    def __exit__(self, exc_type, exc_value, traceback):
        self.connection.close()
        return False


class LiveCutoverDatabase:
    def get_db_connection(self):
        return ClosingConnection()

    def get_raw_connection(self):
        return mysql.connector.connect(**load_db_config())


@unittest.skipUnless(
    LIVE_CUTOVER_ENABLED,
    "Set both GOLDSHOP_RUN_LIVE_DB_TESTS=1 and GOLDSHOP_RUN_SUPPLIER_CUTOVER_E2E=1.",
)
class LiveSupplierReplacementWorkflowTests(unittest.TestCase):
    def setUp(self):
        configured_database = str(load_db_config().get("database") or "")
        if "test" not in configured_database.casefold():
            self.skipTest("Supplier cutover E2E is restricted to a database whose name contains 'test'.")
        self.db = LiveCutoverDatabase()
        self.marker = f"__SUPPLIER_CUTOVER_{uuid.uuid4().hex[:12]}"
        self.batch_ids = []
        self.supplier_ids = []
        self.account_ids = []
        self.operation_ids = []

    def tearDown(self):
        if not hasattr(self, "db"):
            return
        connection = mysql.connector.connect(**load_db_config())
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                "SELECT id FROM Suppliers WHERE name LIKE %s",
                (f"{self.marker}%",),
            )
            self.supplier_ids.extend(
                row["id"] for row in cursor.fetchall() if row["id"] not in self.supplier_ids
            )
            if self.supplier_ids:
                placeholders = ", ".join(["%s"] * len(self.supplier_ids))
                cursor.execute(
                    f"SELECT id FROM SupplierAccounts WHERE supplier_id IN ({placeholders})",
                    tuple(self.supplier_ids),
                )
                self.account_ids.extend(
                    row["id"] for row in cursor.fetchall() if row["id"] not in self.account_ids
                )
                cursor.execute(
                    f"SELECT id FROM SupplierOperations WHERE supplier_id IN ({placeholders})",
                    tuple(self.supplier_ids),
                )
                self.operation_ids.extend(
                    row["id"] for row in cursor.fetchall() if row["id"] not in self.operation_ids
                )
            self._delete_ids(cursor, "SupplierTransactions", "operation_id", self.operation_ids)
            self._delete_ids(cursor, "SupplierOperationLines", "operation_id", self.operation_ids)
            self._delete_ids(cursor, "SupplierOperations", "id", self.operation_ids)
            self._delete_ids(cursor, "LegacyImportRows", "batch_id", self.batch_ids)
            self._delete_ids(cursor, "LegacyImportBatches", "id", self.batch_ids)
            self._delete_ids(cursor, "SupplierAccounts", "id", self.account_ids)
            self._delete_ids(cursor, "Suppliers", "id", self.supplier_ids)
            for batch_id in self.batch_ids:
                cursor.execute(
                    "DELETE FROM SystemLogs WHERE module = 'SupplierLedger' AND details LIKE %s",
                    (f'%\"batch_id\": {batch_id}%',),
                )
            for supplier_id in self.supplier_ids:
                cursor.execute(
                    "DELETE FROM SystemLogs WHERE module = 'SupplierLedger' AND details LIKE %s",
                    (f'%\"supplier_id\": {supplier_id}%',),
                )
            connection.commit()
        finally:
            connection.close()

    @staticmethod
    def _delete_ids(cursor, table, column, identifiers):
        if not identifiers:
            return
        placeholders = ", ".join(["%s"] * len(identifiers))
        cursor.execute(
            f"DELETE FROM {table} WHERE {column} IN ({placeholders})",
            tuple(identifiers),
        )

    def _read_one(self, query, params=()):
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            return cursor.fetchone()

    def _read_all(self, query, params=()):
        with self.db.get_db_connection() as connection:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            return list(cursor.fetchall())

    def _reference_id(self, table, where_clause):
        row = self._read_one(f"SELECT id FROM {table} WHERE {where_clause} LIMIT 1")
        if not row:
            self.skipTest(f"Required reference row is unavailable: {table} {where_clause}")
        return row["id"]

    def test_analyze_stage_map_publish_reconcile_statement_export_and_reverse(self):
        stage = LegacySupplierImportManager(self.db)
        publisher = LegacySupplierPublishManager(self.db)
        statements = SupplierStatementManager(self.db)
        operations = SupplierOperationManager(self.db)
        user_id = self._reference_id("Users", "role = 'Admin' AND is_active = 1")
        metal_id = self._reference_id("MetalTypes", "metal_category = 'GOLD'")

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / f"{self.marker}.xls"
            source.write_bytes(b"anonymous workbook fixture marker")

            success, message, batch_id = stage.stage_workbook_path(
                source,
                user_id,
                opener=lambda *_args, **_kwargs: anonymous_cutover_workbook(),
            )
            self.assertTrue(success, message)
            self.batch_ids.append(batch_id)

            batch, rows = stage.get_batch_preview(batch_id, user_id)
            self.assertEqual(batch["status"], "NEEDS_REVIEW")
            self.assertTrue(any(row["validation_status"] == "OUT_OF_SCOPE" for row in rows))
            self.assertTrue(any(row["validation_status"] == "IGNORED_TOTAL" for row in rows))

            for row in rows:
                if row["validation_status"] in {"OUT_OF_SCOPE", "IGNORED_TOTAL"}:
                    continue
                standard = row["sheet_name"] == "Supplier Standard"
                operation_type = (
                    STANDARD_ROW_TYPES[row["row_number"]] if standard else "GOODS_RECEIPT"
                )
                account_code = row["section_hint"] if row["section_hint"] in {"LOCAL", "IMPORT"} else "LOCAL"
                supplier_name = (
                    f"{self.marker}_STANDARD" if standard else f"{self.marker}_SPLIT"
                )
                success, message = stage.update_row_mapping(
                    row["id"],
                    user_id,
                    proposed_supplier_name=supplier_name,
                    proposed_account_code=account_code,
                    proposed_reference_metal_type_id=metal_id,
                    proposed_reference_purity=750,
                    proposed_operation_type=operation_type,
                    validation_message="Anonymous E2E review.",
                    accept_calculation_warning=True,
                )
                self.assertTrue(success, message)

            success, message, report = publisher.get_reconciliation_report(
                batch_id, user_id, "HISTORICAL_ROWS"
            )
            self.assertTrue(success, message)
            self.assertEqual(report["accepted_row_count"], 7)
            self.assertEqual(report["out_of_scope_row_count"], 1)
            self.assertEqual(report["summary"]["weight_balance_delta"], Decimal("14.533"))
            self.assertEqual(report["summary"]["money_balance_delta"], Decimal("175.00"))

            success, message, report = publisher.publish_batch(
                batch_id, user_id, "HISTORICAL_ROWS"
            )
            self.assertTrue(success, message)
            standard_supplier = self._read_one(
                "SELECT id FROM Suppliers WHERE name = %s",
                (f"{self.marker}_STANDARD",),
            )
            self.supplier_ids.append(standard_supplier["id"])

            statement = statements.get_supplier_statement(
                standard_supplier["id"], "2026-01-01", "2026-01-31", user_id=user_id
            )
            self.assertEqual(statement["closing_balance"]["gold_weight"], Decimal("7.533"))
            self.assertEqual(statement["closing_balance"]["money_dzd"], Decimal("140.00"))
            self.assertTrue(
                any(
                    line.get("line_type") == "ASSAY_ADJUSTMENT"
                    for document in statement["documents"]
                    for line in document["lines"]
                )
            )
            fixing = next(
                row for row in statement["rows"]
                if row["operation_type"] == "METAL_FIXING_PAYMENT"
            )
            self.assertEqual(fixing["fixing_price_per_gram"], Decimal("150.00"))
            self.assertEqual(fixing["labor_price_per_gram"], Decimal("0.00"))

            report_path = Path(directory) / "reconciliation.xlsx"
            statement_path = Path(directory) / "statement.xlsx"
            statements.export_reconciliation_xlsx(report, report_path, user_id=user_id)
            statements.export_statement_xlsx(statement, statement_path, user_id=user_id)
            self.assertTrue(report_path.exists())
            self.assertTrue(statement_path.exists())

            receipt = next(
                row for row in statement["documents"]
                if row["operation_type"] == "GOODS_RECEIPT"
            )
            success, message, reversal_id = operations.post_reversal(
                receipt["operation_id"], user_id, "Anonymous cutover correction"
            )
            self.assertTrue(success, message)
            self.operation_ids.append(reversal_id)
            corrected = statements.get_supplier_statement(
                standard_supplier["id"], "2026-01-01", "2026-12-31", user_id=user_id
            )
            self.assertEqual(corrected["closing_balance"]["gold_weight"], Decimal("-12.467"))
            self.assertEqual(corrected["closing_balance"]["money_dzd"], Decimal("-20.00"))
            self.assertTrue(any(row["operation_type"] == "REVERSAL" for row in corrected["documents"]))

            success, message, _report = publisher.publish_batch(
                batch_id, user_id, "HISTORICAL_ROWS"
            )
            self.assertFalse(success)
            self.assertIn("already published", message)
