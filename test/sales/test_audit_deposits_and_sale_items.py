import datetime
import unittest
from unittest.mock import patch

from database.currency_manager import CURRENCY_USAGE_TABLES, CurrencyManager
from database.gold_deposit_manager import GoldDepositManager
from database.sale_item_manager import SaleItemManager
from database.system_log_manager import SystemLogManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


def currency_manager_without_seed(db):
    manager = CurrencyManager.__new__(CurrencyManager)
    manager.db = db
    return manager


class GoldDepositManagerTests(unittest.TestCase):
    def test_add_deposit_records_depositor_and_active_gold(self):
        cursor = ScriptedCursor(lastrowid=18)
        conn = FakeConnection(cursor)
        manager = GoldDepositManager(FakeDB(conn))
        self.assertTrue(manager.add_deposit("Aya", 2, 4.25, 7, "0500", "ID1", "chain", "photo"))
        self.assertEqual(cursor.executed[0][1], ("Aya", "0500", "ID1", 2, 4.25, "chain", "photo", 7))
        self.assertEqual(conn.commits, 1)

    def test_mark_as_returned_includes_note_and_identifier(self):
        cursor = ScriptedCursor()
        manager = GoldDepositManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.mark_as_returned(9, "received"))
        self.assertEqual(cursor.executed[0][1], ("received", 9))

    def test_active_deposits_and_totals_return_query_results(self):
        active_cursor = ScriptedCursor(responses=[[{"id": 3, "status": "ACTIVE"}]])
        total_cursor = ScriptedCursor(responses=[[{"metal_name": "Gold 18K", "total_weight": 8.5}]])
        manager = GoldDepositManager(FakeDB(FakeConnection(active_cursor), FakeConnection(total_cursor)))
        self.assertEqual(manager.get_active_deposits()[0]["id"], 3)
        self.assertEqual(manager.get_total_held_gold()[0]["total_weight"], 8.5)
        self.assertIn("status = 'ACTIVE'", active_cursor.executed[0][0])
        self.assertIn("SUM(cgd.weight)", total_cursor.executed[0][0])

    def test_search_deposits_uses_same_partial_text_for_name_and_phone(self):
        cursor = ScriptedCursor(responses=[[{"id": 1}]])
        manager = GoldDepositManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.search_deposits("055"), [{"id": 1}])
        self.assertEqual(cursor.executed[0][1], ("%055%", "%055%"))


class SystemLogManagerTests(unittest.TestCase):
    def test_logs_apply_filters_and_parse_json_details(self):
        cursor = ScriptedCursor(
            responses=[[
                {"details": '{"id": 3}', "action": "[UPDATE] row"},
                {"details": "plain value", "action": "[UPDATE] raw"},
                {"details": None, "action": "[UPDATE] empty"},
            ]]
        )
        manager = SystemLogManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_logs(
            user_id=4,
            module_name="Inventory",
            action_name="[UPDATE] row",
            action_type="UPDATE",
            start_date="2026-05-01",
            end_date="2026-05-31",
            search_text="ring",
            limit=25,
            offset=50,
        )
        self.assertEqual(rows[0]["details_dict"], {"id": 3})
        self.assertEqual(rows[1]["details_dict"], {"raw": "plain value"})
        self.assertEqual(rows[2]["details_dict"], {})
        self.assertEqual(
            cursor.executed[0][1],
            (4, "Inventory", "[UPDATE] row", "[UPDATE]%", "2026-05-01", "2026-05-31",
             "%ring%", "%ring%", "%ring%", 25, 50),
        )

    def test_total_count_supports_action_type_and_date_range(self):
        cursor = ScriptedCursor(responses=[(11,)])
        manager = SystemLogManager(FakeDB(FakeConnection(cursor)))
        count = manager.get_total_logs_count(
            user_id=2, module_name="Finance", action_type="DELETE",
            start_date="2026-01-01", end_date="2026-01-31"
        )
        self.assertEqual(count, 11)
        self.assertEqual(cursor.executed[0][1], (2, "Finance", "[DELETE]%", "2026-01-01", "2026-01-31"))

    def test_available_module_and_action_lists_are_flattened(self):
        modules = FakeConnection(ScriptedCursor(responses=[[("Finance",), ("Sales",)]]))
        actions = FakeConnection(ScriptedCursor(responses=[[("[ADD]",), ("[EDIT]",)]]))
        manager = SystemLogManager(FakeDB(modules, actions))
        self.assertEqual(manager.get_available_modules(), ["Finance", "Sales"])
        self.assertEqual(manager.get_available_actions("Finance"), ["[ADD]", "[EDIT]"])
        self.assertEqual(actions.cursor_instance.executed[0][1], ("Finance",))


class SaleItemManagerTests(unittest.TestCase):
    def test_get_items_uses_requested_sale_identifier(self):
        cursor = ScriptedCursor(responses=[[{"sale_item_id": 6}]])
        manager = SaleItemManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_items_by_sale_id(4), [{"sale_item_id": 6}])
        self.assertEqual(cursor.executed[0][1], (4,))

    def test_process_item_payment_converts_money_to_weight_and_delivers(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SaleItemManager(FakeDB(conn))
        with patch.object(manager, "check_and_deliver_item", return_value=True) as deliver:
            result = manager.process_item_payment(12, 150, 50)
        self.assertEqual(result, {"added_weight": 3.0, "is_delivered": True})
        self.assertEqual(cursor.executed[0][1], (3.0, 12))
        deliver.assert_called_once_with(12)
        self.assertEqual(conn.commits, 1)

    def test_process_item_payment_rejects_invalid_metal_rate(self):
        manager = SaleItemManager(FakeDB())
        with self.assertRaises(ValueError):
            manager.process_item_payment(1, 20, 0)

    def test_check_and_deliver_sets_delivery_date_when_weight_is_paid(self):
        cursor = ScriptedCursor(responses=[{"sold_weight": 4, "item_paid_weight": 3.9995, "is_delivered": False}, []])
        conn = FakeConnection(cursor)
        manager = SaleItemManager(FakeDB(conn))
        self.assertTrue(manager.check_and_deliver_item(8))
        self.assertIsInstance(cursor.executed[1][1][0], datetime.datetime)
        self.assertEqual(cursor.executed[1][1][1], 8)
        self.assertEqual(conn.commits, 1)

    def test_check_and_deliver_keeps_partial_item_undelivered(self):
        cursor = ScriptedCursor(responses=[{"sold_weight": 4, "item_paid_weight": 2, "is_delivered": False}])
        manager = SaleItemManager(FakeDB(FakeConnection(cursor)))
        self.assertFalse(manager.check_and_deliver_item(8))
        self.assertEqual(len(cursor.executed), 1)

    def test_item_debt_accounts_for_discount_and_existing_payments(self):
        cursor = ScriptedCursor(
            responses=[
                {"sale_id": 2, "sold_price": 100, "sold_weight": 5, "total_amount": 200, "final_amount": 160},
                {"total_paid_for_item": 30},
            ]
        )
        manager = SaleItemManager(FakeDB(FakeConnection(cursor)))
        debt = manager.get_item_debt_details(7)
        self.assertEqual(debt["original_agreed_price"], 80.0)
        self.assertEqual(debt["exact_remaining_debt"], 50.0)
        self.assertEqual(debt["original_sold_weight"], 5.0)

    def test_return_missing_item_rolls_back_raw_transaction(self):
        cursor = ScriptedCursor(responses=[None])
        conn = FakeConnection(cursor)
        manager = SaleItemManager(FakeDB(conn))
        ok, message = manager.return_single_item(91)
        self.assertFalse(ok)
        self.assertIn("introuvable", message)
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    def test_return_unpaid_item_restores_stock_and_reduces_sale_totals(self):
        cursor = ScriptedCursor(
            responses=[
                {"sale_id": 10, "inventory_id": 11, "sold_price": 100, "sold_weight": 2, "cost_price": 40},
                {"weight": 2, "selling_price": 100},
                [],
                [],
                {
                    "client_id": 1, "total_amount": 100, "final_amount": 80, "paid_amount": 0,
                    "total_weight": 2, "paid_weight": 0, "remaining_weight": 2,
                    "total_cost": 40, "total_facon": 80,
                },
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = SaleItemManager(FakeDB(conn))
        ok, _message = manager.return_single_item(3)
        self.assertTrue(ok)
        self.assertEqual(cursor.executed[3][1], (2.0, 2.0, 1, 1, 11))
        self.assertEqual(cursor.executed[5][1], (0.0, 0.0, 40.0, 0.0, 100.0, 0.0, 0.0, 0.0, "Unpaid", 10))
        self.assertEqual(cursor.executed[6][1], (3,))
        self.assertEqual(conn.commits, 1)


class CurrencyAdministrationTests(unittest.TestCase):
    def test_default_currency_seed_adds_only_missing_gold(self):
        cursor = ScriptedCursor(responses=[[], [], (1,), None])
        conn = FakeConnection(cursor)
        CurrencyManager(FakeDB(conn))
        self.assertEqual(len(cursor.executed), 6)
        self.assertIn("ADD COLUMN is_active", cursor.executed[0][0])
        self.assertIn("VALUES ('OR'", cursor.executed[4][0])
        self.assertEqual(conn.commits, 2)

    def test_add_base_currency_resets_existing_base_first(self):
        cursor = ScriptedCursor()
        manager = currency_manager_without_seed(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.add_currency("eur", "Euro", "EUR", 150, True))
        self.assertIn("SET is_base = FALSE", cursor.executed[0][0])
        self.assertEqual(cursor.executed[1][1], ("EUR", "Euro", "EUR", 150, True))

    def test_delete_protects_system_and_used_currencies(self):
        system = currency_manager_without_seed(
            FakeDB(FakeConnection(ScriptedCursor(responses=[(4, "OR", False, True)])))
        )
        self.assertFalse(system.delete_currency(4)[0])
        used = currency_manager_without_seed(
            FakeDB(FakeConnection(ScriptedCursor(responses=[(5, "EUR", False, True), (1,)])))
        )
        self.assertFalse(used.delete_currency(5)[0])

    def test_delete_unused_currency_commits(self):
        cursor = ScriptedCursor(responses=[(5, "EUR", False, True)] + [(0,)] * len(CURRENCY_USAGE_TABLES))
        conn = FakeConnection(cursor)
        manager = currency_manager_without_seed(FakeDB(conn))
        self.assertTrue(manager.delete_currency(5)[0])
        self.assertIn("DELETE FROM Currencies", cursor.executed[-1][0])
        self.assertEqual(conn.commits, 1)

    def test_deactivate_currency_hides_non_system_currency(self):
        cursor = ScriptedCursor(responses=[(7, "GBP", False, True)])
        conn = FakeConnection(cursor)
        manager = currency_manager_without_seed(FakeDB(conn))

        ok, message = manager.deactivate_currency(7)

        self.assertTrue(ok, message)
        self.assertIn("SET is_active = FALSE", cursor.executed[1][0])
        self.assertEqual(cursor.executed[1][1], (7,))
        self.assertEqual(conn.commits, 1)

    def test_delete_currency_with_operations_removes_linked_rows_first_without_manual_transaction(self):
        cursor = ScriptedCursor(responses=[(7, "GBP", False, True)], rowcount=2)
        conn = FakeConnection(cursor)
        manager = currency_manager_without_seed(FakeDB(conn))

        ok, message = manager.delete_currency_with_operations(7)

        self.assertTrue(ok, message)
        self.assertEqual(conn.transactions, 0)
        self.assertIn("DELETE FROM ClientVersementPayments", cursor.executed[1][0])
        self.assertIn("DELETE FROM Currencies", cursor.executed[-1][0])
        self.assertEqual(cursor.executed[-1][1], (7,))
        self.assertEqual(conn.commits, 1)

    def test_update_exchange_rate_writes_selected_currency(self):
        cursor = ScriptedCursor()
        manager = currency_manager_without_seed(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_exchange_rate(4, 14500))
        self.assertEqual(cursor.executed[0][1], (14500, 4))


if __name__ == "__main__":
    unittest.main()
