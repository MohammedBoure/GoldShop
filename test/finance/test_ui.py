from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

try:
    from ui.widgets.finance import treasury_operations_tab, treasury_page
    from ui.widgets.finance.treasury_operations_tab import TreasuryOperationsTab
    from ui.widgets.finance.treasury_page import TreasuryPageView
except ImportError:
    treasury_operations_tab = None
    treasury_page = None
    TreasuryOperationsTab = None
    TreasuryPageView = None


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


if __name__ == "__main__":
    unittest.main()
