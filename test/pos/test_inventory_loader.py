import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.sales.POS.pos_inventory_loader import POSInventoryLoader
from test.support import FakeConnection, FakeDB, ScriptedCursor


class InventoryLoaderHarness(POSInventoryLoader):
    def __init__(self, items=None):
        self.filter_min_weight = None
        self.filter_max_weight = None
        self.products_cache = {}
        self.product_completer = MagicMock()
        self.inp_barcode = MagicMock()
        self.add_item_to_cart_logic = MagicMock()
        self.force_clear_barcode = MagicMock()
        self.connection = FakeConnection(ScriptedCursor())
        inventory = MagicMock()
        inventory.get_inventory_paginated.return_value = (items or [], 0, 0.0)
        self.manager = SimpleNamespace(
            inventory=inventory,
            client_payments=MagicMock(),
            sale_items=MagicMock(),
            db=FakeDB(self.connection),
        )


class POSInventoryStockTests(unittest.TestCase):
    def test_cache_builds_descriptive_completions_for_returned_items(self):
        harness = InventoryLoaderHarness([
            {"barcode": "W1", "name": "Ring", "item_type": "WEIGHT", "remaining_weight": 2.5, "metal_type_name": "Or"},
            {"barcode": "P1", "name": "Watch", "item_type": "PIECE", "remaining_quantity": 1},
        ])
        harness.load_inventory_cache()
        self.assertEqual(set(harness.products_cache), {"W1", "P1"})
        model = harness.product_completer.setModel.call_args.args[0]
        self.assertEqual(model.stringList(), ["W1 | Ring [Or] | 2.50g", "P1 | Watch"])
        options = harness.manager.inventory.get_inventory_paginated.call_args.kwargs
        self.assertFalse(options["show_zero_stock"])

    def test_weight_filter_passes_bounds_and_excludes_piece_items(self):
        harness = InventoryLoaderHarness([
            {"barcode": "W1", "name": "Ring", "item_type": "WEIGHT", "remaining_weight": 3},
            {"barcode": "P1", "name": "Watch", "item_type": "PIECE", "remaining_quantity": 2},
        ])
        harness.filter_min_weight = 2
        harness.filter_max_weight = 4
        harness.load_inventory_cache()
        self.assertEqual(set(harness.products_cache), {"W1"})


class POSInventoryBarcodeTests(unittest.TestCase):
    def test_available_barcode_commits_fresh_read_and_adds_item_to_cart(self):
        harness = InventoryLoaderHarness()
        item = {"id": 4, "status": "Available", "item_type": "WEIGHT", "remaining_weight": 1}
        harness.manager.inventory.get_item_by_barcode.return_value = item
        harness.product_completer.popup.return_value.isVisible.return_value = True
        with patch("ui.widgets.sales.POS.pos_inventory_loader.QTimer.singleShot") as single_shot:
            harness.process_barcode("A-4")
        self.assertEqual(harness.connection.commits, 1)
        harness.add_item_to_cart_logic.assert_called_once_with(item)
        harness.product_completer.popup.return_value.hide.assert_called_once_with()
        harness.force_clear_barcode.assert_called_once_with()
        single_shot.assert_called_once_with(0, harness.force_clear_barcode)

    def test_partial_sale_receives_exact_debt_details_before_cart_add(self):
        harness = InventoryLoaderHarness()
        item = {"id": 7, "status": "Partially_Sold", "item_type": "WEIGHT", "remaining_weight": 2}
        harness.manager.inventory.get_item_by_barcode.return_value = item
        harness.manager.client_payments.get_open_product_versement_for_inventory.return_value = None
        harness.manager.sale_items.get_item_debt_details.return_value = {"exact_remaining_debt": 90}
        harness.product_completer.popup.return_value.isVisible.return_value = False
        with patch("ui.widgets.sales.POS.pos_inventory_loader.QTimer.singleShot"):
            harness.process_barcode("PART")
        added = harness.add_item_to_cart_logic.call_args.args[0]
        self.assertEqual(added["exact_remaining_debt"], 90)
        harness.manager.sale_items.get_item_debt_details.assert_called_once_with(7)

    def test_partial_product_versement_uses_versement_item_weight_remainder(self):
        harness = InventoryLoaderHarness()
        item = {
            "id": 7,
            "status": "Partially_Sold",
            "item_type": "WEIGHT",
            "remaining_weight": 10,
            "weight": 10,
        }
        harness.manager.inventory.get_item_by_barcode.return_value = item
        harness.manager.client_payments.get_open_product_versement_for_inventory.return_value = {
            "client_versement_id": 44,
            "document_number": "V-00044",
            "item_total_amount": 1000,
            "paid_amount": 900,
            "item_paid_amount": 400,
            "item_remaining_amount": 600,
            "item_total_weight": 10,
            "item_paid_weight": 4,
            "item_remaining_weight": 6,
        }
        harness.product_completer.popup.return_value.isVisible.return_value = False

        with patch("ui.widgets.sales.POS.pos_inventory_loader.QTimer.singleShot"):
            harness.process_barcode("PART")

        added = harness.add_item_to_cart_logic.call_args.args[0]
        self.assertEqual(added["client_versement_id"], 44)
        self.assertEqual(added["versement_number"], "V-00044")
        self.assertEqual(added["paid_weight"], 4.0)
        self.assertEqual(added["purchased_weight"], 4.0)
        self.assertEqual(added["remaining_weight"], 6.0)
        self.assertEqual(added["exact_remaining_debt"], 600.0)
        harness.manager.sale_items.get_item_debt_details.assert_not_called()

    def test_unavailable_item_warns_and_is_not_added(self):
        harness = InventoryLoaderHarness()
        harness.manager.inventory.get_item_by_barcode.return_value = {
            "status": "Sold", "item_type": "PIECE", "remaining_quantity": 0
        }
        with patch("ui.widgets.sales.POS.pos_inventory_loader.QMessageBox.warning") as warning:
            harness.process_barcode("SOLD")
        warning.assert_called_once()
        harness.add_item_to_cart_logic.assert_not_called()
        harness.force_clear_barcode.assert_called_once_with()

    def test_unknown_barcode_keeps_text_selected_for_correction(self):
        harness = InventoryLoaderHarness()
        harness.manager.inventory.get_item_by_barcode.return_value = None
        with patch("ui.widgets.sales.POS.pos_inventory_loader.QMessageBox.warning") as warning:
            harness.process_barcode("UNKNOWN")
        warning.assert_called_once()
        harness.inp_barcode.setFocus.assert_called_once_with()
        harness.inp_barcode.selectAll.assert_called_once_with()

    def test_completer_selection_extracts_barcode_before_processing(self):
        harness = InventoryLoaderHarness()
        harness.process_barcode = MagicMock()
        harness.on_completer_activated("A-10 | Bague [Or] | 3.00g")
        harness.inp_barcode.setText.assert_called_once_with("A-10")
        harness.process_barcode.assert_called_once_with("A-10")

    def test_exact_cached_text_auto_adds_but_partial_search_does_not(self):
        harness = InventoryLoaderHarness()
        harness.products_cache = {"A-10": {"id": 10}}
        harness.process_barcode = MagicMock()
        harness.on_text_changed_auto_add("A")
        harness.on_text_changed_auto_add(" A-10 ")
        harness.process_barcode.assert_called_once_with("A-10")

    def test_entered_completion_string_uses_its_barcode_prefix(self):
        harness = InventoryLoaderHarness()
        harness.process_barcode = MagicMock()
        harness.inp_barcode.text.return_value = "A-11 | Collier [Or] | 4.00g"
        harness.on_barcode_entered()
        harness.process_barcode.assert_called_once_with("A-11")

    def test_clear_barcode_temporarily_blocks_auto_add_signal_and_refocuses_input(self):
        harness = InventoryLoaderHarness()
        POSInventoryLoader.force_clear_barcode(harness)
        self.assertEqual(
            harness.inp_barcode.blockSignals.call_args_list,
            [call(True), call(False)],
        )
        harness.inp_barcode.clear.assert_called_once_with()
        harness.inp_barcode.setFocus.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
