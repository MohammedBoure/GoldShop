import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.tools.gold_calculator import GoldCalculatorDialog
from ui.widgets.dashboard.alerts_section import AlertsSection
from ui.widgets.dashboard.dashboard_view import DashboardView
from ui.widgets.dashboard.kpi_cards import KPICardsSection


def text_input(value):
    widget = MagicMock()
    widget.text.return_value = value
    return widget


class ComboValue:
    def __init__(self, text, value=None, index=0):
        self._text = text
        self._value = value
        self._index = index

    def currentText(self):
        return self._text

    def currentIndex(self):
        return self._index

    def itemData(self, _index):
        return self._value


class GoldCalculatorHarness:
    get_float = GoldCalculatorDialog.get_float
    get_combo_value = GoldCalculatorDialog.get_combo_value
    calc_money_to_weight = GoldCalculatorDialog.calc_money_to_weight
    calc_weight_to_money = GoldCalculatorDialog.calc_weight_to_money
    calc_purity = GoldCalculatorDialog.calc_purity
    copy_result = GoldCalculatorDialog.copy_result

    def __init__(self):
        self.inp_amount = text_input("30 000")
        self.inp_price = text_input("15 000")
        self.lbl_result_weight = MagicMock()
        self.inp_weight_rev = text_input("2,5")
        self.inp_price_rev = text_input("12000")
        self.lbl_result_money = MagicMock()
        self.inp_purity_weight = text_input("10")
        self.combo_from = ComboValue("750")
        self.combo_to = ComboValue("625")
        self.lbl_purity_res = MagicMock()


class GoldCalculatorLogicTests(unittest.TestCase):
    def test_float_parser_accepts_spaces_and_decimal_comma(self):
        calculator = GoldCalculatorHarness()
        self.assertEqual(calculator.get_float(" 12 345,75 "), 12345.75)
        self.assertEqual(calculator.get_float("bad value"), 0.0)

    def test_combo_value_prefers_manual_number_then_falls_back_to_selected_data(self):
        calculator = GoldCalculatorHarness()
        self.assertEqual(calculator.get_combo_value(ComboValue("800,5", 750)), 800.5)
        self.assertEqual(calculator.get_combo_value(ComboValue("18k (750)", 750)), 750.0)
        self.assertEqual(calculator.get_combo_value(ComboValue("invalid", None, -1)), 0.0)

    def test_money_weight_calculations_format_results_and_handle_missing_price(self):
        calculator = GoldCalculatorHarness()
        calculator.calc_money_to_weight()
        calculator.calc_weight_to_money()
        calculator.lbl_result_weight.setText.assert_called_once_with("2.00 g")
        calculator.lbl_result_money.setText.assert_called_once_with("30,000.00 DA")

        calculator.inp_price.text.return_value = "0"
        calculator.calc_money_to_weight()
        calculator.lbl_result_weight.setText.assert_called_with("Erreur")

    def test_purity_conversion_and_invalid_target_are_reported(self):
        calculator = GoldCalculatorHarness()
        calculator.calc_purity()
        calculator.lbl_purity_res.setText.assert_called_once_with("12.000")

        calculator.combo_to = ComboValue("unknown", None, -1)
        calculator.calc_purity()
        self.assertIn("Erreur", calculator.lbl_purity_res.setText.call_args.args[0])

    def test_copy_result_strips_unit_before_using_clipboard(self):
        calculator = GoldCalculatorHarness()
        calculator.lbl_purity_res.text.return_value = "12.000 g"
        clipboard = MagicMock()
        with patch("ui.tools.gold_calculator.QApplication.clipboard", return_value=clipboard):
            calculator.copy_result()
        clipboard.setText.assert_called_once_with("12.000")


class ItemTable:
    def __init__(self):
        self.cells = {}
        self.rows = 0
        self.sorting = []

    def setSortingEnabled(self, enabled):
        self.sorting.append(enabled)

    def setRowCount(self, count):
        self.rows = count
        if count == 0:
            self.cells = {}

    def insertRow(self, row):
        self.rows = max(self.rows, row + 1)

    def setItem(self, row, column, item):
        self.cells[(row, column)] = item


class AlertsHarness:
    on_filter_clicked = AlertsSection.on_filter_clicked
    update_alerts = AlertsSection.update_alerts
    refresh_table_view = AlertsSection.refresh_table_view

    def __init__(self):
        self.all_data = []
        self.active_filter = "All"
        self.table = ItemTable()


class DashboardSectionLogicTests(unittest.TestCase):
    def test_alert_filter_displays_only_selected_type_and_default_family(self):
        section = AlertsHarness()
        section.update_alerts([
            {"Product": "Ring", "Type": "Urgente", "Val": "2", "Details": "low"},
            {"Product": "Chain", "Family": "Gold", "Type": "Stock", "Val": "4", "Details": "idle"},
        ])
        self.assertEqual(section.table.rows, 2)

        section.on_filter_clicked(1)
        self.assertEqual(section.active_filter, "Urgente")
        self.assertEqual(section.table.rows, 1)
        self.assertEqual(section.table.cells[(0, 0)].text(), "Ring")
        self.assertEqual(section.table.cells[(0, 1)].text(), "-")
        self.assertEqual(section.table.sorting[-2:], [False, True])

    def test_kpi_column_breakpoints_are_responsive(self):
        for width, expected in ((300, 1), (600, 2), (900, 3), (1200, 4)):
            section = SimpleNamespace(width=lambda width=width: width)
            self.assertEqual(KPICardsSection._column_count(section), expected)

    def test_kpi_update_excludes_scrap_and_adds_optional_supplier_metal_debts(self):
        class EmptyLayout:
            def count(self):
                return 0

        class Harness:
            update_data = KPICardsSection.update_data

            def __init__(self):
                self.layout = EmptyLayout()
                self.cards = []
                self._current_columns = 2
                self.added = []
                self._arrange_cards = Mock()

            def _add_card(self, title, value, icon_char, color):
                self.added.append((title, value))

        section = Harness()
        section.update_data({
            "gold_inventory_by_karat": [{"name": "Gold 750", "weight": 4}, {"name": "Casse", "weight": 50}],
            "silver_inventory_by_karat": [{"name": "Silver 925", "weight": 3}],
            "supplier_debts_gold": 2.5,
            "supplier_debts_silver": 0,
        })

        values = dict(section.added)
        self.assertEqual(values["POIDS OR (VITRINE)"], "4.00 g")
        self.assertEqual(values["POIDS ARGENT (VITRINE)"], "3.00 g")
        self.assertEqual(values["DETTES FOURN. (OR)"], "2.50 g")
        self.assertNotIn("DETTES FOURN. (ARG)", values)
        section._arrange_cards.assert_called_once_with(force=True)

    def test_dashboard_refresh_routes_all_statistics_to_overview(self):
        stats = MagicMock()
        stats.get_dashboard_metrics.return_value = {"sales": 1}
        stats.get_sales_trend.return_value = ["sales"]
        stats.get_purchases_trend.return_value = ["purchases"]
        stats.get_active_alerts.return_value = ["alerts"]
        dashboard = SimpleNamespace(
            manager=SimpleNamespace(stats=stats),
            overview_tab=MagicMock(),
        )

        DashboardView.refresh_dashboard(dashboard)

        dashboard.overview_tab.update_content.assert_called_once_with(
            {"sales": 1}, ["sales"], ["purchases"], ["alerts"]
        )

    def test_dashboard_density_changes_layout_once_per_width_band(self):
        dashboard = SimpleNamespace(
            width=lambda: 500,
            _density_key=None,
            content_layout=MagicMock(),
            lbl_title=MagicMock(),
            btn_refresh=MagicMock(),
        )

        DashboardView._apply_responsive_density(dashboard)
        DashboardView._apply_responsive_density(dashboard)

        self.assertEqual(dashboard._density_key, "compact")
        dashboard.content_layout.setContentsMargins.assert_called_once_with(10, 10, 10, 10)
        dashboard.content_layout.setSpacing.assert_called_once_with(12)


if __name__ == "__main__":
    unittest.main()
