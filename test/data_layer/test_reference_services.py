import unittest

from database.category_manager import CategoryManager
from database.currency_manager import CurrencyManager
from database.metal_type_manager import MetalTypeManager
from database.repair_manager import RepairManager
from database.sale_item_manager import SaleItemManager
from database.storage_location_manager import StorageLocationManager
from database.supplier_manager import SupplierManager
from database.treasury_manager import TreasuryManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


def currency_manager_without_seed(db):
    manager = CurrencyManager.__new__(CurrencyManager)
    manager.db = db
    return manager


class RepairWorkflowExtendedTests(unittest.TestCase):
    def test_update_repair_persists_corrected_values(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = RepairManager(FakeDB(conn))

        self.assertTrue(manager.update_repair(7, "Aya", "0500", "Ring", "Polish", "shine", 4, 3.8, 80, 250))
        self.assertEqual(cursor.executed[0][1], ("Aya", "0500", "Ring", "Polish", "shine", 4, 3.8, 80, 250, 7))
        self.assertEqual(conn.commits, 1)

    def test_delete_repair_commits_selected_record(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = RepairManager(FakeDB(conn))
        self.assertTrue(manager.delete_repair(8))
        self.assertEqual(cursor.executed[0][1], (8,))
        self.assertEqual(conn.commits, 1)

    def test_count_can_filter_exact_status_without_dates(self):
        cursor = ScriptedCursor(responses=[(3,)])
        manager = RepairManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_repairs_count("Ready"), 3)
        self.assertEqual(cursor.executed[0][1], ("Ready",))

    def test_active_listing_applies_date_window_and_page(self):
        cursor = ScriptedCursor(responses=[[{"id": 2, "status": "Received"}]])
        manager = RepairManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_all_repairs("Active", "2026-05-01", "2026-05-15", 10, 20)
        query, params = cursor.executed[0]
        self.assertEqual(rows[0]["id"], 2)
        self.assertIn("NOT IN", query)
        self.assertEqual(params, ("2026-05-01", "2026-05-15", 10, 20))

    def test_repair_by_id_returns_artisan_joined_record(self):
        cursor = ScriptedCursor(responses=[{"id": 11, "artisan_name": "Ali"}])
        manager = RepairManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_repair_by_id(11)["artisan_name"], "Ali")
        self.assertEqual(cursor.executed[0][1], (11,))


class TreasuryLocationExtendedTests(unittest.TestCase):
    def test_all_locations_can_include_inactive_and_filter_safe(self):
        cursor = ScriptedCursor(responses=[[{"id": 1, "type": "SAFE"}]])
        manager = TreasuryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_all_locations("SAFE", only_active=False), [{"id": 1, "type": "SAFE"}])
        query, params = cursor.executed[0]
        self.assertNotIn("is_active = TRUE", query)
        self.assertEqual(params, ("SAFE",))

    def test_get_update_and_toggle_location_persist_identifier(self):
        read_cursor = ScriptedCursor(responses=[{"id": 4, "name": "Desk"}])
        update_conn = FakeConnection(ScriptedCursor())
        toggle_conn = FakeConnection(ScriptedCursor())
        manager = TreasuryManager(FakeDB(FakeConnection(read_cursor), update_conn, toggle_conn))

        self.assertEqual(manager.get_location_by_id(4)["name"], "Desk")
        self.assertTrue(manager.update_location(4, "Front Desk", "sales"))
        self.assertTrue(manager.toggle_active_status(4, False))
        self.assertEqual(read_cursor.executed[0][1], (4,))
        self.assertEqual(update_conn.cursor_instance.executed[0][1], ("Front Desk", "sales", 4))
        self.assertEqual(toggle_conn.cursor_instance.executed[0][1], (False, 4))

    def test_safe_shortcut_uses_active_safe_filter(self):
        cursor = ScriptedCursor(responses=[[{"id": 1}]])
        manager = TreasuryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_safes(), [{"id": 1}])
        self.assertEqual(cursor.executed[0][1], ("SAFE",))


class ReferenceDataExtendedTests(unittest.TestCase):
    def test_category_update_and_listing_preserve_invoice_label(self):
        update_conn = FakeConnection(ScriptedCursor())
        list_cursor = ScriptedCursor(responses=[[{"id": 3, "name": "Ring"}]])
        manager = CategoryManager(FakeDB(update_conn, FakeConnection(list_cursor)))

        self.assertTrue(manager.update_category(3, "Rings", "Bagues"))
        self.assertEqual(manager.get_all_categories(), [{"id": 3, "name": "Ring"}])
        self.assertEqual(update_conn.cursor_instance.executed[0][1], ("Rings", "Bagues", 3))
        self.assertIn("ORDER BY name ASC", list_cursor.executed[0][0])

    def test_storage_update_unused_delete_and_readers(self):
        update_conn = FakeConnection(ScriptedCursor())
        delete_cursor = ScriptedCursor(responses=[(0,), []])
        list_cursor = ScriptedCursor(responses=[[{"id": 4, "name": "Shelf"}]])
        by_id_cursor = ScriptedCursor(responses=[{"id": 4, "name": "Shelf"}])
        manager = StorageLocationManager(
            FakeDB(update_conn, FakeConnection(delete_cursor), FakeConnection(list_cursor), FakeConnection(by_id_cursor))
        )

        self.assertTrue(manager.update_location(4, "Shelf"))
        self.assertTrue(manager.delete_location(4))
        self.assertEqual(manager.get_all_locations()[0]["name"], "Shelf")
        self.assertEqual(manager.get_location_by_id(4)["id"], 4)
        self.assertEqual(update_conn.cursor_instance.executed[0][1], ("Shelf", 4))
        self.assertEqual(delete_cursor.executed[1][1], (4,))

    def test_metal_update_unused_delete_and_lookup(self):
        update_conn = FakeConnection(ScriptedCursor())
        delete_cursor = ScriptedCursor(responses=[(0,), []])
        lookup_cursor = ScriptedCursor(responses=[{"id": 6, "metal_category": "SILVER"}])
        manager = MetalTypeManager(
            FakeDB(update_conn, FakeConnection(delete_cursor), FakeConnection(lookup_cursor))
        )

        self.assertTrue(manager.update_metal_type(6, "Argent", 925, "SILVER", "silver", "Arg"))
        self.assertTrue(manager.delete_metal_type(6))
        self.assertEqual(manager.get_metal_type_by_id(6)["metal_category"], "SILVER")
        self.assertEqual(update_conn.cursor_instance.executed[0][1], ("Argent", 925, "SILVER", "silver", "Arg", 6))
        self.assertEqual(delete_cursor.executed[1][1], (6,))

    def test_currency_update_readers_and_base_reset(self):
        update_cursor = ScriptedCursor()
        list_cursor = ScriptedCursor(responses=[[{"id": 1, "code": "DZD"}]])
        by_id_cursor = ScriptedCursor(responses=[{"id": 4, "code": "EUR"}])
        manager = currency_manager_without_seed(
            FakeDB(FakeConnection(update_cursor), FakeConnection(list_cursor), FakeConnection(by_id_cursor))
        )

        self.assertTrue(manager.update_currency(4, "Euro", "EUR", 260, True))
        self.assertEqual(manager.get_all_currencies()[0]["code"], "DZD")
        self.assertEqual(manager.get_currency_by_id(4)["code"], "EUR")
        self.assertIn("SET is_base = FALSE", update_cursor.executed[0][0])
        self.assertEqual(update_cursor.executed[1][1], ("Euro", "EUR", 260, True, 4))


class SaleItemRefundExtendedTests(unittest.TestCase):
    def test_paid_item_return_issues_money_and_gold_refunds_to_customer_wallet(self):
        cursor = ScriptedCursor(
            responses=[
                {"sale_id": 10, "inventory_id": 11, "sold_price": 100, "sold_weight": 2, "cost_price": 40},
                {"weight": 2, "selling_price": 100},
                [],
                [],
                {
                    "client_id": 2,
                    "total_amount": 100,
                    "final_amount": 80,
                    "paid_amount": 80,
                    "total_weight": 2,
                    "paid_weight": 2,
                    "remaining_weight": 0,
                    "total_cost": 40,
                    "total_facon": 80,
                },
                [],
                {"location_id": 4, "currency_id": 1, "session_id": 5},
                {"id": 6},
                [],
                [],
                {"id": 4},
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = SaleItemManager(FakeDB(conn))

        ok, _message = manager.return_single_item(3)

        self.assertTrue(ok)
        self.assertEqual(cursor.executed[5][1][5:9], (0.0, 0.0, 0.0, "Unpaid"))
        self.assertEqual(cursor.executed[8][1][2], -80.0)
        self.assertEqual(cursor.executed[9][1][2], 80.0)
        self.assertEqual(cursor.executed[11][1][2], -2.0)
        self.assertEqual(cursor.executed[12][1][2], 2.0)
        self.assertEqual(conn.commits, 1)

    def test_invoice_status_and_latest_sale_id_use_requested_identifiers(self):
        status_cursor = ScriptedCursor(responses=[[{"inventory_id": 8, "remaining_weight": 1}]])
        latest_cursor = ScriptedCursor(responses=[{"sale_id": 22}])
        manager = SaleItemManager(FakeDB(FakeConnection(status_cursor), FakeConnection(latest_cursor)))

        self.assertEqual(manager.get_invoice_items_status(9)[0]["remaining_weight"], 1)
        self.assertEqual(manager.get_latest_sale_id_for_item(8), 22)
        self.assertEqual(status_cursor.executed[0][1], (9,))
        self.assertEqual(latest_cursor.executed[0][1], (8,))

    def test_item_debt_returns_none_when_inventory_has_no_sale(self):
        manager = SaleItemManager(FakeDB(FakeConnection(ScriptedCursor(responses=[None]))))
        self.assertIsNone(manager.get_item_debt_details(20))

    def test_delivery_check_raises_when_sale_item_is_missing(self):
        manager = SaleItemManager(FakeDB(FakeConnection(ScriptedCursor(responses=[None]))))
        with self.assertRaises(ValueError):
            manager.check_and_deliver_item(99)


class ArtisanSettlementSafetyTests(unittest.TestCase):
    def test_cash_payment_records_debit_and_negative_cashbox_movement(self):
        cursor = ScriptedCursor(responses=[(1, 1.0), [], []], lastrowid=31)
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        success, _message = manager.process_multi_mode_settlement(
            4,
            {
                "items": [{"mode": "MONEY", "source_id": 1, "source_name": "DZD", "value": 125}],
                "coffre_id": 2,
                "apply_to_coffre": True,
                "is_purchase": False,
            },
            user_id=7,
            artisan_compatibility=True,
        )

        self.assertTrue(success)
        ledger_params = cursor.executed[1][1]
        cash_params = cursor.executed[2][1]
        self.assertEqual(ledger_params[1], "PAYMENT_CASH")
        self.assertEqual(ledger_params[6:8], (125.0, 0.0))
        self.assertEqual(cash_params[0:4], (2, 1, -125.0, "SUPPLIER_PAYMENT"))
        self.assertEqual(conn.commits, 1)

    def test_nonpositive_settlement_is_rejected_before_any_query_or_insert(self):
        for value in (0, -1, float("nan")):
            with self.subTest(value=value):
                cursor = ScriptedCursor()
                conn = FakeConnection(cursor)
                manager = SupplierManager(FakeDB(conn))

                success, _message = manager.process_multi_mode_settlement(
                    4,
                    {"items": [{"mode": "MONEY", "source_id": 1, "value": value}]},
                    user_id=7,
                    artisan_compatibility=True,
                )

                self.assertFalse(success)
                self.assertEqual(cursor.executed, [])
                self.assertEqual(conn.commits, 0)

    def test_invalid_second_settlement_item_prevents_first_item_write(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        success, _message = manager.process_multi_mode_settlement(
            4,
            {
                "items": [
                    {"mode": "MONEY", "source_id": 1, "value": 50},
                    {"mode": "METAL", "source_id": 4, "source_name": "OR", "value": 0},
                ]
            },
            user_id=7,
            artisan_compatibility=True,
        )

        self.assertFalse(success)
        self.assertEqual(cursor.executed, [])
        self.assertEqual(conn.commits, 0)

    def test_cashbox_write_failure_rolls_back_artisan_settlement(self):
        cursor = ScriptedCursor(responses=[(1, 1.0), [], RuntimeError("cash write failed")])
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))

        success, message = manager.process_multi_mode_settlement(
            4,
            {
                "items": [{"mode": "MONEY", "source_id": 1, "source_name": "DZD", "value": 50}],
                "coffre_id": 2,
                "apply_to_coffre": True,
                "is_purchase": False,
            },
            user_id=7,
            artisan_compatibility=True,
        )

        self.assertFalse(success)
        self.assertIn("cash write failed", message)
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)


if __name__ == "__main__":
    unittest.main()
