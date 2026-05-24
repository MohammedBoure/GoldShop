import ast
from pathlib import Path
import unittest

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


if __name__ == "__main__":
    unittest.main()
