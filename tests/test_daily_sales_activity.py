import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from tests.support import FakeConnection, FakeDB, ScriptedCursor
from ui.widgets.sales.sales.daily_sales_actions import DailySalesActions


class DailySalesActivityTests(unittest.TestCase):
    def test_activity_query_uses_datetime_range_search_and_pagination(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "id": 9,
                    "original_sale_in_range": 0,
                    "period_paid_amount": 15,
                    "period_cash_amount": 0,
                    "activity_date": "2026-05-24 10:05:00",
                    "sale_date": "2026-05-01 12:00:00",
                    "paid_amount": 0,
                }
            ]]
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        rows = actions._fetch_sales_activity(
            "2026-05-24 08:00:00",
            "2026-05-24 18:30:00",
            client_filter="Aya",
            limit=51,
            offset=50,
        )

        query, params = cursor.executed[0]
        self.assertNotIn("DATE(s.sale_date)", query)
        self.assertNotIn("DATE(payment_date)", query)
        self.assertNotIn("DATE(transaction_date)", query)
        self.assertIn("COALESCE(c.name, 'Passager') LIKE %s", query)
        self.assertIn("LIMIT %s OFFSET %s", query)
        self.assertEqual(params[-3:], ("%Aya%", 51, 50))
        self.assertTrue(rows[0]["is_payment_activity"])
        self.assertEqual(rows[0]["display_paid_amount"], 15)

    def test_activity_query_clamps_excessive_page_size_and_negative_offset(self):
        cursor = ScriptedCursor(responses=[[]])
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        actions._fetch_sales_activity(
            "2026-05-01 00:00:00",
            "2026-05-24 23:59:59",
            limit=5000,
            offset=-10,
        )

        _query, params = cursor.executed[0]
        self.assertEqual(params[-2:], (501, 0))

    def test_fallback_activity_rows_are_filtered_and_paginated(self):
        sales = SimpleNamespace(
            db=None,
            get_all_sales=Mock(return_value=[
                {"id": 1, "client_name": "Aya"},
                {"id": 2, "client_name": "Aya Ben"},
                {"id": 3, "client_name": "Lina"},
            ]),
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=sales, db=None)

        rows = actions._fetch_sales_activity(
            "2026-05-01 07:00:00",
            "2026-05-24 20:00:00",
            client_filter="aya",
            limit=1,
            offset=1,
        )

        sales.get_all_sales.assert_called_once_with(
            start_date="2026-05-01",
            end_date="2026-05-24",
        )
        self.assertEqual(rows, [{"id": 2, "client_name": "Aya Ben"}])

    def test_database_failure_uses_the_bounded_fallback_path(self):
        cursor = ScriptedCursor(responses=[RuntimeError("offline")])
        sales = SimpleNamespace(
            db=FakeDB(FakeConnection(cursor)),
            get_all_sales=Mock(return_value=[
                {"id": 1, "client_name": "Aya"},
                {"id": 2, "client_name": "Aya"},
            ]),
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=sales)

        with self.assertLogs("JEWELLERY_SYS", level="ERROR"):
            rows = actions._fetch_sales_activity(
                "2026-05-01 00:00:00",
                "2026-05-24 23:59:59",
                client_filter="Aya",
                limit=1,
                offset=1,
            )

        self.assertEqual(rows, [{"id": 2, "client_name": "Aya"}])

    def test_next_page_replaces_rows_and_uses_new_offset(self):
        class Value:
            def __init__(self, text):
                self.text = text

            def toString(self, _format):
                return self.text

        class Text:
            def text(self):
                return ""

        class Button:
            def setEnabled(self, _enabled):
                pass

        class Label:
            def setText(self, text):
                self.value = text

        class Table:
            def __init__(self):
                self.rows = 0

            def setUpdatesEnabled(self, _enabled):
                pass

            def setRowCount(self, rows):
                self.rows = rows

            def setRowHeight(self, _row, _height):
                pass

            def scrollToTop(self):
                pass

        class Harness(DailySalesActions):
            def __init__(self):
                self.period_start = Value("2026-05-01 00:00:00")
                self.period_end = Value("2026-05-24 23:59:59")
                self.search_client = Text()
                self.btn_previous_page = Button()
                self.btn_next_page = Button()
                self.lbl_results = Label()
                self.table = Table()
                self.page_size = 2
                self.current_page = 0
                self.has_next_sales_page = True
                self.is_loading_sales = False
                self.calls = []

            def _fetch_sales_activity(self, **kwargs):
                self.calls.append(kwargs)
                if kwargs["offset"] == 0:
                    return [{"id": 1}, {"id": 2}, {"id": 3}]
                return [{"id": 3}]

            def _fill_row(self, _row, _sale, _client_name):
                pass

        actions = Harness()
        actions.load_sales()
        actions.load_next_sales_page()

        self.assertEqual(actions.calls[0]["offset"], 0)
        self.assertEqual(actions.calls[1]["offset"], 2)
        self.assertEqual(actions.table.rows, 1)
        self.assertEqual(actions.lbl_results.value, "Page 2 - 1 opération(s) affichée(s)")

    def test_previous_page_does_nothing_at_start_and_loads_after_advancing(self):
        actions = Mock()
        actions.current_page = 0
        actions.load_sales = Mock()
        DailySalesActions.load_previous_sales_page(actions)
        actions.load_sales.assert_not_called()

        actions.current_page = 2
        DailySalesActions.load_previous_sales_page(actions)
        self.assertEqual(actions.current_page, 1)
        actions.load_sales.assert_called_once_with(reset=False)


if __name__ == "__main__":
    unittest.main()
