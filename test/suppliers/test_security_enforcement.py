import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from database.supplier_operation_manager import SupplierOperationManager
from database.supplier_statement_manager import SupplierStatementManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


ACCOUNT = {
    "id": 10,
    "supplier_id": 2,
    "code": "LOCAL",
    "name": "Locale",
    "account_type": "LOCAL",
    "reference_metal_type_id": 1,
    "reference_purity": Decimal("750"),
    "is_active": True,
}
PAYMENT_USER = {
    "id": 8,
    "role": "Sales",
    "is_active": True,
    "permissions": '["supplier_payment_post"]',
}
CREATE_USER = {
    "id": 7,
    "role": "Sales",
    "is_active": True,
    "permissions": '["supplier_operation_create"]',
}
REVERSE_USER = {
    "id": 6,
    "role": "Manager",
    "is_active": True,
    "permissions": '["supplier_operation_reverse"]',
}
NO_PERMISSIONS = {"id": 4, "role": "Sales", "is_active": True, "permissions": "[]"}
ARTISAN_USER = {
    "id": 5,
    "role": "Artisan",
    "is_active": True,
    "permissions": '["act_artisan_pay"]',
}


class SupplierServicePermissionTests(unittest.TestCase):
    def test_operation_creation_is_rejected_without_its_permission(self):
        cursor = ScriptedCursor(responses=[NO_PERMISSIONS])
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_goods_receipt(
            2, 10, [{"raw_weight": 1, "input_purity": 750}], user_id=4
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("supplier_operation_create", message)
        self.assertNotIn("SupplierOperations", "\n".join(query for query, _params in cursor.executed))
        self.assertEqual(conn.rollbacks, 1)

    def test_payment_is_authorized_and_audited_with_the_actual_user(self):
        cursor = ScriptedCursor(
            responses=[PAYMENT_USER, ACCOUNT, [], [], [], [], []], lastrowid=201
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_cash_payment(
            2, 10, 125, treasury_location_id=6, user_id=8, description="cash"
        )

        self.assertTrue(success, message)
        self.assertEqual(operation_id, 201)
        audit_params = next(
            params for query, params in cursor.executed if "INSERT INTO SystemLogs" in query
        )
        self.assertEqual(audit_params[0:3], (8, "SupplierLedger", "[POST] SUPPLIER_CASH_PAYMENT"))
        self.assertEqual(json.loads(audit_params[3])["operation_id"], 201)
        self.assertEqual(conn.commits, 1)

    def test_payment_is_rejected_before_writes_without_permission(self):
        cursor = ScriptedCursor(responses=[NO_PERMISSIONS])
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_cash_payment(
            2, 10, 125, treasury_location_id=6, user_id=4
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("supplier_payment_post", message)
        self.assertNotIn("SupplierOperations", "\n".join(query for query, _params in cursor.executed))
        self.assertEqual(conn.rollbacks, 1)

    def test_artisan_atomic_payment_preserves_its_existing_permission_and_user_audit(self):
        cursor = ScriptedCursor(
            responses=[ARTISAN_USER, ACCOUNT, [], [], [], [], []], lastrowid=211
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message = manager.process_atomic_settlement(
            2,
            {
                "supplier_account_id": 10,
                "apply_to_coffre": True,
                "coffre_id": 6,
                "is_purchase": False,
                "items": [{"mode": "MONEY", "source_id": 1, "value": 25}],
            },
            5,
            artisan_compatibility=True,
        )

        self.assertTrue(success, message)
        audit_params = next(
            params for query, params in cursor.executed if "INSERT INTO SystemLogs" in query
        )
        self.assertEqual(audit_params[0], 5)
        self.assertEqual(audit_params[2], "[POST] ARTISAN_PAYMENT_SETTLEMENT")


class SupplierReversalTests(unittest.TestCase):
    def test_posted_ledger_operation_is_reversed_without_deleting_origin(self):
        original = dict(
            ACCOUNT,
            id=41,
            supplier_id=2,
            supplier_account_id=10,
            operation_type="OPENING_BALANCE",
            status="POSTED",
        )
        transaction = {
            "type": "PURCHASE_OPENING_BALANCE_METAL",
            "metal_type_id": 1,
            "amount": Decimal("5.000"),
            "amount_debit": Decimal("0"),
            "amount_credit": Decimal("0"),
            "accounted_weight_debit": Decimal("0"),
            "accounted_weight_credit": Decimal("5.000"),
            "raw_weight": Decimal("5.000"),
        }
        cursor = ScriptedCursor(
            responses=[
                REVERSE_USER,
                original,
                {"money_count": 0, "metal_count": 0, "inventory_count": 0},
                None,
                [transaction],
                [],
                [],
                [],
                [],
                [],
            ],
            lastrowid=301,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, reversal_id = manager.post_reversal(41, 6, "Opening balance correction")

        self.assertTrue(success, message)
        self.assertEqual(reversal_id, 301)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("DELETE FROM SupplierTransactions", sql)
        reversal_params = [
            params for query, params in cursor.executed
            if "INSERT INTO SupplierTransactions" in query
        ][0]
        self.assertEqual(reversal_params[2], 301)
        self.assertEqual(reversal_params[9], Decimal("5.000"))
        audit_params = next(
            params for query, params in cursor.executed if "INSERT INTO SystemLogs" in query
        )
        details = json.loads(audit_params[3])
        self.assertEqual(details["reversed_operation_id"], 41)
        self.assertEqual(details["reason"], "Opening balance correction")

    def test_reversal_refuses_external_treasury_effect_instead_of_partially_correcting(self):
        original = dict(
            ACCOUNT,
            id=42,
            supplier_id=2,
            supplier_account_id=10,
            operation_type="CASH_PAYMENT",
            status="POSTED",
        )
        cursor = ScriptedCursor(
            responses=[REVERSE_USER, original, {"money_count": 1, "metal_count": 0, "inventory_count": 0}]
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, reversal_id = manager.post_reversal(42, 6, "Correction")

        self.assertFalse(success)
        self.assertIsNone(reversal_id)
        self.assertIn("atomic physical correction", message)
        self.assertNotIn("INSERT INTO SupplierOperations", "\n".join(query for query, _params in cursor.executed))
        self.assertEqual(conn.rollbacks, 1)


class SupplierStatementPermissionTests(unittest.TestCase):
    def test_statement_view_refuses_user_without_permission(self):
        cursor = ScriptedCursor(responses=[NO_PERMISSIONS])
        manager = SupplierStatementManager(FakeDB(FakeConnection(cursor)))

        result = manager.get_supplier_statement(2, "2026-01-01", "2026-01-31", user_id=4)

        self.assertEqual(result, {})
        self.assertEqual(len(cursor.executed), 1)

    def test_export_refuses_user_without_export_permission_before_file_write(self):
        cursor = ScriptedCursor(responses=[NO_PERMISSIONS])
        manager = SupplierStatementManager(FakeDB(FakeConnection(cursor)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "blocked.xlsx"

            with self.assertRaises(PermissionError):
                manager.export_reconciliation_xlsx({}, path, user_id=4)

            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
