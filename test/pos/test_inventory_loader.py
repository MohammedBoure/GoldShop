import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QDialog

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
    def test_stock_detection_handles_piece_weight_zero_and_invalid_values(self):
        cases = [
            ({"item_type": "PIECE", "remaining_quantity": 2}, True),
            ({"item_type": "PIECE", "remaining_quantity": 0}, False),
            ({"item_type": "PIECE", "remaining_quantity": "bad"}, False),
            ({"item_type": "WEIGHT", "remaining_weight": 0.75}, True),
            ({"item_type": "WEIGHT", "remaining_weight": 0}, False),
            ({"item_type": "WEIGHT", "remaining_weight": object()}, False),
        ]
        for item, expected in cases:
            with self.subTest(item=item):
                self.assertIs(POSInventoryLoader._has_real_stock(item), expected)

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
            {"barcode": "W2", "name": "Heavy", "item_type": "WEIGHT", "remaining_weight": 8},
            {"barcode": "P1", "name": "Watch", "item_type": "PIECE", "remaining_quantity": 2},
        ])
        harness.filter_min_weight = 2
        harness.filter_max_weight = 4
        harness.load_inventory_cache()
        self.assertEqual(set(harness.products_cache), {"W1"})

    def test_cache_skips_items_without_real_stock_or_barcode(self):
        harness = InventoryLoaderHarness([
            {"barcode": "ZERO", "name": "Zero", "item_type": "WEIGHT", "remaining_weight": 0},
            {"barcode": "BADW", "name": "Bad weight", "item_type": "WEIGHT", "remaining_weight": "bad"},
            {"barcode": "BADQ", "name": "Bad qty", "item_type": "PIECE", "remaining_quantity": "bad"},
            {"barcode": " ", "name": "No code", "item_type": "WEIGHT", "remaining_weight": 2},
        ])

        harness.load_inventory_cache()

        self.assertEqual(harness.products_cache, {})
        model = harness.product_completer.setModel.call_args.args[0]
        self.assertEqual(model.stringList(), [])

    def test_cache_failure_keeps_empty_completer_model(self):
        harness = InventoryLoaderHarness()
        harness.manager.inventory.get_inventory_paginated.side_effect = RuntimeError("offline")

        with patch("builtins.print") as printer:
            harness.load_inventory_cache()

        self.assertEqual(harness.products_cache, {})
        self.assertIn("Erreur Cache: offline", printer.call_args.args[0])
        model = harness.product_completer.setModel.call_args.args[0]
        self.assertEqual(model.stringList(), [])

    def test_weight_filter_dialog_applies_and_clears_bounds(self):
        harness = InventoryLoaderHarness()
        harness.btn_weight_filter = MagicMock()
        harness.load_inventory_cache = MagicMock()

        with patch("ui.widgets.sales.weight_filter_dialog.WeightFilterDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.cleared = False
            dialog_type.return_value.val_min = 1.25
            dialog_type.return_value.val_max = 3.75
            harness.open_weight_filter()

        self.assertEqual(harness.filter_min_weight, 1.25)
        self.assertEqual(harness.filter_max_weight, 3.75)
        self.assertIn("#e67e22", harness.btn_weight_filter.setStyleSheet.call_args.args[0])
        harness.load_inventory_cache.assert_called_once_with()
        harness.inp_barcode.setFocus.assert_called_once_with()

        harness.load_inventory_cache.reset_mock()
        harness.inp_barcode.setFocus.reset_mock()
        with patch("ui.widgets.sales.weight_filter_dialog.WeightFilterDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.cleared = True
            harness.open_weight_filter()

        self.assertIsNone(harness.filter_min_weight)
        self.assertIsNone(harness.filter_max_weight)
        self.assertIn("#7f8c8d", harness.btn_weight_filter.setStyleSheet.call_args.args[0])
        harness.load_inventory_cache.assert_called_once_with()
        harness.inp_barcode.setFocus.assert_called_once_with()

    def test_rejected_weight_filter_dialog_leaves_cache_unchanged(self):
        harness = InventoryLoaderHarness()
        harness.btn_weight_filter = MagicMock()
        harness.load_inventory_cache = MagicMock()

        with patch("ui.widgets.sales.weight_filter_dialog.WeightFilterDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Rejected
            harness.open_weight_filter()

        harness.load_inventory_cache.assert_not_called()
        harness.inp_barcode.setFocus.assert_not_called()


class POSInventoryBarcodeTests(unittest.TestCase):
    def test_event_filter_converts_azerty_digit_keys_before_qlineedit_receives_them(self):
        harness = InventoryLoaderHarness()
        event = SimpleNamespace(
            type=lambda: QEvent.Type.KeyPress,
            text=lambda: "&",
        )

        handled = POSInventoryLoader.eventFilter(harness, harness.inp_barcode, event)

        self.assertTrue(handled)
        harness.inp_barcode.insert.assert_called_once_with("1")

    def test_event_filter_delegates_unhandled_events_to_next_mro_class(self):
        class EventFilterBase:
            def eventFilter(self, obj, event):
                self.delegated = (obj, event)
                return "delegated"

        class EventFilterHarness(POSInventoryLoader, EventFilterBase):
            pass

        harness = EventFilterHarness()
        harness.inp_barcode = MagicMock()
        obj = MagicMock()
        event = SimpleNamespace(type=lambda: QEvent.Type.MouseButtonPress)

        self.assertEqual(harness.eventFilter(obj, event), "delegated")
        self.assertEqual(harness.delegated, (obj, event))

    def test_empty_or_non_exact_barcode_input_does_not_process(self):
        harness = InventoryLoaderHarness()
        harness.products_cache = {"A-10": {"id": 10}}
        harness.process_barcode = MagicMock()

        harness.on_text_changed_auto_add("  ")
        harness.on_text_changed_auto_add("A")
        harness.on_completer_activated("A-10")
        harness.inp_barcode.text.return_value = "  "
        harness.on_barcode_entered()

        harness.process_barcode.assert_not_called()

    def test_numpad_acceptance_enters_barcode_and_reuses_enter_handler(self):
        harness = InventoryLoaderHarness()
        harness.on_barcode_entered = MagicMock()

        with patch("ui.tools.virtual_numpad.VirtualNumpad") as pad_type:
            pad_type.return_value.exec.return_value = QDialog.Accepted
            pad_type.return_value.get_value.return_value = "B-25"
            harness.open_numpad_for_barcode()

        pad_type.assert_called_once_with("Saisir Code", allow_decimal=False, parent=harness)
        harness.inp_barcode.setText.assert_called_once_with("B-25")
        harness.on_barcode_entered.assert_called_once_with()

    def test_cancelled_or_empty_numpad_value_does_not_submit_barcode(self):
        harness = InventoryLoaderHarness()
        harness.on_barcode_entered = MagicMock()

        with patch("ui.tools.virtual_numpad.VirtualNumpad") as pad_type:
            pad_type.return_value.exec.return_value = QDialog.Rejected
            harness.open_numpad_for_barcode()

        harness.inp_barcode.setText.assert_not_called()
        harness.on_barcode_entered.assert_not_called()

        with patch("ui.tools.virtual_numpad.VirtualNumpad") as pad_type:
            pad_type.return_value.exec.return_value = QDialog.Accepted
            pad_type.return_value.get_value.return_value = ""
            harness.open_numpad_for_barcode()

        harness.inp_barcode.setText.assert_not_called()
        harness.on_barcode_entered.assert_not_called()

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

    def test_partial_sale_falls_back_to_legacy_debt_when_client_payment_manager_missing(self):
        harness = InventoryLoaderHarness()
        item = {"id": 7, "status": "Partially_Sold", "item_type": "WEIGHT", "remaining_weight": 2}
        harness.manager = SimpleNamespace(
            inventory=harness.manager.inventory,
            sale_items=harness.manager.sale_items,
            db=harness.manager.db,
        )
        harness.manager.inventory.get_item_by_barcode.return_value = item
        harness.manager.sale_items.get_item_debt_details.return_value = {"exact_remaining_debt": 45}
        harness.product_completer.popup.return_value.isVisible.return_value = False

        with patch("ui.widgets.sales.POS.pos_inventory_loader.QTimer.singleShot"):
            harness.process_barcode("PART")

        added = harness.add_item_to_cart_logic.call_args.args[0]
        self.assertEqual(added["exact_remaining_debt"], 45)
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

    def test_partial_product_versement_computes_missing_remainder_from_totals(self):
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
            "versement_number": "V-00044",
            "total_amount": 1000,
            "paid_amount": 250,
            "total_weight": 10,
            "paid_weight": 2.5,
        }
        harness.product_completer.popup.return_value.isVisible.return_value = False

        with patch("ui.widgets.sales.POS.pos_inventory_loader.QTimer.singleShot"):
            harness.process_barcode("PART")

        added = harness.add_item_to_cart_logic.call_args.args[0]
        self.assertEqual(added["versement_number"], "V-00044")
        self.assertEqual(added["remaining_weight"], 7.5)
        self.assertEqual(added["exact_remaining_debt"], 750.0)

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

    def test_available_item_without_real_stock_warns_and_is_not_added(self):
        harness = InventoryLoaderHarness()
        harness.manager.inventory.get_item_by_barcode.return_value = {
            "status": "Available", "item_type": "WEIGHT", "remaining_weight": 0
        }

        with patch("ui.widgets.sales.POS.pos_inventory_loader.QMessageBox.warning") as warning:
            harness.process_barcode("EMPTY")

        self.assertIn("Stock indisponible", warning.call_args.args[1])
        harness.add_item_to_cart_logic.assert_not_called()
        harness.force_clear_barcode.assert_called_once_with()

    def test_database_refresh_failure_is_ignored_before_inventory_lookup(self):
        harness = InventoryLoaderHarness()

        class BrokenDB:
            def get_db_connection(self):
                raise RuntimeError("connection is busy")

        harness.manager.db = BrokenDB()
        item = {"id": 4, "status": "Available", "item_type": "WEIGHT", "remaining_weight": 1}
        harness.manager.inventory.get_item_by_barcode.return_value = item
        harness.product_completer.popup.return_value.isVisible.return_value = False

        with patch("ui.widgets.sales.POS.pos_inventory_loader.QTimer.singleShot"):
            harness.process_barcode("A-4")

        harness.add_item_to_cart_logic.assert_called_once_with(item)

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
