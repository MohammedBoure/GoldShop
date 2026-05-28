import tempfile
import textwrap
import unittest
from pathlib import Path

from scripts.maintenance.analyze_touch_dialogs import analyze_dialogs


class TouchDialogInventoryTests(unittest.TestCase):
    def test_text_input_dialog_without_keyboard_is_flagged(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "dialogs.py").write_text(
                textwrap.dedent(
                    """
                    from PySide6.QtWidgets import QDialog, QLineEdit

                    class CustomerDialog(QDialog):
                        def __init__(self):
                            super().__init__()
                            self.name = QLineEdit()
                    """
                ),
                encoding="utf-8",
            )

            report = analyze_dialogs(root, root)

        self.assertEqual(report["dialog_count"], 1)
        self.assertIn("NEEDS_KEYBOARD", report["dialogs"][0]["findings"])

    def test_numeric_dialog_with_numpad_is_not_flagged_for_numpad(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "dialogs.py").write_text(
                textwrap.dedent(
                    """
                    from PySide6.QtWidgets import QDialog, QDoubleSpinBox
                    from ui.tools.virtual_numpad import VirtualNumpad

                    class AmountDialog(QDialog):
                        def __init__(self):
                            super().__init__()
                            self.amount = QDoubleSpinBox()

                        def open_numpad(self):
                            return VirtualNumpad("Montant", target_widget=self.amount)
                    """
                ),
                encoding="utf-8",
            )

            report = analyze_dialogs(root, root)

        self.assertEqual(report["dialog_count"], 1)
        self.assertNotIn("NEEDS_NUMPAD", report["dialogs"][0]["findings"])

    def test_large_table_dialog_without_scroll_is_flagged_for_layout(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "dialogs.py").write_text(
                textwrap.dedent(
                    """
                    from PySide6.QtWidgets import QDialog, QTableWidget

                    class StatementDialog(QDialog):
                        def __init__(self):
                            super().__init__()
                            self.table = QTableWidget()
                    """
                ),
                encoding="utf-8",
            )

            report = analyze_dialogs(root, root)

        self.assertEqual(report["dialog_count"], 1)
        self.assertIn("NEEDS_LAYOUT_FIX", report["dialogs"][0]["findings"])


if __name__ == "__main__":
    unittest.main()
