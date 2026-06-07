import sys
import types
import unittest
import datetime
from types import SimpleNamespace
from unittest.mock import Mock

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.widgets.sales.sales.daily_sales_actions import DailySalesActions


class DailySalesActivityTests(unittest.TestCase):
    def test_activity_query_uses_datetime_range_search_and_pagination(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "id": 9,
                    "activity_document_type": "VERSEMENT",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "activity_date": "2026-05-24 10:05:00",
                    "sale_date": "2026-05-24 10:05:00",
                    "paid_amount": 15,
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
        self.assertIn("COALESCE(client_name, 'Passager') LIKE %s", query)
        self.assertIn("COALESCE(document_number, '') LIKE %s", query)
        self.assertIn("COALESCE(receipt_number, '') LIKE %s", query)
        self.assertIn("COALESCE(operation_number, '') LIKE %s", query)
        self.assertNotIn("CAST(source_id AS CHAR)", query)
        self.assertIn("activity_document_type <> 'CREDIT_CLIENT'", query)
        self.assertIn("UPPER(COALESCE(document_status, '')) IN ('CANCELLED', 'CANCELED', 'ABANDONED')", query)
        self.assertIn("COALESCE(activity_document_type, '') = 'VERSEMENT_LIBRE'", query)
        self.assertIn("COALESCE(versement_type, '') = 'VERSEMENT_LIBRE'", query)
        self.assertIn("COALESCE(remaining_amount, 0) <= 0.05", query)
        self.assertIn("activity_document_type = 'VERSEMENT'", query)
        self.assertIn("COALESCE(paid_amount, 0) <= 0.05", query)
        self.assertIn("COALESCE(paid_weight, 0) <= 0.005", query)
        self.assertIn("FROM ClientVersements v", query)
        self.assertIn("MAX(cvp_latest.payment_date) AS last_payment_date", query)
        self.assertIn("cvp_last ON cvp_last.versement_id = v.id", query)
        self.assertIn("COALESCE(cvp_last.last_payment_date, v.opened_at) AS sale_date", query)
        self.assertIn("COALESCE(cvp_last.last_payment_date, v.opened_at) AS activity_date", query)
        self.assertIn("WHERE COALESCE(cvp_last.last_payment_date, v.opened_at) >= %s", query)
        self.assertIn("AND COALESCE(cvp_last.last_payment_date, v.opened_at) <= %s", query)
        self.assertIn("ClientVersementPayments cvp_latest_reversal", query)
        self.assertIn("ClientVersementPayments cvp_visible", query)
        self.assertIn("cvp_visible.versement_id = v.id", query)
        self.assertIn("COALESCE(cvp_visible.payment_method, '') <> 'REVERSAL'", query)
        self.assertIn("ClientVersementPayments cvp_reversal", query)
        self.assertIn("REVERSAL_OF_CVP:", query)
        self.assertIn("ClientVersementItems cvi_visible", query)
        self.assertIn("cvi_visible.versement_id = v.id", query)
        self.assertIn("'VERSEMENT_PRODUIT'", query)
        self.assertNotIn("'DEBT_PAYMENT'", query)
        self.assertNotIn("'PAIEMENT_VERSEMENT'", query)
        self.assertIn("LIMIT %s OFFSET %s", query)
        self.assertEqual(params[-6:], ("%Aya%", "%Aya%", "%Aya%", "%Aya%", 51, 50))
        self.assertTrue(rows[0]["is_payment_activity"])
        self.assertEqual(rows[0]["display_paid_amount"], 15)
        self.assertEqual(rows[0]["sale_date"], "2026-05-24 10:05:00")

    def test_latest_versement_payment_date_is_indexed_and_exposed_in_documents_view(self):
        from database.base.views_indexes import INDEX_QUERIES, VIEW_QUERIES

        index_sql = "\n".join(INDEX_QUERIES)
        client_documents_view = next(query for query in VIEW_QUERIES if "ClientDocumentsView" in query)

        self.assertIn("idx_client_versement_payments_versement_date", index_sql)
        self.assertIn("ClientVersementPayments(versement_id, payment_date)", index_sql)
        self.assertIn("MAX(cvp_latest.payment_date) AS last_payment_date", client_documents_view)
        self.assertIn("COALESCE(cvp_last.last_payment_date, v.opened_at) AS document_date", client_documents_view)

    def test_cash_only_rows_are_not_promoted_to_versement_activity(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "id": 7,
                    "original_sale_in_range": 0,
                    "activity_document_type": "FACTURE",
                    "period_paid_amount": 0,
                    "period_cash_amount": 15000,
                    "activity_date": "2026-05-24 10:05:00",
                    "sale_date": "2026-05-01 12:00:00",
                    "paid_amount": 0,
                    "product_versement_count": 0,
                }
            ]]
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        rows = actions._fetch_sales_activity(
            "2026-05-24 08:00:00",
            "2026-05-24 18:30:00",
        )

        self.assertFalse(rows[0]["is_payment_activity"])
        self.assertEqual(rows[0]["activity_document_type"], "FACTURE")
        self.assertEqual(rows[0]["display_paid_amount"], 0)

    def test_free_versements_are_included_as_distinct_daily_activity(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "id": 7,
                    "original_sale_in_range": 1,
                    "activity_document_type": "FACTURE",
                    "period_paid_amount": 0,
                    "activity_date": "2026-05-24 09:00:00",
                    "sale_date": "2026-05-24 09:00:00",
                    "paid_amount": 12000,
                    "product_versement_count": 0,
                },
                {
                    "id": 11,
                    "payment_id": 11,
                    "client_id": 4,
                    "client_name": "Aya",
                    "activity_document_type": "VERSEMENT_LIBRE",
                    "versement_type": "VERSEMENT_LIBRE",
                    "activity_date": datetime.datetime(2026, 5, 24, 10, 0),
                    "sale_date": datetime.datetime(2026, 5, 24, 10, 0),
                    "total_amount": 7000,
                    "final_amount": 7000,
                    "paid_amount": 7000,
                    "remaining_amount": 5000,
                    "used_amount": 2000,
                    "payment_type": "VERSEMENT_LIBRE",
                    "document_type": "VERSEMENT_LIBRE",
                    "receipt_sequence": 12,
                    "receipt_number": "",
                    "versement_operation_id": None,
                    "operation_number": "",
                    "is_payment_activity": 1,
                    "is_free_versement_activity": 1,
                    "activity_sort": 2,
                },
            ]]
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        rows = actions._fetch_sales_activity(
            "2026-05-24 08:00:00",
            "2026-05-24 18:30:00",
            client_filter="Aya",
            limit=51,
            offset=0,
        )

        self.assertEqual(rows[0]["activity_document_type"], "VERSEMENT_LIBRE")
        self.assertTrue(rows[0]["is_free_versement_activity"])
        self.assertEqual(rows[0]["operation_number"], "V-000012")
        self.assertEqual(rows[0]["document_number"], "V-000012")
        self.assertEqual(rows[0]["remaining_amount"], 5000)
        self.assertEqual(rows[0]["used_amount"], 2000)
        self.assertFalse(rows[0]["has_product_versement"])

        query, params = cursor.executed[0]
        self.assertEqual(len(cursor.executed), 1)
        self.assertIn("UNION ALL", query)
        self.assertIn("cp.payment_date AS sale_date", query)
        self.assertIn("cp.payment_date AS activity_date", query)
        self.assertIn("cp.amount AS total_amount", query)
        self.assertIn("COALESCE(cp.used_amount, 0) AS used_amount", query)
        self.assertIn("LEAST(", query)
        self.assertIn("cp.amount - COALESCE(cp.used_amount, 0)", query)
        self.assertIn("cp.sale_id IS NULL", query)
        self.assertIn("cp.inventory_id IS NULL", query)
        self.assertIn("cp.payment_type = 'VERSEMENT_LIBRE'", query)
        self.assertIn("cp.document_type = 'VERSEMENT_LIBRE'", query)
        self.assertEqual(params, (
            "2026-05-24 08:00:00",
            "2026-05-24 18:30:00",
            "2026-05-24 08:00:00",
            "2026-05-24 18:30:00",
            "2026-05-24 08:00:00",
            "2026-05-24 18:30:00",
            "%Aya%",
            "%Aya%",
            "%Aya%",
            "%Aya%",
            51,
            0,
        ))

    def test_document_filters_target_one_activity_family(self):
        facture_clause, facture_params = DailySalesActions._document_filter_sql("FACTURE")
        product_clause, product_params = DailySalesActions._document_filter_sql("VERSEMENT_PRODUIT")
        free_clause, free_params = DailySalesActions._document_filter_sql("VERSEMENT_LIBRE")
        credit_clause, credit_params = DailySalesActions._document_filter_sql("CREDIT_CLIENT")

        self.assertEqual(facture_clause, "AND activity_document_type = 'FACTURE'")
        self.assertEqual(facture_params, [])
        self.assertIn("activity_document_type = 'VERSEMENT'", product_clause)
        self.assertIn("versement_type = %s", product_clause)
        self.assertEqual(product_params, ["VERSEMENT_PRODUIT"])
        self.assertIn("activity_document_type = 'VERSEMENT'", free_clause)
        self.assertIn("activity_document_type = 'VERSEMENT_LIBRE'", free_clause)
        self.assertEqual(free_params, ["VERSEMENT_LIBRE"])
        self.assertEqual(credit_clause, "AND activity_document_type = 'CREDIT_CLIENT'")
        self.assertEqual(credit_params, [])

    def test_free_versement_document_filter_matches_top_level_and_legacy_rows(self):
        clause, params = DailySalesActions._document_filter_sql("VERSEMENT_LIBRE")

        self.assertIn("activity_document_type = 'VERSEMENT'", clause)
        self.assertIn("versement_type = %s", clause)
        self.assertIn("activity_document_type = 'VERSEMENT_LIBRE'", clause)
        self.assertEqual(params, ["VERSEMENT_LIBRE"])

    def test_product_versement_helpers_ignore_free_and_credit_payments(self):
        payments = [
            {"id": 1, "document_type": "VERSEMENT_PRODUIT", "amount": 1000},
            {"id": 2, "document_type": "VERSEMENT_LIBRE", "payment_type": "VERSEMENT_LIBRE", "amount": 2000},
            {"id": 3, "document_type": "CREDIT_CLIENT", "payment_type": "LEGACY_CLIENT_CREDIT", "amount": 3000},
            {"id": 4, "versement_operation_id": 9, "operation_number": "VRS-000009", "amount": 4000},
        ]

        product_payments = DailySalesActions._product_versement_history(payments)

        self.assertEqual([payment["id"] for payment in product_payments], [1, 4])
        self.assertFalse(DailySalesActions._sale_row_has_product_versement({"product_versement_count": 0}))
        self.assertTrue(DailySalesActions._sale_row_has_product_versement({"product_versement_count": 1}))
        self.assertTrue(DailySalesActions._sale_row_has_product_versement({"source_versement_id": 77}))
        self.assertEqual(
            DailySalesActions._printable_versement_id_from_row({
                "activity_document_type": "FACTURE",
                "id": 321,
                "source_versement_id": 77,
            }),
            77,
        )
        self.assertEqual(
            DailySalesActions._printable_versement_id_from_row({
                "activity_document_type": "VERSEMENT",
                "id": 88,
                "source_id": 88,
                "versement_id": 88,
            }),
            88,
        )
        self.assertEqual(
            DailySalesActions._printable_versement_id_from_row({
                "activity_document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_PRODUIT",
                "id": 99,
            }),
            99,
        )
        self.assertIsNone(
            DailySalesActions._printable_versement_id_from_row({
                "activity_document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_LIBRE",
                "id": 45,
            })
        )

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

    def test_fallback_activity_search_matches_official_document_numbers(self):
        sales = SimpleNamespace(
            db=None,
            get_all_sales=Mock(return_value=[
                {"id": 1, "client_name": "Lina", "document_number": "F-000101"},
                {"id": 2, "client_name": "Nadia", "display_number": "V-000041"},
                {"id": 3, "client_name": "Samir", "receipt_number": "V-000044"},
            ]),
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=sales, db=None)

        facture_rows = actions._fetch_sales_activity(
            "2026-05-01 07:00:00",
            "2026-05-24 20:00:00",
            client_filter="F-000101",
            limit=10,
            offset=0,
        )
        versement_rows = actions._fetch_sales_activity(
            "2026-05-01 07:00:00",
            "2026-05-24 20:00:00",
            client_filter="V-000041",
            limit=10,
            offset=0,
        )

        self.assertEqual([row["id"] for row in facture_rows], [1])
        self.assertEqual([row["id"] for row in versement_rows], [2])

    def test_sql_activity_search_preserves_facture_and_versement_numbers(self):
        cursor = ScriptedCursor(
            responses=[
                [{
                    "id": 101,
                    "source_id": 101,
                    "sale_id": 101,
                    "client_name": "Lina",
                    "activity_document_type": "FACTURE",
                    "document_type": "FACTURE",
                    "document_number": "F-000101",
                    "activity_date": "2026-06-07 10:00:00",
                    "sale_date": "2026-06-07 10:00:00",
                    "paid_amount": 15000,
                    "remaining_weight": 0,
                }],
                [{
                    "id": 41,
                    "source_id": 41,
                    "versement_id": 41,
                    "client_name": "Nadia",
                    "activity_document_type": "VERSEMENT",
                    "document_type": "VERSEMENT",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "document_number": "V-000041",
                    "document_sequence": 41,
                    "activity_date": "2026-06-07 11:00:00",
                    "sale_date": "2026-06-07 11:00:00",
                    "paid_amount": 20000,
                    "paid_weight": 2,
                    "remaining_amount": 30000,
                    "remaining_weight": 3,
                }],
            ]
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        facture_rows = actions._fetch_sales_activity(
            "2026-06-07 00:00:00",
            "2026-06-07 23:59:59",
            client_filter="F-000101",
            limit=51,
            offset=0,
        )
        versement_rows = actions._fetch_sales_activity(
            "2026-06-07 00:00:00",
            "2026-06-07 23:59:59",
            client_filter="V-000041",
            limit=51,
            offset=0,
        )

        self.assertEqual(facture_rows[0]["display_number"], "F-000101")
        self.assertEqual(versement_rows[0]["display_number"], "V-000041")
        self.assertTrue(versement_rows[0]["has_product_versement"])
        self.assertEqual(cursor.executed[0][1][-6:], ("%F-000101%", "%F-000101%", "%F-000101%", "%F-000101%", 51, 0))
        self.assertEqual(cursor.executed[1][1][-6:], ("%V-000041%", "%V-000041%", "%V-000041%", "%V-000041%", 51, 0))

    def test_fallback_activity_rows_exclude_legacy_credit_sources(self):
        sales = SimpleNamespace(
            db=None,
            get_all_sales=Mock(return_value=[
                {"id": 1, "client_name": "Aya"},
                {"id": 2, "client_name": "Legacy", "source_type": "LEGACY_CLIENT_CREDIT"},
                {"id": 3, "client_name": "Opening", "source_type": "LEGACY_OPENING_BALANCE"},
                {"id": 4, "client_name": "Normal", "source_type": "NORMAL"},
                {"id": 5, "client_name": "Cancelled", "payment_status": "Cancelled"},
            ]),
        )
        actions = DailySalesActions()
        actions.manager = SimpleNamespace(sales=sales, db=None)

        rows = actions._fetch_sales_activity(
            "2026-05-01 07:00:00",
            "2026-05-24 20:00:00",
            limit=10,
            offset=0,
        )

        self.assertEqual([row["id"] for row in rows], [1, 4])

    def test_removed_activity_rows_are_hidden_from_fallback(self):
        rows = DailySalesActions._normal_sale_activity_rows([
            {"id": 1, "document_status": "CANCELLED"},
            {"id": 2, "payment_status": "Canceled"},
            {"id": 3, "activity_document_type": "VERSEMENT_LIBRE", "remaining_amount": 0},
            {"id": 4, "activity_document_type": "VERSEMENT_LIBRE", "remaining_amount": 2500},
            {"id": 5, "payment_status": "Paid"},
            {"id": 6, "activity_document_type": "VERSEMENT", "versement_type": "VERSEMENT_PRODUIT", "paid_amount": 0, "paid_weight": 0},
            {"id": 7, "activity_document_type": "VERSEMENT", "versement_type": "VERSEMENT_PRODUIT", "paid_amount": 0, "paid_weight": 1.5},
        ])

        self.assertEqual([row["id"] for row in rows], [4, 5, 7])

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

    def test_next_page_appends_rows_and_uses_loaded_count_offset(self):
        class Value:
            def __init__(self, text):
                self.text = text

            def toString(self, _format):
                return self.text

        class Text:
            def text(self):
                return ""

        class Button:
            def __init__(self):
                self.enabled = None
                self.text = ""

            def setEnabled(self, enabled):
                self.enabled = enabled

            def setText(self, text):
                self.text = text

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
        self.assertEqual(actions.table.rows, 3)
        self.assertEqual(actions.loaded_sales_count, 3)
        self.assertEqual(actions.lbl_results.value, "3 opération(s) affichée(s) - toutes les opérations chargées")

    def test_lazy_sales_loading_does_not_require_manual_page_buttons(self):
        class Value:
            def toString(self, _format):
                return "2026-05-01 00:00:00"

        class Text:
            def text(self):
                return ""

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

        view = SimpleNamespace(
            is_loading_sales=False,
            current_page=0,
            page_size=2,
            has_next_sales_page=True,
            period_start=Value(),
            period_end=Value(),
            search_client=Text(),
            lbl_results=Label(),
            table=Table(),
            _fetch_sales_activity=Mock(return_value=[{"id": 1}, {"id": 2}, {"id": 3}]),
            _fill_row=Mock(),
        )

        DailySalesActions.load_sales(view)

        self.assertEqual(view.table.rows, 2)
        self.assertEqual(view.loaded_sales_count, 2)
        self.assertTrue(view.has_next_sales_page)
        self.assertEqual(view._fill_row.call_count, 2)

    def test_lazy_next_and_previous_keep_rendered_order_and_count(self):
        class Value:
            def toString(self, _format):
                return "2026-05-01 00:00:00"

        class Text:
            def text(self):
                return ""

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

        class Label:
            def setText(self, text):
                self.value = text

        rendered = []

        def fetch_page(**kwargs):
            if kwargs["offset"] == 0:
                return [{"id": 10}, {"id": 9}, {"id": 8}]
            if kwargs["offset"] == 2:
                return [{"id": 8}, {"id": 7}]
            return []

        class Harness(DailySalesActions):
            pass

        view = Harness()
        view.is_loading_sales = False
        view.current_page = 0
        view.page_size = 2
        view.has_next_sales_page = True
        view.period_start = Value()
        view.period_end = Value()
        view.search_client = Text()
        view.lbl_results = Label()
        view.btn_previous_page = Mock()
        view.btn_next_page = Mock()
        view.table = Table()
        view.loaded_sales_count = 0
        view.loaded_sales_page_sizes = []
        view._fetch_sales_activity = Mock(side_effect=fetch_page)
        view._fill_row = Mock(side_effect=lambda row, sale, _client: rendered.append((row, sale["id"])))

        DailySalesActions.load_sales(view)
        view.load_next_sales_page()

        self.assertEqual([call.kwargs["offset"] for call in view._fetch_sales_activity.call_args_list], [0, 2])
        self.assertEqual(rendered, [(0, 10), (1, 9), (2, 8), (3, 7)])
        self.assertEqual(view.loaded_sales_count, 4)
        self.assertEqual(view.loaded_sales_page_sizes, [2, 2])

        DailySalesActions.load_previous_sales_page(view)

        self.assertEqual(view.table.rows, 2)
        self.assertEqual(view.loaded_sales_count, 2)
        self.assertEqual(view.loaded_sales_page_sizes, [2])
        self.assertTrue(view.has_next_sales_page)

    def test_lazy_search_reset_restarts_offset_and_discards_previous_batches(self):
        class Value:
            def toString(self, _format):
                return "2026-05-01 00:00:00"

        class Text:
            def __init__(self):
                self.value = ""

            def text(self):
                return self.value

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

        class Label:
            def setText(self, text):
                self.value = text

        rendered = []

        def fetch_page(**kwargs):
            if kwargs["client_filter"] == "F-000010":
                return [{"id": 10, "document_number": "F-000010"}]
            if kwargs["offset"] == 0:
                return [{"id": 5}, {"id": 4}, {"id": 3}]
            if kwargs["offset"] == 2:
                return [{"id": 3}, {"id": 2}]
            return []

        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.is_loading_sales = False
        view.current_page = 0
        view.page_size = 2
        view.has_next_sales_page = True
        view.period_start = Value()
        view.period_end = Value()
        view.search_client = Text()
        view.lbl_results = Label()
        view.btn_previous_page = Mock()
        view.btn_next_page = Mock()
        view.table = Table()
        view.loaded_sales_count = 0
        view.loaded_sales_page_sizes = []
        view._fetch_sales_activity = Mock(side_effect=fetch_page)
        view._fill_row = Mock(side_effect=lambda row, sale, _client: rendered.append((row, sale["id"])))

        DailySalesActions.load_sales(view)
        DailySalesActions.load_next_sales_page(view)
        view.search_client.value = "F-000010"
        DailySalesActions.load_sales(view, reset=True)

        self.assertEqual([call.kwargs["offset"] for call in view._fetch_sales_activity.call_args_list], [0, 2, 0])
        self.assertEqual([call.kwargs["client_filter"] for call in view._fetch_sales_activity.call_args_list], ["", "", "F-000010"])
        self.assertEqual(rendered, [(0, 5), (1, 4), (2, 3), (3, 2), (0, 10)])
        self.assertEqual(view.loaded_sales_count, 1)
        self.assertEqual(view.loaded_sales_page_sizes, [1])
        self.assertEqual(view.current_page, 0)
        self.assertEqual(view.table.rows, 1)
        self.assertFalse(view.has_next_sales_page)

    def test_previous_page_removes_last_lazy_loaded_batch(self):
        actions = SimpleNamespace(
            current_page=0,
            loaded_sales_count=2,
            loaded_sales_page_sizes=[2],
            has_next_sales_page=False,
            table=Mock(),
            lbl_results=Mock(),
            btn_previous_page=Mock(),
            btn_next_page=Mock(),
        )
        DailySalesActions.load_previous_sales_page(actions)
        actions.table.setRowCount.assert_not_called()

        actions.current_page = 1
        actions.loaded_sales_count = 3
        actions.loaded_sales_page_sizes = [2, 1]
        DailySalesActions.load_previous_sales_page(actions)
        actions.table.setRowCount.assert_called_once_with(2)
        self.assertEqual(actions.current_page, 0)
        self.assertEqual(actions.loaded_sales_count, 2)
        self.assertTrue(actions.has_next_sales_page)
        actions.lbl_results.setText.assert_called_once_with("2 opération(s) affichée(s)")

    def test_near_bottom_scroll_loads_next_lazy_sales_batch(self):
        scrollbar = SimpleNamespace(maximum=lambda: 100, value=lambda: 0)
        viewport = SimpleNamespace(height=lambda: 100)
        table = SimpleNamespace(
            verticalScrollBar=lambda: scrollbar,
            viewport=lambda: viewport,
        )
        actions = SimpleNamespace(
            is_loading_sales=False,
            has_next_sales_page=True,
            table=table,
            load_next_sales_page=Mock(),
        )

        DailySalesActions._maybe_load_more_sales(actions, 70)
        actions.load_next_sales_page.assert_not_called()

        DailySalesActions._maybe_load_more_sales(actions, 75)
        actions.load_next_sales_page.assert_called_once_with()

    def test_large_virtual_register_fetches_and_renders_only_one_bounded_page(self):
        virtual_total = 5000

        def fetch_page(**kwargs):
            start = kwargs["offset"] + 1
            end = min(virtual_total + 1, start + kwargs["limit"])
            return [{"id": row_id, "client_name": "Aya"} for row_id in range(start, end)]

        table = Mock()
        view = SimpleNamespace(
            is_loading_sales=False,
            current_page=0,
            page_size=50,
            has_next_sales_page=True,
            period_start=SimpleNamespace(toString=lambda _fmt: "2026-05-01 00:00:00"),
            period_end=SimpleNamespace(toString=lambda _fmt: "2026-05-24 23:59:59"),
            search_client=SimpleNamespace(text=lambda: ""),
            btn_previous_page=Mock(),
            btn_next_page=Mock(),
            lbl_results=Mock(),
            table=table,
            _fetch_sales_activity=Mock(side_effect=fetch_page),
            _fill_row=Mock(),
        )

        DailySalesActions.load_sales(view)

        fetch_kwargs = view._fetch_sales_activity.call_args.kwargs
        self.assertEqual((fetch_kwargs["limit"], fetch_kwargs["offset"]), (51, 0))
        self.assertEqual(table.setRowCount.call_args_list[-1].args, (50,))
        self.assertEqual(view._fill_row.call_count, 50)
        self.assertTrue(view.has_next_sales_page)

    def test_failed_large_query_releases_guard_and_allows_a_followup_page_load(self):
        table = Mock()
        view = SimpleNamespace(
            is_loading_sales=False,
            current_page=0,
            page_size=50,
            has_next_sales_page=True,
            period_start=SimpleNamespace(toString=lambda _fmt: "2026-05-01 00:00:00"),
            period_end=SimpleNamespace(toString=lambda _fmt: "2026-05-24 23:59:59"),
            search_client=SimpleNamespace(text=lambda: ""),
            btn_previous_page=Mock(),
            btn_next_page=Mock(),
            lbl_results=Mock(),
            table=table,
            _fetch_sales_activity=Mock(side_effect=[RuntimeError("slow query"), [{"id": 1}]]),
            _fill_row=Mock(),
        )

        with self.assertRaisesRegex(RuntimeError, "slow query"):
            DailySalesActions.load_sales(view)
        self.assertFalse(view.is_loading_sales)

        DailySalesActions.load_sales(view)

        self.assertEqual(view._fetch_sales_activity.call_count, 2)
        self.assertEqual(table.setRowCount.call_args_list[-1].args, (1,))
        self.assertFalse(view.is_loading_sales)


if __name__ == "__main__":
    unittest.main()
