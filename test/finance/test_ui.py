import os
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, call, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from ui.widgets.finance import treasury_operations_tab, treasury_page
    from ui.widgets.finance.treasury_operations_tab import TreasuryOperationsTab
    from ui.widgets.finance.treasury_page import TreasuryPageView
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
except ImportError:
    treasury_operations_tab = None
    treasury_page = None
    TreasuryOperationsTab = None
    TreasuryPageView = None
    QIcon = None
    QApplication = None


class AcceptedWithdrawalDialog:
    def __init__(self, *args, **kwargs):
        pass

    def exec(self):
        return True

    def get_data(self):
        return {
            "location_id": 2,
            "currency_id": 4,
            "client_id": None,
            "desc": "Gold withdrawal",
            "amount": 3.5,
            "is_metal": True,
            "is_assayed": True,
            "is_fonte": False,
            "selected_metal_ids": [21, 22],
        }


@unittest.skipIf(TreasuryOperationsTab is None, "PySide6 finance UI dependencies are not installed.")
class TreasuryWithdrawalRoutingTests(unittest.TestCase):
    @staticmethod
    def _view_harness(view_cls):
        manager = SimpleNamespace(
            treasury=Mock(),
            treasury_metals=Mock(),
            cash_box=Mock(),
        )
        manager.treasury_metals.consume_metal.return_value = (True, "ok")
        view = SimpleNamespace(manager=manager)
        view._consume_assayed_metals = lambda ids: view_cls._consume_assayed_metals(view, ids)
        view.load_recent_history = Mock()
        view.load_data = Mock()
        return view

    def test_quick_operations_withdrawal_consumes_physical_metals_manager(self):
        view = self._view_harness(TreasuryOperationsTab)

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", AcceptedWithdrawalDialog),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            TreasuryOperationsTab.execute_transaction(view, "OUT")

        view.manager.treasury_metals.consume_metal.assert_has_calls([call(21), call(22)])
        view.manager.treasury.consume_metal.assert_not_called()
        view.manager.cash_box.add_transaction.assert_called_once()

    def test_treasury_page_withdrawal_consumes_physical_metals_manager(self):
        view = self._view_harness(TreasuryPageView)

        with patch.object(treasury_page, "TransactionDialog", AcceptedWithdrawalDialog):
            TreasuryPageView.open_direct_op(view, "OUT")

        view.manager.treasury_metals.consume_metal.assert_has_calls([call(21), call(22)])
        view.manager.treasury.consume_metal.assert_not_called()
        view.manager.cash_box.add_transaction.assert_called_once()

    def test_failed_piece_consumption_does_not_record_withdrawal(self):
        view = self._view_harness(TreasuryOperationsTab)
        view.manager.treasury_metals.consume_metal.return_value = (False, "not available")

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", AcceptedWithdrawalDialog),
            patch.object(treasury_operations_tab.QMessageBox, "warning") as warning,
        ):
            TreasuryOperationsTab.execute_transaction(view, "OUT")

        warning.assert_called_once_with(view, "Erreur", "not available")
        view.manager.cash_box.add_transaction.assert_not_called()


@unittest.skipIf(TreasuryOperationsTab is None, "PySide6 finance UI dependencies are not installed.")
class TreasuryOperationsTabWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch.object(treasury_operations_tab.qta, "icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)

    def make_manager(self):
        manager = SimpleNamespace(
            treasury=MagicMock(),
            treasury_metals=MagicMock(),
            cash_box=MagicMock(),
            expense_categories=MagicMock(),
            expenses=MagicMock(),
        )
        manager.treasury.get_all_locations.return_value = [
            {"id": 2, "name": "Caisse", "type": "REGISTER"},
            {"id": 5, "name": "Coffre", "type": "SAFE"},
        ]
        manager.cash_box.get_history.return_value = []
        manager.expense_categories.get_all.return_value = []
        manager.treasury_metals.consume_metal.return_value = (True, "ok")
        return manager

    def make_view(self):
        manager = self.make_manager()
        with patch.object(treasury_operations_tab, "defer_initial_load") as defer_load:
            view = TreasuryOperationsTab(manager)
        self.addCleanup(view.close)
        return view, manager, defer_load

    def accepted_dialog(self, payload):
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = payload
        return dialog

    def test_real_widget_initializes_and_defers_refresh(self):
        view, _manager, defer_load = self.make_view()

        self.assertEqual(view.table.columnCount(), 8)
        self.assertEqual(view.table.horizontalHeaderItem(2).text(), "Client")
        defer_load.assert_called_once_with(view, view.refresh_data)

    def test_refresh_data_loads_recent_history_table_and_limits_to_50_rows(self):
        view, manager, _defer = self.make_view()
        rows = []
        for index in range(55):
            if index == 0:
                transaction_type = "TRANSFER_OUT"
            elif index == 2:
                transaction_type = "TRANSFER"
            elif index % 2:
                transaction_type = "DEPOSIT"
            else:
                transaction_type = "WITHDRAWAL"
            rows.append({
                "id": index + 1,
                "transaction_type": transaction_type,
                "client_name": "Aya" if index == 0 else None,
                "location_id": 999 if index == 0 else 2,
                "currency_code": "DZD",
                "amount": -25.5 if index == 0 else 10,
                "description": "move" if index == 0 else "",
                "transaction_date": "2026-06-08 12:34:56",
            })
        manager.cash_box.get_history.return_value = rows

        view.refresh_data()

        self.assertEqual(view.table.rowCount(), 50)
        self.assertIn("Transfert Envoy", view.table.item(0, 1).text())
        self.assertEqual(view.table.item(0, 2).text(), "Aya")
        self.assertEqual(view.table.item(0, 3).text(), "Loc 999")
        self.assertEqual(view.table.item(0, 5).text(), "25.500")
        self.assertEqual(view.table.item(0, 7).text(), "2026-06-08 12:34")

    def test_load_recent_history_reports_backend_errors_without_raising(self):
        view, manager, _defer = self.make_view()
        manager.cash_box.get_history.side_effect = RuntimeError("offline")

        with patch("builtins.print") as print_mock:
            view.load_recent_history()

        print_mock.assert_called_once()

    def test_fonte_category_lookup_uses_existing_adds_fallback_or_none(self):
        view, manager, _defer = self.make_view()
        manager.expense_categories.get_all.return_value = [{"id": 8, "name": "Perte Fonte"}]
        self.assertEqual(view._get_fonte_category_id(), 8)

        manager.expense_categories.get_all.return_value = []
        manager.expense_categories.add_category.return_value = 12
        self.assertEqual(view._get_fonte_category_id(), 12)

        view.manager.expense_categories = SimpleNamespace(
            get_all=MagicMock(return_value=[{"id": 14, "name": "Autre"}])
        )
        self.assertEqual(view._get_fonte_category_id(), 14)

        view.manager.expense_categories = manager.expense_categories
        manager.expense_categories.get_all.side_effect = RuntimeError("category offline")
        self.assertIsNone(view._get_fonte_category_id())

    def test_open_transfer_dialog_refreshes_only_when_accepted(self):
        view, _manager, _defer = self.make_view()
        view.load_recent_history = MagicMock()
        accepted = MagicMock()
        accepted.exec.return_value = True
        rejected = MagicMock()
        rejected.exec.return_value = False

        with patch.object(treasury_operations_tab, "TransferDialog", return_value=accepted):
            view.open_transfer_dialog()
        view.load_recent_history.assert_called_once_with()

        view.load_recent_history.reset_mock()
        with patch.object(treasury_operations_tab, "TransferDialog", return_value=rejected):
            view.open_transfer_dialog()
        view.load_recent_history.assert_not_called()

    def test_execute_transaction_does_nothing_when_dialog_is_cancelled(self):
        view, manager, _defer = self.make_view()
        cancelled = MagicMock()
        cancelled.exec.return_value = False

        with patch.object(treasury_operations_tab, "TransactionDialog", return_value=cancelled):
            view.execute_transaction("IN")

        manager.cash_box.add_transaction.assert_not_called()
        manager.treasury.add_treasury_metal.assert_not_called()

    def test_execute_transaction_records_standard_cash_in_and_out(self):
        view, manager, _defer = self.make_view()
        view.load_recent_history = MagicMock()
        payload = {
            "location_id": 2,
            "currency_id": 1,
            "amount": 100,
            "desc": "cash",
            "client_id": 7,
            "is_metal": False,
            "is_fonte": False,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information") as information,
        ):
            view.execute_transaction("IN")

        manager.cash_box.add_transaction.assert_called_once_with(
            location_id=2,
            currency_id=1,
            amount=100,
            transaction_type="DEPOSIT",
            description="cash",
            client_id=7,
        )
        view.load_recent_history.assert_called_once_with()
        information.assert_called_once()

        manager.cash_box.add_transaction.reset_mock()
        view.load_recent_history.reset_mock()
        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            view.execute_transaction("OUT")

        self.assertEqual(manager.cash_box.add_transaction.call_args.kwargs["amount"], -100)
        self.assertEqual(manager.cash_box.add_transaction.call_args.kwargs["transaction_type"], "WITHDRAWAL")

    def test_execute_transaction_metal_in_registers_piece_then_cash(self):
        view, manager, _defer = self.make_view()
        view.load_recent_history = MagicMock()
        manager.treasury.add_treasury_metal.return_value = 31
        payload = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 6.5,
            "desc": "new metal",
            "client_id": 3,
            "is_metal": True,
            "is_assayed": True,
            "is_fonte": False,
            "metal_gross_weight": 7.0,
            "metal_loss_weight": 0.5,
            "metal_purity": 750,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            view.execute_transaction("IN")

        manager.treasury.add_treasury_metal.assert_called_once_with(
            location_id=2,
            currency_id=4,
            gross_weight=7.0,
            loss_weight=0.5,
            purity=750,
            is_assayed=True,
            description="new metal",
        )
        manager.cash_box.add_transaction.assert_called_once()
        self.assertEqual(manager.cash_box.add_transaction.call_args.kwargs["amount"], 6.5)

    def test_execute_transaction_metal_in_failure_does_not_post_cash(self):
        view, manager, _defer = self.make_view()
        manager.treasury.add_treasury_metal.return_value = None
        payload = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 6.5,
            "desc": "new metal",
            "client_id": None,
            "is_metal": True,
            "is_assayed": False,
            "is_fonte": False,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "warning") as warning,
        ):
            view.execute_transaction("IN")

        warning.assert_called_once()
        manager.cash_box.add_transaction.assert_not_called()

    def test_execute_transaction_direct_and_unassayed_metal_out(self):
        view, manager, _defer = self.make_view()
        view.load_recent_history = MagicMock()
        direct_payload = {
            "location_id": 2,
            "currency_id": 7,
            "amount": 2.5,
            "desc": "direct",
            "client_id": None,
            "is_metal": True,
            "is_assayed": True,
            "direct_metal_withdrawal": True,
            "is_fonte": False,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(direct_payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            view.execute_transaction("OUT")

        manager.treasury.withdraw_unassayed_metal.assert_not_called()
        manager.treasury_metals.consume_metal.assert_not_called()
        self.assertEqual(manager.cash_box.add_transaction.call_args.kwargs["amount"], -2.5)

        manager.cash_box.add_transaction.reset_mock()
        manager.treasury.withdraw_unassayed_metal.return_value = (True, "ok")
        raw_payload = {
            **direct_payload,
            "direct_metal_withdrawal": False,
            "is_assayed": False,
            "amount": 3.0,
            "desc": "raw",
        }
        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(raw_payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            view.execute_transaction("OUT")

        manager.treasury.withdraw_unassayed_metal.assert_called_once_with(
            location_id=2,
            currency_id=7,
            weight_to_withdraw=3.0,
        )
        self.assertEqual(manager.cash_box.add_transaction.call_args.kwargs["amount"], -3.0)

    def test_execute_transaction_unassayed_metal_out_failure_stops(self):
        view, manager, _defer = self.make_view()
        manager.treasury.withdraw_unassayed_metal.return_value = (False, "insufficient")
        payload = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 3.0,
            "desc": "raw",
            "client_id": None,
            "is_metal": True,
            "is_assayed": False,
            "is_fonte": False,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "warning") as warning,
        ):
            view.execute_transaction("OUT")

        warning.assert_called_once()
        manager.cash_box.add_transaction.assert_not_called()

    def test_execute_transaction_fonte_in_and_out_posts_loss_expense(self):
        view, manager, _defer = self.make_view()
        view.load_recent_history = MagicMock()
        manager.expense_categories.get_all.return_value = [{"id": 19, "name": "Fonte"}]
        manager.expenses.add_expense.return_value = 55
        payload = {
            "location_id": 2,
            "currency_id": 4,
            "amount": 8.5,
            "brut": 10.0,
            "perte": 1.5,
            "desc": "fonte",
            "client_id": 6,
            "is_metal": False,
            "is_fonte": True,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            view.execute_transaction("IN")

        manager.expenses.add_expense.assert_called_once_with(
            1.5,
            19,
            "Perte de Fonte au feu: Brut 10.000g -> Net 8.500g",
            "OPERATIONAL",
            "Atelier",
            2,
            4,
        )
        calls = manager.cash_box.add_transaction.call_args_list
        self.assertEqual(calls[0].kwargs["amount"], 10.0)
        self.assertEqual(calls[0].kwargs["transaction_type"], "DEPOSIT")
        self.assertEqual(calls[1].kwargs["amount"], -1.5)
        self.assertEqual(calls[1].kwargs["related_expense_id"], 55)

        manager.cash_box.add_transaction.reset_mock()
        manager.expenses.add_expense.reset_mock()
        manager.expenses.add_expense.return_value = 56
        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "information"),
        ):
            view.execute_transaction("OUT")

        calls = manager.cash_box.add_transaction.call_args_list
        self.assertEqual(calls[0].kwargs["amount"], -8.5)
        self.assertEqual(calls[0].kwargs["transaction_type"], "WITHDRAWAL")
        self.assertEqual(calls[1].kwargs["amount"], -1.5)
        self.assertEqual(calls[1].kwargs["related_expense_id"], 56)

    def test_execute_transaction_catches_cashbox_errors(self):
        view, manager, _defer = self.make_view()
        manager.cash_box.add_transaction.side_effect = RuntimeError("db down")
        payload = {
            "location_id": 2,
            "currency_id": 1,
            "amount": 100,
            "desc": "cash",
            "client_id": None,
            "is_metal": False,
            "is_fonte": False,
        }

        with (
            patch.object(treasury_operations_tab, "TransactionDialog", return_value=self.accepted_dialog(payload)),
            patch.object(treasury_operations_tab.QMessageBox, "critical") as critical,
        ):
            view.execute_transaction("IN")

        critical.assert_called_once()


if __name__ == "__main__":
    unittest.main()
