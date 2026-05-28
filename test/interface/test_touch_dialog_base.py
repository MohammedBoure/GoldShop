import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMessageBox, QPushButton

try:
    import qtawesome as qta  # noqa: F401
except ModuleNotFoundError:
    qta = types.ModuleType("qtawesome")
    qta.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qta

from ui.activation_dialog import ActivationDialog
from ui.dialogs.margin_update import MarginUpdateDialog
from ui.dialogs.touch_dialog import TouchDialogMixin


class TouchDialogHarness(TouchDialogMixin, QDialog):
    def __init__(self):
        super().__init__()
        self.input = QLineEdit(self)


class TouchDialogBaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_keyboard_button_reuses_virtual_keyboard(self):
        dialog = TouchDialogHarness()
        keyboard = MagicMock()
        keyboard.isVisible.return_value = True

        with patch("ui.tools.virtual_keyboard.VirtualKeyboardDialog", return_value=keyboard) as keyboard_type:
            button = dialog.add_keyboard_button(target=dialog.input)
            button.click()
            button.click()

        keyboard_type.assert_called_once_with(dialog)
        self.assertEqual(keyboard.show.call_count, 2)

    def test_numpad_button_opens_direct_numpad_for_target(self):
        dialog = TouchDialogHarness()
        pad = MagicMock()
        pad.exec.return_value = QDialog.Accepted

        with patch("ui.tools.virtual_numpad.VirtualNumpad", return_value=pad) as pad_type:
            button = dialog.create_numpad_button(dialog.input, "Montant")
            button.click()

        pad_type.assert_called_once()
        self.assertEqual(pad_type.call_args.args[0], "Montant")
        kwargs = pad_type.call_args.kwargs
        self.assertEqual(kwargs["mode"], "direct")
        self.assertIs(kwargs["target_widget"], dialog.input)
        pad.exec.assert_called_once_with()

    def test_dirty_reject_requires_confirmation(self):
        dialog = TouchDialogHarness()
        dialog.mark_dirty()

        with patch.object(QMessageBox, "question", return_value=QMessageBox.No) as question:
            dialog.reject()

        question.assert_called_once()
        self.assertTrue(dialog._touch_dirty)

    def test_activation_dialog_has_touch_keyboard_button_and_dirty_tracking(self):
        status = type("Status", (), {"request_code": "REQ-1", "reason": "trial_expired"})()
        dialog = ActivationDialog(status)

        self.assertGreaterEqual(dialog.activation_key_input.minimumHeight(), 46)
        self.assertFalse(dialog._touch_dirty)
        dialog.activation_key_input.setText("AAAA-BBBB")
        dialog.activation_key_input.textEdited.emit("AAAA-BBBB")
        self.assertTrue(dialog._touch_dirty)

    def test_margin_dialog_exposes_numpad_buttons_for_numeric_fields(self):
        manager = type("Manager", (), {"inventory": MagicMock()})()
        dialog = MarginUpdateDialog(manager)

        buttons = dialog.findChildren(QPushButton)
        numpad_buttons = [button for button in buttons if button.toolTip() == "Pav\u00e9 num\u00e9rique"]
        self.assertGreaterEqual(len(numpad_buttons), 3)


if __name__ == "__main__":
    unittest.main()
