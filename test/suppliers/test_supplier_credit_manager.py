import unittest

from database import LabDataManager
from database.supplier_credit_manager import SupplierCreditManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}
LIMITED_USER = {"id": 4, "role": "Sales", "is_active": True, "permissions": "[]"}


class SupplierCreditManagerTests(unittest.TestCase):
    def test_central_manager_exposes_in_app_supplier_credit_service(self):
        managers = LabDataManager(FakeDB())

        self.assertIsInstance(managers.supplier_credits, SupplierCreditManager)

    def test_create_supplier_credit_row_uses_manual_batch_without_excel(self):
        cursor = ScriptedCursor(responses=[ADMIN, None], lastrowid=34)
        manager = SupplierCreditManager(FakeDB(FakeConnection(cursor)))

        row_id = manager.create_supplier_credit_row(
            supplier_name="Atelier Nord",
            account_code="LOCAL",
            operation_date="2026-05-29",
            ledger_domain="SUPPLIER",
            article_description="Balance initiale",
            raw_weight=3,
            input_purity=750,
            accounted_weight=2.5,
            labor_price_per_gram=10,
            labor_amount=30,
            money_amount=150,
            observation="note interne",
            user_id=9,
        )

        self.assertEqual(row_id, 34)
        batch_sql = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("LegacyImportBatches", batch_sql)
        self.assertIn("Crédit fournisseur manuel", batch_sql)
        row_sql, row_params = cursor.executed[3]
        self.assertIn("INSERT INTO LegacySupplierCreditRows", row_sql)
        self.assertIn("SUPPLIER_CREDIT", row_sql)
        self.assertEqual(row_params[0], 34)
        self.assertEqual(row_params[1], "SUPPLIER")
        self.assertEqual(row_params[6], "LOCAL")
        self.assertEqual(row_params[13], "30.00")
        self.assertEqual(row_params[14], "150.00")

    def test_list_supplier_credit_rows_filters_staged_rows(self):
        cursor = ScriptedCursor(responses=[[{"id": 7, "validation_status": "READY"}]])
        manager = SupplierCreditManager(FakeDB(FakeConnection(cursor)))

        rows = manager.list_supplier_credit_rows(supplier_id=4, status="READY", ledger_domain="SUPPLIER")

        query, params = cursor.executed[0]
        self.assertEqual(rows, [{"id": 7, "validation_status": "READY"}])
        self.assertIn("sheet_classification = 'SUPPLIER_CREDIT'", query)
        self.assertIn("supplier_id = %s", query)
        self.assertEqual(params, (4, "READY", "SUPPLIER"))

    def test_list_supplier_credit_rows_supports_account_and_date_filters(self):
        cursor = ScriptedCursor(responses=[[]])
        manager = SupplierCreditManager(FakeDB(FakeConnection(cursor)))

        manager.list_supplier_credit_rows(
            account_code="local",
            start_date="2026-05-01",
            end_date="2026-05-29",
        )

        query, params = cursor.executed[0]
        self.assertIn("COALESCE(sa.code, lsc.account_code) = %s", query)
        self.assertIn("lsc.operation_date >= %s", query)
        self.assertIn("lsc.operation_date <= %s", query)
        self.assertEqual(params, ("LOCAL", "2026-05-01", "2026-05-29"))

    def test_update_supplier_credit_row_rejects_published_rows(self):
        cursor = ScriptedCursor(responses=[ADMIN, {"validation_status": "PUBLISHED", "published_operation_id": 88}])
        manager = SupplierCreditManager(FakeDB(FakeConnection(cursor)))

        with self.assertRaises(ValueError):
            manager.update_supplier_credit_row(
                7,
                supplier_id=4,
                supplier_account_id=8,
                operation_date="2026-05-29",
                ledger_domain="SUPPLIER",
                article_description="Balance",
                raw_weight=0,
                input_purity=0,
                accounted_weight=0,
                labor_price_per_gram=0,
                labor_amount=0,
                money_amount=100,
                user_id=9,
            )

    def test_mark_supplier_credit_ready_updates_unpublished_row(self):
        cursor = ScriptedCursor(responses=[ADMIN], rowcount=1)
        conn = FakeConnection(cursor)
        manager = SupplierCreditManager(FakeDB(conn))

        self.assertTrue(manager.mark_supplier_credit_ready(7, user_id=9))

        query, params = cursor.executed[1]
        self.assertIn("validation_status = 'READY'", query)
        self.assertEqual(params, (7,))
        self.assertEqual(conn.commits, 1)

    def test_publish_supplier_credit_row_posts_opening_balance_operation(self):
        staged_row = {
            "id": 7,
            "batch_id": 12,
            "supplier_id": 4,
            "supplier_account_id": 8,
            "supplier_name": None,
            "account_code": None,
            "operation_date": "2026-05-29",
            "article_description": "Balance initiale",
            "raw_weight": 3,
            "input_purity": 750,
            "accounted_weight": 2.5,
            "labor_price_per_gram": 0,
            "labor_amount": 0,
            "money_amount": 120,
            "observation": "note",
            "validation_status": "READY",
            "published_operation_id": None,
        }
        account = {
            "id": 8,
            "supplier_id": 4,
            "code": "LOCAL",
            "name": "Local",
            "account_type": "LOCAL",
            "reference_metal_type_id": 1,
            "reference_purity": 750,
            "is_active": True,
        }
        cursor = ScriptedCursor(
            responses=[
                ADMIN,
                staged_row,
                {"id": 4, "is_active": True},
                account,
            ],
            lastrowid=88,
            rowcount=1,
        )
        conn = FakeConnection(cursor)
        manager = SupplierCreditManager(FakeDB(conn))

        success, message, operation_id = manager.publish_supplier_credit_row(7, user_id=9)

        self.assertTrue(success, message)
        self.assertEqual(operation_id, 88)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("INSERT INTO SupplierOperations", statements)
        self.assertIn("INSERT INTO SupplierOperationLines", statements)
        self.assertIn("INSERT INTO SupplierTransactions", statements)
        self.assertIn("UPDATE LegacySupplierCreditRows", statements)
        operation_params = next(
            params for query, params in cursor.executed
            if "INSERT INTO SupplierOperations" in query
        )
        self.assertEqual(operation_params[2], "OPENING_BALANCE")
        self.assertEqual(operation_params[5], "POSTED")
        self.assertEqual(operation_params[6], "SUPPLIER_CREDIT")
        self.assertEqual(operation_params[7], 12)
        self.assertEqual(conn.commits, 1)

    def test_publish_supplier_credit_requires_publish_permission(self):
        cursor = ScriptedCursor(responses=[LIMITED_USER])
        manager = SupplierCreditManager(FakeDB(FakeConnection(cursor)))

        success, message, operation_id = manager.publish_supplier_credit_row(7, user_id=4)

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("supplier_credit_publish", message)


if __name__ == "__main__":
    unittest.main()
