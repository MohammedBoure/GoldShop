import unittest
from unittest.mock import Mock

from database.supplier_manager import SupplierManager
from database.supplier_transaction_manager import SupplierTransactionManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class SupplierCrudExtendedTests(unittest.TestCase):
    def test_add_supplier_records_all_opening_balances(self):
        cursor = ScriptedCursor(lastrowid=14)
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        supplier_id = manager.add_supplier("Atelier", "0550", "Oran", 2, 4.5, 800, 1.25)

        self.assertEqual(supplier_id, 14)
        self.assertEqual(cursor.executed[0][1], ("Atelier", "0550", "Oran", 2))
        self.assertEqual(cursor.executed[1][1], (14, 800.0))
        self.assertEqual(cursor.executed[2][1], (14, 2, 4.5))
        self.assertEqual(cursor.executed[3][1], (14, 1.25))
        self.assertEqual(conn.commits, 1)

    def test_update_supplier_replaces_opening_balances(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        self.assertTrue(manager.update_supplier(8, "Refined", "1", "A", 3, 2, 75, 0))

        self.assertEqual(cursor.executed[0][1], ("Refined", "1", "A", 3, 8))
        self.assertEqual(cursor.executed[1][1], (8,))
        self.assertEqual(cursor.executed[2][1], (8, 75.0))
        self.assertEqual(cursor.executed[3][1], (8, 3, 2.0))
        self.assertEqual(conn.commits, 1)

    def test_delete_supplier_is_blocked_when_transactions_exist(self):
        cursor = ScriptedCursor(responses=[(2,)])
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        self.assertFalse(manager.delete_supplier(5))
        self.assertEqual(len(cursor.executed), 1)
        self.assertEqual(conn.commits, 0)

    def test_delete_empty_supplier_clears_balances_then_supplier(self):
        cursor = ScriptedCursor(responses=[(0,), [], []])
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        self.assertTrue(manager.delete_supplier(5))
        self.assertIn("PartnerInitialBalances", cursor.executed[1][0])
        self.assertIn("DELETE FROM Suppliers", cursor.executed[2][0])
        self.assertEqual(conn.commits, 1)

    def test_supplier_listing_uses_initial_metal_as_fallback_only_when_needed(self):
        cursor = ScriptedCursor(
            responses=[[
                {"id": 1, "base_metal_type_id": None, "base_metal_type_id_from_initial": 2},
                {"id": 2, "base_metal_type_id": 3, "base_metal_type_id_from_initial": 4},
            ]]
        )
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        suppliers = manager.get_all_suppliers()

        self.assertEqual(suppliers[0]["base_metal_type_id"], 2)
        self.assertEqual(suppliers[1]["base_metal_type_id"], 3)
        self.assertNotIn("base_metal_type_id_from_initial", suppliers[0])

    def test_history_filters_dates_and_normalizes_ledger_row(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "type": "PAYMENT_CASH",
                    "currency_id": 1,
                    "amount_debit": 30,
                    "amount_credit": 0,
                    "accounted_weight_debit": 0,
                    "accounted_weight_credit": 0,
                    "currency_code": "DZD",
                }
            ]]
        )
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        history = manager.get_supplier_history(7, "2026-01-01", "2026-01-31")

        self.assertEqual(history[0]["money_delta"], -30.0)
        self.assertEqual(history[0]["asset_name"], "DZD")
        self.assertEqual(history[0]["supplier_account_code"], "DEFAULT")
        self.assertEqual(cursor.executed[0][1], (7, "2026-01-01", "2026-01-31"))
        self.assertIn("LEFT JOIN SupplierAccounts", cursor.executed[0][0])
        self.assertIn("so.status = 'POSTED'", cursor.executed[0][0])
        self.assertIn("so.operation_type AS supplier_operation_type", cursor.executed[0][0])

    def test_delete_transaction_removes_treasury_link_first(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        self.assertTrue(manager.delete_transaction(44))
        self.assertIn("MoneyTransactions", cursor.executed[0][0])
        self.assertIn("SupplierTransactions", cursor.executed[1][0])
        self.assertEqual(conn.commits, 1)


class SupplierTransactionUpdateExtendedTests(unittest.TestCase):
    def test_currency_payment_update_preserves_debit_direction(self):
        current = {
            "type": "PAYMENT_CASH",
            "currency_id": 1,
            "amount": 20,
            "amount_debit": 20,
            "amount_credit": 0,
            "accounted_weight_debit": 0,
            "accounted_weight_credit": 0,
            "description": "old",
        }
        cursor = ScriptedCursor(responses=[current, [], []])
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.update_transaction(3, new_amount=55, new_notes="corrected"))

        ledger_params = cursor.executed[1][1]
        cash_params = cursor.executed[2][1]
        self.assertEqual(ledger_params[:3], (55.0, 55.0, 0.0))
        self.assertEqual(cash_params, (-55.0, "corrected", 3))

    def test_fixing_update_derives_cash_amount_from_weight_and_labor_price(self):
        current = {
            "type": "PAYMENT_FIXING",
            "currency_id": None,
            "metal_type_id": 1,
            "amount": 2,
            "amount_debit": 0,
            "amount_credit": 0,
            "accounted_weight_debit": 2,
            "accounted_weight_credit": 0,
            "raw_weight": 2,
            "labor_price_per_gram": 125,
            "description": "fix",
        }
        cursor = ScriptedCursor(responses=[current, [], []])
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.update_transaction(9, new_weight=3))

        self.assertEqual(cursor.executed[1][1][3:6], (3.0, 0.0, 3.0))
        self.assertEqual(cursor.executed[2][1][0], -375.0)

    def test_fixing_update_uses_dedicated_price_before_legacy_fallback(self):
        current = {
            "type": "PAYMENT_FIXING",
            "metal_type_id": 1,
            "amount_debit": 0,
            "amount_credit": 0,
            "accounted_weight_debit": 2,
            "accounted_weight_credit": 0,
            "fixing_price_per_gram": 200,
            "labor_price_per_gram": 125,
        }
        cursor = ScriptedCursor(responses=[current, [], []])
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.update_transaction(10, new_weight=3))

        self.assertEqual(cursor.executed[2][1][0], -600.0)

    def test_update_missing_transaction_returns_false_without_write(self):
        cursor = ScriptedCursor(responses=[None])
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        self.assertFalse(manager.update_transaction(99, new_money=1))
        self.assertEqual(len(cursor.executed), 1)


class SupplierSettlementExtendedTests(unittest.TestCase):
    def test_foreign_currency_money_is_converted_to_base_currency(self):
        cursor = ScriptedCursor(responses=[(1, 2), (10,), []])
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        result, _message = manager.process_multi_mode_settlement(
            2,
            {
                "items": [{"mode": "MONEY", "source_id": 4, "source_name": "EUR", "value": 20}],
                "apply_to_coffre": False,
                "is_purchase": True,
            },
            1,
        )

        self.assertTrue(result)
        params = cursor.executed[2][1]
        self.assertEqual(params[1], "PURCHASE_MONEY")
        self.assertEqual(params[2], 100.0)
        self.assertEqual(params[3], 1)
        self.assertIn("Equiv: 100.00 DA", params[5])
        self.assertEqual(conn.commits, 1)

    def test_fixing_payment_uses_base_cash_vault_and_fixing_transaction_type(self):
        cursor = ScriptedCursor(responses=[(1, 1), (2,), [], []], lastrowid=25)
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))

        result, _message = manager.process_multi_mode_settlement(
            2,
            {
                "items": [{
                    "mode": "METAL",
                    "source_id": 4,
                    "source_name": "OR",
                    "value": 3,
                    "paid_value": 450,
                    "is_fixing": True,
                    "fixing_price": 150,
                }],
                "coffre_id": 6,
                "is_purchase": False,
            },
            8,
        )

        self.assertTrue(result)
        ledger_params = cursor.executed[2][1]
        vault_params = cursor.executed[3][1]
        self.assertEqual(ledger_params[1], "PAYMENT_FIXING")
        self.assertEqual(ledger_params[10:14], (0.0, 150.0, 2, 3.0))
        self.assertEqual(vault_params[1:4], (1, -450.0, "SUPPLIER_FIXING"))

    def test_settlement_rolls_back_when_ledger_insert_fails(self):
        cursor = ScriptedCursor(responses=[(1, 1), RuntimeError("insert failed")])
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        result, message = manager.process_multi_mode_settlement(
            2,
            {"items": [{"mode": "MONEY", "source_id": 1, "value": 10}], "is_purchase": False},
            1,
        )

        self.assertFalse(result)
        self.assertIn("insert failed", message)
        self.assertEqual(conn.rollbacks, 1)


class SupplierTransactionFacadeExtendedTests(unittest.TestCase):
    def test_constructor_attempts_legacy_column_migration(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)

        SupplierTransactionManager(FakeDB(conn))

        self.assertEqual(len(cursor.executed), 11)
        self.assertIn("MODIFY amount", cursor.executed[0][0])
        self.assertIn("operation_id", cursor.executed[-1][0])
        self.assertTrue(any("fixing_price_per_gram" in query for query, _params in cursor.executed))
        self.assertEqual(conn.commits, 1)

    def test_balance_and_legacy_shortcuts_delegate_to_supplier_manager(self):
        facade = object.__new__(SupplierTransactionManager)
        facade.suppliers = Mock()
        facade.suppliers.get_supplier_current_balances.return_value = [
            {"code": "DZD", "balance": 80},
            {"code": "OR", "balance": 4},
            {"code": "ARG", "balance": 2},
        ]
        facade.add_transaction = Mock(return_value=True)

        self.assertEqual(
            facade.get_supplier_current_balance(5),
            {
                "supplier_id": 5,
                "money_balance_dzd": 80,
                "gold_balance_grams": 4,
                "silver_balance_grams": 2,
            },
        )
        self.assertTrue(facade.record_payment_cash(5, 30, "cash"))
        self.assertTrue(facade.record_payment_gold(5, 1.5, 1, "gold"))
        self.assertTrue(facade.record_labor_cost(5, 20, "labor"))
        self.assertEqual(facade.add_transaction.call_count, 3)


if __name__ == "__main__":
    unittest.main()
