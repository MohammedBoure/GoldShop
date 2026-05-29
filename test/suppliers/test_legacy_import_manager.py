import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from database import LabDataManager
from database.legacy_supplier_import_manager import LegacySupplierImportManager
from test.support import FakeConnection, FakeDB, ScriptedCursor
from test.suppliers.test_legacy_workbook_scope import FakeSheet, FakeWorkbook


ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}
AUTHORIZED = {
    "id": 11,
    "role": "User",
    "is_active": True,
    "permissions": '["act_sup_legacy_import"]',
}


def anonymous_workbook():
    return FakeWorkbook(
        [
            FakeSheet(
                "Supplier Anonymous",
                [
                    ["Date", "Poids", "Afacon", "Montant", "Obs"],
                    ["2026-04-02", 10, 8, 90, "review"],
                    ["TOTAL", 10, "", 90, ""],
                ],
            ),
            FakeSheet("TPE", [["Date", "Poids", "Montant"], ["2026-04-02", 1, 2]]),
        ]
    )


class LegacySupplierImportManagerTests(unittest.TestCase):
    def make_workbook_path(self):
        handle = tempfile.NamedTemporaryFile(suffix=".xls", delete=False)
        handle.write(b"anonymous fixture marker only")
        handle.close()
        path = Path(handle.name)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        return path

    def test_central_manager_access_exposes_legacy_staging_service(self):
        managers = LabDataManager(FakeDB())

        self.assertIsInstance(managers.legacy_supplier_imports, LegacySupplierImportManager)

    def test_mapping_accepts_reviewed_historical_payment_and_return_types(self):
        for operation_type in (
            "CASH_PAYMENT",
            "METAL_PAYMENT",
            "METAL_FIXING_PAYMENT",
            "RETURN_TO_SUPPLIER",
        ):
            with self.subTest(operation_type=operation_type):
                selected_row = {
                    "id": 7,
                    "batch_id": 2,
                    "sheet_name": "Supplier Anonymous",
                    "section_hint": "LOCAL",
                    "sheet_classification": "SUPPLIER_CANDIDATE",
                    "row_number": 4,
                    "validation_status": "NEEDS_REVIEW",
                    "normalized_values_json": "{}",
                }
                connection = FakeConnection(
                    ScriptedCursor(responses=[AUTHORIZED, selected_row])
                )
                manager = LegacySupplierImportManager(FakeDB(connection))

                success, message = manager.update_row_mapping(
                    7,
                    11,
                    proposed_supplier_name="Supplier Anonymous",
                    proposed_account_code="LOCAL",
                    proposed_reference_metal_type_id=1,
                    proposed_reference_purity=750,
                    proposed_operation_type=operation_type,
                )

                self.assertTrue(success, message)
                self.assertEqual(connection.commits, 1)

    def test_staging_writes_raw_and_normalized_review_rows_but_no_supplier_operation(self):
        path = self.make_workbook_path()
        cursor = ScriptedCursor(responses=[ADMIN, []], lastrowid=45)
        connection = FakeConnection(cursor)
        manager = LegacySupplierImportManager(FakeDB(connection))

        success, message, batch_id = manager.stage_workbook_path(
            path, user_id=9, opener=lambda *_args, **_kwargs: anonymous_workbook()
        )

        self.assertTrue(success, message)
        self.assertEqual(batch_id, 45)
        self.assertEqual(connection.commits, 1)
        statements = "\n".join(sql for sql, _params in cursor.executed)
        self.assertIn("INSERT INTO LegacyImportBatches", statements)
        self.assertIn("INSERT INTO LegacyImportRows", statements)
        self.assertIn("INSERT INTO LegacySupplierCreditRows", statements)
        self.assertNotIn("SupplierOperations", statements)
        self.assertNotIn("SupplierTransactions", statements)
        audit = next(
            params for sql, params in cursor.executed if "INSERT INTO SystemLogs" in sql
        )
        self.assertEqual(audit[0:3], (9, "SupplierLedger", "[STAGE] SUPPLIER_IMPORT"))
        inserted_rows = [
            params for sql, params in cursor.executed if "INSERT INTO LegacyImportRows" in sql
        ]
        raw = json.loads(inserted_rows[0][7])
        normalized = json.loads(inserted_rows[0][8])
        self.assertEqual(raw["notes"], "review")
        self.assertEqual(normalized["operation_date"], "2026-04-02")
        self.assertEqual(normalized["amount_difference"], "10.00")
        self.assertEqual(inserted_rows[1][12], "IGNORED_TOTAL")
        self.assertEqual(inserted_rows[2][12], "OUT_OF_SCOPE")
        supplier_rows = [
            params for sql, params in cursor.executed if "INSERT INTO LegacySupplierCreditRows" in sql
        ]
        self.assertEqual(supplier_rows[0][0], 45)
        self.assertEqual(supplier_rows[0][1], 45)
        self.assertEqual(supplier_rows[0][4], "SUPPLIER")
        self.assertEqual(supplier_rows[-1][4], "TPE")

    def test_staging_insert_can_carry_client_credit_mapping_columns(self):
        cursor = ScriptedCursor()
        row = {
            "sheet_name": "Credit Client 2026",
            "sheet_classification": "CLIENT_CREDIT",
            "section_hint": "CLIENTS",
            "segment_start_column": 1,
            "row_number": 9,
            "raw_values": {"client": "Client Review", "reste": 1200},
            "normalized_values": {"remaining_amount": 1200},
            "proposed_operation_type": "LEGACY_CLIENT_CREDIT",
            "proposed_client_id": 17,
            "proposed_client_name": "Client Review",
            "validation_status": "READY",
            "validation_message": "Client credit mapped.",
        }

        LegacySupplierImportManager._insert_row(cursor, 45, row)

        query, params = cursor.executed[0]
        self.assertIn("proposed_client_id", query)
        self.assertIn("proposed_client_name", query)
        self.assertEqual(params[10], 17)
        self.assertEqual(params[11], "Client Review")
        self.assertEqual(params[12], "READY")

    def test_row_identity_separates_two_unmapped_horizontal_sections_on_same_row(self):
        first = {
            "sheet_name": "Supplier Review",
            "section_hint": "UNMAPPED",
            "segment_start_column": 1,
            "row_number": 3,
        }
        second = dict(first, segment_start_column=6)

        self.assertNotEqual(
            LegacySupplierImportManager._row_identity(first),
            LegacySupplierImportManager._row_identity(second),
        )

    def test_same_checksum_requires_confirmation_and_confirmation_rebuilds_same_batch(self):
        path = self.make_workbook_path()
        first = FakeConnection(ScriptedCursor(responses=[AUTHORIZED, []], lastrowid=82))
        duplicate = FakeConnection(
            ScriptedCursor(responses=[AUTHORIZED, {"id": 82, "status": "NEEDS_REVIEW"}])
        )
        rebuilt = FakeConnection(
            ScriptedCursor(responses=[AUTHORIZED, {"id": 82, "status": "NEEDS_REVIEW"}])
        )
        manager = LegacySupplierImportManager(FakeDB(first, duplicate, rebuilt))
        opener = lambda *_args, **_kwargs: anonymous_workbook()

        self.assertTrue(manager.stage_workbook_path(path, 11, opener=opener)[0])
        success, message, batch_id = manager.stage_workbook_path(path, 11, opener=opener)
        self.assertFalse(success)
        self.assertIn("already staged", message)
        self.assertEqual(batch_id, 82)
        success, _message, batch_id = manager.stage_workbook_path(
            path, 11, opener=opener, confirm_duplicate=True
        )

        self.assertTrue(success)
        self.assertEqual(batch_id, 82)
        rebuilt_sql = "\n".join(sql for sql, _params in rebuilt.cursor_instance.executed)
        self.assertIn("DELETE FROM LegacyClientCreditRows", rebuilt_sql)
        self.assertIn("DELETE FROM LegacySupplierCreditRows", rebuilt_sql)
        self.assertIn("DELETE FROM LegacyImportRows", rebuilt_sql)
        self.assertIn("UPDATE LegacyImportBatches", rebuilt_sql)
        self.assertNotIn("SupplierOperations", rebuilt_sql)

    def test_unauthorized_user_is_rejected_before_workbook_is_opened(self):
        path = self.make_workbook_path()
        cursor = ScriptedCursor(
            responses=[{"id": 4, "role": "User", "is_active": True, "permissions": "[]"}]
        )
        connection = FakeConnection(cursor)
        opener = Mock()
        manager = LegacySupplierImportManager(FakeDB(connection))

        success, message, batch_id = manager.stage_workbook_path(path, 4, opener=opener)

        self.assertFalse(success)
        self.assertIn("supplier_import_stage", message)
        self.assertIsNone(batch_id)
        opener.assert_not_called()
        self.assertEqual(connection.rollbacks, 1)

    def test_failed_staging_insert_rolls_back_without_ledger_write(self):
        path = self.make_workbook_path()

        def fail_on_rows(query, _params):
            if "INSERT INTO LegacyImportRows" in query:
                raise RuntimeError("row insert failed")
            return []

        cursor = ScriptedCursor(responses=[ADMIN, [], [], fail_on_rows])
        connection = FakeConnection(cursor)
        manager = LegacySupplierImportManager(FakeDB(connection))

        success, message, batch_id = manager.stage_workbook_path(
            path, 9, opener=lambda *_args, **_kwargs: anonymous_workbook()
        )

        self.assertFalse(success)
        self.assertIn("row insert failed", message)
        self.assertIsNone(batch_id)
        self.assertEqual(connection.rollbacks, 1)
        self.assertNotIn(
            "SupplierOperations", "\n".join(sql for sql, _params in cursor.executed)
        )

    def test_review_mapping_can_apply_to_section_without_publishing(self):
        selected_row = {
            "id": 5,
            "batch_id": 2,
            "sheet_name": "Supplier Anonymous",
            "section_hint": "LOCAL",
            "validation_status": "NEEDS_REVIEW",
        }
        cursor = ScriptedCursor(responses=[AUTHORIZED, selected_row, {"id": 18}])
        connection = FakeConnection(cursor)
        manager = LegacySupplierImportManager(FakeDB(connection))

        success, message = manager.update_row_mapping(
            5,
            11,
            supplier_id=7,
            supplier_account_id=18,
            proposed_reference_metal_type_id=1,
            proposed_reference_purity=750,
            proposed_operation_type="GOODS_RECEIPT",
            apply_to_section=True,
        )

        self.assertTrue(success, message)
        statements = "\n".join(sql for sql, _params in cursor.executed)
        self.assertIn("UPDATE LegacyImportRows", statements)
        self.assertIn("UPDATE LegacySupplierCreditRows", statements)
        self.assertIn("section_hint", statements)
        self.assertIn("JSON_EXTRACT", statements)
        self.assertIn("proposed_client_id = NULL", statements)
        self.assertNotIn("SupplierOperations", statements)
        self.assertIn("INSERT INTO SystemLogs", statements)
        self.assertEqual(connection.commits, 1)

    def test_needs_mapping_marker_must_be_explicitly_included_before_mapping(self):
        marker = {
            "id": 6,
            "batch_id": 2,
            "sheet_name": "Ballo",
            "section_hint": "UNMAPPED",
            "sheet_classification": "NEEDS_MAPPING",
            "row_number": 0,
            "validation_status": "NEEDS_REVIEW",
        }
        cursor = ScriptedCursor(responses=[AUTHORIZED, marker])
        connection = FakeConnection(cursor)
        manager = LegacySupplierImportManager(FakeDB(connection))

        success, message = manager.update_row_mapping(
            6,
            11,
            proposed_supplier_name="Supplier Review",
            proposed_account_code="LOCAL",
            proposed_reference_metal_type_id=1,
            proposed_reference_purity=750,
            proposed_operation_type="GOODS_RECEIPT",
        )

        self.assertFalse(success)
        self.assertIn("Include this sheet explicitly", message)
        self.assertNotIn(
            "UPDATE LegacyImportRows", "\n".join(sql for sql, _params in cursor.executed)
        )
        self.assertEqual(connection.rollbacks, 1)

    def test_amount_difference_remains_needs_review_until_explicitly_accepted(self):
        reviewed_row = {
            "id": 12,
            "batch_id": 2,
            "sheet_name": "Supplier Anonymous",
            "section_hint": "LOCAL",
            "sheet_classification": "SUPPLIER_CANDIDATE",
            "row_number": 3,
            "validation_status": "NEEDS_REVIEW",
            "normalized_values_json": '{"requires_review": true, "amount_difference": "10.00"}',
        }
        cursor = ScriptedCursor(responses=[AUTHORIZED, reviewed_row])
        connection = FakeConnection(cursor)
        manager = LegacySupplierImportManager(FakeDB(connection))

        success, message = manager.update_row_mapping(
            12,
            11,
            proposed_supplier_name="Supplier Review",
            proposed_account_code="LOCAL",
            proposed_reference_metal_type_id=1,
            proposed_reference_purity=750,
            proposed_operation_type="GOODS_RECEIPT",
        )

        self.assertTrue(success)
        self.assertIn("still needs review", message)
        update_params = next(
            params for sql, params in cursor.executed if "UPDATE LegacyImportRows" in sql
        )
        self.assertEqual(update_params[7], "NEEDS_REVIEW")


if __name__ == "__main__":
    unittest.main()
