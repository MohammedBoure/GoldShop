import unittest
from decimal import Decimal
from unittest.mock import patch

from database import LabDataManager
from database.supplier_operation_manager import SupplierOperationManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


ACCOUNT_LOCAL = {
    "id": 10,
    "supplier_id": 2,
    "code": "LOCAL",
    "name": "Locale",
    "account_type": "LOCAL",
    "reference_metal_type_id": 1,
    "reference_purity": Decimal("750"),
    "is_active": True,
}

ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}


class AuthorizedWritesMixin:
    def setUp(self):
        self.permission_patch = patch(
            "database.supplier_operation_manager.require_supplier_permission",
            return_value=ADMIN,
        )
        self.audit_patch = patch(
            "database.supplier_operation_manager.insert_supplier_audit"
        )
        self.permission_patch.start()
        self.audit_patch.start()
        self.addCleanup(self.permission_patch.stop)
        self.addCleanup(self.audit_patch.stop)


class SupplierOperationCalculationTests(unittest.TestCase):
    def setUp(self):
        self.manager = SupplierOperationManager(FakeDB())

    def test_goods_weight_normalizes_710_input_to_750_account(self):
        line = self.manager._prepare_line(
            {
                "raw_weight": "10",
                "input_purity": "710",
                "input_metal_type_id": 3,
            },
            ACCOUNT_LOCAL,
            "GOODS_RECEIPT",
        )

        self.assertEqual(line["raw_weight"], Decimal("10.000"))
        self.assertEqual(line["input_purity"], Decimal("710.00"))
        self.assertEqual(line["accounted_weight"], Decimal("9.467"))

    def test_explicit_montant_preserves_calculated_labor_and_sets_review_difference(self):
        line = self.manager._prepare_line(
            {
                "raw_weight": "10",
                "input_purity": "750",
                "labor_price_per_gram": "8",
                "montant": "90",
            },
            ACCOUNT_LOCAL,
            "GOODS_RECEIPT",
        )

        self.assertEqual(line["labor_amount"], Decimal("80.00"))
        self.assertEqual(line["money_amount"], Decimal("90.00"))
        self.assertEqual(line["amount_difference"], Decimal("10.00"))
        self.assertTrue(line["requires_review"])

    def test_positive_weight_rejects_missing_purity_without_silent_guess(self):
        with self.assertRaises(ValueError):
            self.manager._prepare_line(
                {"raw_weight": 3, "labor_price_per_gram": 10},
                ACCOUNT_LOCAL,
                "GOODS_RECEIPT",
            )

    def test_structured_montant_rejects_non_dzd_currency_without_conversion(self):
        with self.assertRaises(ValueError):
            self.manager._prepare_line(
                {"money_amount": 20, "currency_id": 4},
                ACCOUNT_LOCAL,
                "LABOR_CHARGE",
            )


class SupplierOperationPostingTests(AuthorizedWritesMixin, unittest.TestCase):
    def test_central_manager_access_exposes_structured_supplier_service(self):
        managers = LabDataManager(FakeDB())

        self.assertIsInstance(managers.supplier_operations, SupplierOperationManager)

    def test_posting_requires_actual_creating_user_before_any_write(self):
        manager = SupplierOperationManager(FakeDB())

        success, message, operation_id = manager.post_goods_receipt(
            2, 10, [{"raw_weight": 1, "input_purity": 750}], user_id=None
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("real creating user", message)

    def test_posted_goods_creates_weight_and_da_credits_for_one_operation_only(self):
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [], [], []], lastrowid=71)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, _message, operation_id = manager.post_goods_receipt(
            supplier_id=2,
            supplier_account_id=10,
            lines=[{
                "raw_weight": 10,
                "input_purity": 710,
                "input_metal_type_id": 3,
                "labor_price_per_gram": 8,
                "montant": 90,
            }],
            user_id=9,
            description="receipt",
        )

        self.assertTrue(success)
        self.assertEqual(operation_id, 71)
        self.assertEqual(cursor.executed[1][1][-2:], (9, 9))
        line_params = cursor.executed[2][1]
        metal_params = cursor.executed[3][1]
        money_params = cursor.executed[4][1]
        self.assertEqual(line_params[6:13], (
            Decimal("10.000"), Decimal("9.467"), Decimal("8.00"),
            Decimal("0.00"), Decimal("80.00"), Decimal("90.00"),
            Decimal("10.00"),
        ))
        self.assertTrue(line_params[13])
        self.assertEqual(metal_params[0:3], (2, 10, 71))
        self.assertEqual(metal_params[6], Decimal("9.467"))
        self.assertEqual(money_params[0:3], (2, 10, 71))
        self.assertEqual(money_params[7], Decimal("90.00"))
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("MoneyTransactions", statements)
        self.assertNotIn("Inventory", statements)
        self.assertEqual(conn.commits, 1)

    def test_draft_has_no_balance_entry_and_can_be_posted_only_once(self):
        draft_cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], []], lastrowid=88)
        draft_conn = FakeConnection(draft_cursor)
        manager = SupplierOperationManager(FakeDB(draft_conn))
        success, _message, operation_id = manager.create_draft_operation(
            2,
            10,
            "GOODS_RECEIPT",
            [{"raw_weight": 1, "input_purity": 750, "input_metal_type_id": 1}],
            user_id=6,
        )

        self.assertTrue(success)
        self.assertEqual(operation_id, 88)
        self.assertNotIn(
            "SupplierTransactions",
            "\n".join(query for query, _params in draft_cursor.executed),
        )

        stored_operation = {
            "id": 88,
            "supplier_id": 2,
            "supplier_account_id": 10,
            "operation_type": "GOODS_RECEIPT",
            "status": "DRAFT",
            "description": "",
            "operation_date": None,
            "reference_metal_type_id": 1,
            "reference_purity": Decimal("750"),
        }
        stored_line = {
            "accounted_weight": Decimal("1.000"),
            "money_amount": Decimal("0.00"),
            "labor_price_per_gram": Decimal("0.00"),
            "fixing_price_per_gram": Decimal("0.00"),
            "input_metal_type_id": 1,
            "raw_weight": Decimal("1.000"),
        }
        post_cursor = ScriptedCursor(
            responses=[stored_operation, [stored_line], [], []], lastrowid=88, rowcount=1
        )
        post_conn = FakeConnection(post_cursor)
        manager = SupplierOperationManager(FakeDB(post_conn))

        success, _message, posted_id = manager.post_goods_receipt(
            supplier_id=2, operation_id=88, user_id=6
        )

        self.assertTrue(success)
        self.assertEqual(posted_id, 88)
        self.assertEqual(post_cursor.executed[2][1], (6, 88))
        self.assertEqual(
            sum("INSERT INTO SupplierTransactions" in query for query, _params in post_cursor.executed),
            1,
        )

        already_posted = dict(stored_operation, status="POSTED")
        repeated_cursor = ScriptedCursor(responses=[already_posted])
        repeated_conn = FakeConnection(repeated_cursor)
        manager = SupplierOperationManager(FakeDB(repeated_conn))
        success, message, _operation_id = manager.post_goods_receipt(
            supplier_id=2, operation_id=88, user_id=6
        )

        self.assertFalse(success)
        self.assertIn("DRAFT", message)
        self.assertNotIn(
            "INSERT INTO SupplierTransactions",
            "\n".join(query for query, _params in repeated_cursor.executed),
        )
        self.assertEqual(repeated_conn.rollbacks, 1)

    def test_post_rolls_back_if_ledger_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[ACCOUNT_LOCAL, [], [], RuntimeError("ledger failed")],
            lastrowid=91,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_goods_receipt(
            2,
            10,
            [{"raw_weight": 2, "input_purity": 750, "input_metal_type_id": 1}],
            user_id=7,
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("ledger failed", message)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_labor_charge_posts_money_without_weight_or_external_side_effect(self):
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [], []], lastrowid=101)
        manager = SupplierOperationManager(FakeDB(FakeConnection(cursor)))

        success, _message, _operation_id = manager.post_labor_charge(
            2,
            10,
            [{
                "raw_weight": 3,
                "input_purity": 750,
                "labor_price_per_gram": 12,
            }],
            user_id=4,
        )

        self.assertTrue(success)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertEqual(statements.count("INSERT INTO SupplierTransactions"), 1)
        self.assertIn("currency_id", cursor.executed[3][0])
        self.assertNotIn("MoneyTransactions", statements)

    def test_opening_balance_is_a_supported_posted_operation(self):
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [], []], lastrowid=105)
        manager = SupplierOperationManager(FakeDB(FakeConnection(cursor)))

        success, _message, operation_id = manager.post_opening_balance(
            2, 10, [{"money_amount": 125}], user_id=4
        )

        self.assertTrue(success)
        self.assertEqual(operation_id, 105)
        self.assertIn("PURCHASE_OPENING_BALANCE_MONEY", cursor.executed[3][1])


class SupplierAccountAndStructuredReceiptTests(AuthorizedWritesMixin, unittest.TestCase):
    def test_two_subaccounts_can_be_created_and_disabled_without_delete(self):
        local_conn = FakeConnection(ScriptedCursor(lastrowid=10))
        import_conn = FakeConnection(ScriptedCursor(lastrowid=11))
        disable_conn = FakeConnection(ScriptedCursor())
        manager = SupplierOperationManager(FakeDB(local_conn, import_conn, disable_conn))

        local = manager.save_supplier_account(2, "LOCAL", "Locale", "LOCAL", 1, 750, 9)
        imported = manager.save_supplier_account(2, "IMPORT", "Importation", "IMPORT", 1, 750, 9)
        disabled = manager.set_supplier_account_active(2, 11, False, 9)

        self.assertEqual(local, (True, "Supplier account saved.", 10))
        self.assertEqual(imported, (True, "Supplier account saved.", 11))
        self.assertTrue(disabled[0])
        self.assertIn("INSERT INTO SupplierAccounts", local_conn.cursor_instance.executed[0][0])
        self.assertIn("INSERT INTO SupplierAccounts", import_conn.cursor_instance.executed[0][0])
        self.assertIn("UPDATE SupplierAccounts", disable_conn.cursor_instance.executed[0][0])
        self.assertNotIn("DELETE", disable_conn.cursor_instance.executed[0][0])

    def test_structured_receipt_posts_review_line_and_physical_receipt_together(self):
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [], [], [], []], lastrowid=121)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, _message, operation_id = manager.post_structured_receipt(
            supplier_id=2,
            supplier_account_id=10,
            lines=[{
                "item_description": "Chaine",
                "raw_weight": 10,
                "input_purity": 710,
                "input_metal_type_id": 3,
                "labor_price_per_gram": 8,
                "money_amount": 90,
            }],
            treasury_location_id=6,
            currency_id=4,
            user_id=9,
            description="Rachid Batna",
        )

        self.assertTrue(success)
        self.assertEqual(operation_id, 121)
        line_params = cursor.executed[2][1]
        self.assertEqual(line_params[7], Decimal("9.467"))
        self.assertEqual(line_params[10:13], (Decimal("80.00"), Decimal("90.00"), Decimal("10.00")))
        self.assertTrue(line_params[13])
        self.assertIn("INSERT INTO TreasuryMetals", cursor.executed[5][0])
        self.assertEqual(cursor.executed[5][1][-1], 121)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)

    def test_structured_receipt_rolls_back_if_physical_receipt_write_fails(self):
        cursor = ScriptedCursor(
            responses=[ACCOUNT_LOCAL, [], [], [], RuntimeError("physical insert failed")],
            lastrowid=122,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_structured_receipt(
            2,
            10,
            [{"raw_weight": 2, "input_purity": 750}],
            treasury_location_id=6,
            currency_id=4,
            user_id=9,
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("physical insert failed", message)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_stocked_receipt_links_inventory_line_and_posts_weight_and_labor_once(self):
        cursor = ScriptedCursor(lastrowid=1)

        def inventory_insert(_query, _params):
            cursor.lastrowid = 81
            return []

        def operation_insert(_query, _params):
            cursor.lastrowid = 131
            return []

        cursor.responses = [
            ACCOUNT_LOCAL,
            {"purity_value": Decimal("710")},
            inventory_insert,
            operation_insert,
            [],
            [],
            [],
        ]
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, _message, operation_id, inventory_id = manager.post_stocked_goods_receipt(
            supplier_id=2,
            supplier_account_id=10,
            item_data={
                "name": "Bracelet",
                "item_type": "WEIGHT",
                "metal_type_id": 3,
                "weight": 10,
                "labor_cost_per_gram": 8,
                "supplier_id": 2,
            },
            user_id=9,
        )

        self.assertTrue(success)
        self.assertEqual((operation_id, inventory_id), (131, 81))
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("INSERT INTO Inventory", statements)
        self.assertIn("INSERT INTO SupplierOperations", statements)
        self.assertEqual(statements.count("INSERT INTO SupplierTransactions"), 2)
        self.assertNotIn("TreasuryMetals", statements)
        line_params = cursor.executed[4][1]
        self.assertEqual(line_params[7], Decimal("9.467"))
        self.assertEqual(line_params[10:12], (Decimal("80.00"), Decimal("80.00")))
        self.assertEqual(line_params[-1], 81)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)

    def test_stocked_receipt_rolls_back_without_document_when_inventory_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[
                ACCOUNT_LOCAL,
                {"purity_value": Decimal("750")},
                RuntimeError("inventory insert failed"),
            ]
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        result = manager.post_stocked_goods_receipt(
            2,
            10,
            {"name": "Ring", "item_type": "WEIGHT", "metal_type_id": 1, "weight": 2, "supplier_id": 2},
            user_id=9,
        )

        self.assertFalse(result[0])
        self.assertIn("inventory insert failed", result[1])
        self.assertNotIn("SupplierOperations", "\n".join(sql for sql, _params in cursor.executed))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_stocked_receipt_rolls_back_inventory_when_document_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[
                ACCOUNT_LOCAL,
                {"purity_value": Decimal("750")},
                [],
                RuntimeError("document insert failed"),
            ],
            lastrowid=82,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        result = manager.post_stocked_goods_receipt(
            2,
            10,
            {"name": "Ring", "item_type": "WEIGHT", "metal_type_id": 1, "weight": 2, "supplier_id": 2},
            user_id=9,
        )

        self.assertFalse(result[0])
        self.assertIn("document insert failed", result[1])
        self.assertIn("INSERT INTO Inventory", cursor.executed[2][0])
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_stocked_receipt_rolls_back_inventory_when_supplier_ledger_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[
                ACCOUNT_LOCAL,
                {"purity_value": Decimal("750")},
                [],
                [],
                [],
                RuntimeError("supplier ledger insert failed"),
            ],
            lastrowid=83,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        result = manager.post_stocked_goods_receipt(
            2,
            10,
            {"name": "Ring", "item_type": "WEIGHT", "metal_type_id": 1, "weight": 2, "supplier_id": 2},
            user_id=9,
        )

        self.assertFalse(result[0])
        self.assertIn("supplier ledger insert failed", result[1])
        statements = "\n".join(sql for sql, _params in cursor.executed)
        self.assertIn("INSERT INTO Inventory", statements)
        self.assertIn("INSERT INTO SupplierOperations", statements)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_stocked_receipt_rejects_missing_supplier_or_account_before_writing(self):
        manager = SupplierOperationManager(FakeDB())

        result = manager.post_stocked_goods_receipt(
            None,
            None,
            {"name": "Ring", "item_type": "WEIGHT", "metal_type_id": 1, "weight": 2},
            user_id=9,
        )

        self.assertFalse(result[0])
        self.assertIn("supplier account", result[1])
        self.assertEqual(manager.db.connection_calls, 0)


class SupplierAtomicSettlementTests(AuthorizedWritesMixin, unittest.TestCase):
    def test_cash_payment_writes_supplier_debit_and_linked_cash_movement_in_one_transaction(self):
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [], [], []], lastrowid=201)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, _message, operation_id = manager.post_cash_payment(
            2, 10, 125, treasury_location_id=6, user_id=9, description="cash"
        )

        self.assertTrue(success)
        self.assertEqual(operation_id, 201)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        money_query, money_params = cursor.executed[4]
        self.assertIn("supplier_operation_id", money_query)
        self.assertEqual(money_params[0:4], (6, 1, Decimal("-125.00"), "SUPPLIER_PAYMENT"))
        self.assertEqual(money_params[-2:], (201, 9))

    def test_cash_payment_rolls_back_supplier_debit_when_cash_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[ACCOUNT_LOCAL, [], [], [], RuntimeError("cash failed")],
            lastrowid=202,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_cash_payment(
            2, 10, 125, treasury_location_id=6, user_id=9
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("cash failed", message)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_fixing_records_dedicated_price_and_rolls_back_if_cash_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[ACCOUNT_LOCAL, [], [], [], RuntimeError("fixing cash failed")],
            lastrowid=203,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, operation_id = manager.post_metal_fixing_payment(
            2, 10, 3, 150, treasury_location_id=6, user_id=9
        )

        self.assertFalse(success)
        self.assertIsNone(operation_id)
        self.assertIn("fixing cash failed", message)
        line_params = cursor.executed[2][1]
        ledger_params = cursor.executed[3][1]
        self.assertEqual(line_params[8], Decimal("0.00"))
        self.assertEqual(line_params[9], Decimal("150.00"))
        self.assertEqual(ledger_params[8], Decimal("0.00"))
        self.assertEqual(ledger_params[9], Decimal("150.00"))
        self.assertEqual(conn.rollbacks, 1)

    def test_metal_payment_locks_consumes_piece_and_records_assay_adjustment(self):
        piece = {
            "id": 31,
            "location_id": 6,
            "currency_id": 4,
            "gross_weight": Decimal("10.000"),
            "loss_weight": Decimal("0.000"),
            "net_weight": Decimal("10.000"),
            "purity": Decimal("710"),
            "status": "AVAILABLE",
        }
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [piece], [], [], [], []], lastrowid=204)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, _message, operation_id = manager.post_metal_payment(
            2, 10, [31], treasury_location_id=6, currency_id=4, user_id=9
        )

        self.assertTrue(success)
        self.assertEqual(operation_id, 204)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("FOR UPDATE", cursor.executed[2][0])
        self.assertIn("UPDATE TreasuryMetals", statements)
        self.assertEqual(cursor.executed[3][1][7], Decimal("9.467"))
        self.assertEqual(cursor.executed[5][1][1], "ASSAY_ADJUSTMENT")
        self.assertEqual(cursor.executed[6][1], (204, 31, 6, 4))
        self.assertEqual(conn.commits, 1)

    def test_metal_payment_rejects_unavailable_piece_without_supplier_debit(self):
        piece = {
            "id": 31, "location_id": 6, "currency_id": 4,
            "net_weight": Decimal("10"), "purity": Decimal("750"), "status": "CONSUMED",
        }
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [piece]], lastrowid=205)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, _operation_id = manager.post_metal_payment(
            2, 10, [31], treasury_location_id=6, currency_id=4, user_id=9
        )

        self.assertFalse(success)
        self.assertIn("not available", message)
        self.assertNotIn(
            "INSERT INTO SupplierTransactions",
            "\n".join(query for query, _params in cursor.executed),
        )
        self.assertEqual(conn.rollbacks, 1)

    def test_metal_payment_rolls_back_before_consumption_when_ledger_insert_fails(self):
        piece = {
            "id": 31, "location_id": 6, "currency_id": 4,
            "net_weight": Decimal("2"), "purity": Decimal("750"), "status": "AVAILABLE",
        }
        cursor = ScriptedCursor(
            responses=[ACCOUNT_LOCAL, [], [piece], [], RuntimeError("ledger failed")],
            lastrowid=205,
        )
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, _operation_id = manager.post_metal_payment(
            2, 10, [31], treasury_location_id=6, currency_id=4, user_id=9
        )

        self.assertFalse(success)
        self.assertIn("ledger failed", message)
        self.assertNotIn(
            "UPDATE TreasuryMetals",
            "\n".join(query for query, _params in cursor.executed),
        )
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_metal_payment_rolls_back_when_piece_consumption_fails(self):
        piece = {
            "id": 31, "location_id": 6, "currency_id": 4,
            "net_weight": Decimal("2"), "purity": Decimal("750"), "status": "AVAILABLE",
        }
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [piece], [], [], []], lastrowid=206, rowcount=0)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, message, _operation_id = manager.post_metal_payment(
            2, 10, [31], treasury_location_id=6, currency_id=4, user_id=9
        )

        self.assertFalse(success)
        self.assertIn("could not be consumed", message)
        self.assertIn(
            "INSERT INTO SupplierTransactions",
            "\n".join(query for query, _params in cursor.executed),
        )
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)

    def test_atomic_receipt_posts_physical_piece_with_supplier_credit(self):
        cursor = ScriptedCursor(responses=[ACCOUNT_LOCAL, [], [], [], []], lastrowid=207)
        conn = FakeConnection(cursor)
        manager = SupplierOperationManager(FakeDB(conn))

        success, _message = manager.process_atomic_settlement(
            2,
            {
                "supplier_account_id": 10,
                "apply_to_coffre": True,
                "coffre_id": 6,
                "is_purchase": True,
                "items": [{"mode": "METAL", "source_id": 4, "paid_value": 10, "titre_paye": 710}],
            },
            user_id=9,
        )

        self.assertTrue(success)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("INSERT INTO TreasuryMetals", statements)
        self.assertIn("INSERT INTO SupplierTransactions", statements)
        self.assertEqual(cursor.executed[4][1][-1], 207)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)

    def test_atomic_settlement_requires_authenticated_user_before_opening_transaction(self):
        manager = SupplierOperationManager(FakeDB())

        success, message = manager.process_atomic_settlement(
            2, {"items": [{"mode": "MONEY", "value": 10}]}, user_id=None
        )

        self.assertFalse(success)
        self.assertIn("authenticated user", message)


class SupplierOperationBalanceTests(unittest.TestCase):
    def test_local_import_and_legacy_rows_have_separate_and_total_balances(self):
        accounts = [
            dict(ACCOUNT_LOCAL),
            {
                "id": 11,
                "code": "IMPORT",
                "name": "Importation",
                "account_type": "IMPORT",
                "reference_metal_type_id": 1,
                "reference_purity": Decimal("750"),
            },
        ]
        transactions = [
            {
                "supplier_account_id": 10,
                "metal_type_id": 1,
                "metal_category": "GOLD",
                "accounted_weight_credit": Decimal("2.000"),
            },
            {
                "supplier_account_id": 11,
                "metal_type_id": 1,
                "metal_category": "GOLD",
                "accounted_weight_credit": Decimal("3.000"),
                "currency_id": 1,
                "amount_credit": Decimal("75.00"),
            },
            {"supplier_account_id": None, "currency_id": 1, "type": "PURCHASE", "amount": 20},
        ]
        cursor = ScriptedCursor(responses=[accounts, [], transactions])
        manager = SupplierOperationManager(FakeDB(FakeConnection(cursor)))

        summary = manager.get_supplier_account_summary(2)
        by_code = {row["account_code"]: row for row in summary["accounts"]}

        self.assertEqual(by_code["LOCAL"]["gold_balance_grams"], 2.0)
        self.assertEqual(by_code["IMPORT"]["gold_balance_grams"], 3.0)
        self.assertEqual(by_code["IMPORT"]["money_balance_dzd"], 75.0)
        self.assertEqual(by_code["DEFAULT"]["money_balance_dzd"], 20.0)
        self.assertEqual(summary["totals"]["gold_balance_grams"], 5.0)
        self.assertEqual(summary["totals"]["money_balance_dzd"], 95.0)
        self.assertIn("o.status = 'POSTED'", cursor.executed[2][0])


if __name__ == "__main__":
    unittest.main()
