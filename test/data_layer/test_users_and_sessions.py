import hashlib
import unittest

from database.session_manager import SessionManager
from database.user_manager import UserManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class UserPersistenceExtendedTests(unittest.TestCase):
    def test_authenticate_returns_none_for_unknown_user(self):
        manager = UserManager(FakeDB(FakeConnection(ScriptedCursor(responses=[None]))))
        self.assertIsNone(manager.authenticate("missing", "pw"))

    def test_add_user_persists_selected_permissions_with_hashed_password(self):
        cursor = ScriptedCursor(lastrowid=14)
        conn = FakeConnection(cursor)
        manager = UserManager(FakeDB(conn))

        self.assertEqual(
            manager.add_user("clerk", "secret", "Counter Clerk", "Sales", '["nav_sales"]'),
            14,
        )
        self.assertEqual(
            cursor.executed[0][1],
            (
                "clerk",
                hashlib.sha256("secret".encode()).hexdigest(),
                "Counter Clerk",
                "Sales",
                '["nav_sales"]',
            ),
        )
        self.assertEqual(conn.commits, 1)

    def test_update_user_persists_active_flag_as_integer(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = UserManager(FakeDB(conn))

        self.assertTrue(manager.update_user(4, "Aya", "Manager", False))
        self.assertEqual(cursor.executed[0][1], ("Aya", "Manager", 0, 4))
        self.assertEqual(conn.commits, 1)

    def test_update_permissions_persists_json_payload(self):
        cursor = ScriptedCursor()
        manager = UserManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_permissions(4, '["sales"]'))
        self.assertEqual(cursor.executed[0][1], ('["sales"]', 4))

    def test_change_password_stores_sha256_hash(self):
        cursor = ScriptedCursor()
        manager = UserManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.change_password(3, "new-pass"))
        expected = hashlib.sha256("new-pass".encode()).hexdigest()
        self.assertEqual(cursor.executed[0][1], (expected, 3))

    def test_delete_user_commits_selected_identifier(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = UserManager(FakeDB(conn))
        self.assertTrue(manager.delete_user(6))
        self.assertEqual(cursor.executed[0][1], (6,))
        self.assertEqual(conn.commits, 1)

    def test_user_readers_normalize_permissions_and_apply_lookup_values(self):
        users_cursor = ScriptedCursor(responses=[[{"id": 1, "permissions": None}, {"id": 2, "permissions": "[]"}]])
        id_cursor = ScriptedCursor(responses=[{"id": 3, "permissions": None}])
        name_cursor = ScriptedCursor(responses=[{"id": 4, "username": "aya"}])
        manager = UserManager(
            FakeDB(FakeConnection(users_cursor), FakeConnection(id_cursor), FakeConnection(name_cursor))
        )

        self.assertEqual(manager.get_all_users()[0]["permissions"], "[]")
        self.assertEqual(manager.get_user_by_id(3)["permissions"], "[]")
        self.assertEqual(manager.get_user_by_username("aya")["id"], 4)
        self.assertEqual(id_cursor.executed[0][1], (3,))
        self.assertEqual(name_cursor.executed[0][1], ("aya",))


class SessionReadAndBalanceExtendedTests(unittest.TestCase):
    def test_last_closed_balance_returns_zero_without_previous_session(self):
        manager = SessionManager(FakeDB(FakeConnection(ScriptedCursor(responses=[None]))))
        self.assertEqual(manager.get_last_closed_session_balance(2), 0.0)

    def test_expected_currency_totals_group_transaction_values(self):
        cursor = ScriptedCursor(responses=[[(1, 80), (4, 2.5)]])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_session_expected_totals(7), {1: 80.0, 4: 2.5})
        self.assertEqual(cursor.executed[0][1], (7,))

    def test_active_session_by_user_and_all_sessions_return_selected_rows(self):
        user_cursor = ScriptedCursor(responses=[{"id": 9, "location_name": "Desk"}])
        all_cursor = ScriptedCursor(responses=[[{"id": 9}, {"id": 10}]])
        manager = SessionManager(FakeDB(FakeConnection(user_cursor), FakeConnection(all_cursor)))

        self.assertEqual(manager.get_active_session_by_user(4)["id"], 9)
        self.assertEqual(manager.get_all_active_sessions(), [{"id": 9}, {"id": 10}])
        self.assertEqual(user_cursor.executed[0][1], (4,))

    def test_last_session_any_status_returns_latest_location_session(self):
        cursor = ScriptedCursor(responses=[{"id": 22, "status": "CLOSED"}])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_last_session_any_status(5)["id"], 22)
        self.assertEqual(cursor.executed[0][1], (5,))

    def test_expected_balance_defaults_missing_opening_and_transactions_to_zero(self):
        cursor = ScriptedCursor(responses=[None, (None,)])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.calculate_expected_balance(3), 0.0)

    def test_session_history_can_query_without_optional_filters(self):
        cursor = ScriptedCursor(responses=[[{"id": 3}]])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_session_history(limit=7), [{"id": 3}])
        query, params = cursor.executed[0]
        self.assertNotIn("rs.location_id = %s", query)
        self.assertEqual(params, (7,))


if __name__ == "__main__":
    unittest.main()
