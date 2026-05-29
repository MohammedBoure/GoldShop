import ast
import os
from pathlib import Path
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea
from database.system_logger import active_user_id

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
class SupplierViewLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_supplier_touch_sidebar_is_scrollable(self):
        manager = SimpleNamespace()

        with (
            patch("ui.widgets.partners.suppliers_view.defer_initial_load"),
            patch("ui.widgets.partners.suppliers_view.qta.icon", return_value=QIcon()),
        ):
            view = SuppliersView(manager)

        try:
            scroll = view.findChild(QScrollArea, "supplierSidebarScroll")

            self.assertIsNotNone(scroll)
            self.assertTrue(scroll.widgetResizable())
            self.assertEqual(scroll.horizontalScrollBarPolicy(), Qt.ScrollBarAlwaysOff)
            self.assertEqual(scroll.verticalScrollBarPolicy(), Qt.ScrollBarAsNeeded)
            self.assertIsNotNone(scroll.widget())
            self.assertEqual(scroll.widget().objectName(), "supplierSidebarForm")
            self.assertEqual(view.tabs.tabText(1), "Crédit fournisseur")
            self.assertEqual(view.tbl_supplier_credit.columnCount(), 12)
            self.assertEqual(view.btn_credit_new.property("permission_key"), "supplier_credit_create")
            self.assertEqual(view.btn_credit_edit.property("permission_key"), "supplier_credit_update")
            self.assertEqual(view.btn_credit_publish.property("permission_key"), "supplier_credit_publish")
        finally:
            view.deleteLater()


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

    def test_filter_table_combines_name_search_and_gold_debt_mode(self):
        first = MagicMock()
        first.data.return_value = {"name": "Atelier Gold", "live_gold": 3}
        second = MagicMock()
        second.data.return_value = {"name": "Atelier Silver", "live_gold": 0}
        table = MagicMock()
        table.rowCount.return_value = 2
        table.item.side_effect = lambda row, _column: [first, second][row]
        view = SimpleNamespace(
            search_input=self._field("atelier"),
            radio_debt_money=MagicMock(),
            radio_debt_gold=MagicMock(),
            radio_debt_silver=MagicMock(),
            table=table,
        )
        view.radio_debt_money.isChecked.return_value = False
        view.radio_debt_gold.isChecked.return_value = True

        SuppliersView.filter_table(view)

        table.setRowHidden.assert_any_call(0, False)
        table.setRowHidden.assert_any_call(1, True)

    def test_filter_table_matches_declared_phone_search(self):
        item = MagicMock()
        item.data.return_value = {"name": "Atelier", "phone": "0550 12 34", "live_gold": 0}
        table = MagicMock()
        table.rowCount.return_value = 1
        table.item.return_value = item
        view = SimpleNamespace(
            search_input=self._field("0550"),
            radio_debt_money=MagicMock(),
            radio_debt_gold=MagicMock(),
            radio_debt_silver=MagicMock(),
            table=table,
        )
        view.radio_debt_money.isChecked.return_value = False
        view.radio_debt_gold.isChecked.return_value = False
        view.radio_debt_silver.isChecked.return_value = False

        SuppliersView.filter_table(view)

        table.setRowHidden.assert_called_once_with(0, False)

    def test_delete_supplier_refreshes_form_after_confirmed_delete(self):
        view = self._view()
        view.current_edit_id = 12
        view.manager.suppliers.delete_supplier.return_value = True

        with patch(
            "ui.widgets.partners.suppliers_view.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            SuppliersView.delete_supplier(view)

        view.manager.suppliers.delete_supplier.assert_called_once_with(12)
        view.load_data.assert_called_once_with()
        view.clear_form.assert_called_once_with()

    def _settlement_view(self):
        view = self._view()
        view.current_edit_id = 12
        view.current_supplier = {"base_metal_type_id": 4}
        view.manager.treasury_metals = MagicMock()
        view.manager.cash_box = MagicMock()
        view.manager.supplier_operations = MagicMock()
        view.manager.suppliers.get_supplier_current_balances.return_value = {}
        view.manager.supplier_operations.process_atomic_settlement.return_value = (True, "ok")
        view._supplier_purity = lambda _supplier: 750.0
        return view

    def test_supplier_purchase_is_delegated_to_atomic_service_without_ui_treasury_write(self):
        view = self._settlement_view()
        data = {
            "apply_to_coffre": True,
            "is_purchase": True,
            "coffre_id": 6,
            "supplier_purity": 750,
            "items": [{
                "mode": "METAL", "source_id": 2, "paid_value": 5.5,
                "titre_paye": 875, "is_assayed": True, "note": "new",
            }],
        }
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_final_data.return_value = data

        token = active_user_id.set(17)
        try:
            with (
                patch("ui.widgets.partners.supplier_dialogs.SupplierTransactionDialog", return_value=dialog),
                patch("ui.widgets.partners.suppliers_view.QMessageBox.information"),
            ):
                SuppliersView.open_transaction_dialog(view)
        finally:
            active_user_id.reset(token)

        view.manager.supplier_operations.process_atomic_settlement.assert_called_once_with(12, data, 17)
        view.manager.treasury_metals.add_metal.assert_not_called()
        view.manager.cash_box.add_transaction.assert_not_called()

    def test_supplier_payment_has_no_separate_treasury_or_cash_write_after_service(self):
        view = self._settlement_view()
        data = {
            "apply_to_coffre": True,
            "is_purchase": False,
            "coffre_id": 6,
            "supplier_purity": 750,
            "items": [{
                "mode": "METAL", "source_id": 2, "paid_value": 5,
                "titre_paye": 875, "metal_ids": [31, 32], "is_casse": True,
                "perte": 0.4, "value": 5.4, "note": "out",
            }],
        }
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_final_data.return_value = data

        token = active_user_id.set(17)
        try:
            with (
                patch("ui.widgets.partners.supplier_dialogs.SupplierTransactionDialog", return_value=dialog),
                patch("ui.widgets.partners.suppliers_view.QMessageBox.information"),
            ):
                SuppliersView.open_transaction_dialog(view)
        finally:
            active_user_id.reset(token)

        view.manager.supplier_operations.process_atomic_settlement.assert_called_once_with(12, data, 17)
        view.manager.treasury_metals.consume_metal.assert_not_called()
        view.manager.cash_box.add_transaction.assert_not_called()

    def test_supplier_financial_operation_is_rejected_without_authenticated_user(self):
        view = self._settlement_view()
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_final_data.return_value = {"items": []}

        token = active_user_id.set(None)
        try:
            with (
                patch("ui.widgets.partners.supplier_dialogs.SupplierTransactionDialog", return_value=dialog),
                patch("ui.widgets.partners.suppliers_view.QMessageBox.critical") as critical,
            ):
                SuppliersView.open_transaction_dialog(view)
        finally:
            active_user_id.reset(token)

        critical.assert_called_once()
        view.manager.supplier_operations.process_atomic_settlement.assert_not_called()

    def test_structured_receipt_service_failure_does_not_refresh_or_show_success(self):
        view = self._settlement_view()
        view.manager.currencies = MagicMock()
        view.manager.treasury = MagicMock()
        view.manager.supplier_operations.get_supplier_account_summary.return_value = {
            "accounts": [{
                "supplier_account_id": 10, "account_code": "LOCAL", "account_name": "Locale",
                "reference_purity": 750, "is_active": True,
            }]
        }
        view.manager.currencies.get_all_currencies.return_value = [{"id": 4, "code": "OR"}]
        view.manager.treasury.get_all_locations.return_value = [{"id": 6, "name": "Coffre"}]
        view.manager.supplier_operations.post_structured_receipt.return_value = (False, "insert failed", None)
        view.refresh_account_summary = MagicMock()
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = {
            "supplier_account_id": 10,
            "lines": [{"raw_weight": 2}],
            "location_id": 6,
            "currency_id": 4,
            "description": "receipt",
            "operation_date": None,
            "requires_review": False,
        }

        token = active_user_id.set(17)
        try:
            with (
                patch("ui.widgets.partners.supplier_ledger_dialogs.SupplierReceiptDialog", return_value=dialog),
                patch("ui.widgets.partners.suppliers_view.QMessageBox.critical") as critical,
                patch("ui.widgets.partners.suppliers_view.QMessageBox.information") as information,
            ):
                SuppliersView.open_structured_receipt_dialog(view)
        finally:
            active_user_id.reset(token)

        critical.assert_called_once()
        information.assert_not_called()
        view.load_data.assert_not_called()
        view.refresh_account_summary.assert_not_called()

    def test_structured_receipt_success_calls_service_and_refreshes_account_summary(self):
        view = self._settlement_view()
        view.manager.currencies = MagicMock()
        view.manager.treasury = MagicMock()
        view.manager.supplier_operations.get_supplier_account_summary.return_value = {
            "accounts": [{
                "supplier_account_id": 11, "account_code": "IMPORT", "account_name": "Importation",
                "reference_purity": 750, "is_active": True,
            }]
        }
        view.manager.currencies.get_all_currencies.return_value = [{"id": 4, "code": "OR"}]
        view.manager.treasury.get_all_locations.return_value = [{"id": 6, "name": "Coffre"}]
        view.manager.supplier_operations.post_structured_receipt.return_value = (True, "ok", 201)
        view.refresh_account_summary = MagicMock()
        data = {
            "supplier_account_id": 11,
            "lines": [{"raw_weight": 10, "input_purity": 710, "labor_price_per_gram": 8}],
            "location_id": 6,
            "currency_id": 4,
            "description": "Zelbah Rachid",
            "operation_date": "2026-05-26",
            "requires_review": True,
        }
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = data

        token = active_user_id.set(17)
        try:
            with (
                patch("ui.widgets.partners.supplier_ledger_dialogs.SupplierReceiptDialog", return_value=dialog),
                patch("ui.widgets.partners.suppliers_view.QMessageBox.information") as information,
            ):
                SuppliersView.open_structured_receipt_dialog(view)
        finally:
            active_user_id.reset(token)

        view.manager.supplier_operations.post_structured_receipt.assert_called_once_with(
            12, 11, data["lines"], 6, 4, 17, "Zelbah Rachid", "2026-05-26"
        )
        view.load_data.assert_called_once_with()
        view.refresh_account_summary.assert_called_once_with()
        self.assertIn("revue", information.call_args.args[2])

    def test_supplier_statement_dialog_is_opened_for_selected_supplier(self):
        view = self._view()
        view.current_edit_id = 12
        dialog = MagicMock()

        with patch(
            "ui.widgets.partners.supplier_statement_dialog.SupplierStatementDialog",
            return_value=dialog,
        ):
            SuppliersView.open_statement_dialog(view)

        dialog.exec.assert_called_once_with()

    def test_supplier_global_debt_report_dialog_is_available_without_selection(self):
        view = self._view()
        dialog = MagicMock()

        with patch(
            "ui.widgets.partners.supplier_statement_dialog.SupplierDebtSummaryDialog",
            return_value=dialog,
        ):
            SuppliersView.open_debt_report_dialog(view)

        dialog.exec.assert_called_once_with()

    def test_supplier_credit_tab_loads_rows_and_filters(self):
        manager = SimpleNamespace(
            suppliers=MagicMock(),
            supplier_credits=MagicMock(),
        )
        manager.suppliers.get_suppliers_with_current_balances.return_value = [
            {"id": 12, "name": "Rachid"}
        ]
        manager.supplier_credits.list_supplier_credit_rows.return_value = [{
            "id": 7,
            "supplier_id": 12,
            "supplier_name": "Rachid",
            "supplier_account_id": 10,
            "account_code": "LOCAL",
            "operation_date": "2026-05-29",
            "ledger_domain": "SUPPLIER",
            "article_description": "Balance initiale",
            "raw_weight": 3,
            "input_purity": 750,
            "accounted_weight": 3,
            "labor_amount": 0,
            "money_amount": 120,
            "validation_status": "READY",
            "published_operation_id": None,
        }]
        with (
            patch("ui.widgets.partners.suppliers_view.defer_initial_load"),
            patch("ui.widgets.partners.suppliers_view.qta.icon", return_value=QIcon()),
        ):
            view = SuppliersView(manager)
        self.addCleanup(view.close)

        view._reload_credit_supplier_filter()
        view.combo_credit_supplier.setCurrentIndex(1)
        view.inp_credit_account.setText("LOCAL")
        view.load_supplier_credit_rows()

        kwargs = manager.supplier_credits.list_supplier_credit_rows.call_args.kwargs
        self.assertEqual(kwargs["supplier_id"], 12)
        self.assertEqual(kwargs["account_code"], "LOCAL")
        self.assertEqual(view.tbl_supplier_credit.item(0, 0).text(), "Rachid")
        self.assertEqual(view.tbl_supplier_credit.item(0, 10).text(), "À vérifier")
        view.tbl_supplier_credit.selectRow(0)
        self.assertTrue(view.btn_credit_publish.isEnabled())

    def test_supplier_credit_publish_requires_ready_and_calls_service(self):
        manager = SimpleNamespace(
            suppliers=MagicMock(),
            supplier_credits=MagicMock(),
        )
        manager.suppliers.get_suppliers_with_current_balances.return_value = []
        manager.supplier_credits.list_supplier_credit_rows.return_value = [{
            "id": 7,
            "supplier_id": 12,
            "supplier_name": "Rachid",
            "account_code": "LOCAL",
            "operation_date": "2026-05-29",
            "ledger_domain": "SUPPLIER",
            "article_description": "Balance initiale",
            "raw_weight": 0,
            "input_purity": 0,
            "accounted_weight": 0,
            "labor_amount": 0,
            "money_amount": 120,
            "validation_status": "READY",
            "published_operation_id": None,
        }]
        manager.supplier_credits.publish_supplier_credit_row.return_value = (True, "ok", 88)
        with (
            patch("ui.widgets.partners.suppliers_view.defer_initial_load"),
            patch("ui.widgets.partners.suppliers_view.qta.icon", return_value=QIcon()),
        ):
            view = SuppliersView(manager)
        self.addCleanup(view.close)
        view.load_data = MagicMock()
        token = active_user_id.set(9)
        try:
            view.load_supplier_credit_rows()
            view.tbl_supplier_credit.selectRow(0)
            with (
                patch("ui.widgets.partners.suppliers_view.QMessageBox.question", return_value=QMessageBox.Yes),
                patch("ui.widgets.partners.suppliers_view.QMessageBox.information"),
            ):
                view.publish_selected_supplier_credit()
        finally:
            active_user_id.reset(token)

        manager.supplier_credits.publish_supplier_credit_row.assert_called_once_with(7, user_id=9)
        view.load_data.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
