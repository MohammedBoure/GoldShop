import unittest
from unittest.mock import Mock

from database.expense_manager import ExpenseManager
from database.reconciliation_manager import ReconciliationManager
from database.repair_manager import RepairManager
from database.reports_manager import ReportsManager
from database.session_manager import SessionManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class RepairManagerTests(unittest.TestCase):
    def test_add_repair_stores_initial_workshop_state(self):
        cursor = ScriptedCursor(lastrowid=18)
        conn = FakeConnection(cursor)
        manager = RepairManager(FakeDB(conn))
        repair_id = manager.add_repair("Aya", "Ring", "0500", "Polish", "bright", 3.2, 500)
        self.assertEqual(repair_id, 18)
        self.assertEqual(cursor.executed[0][1][:7], ("Aya", "0500", "Ring", "Polish", "bright", 3.2, 500))
        self.assertEqual(conn.commits, 1)

    def test_send_receive_and_deliver_transition_parameters(self):
        cursors = [ScriptedCursor(), ScriptedCursor(), ScriptedCursor()]
        manager = RepairManager(FakeDB(*(FakeConnection(cursor) for cursor in cursors)))
        self.assertTrue(manager.send_to_artisan(4, 9))
        self.assertTrue(manager.receive_from_artisan(4, 2.8, 120))
        self.assertTrue(manager.deliver_to_client(4))
        self.assertEqual(cursors[0].executed[0][1], (9, 4))
        self.assertEqual(cursors[1].executed[0][1], (2.8, 120, 4))
        self.assertEqual(cursors[2].executed[0][1], (4,))

    def test_active_count_and_date_filter_are_combined(self):
        cursor = ScriptedCursor(responses=[(7,)])
        manager = RepairManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_repairs_count("Active", "2026-05-01", "2026-05-31"), 7)
        query, params = cursor.executed[0]
        self.assertIn("NOT IN", query)
        self.assertEqual(params, ("2026-05-01", "2026-05-31"))

    def test_repair_listing_supports_status_and_pagination(self):
        cursor = ScriptedCursor(responses=[[{"id": 2}]])
        manager = RepairManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_all_repairs("Ready", limit=15, offset=30)
        self.assertEqual(rows, [{"id": 2}])
        self.assertEqual(cursor.executed[0][1], ("Ready", 15, 30))

    def test_statistics_calculate_profit_and_return_artisan_breakdown(self):
        artisans = [{"artisan_name": "Ali", "repairs_count": 2, "total_paid": 70}]
        cursor = ScriptedCursor(responses=[{"total_revenue": 250, "total_cost": 70}, artisans])
        manager = RepairManager(FakeDB(FakeConnection(cursor)))
        stats = manager.get_repair_statistics("2026-01-01", "2026-05-31")
        self.assertEqual(stats["net_profit"], 180.0)
        self.assertEqual(stats["artisan_breakdown"], artisans)
        self.assertEqual(cursor.executed[0][1], ("2026-01-01", "2026-05-31"))


class ExpenseManagerTests(unittest.TestCase):
    def test_add_expense_freezes_exchange_rate_and_records_log(self):
        cursor = ScriptedCursor(responses=[(2.5,), [], ("Transport",), []], lastrowid=19)
        conn = FakeConnection(cursor)
        manager = ExpenseManager(FakeDB(conn))
        expense_id = manager.add_expense(80, 4, "delivery", "BUSINESS", "Courier", 2, 3)
        self.assertEqual(expense_id, 19)
        self.assertEqual(cursor.executed[1][1], (80, 4, "delivery", "BUSINESS", "Courier", 2, 3, 2.5))
        self.assertIn("Transport", cursor.executed[3][1][0])
        self.assertEqual(conn.commits, 1)

    def test_update_expense_uses_latest_rate_for_updated_currency(self):
        cursor = ScriptedCursor(responses=[(1.75,), []])
        manager = ExpenseManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_expense(7, 12, 2, "new", "BUSINESS", None, 1, 6))
        self.assertEqual(cursor.executed[1][1], (12, 2, "new", "BUSINESS", None, 1, 6, 1.75, 7))

    def test_delete_expense_removes_cash_link_before_expense(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = ExpenseManager(FakeDB(conn))
        self.assertTrue(manager.delete_expense(12))
        self.assertIn("MoneyTransactions", cursor.executed[0][0])
        self.assertIn("Expenses", cursor.executed[1][0])
        self.assertEqual(conn.commits, 1)

    def test_expense_history_passes_all_filters_and_page(self):
        cursor = ScriptedCursor(responses=[[{"id": 1}]])
        manager = ExpenseManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_expenses_history("2026-01-01", "2026-01-31", "BUSINESS", 3, 4, 20, 40)
        self.assertEqual(rows, [{"id": 1}])
        self.assertEqual(cursor.executed[0][1], ("2026-01-01", "2026-01-31", "BUSINESS", 3, 4, 20, 40))

    def test_unique_categories_are_flat_strings(self):
        manager = ExpenseManager(FakeDB(FakeConnection(ScriptedCursor(responses=[[("Rent",), ("Tools",)]]))))
        self.assertEqual(manager.get_unique_categories(), ["Rent", "Tools"])


class ReportsManagerTests(unittest.TestCase):
    def test_daily_summary_returns_received_financial_totals(self):
        cursor = ScriptedCursor(
            responses=[
                {"count": 3, "total": 1250},
                {"total": 200},
                {"total": 900},
            ]
        )
        manager = ReportsManager(FakeDB(FakeConnection(cursor)))
        result = manager.get_daily_summary("2026-05-24")
        self.assertEqual(result, {
            "sales_count": 3,
            "sales_total": 1250.0,
            "expenses_total": 200.0,
            "payments_received": 900.0,
        })
        self.assertIn("COALESCE(source_type, 'NORMAL') = 'NORMAL'", cursor.executed[0][0])

    def test_custom_range_recognizes_income_and_cost_in_payment_ratio(self):
        breakdown = [{"category": "Rent", "amount_dzd": 40}]
        artisans = [{"artisan_name": "Ali", "total_paid": 10}]
        cursor = ScriptedCursor(
            responses=[
                [
                    {"final_amount": 100, "paid_amount": 50, "total_cost": 60},
                    {"final_amount": 80, "paid_amount": 100, "total_cost": 20},
                ],
                {"total": 40},
                breakdown,
                artisans,
            ]
        )
        manager = ReportsManager(FakeDB(FakeConnection(cursor)))
        summary = manager.get_custom_range_summary("2026-01-01", "2026-01-31")
        self.assertEqual(summary["sales_total"], 130.0)
        self.assertEqual(summary["cogs_total"], 50.0)
        self.assertEqual(summary["expenses_total"], 40.0)
        self.assertEqual(summary["expenses_breakdown"], breakdown)
        self.assertIn("COALESCE(source_type, 'NORMAL') = 'NORMAL'", cursor.executed[0][0])

    def test_monthly_summary_does_not_recognize_negative_paid_sales(self):
        cursor = ScriptedCursor(
            responses=[
                [{"final_amount": 100, "paid_amount": -10, "total_cost": 60}],
                {"total": 5},
                [],
                [],
            ]
        )
        manager = ReportsManager(FakeDB(FakeConnection(cursor)))
        summary = manager.get_monthly_summary(2026, 5)
        self.assertEqual(summary["sales_total"], 0.0)
        self.assertEqual(summary["cogs_total"], 0.0)
        self.assertEqual(cursor.executed[0][1], (5, 2026))
        self.assertIn("COALESCE(source_type, 'NORMAL') = 'NORMAL'", cursor.executed[0][0])

    def test_sales_trend_excludes_legacy_credit_sales(self):
        cursor = ScriptedCursor(responses=[[{"day": "2026-05-24", "total": 90}]])
        manager = ReportsManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.get_sales_trend(7), [{"day": "2026-05-24", "total": 90}])

        self.assertIn("COALESCE(source_type, 'NORMAL') = 'NORMAL'", cursor.executed[0][0])

    def test_top_selling_items_passes_limit_to_query(self):
        cursor = ScriptedCursor(responses=[[{"category_name": "Rings"}]])
        manager = ReportsManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_top_selling_items(8), [{"category_name": "Rings"}])
        self.assertEqual(cursor.executed[0][1], (8,))


class ReconciliationManagerTests(unittest.TestCase):
    def test_discrepancy_query_can_filter_problems_and_dates(self):
        cursor = ScriptedCursor(responses=[[{"id": 1, "difference": -5}]])
        manager = ReconciliationManager(FakeDB(FakeConnection(cursor)))
        result = manager.get_discrepancies("2026-05-01", "2026-05-31", True)
        self.assertEqual(result[0]["difference"], -5)
        self.assertIn("sr.difference != 0", cursor.executed[0][0])
        self.assertEqual(cursor.executed[0][1], ("2026-05-01", "2026-05-31"))

    def test_total_shortage_returns_negative_balance(self):
        manager = ReconciliationManager(FakeDB(FakeConnection(ScriptedCursor(responses=[(-88.5,)]))))
        self.assertEqual(manager.get_total_shortage_by_user(4, 1), -88.5)

    def test_session_details_uses_selected_session(self):
        cursor = ScriptedCursor(responses=[[{"difference": 0}]])
        manager = ReconciliationManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_session_details(31), [{"difference": 0}])
        self.assertEqual(cursor.executed[0][1], (31,))

    def test_discrepancy_listing_can_include_balanced_sessions_without_dates(self):
        cursor = ScriptedCursor(responses=[[{"difference": 0}]])
        manager = ReconciliationManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_discrepancies(only_problems=False), [{"difference": 0}])
        query, params = cursor.executed[0]
        self.assertNotIn("sr.difference != 0", query)
        self.assertEqual(params, ())


class SessionManagerTests(unittest.TestCase):
    def test_active_session_and_open_state_use_selected_register(self):
        first = ScriptedCursor(responses=[{"id": 8, "status": "OPEN"}])
        second = ScriptedCursor(responses=[None])
        manager = SessionManager(FakeDB(FakeConnection(first), FakeConnection(second)))

        self.assertEqual(manager.get_active_session(3)["id"], 8)
        self.assertFalse(manager.is_register_open(4))
        self.assertEqual(first.executed[0][1], (3,))
        self.assertEqual(second.executed[0][1], (4,))

    def test_last_closed_session_balance_reads_counted_dzd_value(self):
        cursor = ScriptedCursor(responses=[{"id": 12}, {"counted_amount": 325}])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_last_closed_session_balance(2), 325.0)
        self.assertEqual(cursor.executed[1][1], (12,))

    def test_expected_balance_includes_opening_amount_and_transactions(self):
        cursor = ScriptedCursor(responses=[(100,), (55.5,)])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.calculate_expected_balance(7), 155.5)

    def test_open_session_creates_new_session_for_user(self):
        cursor = ScriptedCursor(responses=[None, []], lastrowid=22)
        conn = FakeConnection(cursor)
        manager = SessionManager(FakeDB(conn))
        self.assertEqual(manager.open_session(3, 9, 100, "start"), 22)
        self.assertEqual(cursor.executed[1][1], (3, 9, 100, "start"))
        self.assertEqual(conn.commits, 1)

    def test_open_session_rejects_second_active_shift_for_same_user(self):
        manager = SessionManager(FakeDB(FakeConnection(ScriptedCursor(responses=[(6,)]))))
        with self.assertRaises(ValueError):
            manager.open_session(3, 9, 100)

    def test_close_session_writes_expected_and_counted_reconciliation(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SessionManager(FakeDB(conn))
        manager.calculate_expected_balance = lambda _session_id: 125.0
        self.assertTrue(manager.close_session_with_reconciliation(7, 9, 120, "closed"))
        self.assertEqual(cursor.executed[0][1], ("closed", 7))
        self.assertEqual(cursor.executed[1][1], (7, 125.0, 120))
        self.assertEqual(conn.commits, 1)

    def test_multi_currency_expected_totals_add_opening_dzd(self):
        cursor = ScriptedCursor(responses=[(100,), [(1, 25), (4, 2.5)]])
        manager = SessionManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_session_expected_totals_all_currencies(3), {1: 125.0, 4: 2.5})

    def test_session_history_and_reconciliation_details_apply_identifiers(self):
        history_cursor = ScriptedCursor(responses=[[{"id": 1}]])
        details_cursor = ScriptedCursor(responses=[[{"currency_code": "DZD"}]])
        manager = SessionManager(FakeDB(FakeConnection(history_cursor), FakeConnection(details_cursor)))

        self.assertEqual(manager.get_session_history(2, 9, 15), [{"id": 1}])
        self.assertEqual(manager.get_last_reconciliation_details(1), [{"currency_code": "DZD"}])
        self.assertEqual(history_cursor.executed[0][1], (2, 9, 15))
        self.assertEqual(details_cursor.executed[0][1], (1,))

    def test_single_currency_audit_records_calculated_expected_amount(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SessionManager(FakeDB(conn))
        manager.calculate_expected_balance = Mock(return_value=155.5)

        self.assertTrue(manager.perform_audit(4, 7, 150, "checked"))
        self.assertEqual(cursor.executed[0][1], (4, 7, 155.5, 150, "checked"))
        self.assertEqual(conn.commits, 1)

    def test_multi_currency_audit_records_expected_and_unexpected_counts(self):
        cursor = ScriptedCursor(lastrowid=31)
        conn = FakeConnection(cursor)
        manager = SessionManager(FakeDB(conn))
        manager.get_session_expected_totals_all_currencies = Mock(return_value={1: 100, 4: 2})

        self.assertTrue(manager.perform_multi_currency_audit(6, 8, {1: 90, 5: 3}, "audit"))
        self.assertEqual(cursor.executed[0][1], (6, 8, "audit"))
        detail_params = {entry[1] for entry in cursor.executed[1:]}
        self.assertEqual(detail_params, {(31, 1, 100, 90), (31, 4, 2, 0.0), (31, 5, 0.0, 3)})
        self.assertEqual(conn.commits, 1)

    def test_multi_currency_close_records_union_of_expected_and_counted_assets(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = SessionManager(FakeDB(conn))
        manager.get_session_expected_totals_all_currencies = Mock(return_value={1: 250, 4: 5})

        self.assertTrue(manager.close_session_multi_currency(9, 2, {1: 240, 5: 1}, "close"))
        self.assertEqual(cursor.executed[0][1], ("close", 9))
        reconciliation_params = {entry[1] for entry in cursor.executed[1:]}
        self.assertEqual(
            reconciliation_params,
            {(9, 1, 250, 240), (9, 4, 5, 0.0), (9, 5, 0.0, 1)},
        )
        self.assertEqual(conn.commits, 1)


if __name__ == "__main__":
    unittest.main()
