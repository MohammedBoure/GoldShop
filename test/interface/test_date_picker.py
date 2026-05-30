import os
import sys
import types
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from PySide6.QtCore import QDate, QDateTime, QPoint, QTime
from PySide6.QtWidgets import QApplication, QDateEdit, QDateTimeEdit, QDialog

from ui.tools import date_picker
from ui.tools.date_picker import DatePickerDialog, install_custom_date_picker


class DatePickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_tracks_selected_date_and_month_navigation(self):
        dialog = DatePickerDialog(QDate(2026, 5, 30))
        self.addCleanup(dialog.deleteLater)

        dialog._shift_months(1)

        self.assertEqual(dialog.selected_date(), QDate(2026, 6, 30))
        self.assertEqual(dialog.calendar.selectedDate(), QDate(2026, 6, 30))

    def test_dialog_clamps_date_to_editor_range(self):
        dialog = DatePickerDialog(
            QDate(2026, 1, 1),
            minimum_date=QDate(2026, 5, 1),
            maximum_date=QDate(2026, 5, 31),
        )
        self.addCleanup(dialog.deleteLater)

        self.assertEqual(dialog.selected_date(), QDate(2026, 5, 1))
        dialog._set_date(QDate(2026, 12, 1))
        self.assertEqual(dialog.selected_date(), QDate(2026, 5, 31))

    def test_filter_applies_selected_date_to_date_edit(self):
        editor = QDateEdit(QDate(2026, 5, 30))
        editor.setCalendarPopup(True)
        self.addCleanup(editor.deleteLater)
        fake_dialog = _FakeAcceptedDialog(QDate(2026, 6, 2))
        event_filter = date_picker.DatePickerEventFilter()

        with patch("ui.tools.date_picker.DatePickerDialog", return_value=fake_dialog):
            self.assertTrue(event_filter.open_for_editor(editor))

        self.assertEqual(editor.date(), QDate(2026, 6, 2))

    def test_filter_preserves_time_for_datetime_edit(self):
        editor = QDateTimeEdit(QDateTime(QDate(2026, 5, 30), QTime(14, 45, 12)))
        editor.setCalendarPopup(True)
        self.addCleanup(editor.deleteLater)
        fake_dialog = _FakeAcceptedDialog(QDate(2026, 6, 2))
        event_filter = date_picker.DatePickerEventFilter()

        with patch("ui.tools.date_picker.DatePickerDialog", return_value=fake_dialog):
            self.assertTrue(event_filter.open_for_editor(editor))

        self.assertEqual(editor.date(), QDate(2026, 6, 2))
        self.assertEqual(editor.time(), QTime(14, 45, 12))

    def test_filter_ignores_editors_without_calendar_popup(self):
        editor = QDateEdit(QDate(2026, 5, 30))
        self.addCleanup(editor.deleteLater)
        event_filter = date_picker.DatePickerEventFilter()

        self.assertFalse(event_filter.open_for_editor(editor))
        self.assertEqual(editor.date(), QDate(2026, 5, 30))

    def test_calendar_button_hit_test_uses_right_edge_fallback(self):
        editor = QDateEdit(QDate(2026, 5, 30))
        self.addCleanup(editor.deleteLater)
        editor.resize(160, 42)

        self.assertTrue(date_picker._is_calendar_button_click(editor, QPoint(150, 20)))
        self.assertFalse(date_picker._is_calendar_button_click(editor, QPoint(10, 20)))

    def test_installer_is_idempotent(self):
        existing = getattr(self.app, date_picker._FILTER_ATTR, None)
        if existing is not None:
            self.app.removeEventFilter(existing)
            delattr(self.app, date_picker._FILTER_ATTR)

        event_filter = install_custom_date_picker(self.app)
        self.addCleanup(self.app.removeEventFilter, event_filter)
        self.addCleanup(lambda: hasattr(self.app, date_picker._FILTER_ATTR) and delattr(self.app, date_picker._FILTER_ATTR))

        self.assertIs(event_filter, install_custom_date_picker(self.app))


class _FakeAcceptedDialog:
    def __init__(self, selected_date):
        self._selected_date = selected_date

    def exec(self):
        return QDialog.Accepted

    def selected_date(self):
        return self._selected_date


if __name__ == "__main__":
    unittest.main()
