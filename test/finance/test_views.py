import math
import json
import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPushButton

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.widgets.finance import cashbox_view as cashbox_module
from ui.widgets.finance import expenses_view as expenses_module
from ui.widgets.finance import metal_pieces_view as metal_pieces_module
from ui.widgets.finance import treasury_dashboard as dashboard_module
from ui.widgets.finance.balance_details_dialog import BalanceDetailsDialog
from ui.widgets.finance.cashbox_view import CashBoxView
from ui.widgets.finance.expense_dialogs import ExpenseDialog
from ui.widgets.finance.expenses_view import ExpensesView
from ui.widgets.finance.metal_pieces_view import MetalPiecesView
from ui.widgets.finance.treasury_dashboard import TreasuryDashboard
from ui.touch_design import TOUCH_BUTTON_HEIGHT


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)

    def keep_widget(self, widget):
        self.addCleanup(widget.close)
        return widget


def finance_manager():
    return SimpleNamespace(
        treasury=MagicMock(),
        treasury_metals=MagicMock(),
        currencies=MagicMock(),
        cash_box=MagicMock(),
        expenses=MagicMock(),
        expense_categories=MagicMock(),
        metal_types=MagicMock(),
    )


class CashBoxViewTests(QtWidgetTestCase):
    def make_view(self):
        manager = finance_manager()
        manager.treasury.get_all_locations.return_value = [
            {"id": 2, "name": "Caisse 01", "type": "REGISTER"},
            {"id": 3, "name": "Coffre", "type": "SAFE"},
        ]
        manager.currencies.get_all_currencies.return_value = [
            {"id": 1, "code": "DZD", "symbol": "DA"},
            {"id": 3, "code": "EUR", "symbol": "EUR"},
        ]
        with patch.object(cashbox_module, "defer_initial_load"):
            view = self.keep_widget(CashBoxView(manager))
        return view, manager

    def test_selected_location_and_currency_show_balance_in_and_out_totals(self):
        view, manager = self.make_view()
        manager.cash_box.get_balance.return_value = 560
        manager.cash_box.get_history.return_value = [
            {
                "id": 1, "transaction_date": "2026-05-25 10:00", "transaction_type": "DEPOSIT",
                "location_id": 2, "currency_id": 1, "currency_code": "DZD",
                "amount": 150, "client_name": "Aya", "description": "cash in",
            },
            {
                "id": 2, "transaction_date": "2026-05-25 11:00", "transaction_type": "EXPENSE",
                "location_id": 2, "currency_id": 1, "currency_code": "DZD",
                "amount": -40, "description": "rent",
            },
            {
                "id": 3, "transaction_date": "2026-05-25 12:00", "transaction_type": "DEPOSIT",
                "location_id": 2, "currency_id": 3, "currency_code": "EUR",
                "amount": 10, "description": "foreign",
            },
        ]

        view.load_combos()
        view.combo_filter_loc.blockSignals(True)
        view.combo_filter_curr.blockSignals(True)
        view.combo_filter_loc.setCurrentIndex(view.combo_filter_loc.findData(2))
        view.combo_filter_curr.setCurrentIndex(view.combo_filter_curr.findData(manager.currencies.get_all_currencies.return_value[0]))
        view.combo_filter_loc.blockSignals(False)
        view.combo_filter_curr.blockSignals(False)
        view.refresh_all_data()

        self.assertEqual(view.card_balance.lbl_value.text(), "560.00 DA")
        self.assertEqual(view.card_in.lbl_value.text(), "150.00 DA")
        self.assertEqual(view.card_out.lbl_value.text(), "40.00 DA")
        self.assertEqual(view.table.rowCount(), 2)
        self.assertEqual(view.table.item(0, 3).text(), "Aya")
        self.assertEqual(view.table.item(1, 2).text(), "Dépense")
        manager.cash_box.get_balance.assert_called_with(location_id=2, currency_id=1)
        self.assertEqual(manager.cash_box.get_history.call_args.kwargs["location_id"], 2)

    def test_all_currency_history_keeps_foreign_currency_rows_visible(self):
        view, manager = self.make_view()
        manager.cash_box.get_history.return_value = [
            {
                "id": 7, "transaction_date": "2026-05-25 09:00", "transaction_type": "WITHDRAWAL",
                "location_id": 3, "currency_id": 3, "currency_code": "EUR",
                "amount": -12.5, "description": "change",
            },
        ]

        view.load_combos()

        self.assertEqual(view.table.rowCount(), 1)
        self.assertEqual(view.table.item(0, 5).text(), "EUR")
        self.assertEqual(view.table.item(0, 6).text(), "-12.500")
        self.assertEqual(view.card_balance.lbl_value.text(), "---")

    def test_manual_cash_out_is_posted_as_negative_withdrawal(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2, "currency_id": 1, "amount": 75,
            "desc": "withdraw", "client_id": 4, "is_metal": False, "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted):
            view.add_manual_transaction("OUT")

        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=1,
            amount=-75,
            transaction_type="WITHDRAWAL",
            description="withdraw",
            client_id=4,
        )
        view.refresh_all_data.assert_called_once_with()

    def test_direct_oc_weight_out_posts_without_physical_piece_consumption(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 7,
            "amount": 2.75,
            "desc": "direct oc",
            "client_id": None,
            "is_metal": True,
            "is_assayed": True,
            "direct_metal_withdrawal": True,
            "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted):
            view.add_manual_transaction("OUT")

        manager.treasury.consume_metal.assert_not_called()
        manager.treasury.withdraw_unassayed_metal.assert_not_called()
        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=7,
            amount=-2.75,
            transaction_type="WITHDRAWAL",
            description="direct oc",
            client_id=None,
        )
        view.refresh_all_data.assert_called_once_with()

    def test_transaction_details_dialog_renders_and_centers_on_show(self):
        dialog = self.keep_widget(cashbox_module.TransactionDetailsDialog("<b>cash note</b>"))

        self.assertIn("cash note", dialog.text_edit.toHtml())
        self.assertGreater(dialog.width(), 0)
        self.assertGreater(dialog.height(), 0)

        dialog.show()
        QApplication.processEvents()
        self.assertTrue(dialog.isVisible())

    def test_row_click_opens_details_dialog_with_transaction_payload(self):
        view, manager = self.make_view()
        manager.cash_box.get_history.return_value = [{
            "id": 42,
            "transaction_date": "2026-05-25 09:00",
            "transaction_type": "TRANSFER_OUT",
            "location_id": 3,
            "currency_id": 1,
            "currency_code": "DZD",
            "amount": -12.5,
            "description": "",
        }]
        view.load_combos()

        with patch.object(cashbox_module, "TransactionDetailsDialog") as dialog_cls:
            view.on_row_clicked(0, 0)

        html = dialog_cls.call_args.args[0]
        self.assertIn("42", html)
        self.assertIn("Transfert", html)
        self.assertIn("Aucune note", html)
        dialog_cls.return_value.exec.assert_called_once_with()

    def test_all_locations_selected_sum_balance_for_specific_currency(self):
        view, manager = self.make_view()
        manager.cash_box.get_balance.side_effect = [100, 150]
        manager.cash_box.get_history.return_value = []
        view.load_combos()
        view.combo_filter_loc.blockSignals(True)
        view.combo_filter_curr.blockSignals(True)
        view.combo_filter_loc.setCurrentIndex(0)
        view.combo_filter_curr.setCurrentIndex(1)
        view.combo_filter_loc.blockSignals(False)
        view.combo_filter_curr.blockSignals(False)

        view.refresh_all_data()

        self.assertEqual(view.card_balance.lbl_value.text(), "250.00 DA")
        self.assertEqual(
            [call.kwargs for call in manager.cash_box.get_balance.call_args_list[-2:]],
            [
                {"location_id": 2, "currency_id": 1},
                {"location_id": 3, "currency_id": 1},
            ],
        )
        self.assertIsNone(manager.cash_box.get_history.call_args.kwargs["location_id"])

    def test_load_combos_tolerates_reference_failures(self):
        manager = finance_manager()
        manager.treasury.get_all_locations.side_effect = RuntimeError("locations offline")
        manager.currencies.get_all_currencies.side_effect = RuntimeError("currencies offline")
        with patch.object(cashbox_module, "defer_initial_load"):
            view = self.keep_widget(CashBoxView(manager))

        with patch("builtins.print") as print_mock:
            view.load_combos()

        self.assertEqual(view.combo_filter_loc.count(), 1)
        self.assertEqual(view.combo_filter_curr.count(), 1)
        print_mock.assert_called()

    def test_fonte_category_lookup_uses_existing_adds_or_returns_none(self):
        view, manager = self.make_view()
        manager.expense_categories.get_all.return_value = [{"id": 8, "name": "Perte fonte"}]
        self.assertEqual(view._get_fonte_category_id(), 8)

        manager.expense_categories.get_all.return_value = []
        manager.expense_categories.add_category.return_value = 12
        self.assertEqual(view._get_fonte_category_id(), 12)

        view.manager.expense_categories = SimpleNamespace(
            get_all=MagicMock(return_value=[{"id": 15, "name": "Autre"}])
        )
        self.assertEqual(view._get_fonte_category_id(), 15)

        view.manager.expense_categories = manager.expense_categories
        manager.expense_categories.get_all.side_effect = RuntimeError("category offline")
        with patch("builtins.print"):
            self.assertIsNone(view._get_fonte_category_id())

    def test_manual_metal_in_registers_physical_piece_and_cash_movement(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        manager.treasury.add_treasury_metal.return_value = 88
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 6.5,
            "desc": "raw gold",
            "client_id": 14,
            "is_metal": True,
            "metal_gross_weight": 7.0,
            "metal_loss_weight": 0.5,
            "metal_purity": 750,
            "is_assayed": True,
            "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted):
            view.add_manual_transaction("IN")

        manager.treasury.add_treasury_metal.assert_called_once_with(
            location_id=2,
            currency_id=4,
            gross_weight=7.0,
            loss_weight=0.5,
            purity=750,
            is_assayed=True,
            description="raw gold",
        )
        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=4,
            amount=6.5,
            transaction_type="DEPOSIT",
            description="raw gold",
            client_id=14,
        )
        view.refresh_all_data.assert_called_once_with()

    def test_manual_metal_in_failure_does_not_post_cash(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        manager.treasury.add_treasury_metal.return_value = None
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 6.5,
            "desc": "raw gold",
            "client_id": None,
            "is_metal": True,
            "is_assayed": False,
            "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted), \
                patch.object(QMessageBox, "warning") as warning:
            view.add_manual_transaction("IN")

        warning.assert_called_once()
        manager.cash_box.add_transaction.assert_not_called()
        view.refresh_all_data.assert_not_called()

    def test_manual_assayed_metal_out_consumes_selected_pieces_then_posts_withdrawal(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 4.25,
            "desc": "send pieces",
            "client_id": 9,
            "is_metal": True,
            "is_assayed": True,
            "selected_metal_ids": [5, 6],
            "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted):
            view.add_manual_transaction("OUT")

        manager.treasury.consume_metal.assert_any_call(5)
        manager.treasury.consume_metal.assert_any_call(6)
        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=4,
            amount=-4.25,
            transaction_type="WITHDRAWAL",
            description="send pieces",
            client_id=9,
        )
        view.refresh_all_data.assert_called_once_with()

    def test_manual_unassayed_metal_out_stops_when_stock_is_insufficient(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        manager.treasury.withdraw_unassayed_metal.return_value = (False, "stock insuffisant")
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 7,
            "amount": 3.0,
            "desc": "raw output",
            "client_id": None,
            "is_metal": True,
            "is_assayed": False,
            "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted), \
                patch.object(QMessageBox, "warning") as warning:
            view.add_manual_transaction("OUT")

        manager.treasury.withdraw_unassayed_metal.assert_called_once_with(
            location_id=2,
            currency_id=7,
            weight_to_withdraw=3.0,
        )
        warning.assert_called_once()
        manager.cash_box.add_transaction.assert_not_called()
        view.refresh_all_data.assert_not_called()

    def test_fonte_in_posts_gross_deposit_and_loss_expense(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        manager.expense_categories.get_all.return_value = [{"id": 19, "name": "Fonte"}]
        manager.expenses.add_expense.return_value = 44
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 8.5,
            "brut": 10.0,
            "perte": 1.5,
            "desc": "atelier",
            "client_id": 6,
            "is_metal": False,
            "is_fonte": True,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted):
            view.add_manual_transaction("IN")

        manager.expenses.add_expense.assert_called_once_with(
            1.5, 19, "Perte de Fonte: Brut 10.000g -> Net 8.500g",
            "OPERATIONAL", "Atelier", 2, 4,
        )
        calls = manager.cash_box.add_transaction.call_args_list
        self.assertEqual(calls[0].kwargs["amount"], 10.0)
        self.assertEqual(calls[0].kwargs["transaction_type"], "DEPOSIT")
        self.assertEqual(calls[1].kwargs["amount"], -1.5)
        self.assertEqual(calls[1].kwargs["related_expense_id"], 44)
        view.refresh_all_data.assert_called_once_with()

    def test_fonte_out_posts_net_withdrawal_and_loss_expense(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        manager.expense_categories.get_all.return_value = [{"id": 19, "name": "Fonte"}]
        manager.expenses.add_expense.return_value = 45
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 3,
            "currency_id": 4,
            "amount": 8.5,
            "brut": 10.0,
            "perte": 1.5,
            "desc": "atelier out",
            "client_id": 7,
            "is_metal": False,
            "is_fonte": True,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted):
            view.add_manual_transaction("OUT")

        calls = manager.cash_box.add_transaction.call_args_list
        self.assertEqual(calls[0].kwargs["amount"], -8.5)
        self.assertEqual(calls[0].kwargs["transaction_type"], "WITHDRAWAL")
        self.assertEqual(calls[1].kwargs["amount"], -1.5)
        self.assertEqual(calls[1].kwargs["related_expense_id"], 45)
        view.refresh_all_data.assert_called_once_with()

    def test_manual_transaction_exception_shows_critical_without_refresh(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        manager.cash_box.add_transaction.side_effect = RuntimeError("db down")
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "location_id": 2,
            "currency_id": 1,
            "amount": 75,
            "desc": "deposit",
            "client_id": None,
            "is_metal": False,
            "is_fonte": False,
        }

        with patch.object(cashbox_module, "TransactionDialog", return_value=accepted), \
                patch.object(QMessageBox, "critical") as critical:
            view.add_manual_transaction("IN")

        critical.assert_called_once()
        view.refresh_all_data.assert_not_called()

    def test_transfer_dialog_refreshes_after_accepted_transfer(self):
        view, manager = self.make_view()
        view.refresh_all_data = MagicMock()
        accepted = MagicMock()
        accepted.exec.return_value = True

        with patch.object(cashbox_module, "TransferDialog", return_value=accepted):
            view.open_transfer_dialog()

        view.refresh_all_data.assert_called_once_with()


class BalanceDetailsDialogTests(QtWidgetTestCase):
    def test_assayed_and_unassayed_metal_totals_and_conversion_are_displayed(self):
        cursor = ScriptedCursor(responses=[[
            {
                "id": 8, "description": "ready", "gross_weight": 2.1, "loss_weight": 0.1,
                "net_weight": 2, "purity": 750, "is_assayed": 1,
            },
            {
                "id": 9, "description": "raw", "gross_weight": 3.2, "loss_weight": 0.2,
                "net_weight": 3, "purity": 0, "is_assayed": 0,
            },
        ]])
        manager = finance_manager()
        manager.db = FakeDB(FakeConnection(cursor))
        manager.metal_types.get_all_metal_types.return_value = [
            {"name": "Or 750", "purity_value": 750, "metal_category": "GOLD"},
        ]

        dialog = self.keep_widget(BalanceDetailsDialog(manager, 2, 4, "OR"))

        self.assertEqual(dialog.table_assayed.rowCount(), 1)
        self.assertEqual(dialog.table_unassayed.rowCount(), 1)
        self.assertEqual(dialog.table_assayed.item(0, 5).text(), "750.0")
        self.assertEqual(dialog.table_unassayed.item(0, 5).text(), "-")
        self.assertEqual(dialog.lbl_real_total.text(), "Poids Réel : 2.000 g")
        self.assertEqual(dialog.lbl_converted_total.text(), "Poids Converti : 2.000 g")
        self.assertEqual(dialog.lbl_total_unassayed.text(), "Total Net à Titrer : 3.000 g")
        self.assertEqual(dialog.lbl_physical_total.text(), "Poids en pieces : 5.000 g")
        self.assertEqual(dialog.lbl_global_raw.text(), "Solde journal : 5.000 g")
        self.assertEqual(dialog.lbl_direct_unregistered.text(), "Poids direct non enregistre en pieces : 0.000 g")

    def test_balance_details_show_direct_weight_not_registered_as_pieces(self):
        cursor = ScriptedCursor(responses=[[{
            "id": 8, "description": "ready", "gross_weight": 2.1, "loss_weight": 0.1,
            "net_weight": 2, "purity": 750, "is_assayed": 1,
        }]])
        manager = finance_manager()
        manager.db = FakeDB(FakeConnection(cursor))
        manager.cash_box.get_balance.return_value = 3.25
        manager.metal_types.get_all_metal_types.return_value = [
            {"name": "Or 750", "purity_value": 750, "metal_category": "GOLD"},
        ]

        dialog = self.keep_widget(BalanceDetailsDialog(manager, 2, 4, "OR"))

        manager.cash_box.get_balance.assert_called_once_with(location_id=2, currency_id=4)
        self.assertEqual(dialog.lbl_physical_total.text(), "Poids en pieces : 2.000 g")
        self.assertEqual(dialog.lbl_global_raw.text(), "Solde journal : 3.250 g")
        self.assertEqual(dialog.lbl_direct_unregistered.text(), "Poids direct non enregistre en pieces : 1.250 g")

    def test_oc_details_use_gold_purities(self):
        cursor = ScriptedCursor(responses=[[]])
        manager = finance_manager()
        manager.db = FakeDB(FakeConnection(cursor))
        manager.metal_types.get_all_metal_types.return_value = [
            {"name": "Or 750", "purity_value": 750, "metal_category": "GOLD"},
            {"name": "Argent 925", "purity_value": 925, "metal_category": "SILVER"},
        ]

        dialog = self.keep_widget(BalanceDetailsDialog(manager, 2, 7, "OC"))

        self.assertEqual(dialog.combo_target_purity.count(), 1)
        self.assertIn("Or 750", dialog.combo_target_purity.itemText(0))


class MetalPiecesViewTests(QtWidgetTestCase):
    def make_view(self):
        manager = finance_manager()
        manager.treasury.get_all_locations.return_value = [
            {"id": 2, "name": "Caisse", "type": "REGISTER"},
            {"id": 3, "name": "Coffre", "type": "SAFE"},
        ]
        manager.currencies.get_all_currencies.return_value = [
            {"id": 4, "code": "OR", "symbol": "g"},
            {"id": 7, "code": "OC", "symbol": "g"},
            {"id": 1, "code": "DZD", "symbol": "DA"},
        ]
        manager.treasury_metals.get_metals.return_value = []
        manager.cash_box.get_balance.return_value = 0
        with patch.object(metal_pieces_module, "defer_initial_load"):
            view = self.keep_widget(MetalPiecesView(manager))
        return view, manager

    def load_basic_refs(self, view):
        view.load_reference_data()
        view.combo_op_loc.setCurrentIndex(view.combo_op_loc.findData(2))
        view.combo_op_currency.setCurrentIndex(0)

    def test_reference_load_filters_to_gram_currencies_and_renders_piece_summary(self):
        view, manager = self.make_view()
        rows = [{
            "id": 8,
            "status": "AVAILABLE",
            "location_id": 2,
            "currency_id": 4,
            "location_name": "Caisse",
            "currency_code": "OR",
            "gross_weight": 3,
            "loss_weight": 0.2,
            "net_weight": 2.8,
            "purity": 750,
            "is_assayed": 1,
            "added_at": "2026-06-03 10:00",
            "description": "piece",
        }]
        manager.treasury_metals.get_metals.return_value = rows
        manager.cash_box.get_balance.return_value = 3.5

        view.load_reference_data()
        view.combo_filter_loc.blockSignals(True)
        view.combo_filter_currency.blockSignals(True)
        view.combo_filter_loc.setCurrentIndex(view.combo_filter_loc.findData(2))
        view.combo_filter_currency.setCurrentIndex(
            view.combo_filter_currency.findData(manager.currencies.get_all_currencies.return_value[0])
        )
        view.combo_filter_loc.blockSignals(False)
        view.combo_filter_currency.blockSignals(False)
        view.refresh_data()

        self.assertEqual(view.combo_op_currency.count(), 2)
        self.assertEqual(view.table.rowCount(), 1)
        self.assertEqual(view.table.item(0, 0).text(), "8")
        self.assertEqual(view.table.item(0, 6).text(), "2.800 g")
        self.assertIn("2.800 g", view.lbl_piece_total.text())
        self.assertIn("3.500 g", view.lbl_ledger_total.text())
        self.assertIn("0.700 g", view.lbl_direct_total.text())

    def test_direct_entry_posts_cash_deposit(self):
        view, manager = self.make_view()
        self.load_basic_refs(view)
        view.refresh_data = MagicMock()
        view.spin_entry_direct.setValue(1.25)
        view.txt_entry_note.setPlainText("manual balance")
        manager.cash_box.add_transaction.return_value = 91

        view.record_entry()

        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=4,
            amount=1.25,
            transaction_type="DEPOSIT",
            description="Entree poids brut direct 1.250g | manual balance",
        )
        view.refresh_data.assert_called_once_with()

    def test_assay_direct_weight_uses_atomic_treasury_method(self):
        view, manager = self.make_view()
        self.load_basic_refs(view)
        view.refresh_data = MagicMock()
        view.combo_op_currency.setCurrentIndex(1)
        view.combo_assay_result_currency.setCurrentIndex(0)
        view.spin_assay_gross.setValue(10)
        view.spin_assay_loss.setValue(0.6)
        view.spin_assay_purity.setValue(750)
        view.txt_assay_note.setPlainText("mixed batch")
        manager.treasury.assay_direct_metal_with_ledger.return_value = (True, "ok", 33)

        self.assertEqual(view.lbl_assay_net.text(), "9.400 g")
        view.record_assay()

        manager.treasury.assay_direct_metal_with_ledger.assert_called_once_with(
            location_id=2,
            source_currency_id=7,
            result_currency_id=4,
            gross_weight=10.0,
            loss_weight=0.6,
            purity=750.0,
            description="mixed batch",
        )
        manager.cash_box.add_transaction.assert_not_called()
        view.refresh_data.assert_called_once_with()

    def test_withdraw_selected_pieces_uses_atomic_treasury_method(self):
        view, manager = self.make_view()
        self.load_basic_refs(view)
        view.refresh_data = MagicMock()
        view._populate_table([{
            "id": 8,
            "status": "AVAILABLE",
            "location_id": 2,
            "currency_id": 4,
            "location_name": "Caisse",
            "currency_code": "OR",
            "gross_weight": 3,
            "loss_weight": 0.2,
            "net_weight": 2.8,
            "purity": 750,
            "is_assayed": 1,
        }])
        view.table.selectRow(0)
        view.txt_out_note.setPlainText("delivery")
        manager.treasury.withdraw_treasury_metals_with_ledger.return_value = (True, "ok")

        view.withdraw_selected_pieces()

        manager.treasury.withdraw_treasury_metals_with_ledger.assert_called_once_with(
            location_id=2,
            currency_id=4,
            metal_ids=[8],
            description="delivery",
        )
        manager.cash_box.add_transaction.assert_not_called()
        view.refresh_data.assert_called_once_with()

    def test_transfer_selected_pieces_uses_batch_transfer_with_piece_ids(self):
        view, manager = self.make_view()
        self.load_basic_refs(view)
        view.refresh_data = MagicMock()
        view.combo_transfer_to.setCurrentIndex(view.combo_transfer_to.findData(3))
        view._populate_table([{
            "id": 8,
            "status": "AVAILABLE",
            "location_id": 2,
            "currency_id": 4,
            "location_name": "Caisse",
            "currency_code": "OR",
            "gross_weight": 3,
            "loss_weight": 0.2,
            "net_weight": 2.8,
            "purity": 750,
            "is_assayed": 1,
        }])
        view.table.selectRow(0)
        view.txt_transfer_note.setPlainText("safe move")
        manager.treasury.process_batch_transfer.return_value = (True, "ok")

        view.transfer_selected_pieces()

        manager.treasury.process_batch_transfer.assert_called_once_with(
            [{
                "from_id": 2,
                "to_id": 3,
                "currency_id": 4,
                "amount": 2.8,
                "currency_code": "OR",
                "movement_kind": "PIECES",
                "metal_ids": [8],
            }],
            1,
            "safe move",
        )
        view.refresh_data.assert_called_once_with()

    def test_direct_output_posts_cash_withdrawal(self):
        view, manager = self.make_view()
        self.load_basic_refs(view)
        view.refresh_data = MagicMock()
        view.spin_out_direct.setValue(2.75)
        view.txt_out_note.setPlainText("manual out")
        manager.cash_box.add_transaction.return_value = 92

        view.withdraw_direct_weight()

        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=4,
            amount=-2.75,
            transaction_type="WITHDRAWAL",
            description="Sortie poids direct 2.750g | manual out",
        )
        view.refresh_data.assert_called_once_with()


class ExpenseValidationHarness:
    accept_dialog = ExpenseDialog.accept_dialog

    def __init__(self, amount, location_id=2, category_id=5):
        self.is_metal = False
        self.edit_data = None
        self.selected_metal_ids = []
        self.spin_amount = MagicMock()
        self.spin_amount.value.return_value = amount
        self.combo_location = MagicMock()
        self.combo_location.currentData.return_value = location_id
        self.combo_category = MagicMock()
        self.combo_category.currentData.return_value = category_id
        self.close_keyboard = MagicMock()
        self.accept = MagicMock()


class ExpenseDialogValidationTests(QtWidgetTestCase):
    def make_manager(self, currencies=None, locations=None, categories=None):
        manager = finance_manager()
        manager.currencies.get_all_currencies.return_value = (
            [{"id": 1, "code": "DZD"}] if currencies is None else currencies
        )
        manager.treasury.get_all_locations.return_value = (
            [{"id": 2, "name": "Caisse", "type": "REGISTER"}] if locations is None else locations
        )
        manager.expense_categories.get_all.return_value = (
            [{"id": 5, "name": "Loyer"}] if categories is None else categories
        )
        manager.treasury_metals.get_available_metals.return_value = []
        return manager

    def test_zero_nonfinite_and_missing_location_are_refused(self):
        invalid_cases = (
            (0, 2),
            (math.nan, 2),
            (25, None),
        )
        for amount, location_id in invalid_cases:
            with self.subTest(amount=amount, location_id=location_id):
                dialog = ExpenseValidationHarness(amount, location_id)
                with patch("ui.widgets.finance.expense_dialogs.QMessageBox.warning") as warning:
                    dialog.accept_dialog()
                warning.assert_called_once()
                dialog.accept.assert_not_called()

    def test_valid_expense_input_is_accepted(self):
        dialog = ExpenseValidationHarness(125, location_id=2, category_id=5)

        dialog.accept_dialog()

        dialog.close_keyboard.assert_called_once_with()
        dialog.accept.assert_called_once_with()

    def test_expense_dialog_has_touch_numpad_and_summary_confirmation(self):
        manager = finance_manager()
        manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]
        manager.treasury.get_all_locations.return_value = [{"id": 2, "name": "Caisse", "type": "REGISTER"}]
        manager.expense_categories.get_all.return_value = [{"id": 5, "name": "Loyer"}]
        dialog = self.keep_widget(ExpenseDialog(manager))

        numpad = dialog.findChild(QPushButton, "btn_finance_expense_numpad")
        self.assertIsNotNone(numpad)
        self.assertGreaterEqual(numpad.minimumHeight(), TOUCH_BUTTON_HEIGHT)

        dialog.spin_amount.setValue(25)
        with patch(
            "ui.widgets.finance.expense_dialogs.confirm_finance_summary",
            return_value=False,
        ) as confirm:
            dialog.accept_dialog()

        confirm.assert_called_once()
        self.assertNotEqual(dialog.result(), QDialog.Accepted)

    def test_expense_dialog_loads_default_purities_from_config_file(self):
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with open("config.json", "w", encoding="utf-8") as handle:
                    json.dump({"default_gold_purity": 916, "default_silver_purity": 800}, handle)

                dialog = self.keep_widget(ExpenseDialog(self.make_manager()))
            finally:
                os.chdir(original_cwd)

        self.assertEqual(dialog.default_gold_purity, 916)
        self.assertEqual(dialog.default_silver_purity, 800)

    def test_keyboard_numpad_and_reject_close_virtual_keyboard(self):
        dialog = self.keep_widget(ExpenseDialog(self.make_manager()))

        keyboard = MagicMock()
        with patch("ui.widgets.finance.expense_dialogs.VirtualKeyboardDialog", return_value=keyboard):
            dialog.show_virtual_keyboard()
        keyboard.show.assert_called_once_with()
        keyboard.raise_.assert_called_once_with()

        keyboard.isVisible.return_value = True
        with patch("ui.widgets.finance.expense_dialogs.VirtualNumpad") as numpad_type:
            pad = MagicMock()
            numpad_type.return_value = pad
            dialog.open_numpad(dialog.spin_amount, "Montant test")

        keyboard.close.assert_called_once_with()
        numpad_type.assert_called_once_with("Montant test", mode="direct", target_widget=dialog.spin_amount, parent=dialog)
        pad.exec.assert_called_once_with()

        keyboard.isVisible.return_value = True
        dialog.reject()
        self.assertGreaterEqual(keyboard.close.call_count, 2)

    def test_real_valid_expense_accepts_after_confirmation_and_returns_payload(self):
        dialog = self.keep_widget(ExpenseDialog(self.make_manager()))
        dialog.spin_amount.setValue(125.5)
        dialog.inp_beneficiary.setText("Sonelgaz")
        dialog.txt_desc.setPlainText("Facture electricite")
        dialog.chk_deduct_cash.setChecked(False)

        with patch("ui.widgets.finance.expense_dialogs.confirm_finance_summary", return_value=True) as confirm:
            dialog.accept_dialog()

        confirm.assert_called_once()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        payload = dialog.get_data()
        self.assertEqual(payload["amount"], 125.5)
        self.assertEqual(payload["currency_id"], 1)
        self.assertEqual(payload["location_id"], 2)
        self.assertEqual(payload["category_id"], 5)
        self.assertEqual(payload["beneficiary"], "Sonelgaz")
        self.assertEqual(payload["desc"], "Facture electricite")
        self.assertFalse(payload["deduct_cash"])
        self.assertFalse(payload["is_metal"])
        self.assertEqual(payload["metal_ids"], [])

    def test_edit_data_populates_fields_and_disables_cash_deduction(self):
        edit_data = {
            "amount": 42.75,
            "expense_type": "ZAKAT",
            "expense_category_id": 7,
            "location_id": 3,
            "currency_id": 4,
            "beneficiary_name": "Beneficiaire",
            "description": "Ancienne depense",
        }
        manager = self.make_manager(
            currencies=[{"id": 1, "code": "DZD"}, {"id": 4, "code": "OR"}],
            locations=[
                {"id": 2, "name": "Caisse", "type": "REGISTER"},
                {"id": 3, "name": "Coffre", "type": "SAFE"},
            ],
            categories=[{"id": 5, "name": "Loyer"}, {"id": 7, "name": "Fonte"}],
        )

        dialog = self.keep_widget(ExpenseDialog(manager, edit_data=edit_data))

        self.assertEqual(dialog.spin_amount.value(), 42.75)
        self.assertEqual(dialog.combo_type.currentText(), "ZAKAT")
        self.assertEqual(dialog.combo_category.currentData(), 7)
        self.assertEqual(dialog.combo_location.currentData(), 3)
        self.assertEqual(dialog.combo_currency.currentData(), 4)
        self.assertEqual(dialog.inp_beneficiary.text(), "Beneficiaire")
        self.assertEqual(dialog.txt_desc.toPlainText(), "Ancienne depense")
        self.assertFalse(dialog.chk_deduct_cash.isChecked())
        self.assertFalse(dialog.chk_deduct_cash.isEnabled())
        self.assertFalse(dialog.btn_select_metals.isEnabled())

    def test_metal_currency_requires_selection_and_calculates_equivalent_weight(self):
        manager = self.make_manager(
            currencies=[{"id": 4, "code": "OR"}],
            locations=[{"id": 2, "name": "Coffre", "type": "SAFE"}],
            categories=[{"id": 5, "name": "Fonte"}],
        )
        manager.treasury_metals.get_available_metals.return_value = [
            {"id": 10, "net_weight": 5, "purity": 750},
            {"id": 11, "net_weight": 3, "purity": 375},
            {"id": 12, "net_weight": 9, "purity": 999},
        ]
        dialog = self.keep_widget(ExpenseDialog(manager))
        dialog.default_gold_purity = 750.0

        self.assertTrue(dialog.is_metal)
        self.assertFalse(dialog.numpad_widget.isVisible())
        self.assertTrue(dialog.spin_amount.isReadOnly())
        with patch("ui.widgets.finance.expense_dialogs.QMessageBox.warning") as warning:
            dialog.accept_dialog()
        warning.assert_called_once()

        selector = MagicMock()
        selector.exec.return_value = True
        selector.selected_ids = [10, 11]
        with patch("ui.widgets.finance.expense_dialogs.MetalSelectionDialog", return_value=selector):
            dialog.open_metal_selection()

        self.assertEqual(dialog.selected_metal_ids, [10, 11])
        self.assertEqual(dialog.selected_metal_weight, 8)
        self.assertAlmostEqual(dialog.selected_equiv_weight, 6.5)
        self.assertAlmostEqual(dialog.spin_amount.value(), 6.5)
        self.assertIn("2 Pi", dialog.btn_select_metals.text())

        with patch("ui.widgets.finance.expense_dialogs.confirm_finance_summary", return_value=True):
            dialog.accept_dialog()
        self.assertEqual(dialog.result(), QDialog.Accepted)

    def test_metal_selection_warns_without_location_and_uses_silver_purity_for_arg(self):
        manager = self.make_manager(
            currencies=[{"id": 6, "code": "ARG"}],
            locations=[],
            categories=[{"id": 5, "name": "Fonte"}],
        )
        dialog = self.keep_widget(ExpenseDialog(manager))

        with patch("ui.widgets.finance.expense_dialogs.QMessageBox.warning") as warning:
            dialog.open_metal_selection()
        warning.assert_called_once()

        dialog.combo_location.addItem("Coffre", 2)
        manager.treasury_metals.get_available_metals.return_value = [
            {"id": 20, "net_weight": 9.25, "purity": 925},
            {"id": 21, "net_weight": 10, "purity": 800},
        ]
        selector = MagicMock()
        selector.exec.return_value = True
        selector.selected_ids = [20]
        with patch("ui.widgets.finance.expense_dialogs.MetalSelectionDialog", return_value=selector):
            dialog.open_metal_selection()

        self.assertEqual(dialog.selected_metal_ids, [20])
        self.assertAlmostEqual(dialog.selected_equiv_weight, 9.25)
        self.assertAlmostEqual(dialog.spin_amount.value(), 9.25)


class ExpensesViewTests(QtWidgetTestCase):
    def make_view(self):
        manager = finance_manager()
        manager.treasury.get_all_locations.return_value = [{"id": 2, "name": "Caisse 01"}]
        manager.currencies.get_all_currencies.return_value = [{"id": 4, "code": "OR"}]
        with patch.object(expenses_module, "defer_initial_load"):
            view = self.keep_widget(ExpensesView(manager))
        return view, manager

    def test_filters_forward_dates_type_location_currency_and_render_equivalent_total(self):
        view, manager = self.make_view()
        view.refresh_data = MagicMock()
        view.load_filters()
        view.filter_location.setCurrentIndex(view.filter_location.findData(2))
        view.filter_currency.setCurrentIndex(view.filter_currency.findData(4))
        view.filter_type.setCurrentText("OPERATIONAL")
        view.filter_month.setCurrentIndex(4)
        view.filter_year.setCurrentText("2026")
        manager.expenses.get_expenses_history.return_value = [{
            "id": 17, "expense_date": "2026-05-11 12:00", "expense_type": "OPERATIONAL",
            "category_name": "Fonte", "beneficiary_name": "Atelier", "amount": 2.5,
            "currency_code": "OR", "exchange_rate_at_time": 15000, "location_name": "Caisse 01",
        }]

        ExpensesView.load_data(view, reset=True)

        manager.expenses.get_expenses_history.assert_called_once_with(
            "2026-05-01", "2026-05-31", "OPERATIONAL", 2, 4,
            limit=30, offset=0,
        )
        self.assertEqual(view.table.rowCount(), 1)
        self.assertEqual(view.table.item(0, 5).text(), "2.500")
        self.assertEqual(view.table.item(0, 7).text(), "37,500.00 DA")
        self.assertEqual(view.lbl_total_value.text(), "37,500.00 DA")

    def test_add_expense_posts_negative_cash_movement_and_refreshes(self):
        view, manager = self.make_view()
        view.refresh_data = MagicMock()
        manager.expenses.add_expense.return_value = 91
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "amount": 125, "category_id": 5, "category_name": "Loyer", "desc": "Mai",
            "type": "OPERATIONAL", "beneficiary": "Owner", "location_id": 2,
            "currency_id": 1, "deduct_cash": True, "is_metal": False,
        }

        with patch.object(expenses_module, "ExpenseDialog", return_value=accepted):
            view.open_add_dialog()

        manager.expenses.add_expense.assert_called_once_with(
            125, 5, "Mai", "OPERATIONAL", "Owner", 2, 1
        )
        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=1,
            amount=-125,
            transaction_type="EXPENSE",
            description="Paiement Dépense: Loyer | Mai",
            related_expense_id=91,
        )
        view.refresh_data.assert_called_once_with()

    def test_failed_add_does_not_post_cash_or_refresh(self):
        view, manager = self.make_view()
        view.refresh_data = MagicMock()
        manager.expenses.add_expense.return_value = None
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "amount": 125, "category_id": 5, "category_name": "Loyer", "desc": "Mai",
            "type": "OPERATIONAL", "beneficiary": "", "location_id": 2,
            "currency_id": 1, "deduct_cash": True, "is_metal": False,
        }

        with patch.object(expenses_module, "ExpenseDialog", return_value=accepted):
            view.open_add_dialog()

        manager.cash_box.add_transaction.assert_not_called()
        view.refresh_data.assert_not_called()

    def test_edit_and_confirmed_delete_refresh_only_after_success(self):
        view, manager = self.make_view()
        view.refresh_data = MagicMock()
        manager.expenses.update_expense.return_value = True
        manager.expenses.delete_expense.return_value = True
        accepted = MagicMock()
        accepted.exec.return_value = True
        accepted.get_data.return_value = {
            "amount": 40, "category_id": 3, "desc": "new", "type": "ZAKAT",
            "beneficiary": "Aya", "location_id": 2, "currency_id": 1,
        }
        original = {"id": 12}

        with patch.object(expenses_module, "ExpenseDialog", return_value=accepted):
            view.open_edit_dialog(original)
        with patch.object(expenses_module.QMessageBox, "question", return_value=QMessageBox.Yes):
            view.delete_expense(12)

        manager.expenses.update_expense.assert_called_once_with(12, 40, 3, "new", "ZAKAT", "Aya", 2, 1)
        manager.expenses.delete_expense.assert_called_once_with(12)
        self.assertEqual(view.refresh_data.call_count, 2)


class TreasuryDashboardTests(QtWidgetTestCase):
    def make_dashboard(self):
        manager = finance_manager()
        with patch.object(dashboard_module, "defer_initial_load"):
            dashboard = self.keep_widget(TreasuryDashboard(manager))
        return dashboard, manager

    def test_balances_are_grouped_by_safe_and_register_and_values_are_rendered(self):
        dashboard, manager = self.make_dashboard()
        manager.treasury.get_all_balances.return_value = [
            {
                "id": 1, "name": "Coffre", "type": "SAFE",
                "balances": [
                    {"code": "DZD", "symbol": "DA", "amount": 1000},
                    {"code": "OR", "symbol": "g", "amount": 2, "currency_id": 4},
                    {"code": "OC", "symbol": "g", "amount": 1.25, "currency_id": 7},
                    {"code": "EUR", "symbol": "EUR", "amount": 5, "currency_id": 3},
                ],
            },
            {
                "id": 2, "name": "Caisse", "type": "REGISTER",
                "balances": [{"code": "DZD", "symbol": "DA", "amount": -25}],
            },
        ]

        dashboard.load_data()

        texts = [label.text() for label in dashboard.findChildren(QLabel)]
        self.assertIn("Coffres Forts & Réserves", texts)
        self.assertIn("Points de Vente (Caisses)", texts)
        self.assertIn("Coffre", texts)
        self.assertIn("Caisse", texts)
        self.assertIn("1,000.00", texts)
        self.assertIn("-25.00", texts)
        detail_buttons = [
            button for button in dashboard.findChildren(QPushButton)
            if button.objectName() == "btn_gram_balance_details"
        ]
        self.assertEqual(len(detail_buttons), 2)
        for button in detail_buttons:
            self.assertEqual(button.toolTip(), "Voir le stock physique et les lots titrés")
            self.assertEqual(button.text(), "")
            self.assertGreaterEqual(button.minimumWidth(), 42)
            self.assertEqual(button.maximumHeight(), 42)
            self.assertGreaterEqual(button.iconSize().height(), 18)
            self.assertIn("background-color: transparent", button.styleSheet())

    def test_empty_or_failed_dashboard_data_does_not_raise(self):
        dashboard, manager = self.make_dashboard()
        manager.treasury.get_all_balances.return_value = []
        dashboard.load_data()
        self.assertGreaterEqual(dashboard.main_content_layout.count(), 1)

        manager.treasury.get_all_balances.side_effect = RuntimeError("offline")
        with self.assertLogs(level="ERROR"):
            dashboard.load_data()


if __name__ == "__main__":
    unittest.main()
