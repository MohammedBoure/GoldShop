import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from PySide6.QtWidgets import QMessageBox

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.dialogs.price_update import PriceUpdateDialog


class FakeCombo:
    def __init__(self, data=None, index=0):
        self.items = []
        self._data = data
        self._index = index
        self.enabled = None

    def clear(self):
        self.items = []

    def addItem(self, text, data):
        self.items.append((text, data))

    def count(self):
        return len(self.items)

    def setCurrentIndex(self, index):
        self._index = index

    def currentIndex(self):
        return self._index

    def currentData(self):
        if self.items:
            return self.items[self._index][1]
        return self._data

    def setEnabled(self, enabled):
        self.enabled = enabled


def checked_widget(checked=False):
    widget = MagicMock()
    widget.isChecked.return_value = checked
    return widget


def value_widget(value=0.0):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


class PriceHarness:
    toggle_margin_inputs = PriceUpdateDialog.toggle_margin_inputs
    filter_metals_by_category = PriceUpdateDialog.filter_metals_by_category
    on_target_changed = PriceUpdateDialog.on_target_changed
    on_operation_changed = PriceUpdateDialog.on_operation_changed
    save_current_settings = PriceUpdateDialog.save_current_settings
    apply_update = PriceUpdateDialog.apply_update

    def __init__(self):
        self.manager = SimpleNamespace(
            inventory=MagicMock(),
            currencies=MagicMock(),
        )
        self.settings = MagicMock()
        self.tabs = MagicMock()
        self.tabs.currentIndex.return_value = 0
        self.combo_ref_metal = FakeCombo(data=750)
        self.spin_ref_price = value_widget(10000)
        self.chk_update_currency = checked_widget(True)
        self.bg_mode = MagicMock()
        self.bg_mode.checkedId.return_value = 0
        self.bg_metal_cat = MagicMock()
        self.bg_metal_cat.checkedId.return_value = 1
        self.spin_pct_margin = value_widget()
        self.spin_mix_margin = value_widget()
        self.metals = []
        self.checkboxes = {}
        self.radio_cat_gold = checked_widget(True)
        self.radio_cat_silver = checked_widget(False)
        self.bg_target = MagicMock()
        self.bg_target.checkedId.return_value = 1
        self.combo_cats = FakeCombo(data=7)
        self.combo_metals = FakeCombo(data=8)
        self.combo_operation = FakeCombo(index=0)
        self.spin_value = value_widget()
        self.accept = MagicMock()


class PriceUpdateSelectionTests(unittest.TestCase):
    def test_margin_mode_enables_only_relevant_adjustment_field(self):
        dialog = PriceHarness()
        dialog.bg_mode.checkedId.return_value = 1

        dialog.toggle_margin_inputs()

        dialog.spin_pct_margin.setEnabled.assert_called_once_with(True)
        dialog.spin_mix_margin.setEnabled.assert_called_once_with(False)

    def test_gold_category_filters_reference_combo_and_selection_boxes(self):
        dialog = PriceHarness()
        dialog.metals = [
            {"id": 1, "name": "Gold 18", "purity_value": 750, "metal_category": "GOLD"},
            {"id": 2, "name": "Silver", "purity_value": 925, "metal_category": "SILVER"},
            {"id": 3, "name": "Gold 21", "purity_value": 875, "metal_category": "GOLD"},
        ]
        gold = MagicMock()
        gold.metal_category = "GOLD"
        silver = MagicMock()
        silver.metal_category = "SILVER"
        dialog.checkboxes = {1: gold, 2: silver}

        dialog.filter_metals_by_category()

        self.assertEqual([data for _, data in dialog.combo_ref_metal.items], [750.0, 875.0])
        self.assertEqual(dialog.combo_ref_metal.currentData(), 750.0)
        gold.setVisible.assert_called_once_with(True)
        gold.setChecked.assert_called_once_with(True)
        silver.setVisible.assert_called_once_with(False)
        silver.setChecked.assert_called_once_with(False)

    def test_target_and_operation_controls_follow_selected_modes(self):
        dialog = PriceHarness()
        dialog.bg_target.checkedId.return_value = 3
        dialog.combo_operation._index = 1

        dialog.on_target_changed()
        dialog.on_operation_changed()

        self.assertFalse(dialog.combo_cats.enabled)
        self.assertTrue(dialog.combo_metals.enabled)
        dialog.spin_value.setSuffix.assert_called_once_with(" DA")
        dialog.spin_value.setRange.assert_called_once_with(-1000000, 1000000)

    def test_settings_save_includes_only_checked_metal_ids(self):
        dialog = PriceHarness()
        dialog.checkboxes = {4: checked_widget(True), 7: checked_widget(False)}

        dialog.save_current_settings()

        dialog.settings.setValue.assert_any_call("selected_metals", [4])
        dialog.settings.setValue.assert_any_call("ref_price", 10000)


class PriceUpdateExecutionTests(unittest.TestCase):
    def test_market_price_rejects_update_without_selected_metal(self):
        dialog = PriceHarness()

        with patch("ui.dialogs.price_update.QMessageBox.warning") as warning:
            dialog.apply_update()

        warning.assert_called_once()
        dialog.manager.inventory.update_prices_by_reference.assert_not_called()

    def test_market_price_updates_both_margin_types_and_system_gold_rate(self):
        dialog = PriceHarness()
        selected = checked_widget(True)
        dialog.checkboxes = {5: selected}
        dialog.manager.inventory.update_prices_by_reference.side_effect = [2, 3]
        dialog.manager.currencies.get_all_currencies.return_value = [{"id": 9, "code": "OR"}]

        with (
            patch("ui.dialogs.price_update.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.price_update.QMessageBox.information") as information,
        ):
            dialog.apply_update()

        self.assertEqual(dialog.manager.inventory.update_prices_by_reference.call_count, 2)
        dialog.manager.inventory.update_prices_by_reference.assert_has_calls([
            call(
                reference_purity=750,
                new_price=10000,
                target_metal_ids=[5],
                target_margin_type="PERCENTAGE",
                margin_adjustment=0.0,
            ),
            call(
                reference_purity=750,
                new_price=10000,
                target_metal_ids=[5],
                target_margin_type="FIXED",
                margin_adjustment=0.0,
            ),
        ])
        dialog.manager.currencies.update_exchange_rate.assert_called_once_with(9, 10000)
        information.assert_called_once()
        dialog.accept.assert_called_once_with()

    def test_direct_margin_adjustment_targets_selected_category(self):
        dialog = PriceHarness()
        dialog.tabs.currentIndex.return_value = 1
        dialog.spin_value.value.return_value = -15
        dialog.bg_target.checkedId.return_value = 2
        dialog.combo_operation._index = 0
        dialog.manager.inventory.bulk_update_prices.return_value = 6

        with (
            patch("ui.dialogs.price_update.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.price_update.QMessageBox.information"),
        ):
            dialog.apply_update()

        dialog.manager.inventory.bulk_update_prices.assert_called_once_with(
            target_type="CATEGORY",
            target_id=7,
            operation_type=0,
            value=-15,
        )
        dialog.accept.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
