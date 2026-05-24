import hashlib
import unittest
from unittest.mock import Mock, patch

from database.cash_box_manager import CashBoxManager
from database.treasury_metals_manager import TreasuryMetalsManager
from database.user_manager import UserManager
from tests.support import FakeConnection, FakeDB, ScriptedCursor

try:
    from ui import deferred_loading
except ImportError:
    deferred_loading = None


class UserManagerTests(unittest.TestCase):
    def test_password_hash_is_sha256(self):
        manager = UserManager(FakeDB())
        expected = hashlib.sha256("password".encode()).hexdigest()
        self.assertEqual(manager._hash_password("password"), expected)

    def test_authenticate_returns_active_user_and_normalizes_empty_permissions(self):
        row = {"id": 1, "username": "admin", "is_active": True, "permissions": None}
        cursor = ScriptedCursor(responses=[row])
        manager = UserManager(FakeDB(FakeConnection(cursor)))
        user = manager.authenticate("admin", "pass")
        self.assertEqual(user["permissions"], "[]")
        self.assertEqual(cursor.executed[0][1][0], "admin")

    def test_authenticate_rejects_disabled_user(self):
        cursor = ScriptedCursor(responses=[{"id": 1, "username": "old", "is_active": False}])
        manager = UserManager(FakeDB(FakeConnection(cursor)))
        self.assertIsNone(manager.authenticate("old", "pass"))

    def test_add_user_hashes_password_and_defaults_permissions(self):
        cursor = ScriptedCursor(lastrowid=13)
        manager = UserManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_user("new", "pw", "New User", "Sales"), 13)
        params = cursor.executed[0][1]
        self.assertEqual(params[0], "new")
        self.assertEqual(params[1], hashlib.sha256("pw".encode()).hexdigest())
        self.assertEqual(params[4], "[]")

    def test_get_user_permissions_accepts_json_list_and_rejects_invalid_values(self):
        manager = UserManager(FakeDB())
        self.assertEqual(manager.get_user_permissions({"permissions": '["nav_sales"]'}), ["nav_sales"])
        self.assertEqual(manager.get_user_permissions({"permissions": ["nav_sales"]}), ["nav_sales"])
        with self.assertLogs(level="ERROR"):
            self.assertEqual(manager.get_user_permissions({"permissions": "{bad"}), [])
        self.assertEqual(manager.get_user_permissions(None), [])

    def test_verify_admin_password_requires_matching_active_admin(self):
        yes_cursor = ScriptedCursor(responses=[(7,)])
        manager = UserManager(FakeDB(FakeConnection(yes_cursor)))
        self.assertTrue(manager.verify_admin_password("admin"))
        no_cursor = ScriptedCursor(responses=[None])
        manager = UserManager(FakeDB(FakeConnection(no_cursor)))
        self.assertFalse(manager.verify_admin_password("admin"))


class CashBoxManagerTests(unittest.TestCase):
    def test_daily_summary_returns_in_out_and_net(self):
        cursor = ScriptedCursor(responses=[{"total_in": 500, "total_out": -125}])
        manager = CashBoxManager(FakeDB(FakeConnection(cursor)))
        summary = manager.get_daily_summary("2026-05-24", location_id=2)
        self.assertEqual(summary, {"total_in": 500.0, "total_out": 125.0, "net": 375.0})
        self.assertEqual(cursor.executed[0][1], ("2026-05-24", 1, 2))

    def test_register_helpers_apply_correct_signs(self):
        manager = CashBoxManager(FakeDB())
        manager.add_transaction = Mock(return_value=10)
        manager.register_sale(2, 1, -90, 4, client_id=8)
        self.assertEqual(manager.add_transaction.call_args.args[2], 90)
        self.assertEqual(manager.add_transaction.call_args.args[3], "SALE")
        manager.register_expense(2, 1, 40, "Rent", 7)
        self.assertEqual(manager.add_transaction.call_args.args[2], -40)
        manager.register_supplier_payment(2, 1, 33, "Gold Co", 12)
        self.assertEqual(manager.add_transaction.call_args.args[2], -33)

    def test_transfer_funds_rejects_nonpositive_amount(self):
        manager = CashBoxManager(FakeDB())
        self.assertFalse(manager.transfer_funds(1, 2, 1, 0, "none", 3))
        self.assertFalse(manager.transfer_funds(1, 2, 1, -1, "none", 3))

    def test_transfer_funds_writes_balanced_entries_and_links_them(self):
        cursor = ScriptedCursor(lastrowid=30)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))
        self.assertTrue(manager.transfer_funds(1, 2, 1, 60, "transfer", 3))
        self.assertEqual(cursor.executed[0][1][2], -60)
        self.assertEqual(cursor.executed[1][1][2], 60)
        self.assertEqual(cursor.executed[2][1], (30, 30))
        self.assertEqual(conn.commits, 1)


class TreasuryMetalsManagerTests(unittest.TestCase):
    def test_add_metal_inserts_available_piece(self):
        cursor = ScriptedCursor(lastrowid=15)
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(cursor)))
        success, metal_id = manager.add_metal(1, 4, 10, 0.2, 750, True, "bar", 3)
        self.assertTrue(success)
        self.assertEqual(metal_id, "15")
        self.assertEqual(cursor.executed[0][1], (1, 4, 10, 0.2, 750, True, "bar", 3))

    def test_consume_metal_only_consumes_available_piece(self):
        available_cursor = ScriptedCursor(responses=[("AVAILABLE",)])
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(available_cursor)))
        self.assertTrue(manager.consume_metal(5)[0])
        self.assertEqual(available_cursor.executed[1][1], (5,))

        used_cursor = ScriptedCursor(responses=[("CONSUMED",)])
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(used_cursor)))
        self.assertFalse(manager.consume_metal(5)[0])
        self.assertEqual(len(used_cursor.executed), 1)

    def test_transfer_and_assay_fail_when_no_available_piece_is_updated(self):
        transfer_cursor = ScriptedCursor(rowcount=0)
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(transfer_cursor)))
        self.assertFalse(manager.transfer_metal(5, 2)[0])

        assay_cursor = ScriptedCursor(rowcount=0)
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(assay_cursor)))
        self.assertFalse(manager.update_assay_status(5, 875, 9.8, 0.2)[0])


@unittest.skipIf(deferred_loading is None, "PySide6 is not installed.")
class DeferredLoadingTests(unittest.TestCase):
    class Widget:
        def __init__(self, visible=True):
            self.properties = {}
            self.visible = visible

        def setProperty(self, key, value):
            self.properties[key] = value

        def property(self, key):
            return self.properties.get(key)

        def objectName(self):
            return "widget"

        def isVisible(self):
            return self.visible

    def test_defer_initial_load_sets_pending_flag_and_schedules_callback(self):
        widget = self.Widget()
        callback = Mock()
        with patch.object(deferred_loading.QTimer, "singleShot") as timer:
            deferred_loading.defer_initial_load(widget, callback, -5)
        self.assertTrue(deferred_loading.has_deferred_initial_load(widget))
        self.assertEqual(timer.call_args.args[0], 0)

    def test_deferred_load_runs_only_when_widget_is_visible(self):
        callback = Mock()
        visible = self.Widget(True)
        visible.setProperty(deferred_loading.DEFERRED_INITIAL_LOAD_PROP, True)
        deferred_loading._run_deferred_initial_load(visible, callback)
        callback.assert_called_once()
        self.assertFalse(deferred_loading.has_deferred_initial_load(visible))

        callback.reset_mock()
        deferred_loading._run_deferred_initial_load(self.Widget(False), callback)
        callback.assert_not_called()

    def test_none_widget_is_not_live(self):
        self.assertFalse(deferred_loading.is_live_widget(None))


if __name__ == "__main__":
    unittest.main()
