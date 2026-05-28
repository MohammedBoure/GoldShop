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

from ui.widgets.partners import supplier_dialogs
from ui.widgets.partners.supplier_dialogs import (
    SupplierEditTransactionDialog,
    SupplierHistoryDialog,
    SupplierTransactionDialog,
    _get_supplier_purity,
)
from ui.widgets.partners.supplier_touch_helpers import build_settlement_summary
from database.system_logger import active_user_id


def checked(value=False):
    widget = MagicMock()
    widget.isChecked.return_value = value
    return widget


def spin(value=0.0):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


def combo(data=None):
    widget = MagicMock()
    widget.currentData.return_value = data
    return widget


class SupplierTransactionHarness:
    _is_metal_currency = SupplierTransactionDialog._is_metal_currency
    _on_op_type_changed = SupplierTransactionDialog._on_op_type_changed
    _on_fixing_toggled = SupplierTransactionDialog._on_fixing_toggled
    _update_fixing_total = SupplierTransactionDialog._update_fixing_total
    _on_currency_changed = SupplierTransactionDialog._on_currency_changed
    open_metal_selection = SupplierTransactionDialog.open_metal_selection
    _solder_dette = SupplierTransactionDialog._solder_dette
    _add_item = SupplierTransactionDialog._add_item
    _refresh_summary = SupplierTransactionDialog._refresh_summary
    get_final_data = SupplierTransactionDialog.get_final_data

    def __init__(self):
        self.manager = SimpleNamespace(treasury_metals=MagicMock())
        self.supplier_purity = 750.0
        self.balances = []
        self.currencies = [
            {"id": 1, "code": "DZD", "name": "Dinar", "symbol": "DA"},
            {"id": 2, "code": "OR", "name": "Gold", "symbol": "g"},
        ]
        self.payment_items = []
        self.selected_metal_ids = []
        self.selected_physical_weight = 0.0
        self.selected_equiv_weight = 0.0
        self.combo_currency = combo(self.currencies[0])
        self.combo_coffre = combo(6)
        self.btn_purchase = checked(False)
        self.btn_payment = checked(True)
        self.chk_real_move = checked(True)
        self.chk_fixing = checked(False)
        self.coffre_frame = MagicMock()
        self.coffre_frame.isVisible.return_value = True
        self.fixing_frame = MagicMock()
        self.fixing_frame.isVisible.return_value = False
        self.fixing_inputs = MagicMock()
        self.spin_val = spin(0)
        self.spin_fix_price = spin(0)
        self.numpad_btn = MagicMock()
        self.btn_select_metals = MagicMock()
        self.btn_solder = MagicMock()
        self.lbl_val = MagicMock()
        self.lbl_fix_total = MagicMock()
        self.lbl_totals = MagicMock()
        self.inp_note = MagicMock()
        self.inp_note.text.return_value = ""
        self._add_row = MagicMock()


class SupplierDialogCalculationTests(unittest.TestCase):
    def test_supplier_purity_resolves_metal_type_and_falls_back_to_750(self):
        manager = SimpleNamespace(metal_types=MagicMock())
        manager.metal_types.get_all_metal_types.return_value = [{"id": 4, "purity_value": 875}]

        self.assertEqual(_get_supplier_purity({"base_metal_type_id": 4}, manager), 875.0)
        self.assertEqual(_get_supplier_purity({"base_metal_type_id": 99}, manager), 750.0)

    def test_edit_transaction_result_keeps_money_and_weight_by_asset_mode(self):
        dialog = SimpleNamespace(
            spin_amount=spin(3),
            spin_money=spin(100),
            spin_weight=spin(3),
            show_money=True,
            show_weight=False,
            inp_notes=MagicMock(),
        )
        dialog.inp_notes.toPlainText.return_value = "edit"

        result = SupplierEditTransactionDialog.get_data(dialog)

        self.assertEqual(result, {"amount": 3, "money": 100, "weight": None, "notes": "edit"})

    def test_currency_classifier_recognizes_metals(self):
        dialog = SupplierTransactionHarness()

        self.assertTrue(dialog._is_metal_currency({"code": "OR"}))
        self.assertFalse(dialog._is_metal_currency({"code": "DZD"}))

    def test_fixing_toggle_replaces_piece_selection_with_weight_input(self):
        dialog = SupplierTransactionHarness()
        dialog.chk_fixing.isChecked.return_value = True
        dialog.fixing_frame.isVisible.return_value = True
        dialog.spin_val.value.return_value = 2
        dialog.spin_fix_price.value.return_value = 15000

        dialog._on_fixing_toggled(True)

        dialog.fixing_inputs.setVisible.assert_called_once_with(True)
        dialog.btn_select_metals.setVisible.assert_called_once_with(False)
        dialog.spin_val.setSuffix.assert_called_once()
        self.assertIn("30,000.00", dialog.lbl_fix_total.setText.call_args.args[0])

    def test_cash_currency_context_shows_amount_field(self):
        dialog = SupplierTransactionHarness()

        dialog._on_currency_changed()

        dialog.fixing_frame.setVisible.assert_called_with(False)
        dialog.spin_val.setSuffix.assert_called_once_with("  DA")
        dialog.lbl_val.setText.assert_called_once_with("Montant :")

    def test_gold_purchase_context_requires_visible_real_treasury_receipt(self):
        dialog = SupplierTransactionHarness()
        dialog.combo_currency.currentData.return_value = dialog.currencies[1]
        dialog.btn_purchase.isChecked.return_value = True
        dialog.btn_payment.isChecked.return_value = False

        dialog._on_currency_changed()

        dialog.chk_real_move.setChecked.assert_called_once_with(True)
        dialog.coffre_frame.setVisible.assert_called_once_with(True)
        dialog.spin_val.setSuffix.assert_called_once_with(" g")

    def test_metal_selection_computes_physical_and_equivalent_weight(self):
        dialog = SupplierTransactionHarness()
        dialog.combo_currency.currentData.return_value = dialog.currencies[1]
        dialog.manager.treasury_metals.get_available_metals.return_value = [
            {"id": 3, "net_weight": 2, "purity": 750},
            {"id": 4, "net_weight": 1, "purity": 875},
        ]
        selector = MagicMock()
        selector.exec.return_value = True
        selector.selected_ids = [3, 4]

        with patch.object(supplier_dialogs, "MetalSelectionDialog", return_value=selector):
            dialog.open_metal_selection()

        self.assertEqual(dialog.selected_physical_weight, 3.0)
        self.assertAlmostEqual(dialog.selected_equiv_weight, 3.1666667)
        dialog.spin_val.setValue.assert_called_once_with(3.0)

    def test_solder_debt_adds_cash_balance_and_warns_for_metal(self):
        dialog = SupplierTransactionHarness()
        dialog.balances = [{"code": "DZD", "balance": 120}, {"code": "OR", "balance": 2}]

        with patch("ui.widgets.partners.supplier_dialogs.QMessageBox.warning") as warning:
            dialog._solder_dette()

        dialog._add_row.assert_called_once()
        self.assertEqual(dialog._add_row.call_args.kwargs["paid_val"], 120.0)
        warning.assert_called_once()

    def test_add_cash_item_creates_money_row_and_resets_input(self):
        dialog = SupplierTransactionHarness()
        dialog.spin_val.value.return_value = 200

        dialog._add_item()

        args = dialog._add_row.call_args.args
        self.assertEqual(args[0], "MONEY")
        self.assertEqual(args[4], 200)
        dialog.spin_val.setValue.assert_called_with(0)

    def test_add_gold_fixing_converts_weight_to_cash_payment(self):
        dialog = SupplierTransactionHarness()
        dialog.combo_currency.currentData.return_value = dialog.currencies[1]
        dialog.chk_fixing.isChecked.return_value = True
        dialog.fixing_frame.isVisible.return_value = True
        dialog.spin_val.value.return_value = 2
        dialog.spin_fix_price.value.return_value = 14000

        dialog._add_item()

        args = dialog._add_row.call_args.args
        self.assertEqual(args[0], "METAL")
        self.assertEqual(args[4], 28000)
        self.assertEqual(args[5], 2)
        self.assertTrue(args[10])

    def test_add_physical_gold_payment_requires_selected_piece(self):
        dialog = SupplierTransactionHarness()
        dialog.combo_currency.currentData.return_value = dialog.currencies[1]

        with patch("ui.widgets.partners.supplier_dialogs.QMessageBox.warning") as warning:
            dialog._add_item()

        warning.assert_called_once()
        dialog._add_row.assert_not_called()

    def test_summary_counts_cash_fixing_gold_and_silver(self):
        dialog = SupplierTransactionHarness()
        dialog.payment_items = [
            {"mode": "MONEY", "source_name": "DZD", "value": 100, "paid_value": 100},
            {"mode": "METAL", "source_name": "OR", "value": 2, "paid_value": 25000, "is_fixing": True},
            {"mode": "METAL", "source_name": "ARG", "value": 4, "paid_value": 4},
        ]

        dialog._refresh_summary()

        text = dialog.lbl_totals.setText.call_args.args[0]
        self.assertIn("25,100.00 DA", text)
        self.assertIn("2.000 g Or", text)
        self.assertIn("4.000 g Arg", text)

    def test_settlement_confirmation_summary_mentions_cash_fixing_and_gold(self):
        dialog = SupplierTransactionHarness()
        dialog.payment_items = [
            {"mode": "METAL", "source_name": "OR", "value": 2, "paid_value": 28000, "is_fixing": True},
            {"mode": "MONEY", "source_name": "DZD", "value": 150, "paid_value": 150},
        ]
        dialog.btn_purchase.isChecked.return_value = False
        dialog.supplier_name = "Supplier Anonymous"

        summary = build_settlement_summary(dialog)

        self.assertIn("Supplier Anonymous", summary)
        self.assertIn("Cash / fixing : 28150.00 DA", summary)
        self.assertIn("Or equiv. : 2.000 g", summary)

    def test_final_data_appends_global_note_and_suppresses_hidden_coffre_move(self):
        dialog = SupplierTransactionHarness()
        dialog.payment_items = [{"note": "base"}]
        dialog.inp_note.text.return_value = "global"
        dialog.coffre_frame.isVisible.return_value = False

        result = dialog.get_final_data()

        self.assertEqual(result["items"][0]["note"], "base | global")
        self.assertFalse(result["apply_to_coffre"])


class SupplierHistoryActionTests(unittest.TestCase):
    def test_history_running_balance_is_kept_separately_by_account(self):
        rows = [
            {"supplier_account_code": "LOCAL", "weight_delta": -1, "money_delta": 0},
            {"supplier_account_code": "IMPORT", "weight_delta": 2, "money_delta": 30},
            {"supplier_account_code": "LOCAL", "weight_delta": 4, "money_delta": 80},
        ]

        result = SupplierHistoryDialog._with_running_account_balances(rows)

        self.assertEqual(result[0]["_running_weight"], 3.0)
        self.assertEqual(result[0]["_running_money"], 80.0)
        self.assertEqual(result[1]["_running_weight"], 2.0)
        self.assertEqual(result[1]["_running_money"], 30.0)

    def test_history_edit_is_blocked_without_rewriting_published_transaction(self):
        history = SimpleNamespace(manager=SimpleNamespace(suppliers=MagicMock()), load_history=MagicMock())

        with patch("ui.widgets.partners.supplier_dialogs.QMessageBox.warning") as warning:
            SupplierHistoryDialog.open_edit_dialog(history, {"id": 8})

        warning.assert_called_once()
        history.manager.suppliers.update_transaction.assert_not_called()
        history.load_history.assert_not_called()

    def test_history_delete_is_blocked_without_erasing_financial_evidence(self):
        history = SimpleNamespace(manager=SimpleNamespace(suppliers=MagicMock()), load_history=MagicMock())

        with patch("ui.widgets.partners.supplier_dialogs.QMessageBox.warning") as warning:
            SupplierHistoryDialog.delete_record(history, 10)

        warning.assert_called_once()
        history.manager.suppliers.delete_transaction.assert_not_called()
        history.load_history.assert_not_called()

    def test_history_reversal_uses_authenticated_user_and_documented_reason(self):
        service = MagicMock()
        service.post_reversal.return_value = (True, "ok", 51)
        history = SimpleNamespace(
            manager=SimpleNamespace(supplier_operations=service),
            load_history=MagicMock(),
        )
        token = active_user_id.set(7)
        try:
            with (
                patch.object(supplier_dialogs.QInputDialog, "getText", return_value=("Erreur source", True)),
                patch.object(supplier_dialogs.QMessageBox, "information"),
            ):
                SupplierHistoryDialog.reverse_operation(history, 44)
        finally:
            active_user_id.reset(token)

        service.post_reversal.assert_called_once_with(44, 7, "Erreur source")
        history.load_history.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
