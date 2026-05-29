import json
import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QMessageBox

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.dialogs.Product_edit import ProductEditDialog
from ui.dialogs import quick_add_product
from ui.dialogs.quick_add_product import QuickAddProductDialog
from ui.widgets.inventory.touch_product_entry import build_product_entry_summary


def combo(data=None, text=""):
    widget = MagicMock()
    widget.currentData.return_value = data
    widget.currentText.return_value = text
    widget.findData.return_value = -1
    return widget


def spin(value=0):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


class ProductEditHarness:
    set_combo = ProductEditDialog.set_combo
    populate_data = ProductEditDialog.populate_data
    update_margin_suffix = ProductEditDialog.update_margin_suffix
    toggle_type_fields = ProductEditDialog.toggle_type_fields
    calculate_totals = ProductEditDialog.calculate_totals
    load_combos = ProductEditDialog.load_combos
    clear_client_selection = ProductEditDialog.clear_client_selection
    save_changes = ProductEditDialog.save_changes
    delete_item = ProductEditDialog.delete_item

    def __init__(self):
        self.manager = SimpleNamespace(
            inventory=MagicMock(),
            supplier_operations=MagicMock(),
            metal_types=MagicMock(),
            storage_locations=MagicMock(),
        )
        self.current_edit_id = 15
        self.item_data = {}
        self.selected_item_name = "Ring"
        self.selected_category_id = 3
        self.selected_supplier_id = 4
        self.selected_client_id = 5
        self.inp_barcode = MagicMock()
        self.inp_barcode.text.return_value = "B-10"
        self.inp_name_display = MagicMock()
        self.inp_category_display = MagicMock()
        self.inp_supplier_display = MagicMock()
        self.inp_client_display = MagicMock()
        self.combo_item_type = combo("WEIGHT")
        self.combo_metal = combo(2)
        self.combo_location = combo(9)
        self.combo_status = combo("Available")
        self.combo_margin_type = combo("FIXED")
        self.spin_weight = spin(2.5)
        self.spin_remaining_weight = spin(2.0)
        self.spin_qty = spin(1)
        self.spin_remaining_qty = spin(1)
        self.spin_metal_cost = spin(100)
        self.spin_labor_cost = spin(20)
        self.spin_profit_margin = spin(10)
        self.spin_total_cost = spin(300)
        self.spin_selling_price = spin(325)
        self.accept = MagicMock()


class ProductEditLogicTests(unittest.TestCase):
    def test_weight_price_calculation_supports_fixed_margin(self):
        dialog = ProductEditHarness()

        dialog.calculate_totals()

        dialog.spin_total_cost.setValue.assert_called_once_with(300.0)
        dialog.spin_selling_price.setValue.assert_called_once_with(325.0)

    def test_weight_price_calculation_supports_percentage_margin(self):
        dialog = ProductEditHarness()
        dialog.combo_margin_type.currentData.return_value = "PERCENTAGE"
        dialog.spin_profit_margin.value.return_value = 25

        dialog.calculate_totals()

        dialog.spin_selling_price.setValue.assert_called_once_with(375.0)

    def test_piece_type_unlocks_direct_total_and_selling_price(self):
        dialog = ProductEditHarness()
        dialog.combo_item_type.currentData.return_value = "PIECE"

        dialog.toggle_type_fields()

        dialog.spin_weight.setEnabled.assert_called_once_with(False)
        dialog.spin_total_cost.setReadOnly.assert_called_once_with(False)
        dialog.spin_selling_price.setReadOnly.assert_called_once_with(False)

    def test_load_combos_populates_metal_and_location_sources(self):
        dialog = ProductEditHarness()
        dialog.manager.metal_types.get_all_metal_types.return_value = [
            {"id": 2, "name": "Gold", "purity_value": 750}
        ]
        dialog.manager.storage_locations.get_all_locations.return_value = [{"id": 9, "name": "Safe"}]

        dialog.load_combos()

        dialog.combo_metal.addItem.assert_called_once_with("Gold (750)", 2)
        dialog.combo_location.addItem.assert_called_once_with("Safe", 9)

    def test_populate_data_restores_reserved_item_fields(self):
        dialog = ProductEditHarness()
        dialog.item_data = {
            "barcode": "X1",
            "name": "Chain",
            "category_id": 7,
            "category_name": "Chains",
            "supplier_id": 8,
            "supplier_name": "Workshop",
            "reserved_for_client_id": 12,
            "reserved_client_name": "Aya",
            "item_type": "PIECE",
            "metal_type_id": 2,
            "location_id": 9,
            "status": "RESERVED",
            "margin_type": "FIXED",
            "quantity": 2,
            "remaining_quantity": 1,
            "total_cost": 90,
            "selling_price": 140,
        }
        dialog.combo_item_type.findData.return_value = 1
        dialog.combo_margin_type.findData.return_value = 2
        dialog.combo_metal.findData.return_value = 0
        dialog.combo_location.findData.return_value = 0
        dialog.combo_status.findData.return_value = 0
        dialog.update_margin_suffix = MagicMock()
        dialog.toggle_type_fields = MagicMock()

        dialog.populate_data()

        self.assertEqual(dialog.selected_client_id, 12)
        dialog.inp_client_display.setText.assert_called_once_with("Aya")
        dialog.spin_total_cost.setValue.assert_called_once_with(90.0)
        dialog.spin_selling_price.setValue.assert_called_once_with(140.0)
        dialog.toggle_type_fields.assert_called_once_with()

    def test_clear_client_removes_reservation_selection(self):
        dialog = ProductEditHarness()

        dialog.clear_client_selection()

        self.assertIsNone(dialog.selected_client_id)
        dialog.inp_client_display.clear.assert_called_once_with()

    def test_save_changes_sends_full_extended_item_data(self):
        dialog = ProductEditHarness()
        dialog.manager.inventory.update_item_extended.return_value = True

        dialog.save_changes()

        kwargs = dialog.manager.inventory.update_item_extended.call_args.kwargs
        self.assertEqual(kwargs["item_id"], 15)
        self.assertEqual(kwargs["name"], "Ring")
        self.assertEqual(kwargs["remaining_weight"], 2.0)
        self.assertEqual(kwargs["reserved_for_client_id"], 5)
        dialog.manager.supplier_operations.post_stocked_goods_receipt.assert_not_called()
        dialog.accept.assert_called_once_with()

    def test_save_changes_rejects_missing_product_name(self):
        dialog = ProductEditHarness()
        dialog.selected_item_name = ""

        with patch("ui.dialogs.Product_edit.QMessageBox.warning") as warning:
            dialog.save_changes()

        warning.assert_called_once()
        dialog.manager.inventory.update_item_extended.assert_not_called()

    def test_delete_item_accepts_only_after_confirmed_backend_delete(self):
        dialog = ProductEditHarness()
        dialog.manager.inventory.delete_item.return_value = True

        with patch(
            "ui.dialogs.Product_edit.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            dialog.delete_item()

        dialog.manager.inventory.delete_item.assert_called_once_with(15)
        dialog.accept.assert_called_once_with()


class QuickAddHarness:
    generate_barcode = QuickAddProductDialog.generate_barcode
    load_combos = QuickAddProductDialog.load_combos
    save_last_state = QuickAddProductDialog.save_last_state
    load_last_state = QuickAddProductDialog.load_last_state
    toggle_type_fields = QuickAddProductDialog.toggle_type_fields
    calculate_totals = QuickAddProductDialog.calculate_totals
    save_and_sell = QuickAddProductDialog.save_and_sell
    _receipt_posting_data = QuickAddProductDialog._receipt_posting_data
    _refresh_supplier_accounts = QuickAddProductDialog._refresh_supplier_accounts
    _selected_display_style = staticmethod(QuickAddProductDialog._selected_display_style)
    _combo_text = staticmethod(QuickAddProductDialog._combo_text)
    _line_text = staticmethod(QuickAddProductDialog._line_text)
    _product_name_summary = QuickAddProductDialog._product_name_summary
    _refresh_product_name_display = QuickAddProductDialog._refresh_product_name_display

    def __init__(self):
        self.manager = SimpleNamespace(
            inventory=MagicMock(),
            supplier_operations=MagicMock(),
            metal_types=MagicMock(),
            storage_locations=MagicMock(),
            suppliers=MagicMock(),
            categories=MagicMock(),
        )
        self.selected_item_name = "Bracelet"
        self.selected_category_id = 6
        self.added_item_id = None
        self.inp_barcode = MagicMock()
        self.inp_barcode.text.return_value = "SKU-4"
        self.inp_name_display = MagicMock()
        self.inp_category_display = MagicMock()
        self.combo_item_type = combo("WEIGHT")
        self.combo_metal = combo(2, "Or 18K (750)")
        self.combo_location = combo(3)
        self.combo_supplier = combo(4, "Atelier")
        self.combo_receipt_mode = combo("INVENTORY_ONLY")
        self.combo_supplier_account = combo(None)
        self.combo_margin_type = combo("PERCENTAGE")
        self.spin_weight = spin(3)
        self.spin_qty = spin(1)
        self.spin_metal_cost = spin(100)
        self.spin_labor_cost = spin(20)
        self.spin_profit_margin = spin(25)
        self.accept = MagicMock()


class QuickAddProductTests(unittest.TestCase):
    def test_generate_barcode_outputs_valid_ean13_check_digit(self):
        dialog = QuickAddHarness()

        with patch.object(quick_add_product.random, "randint", return_value=21):
            dialog.generate_barcode()

        barcode_value = dialog.inp_barcode.setText.call_args.args[0]
        body = barcode_value[:12]
        expected = (10 - ((sum(int(body[i]) for i in range(12) if i % 2 == 0)
                          + sum(int(body[i]) for i in range(12) if i % 2 != 0) * 3) % 10)) % 10
        self.assertEqual(len(barcode_value), 13)
        self.assertEqual(int(barcode_value[-1]), expected)

    def test_load_combos_loads_inventory_reference_lists(self):
        dialog = QuickAddHarness()
        dialog.manager.metal_types.get_all_metal_types.return_value = [
            {"id": 2, "name": "Gold", "purity_value": 750}
        ]
        dialog.manager.storage_locations.get_all_locations.return_value = [{"id": 3, "name": "Window"}]
        dialog.manager.suppliers.get_all_suppliers.return_value = [{"id": 4, "name": "Atelier"}]

        dialog.load_combos()

        dialog.combo_metal.addItem.assert_called_once_with("Gold (750)", 2)
        dialog.combo_location.addItem.assert_called_once_with("Window", 3)
        dialog.combo_supplier.addItem.assert_called_once_with("Atelier", 4)

    def test_quick_add_product_name_display_includes_full_context(self):
        dialog = QuickAddHarness()
        dialog.inp_category_display.text.return_value = "Bracelets"

        summary = dialog._product_name_summary()

        self.assertIn("Bracelet", summary)
        self.assertIn("Catégorie: Bracelets", summary)
        self.assertIn("Métal/Titre: Or 18K (750)", summary)
        self.assertIn("Fournisseur: Atelier", summary)

    def test_quick_add_refreshes_display_with_full_product_context(self):
        dialog = QuickAddHarness()
        dialog.inp_category_display.text.return_value = "Bracelets"

        dialog._refresh_product_name_display()

        text = dialog.inp_name_display.setText.call_args.args[0]
        self.assertIn("Bracelet", text)
        self.assertIn("Bracelets", text)
        self.assertIn("Or 18K", text)
        self.assertIn("Atelier", text)
        dialog.inp_name_display.setToolTip.assert_called_once_with(text)

    def test_save_and_load_last_state_round_trip(self):
        dialog = QuickAddHarness()
        dialog.manager.categories.get_all_categories.return_value = [{"id": 6, "name": "Bracelets"}]
        dialog.combo_metal.findData.return_value = 0
        dialog.combo_location.findData.return_value = 1
        dialog.combo_supplier.findData.return_value = 2
        dialog.combo_item_type.findData.return_value = 3
        dialog.combo_margin_type.findData.return_value = 4

        with tempfile.TemporaryDirectory() as directory:
            runtime = os.path.join(directory, "runtime")
            state_file = os.path.join(runtime, "inventory_last_state.json")
            legacy = os.path.join(directory, "legacy.json")
            with (
                patch.object(quick_add_product, "RUNTIME_DIR", runtime),
                patch.object(quick_add_product, "INVENTORY_STATE_FILE", state_file),
                patch.object(quick_add_product, "LEGACY_INVENTORY_STATE_FILE", legacy),
            ):
                dialog.save_last_state()
                dialog.load_last_state()
                with open(state_file, "r", encoding="utf-8") as saved:
                    stored = json.load(saved)

        self.assertEqual(stored["name"], "Bracelet")
        dialog.inp_category_display.setText.assert_called_once_with("Bracelets")
        dialog.combo_margin_type.setCurrentIndex.assert_called_once_with(4)

    def test_piece_type_disables_weight_cost_controls(self):
        dialog = QuickAddHarness()
        dialog.combo_item_type.currentData.return_value = "PIECE"

        dialog.toggle_type_fields()

        dialog.spin_weight.setEnabled.assert_called_once_with(False)
        dialog.spin_metal_cost.setEnabled.assert_called_once_with(False)
        dialog.combo_margin_type.setEnabled.assert_called_once_with(False)

    def test_margin_type_updates_input_suffix(self):
        dialog = QuickAddHarness()

        dialog.calculate_totals()

        dialog.spin_profit_margin.setSuffix.assert_called_once_with(" %")

    def test_save_and_sell_calculates_percentage_price_and_returns_new_id(self):
        dialog = QuickAddHarness()
        dialog.manager.inventory.add_item.return_value = 71
        dialog.save_last_state = MagicMock()

        dialog.save_and_sell()

        kwargs = dialog.manager.inventory.add_item.call_args.kwargs
        self.assertEqual(kwargs["total_cost"], 360)
        self.assertEqual(kwargs["selling_price"], 450)
        self.assertEqual(dialog.added_item_id, 71)
        dialog.save_last_state.assert_called_once_with()
        dialog.accept.assert_called_once_with()

    def test_save_and_sell_requires_name_and_category(self):
        dialog = QuickAddHarness()
        dialog.selected_item_name = ""

        with patch("ui.dialogs.quick_add_product.QMessageBox.warning") as warning:
            dialog.save_and_sell()
            dialog.selected_item_name = "Ring"
            dialog.selected_category_id = None
            dialog.save_and_sell()

        self.assertEqual(warning.call_count, 2)
        dialog.manager.inventory.add_item.assert_not_called()

    def test_save_and_sell_reports_inventory_failure(self):
        dialog = QuickAddHarness()
        dialog.manager.inventory.add_item.side_effect = RuntimeError("duplicate")

        with patch("ui.dialogs.quick_add_product.QMessageBox.critical") as critical:
            dialog.save_and_sell()

        critical.assert_called_once()
        dialog.accept.assert_not_called()

    def test_save_and_sell_receipt_mode_uses_atomic_supplier_service(self):
        dialog = QuickAddHarness()
        dialog.combo_receipt_mode.currentData.return_value = "SUPPLIER_RECEIPT"
        dialog.combo_supplier_account.currentData.return_value = 10
        dialog.manager.supplier_operations.post_stocked_goods_receipt.return_value = (
            True, "saved", 50, 71
        )
        dialog.save_last_state = MagicMock()
        token = quick_add_product.active_user_id.set(8)
        self.addCleanup(quick_add_product.active_user_id.reset, token)

        dialog.save_and_sell()

        dialog.manager.inventory.add_item.assert_not_called()
        kwargs = dialog.manager.supplier_operations.post_stocked_goods_receipt.call_args.kwargs
        self.assertEqual((kwargs["supplier_id"], kwargs["supplier_account_id"]), (4, 10))
        self.assertEqual(kwargs["user_id"], 8)
        self.assertEqual(dialog.added_item_id, 71)

    def test_product_entry_summary_explains_supplier_receipt_effect(self):
        summary = build_product_entry_summary(
            {
                "name": "Bracelet",
                "item_type": "WEIGHT",
                "weight": 3,
                "quantity": 1,
                "metal_cost_per_gram": 100,
                "labor_cost_per_gram": 20,
                "total_cost": 360,
                "selling_price": 450,
            },
            {"supplier_account_id": 10},
            supplier_label="Atelier",
            account_label="LOCAL",
        )

        self.assertIn("Reception fournisseur a credit", summary)
        self.assertIn("Atelier", summary)
        self.assertIn("LOCAL", summary)


if __name__ == "__main__":
    unittest.main()
