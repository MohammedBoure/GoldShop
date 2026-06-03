import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.finance.transaction_dialog import TransactionDialog
from ui.widgets.finance.transfer_dialog import MetalSelectionDialog, TransferDialog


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
    _is_direct_weight_withdrawal = TransactionDialog._is_direct_weight_withdrawal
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

    def test_oc_weight_withdrawal_returns_direct_amount_without_piece_ids(self):
        dialog = TransactionHarness()
        dialog.t_type = "OUT"
        dialog.combo_currency = combo_widget("OC", 7)
        dialog.chk_assayed.isChecked.return_value = True
        dialog.spin_amount.value.return_value = 4.2
        dialog.txt_desc.toPlainText.return_value = "oc sortie"

        data = dialog.get_data()

        self.assertEqual(data["amount"], 4.2)
        self.assertTrue(data["direct_metal_withdrawal"])
        self.assertNotIn("selected_metal_ids", data)
        self.assertEqual(data["desc"], "oc sortie")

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

    def test_oc_weight_withdrawal_accepts_positive_amount_without_selected_piece(self):
        dialog = TransactionHarness()
        dialog.t_type = "OUT"
        dialog.combo_currency = combo_widget("OC", 7)
        dialog.chk_assayed.isChecked.return_value = True
        dialog.spin_amount.value.return_value = 1.5

        dialog.validate_and_accept()

        dialog.accept.assert_called_once_with()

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

    def test_oc_out_context_keeps_weight_input_instead_of_piece_selector(self):
        dialog = TransactionHarness()
        dialog.t_type = "OUT"
        dialog.combo_currency = combo_widget("OC", 7)
        dialog.chk_assayed.isChecked.return_value = True
        dialog.calculate_net_weight = MagicMock()

        dialog.on_context_change()

        dialog.chk_assayed.setVisible.assert_called_once_with(False)
        dialog.lbl_amount.setVisible.assert_called_once_with(True)
        dialog.amount_container.setVisible.assert_called_once_with(True)
        dialog.spin_amount.setSuffix.assert_called_once_with(" g")
        dialog.btn_select_metals.setVisible.assert_called_once_with(False)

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


class MetalSelectionHarness:
    toggle_row_selection = MetalSelectionDialog.toggle_row_selection
    load_data = MetalSelectionDialog.load_data
    accept_selection = MetalSelectionDialog.accept_selection

    def __init__(self):
        self.manager = SimpleNamespace(treasury_metals=MagicMock())
        self.loc_id = 4
        self.curr_id = 2
        self.table = MagicMock()
        self.selected_ids = []
        self.total_weight = 0.0
        self.accept = MagicMock()


class MetalSelectionLogicTests(unittest.TestCase):
    def test_load_data_maps_available_piece_rows(self):
        dialog = MetalSelectionHarness()
        dialog.manager.treasury_metals.get_available_metals.return_value = [{
            "id": 7, "added_at": "2026-05-25 10:00", "gross_weight": 3,
            "loss_weight": 0.1, "net_weight": 2.9, "purity": 750,
            "is_assayed": True, "description": "piece",
        }]

        dialog.load_data()

        dialog.manager.treasury_metals.get_available_metals.assert_called_once_with(4, 2)
        dialog.table.setRowCount.assert_called_once_with(1)
        self.assertEqual(dialog.table.setItem.call_count, 8)

    def test_touching_non_checkbox_column_toggles_selection(self):
        dialog = MetalSelectionHarness()
        item = MagicMock()
        item.checkState.return_value = Qt.Unchecked
        dialog.table.item.return_value = item

        dialog.toggle_row_selection(0, 3)

        item.setCheckState.assert_called_once()

    def test_accept_selection_collects_checked_piece_weights(self):
        dialog = MetalSelectionHarness()
        dialog.table.rowCount.return_value = 2
        selected = MagicMock()
        selected.checkState.return_value = Qt.Checked
        selected.data.side_effect = lambda role: 7 if role == Qt.UserRole else 2.9
        ignored = MagicMock()
        ignored.checkState.return_value = Qt.Unchecked
        dialog.table.item.side_effect = [selected, ignored]

        dialog.accept_selection()

        self.assertEqual(dialog.selected_ids, [7])
        self.assertEqual(dialog.total_weight, 2.9)
        dialog.accept.assert_called_once_with()

    def test_accept_selection_requires_at_least_one_piece(self):
        dialog = MetalSelectionHarness()
        dialog.table.rowCount.return_value = 1
        item = MagicMock()
        item.checkState.return_value = Qt.Unchecked
        dialog.table.item.return_value = item

        with patch("ui.widgets.finance.transfer_dialog.QMessageBox.warning") as warning:
            dialog.accept_selection()

        warning.assert_called_once()
        dialog.accept.assert_not_called()


class TransferHarness:
    load_data = TransferDialog.load_data
    on_curr_changed = TransferDialog.on_curr_changed
    _currency_code = TransferDialog._currency_code
    _is_metal_currency = TransferDialog._is_metal_currency
    _queued_metal_ids = TransferDialog._queued_metal_ids
    open_metal_selection = TransferDialog.open_metal_selection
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
        self.btn_amount_numpad = MagicMock()
        self.btn_select_metals = MagicMock()
        self.close_keyboard = MagicMock()
        self._add_item_to_table = MagicMock()
        self.accept = MagicMock()


class TransferDialogLogicTests(unittest.TestCase):
    def test_load_data_selects_first_cash_and_safe_locations(self):
        dialog = TransferHarness()
        dialog.combo_from = MagicMock()
        dialog.combo_to = MagicMock()
        dialog.combo_curr = MagicMock()
        dialog.on_curr_changed = MagicMock()
        dialog.manager.treasury.get_all_locations.return_value = [
            {"id": 4, "type": "CASH", "name": "Desk"},
            {"id": 9, "type": "SAFE", "name": "Safe"},
        ]
        dialog.manager.currencies = MagicMock()
        dialog.manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]

        dialog.load_data()

        dialog.combo_from.setCurrentIndex.assert_called_once_with(0)
        dialog.combo_to.setCurrentIndex.assert_called_once_with(1)
        dialog.combo_curr.addItem.assert_called_once_with("DZD", 1)
        dialog.on_curr_changed.assert_called_once_with()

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

    def test_add_all_balances_queues_direct_metal_when_no_pieces_exist(self):
        dialog = TransferHarness()
        dialog.combo_curr = CurrencyCombo([("OC", 7)])
        dialog.manager.treasury.get_all_balances.return_value = [
            {"id": 4, "balances": [{"code": "OC", "amount": 3.4}]}
        ]
        dialog.manager.treasury_metals.get_available_metals.return_value = []

        dialog.add_all_balances_to_queue()

        dialog._add_item_to_table.assert_called_once_with(3.4, 7, "OC")

    def test_add_all_balances_reports_empty_source(self):
        dialog = TransferHarness()
        dialog.manager.treasury.get_all_balances.return_value = [{"id": 4, "balances": []}]

        with patch("ui.widgets.finance.transfer_dialog.QMessageBox.information") as information:
            dialog.add_all_balances_to_queue()

        dialog.close_keyboard.assert_called_once_with()
        information.assert_called_once()
        dialog._add_item_to_table.assert_not_called()

    def test_currency_switch_allows_direct_weight_and_piece_selection_for_metal(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("OR", 2)

        dialog.on_curr_changed()

        dialog.spin_amount.setDecimals.assert_called_once_with(3)
        dialog.spin_amount.setSuffix.assert_called_once_with(" g")
        dialog.spin_amount.setVisible.assert_called_once_with(True)
        dialog.btn_add.setVisible.assert_called_once_with(True)
        dialog.btn_select_metals.setVisible.assert_called_once_with(True)

    def test_add_cash_to_queue_resets_amount_after_insert(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("DZD", 1)
        dialog.spin_amount.value.return_value = 90

        dialog.add_to_queue()

        dialog._add_item_to_table.assert_called_once_with(90, 1, "DZD")
        dialog.spin_amount.setValue.assert_called_once_with(0)

    def test_add_metal_direct_weight_to_queue_without_piece_ids(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("OC", 7)
        dialog.spin_amount.value.return_value = 2.75

        dialog.add_to_queue()

        dialog._add_item_to_table.assert_called_once_with(2.75, 7, "OC")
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

    def test_metal_selector_adds_chosen_piece_ids_to_queue(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("OR", 2)
        selector = MagicMock()
        selector.exec.return_value = True
        selector.selected_ids = [11, 12]
        selector.total_weight = 4.5

        with patch(
            "ui.widgets.finance.transfer_dialog.MetalSelectionDialog",
            return_value=selector,
        ):
            dialog.open_metal_selection()

        dialog._add_item_to_table.assert_called_once_with(4.5, 2, "OR", metal_ids=[11, 12])

    def test_metal_selector_allows_same_currency_when_pieces_are_new(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("OR", 2)
        dialog.transfers_queue = [{"currency_id": 2, "amount": 1.0, "metal_ids": []}]
        selector = MagicMock()
        selector.exec.return_value = True
        selector.selected_ids = [11, 12]
        selector.total_weight = 4.5

        with patch(
            "ui.widgets.finance.transfer_dialog.MetalSelectionDialog",
            return_value=selector,
        ):
            dialog.open_metal_selection()

        dialog._add_item_to_table.assert_called_once_with(4.5, 2, "OR", metal_ids=[11, 12])

    def test_metal_selector_rejects_already_queued_piece_ids(self):
        dialog = TransferHarness()
        dialog.combo_curr = combo_widget("OR", 2)
        dialog.transfers_queue = [{"currency_id": 2, "amount": 4.5, "metal_ids": [11]}]
        selector = MagicMock()
        selector.exec.return_value = True
        selector.selected_ids = [11, 12]
        selector.total_weight = 4.5

        with (
            patch("ui.widgets.finance.transfer_dialog.MetalSelectionDialog", return_value=selector),
            patch("ui.widgets.finance.transfer_dialog.QMessageBox.warning") as warning,
        ):
            dialog.open_metal_selection()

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
        ) as question:
            dialog.do_batch_transfer()

        transfers = dialog.manager.treasury.process_batch_transfer.call_args.args[0]
        self.assertEqual(transfers[1]["metal_ids"], [7, 8])
        self.assertEqual(transfers[1]["from_id"], 4)
        self.assertEqual(transfers[1]["to_id"], 9)
        self.assertIn("Verifier le transfert", question.call_args.args[2])
        dialog.accept.assert_called_once_with()

    def test_batch_transfer_can_be_cancelled_from_summary_confirmation(self):
        dialog = TransferHarness()
        dialog.transfers_queue = [
            {"currency_id": 1, "currency_code": "DZD", "amount": 100, "metal_ids": []},
        ]

        with patch(
            "ui.widgets.finance.transfer_dialog.QMessageBox.question",
            return_value=QMessageBox.No,
        ):
            dialog.do_batch_transfer()

        dialog.manager.treasury.process_batch_transfer.assert_not_called()
        dialog.accept.assert_not_called()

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
