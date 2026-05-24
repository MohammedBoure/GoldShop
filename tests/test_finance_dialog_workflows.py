import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from PySide6.QtWidgets import QMessageBox

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.finance.transaction_dialog import TransactionDialog
from ui.widgets.finance.transfer_dialog import TransferDialog


def value_widget(value=0.0):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


def combo_widget(text="", data=None):
    widget = MagicMock()
    widget.currentText.return_value = text
    widget.currentData.return_value = data
    return widget


class TransactionHarness:
    on_context_change = TransactionDialog.on_context_change
    toggle_casse = TransactionDialog.toggle_casse
    calculate_net_weight = TransactionDialog.calculate_net_weight
    validate_and_accept = TransactionDialog.validate_and_accept
    get_data = TransactionDialog.get_data

    def __init__(self):
        self.t_type = "IN"
        self.is_metal = True
        self.default_gold_purity = 750.0
        self.default_silver_purity = 925.0
        self.selected_client_id = 8
        self.selected_metal_ids = []
        self.selected_metal_weight = 0.0
        self.chk_assayed = MagicMock()
        self.chk_assayed.isChecked.return_value = False
        self.chk_casse = MagicMock()
        self.chk_casse.isChecked.return_value = False
        self.spin_poids_brut = value_widget()
        self.spin_perte = value_widget()
        self.spin_titre_out = value_widget(750.0)
        self.spin_amount = value_widget()
        self.combo_loc = combo_widget(data=3)
        self.combo_currency = combo_widget("OR", 2)
        self.txt_desc = MagicMock()
        self.txt_desc.toPlainText.return_value = ""
        self.lbl_converted_info = MagicMock()
        self.lbl_table = MagicMock()
        self.btn_select_metals = MagicMock()
        self.lbl_amount = MagicMock()
        self.amount_container = MagicMock()
        self.casse_widget = MagicMock()
        self.accept = MagicMock()


class TransactionDialogLogicTests(unittest.TestCase):
    def test_fonte_calculation_sets_net_weight_and_converted_display(self):
        dialog = TransactionHarness()
        dialog.chk_casse.isChecked.return_value = True
        dialog.spin_poids_brut.value.return_value = 10.0
        dialog.spin_perte.value.return_value = 2.0
        dialog.spin_titre_out.value.return_value = 375.0

        dialog.calculate_net_weight()

        dialog.spin_amount.setValue.assert_called_once_with(8.0)
        self.assertIn("4.000", dialog.lbl_converted_info.setText.call_args.args[0])

    def test_fonte_entry_preserves_real_weights_and_converts_accounting_amount(self):
        dialog = TransactionHarness()
        dialog.chk_casse.isChecked.return_value = True
        dialog.chk_assayed.isChecked.return_value = True
        dialog.spin_poids_brut.value.return_value = 10.0
        dialog.spin_perte.value.return_value = 2.0
        dialog.spin_titre_out.value.return_value = 375.0
        dialog.spin_amount.value.return_value = 8.0
        dialog.txt_desc.toPlainText.return_value = "lot"

        data = dialog.get_data()

        self.assertEqual(data["amount"], 4.0)
        self.assertEqual(data["brut"], 5.0)
        self.assertEqual(data["perte"], 1.0)
        self.assertEqual(data["metal_gross_weight"], 10.0)
        self.assertEqual(data["metal_loss_weight"], 2.0)
        self.assertTrue(data["is_fonte"])
        self.assertIn("lot", data["desc"])

    def test_assayed_metal_withdrawal_returns_selected_physical_pieces(self):
        dialog = TransactionHarness()
        dialog.t_type = "OUT"
        dialog.chk_assayed.isChecked.return_value = True
        dialog.selected_metal_ids = [41, 42]
        dialog.selected_metal_weight = 6.25

        data = dialog.get_data()

        self.assertEqual(data["selected_metal_ids"], [41, 42])
        self.assertEqual(data["amount"], 6.25)
        self.assertNotIn("is_fonte", data)

    def test_standard_cash_entry_returns_direct_amount(self):
        dialog = TransactionHarness()
        dialog.is_metal = False
        dialog.combo_currency = combo_widget("DZD", 1)
        dialog.spin_amount.value.return_value = 500.0
        dialog.txt_desc.toPlainText.return_value = "cash"

        data = dialog.get_data()

        self.assertEqual(data["amount"], 500.0)
        self.assertFalse(data["is_fonte"])
        self.assertEqual(data["desc"], "cash")
        self.assertEqual(data["metal_gross_weight"], 500.0)

    def test_assayed_withdrawal_requires_a_selected_piece(self):
        dialog = TransactionHarness()
        dialog.t_type = "OUT"
        dialog.chk_assayed.isChecked.return_value = True

        with patch("ui.widgets.finance.transaction_dialog.QMessageBox.warning") as warning:
            dialog.validate_and_accept()

        warning.assert_called_once()
        dialog.accept.assert_not_called()

    def test_positive_non_assayed_amount_is_accepted(self):
        dialog = TransactionHarness()
        dialog.t_type = "OUT"
        dialog.chk_assayed.isChecked.return_value = False
        dialog.spin_amount.value.return_value = 1.5

        dialog.validate_and_accept()

        dialog.accept.assert_called_once_with()

    def test_metal_entry_context_enables_assay_and_sets_default_purity(self):
        dialog = TransactionHarness()
        dialog.calculate_net_weight = MagicMock()

        dialog.on_context_change()

        self.assertTrue(dialog.is_metal)
        dialog.spin_titre_out.setValue.assert_called_once_with(750.0)
        dialog.chk_assayed.setVisible.assert_called_once_with(True)
        dialog.spin_amount.setSuffix.assert_called_once_with(" g")
        dialog.calculate_net_weight.assert_called_once_with()

    def test_cash_context_hides_metal_controls_and_resets_casse(self):
        dialog = TransactionHarness()
        dialog.combo_currency.currentText.return_value = "DZD"
        dialog.chk_casse.isChecked.return_value = True
        dialog.calculate_net_weight = MagicMock()

        dialog.on_context_change()

        self.assertFalse(dialog.is_metal)
        dialog.chk_assayed.setVisible.assert_called_once_with(False)
        dialog.chk_casse.setChecked.assert_called_once_with(False)
        dialog.spin_amount.setSuffix.assert_called_once_with(" DA")

    def test_toggle_casse_shows_conversion_inputs_and_recalculates(self):
        dialog = TransactionHarness()
        dialog.calculate_net_weight = MagicMock()

        dialog.toggle_casse(True)

        dialog.casse_widget.setVisible.assert_called_once_with(True)
        dialog.lbl_converted_info.setVisible.assert_called_once_with(True)
        dialog.spin_amount.setReadOnly.assert_called_once_with(True)
        dialog.calculate_net_weight.assert_called_once_with()


class CurrencyCombo:
    def __init__(self, entries):
        self.entries = entries

    def count(self):
        return len(self.entries)

    def itemText(self, index):
        return self.entries[index][0]

    def itemData(self, index):
        return self.entries[index][1]


class TransferHarness:
    on_curr_changed = TransferDialog.on_curr_changed
    add_all_balances_to_queue = TransferDialog.add_all_balances_to_queue
    add_to_queue = TransferDialog.add_to_queue
    do_batch_transfer = TransferDialog.do_batch_transfer

    def __init__(self):
        self.manager = SimpleNamespace(
            treasury=MagicMock(),
            treasury_metals=MagicMock(),
        )
        self.transfers_queue = []
        self.combo_from = combo_widget("Caisse", 4)
        self.combo_to = combo_widget("Coffre", 9)
        self.combo_curr = CurrencyCombo([("DZD", 1), ("OR", 2)])
        self.inp_note = MagicMock()
        self.inp_note.text.return_value = "move"
        self.spin_amount = value_widget()
        self.btn_add = MagicMock()
        self.btn_select_metals = MagicMock()
        self.close_keyboard = MagicMock()
        self._add_item_to_table = MagicMock()
        self.accept = MagicMock()


class TransferDialogLogicTests(unittest.TestCase):
    def test_add_all_balances_queues_cash_and_available_metal_pieces(self):
        dialog = TransferHarness()
        dialog.manager.treasury.get_all_balances.return_value = [
            {"id": 4, "balances": [{"code": "DZD", "amount": 120}, {"code": "OR", "amount": 9}]}
        ]
        dialog.manager.treasury_metals.get_available_metals.return_value = [
            {"id": 21, "net_weight": 2.5},
            {"id": 22, "net_weight": 1.5},
        ]

        dialog.add_all_balances_to_queue()

        dialog._add_item_to_table.assert_has_calls([
            call(120.0, 1, "DZD"),
            call(4.0, 2, "OR", metal_ids=[21, 22]),
        ])

    def test_add_all_balances_reports_empty_source(self):
        dialog = TransferHarness()
        dialog.manager.treasury.get_all_balances.return_value = [{"id": 4, "balances": []}]

        with patch("ui.widgets.finance.transfer_dialog.QMessageBox.information") as information:
            dialog.add_all_balances_to_queue()

        dialog.close_keyboard.assert_called_once_with()
        information.assert_called_once()
        dialog._add_item_to_table.assert_not_called()

    def test_currency_switch_shows_piece_selection_for_metal(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("OR", 2)

        dialog.on_curr_changed()

        dialog.spin_amount.setVisible.assert_called_once_with(False)
        dialog.btn_add.setVisible.assert_called_once_with(False)
        dialog.btn_select_metals.setVisible.assert_called_once_with(True)

    def test_add_cash_to_queue_resets_amount_after_insert(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("DZD", 1)
        dialog.spin_amount.value.return_value = 90

        dialog.add_to_queue()

        dialog._add_item_to_table.assert_called_once_with(90, 1, "DZD")
        dialog.spin_amount.setValue.assert_called_once_with(0)

    def test_add_cash_rejects_currency_already_in_queue(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("DZD", 1)
        dialog.spin_amount.value.return_value = 90
        dialog.transfers_queue = [{"currency_id": 1}]

        with patch("ui.widgets.finance.transfer_dialog.QMessageBox.warning") as warning:
            dialog.add_to_queue()

        dialog.close_keyboard.assert_called_once_with()
        warning.assert_called_once()
        dialog._add_item_to_table.assert_not_called()

    def test_batch_transfer_forwards_piece_ids_and_accepts_on_success(self):
        dialog = TransferHarness()
        dialog.transfers_queue = [
            {"currency_id": 1, "currency_code": "DZD", "amount": 100, "metal_ids": []},
            {"currency_id": 2, "currency_code": "OR", "amount": 3.2, "metal_ids": [7, 8]},
        ]
        dialog.manager.treasury.process_batch_transfer.return_value = (True, "ok")

        with patch(
            "ui.widgets.finance.transfer_dialog.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            dialog.do_batch_transfer()

        transfers = dialog.manager.treasury.process_batch_transfer.call_args.args[0]
        self.assertEqual(transfers[1]["metal_ids"], [7, 8])
        self.assertEqual(transfers[1]["from_id"], 4)
        self.assertEqual(transfers[1]["to_id"], 9)
        dialog.accept.assert_called_once_with()

    def test_batch_transfer_rejects_identical_source_and_destination(self):
        dialog = TransferHarness()
        dialog.combo_to = combo_widget("Caisse", 4)
        dialog.transfers_queue = [{"currency_id": 1, "currency_code": "DZD", "amount": 50}]

        with patch("ui.widgets.finance.transfer_dialog.QMessageBox.warning") as warning:
            dialog.do_batch_transfer()

        warning.assert_called_once()
        dialog.manager.treasury.process_batch_transfer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
