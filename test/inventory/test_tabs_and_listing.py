import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QMessageBox, QPushButton

try:
    import qtawesome as qta
except ModuleNotFoundError:
    qta = types.ModuleType("qtawesome")
    qta.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qta

from ui.widgets.inventory.inventory_list import _helpers as helper_module
from ui.widgets.inventory.inventory_list import inventory_list_tab as listing_module
from ui.widgets.inventory.inventory_list._helpers import (
    ProductNameSelectionDialog,
    SortableTableWidgetItem,
    load_label_config,
)
from ui.widgets.inventory.inventory_list.inventory_form_tab import (
    InventoryFormTab as LegacyInventoryFormTab,
)
from ui.widgets.inventory.inventory_list.inventory_list_tab import (
    InventoryListTab,
    WeightFilterDialog,
)
from ui.widgets.inventory.tabs_batches import formInput_section as form_module
from ui.widgets.inventory.tabs_batches import session_table_section as session_module
from ui.widgets.inventory.tabs_batches import tabs_batches as batch_module
from ui.widgets.inventory.tabs_batches.formInput_section import FormInputSection
from ui.widgets.inventory.tabs_batches.session_table_section import SessionTableSection
from ui.widgets.inventory.tabs_batches.tabs_batches import InventoryFormTab


def make_manager():
    return SimpleNamespace(
        inventory=MagicMock(),
        categories=MagicMock(),
        metal_types=MagicMock(),
        storage_locations=MagicMock(),
        suppliers=MagicMock(),
        supplier_operations=MagicMock(),
        product_names=MagicMock(),
    )


def inventory_item(item_id=1, item_type="WEIGHT", **overrides):
    item = {
        "id": item_id,
        "barcode": f"SKU-{item_id}",
        "name": "Chain",
        "category_name": "Necklaces",
        "metal_type_name": "Gold",
        "item_type": item_type,
        "weight": 2.5,
        "remaining_weight": 1.25,
        "quantity": 1,
        "labor_cost_per_gram": 20,
        "margin_type": "PERCENTAGE",
        "profit_margin": 15,
        "selling_price": 350,
        "reserved_client_name": None,
        "status": "Available",
    }
    item.update(overrides)
    return item


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch.object(qta, "icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)

    def keep_widget(self, widget):
        self.addCleanup(widget.close)
        return widget


class InventoryHelperTests(QtWidgetTestCase):
    def test_sortable_items_compare_numeric_values_before_display_text(self):
        self.assertLess(
            SortableTableWidgetItem("10 g", 10),
            SortableTableWidgetItem("2 g", 20),
        )
        self.assertLess(
            SortableTableWidgetItem("alpha"),
            SortableTableWidgetItem("Beta"),
        )

    def test_label_config_reads_valid_configuration_and_warns_for_missing_file(self):
        parent = self.keep_widget(ProductNameSelectionDialog(make_manager()))
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path("config.json").write_text(
                    json.dumps({"label_config": {"printer_name": "TSC"}}),
                    encoding="utf-8",
                )
                self.assertEqual(load_label_config(parent), {"printer_name": "TSC"})
                Path("config.json").unlink()
                with patch.object(helper_module.QMessageBox, "warning") as warning:
                    self.assertIsNone(load_label_config(parent))
                warning.assert_called_once()
            finally:
                os.chdir(original_cwd)

    def test_product_name_dialog_loads_filters_and_returns_selected_name(self):
        manager = make_manager()
        manager.product_names.get_all_product_names.return_value = [
            {"name": "Chain"},
            {"name": "Ring"},
        ]
        dialog = self.keep_widget(ProductNameSelectionDialog(manager))

        self.assertEqual(dialog.list_widget.count(), 2)
        dialog.filter_names("ring")
        self.assertTrue(dialog.list_widget.item(0).isHidden())
        self.assertFalse(dialog.list_widget.item(1).isHidden())
        dialog.list_widget.setCurrentRow(1)
        self.assertEqual(dialog.get_selected_name(), "Ring")


class InventoryListTabTests(QtWidgetTestCase):
    def make_view(self):
        manager = make_manager()
        with patch.object(listing_module, "defer_initial_load") as deferred:
            view = self.keep_widget(InventoryListTab(manager))
        deferred.assert_called_once_with(view, view.refresh_data)
        return view, manager

    def test_load_batch_forwards_filters_and_records_first_page_totals(self):
        view, manager = self.make_view()
        view.search_input.setText("  chain  ")
        view.chk_show_zero.blockSignals(True)
        view.chk_show_zero.setChecked(True)
        view.chk_show_zero.blockSignals(False)
        view.filter_min_weight = 1.0
        view.filter_max_weight = 5.0
        manager.inventory.get_inventory_paginated.return_value = (
            [inventory_item()],
            2,
            4.75,
        )

        with patch.object(view, "_append_to_table") as append, patch.object(
            view.filter_category, "currentData", return_value=7
        ), patch.object(view.combo_status_filter, "currentData", return_value="Available"):
            view.load_batch()

        kwargs = manager.inventory.get_inventory_paginated.call_args.kwargs
        self.assertEqual(kwargs["search_text"], "chain")
        self.assertTrue(kwargs["show_zero_stock"])
        self.assertEqual(kwargs["category_id"], 7)
        self.assertEqual(kwargs["status_filter"], "Available")
        self.assertEqual(kwargs["min_weight"], 1.0)
        self.assertEqual(kwargs["max_weight"], 5.0)
        self.assertTrue(kwargs["include_totals"])
        append.assert_called_once()
        self.assertEqual(view.offset, 1)
        self.assertFalse(view.all_loaded)
        self.assertIn("2 articles", view.lbl_status.text())

    def test_later_batch_reuses_total_summary_and_marks_end_of_results(self):
        view, manager = self.make_view()
        view.offset = 30
        view._total_count = 31
        view._total_weight = 98.5
        manager.inventory.get_inventory_paginated.return_value = (
            [inventory_item(31)],
            999,
            999,
        )

        with patch.object(view, "_append_to_table"):
            view.load_batch()

        self.assertFalse(manager.inventory.get_inventory_paginated.call_args.kwargs["include_totals"])
        self.assertTrue(view.all_loaded)
        self.assertIn("31 articles", view.lbl_status.text())
        self.assertIn("98.50", view.lbl_status.text())

    def test_reset_clears_paging_state_and_reloads_inventory(self):
        view, _manager = self.make_view()
        view.offset = 40
        view.all_loaded = True
        view._total_count = 55
        view._total_weight = 80
        view.table.setRowCount(2)

        with patch.object(view, "load_batch") as load:
            view.reset_and_load()

        self.assertEqual(view.offset, 0)
        self.assertFalse(view.all_loaded)
        self.assertEqual(view.table.rowCount(), 0)
        self.assertEqual(view._total_count, 0)
        load.assert_called_once_with()

    def test_append_to_table_displays_weight_piece_reservation_and_actions(self):
        view, _manager = self.make_view()
        view._append_to_table(
            [
                inventory_item(1, reserved_client_name="Aya"),
                inventory_item(2, "PIECE", status="Reserved", quantity=3),
            ]
        )

        self.assertEqual(view.table.rowCount(), 2)
        self.assertEqual(view.table.item(0, view.COL_WEIGHT).text(), "2.50 g")
        self.assertEqual(view.table.item(1, view.COL_WEIGHT).text(), "-")
        self.assertEqual(view.table.item(0, view.COL_RESERVED).text(), "Aya")
        self.assertEqual(view.table.item(0, view.COL_NAME).data(Qt.UserRole)["id"], 1)
        self.assertIsNotNone(view.table.cellWidget(0, view.COL_SELECT))
        self.assertIsNotNone(view.table.cellWidget(1, view.COL_ACTIONS))

    def test_bulk_selection_updates_actions_and_visible_rows(self):
        view, _manager = self.make_view()
        view._append_to_table([inventory_item(1), inventory_item(2)])

        checkbox = view.table.cellWidget(0, view.COL_SELECT).findChild(QCheckBox)
        checkbox.setChecked(True)

        self.assertEqual(list(view.selected_items), [1])
        self.assertTrue(view.btn_bulk_print.isEnabled())
        self.assertTrue(view.btn_bulk_delete.isEnabled())
        self.assertIn("1 selection", view.lbl_bulk_count.text())

        view.toggle_visible_selection()
        self.assertEqual(set(view.selected_items), {1, 2})
        view.toggle_visible_selection()
        self.assertEqual(view.selected_items, {})
        self.assertFalse(view.btn_bulk_print.isEnabled())

    def test_bulk_print_uses_configured_printer_for_each_selected_item(self):
        view, _manager = self.make_view()
        view.selected_items = {1: inventory_item(1), 2: inventory_item(2)}
        label_config = {
            "printer_name": "TSC",
            "label": {"width_mm": 30, "height_mm": 20, "gap_mm": 2},
            "print_area": {"x_pos_mm": 0, "y_pos_mm": 0},
            "elements": {},
        }

        with patch.object(listing_module, "load_label_config", return_value=label_config), patch(
            "ui.dialogs.printer_label.LocalLabelPrinter.create_jewelry_label", side_effect=["img1", "img2"]
        ) as create_label, patch(
            "ui.dialogs.printer_label.LocalLabelPrinter.get_tspl_for_image", side_effect=[b"a", b"b"]
        ), patch(
            "ui.dialogs.printer_label.LocalLabelPrinter.send_to_printer", return_value=(True, "ok")
        ) as send, patch.object(listing_module.QMessageBox, "information") as information:
            view.print_selected_items()

        self.assertEqual(create_label.call_count, 2)
        self.assertEqual(send.call_count, 2)
        information.assert_called_once()

    def test_bulk_delete_requires_two_confirmations_and_refreshes(self):
        view, manager = self.make_view()
        view.selected_items = {1: inventory_item(1), 2: inventory_item(2)}
        manager.inventory.delete_item.return_value = True
        view.reset_and_load = MagicMock()

        with patch.object(
            listing_module.QMessageBox,
            "question",
            side_effect=[QMessageBox.Yes, QMessageBox.Yes],
        ) as question, patch.object(listing_module.QMessageBox, "information") as information:
            view.delete_selected_items()

        self.assertEqual(question.call_count, 2)
        manager.inventory.delete_item.assert_any_call(1)
        manager.inventory.delete_item.assert_any_call(2)
        view.reset_and_load.assert_called_once_with()
        information.assert_called_once()

    def test_sorting_and_near_end_scroll_request_new_content(self):
        view, _manager = self.make_view()
        with patch.object(view, "reset_and_load") as reset:
            view._handle_header_sort(view.COL_NAME)
            self.assertEqual(view.sort_col, view.COL_NAME)
            self.assertEqual(view.sort_dir, "ASC")
            view._handle_header_sort(view.COL_NAME)
            self.assertEqual(view.sort_dir, "DESC")
        self.assertEqual(reset.call_count, 2)

        harness = SimpleNamespace(
            is_loading=False,
            all_loaded=False,
            table=SimpleNamespace(
                verticalScrollBar=lambda: SimpleNamespace(maximum=lambda: 100)
            ),
            load_batch=MagicMock(),
        )
        InventoryListTab._check_scroll_position(harness, 90)
        harness.load_batch.assert_called_once_with()

    def test_weight_filter_applies_range_then_can_clear_it(self):
        view, _manager = self.make_view()
        view.reset_and_load = MagicMock()
        dialog = MagicMock(cleared=False)
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_values.return_value = (1.5, 8.0)

        with patch.object(listing_module, "WeightFilterDialog", return_value=dialog):
            view._open_weight_filter_dialog()

        self.assertEqual((view.filter_min_weight, view.filter_max_weight), (1.5, 8.0))
        dialog.cleared = True
        with patch.object(listing_module, "WeightFilterDialog", return_value=dialog):
            view._open_weight_filter_dialog()
        self.assertEqual((view.filter_min_weight, view.filter_max_weight), (None, None))
        self.assertEqual(view.reset_and_load.call_count, 2)

    def test_print_and_update_dialogs_delegate_only_after_valid_configuration(self):
        view, _manager = self.make_view()
        item = inventory_item()
        with patch.object(listing_module, "load_label_config", return_value={}), patch.object(
            listing_module.QMessageBox, "warning"
        ) as warning:
            view._print_barcode_action(item)
        warning.assert_called_once()

        with patch.object(
            listing_module, "load_label_config", return_value={"printer_name": "TSC"}
        ), patch("ui.dialogs.printer_label.LabelPrintPreviewDialog") as preview:
            view._print_barcode_action(item)
        preview.assert_called_once_with({"printer_name": "TSC"}, item, view)
        preview.return_value.exec.assert_called_once_with()

        view.reset_and_load = MagicMock()
        with patch("ui.dialogs.price_update.PriceUpdateDialog") as price, patch(
            "ui.dialogs.margin_update.MarginUpdateDialog"
        ) as margin:
            price.return_value.exec.return_value = True
            margin.return_value.exec.return_value = True
            view._open_price_update_dialog()
            view._open_margin_update_dialog()
        self.assertEqual(view.reset_and_load.call_count, 2)

    def test_weight_filter_dialog_exposes_values_and_clear_result(self):
        dialog = self.keep_widget(WeightFilterDialog(2.5, None))
        self.assertEqual(dialog.get_values(), (2.5, 50.0))
        dialog.spin_max.setValue(9.25)
        dialog.clear_filter()
        self.assertTrue(dialog.cleared)
        self.assertEqual(dialog.result(), QDialog.Accepted)


class FormInputSectionTests(QtWidgetTestCase):
    def make_form(self):
        manager = make_manager()
        manager.categories.get_all_categories.return_value = [{"id": 3, "name": "Rings"}]
        manager.metal_types.get_all_metal_types.return_value = [
            {"id": 2, "name": "Gold", "purity_value": 750}
        ]
        manager.storage_locations.get_all_locations.return_value = [{"id": 4, "name": "Safe"}]
        manager.suppliers.get_all_suppliers.return_value = [{"id": 5, "name": "Atelier"}]
        form = self.keep_widget(FormInputSection(manager))
        form.load_combos()
        return form, manager

    def test_load_combos_and_form_data_preserve_reference_selections(self):
        form, _manager = self.make_form()
        form.inp_barcode.setText(" B-7 ")
        form.inp_name.setText(" Ring ")
        form.spin_weight.setValue(3.25)
        form.spin_qty.setValue(2)

        data = form.get_form_data()

        self.assertEqual(data["barcode"], "B-7")
        self.assertEqual(data["name"], "Ring")
        self.assertEqual(data["category_id"], 3)
        self.assertEqual(data["metal_type_id"], 2)
        self.assertEqual(data["location_id"], 4)
        self.assertEqual(data["supplier_id"], 5)
        self.assertEqual(data["weight"], 3.25)

    def test_restore_build_state_and_partial_clear_keep_reusable_values(self):
        form, _manager = self.make_form()
        state = {
            "name": "Bracelet",
            "category_id": 3,
            "metal_type_id": 2,
            "metal_cost": 100,
            "labor_cost": 20,
            "margin": 12,
            "margin_type": "PERCENTAGE",
            "location_id": 4,
            "supplier_id": 5,
            "item_type": "WEIGHT",
        }
        form.restore_state(state)

        self.assertEqual(form.build_state(), state)
        form.inp_barcode.setText("TEMP")
        form.spin_weight.setValue(4)
        form.clear(full=False)
        self.assertEqual(form.inp_barcode.text(), "")
        self.assertEqual(form.spin_weight.value(), 0)
        self.assertEqual(form.inp_name.text(), "Bracelet")
        self.assertEqual(form.spin_metal_cost.value(), 100)
        self.assertEqual(form.combo_receipt_mode.currentData(), "INVENTORY_ONLY")

    def test_receipt_mode_loads_active_supplier_accounts_and_requires_selection(self):
        form, manager = self.make_form()
        manager.supplier_operations.get_supplier_accounts.return_value = [
            {"id": 10, "code": "LOCAL"},
            {"id": 11, "code": "IMPORT"},
        ]

        form.combo_receipt_mode.setCurrentIndex(1)

        manager.supplier_operations.get_supplier_accounts.assert_called_with(
            5, include_inactive=False
        )
        self.assertTrue(form.combo_supplier_account.isEnabled())
        self.assertEqual(form.combo_supplier_account.count(), 2)
        self.assertEqual(
            form.get_receipt_posting_data(),
            {"supplier_id": 5, "supplier_account_id": 10},
        )

    def test_receipt_mode_rejects_missing_active_supplier_account(self):
        form, manager = self.make_form()
        manager.supplier_operations.get_supplier_accounts.return_value = []

        form.combo_receipt_mode.setCurrentIndex(1)

        with self.assertRaises(ValueError):
            form.get_receipt_posting_data()

    def test_weight_toggle_and_margin_change_adjust_editable_controls(self):
        form, _manager = self.make_form()
        callback = MagicMock()
        form.recalculate_requested.connect(callback)

        form.toggle_weight_fields(False)
        self.assertFalse(form.spin_weight.isEnabled())
        self.assertFalse(form.spin_total_cost.isReadOnly())
        form.combo_margin_type.setCurrentIndex(1)
        self.assertEqual(form.spin_profit_margin.suffix(), " %")
        self.assertTrue(callback.called)

        form.toggle_weight_fields(True)
        self.assertTrue(form.spin_weight.isEnabled())
        self.assertTrue(form.spin_total_cost.isReadOnly())

    def test_selection_dialogs_populate_name_category_and_supplier(self):
        form, _manager = self.make_form()
        name_dialog = MagicMock()
        name_dialog.exec.return_value = QDialog.Accepted
        name_dialog.get_selected_name.return_value = "New Name"
        category_dialog = MagicMock()
        category_dialog.exec.return_value = QDialog.Accepted
        category_dialog.get_selected_category_id.return_value = 3
        supplier_dialog = MagicMock()
        supplier_dialog.exec.return_value = QDialog.Accepted
        supplier_dialog.get_selected_supplier_id.return_value = 5

        with patch(
            "ui.dialogs.product_name_selection.ProductNameSelectionDialog",
            return_value=name_dialog,
        ), patch(
            "ui.dialogs.category_selection.CategorySelectionDialog",
            return_value=category_dialog,
        ), patch(
            "ui.dialogs.supplier_selection.SupplierSelectionDialog",
            return_value=supplier_dialog,
        ):
            form._open_name_dialog()
            form._open_category_dialog()
            form._open_supplier_dialog()

        self.assertEqual(form.inp_name.text(), "New Name")
        self.assertEqual(form.combo_category.currentData(), 3)
        self.assertEqual(form.combo_supplier.currentData(), 5)

    def test_generated_barcode_has_valid_ean_check_digit(self):
        form, _manager = self.make_form()

        form._generate_barcode()

        barcode = form.inp_barcode.text()
        body = barcode[:12]
        expected = (
            10
            - (
                sum(int(body[i]) for i in range(12) if i % 2 == 0)
                + sum(int(body[i]) for i in range(12) if i % 2 != 0) * 3
            )
            % 10
        ) % 10
        self.assertEqual(len(barcode), 13)
        self.assertEqual(int(barcode[-1]), expected)

    def test_touch_numeric_fields_expose_numpad_buttons(self):
        form, _manager = self.make_form()

        numpad_buttons = [
            button
            for button in form.findChildren(QPushButton)
            if button.toolTip() == "Pave numerique"
        ]

        self.assertGreaterEqual(len(numpad_buttons), 6)
        self.assertTrue(all(button.minimumHeight() >= 48 for button in numpad_buttons))


class SessionTableSectionTests(QtWidgetTestCase):
    def make_table(self):
        table = self.keep_widget(SessionTableSection(make_manager()))
        table.set_items([])
        return table

    def test_new_session_table_does_not_inherit_items_from_another_instance(self):
        SessionTableSection._items = []
        self.addCleanup(setattr, SessionTableSection, "_items", [])
        first = self.keep_widget(SessionTableSection(make_manager()))
        first.prepend(inventory_item(1))
        second = self.keep_widget(SessionTableSection(make_manager()))

        self.assertEqual(second._items, [])

    def test_table_operations_update_rows_and_totals_for_weight_and_piece(self):
        table = self.make_table()
        weighted = inventory_item(1, weight=2.5)
        piece = inventory_item(2, "PIECE", quantity=3)
        table.set_items([weighted])
        table.prepend(piece)

        self.assertEqual(table.table.rowCount(), 2)
        self.assertIn("Poids Total : 2.50", table.lbl_stats.text())
        self.assertIn("Total Articles : 4", table.lbl_stats.text())
        updated = inventory_item(1, weight=5.0)
        table.update_item(1, updated)
        self.assertIn("Poids Total : 5.00", table.lbl_stats.text())
        table.remove_item(2)
        self.assertEqual(table.table.rowCount(), 1)

    def test_clear_session_only_clears_display_after_confirmation(self):
        table = self.make_table()
        table.set_items([inventory_item()])

        with patch.object(session_module.QMessageBox, "question", return_value=QMessageBox.No):
            table._clear_session()
        self.assertEqual(len(table._items), 1)

        with patch.object(session_module.QMessageBox, "question", return_value=QMessageBox.Yes):
            table._clear_session()
        self.assertEqual(table._items, [])
        self.assertEqual(table.table.rowCount(), 0)

    def test_edit_and_delete_refresh_items_and_emit_notifications(self):
        table = self.make_table()
        item = inventory_item(7)
        updated = inventory_item(7, name="Updated")
        table.set_items([item])
        table.manager.inventory.get_item_by_id.return_value = updated
        edited = MagicMock()
        deleted = MagicMock()
        table.item_edited.connect(edited)
        table.item_deleted.connect(deleted)

        with patch("ui.dialogs.Product_edit.ProductEditDialog") as editor:
            editor.return_value.exec.return_value = True
            table._edit(item)
        self.assertEqual(table._items[0]["name"], "Updated")
        edited.assert_called_once_with(updated)

        table.manager.inventory.delete_item.return_value = True
        with patch.object(session_module.QMessageBox, "question", return_value=QMessageBox.Yes):
            table._delete(updated)
        self.assertEqual(table._items, [])
        deleted.assert_called_once_with(updated)

    def test_print_uses_configured_label_printer_and_warns_without_one(self):
        table = self.make_table()
        item = inventory_item()
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path("config.json").write_text(
                    json.dumps({"label_config": {}}), encoding="utf-8"
                )
                with patch.object(session_module.QMessageBox, "warning") as warning:
                    table._print(item)
                warning.assert_called_once()

                Path("config.json").write_text(
                    json.dumps({"label_config": {"printer_name": "TSC"}}),
                    encoding="utf-8",
                )
                with patch("ui.dialogs.printer_label.LabelPrintPreviewDialog") as preview:
                    table._print(item)
                preview.assert_called_once_with({"printer_name": "TSC"}, item, table)
                preview.return_value.exec.assert_called_once_with()
            finally:
                os.chdir(original_cwd)


class BatchedInventoryFormTabTests(QtWidgetTestCase):
    def make_tab(self):
        manager = make_manager()
        with patch.object(batch_module.StateManager, "load", return_value={}), patch.object(
            batch_module, "defer_initial_load"
        ) as deferred:
            tab = self.keep_widget(InventoryFormTab(manager))
        deferred.assert_called_once_with(tab, tab.refresh_data)
        return tab, manager

    def test_type_change_and_recalculation_delegate_through_form_controls(self):
        tab, _manager = self.make_tab()
        tab.form.spin_weight.setValue(2)
        tab.form.spin_metal_cost.setValue(100)
        tab.form.spin_labor_cost.setValue(20)
        tab.form.spin_profit_margin.setValue(10)

        tab._recalculate()

        self.assertEqual(tab.form.spin_total_cost.value(), 240)
        self.assertEqual(tab.form.spin_selling_price.value(), 260)
        tab.form.combo_item_type.setCurrentIndex(1)
        tab._on_type_changed()
        self.assertFalse(tab.form.spin_weight.isEnabled())

    def test_save_item_adds_row_saves_reusable_state_and_emits_signal(self):
        tab, manager = self.make_tab()
        tab.form.inp_name.setText("Ring")
        tab.form.inp_barcode.setText("R-1")
        tab.form.combo_category.addItem("Rings", 3)
        tab.form.spin_weight.setValue(2.5)
        manager.inventory.add_item.return_value = 12
        manager.inventory.get_item_by_id.return_value = inventory_item(12, name="Ring")
        notified = MagicMock()
        tab.item_saved.connect(notified)

        with patch.object(batch_module.StateManager, "save") as save, patch(
            "ui.widgets.inventory.touch_product_entry.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            tab._save_item()

        question.assert_called_once()
        manager.inventory.add_item.assert_called_once()
        manager.supplier_operations.post_stocked_goods_receipt.assert_not_called()
        self.assertEqual(tab.session_table.table.rowCount(), 1)
        save.assert_called_once()
        notified.assert_called_once_with()
        self.assertEqual(tab.form.inp_barcode.text(), "")
        self.assertIn("Imprimer", tab.lbl_after_save_hint.text())

    def test_save_item_rejects_blank_name_without_inventory_write(self):
        tab, manager = self.make_tab()

        with patch.object(batch_module.QMessageBox, "warning") as warning:
            tab._save_item()

        warning.assert_called_once()
        manager.inventory.add_item.assert_not_called()

    def test_supplier_receipt_mode_calls_atomic_service_instead_of_regular_add(self):
        tab, manager = self.make_tab()
        tab.form.inp_name.setText("Bracelet")
        tab.form.combo_category.addItem("Bracelets", 3)
        tab.form.spin_weight.setValue(3.0)
        tab.form.combo_supplier.addItem("Atelier", 5)
        manager.supplier_operations.get_supplier_accounts.return_value = [{"id": 10, "code": "LOCAL"}]
        tab.form.combo_receipt_mode.setCurrentIndex(1)
        manager.supplier_operations.post_stocked_goods_receipt.return_value = (
            True, "saved", 91, 12
        )
        manager.inventory.get_item_by_id.return_value = inventory_item(12, name="Bracelet")
        token = batch_module.active_user_id.set(7)
        self.addCleanup(batch_module.active_user_id.reset, token)

        with patch.object(batch_module.StateManager, "save"), patch(
            "ui.widgets.inventory.touch_product_entry.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            tab._save_item()

        self.assertIn("Reception fournisseur a credit", question.call_args.args[2])
        manager.inventory.add_item.assert_not_called()
        kwargs = manager.supplier_operations.post_stocked_goods_receipt.call_args.kwargs
        self.assertEqual((kwargs["supplier_id"], kwargs["supplier_account_id"]), (5, 10))
        self.assertEqual(kwargs["user_id"], 7)
        self.assertEqual(tab.session_table.table.rowCount(), 1)

    def test_supplier_receipt_service_failure_does_not_show_saved_row(self):
        tab, manager = self.make_tab()
        tab.form.inp_name.setText("Bracelet")
        tab.form.combo_category.addItem("Bracelets", 3)
        tab.form.spin_weight.setValue(3.0)
        tab.form.combo_supplier.addItem("Atelier", 5)
        manager.supplier_operations.get_supplier_accounts.return_value = [{"id": 10, "code": "IMPORT"}]
        tab.form.combo_receipt_mode.setCurrentIndex(1)
        manager.supplier_operations.post_stocked_goods_receipt.return_value = (
            False, "ledger failed", None, None
        )

        with patch.object(batch_module.QMessageBox, "critical") as critical, patch(
            "ui.widgets.inventory.touch_product_entry.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            tab._save_item()

        critical.assert_called_once()
        manager.inventory.add_item.assert_not_called()
        self.assertEqual(tab.session_table.table.rowCount(), 0)

    def test_price_dialog_refreshes_form_and_notifies_only_when_accepted(self):
        tab, _manager = self.make_tab()
        tab.refresh_data = MagicMock()
        notified = MagicMock()
        tab.item_saved.connect(notified)

        with patch("ui.dialogs.price_update.PriceUpdateDialog") as dialog:
            dialog.return_value.exec.return_value = True
            tab._open_price_dialog()

        tab.refresh_data.assert_called_once_with()
        notified.assert_called_once_with()


class LegacyInventoryFormLogicTests(unittest.TestCase):
    class Harness:
        save_item = LegacyInventoryFormTab.save_item
        _delete_recent_item = LegacyInventoryFormTab._delete_recent_item
        _receipt_posting_data = LegacyInventoryFormTab._receipt_posting_data

        def __init__(self):
            self.manager = make_manager()
            self.session_added_items = []
            self.inp_name = MagicMock()
            self.inp_name.text.return_value = " Ring "
            self.inp_barcode = MagicMock()
            self.inp_barcode.text.return_value = "SKU"
            self.combo_item_type = MagicMock(currentData=lambda: "WEIGHT")
            self.combo_category = MagicMock(currentData=lambda: 3)
            self.combo_metal = MagicMock(currentData=lambda: 2)
            self.combo_margin_type = MagicMock(currentData=lambda: "FIXED")
            self.combo_location = MagicMock(currentData=lambda: 4)
            self.combo_supplier = MagicMock(currentData=lambda: 5)
            self.combo_receipt_mode = MagicMock(currentData=lambda: "INVENTORY_ONLY")
            self.combo_supplier_account = MagicMock(currentData=lambda: 10)
            self.spin_weight = MagicMock(value=lambda: 2.0)
            self.spin_qty = MagicMock(value=lambda: 1)
            self.spin_metal_cost = MagicMock(value=lambda: 100)
            self.spin_labor_cost = MagicMock(value=lambda: 20)
            self.spin_profit_margin = MagicMock(value=lambda: 10)
            self.spin_total_cost = MagicMock(value=lambda: 240)
            self.spin_selling_price = MagicMock(value=lambda: 260)
            self.item_saved = SimpleNamespace(emit=MagicMock())
            self.update_recent_table = MagicMock()
            self.clear_form = MagicMock()

    def test_legacy_form_saves_product_and_tracks_current_session_item(self):
        form = self.Harness()
        form.manager.inventory.add_item.return_value = 44
        form.manager.inventory.get_item_by_id.return_value = inventory_item(44)

        form.save_item()

        self.assertEqual(form.session_added_items[0]["id"], 44)
        form.update_recent_table.assert_called_once_with()
        form.clear_form.assert_called_once_with()
        form.item_saved.emit.assert_called_once_with()

    def test_legacy_form_removes_recent_item_only_after_confirmed_delete(self):
        form = self.Harness()
        item = inventory_item(5)
        form.session_added_items = [item]
        form.manager.inventory.delete_item.return_value = True

        with patch(
            "ui.widgets.inventory.inventory_list.inventory_form_tab.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            form._delete_recent_item(item)

        self.assertEqual(form.session_added_items, [])
        form.update_recent_table.assert_called_once_with()
        form.item_saved.emit.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
