import sys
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

from ui.widgets.master_data.categories_tab import CategoriesTab
from ui.widgets.master_data.currencies_tab import CurrenciesTab
from ui.widgets.master_data.expense_categories_tab import ExpenseCategoriesTab
from ui.widgets.master_data.invoice_notes_tab import InvoiceNotesTab
from ui.widgets.master_data.locations_tab import LocationsTab
from ui.widgets.master_data.metals_tab import MetalsTab
from ui.widgets.master_data.product_names_tab import ProductNamesTab
from ui.widgets.master_data.treasury_locations_tab import TreasuryLocationsTab


def field(value=""):
    widget = MagicMock()
    widget.text.return_value = value
    return widget


def row_table(values=None, data=None, row=0):
    table = MagicMock()
    table.currentRow.return_value = row
    cells = {}
    for column, value in enumerate(values or []):
        cell = MagicMock()
        cell.text.return_value = str(value)
        if column == len(values) - 1 and data is not None:
            cell.data.return_value = data
        cells[column] = cell
    table.item.side_effect = lambda _row, column: cells[column]
    return table


class CategoriesHarness:
    save_category = CategoriesTab.save_category
    delete_category = CategoriesTab.delete_category
    on_table_click = CategoriesTab.on_table_click

    def __init__(self):
        self.manager = SimpleNamespace(categories=MagicMock())
        self.inp_name = field(" Rings ")
        self.inp_invoice_name = field("")
        self.current_edit_id = None
        self.clear_form = MagicMock()
        self.load_data = MagicMock()
        self.btn_save = MagicMock()
        self.table = MagicMock()


class CategoryAndDictionaryUITests(unittest.TestCase):
    def test_category_creation_trims_name_and_uses_null_empty_invoice_label(self):
        view = CategoriesHarness()
        view.manager.categories.add_category.return_value = 9
        with patch("ui.widgets.master_data.categories_tab.QMessageBox.information") as information:
            view.save_category()
        view.manager.categories.add_category.assert_called_once_with("Rings", None)
        information.assert_called_once()
        view.clear_form.assert_called_once_with()
        view.load_data.assert_called_once_with()

    def test_category_update_and_selection_retain_invoice_display_label(self):
        view = CategoriesHarness()
        view.current_edit_id = 4
        view.inp_invoice_name.text.return_value = " Invoice Ring "
        view.save_category()
        view.manager.categories.update_category.assert_called_once_with(4, "Rings", "Invoice Ring")

        data = {"id": 7, "name": "Chains", "invoice_display_name": "Chain Invoice"}
        view.table = row_table(["7", "Chains"], data=data)
        view.on_table_click()
        self.assertEqual(view.current_edit_id, 7)
        view.inp_invoice_name.setText.assert_called_with("Chain Invoice")

    def test_category_delete_failure_warns_after_confirmation(self):
        view = CategoriesHarness()
        view.table = row_table(["7", "Used"])
        view.manager.categories.delete_category.return_value = False
        with (
            patch("ui.widgets.master_data.categories_tab.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.master_data.categories_tab.QMessageBox.warning") as warning,
        ):
            view.delete_category()
        view.manager.categories.delete_category.assert_called_once_with(7)
        warning.assert_called_once()

    def test_product_name_duplicate_is_reported_and_update_uses_selected_id(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(product_names=MagicMock()),
            inp_name=field(" Bracelet "),
            current_edit_id=None,
            clear_form=MagicMock(),
            load_data=MagicMock(),
        )
        view.manager.product_names.add_product_name.return_value = None
        with patch("ui.widgets.master_data.product_names_tab.QMessageBox.warning") as warning:
            ProductNamesTab.save_name(view)
        view.manager.product_names.add_product_name.assert_called_once_with("Bracelet")
        warning.assert_called_once()

        view.current_edit_id = 6
        ProductNamesTab.save_name(view)
        view.manager.product_names.update_product_name.assert_called_once_with(6, "Bracelet")

    def test_storage_location_delete_reports_referenced_location(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(storage_locations=MagicMock()),
            table=row_table(["3", "Display"]),
            load_data=MagicMock(),
            clear_form=MagicMock(),
        )
        view.manager.storage_locations.delete_location.return_value = False
        with (
            patch("ui.widgets.master_data.locations_tab.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.master_data.locations_tab.QMessageBox.warning") as warning,
        ):
            LocationsTab.delete_location(view)
        view.manager.storage_locations.delete_location.assert_called_once_with(3)
        warning.assert_called_once()


class CurrencyAndMetalUITests(unittest.TestCase):
    def _currency_view(self):
        return SimpleNamespace(
            manager=SimpleNamespace(currencies=MagicMock()),
            inp_code=field(" eur "),
            inp_name=field(" Euro "),
            inp_symbol=field(" E "),
            inp_rate=MagicMock(),
            chk_base=MagicMock(),
            current_edit_id=None,
            clear_form=MagicMock(),
            load_data=MagicMock(),
            btn_save=MagicMock(),
        )

    def test_new_currency_uppercases_code_and_passes_exchange_fields(self):
        view = self._currency_view()
        view.inp_rate.value.return_value = 151.5
        view.chk_base.isChecked.return_value = False
        view.manager.currencies.add_currency.return_value = True
        with patch("ui.widgets.master_data.currencies_tab.QMessageBox.information") as information:
            CurrenciesTab.save_currency(view)
        view.manager.currencies.add_currency.assert_called_once_with("EUR", "Euro", "E", 151.5, False)
        information.assert_called_once()

    def test_selecting_base_currency_locks_rate_and_populates_form(self):
        data = {"id": 1, "code": "DZD", "name": "Dinar", "symbol": "DA", "exchange_rate": 1, "is_base": True}
        view = self._currency_view()
        view.table = row_table(["DZD", "Dinar", "DA", "1", "OUI"], data=data)
        CurrenciesTab.on_table_click(view)
        self.assertEqual(view.current_edit_id, 1)
        view.inp_code.setReadOnly.assert_called_once_with(True)
        view.inp_rate.setEnabled.assert_called_once_with(False)

    def test_currency_removal_deactivates_after_mode_and_confirmation(self):
        view = self._currency_view()
        view._selected_currency_data = MagicMock(return_value={"id": 8, "code": "EUR"})
        view._ask_currency_removal_mode = MagicMock(return_value="deactivate")
        view._confirm_currency_removal = MagicMock(return_value=True)
        view.manager.currencies.deactivate_currency.return_value = (True, "done")

        with patch("ui.widgets.master_data.currencies_tab.QMessageBox.information") as information:
            CurrenciesTab.remove_currency(view)

        view._ask_currency_removal_mode.assert_called_once()
        view._confirm_currency_removal.assert_called_once()
        view.manager.currencies.deactivate_currency.assert_called_once_with(8)
        view.manager.currencies.delete_currency_with_operations.assert_not_called()
        information.assert_called_once()
        view.clear_form.assert_called_once_with()
        view.load_data.assert_called_once_with()

    def test_currency_removal_purges_operations_after_second_confirmation(self):
        view = self._currency_view()
        currency = {"id": 9, "code": "GBP"}
        usage = [{"label": "Mouvements de caisse", "count": 3}]
        view._selected_currency_data = MagicMock(return_value=currency)
        view._ask_currency_removal_mode = MagicMock(return_value="purge")
        view._confirm_currency_removal = MagicMock(return_value=True)
        view.manager.currencies.get_currency_usage.return_value = usage
        view.manager.currencies.delete_currency_with_operations.return_value = (True, "deleted")

        with patch("ui.widgets.master_data.currencies_tab.QMessageBox.information"):
            CurrenciesTab.remove_currency(view)

        view.manager.currencies.get_currency_usage.assert_called_once_with(9)
        view._confirm_currency_removal.assert_called_once_with(currency, "purge", usage)
        view.manager.currencies.delete_currency_with_operations.assert_called_once_with(9)

    def test_metal_creation_turns_blank_invoice_label_into_null(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(metal_types=MagicMock()),
            inp_name=field(" Gold 750 "),
            inp_purity=MagicMock(),
            inp_category=MagicMock(),
            inp_invoice_name=field(" "),
            inp_desc=field(" jewelry "),
            current_edit_id=None,
            clear_form=MagicMock(),
            load_data=MagicMock(),
        )
        view.inp_purity.value.return_value = 750.0
        view.inp_category.currentData.return_value = "GOLD"
        MetalsTab.save_metal(view)
        view.manager.metal_types.add_metal_type.assert_called_once_with(
            "Gold 750", 750.0, "GOLD", "jewelry", None
        )

    def test_metal_selection_resolves_category_and_invoice_name(self):
        metal = {
            "id": 4,
            "name": "Silver",
            "purity_value": 925,
            "metal_category": "SILVER",
            "description": "white",
            "invoice_display_name": "Silver Invoice",
        }
        item = MagicMock()
        item.data.return_value = metal
        view = SimpleNamespace(
            table=MagicMock(),
            inp_name=MagicMock(),
            inp_purity=MagicMock(),
            inp_desc=MagicMock(),
            inp_invoice_name=MagicMock(),
            inp_category=MagicMock(),
            btn_save=MagicMock(),
            current_edit_id=None,
        )
        view.table.currentRow.return_value = 0
        view.table.item.return_value = item
        view.inp_category.findData.return_value = 1
        MetalsTab.on_table_click(view)
        self.assertEqual(view.current_edit_id, 4)
        view.inp_category.setCurrentIndex.assert_called_once_with(1)
        view.inp_invoice_name.setText.assert_called_once_with("Silver Invoice")


class TreasuryNotesAndExpensesUITests(unittest.TestCase):
    def test_treasury_location_toggle_inverts_active_status_after_confirmation(self):
        location = {"id": 5, "name": "Register", "is_active": True}
        status_item = MagicMock()
        status_item.data.return_value = location
        view = SimpleNamespace(
            manager=SimpleNamespace(treasury=MagicMock()),
            table=MagicMock(),
            load_data=MagicMock(),
        )
        view.table.currentRow.return_value = 0
        view.table.item.return_value = status_item
        with patch("ui.widgets.master_data.treasury_locations_tab.QMessageBox.question", return_value=QMessageBox.Yes):
            TreasuryLocationsTab.toggle_status(view)
        view.manager.treasury.toggle_active_status.assert_called_once_with(5, False)
        view.load_data.assert_called_once_with()

    def test_new_treasury_location_uses_selected_type_and_description(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(treasury=MagicMock()),
            inp_name=field(" Safe "),
            combo_type=MagicMock(),
            inp_desc=field(" secure "),
            current_edit_id=None,
            clear_form=MagicMock(),
            load_data=MagicMock(),
        )
        view.combo_type.currentData.return_value = "SAFE"
        view.manager.treasury.create_location.return_value = True
        TreasuryLocationsTab.save_location(view)
        view.manager.treasury.create_location.assert_called_once_with("Safe", "SAFE", "secure")
        view.clear_form.assert_called_once_with()

    def test_invoice_note_duplicate_failure_is_reported(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(invoice_notes=MagicMock()),
            inp_note_text=field(" Warranty "),
            current_edit_id=None,
            clear_form=MagicMock(),
            load_data=MagicMock(),
        )
        view.manager.invoice_notes.add_note.return_value = False
        with patch("ui.widgets.master_data.invoice_notes_tab.QMessageBox.warning") as warning:
            InvoiceNotesTab.save_note(view)
        view.manager.invoice_notes.add_note.assert_called_once_with("Warranty")
        warning.assert_called_once()

    def test_expense_category_add_failure_and_confirmed_delete_failure_surface_messages(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(expense_categories=MagicMock()),
            inp_name=field("Rent"),
            current_id=8,
            load_data=MagicMock(),
            clear_form=MagicMock(),
        )
        view.manager.expense_categories.add_category.return_value = (False, "duplicate")
        view.manager.expense_categories.delete_category.return_value = (False, "used")
        with patch("ui.widgets.master_data.expense_categories_tab.QMessageBox.critical") as critical:
            ExpenseCategoriesTab.add_cat(view)
        critical.assert_called_once()
        with (
            patch("ui.widgets.master_data.expense_categories_tab.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.master_data.expense_categories_tab.QMessageBox.warning") as warning,
        ):
            ExpenseCategoriesTab.delete_cat(view)
        warning.assert_called_once()


if __name__ == "__main__":
    unittest.main()
