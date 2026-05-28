import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QTableWidget

from ui import touch_design


class TouchDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_touch_mode_defaults_to_enabled_and_respects_config(self):
        self.assertTrue(touch_design.is_touch_mode_enabled())
        self.assertTrue(touch_design.is_touch_mode_enabled({"touch_mode": "yes"}))
        self.assertFalse(touch_design.is_touch_mode_enabled({"touch_mode": "false"}))
        self.assertFalse(touch_design.is_touch_mode_enabled({"touch_mode": 0}))

    def test_button_defaults_apply_touch_size_and_roles(self):
        button = QPushButton("Valider")

        result = touch_design.apply_touch_button_defaults(button, primary=True)

        self.assertIs(result, button)
        self.assertGreaterEqual(button.minimumHeight(), touch_design.TOUCH_BUTTON_HEIGHT)
        self.assertEqual(button.cursor().shape(), Qt.PointingHandCursor)
        self.assertTrue(button.property(touch_design.TOUCH_APPLIED_PROPERTY))
        self.assertTrue(button.property("primary"))

    def test_input_defaults_apply_touch_height(self):
        field = QLineEdit()

        result = touch_design.apply_touch_input_defaults(field)

        self.assertIs(result, field)
        self.assertGreaterEqual(field.minimumHeight(), touch_design.TOUCH_INPUT_HEIGHT)
        self.assertTrue(field.property(touch_design.TOUCH_APPLIED_PROPERTY))

    def test_table_defaults_apply_row_height_selection_and_scroll(self):
        table = QTableWidget(2, 2)

        with patch.object(touch_design, "configure_touch_scroll") as configure_scroll:
            result = touch_design.apply_touch_table_defaults(table)

        self.assertIs(result, table)
        self.assertGreaterEqual(
            table.verticalHeader().defaultSectionSize(),
            touch_design.TOUCH_TABLE_ROW_HEIGHT,
        )
        self.assertEqual(table.selectionBehavior(), QTableWidget.SelectRows)
        self.assertEqual(table.selectionMode(), QTableWidget.SingleSelection)
        self.assertTrue(table.alternatingRowColors())
        configure_scroll.assert_called_once_with(table)

    def test_stylesheet_snippets_expose_touch_sizes(self):
        self.assertIn(str(touch_design.TOUCH_BUTTON_HEIGHT), touch_design.touch_button_stylesheet())
        self.assertIn(str(touch_design.TOUCH_INPUT_HEIGHT), touch_design.touch_input_stylesheet())
        self.assertIn(str(touch_design.TOUCH_TABLE_ROW_HEIGHT), touch_design.touch_table_stylesheet())


if __name__ == "__main__":
    unittest.main()
