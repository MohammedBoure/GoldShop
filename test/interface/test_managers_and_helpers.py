import hashlib
import unittest
from unittest.mock import Mock, patch

from database.cash_box_manager import CashBoxManager
from database.treasury_metals_manager import TreasuryMetalsManager
from database.user_manager import UserManager
from test.support import FakeConnection, FakeDB, ScriptedCursor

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
    def test_add_transaction_keeps_client_and_related_document_links(self):
        cursor = ScriptedCursor(lastrowid=22)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        trans_id = manager.add_transaction(
            2, 1, 150, "DEBT_PAYMENT", "Aya",
            session_id=3, related_sale_id=5, related_payment_id=6,
            related_expense_id=7, related_supplier_transaction_id=8,
            transfer_related_id=9, client_id=10,
        )

        self.assertEqual(trans_id, 22)
        self.assertEqual(
            cursor.executed[0][1],
            (
                2, 1, 150, "DEBT_PAYMENT", "VERSEMENT_PRODUIT", "Aya",
                3, 5, 6, None, None, None, None, 7, 8, 9, 10,
            ),
        )
        self.assertEqual(conn.commits, 1)

    def test_add_transaction_can_link_new_versement_payment_without_numbering(self):
        cursor = ScriptedCursor(lastrowid=33)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        trans_id = manager.add_transaction(
            2, 1, 175, "VERSEMENT_PAYMENT", "Paiement versement",
            related_client_versement_id=11,
            related_client_versement_payment_id=12,
            client_id=10,
            client_operation_type="VERSEMENT_PRODUIT",
        )

        self.assertEqual(trans_id, 33)
        self.assertEqual(cursor.executed[0][1][9], 11)
        self.assertEqual(cursor.executed[0][1][10], 12)
        self.assertEqual(len(cursor.executed), 1)
        self.assertNotIn("ClientVersementDocumentSequence", cursor.executed[0][0])

    def test_add_transaction_classifies_sales_without_numbering_side_effects(self):
        cursor = ScriptedCursor(lastrowid=23)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        trans_id = manager.add_transaction(
            2, 1, 90, "SALE", "Vente #4",
            session_id=3, related_sale_id=4, client_id=8,
        )

        self.assertEqual(trans_id, 23)
        self.assertEqual(cursor.executed[0][1][4], "FACTURE_VENTE")
        self.assertEqual(cursor.executed[0][1][5], "Vente #4")
        self.assertEqual(len(cursor.executed), 1)
        self.assertNotIn("VersementOperations", cursor.executed[0][0])
        self.assertNotIn("ClientVersementReceiptSequence", cursor.executed[0][0])

    def test_add_transaction_keeps_free_and_credit_document_types_separate(self):
        cursor = ScriptedCursor(lastrowid=24)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        manager.add_transaction(
            2, 1, 50, "PAYMENT", "Versement libre",
            related_payment_id=7, client_id=8,
            client_operation_type="VERSEMENT_LIBRE",
        )
        manager.add_transaction(
            2, 1, 60, "FREE_DEPOSIT", "Versement libre direct",
            related_payment_id=8, client_id=8,
        )
        manager.add_transaction(
            2, 1, 25, "CREDIT_CLIENT", "Credit client",
            related_sale_id=9, client_id=8,
        )
        manager.add_transaction(2, 1, 10, "DEPOSIT", "Depot manuel", client_id=8)

        self.assertEqual(cursor.executed[0][1][4], "VERSEMENT_LIBRE")
        self.assertEqual(cursor.executed[1][1][4], "VERSEMENT_LIBRE")
        self.assertEqual(cursor.executed[2][1][4], "CREDIT_CLIENT")
        self.assertIsNone(cursor.executed[3][1][4])

    def test_balance_wrapper_reads_selected_location_and_currency(self):
        cursor = ScriptedCursor(responses=[(415.5,)])
        manager = CashBoxManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_current_balance(7, 4), 415.5)
        self.assertEqual(cursor.executed[0][1], (7, 4))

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

    def test_history_filters_dates_and_location_and_marks_direction(self):
        cursor = ScriptedCursor(responses=[[{"amount": 10}, {"amount": -3}]])
        manager = CashBoxManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_transactions("2026-05-01", "2026-05-31", limit=25, location_id=2)

        self.assertEqual([row["type"] for row in rows], ["IN", "OUT"])
        self.assertEqual(cursor.executed[0][1], (2, "2026-05-01", "2026-05-31", 25))

    def test_treasury_status_aggregates_each_currency_for_each_location(self):
        cursor = ScriptedCursor(responses=[
            [{"id": 1, "name": "Safe", "type": "SAFE"}],
            [{"id": 1, "code": "DZD", "symbol": "DA"}, {"id": 4, "code": "OR", "symbol": "g"}],
            {"balance": 120},
            {"balance": 3.25},
        ])
        manager = CashBoxManager(FakeDB(FakeConnection(cursor)))

        rows = manager.get_treasury_status()

        self.assertEqual(rows[0]["balances"], {"DZD": 120.0, "OR": 3.25})
        self.assertEqual(cursor.executed[2][1], (1, 1))
        self.assertEqual(cursor.executed[3][1], (1, 4))

    def test_batch_transfer_commits_all_balanced_movements(self):
        cursor = ScriptedCursor(lastrowid=40)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        ok, message = manager.process_batch_transfer(
            [{"from_id": 1, "to_id": 2, "currency_id": 4, "amount": 6}],
            user_id=3,
            notes="stock",
        )

        self.assertTrue(ok)
        self.assertIn("succès", message)
        self.assertEqual(cursor.executed[0][1][2], -6.0)
        self.assertEqual(cursor.executed[1][1][2], 6.0)
        self.assertEqual(cursor.executed[2][1], (40, 40))
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)


class TreasuryMetalsManagerTests(unittest.TestCase):
    def test_add_metal_inserts_available_piece(self):
        cursor = ScriptedCursor(lastrowid=15)
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(cursor)))
        success, metal_id = manager.add_metal(1, 4, 10, 0.2, 750, True, "bar", 3)
        self.assertTrue(success)
        self.assertEqual(metal_id, "15")
        self.assertEqual(cursor.executed[0][1], (1, 4, 10, 0.2, 750, True, "bar", 3))

    def test_get_metals_accepts_location_currency_and_status_filters(self):
        rows = [{"id": 8, "status": "CONSUMED"}]
        cursor = ScriptedCursor(responses=[rows])
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.get_metals(2, 4, "consumed"), rows)

        query, params = cursor.executed[0]
        self.assertIn("m.location_id = %s", query)
        self.assertIn("m.currency_id = %s", query)
        self.assertIn("m.status = %s", query)
        self.assertEqual(params, (2, 4, "CONSUMED"))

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

    def test_available_metals_can_be_filtered_by_location_and_currency(self):
        cursor = ScriptedCursor(responses=[[{"id": 7, "currency_code": "OR"}]])
        manager = TreasuryMetalsManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_available_metals(2, 4)[0]["id"], 7)
        self.assertEqual(cursor.executed[0][1], (2, 4, "AVAILABLE"))

    def test_transfer_and_assay_success_commit_available_piece_updates(self):
        transfer_conn = FakeConnection(ScriptedCursor(rowcount=1))
        assay_conn = FakeConnection(ScriptedCursor(rowcount=1))
        manager = TreasuryMetalsManager(FakeDB(transfer_conn, assay_conn))

        self.assertTrue(manager.transfer_metal(5, 2)[0])
        self.assertTrue(manager.update_assay_status(5, 875, 9.8, 0.2)[0])
        self.assertEqual(transfer_conn.cursor_instance.executed[0][1], (2, 5))
        self.assertEqual(assay_conn.cursor_instance.executed[0][1], (875, 9.8, 0.2, 5))
        self.assertEqual(transfer_conn.commits, 1)
        self.assertEqual(assay_conn.commits, 1)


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
