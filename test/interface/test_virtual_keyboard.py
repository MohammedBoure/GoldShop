import sys
import types
import unittest
import os
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from PySide6.QtCore import QObject, QEvent
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPlainTextEdit, QSpinBox, QTextEdit

from ui.tools.virtual_keyboard import KeyboardFocusTracker, KeyboardTargetEventFilter, VirtualKeyboardDialog


class KeyboardHarness:
    toggle_direct_mode = VirtualKeyboardDialog.toggle_direct_mode
    add_char = VirtualKeyboardDialog.add_char
    backspace = VirtualKeyboardDialog.backspace
    simulate_enter = VirtualKeyboardDialog.simulate_enter
    toggle_shift = VirtualKeyboardDialog.toggle_shift
    move_left = VirtualKeyboardDialog.move_left
    move_right = VirtualKeyboardDialog.move_right

    def __init__(self, target=None):
        self.direct_mode = True
        self.is_shifted = False
        self.btn_mode = MagicMock()
        self.btn_mode.isChecked.return_value = True
        self.btn_accept = MagicMock()
        self.btn_cancel = MagicMock()
        self.btn_shift = MagicMock()
        self.display = MagicMock()
        self.letter_buttons = [(MagicMock(), "a"), (MagicMock(), "b")]
        self.get_target = MagicMock(return_value=target)
        self.accept = MagicMock()


class VirtualKeyboardLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_toggle_buffered_mode_displays_editor_and_validate_button(self):
        keyboard = KeyboardHarness()
        keyboard.btn_mode.isChecked.return_value = False

        keyboard.toggle_direct_mode()

        self.assertFalse(keyboard.direct_mode)
        keyboard.display.setVisible.assert_called_once_with(True)
        keyboard.btn_accept.setVisible.assert_called_once_with(True)

    def test_buffered_entry_applies_shift_and_backspace_to_display(self):
        keyboard = KeyboardHarness()
        keyboard.direct_mode = False
        keyboard.is_shifted = True

        keyboard.add_char("a")
        keyboard.backspace()

        keyboard.display.insert.assert_called_once_with("A")
        keyboard.display.backspace.assert_called_once_with()

    def test_direct_entry_and_backspace_operate_on_active_input(self):
        target = MagicMock()
        keyboard = KeyboardHarness(target)

        keyboard.add_char("B")
        keyboard.backspace()

        target.setFocus.assert_called()
        target.insert.assert_called_once_with("b")
        target.backspace.assert_called_once_with()

    def test_direct_enter_posts_keypress_and_release(self):
        target = MagicMock()
        keyboard = KeyboardHarness(target)

        with patch("ui.tools.virtual_keyboard.QApplication.postEvent") as post_event:
            keyboard.simulate_enter()

        self.assertEqual(post_event.call_count, 2)
        target.setFocus.assert_called_once_with()

    def test_buffered_enter_delegates_to_accept(self):
        keyboard = KeyboardHarness()
        keyboard.direct_mode = False

        keyboard.simulate_enter()

        keyboard.accept.assert_called_once_with()

    def test_shift_updates_visible_letter_keys(self):
        keyboard = KeyboardHarness()

        keyboard.toggle_shift()

        self.assertTrue(keyboard.is_shifted)
        keyboard.letter_buttons[0][0].setText.assert_called_once_with("A")
        keyboard.letter_buttons[1][0].setText.assert_called_once_with("B")

    def test_cursor_navigation_in_buffered_mode_moves_display_cursor(self):
        keyboard = KeyboardHarness()
        keyboard.direct_mode = False

        keyboard.move_left()
        keyboard.move_right()

        keyboard.display.cursorBackward.assert_called_once_with(False)
        keyboard.display.cursorForward.assert_called_once_with(False)

    def test_auto_open_tracker_opens_keyboard_for_text_focus_when_enabled(self):
        field = QLineEdit()
        self.addCleanup(field.deleteLater)
        KeyboardFocusTracker.configure_auto_open(True)

        try:
            with patch.object(KeyboardFocusTracker, "open_for_target") as open_for_target:
                KeyboardFocusTracker.track_focus(None, field)
        finally:
            KeyboardFocusTracker.configure_auto_open(False)

        self.assertIs(KeyboardFocusTracker.last_input_widget, field)
        open_for_target.assert_called_once_with(field)

    def test_auto_open_ignores_combo_boxes_unless_enabled(self):
        combo = QComboBox()
        combo.addItem("Normal")
        self.addCleanup(combo.deleteLater)
        KeyboardFocusTracker.configure_auto_open(True, {"combo_box": False})

        try:
            with patch.object(KeyboardFocusTracker, "open_for_target") as open_for_target:
                KeyboardFocusTracker.track_focus(None, combo)
        finally:
            KeyboardFocusTracker.configure_auto_open(False)

        open_for_target.assert_not_called()

        KeyboardFocusTracker.configure_auto_open(True, {"combo_box": True})
        try:
            with patch.object(KeyboardFocusTracker, "open_for_target") as open_for_target:
                KeyboardFocusTracker.track_focus(None, combo)
        finally:
            KeyboardFocusTracker.configure_auto_open(False)

        open_for_target.assert_called_once_with(combo)

    def test_auto_open_spin_box_follows_numeric_field_setting(self):
        spin = QSpinBox()
        self.addCleanup(spin.deleteLater)
        editor = spin.lineEdit()
        KeyboardFocusTracker.configure_auto_open(True, {"spin_box": True})

        try:
            with patch.object(KeyboardFocusTracker, "open_for_target") as open_for_target:
                KeyboardFocusTracker.track_focus(None, editor)
        finally:
            KeyboardFocusTracker.configure_auto_open(False)

        self.assertIs(KeyboardFocusTracker.last_input_widget, editor)
        open_for_target.assert_called_once_with(editor)

    def test_mouse_event_filter_switches_target_to_clicked_external_field(self):
        first = QLineEdit()
        second = QLineEdit()
        self.addCleanup(first.deleteLater)
        self.addCleanup(second.deleteLater)
        KeyboardFocusTracker.last_input_widget = first
        event_filter = KeyboardTargetEventFilter()

        event_filter.eventFilter(second, QEvent(QEvent.MouseButtonPress))

        self.assertIs(KeyboardFocusTracker.last_input_widget, second)

    def test_mouse_event_filter_ignores_non_widget_qobjects(self):
        event_filter = KeyboardTargetEventFilter()
        obj = QObject()

        self.assertFalse(event_filter.eventFilter(obj, QEvent(QEvent.FocusIn)))

    def test_text_edit_viewport_resolves_to_editable_text_target(self):
        editor = QTextEdit()
        self.addCleanup(editor.deleteLater)

        self.assertIs(KeyboardFocusTracker._target_for_widget(editor.viewport()), editor)

    def test_editable_combo_and_spinbox_resolve_to_internal_line_edit(self):
        combo = QComboBox()
        combo.setEditable(True)
        spin = QSpinBox()
        self.addCleanup(combo.deleteLater)
        self.addCleanup(spin.deleteLater)
        KeyboardFocusTracker.configure_targets({"editable_combo": True, "spin_box": True})

        self.assertIs(KeyboardFocusTracker._target_for_widget(combo.lineEdit()), combo.lineEdit())
        self.assertIs(KeyboardFocusTracker._target_for_widget(spin), spin.lineEdit())

        KeyboardFocusTracker.configure_targets()

    def test_manual_tracking_uses_editable_combo_and_spinbox_even_without_auto_targets(self):
        combo = QComboBox()
        combo.setEditable(True)
        spin = QSpinBox()
        self.addCleanup(combo.deleteLater)
        self.addCleanup(spin.deleteLater)
        KeyboardFocusTracker.configure_targets()

        self.assertTrue(KeyboardFocusTracker.track_widget(combo.lineEdit(), auto_open=False))
        self.assertIs(KeyboardFocusTracker.last_input_widget, combo.lineEdit())

        self.assertTrue(KeyboardFocusTracker.track_widget(spin, auto_open=False))
        self.assertIs(KeyboardFocusTracker.last_input_widget, spin.lineEdit())

    def test_direct_text_edit_entry_uses_selected_external_target(self):
        target = QPlainTextEdit()
        self.addCleanup(target.deleteLater)
        keyboard = KeyboardHarness(target)

        keyboard.add_char("A")
        keyboard.add_char("B")
        keyboard.backspace()

        self.assertEqual(target.toPlainText(), "a")

    def test_read_only_field_is_not_used_as_keyboard_target(self):
        target = QLineEdit()
        target.setReadOnly(True)
        self.addCleanup(target.deleteLater)
        KeyboardFocusTracker.last_input_widget = target

        keyboard = KeyboardHarness()
        keyboard.get_target = VirtualKeyboardDialog.get_target.__get__(keyboard, KeyboardHarness)

        self.assertIsNone(keyboard.get_target())


if __name__ == "__main__":
    unittest.main()
