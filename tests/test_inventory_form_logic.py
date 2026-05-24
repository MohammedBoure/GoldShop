import json
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.inventory.tabs_batches.price_calculator import PriceCalculator
from ui.widgets.inventory.tabs_batches import state_manager


class PriceCalculatorTests(unittest.TestCase):
    def test_fixed_margin_is_applied_for_every_gram(self):
        total_cost, selling_price = PriceCalculator.compute(2.5, 100, 20, 15, "FIXED")
        self.assertEqual(total_cost, 300.0)
        self.assertEqual(selling_price, 337.5)

    def test_percentage_margin_is_based_on_combined_unit_cost(self):
        total_cost, selling_price = PriceCalculator.compute(3, 100, 20, 25, "PERCENTAGE")
        self.assertEqual(total_cost, 360)
        self.assertEqual(selling_price, 450)

    def test_zero_weight_produces_no_cost_or_sale_value(self):
        self.assertEqual(PriceCalculator.compute(0, 100, 20, 30, "FIXED"), (0, 0))


class StateManagerTests(unittest.TestCase):
    def test_save_and_load_round_trip_uses_runtime_state_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_dir = os.path.join(temp_dir, "runtime")
            state_file = os.path.join(runtime_dir, "inventory_last_state.json")
            legacy_file = os.path.join(temp_dir, "legacy.json")
            state = {"name": "Ring", "weight": 2.5}
            with patch.object(state_manager, "RUNTIME_DIR", runtime_dir), patch.object(
                state_manager, "STATE_FILE", state_file
            ), patch.object(state_manager, "LEGACY_STATE_FILE", legacy_file):
                state_manager.StateManager.save(state)
                self.assertEqual(state_manager.StateManager.load(), state)
            with open(state_file, "r", encoding="utf-8") as saved:
                self.assertEqual(json.load(saved), state)

    def test_load_uses_legacy_file_when_runtime_state_does_not_exist(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_file = os.path.join(temp_dir, "runtime", "missing.json")
            legacy_file = os.path.join(temp_dir, "legacy.json")
            with open(legacy_file, "w", encoding="utf-8") as saved:
                json.dump({"barcode": "A-10"}, saved)
            with patch.object(state_manager, "STATE_FILE", runtime_file), patch.object(
                state_manager, "LEGACY_STATE_FILE", legacy_file
            ):
                self.assertEqual(state_manager.StateManager.load(), {"barcode": "A-10"})

    def test_invalid_saved_json_is_treated_as_empty_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = os.path.join(temp_dir, "broken.json")
            with open(state_file, "w", encoding="utf-8") as saved:
                saved.write("{broken")
            with patch.object(state_manager, "STATE_FILE", state_file), patch.object(
                state_manager, "LEGACY_STATE_FILE", os.path.join(temp_dir, "none.json")
            ), patch("builtins.print"):
                self.assertEqual(state_manager.StateManager.load(), {})


if __name__ == "__main__":
    unittest.main()
