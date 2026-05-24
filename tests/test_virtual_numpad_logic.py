import unittest
from unittest.mock import MagicMock

from ui.tools.virtual_numpad import VirtualNumpad


class TextTarget:
    def __init__(self):
        self.values = []

    def setText(self, value):
        self.values.append(value)


class NumberTarget:
    def __init__(self):
        self.values = []

    def setValue(self, value):
        self.values.append(value)


class NumpadHarness:
    _sync_with_target = VirtualNumpad._sync_with_target
    append_char = VirtualNumpad.append_char
    clear_display = VirtualNumpad.clear_display
    backspace = VirtualNumpad.backspace
    get_value = VirtualNumpad.get_value

    def __init__(self, value="", allow_leading_zero=True, target=None):
        self.value = value
        self.allow_leading_zero = allow_leading_zero
        self.is_new_entry = bool(value)
        self.display = MagicMock()
        self.mode = "direct" if target is not None else "dialog"
        self.target_widget = target


class VirtualNumpadLogicTests(unittest.TestCase):
    def test_first_digit_replaces_initial_value(self):
        pad = NumpadHarness("45")

        pad.append_char("7")

        self.assertEqual(pad.value, "7")
        pad.display.setText.assert_called_once_with("7")

    def test_decimal_entry_starts_with_zero_and_rejects_second_separator(self):
        pad = NumpadHarness()

        pad.append_char(".")
        pad.append_char("5")
        pad.append_char(".")

        self.assertEqual(pad.value, "0.5")

    def test_disabled_leading_zero_is_replaced_by_next_digit(self):
        pad = NumpadHarness(allow_leading_zero=False)
        pad.value = "0"
        pad.is_new_entry = False

        pad.append_char("8")

        self.assertEqual(pad.value, "8")

    def test_clear_direct_text_target_preserves_empty_input_when_allowed(self):
        target = TextTarget()
        pad = NumpadHarness("12", target=target)

        pad.clear_display()

        self.assertEqual(pad.get_value(), "")
        self.assertEqual(target.values[-1], "")

    def test_clear_numeric_target_writes_zero(self):
        target = NumberTarget()
        pad = NumpadHarness("12", target=target)

        pad.clear_display()

        self.assertEqual(target.values[-1], 0.0)

    def test_backspace_updates_direct_numeric_target(self):
        target = NumberTarget()
        pad = NumpadHarness("12.5", target=target)
        pad.is_new_entry = False

        pad.backspace()

        self.assertEqual(pad.value, "12.")
        self.assertEqual(target.values[-1], 12.0)

    def test_empty_value_returns_zero_when_leading_zero_is_disabled(self):
        pad = NumpadHarness(allow_leading_zero=False)

        self.assertEqual(pad.get_value(), "0")


if __name__ == "__main__":
    unittest.main()
