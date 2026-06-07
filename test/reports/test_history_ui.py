import datetime
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem, QTabWidget

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.widgets.history.achievements_tab import (
    AchievementsTab,
    SaleDetailsDialog,
    _payment_amount_text,
    _versement_type_label,
)
from ui.widgets.history.global_history_view import GlobalHistoryView
from ui.widgets.history.sales_history import SalesHistoryTab
from ui.widgets.history.session_history import SessionHistoryTab
from ui.widgets.reports.reports_view import ReportsView


def text_widget(value=""):
    widget = MagicMock()
    widget.text.return_value = value
    return widget


def combo_widget(data=None):
    widget = MagicMock()
    widget.currentData.return_value = data
    return widget


def python_date_widget(value):
    widget = MagicMock()
    widget.date.return_value.toPython.return_value = value
    return widget


def string_date_widget(value):
    widget = MagicMock()
    widget.date.return_value.toString.return_value = value
    return widget


class TableStore:
    def __init__(self, columns=5):
        self.cells = {}
        self.rows = 0
        self.columns = columns
        self.selected_row = None
        self.scrolled_item = None
        self.spans = []

    def setRowCount(self, count):
        self.rows = count
        if count == 0:
            self.cells = {}

    def insertRow(self, row):
        self.rows = max(self.rows, row + 1)

    def setItem(self, row, column, item):
        self.cells[(row, column)] = item

    def item(self, row, column):
        return self.cells.get((row, column))

    def rowCount(self):
        return self.rows

    def columnCount(self):
        return self.columns

    def clearSpans(self):
        self.spans = []

    def setSpan(self, row, column, row_span, column_span):
        self.spans.append((row, column, row_span, column_span))

    def selectRow(self, row):
        self.selected_row = row

    def scrollToItem(self, item):
        self.scrolled_item = item


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)


class GlobalHistoryViewTests(QtWidgetTestCase):
    def test_view_creates_achievements_tab_and_routes_sale_navigation(self):
        view = GlobalHistoryView(SimpleNamespace())

        self.assertIs(view.tabs.widget(2), view.tab_achievements)
        view.tab_sales.open_specific_sale = MagicMock()
        view.tab_sessions.go_to_sale_signal.emit(27)

        self.assertEqual(view.tabs.currentIndex(), 1)
        view.tab_sales.open_specific_sale.assert_called_once_with(27)


class SessionHistoryLogicTests(unittest.TestCase):
    def test_session_list_applies_user_date_filters_and_renders_closed_difference(self):
        sessions = [
            {
                "id": 6,
                "loc_name": "Register",
                "username": "Aya",
                "opened_at": datetime.datetime(2026, 5, 1, 9, 0),
                "closed_at": datetime.datetime(2026, 5, 1, 18, 0),
                "status": "CLOSED",
                "expected_amount": 100,
                "counted_amount": 95,
                "diff_val": -5,
            },
            {
                "id": 7,
                "loc_name": "Register",
                "username": "Aya",
                "opened_at": datetime.datetime(2026, 5, 2, 9, 0),
                "closed_at": None,
                "status": "OPEN",
                "expected_amount": None,
                "counted_amount": None,
                "diff_val": None,
            },
        ]
        cursor = ScriptedCursor(responses=[sessions])
        view = SimpleNamespace(
            date_from=python_date_widget(datetime.date(2026, 5, 1)),
            date_to=python_date_widget(datetime.date(2026, 5, 31)),
            combo_user=combo_widget(3),
            manager=SimpleNamespace(db=FakeDB(FakeConnection(cursor))),
            table_sessions=TableStore(columns=9),
        )

        SessionHistoryTab.load_sessions_list(view)

        query, params = cursor.executed[0]
        self.assertIn("rs.user_id = %s", query)
        self.assertEqual(params, (datetime.date(2026, 5, 1), datetime.date(2026, 5, 31), 3))
        self.assertEqual(view.table_sessions.item(0, 8).text(), "-5.00")
        self.assertEqual(view.table_sessions.item(1, 8).text(), "...")
        self.assertEqual(view.table_sessions.item(0, 0).data(Qt.UserRole), 6)

    def test_session_details_render_audit_amount_and_payment_timeline(self):
        rows = [
            {
                "date_time": datetime.datetime(2026, 5, 1, 18, 0),
                "type": "AUDIT",
                "amount": -3,
                "currency": "DZD",
                "description": "count",
                "expected_val": 100,
                "counted_val": 97,
                "related_sale_id": None,
            },
            {
                "date_time": datetime.datetime(2026, 5, 1, 10, 0),
                "type": "PAYMENT",
                "amount": 25,
                "currency": "DZD",
                "description": "receipt",
                "expected_val": None,
                "counted_val": None,
                "related_sale_id": 8,
            },
        ]
        cursor = ScriptedCursor(responses=[rows])
        view = SimpleNamespace(
            manager=SimpleNamespace(db=FakeDB(FakeConnection(cursor))),
            table_details=TableStore(columns=5),
        )

        SessionHistoryTab.load_session_details(view, 14)

        self.assertEqual(cursor.executed[0][1], (14, 14, 14, 14))
        self.assertIn("-3.00", view.table_details.item(0, 2).text())
        self.assertIn("Physique", view.table_details.item(0, 4).text())
        self.assertIn("PAIEMENT", view.table_details.item(1, 1).text())


class SalesHistoryLogicTests(unittest.TestCase):
    def test_sales_search_by_identifier_calculates_paid_profit_and_currency_summary(self):
        sale = {
            "id": 12,
            "sale_date": "2026-05-12",
            "client_name": "Aya",
            "final_amount": 100,
            "total_cost": 60,
            "paid_amount": 50,
            "remaining_amount": 50,
            "payment_status": "Partial",
        }
        cursor = ScriptedCursor(
            responses=[
                {"w": 2.5},
                [{"code": "DZD", "exchange_rate": 1, "tot_amt": 50}],
                [sale],
            ]
        )
        view = SimpleNamespace(
            date_from=string_date_widget("2026-05-01"),
            date_to=string_date_widget("2026-05-31"),
            inp_search=text_widget("12"),
            manager=SimpleNamespace(db=FakeDB(FakeConnection(cursor))),
            lbl_tot_weight=MagicMock(),
            lbl_tot_money=MagicMock(),
            table_sales=TableStore(columns=8),
            table_items=TableStore(columns=7),
            table_payments=TableStore(columns=3),
        )

        SalesHistoryTab.load_sales(view)

        expected_params = (12, "2026-05-01", "2026-05-31", "%12%")
        expected_sales_params = (
            "2026-05-01",
            "2026-05-31",
            "2026-05-01",
            "2026-05-31",
            "2026-05-01",
            "2026-05-31",
            "2026-05-01",
            "2026-05-31",
            12,
            "2026-05-01",
            "2026-05-31",
            "%12%",
        )
        self.assertEqual(cursor.executed[0][1], expected_params)
        query_sales, query_sales_params = cursor.executed[2]
        self.assertIn("cp_activity.sale_id IS NOT NULL", query_sales)
        self.assertIn("cvp_activity.sale_id IS NOT NULL", query_sales)
        self.assertIn("mt_activity.sale_id IS NOT NULL", query_sales)
        self.assertIn("FROM ClientVersementPayments cvp", query_sales)
        self.assertIn("'DEBT_PAYMENT'", query_sales)
        self.assertEqual(query_sales_params, expected_sales_params)
        self.assertEqual(view.table_sales.item(0, 4).text(), "20.00")
        self.assertEqual(view.table_sales.item(0, 7).text(), "Partiel")
        self.assertEqual(view.table_sales.item(0, 0).data(Qt.UserRole), 12)
        self.assertIn("2.500", view.lbl_tot_weight.setText.call_args.args[0])
        self.assertIn("50.00 DA", view.lbl_tot_money.setText.call_args.args[0])

    def test_sales_rows_classify_payment_statuses_and_activity_filters(self):
        sales = [
            {
                "id": 31,
                "sale_date": "2026-05-20",
                "client_name": "Paid Client",
                "final_amount": 100,
                "total_cost": 60,
                "paid_amount": 100,
                "remaining_amount": 0,
                "payment_status": "Paid",
            },
            {
                "id": 32,
                "sale_date": "2026-05-20",
                "client_name": "Partial Client",
                "final_amount": 100,
                "total_cost": 60,
                "paid_amount": 25,
                "remaining_amount": 75,
                "payment_status": "Partial",
            },
            {
                "id": 33,
                "sale_date": "2026-05-20",
                "client_name": "Unpaid Client",
                "final_amount": 100,
                "total_cost": 60,
                "paid_amount": 0,
                "remaining_amount": 100,
                "payment_status": "Unpaid",
            },
        ]
        cursor = ScriptedCursor(
            responses=[
                {"w": 0},
                {"w": 6},
                [],
                sales,
            ]
        )
        view = SimpleNamespace(
            date_from=string_date_widget("2026-05-01"),
            date_to=string_date_widget("2026-05-31"),
            inp_search=text_widget(""),
            manager=SimpleNamespace(db=FakeDB(FakeConnection(cursor))),
            lbl_tot_weight=MagicMock(),
            lbl_tot_money=MagicMock(),
            table_sales=TableStore(columns=8),
            table_items=TableStore(columns=7),
            table_payments=TableStore(columns=3),
        )

        SalesHistoryTab.load_sales(view)

        queries = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("OR cvp_activity.sale_id IS NOT NULL", queries)
        self.assertIn("COALESCE(cvp.source_type, '') <> 'CORRECTION'", queries)
        self.assertIn("COALESCE(cvp.payment_method, '') <> 'REVERSAL'", queries)
        self.assertEqual(view.table_sales.rowCount(), 3)
        self.assertEqual(view.table_sales.item(0, 7).text(), "Pay\u00e9")
        self.assertEqual(view.table_sales.item(1, 7).text(), "Partiel")
        self.assertEqual(view.table_sales.item(2, 7).text(), "Non Pay\u00e9")
        self.assertEqual(view.table_sales.item(1, 4).text(), "10.00")
        self.assertEqual(view.table_sales.item(2, 4).text(), "0.00")

    def test_open_specific_sale_expands_date_window_and_selects_matching_row(self):
        row_item = QTableWidgetItem("31")
        row_item.setData(Qt.UserRole, 31)
        table = TableStore(columns=8)
        table.rows = 1
        table.cells[(0, 0)] = row_item
        view = SimpleNamespace(
            manager=SimpleNamespace(
                db=FakeDB(
                    FakeConnection(
                        ScriptedCursor(
                            responses=[{"sale_date": datetime.datetime(2026, 5, 18, 11, 0)}]
                        )
                    )
                )
            ),
            date_from=MagicMock(),
            date_to=MagicMock(),
            load_sales=MagicMock(),
            table_sales=table,
        )

        SalesHistoryTab.open_specific_sale(view, 31)

        view.date_from.setDate.assert_called_once()
        view.date_to.setDate.assert_called_once()
        view.load_sales.assert_called_once_with()
        self.assertEqual(table.selected_row, 0)
        self.assertIs(table.scrolled_item, row_item)

    def test_sale_line_profit_is_prorated_to_paid_fraction(self):
        item = {
            "barcode": "ABC",
            "product_name": "Ring",
            "sold_weight": 2,
            "initial_cost": 35,
            "cost_price": 40,
            "sold_price": 80,
            "final_amount": 100,
            "paid_amount": 25,
        }
        view = SimpleNamespace(
            manager=SimpleNamespace(
                db=FakeDB(FakeConnection(ScriptedCursor(responses=[[item]])))
            ),
            table_items=TableStore(columns=7),
        )

        SalesHistoryTab.load_sale_items(view, 4)

        self.assertEqual(view.table_items.item(0, 0).text(), "ABC")
        self.assertEqual(view.table_items.item(0, 6).text(), "10.00 DA")

    def test_sale_payment_amount_formats_metal_as_weight_and_cash_as_number(self):
        payments = [
            {"code": "OR", "currency_name": "Gold", "amount": 2.5},
            {"code": "DZD", "currency_name": "Dinar", "amount": 100},
            {"code": "DZD", "currency_name": "Versement poids", "amount": 75, "paid_weight": 1.5},
        ]
        cursor = ScriptedCursor(responses=[payments])
        view = SimpleNamespace(
            manager=SimpleNamespace(
                db=FakeDB(FakeConnection(cursor))
            ),
            table_payments=TableStore(columns=3),
        )

        SalesHistoryTab.load_sale_payments(view, 9)

        self.assertEqual(cursor.executed[0][1], (9, 9))
        self.assertEqual(view.table_payments.item(0, 2).text(), "2.500 g")
        self.assertEqual(view.table_payments.item(1, 2).text(), "100.00")
        self.assertEqual(view.table_payments.item(2, 1).text(), "Versement poids")
        self.assertEqual(view.table_payments.item(2, 2).text(), "75.00 / 1.500 g")


class AchievementsLogicTests(QtWidgetTestCase):
    def test_payment_amount_and_type_helpers_classify_history_rows(self):
        self.assertEqual(_versement_type_label("VERSEMENT_PRODUIT"), "Versement sur produit")
        self.assertEqual(_versement_type_label("VERSEMENT_LIBRE"), "Versement libre")
        self.assertEqual(_versement_type_label("CREDIT_CLIENT"), "Cr\u00e9dit client")
        self.assertEqual(_versement_type_label("CUSTOM_TYPE"), "CUSTOM TYPE")

        self.assertEqual(_payment_amount_text(2.5, "OR", 10000)[0], "2.500g OR (\u2248 25,000.00 DA)")
        foreign_text, foreign_base = _payment_amount_text(100, "EUR", 150, paid_weight=0.75)
        self.assertEqual(foreign_text, "100.00 EUR (\u2248 15,000.00 DA) / 0.750 g")
        self.assertEqual(foreign_base, 15000)

    def test_summary_filters_client_and_shows_sales_and_versements_separately(self):
        sale = {
            "id": 21,
            "sale_date": datetime.datetime(2026, 5, 20, 12, 0),
            "final_amount": 500,
            "total_cost": 300,
            "total_weight": 2,
            "discount": 0,
            "client_name": "Aya",
            "username": "Admin",
        }
        versement = {
            "date": datetime.datetime(2026, 5, 20, 13, 0),
            "client": "Aya",
            "amount": 70,
            "type": "VERSEMENT_LIBRE",
            "notes": "advance",
            "curr_code": "DZD",
            "rate": 1,
        }
        cursor = ScriptedCursor(
            responses=[
                {"tot_oc": 1.5},
                {"tot_tpe": 40},
                {"tot_frais": 12},
                [sale],
                {"s_tpe": 40},
                [{"amount": 500, "code": "DZD", "exchange_rate": 1}],
                [{
                    "inventory_id": 2,
                    "barcode": "B1",
                    "product_name": "Ring",
                    "initial_cost": 250,
                    "total_cost": 300,
                    "sold_weight": 2,
                    "sold_price": 500,
                    "cost_price": 300,
                    "category_name": "Rings",
                }],
                [versement],
            ]
        )
        view = AchievementsTab(SimpleNamespace(db=FakeDB(FakeConnection(cursor))))
        view.inp_search.blockSignals(True)
        view.inp_search.setText("aya")
        view.inp_search.blockSignals(False)

        view.load_data()

        queries = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("cw.description NOT LIKE 'ACOMPTE_VENTE|%'", queries)
        self.assertEqual(view.tree.topLevelItemCount(), 1)
        self.assertEqual(view.tree.topLevelItem(0).data(0, Qt.UserRole)["sale_id"], 21)
        self.assertEqual(view.table_versements.rowCount(), 1)
        self.assertIn("70.00 DA", view.table_versements.item(0, 2).text())
        self.assertIn("500.00 DA", view.lbl_tot_recette.text())
        self.assertIn("70.00 DA", view.lbl_tot_versements.text())

    def test_summary_search_filters_sales_and_versements_by_client_name(self):
        sales = [
            {
                "id": 21,
                "sale_date": datetime.datetime(2026, 5, 20, 12, 0),
                "final_amount": 500,
                "total_cost": 300,
                "total_weight": 2,
                "discount": 0,
                "client_name": "Aya",
                "username": "Admin",
            },
            {
                "id": 22,
                "sale_date": datetime.datetime(2026, 5, 20, 12, 30),
                "final_amount": 900,
                "total_cost": 600,
                "total_weight": 4,
                "discount": 0,
                "client_name": "Zed",
                "username": "Admin",
            },
        ]
        versements = [
            {
                "date": datetime.datetime(2026, 5, 20, 13, 0),
                "client": "Aya",
                "amount": 70,
                "paid_weight": 0,
                "type": "VERSEMENT_LIBRE",
                "notes": "V-000010",
                "curr_code": "DZD",
                "rate": 1,
            },
            {
                "date": datetime.datetime(2026, 5, 20, 14, 0),
                "client": "Zed",
                "amount": 200,
                "paid_weight": 0,
                "type": "VERSEMENT_PRODUIT",
                "notes": "V-000011",
                "curr_code": "DZD",
                "rate": 1,
            },
        ]
        cursor = ScriptedCursor(
            responses=[
                {"tot_oc": 0},
                {"tot_tpe": 0},
                {"tot_frais": 0},
                sales,
                {"s_tpe": 0},
                [{"amount": 500, "code": "DZD", "exchange_rate": 1}],
                [{
                    "inventory_id": 2,
                    "barcode": "B1",
                    "product_name": "Ring",
                    "initial_cost": 250,
                    "total_cost": 300,
                    "sold_weight": 2,
                    "sold_price": 500,
                    "cost_price": 300,
                    "category_name": "Rings",
                }],
                versements,
            ]
        )
        view = AchievementsTab(SimpleNamespace(db=FakeDB(FakeConnection(cursor))))
        view.inp_search.blockSignals(True)
        view.inp_search.setText("aya")
        view.inp_search.blockSignals(False)

        view.load_data()

        self.assertEqual(view.tree.topLevelItemCount(), 1)
        self.assertIn("Aya", view.tree.topLevelItem(0).text(0))
        self.assertNotIn("Zed", view.tree.topLevelItem(0).text(0))
        self.assertEqual(view.table_versements.rowCount(), 1)
        self.assertEqual(view.table_versements.item(0, 1).text(), "Aya")
        self.assertIn("70.00 DA", view.lbl_tot_versements.text())
        self.assertNotIn("200.00 DA", view.lbl_tot_versements.text())

    def test_summary_includes_top_level_versement_payments(self):
        versements = [
            {
                "date": datetime.datetime(2026, 5, 20, 13, 0),
                "client": "Aya",
                "amount": 125,
                "paid_weight": 0.75,
                "type": "VERSEMENT_PRODUIT",
                "notes": "V-000041 | Bague",
                "curr_code": "DZD",
                "rate": 1,
            },
            {
                "date": datetime.datetime(2026, 5, 20, 14, 0),
                "client": "Aya",
                "amount": 0,
                "paid_weight": 1.25,
                "type": "VERSEMENT_POIDS",
                "notes": "V-000042 | Poids",
                "curr_code": "DZD",
                "rate": 1,
            },
        ]
        cursor = ScriptedCursor(
            responses=[
                {"tot_oc": 0},
                {"tot_tpe": 0},
                {"tot_frais": 0},
                [],
                versements,
            ]
        )
        view = AchievementsTab(SimpleNamespace(db=FakeDB(FakeConnection(cursor))))
        expected_from = view.date_from.date().toString("yyyy-MM-dd 00:00:00")
        expected_to = view.date_to.date().toString("yyyy-MM-dd 23:59:59")

        view.load_data()

        queries = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("FROM ClientVersementPayments cvp", queries)
        self.assertIn("cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:'", queries)
        self.assertEqual(cursor.executed[-1][1], (
            expected_from,
            expected_to,
            expected_from,
            expected_to,
            expected_from,
            expected_to,
        ))
        self.assertEqual(view.table_versements.rowCount(), 2)
        self.assertEqual(view.table_versements.item(0, 3).text(), "Versement sur produit")
        self.assertEqual(view.table_versements.item(0, 2).text(), "125.00 DA / 0.750 g")
        self.assertEqual(view.table_versements.item(1, 3).text(), "Versement poids")
        self.assertEqual(view.table_versements.item(1, 2).text(), "0.00 DA / 1.250 g")
        self.assertIn("125.00 DA", view.lbl_tot_versements.text())

    def test_summary_classifies_history_rows_and_keeps_linked_references_visible(self):
        versements = [
            {
                "date": datetime.datetime(2026, 5, 20, 15, 0),
                "client": "Aya",
                "amount": 30000,
                "paid_weight": 1.5,
                "type": "VERSEMENT_PRODUIT",
                "notes": "V-000041 | Facture F-000006 | paiement final",
                "curr_code": "DZD",
                "rate": 1,
            },
            {
                "date": datetime.datetime(2026, 5, 20, 14, 0),
                "client": "Aya",
                "amount": 5000,
                "paid_weight": 0,
                "type": "VERSEMENT_LIBRE",
                "notes": "V-000040 | acompte libre",
                "curr_code": "DZD",
                "rate": 1,
            },
            {
                "date": datetime.datetime(2026, 5, 20, 13, 0),
                "client": "Aya",
                "amount": 2500,
                "paid_weight": 0,
                "type": "CREDIT_CLIENT",
                "notes": "CC-000003",
                "curr_code": "DZD",
                "rate": 1,
            },
        ]
        cursor = ScriptedCursor(
            responses=[
                {"tot_oc": 0},
                {"tot_tpe": 0},
                {"tot_frais": 0},
                [],
                versements,
            ]
        )
        view = AchievementsTab(SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        view.load_data()

        self.assertEqual(view.table_versements.rowCount(), 3)
        self.assertEqual(view.table_versements.item(0, 3).text(), "Versement sur produit")
        self.assertEqual(view.table_versements.item(1, 3).text(), "Versement libre")
        self.assertEqual(view.table_versements.item(2, 3).text(), "Cr\u00e9dit client")
        self.assertEqual(view.table_versements.item(0, 2).text(), "30,000.00 DA / 1.500 g")
        self.assertIn("V-000041", view.table_versements.item(0, 4).text())
        self.assertIn("Facture F-000006", view.table_versements.item(0, 4).text())
        self.assertIn("CC-000003", view.table_versements.item(2, 4).text())

    def test_summary_active_history_query_excludes_cancelled_and_reversed_versements(self):
        active_row = {
            "date": datetime.datetime(2026, 5, 20, 15, 0),
            "client": "Aya",
            "amount": 30000,
            "paid_weight": 1.5,
            "type": "VERSEMENT_PRODUIT",
            "notes": "V-000041 | Facture F-000006",
            "curr_code": "DZD",
            "rate": 1,
        }

        def versement_response(query, _params):
            self.assertIn("COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')", query)
            self.assertIn("COALESCE(cvp.source_type, '') <> 'CORRECTION'", query)
            self.assertIn("COALESCE(cvp.payment_method, '') <> 'REVERSAL'", query)
            self.assertIn("cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:'", query)
            return [active_row]

        cursor = ScriptedCursor(
            responses=[
                {"tot_oc": 0},
                {"tot_tpe": 0},
                {"tot_frais": 0},
                [],
                versement_response,
            ]
        )
        view = AchievementsTab(SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        view.load_data()

        self.assertEqual(view.table_versements.rowCount(), 1)
        self.assertIn("V-000041", view.table_versements.item(0, 4).text())

    def test_summary_uses_official_facture_numbers_for_linked_versements(self):
        cursor = ScriptedCursor(
            responses=[
                {"tot_oc": 0},
                {"tot_tpe": 0},
                {"tot_frais": 0},
                [],
                [],
            ]
        )
        view = AchievementsTab(SimpleNamespace(db=FakeDB(FakeConnection(cursor))))

        view.load_data()

        queries = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("s_linked.facture_number", queries)
        self.assertIn("s_source.facture_number", queries)
        self.assertIn("CONCAT('F-', LPAD(s_linked.facture_sequence, 6, '0'))", queries)
        self.assertIn("CONCAT('F-', LPAD(s_source.facture_sequence, 6, '0'))", queries)
        self.assertNotIn("CONCAT('Facture #', s_linked.id)", queries)
        self.assertNotIn("CONCAT('Facture #', s_source.id)", queries)

    def test_sale_details_dialog_displays_sale_and_linked_versement_payments(self):
        sale_info = {
            "id": 42,
            "sale_date": datetime.datetime(2026, 5, 20, 12, 0),
            "payment_status": "Paid",
            "client_name": "Aya",
            "phone": "0550",
            "total_weight": 2.5,
            "total_amount": 75000,
            "discount": 5000,
            "final_amount": 70000,
            "paid_amount": 70000,
        }
        items = [
            {
                "barcode": "BAG-001",
                "product_name": "Bague 18K",
                "sold_weight": 2.5,
                "quantity": 1,
                "sold_price": 70000,
                "cost_price": 50000,
            }
        ]
        transactions = [
            {
                "transaction_date": datetime.datetime(2026, 5, 20, 12, 5),
                "curr_code": "DZD",
                "amount": 40000,
                "exchange_rate": 1,
            }
        ]
        acomptes = [
            {
                "payment_date": datetime.datetime(2026, 5, 20, 10, 0),
                "amount": 30000,
                "paid_weight": 1.5,
                "payment_type": "VERSEMENT_PRODUIT",
                "document_type": "VERSEMENT",
                "notes": "V-000041 | Facture F-000006 | paiement final",
                "receipt_number": "V-000041",
                "versement_operation_id": 41,
            }
        ]
        cursor = ScriptedCursor(responses=[sale_info, items, transactions, acomptes])
        manager = SimpleNamespace(db=FakeDB(FakeConnection(cursor)))

        dialog = SaleDetailsDialog(42, manager)
        self.addCleanup(dialog.close)

        tabs = dialog.findChild(QTabWidget)
        self.assertIsNotNone(tabs)
        items_table = tabs.widget(0)
        cash_table = tabs.widget(1)
        payments_table = tabs.widget(2)
        self.assertIsInstance(items_table, QTableWidget)
        self.assertEqual(items_table.item(0, 0).text(), "BAG-001")
        self.assertEqual(items_table.item(0, 1).text(), "Bague 18K")
        self.assertEqual(cash_table.item(0, 1).text(), "DZD")
        self.assertEqual(payments_table.item(0, 1).text(), "Versement sur produit")
        self.assertEqual(payments_table.item(0, 2).text(), "30,000.00 DA / 1.500 g")
        self.assertIn("V-000041", payments_table.item(0, 3).text())
        self.assertIn("Facture F-000006", payments_table.item(0, 3).text())


class ReportsViewLogicTests(unittest.TestCase):
    def test_report_combines_sales_repairs_and_expenses_into_net_result(self):
        report = {
            "sales_total": 200,
            "cogs_total": 80,
            "expenses_total": 20,
            "artisan_breakdown": [{"artisan_name": "Ali", "total_paid": 10}],
            "expenses_breakdown": [
                {
                    "category": "Metal",
                    "original_amount": 1.25,
                    "currency_code": "OR",
                    "amount_dzd": 15000,
                }
            ],
        }
        manager = SimpleNamespace(reports=MagicMock(), repairs=MagicMock())
        manager.reports.get_custom_range_summary.return_value = report
        manager.repairs.get_repair_statistics.return_value = {
            "total_revenue": 50,
            "total_cost": 10,
            "artisan_breakdown": [],
        }
        view = SimpleNamespace(
            date_start=string_date_widget("2026-05-01"),
            date_end=string_date_widget("2026-05-31"),
            manager=manager,
            box_sales=MagicMock(),
            box_cogs=MagicMock(),
            box_margin=MagicMock(),
            box_expenses=MagicMock(),
            box_rep_revenue=MagicMock(),
            box_rep_cost=MagicMock(),
            box_rep_profit=MagicMock(),
            box_net=MagicMock(),
            artisan_breakdown_data=[],
            table=TableStore(columns=4),
        )

        ReportsView.generate_report(view)

        manager.reports.get_custom_range_summary.assert_called_once_with("2026-05-01", "2026-05-31")
        manager.repairs.get_repair_statistics.assert_called_once_with("2026-05-01", "2026-05-31")
        view.box_margin.set_value.assert_called_once_with(120.0)
        view.box_rep_profit.set_value.assert_called_once_with(40.0)
        view.box_net.set_value.assert_called_once_with(140.0, is_main=True)
        self.assertEqual(view.artisan_breakdown_data, report["artisan_breakdown"])
        self.assertEqual(view.table.item(0, 1).text(), "1.250")
        self.assertEqual(view.table.item(0, 3).text(), "15,000.00 DA")

    def test_artisan_breakdown_opens_details_dialog_when_data_exists(self):
        view = SimpleNamespace(artisan_breakdown_data=[{"artisan_name": "Ali"}])
        dialog = MagicMock()
        with patch(
            "ui.widgets.reports.reports_view.ArtisanStatsDialog",
            return_value=dialog,
        ) as dialog_class:
            ReportsView.show_artisan_stats(view)

        dialog_class.assert_called_once_with(view.artisan_breakdown_data, view)
        dialog.exec.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
