import ast
from pathlib import Path
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

try:
    from ui.widgets.partners.suppliers_view import SuppliersView
except ImportError:
    SuppliersView = None


@unittest.skipIf(SuppliersView is None, "PySide6/qtawesome UI dependencies are not installed.")
class SupplierViewCalculationTests(unittest.TestCase):
    class LogicHarness:
        GOLD_REFERENCE_PURITY = 750.0
        _supplier_purity = SuppliersView._supplier_purity if SuppliersView else None
        _total_gold_debt_equivalent_750 = SuppliersView._total_gold_debt_equivalent_750 if SuppliersView else None

        def __init__(self):
            self._metal_purity_by_id = {1: 750.0, 2: 875.0}

    def setUp(self):
        self.view = self.LogicHarness()

    def test_supplier_purity_uses_loaded_metal_map(self):
        self.assertEqual(self.view._supplier_purity({"base_metal_type_id": 2}), 875.0)

    def test_supplier_purity_defaults_to_750_when_not_defined(self):
        self.assertEqual(self.view._supplier_purity({"base_metal_type_id": 999}), 750.0)

    def test_total_gold_debt_converts_each_positive_balance_to_750(self):
        suppliers = [
            {"live_gold": 10, "purity": 875},
            {"live_gold": 3, "purity": 750},
        ]
        self.assertAlmostEqual(self.view._total_gold_debt_equivalent_750(suppliers), 14.6666667)

    def test_total_gold_debt_excludes_zero_and_credit_balances(self):
        suppliers = [
            {"live_gold": 2, "purity": 750},
            {"live_gold": 0, "purity": 999},
            {"live_gold": -50, "purity": 999},
        ]
        self.assertEqual(self.view._total_gold_debt_equivalent_750(suppliers), 2.0)

    def test_total_gold_debt_resolves_purity_from_metal_map_when_needed(self):
        suppliers = [{"live_gold": 4, "base_metal_type_id": 2}]
        self.assertAlmostEqual(self.view._total_gold_debt_equivalent_750(suppliers), 4.6666667)


class DeferredPartnerImportTests(unittest.TestCase):
    @staticmethod
    def _top_level_import_modules(path):
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        return {
            node.module
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module
        }

    def test_suppliers_view_does_not_import_heavy_dialogs_at_module_load(self):
        modules = self._top_level_import_modules("ui/widgets/partners/suppliers_view.py")
        self.assertNotIn("ui.widgets.finance.transfer_dialog", modules)
        self.assertNotIn("supplier_dialogs", modules)

    def test_clients_view_does_not_import_customer_detail_at_module_load(self):
        modules = self._top_level_import_modules("ui/widgets/partners/clients_tab.py")
        self.assertNotIn("ui.dialogs.customer_detail_dialog", modules)


@unittest.skipIf(SuppliersView is None, "PySide6/qtawesome UI dependencies are not installed.")
class SupplierEditingLogicTests(unittest.TestCase):
    @staticmethod
    def _field(text=""):
        field = MagicMock()
        field.text.return_value = text
        field.toPlainText.return_value = text
        return field

    def _view(self):
        manager = SimpleNamespace(suppliers=MagicMock())
        view = SimpleNamespace(
            manager=manager,
            current_edit_id=None,
            inp_name=self._field("Atelier"),
            inp_phone=self._field("0550"),
            inp_address=self._field("Rue"),
            combo_metal=MagicMock(),
            spin_init_gold=MagicMock(),
            spin_init_money=MagicMock(),
            spin_init_silver=MagicMock(),
            load_data=MagicMock(),
            clear_form=MagicMock(),
        )
        view.combo_metal.currentData.return_value = 4
        view.spin_init_gold.value.return_value = 2.5
        view.spin_init_money.value.return_value = 400
        view.spin_init_silver.value.return_value = 1.25
        return view

    def test_new_supplier_is_saved_with_opening_balances(self):
        view = self._view()
        view.manager.suppliers.add_supplier.return_value = 19

        SuppliersView.save_supplier(view)

        kwargs = view.manager.suppliers.add_supplier.call_args.kwargs
        self.assertEqual(kwargs["name"], "Atelier")
        self.assertEqual(kwargs["base_metal_id"], 4)
        self.assertEqual(kwargs["bal_gold"], 2.5)
        self.assertEqual(kwargs["bal_money"], 400)
        view.load_data.assert_called_once_with()
        view.clear_form.assert_called_once_with()

    def test_existing_supplier_uses_update_operation(self):
        view = self._view()
        view.current_edit_id = 12
        view.manager.suppliers.update_supplier.return_value = True

        SuppliersView.save_supplier(view)

        self.assertEqual(view.manager.suppliers.update_supplier.call_args.kwargs["sid"], 12)
        view.manager.suppliers.add_supplier.assert_not_called()

    def test_blank_supplier_name_is_rejected_before_database_call(self):
        view = self._view()
        view.inp_name.text.return_value = "  "

        with patch("ui.widgets.partners.suppliers_view.QMessageBox.warning") as warning:
            SuppliersView.save_supplier(view)

        warning.assert_called_once()
        view.manager.suppliers.add_supplier.assert_not_called()


if __name__ == "__main__":
    unittest.main()
