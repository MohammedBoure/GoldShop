import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from openpyxl import load_workbook

from ui.touch_design import TOUCH_BUTTON_HEIGHT, TOUCH_TABLE_ROW_HEIGHT
from ui.widgets.reports import reports_view as reports_module
from ui.widgets.reports.reports_view import ReportsView


class ReportsViewTouchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_view(self, breakdown=None):
        reports = MagicMock()
        reports.get_custom_range_summary.return_value = {
            "sales_total": 1000,
            "cogs_total": 600,
            "expenses_total": 75,
            "expenses_breakdown": breakdown if breakdown is not None else [{
                "category": "Loyer",
                "original_amount": 75,
                "currency_code": "DZD",
                "amount_dzd": 75,
            }],
            "artisan_breakdown": [],
        }
        repairs = MagicMock()
        repairs.get_repair_statistics.return_value = {
            "total_revenue": 120,
            "total_cost": 50,
            "artisan_breakdown": [],
        }
        manager = SimpleNamespace(reports=reports, repairs=repairs)
        with patch.object(reports_module, "defer_initial_load"):
            view = ReportsView(manager)
        self.addCleanup(view.close)
        return view, manager

    def test_report_filters_actions_and_table_are_touch_sized(self):
        view, manager = self.make_view()
        view.date_start.setDate(QDate(2026, 1, 1))
        view.date_end.setDate(QDate(2026, 1, 31))

        view.generate_report()

        manager.reports.get_custom_range_summary.assert_called_once_with("2026-01-01", "2026-01-31")
        self.assertEqual(view.table.item(0, 0).text(), "Loyer")
        self.assertGreaterEqual(view.btn_generate.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(view.btn_export_xlsx.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(view.table.verticalHeader().defaultSectionSize(), TOUCH_TABLE_ROW_HEIGHT)
        self.assertEqual(view.btn_export_xlsx.property("permission_key"), "reports_export")

    def test_empty_expense_breakdown_shows_actionable_empty_state(self):
        view, _manager = self.make_view(breakdown=[])

        view.generate_report()

        self.assertEqual(view.table.rowCount(), 1)
        self.assertIn("Aucune depense", view.table.item(0, 0).text())

    def test_xlsx_export_writes_current_report(self):
        view, _manager = self.make_view()
        view.generate_report()

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rapport.xlsx"
            with (
                patch(
                    "ui.widgets.reports.reports_view.QFileDialog.getSaveFileName",
                    return_value=(str(path), "xlsx"),
                ),
                patch("ui.widgets.reports.reports_view.QMessageBox.information"),
            ):
                view.export_report_xlsx()

            workbook = load_workbook(path)
            sheet = workbook["Rapport"]
            self.assertEqual(sheet["A7"].value, "Loyer")

    def test_print_failure_explains_retry_action(self):
        view, _manager = self.make_view()
        view.generate_report()

        with (
            patch.object(view, "_send_to_printer", side_effect=RuntimeError("offline")),
            patch("ui.widgets.reports.reports_view.QMessageBox.warning") as warning,
        ):
            view.print_report()

        warning.assert_called_once()
        self.assertIn("reessayer", warning.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
