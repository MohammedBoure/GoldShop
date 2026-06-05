import datetime
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTreeWidget,
    QWidget,
)

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.dialogs.audit_dialog import AuditDialog
from ui.dialogs.client_selection import ClientSelectionDialog
from ui.dialogs.close_session import CloseSessionDialog
from ui.dialogs.customer_detail_dialog._actions import ActionHandler
from ui.dialogs.customer_detail_dialog._data_loader import DataLoader
from ui.dialogs.customer_detail_dialog.dialogs import (
    DepositSelectionDialog,
    PrintChoiceDialog,
    TransactionDialog,
)
from ui.widgets.partners.client_credit_dialog import (
    ClientCreditEditorDialog,
    ClientCreditManagementDialog,
)
from ui.widgets.partners.clients_tab import ClientsTab
from ui.touch_design import TOUCH_BUTTON_HEIGHT, TOUCH_TABLE_ROW_HEIGHT


def text_widget(value=""):
    widget = MagicMock()
    widget.text.return_value = value
    return widget


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)


class ClientSelectionWorkflowTests(QtWidgetTestCase):
    def test_initial_page_loads_client_and_select_action_preserves_identifier(self):
        customers = MagicMock()
        customers.get_clients_paginated.return_value = [
            {"id": 7, "name": "Aya", "phone": "0550"}
        ]
        dialog = ClientSelectionDialog(SimpleNamespace(customers=customers))
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 0).text(), "Aya")
        self.assertFalse(dialog.has_more_data)
        dialog.accept = MagicMock()

        dialog.select_client(7)

        self.assertEqual(dialog.selected_client_id, 7)
        dialog.accept.assert_called_once_with()

    def test_search_reset_passes_trimmed_text_and_resets_page_offset(self):
        customers = MagicMock()
        customers.get_clients_paginated.return_value = []
        dialog = ClientSelectionDialog(SimpleNamespace(customers=customers))
        self.addCleanup(dialog.close)
        customers.get_clients_paginated.reset_mock()
        dialog.current_offset = 100
        dialog.has_more_data = False
        dialog.inp_search.setText("  Nad  ")

        dialog.load_clients(reset=True)

        customers.get_clients_paginated.assert_called_once_with(
            search_text="Nad", limit=50, offset=0
        )
        self.assertEqual(dialog.current_offset, 0)

    def test_new_client_requires_name_and_accepts_created_identifier(self):
        customers = MagicMock()
        dialog = SimpleNamespace(
            inp_new_name=text_widget(" "),
            inp_new_phone=text_widget("0550"),
            inp_new_address=text_widget("Algiers"),
            manager=SimpleNamespace(customers=customers),
            accept=MagicMock(),
        )

        with patch("ui.dialogs.client_selection.QMessageBox.warning") as warning:
            ClientSelectionDialog.save_new_client(dialog)
        warning.assert_called_once()
        customers.add_customer.assert_not_called()

        dialog.inp_new_name.text.return_value = " Aya "
        customers.add_customer.return_value = 18
        ClientSelectionDialog.save_new_client(dialog)

        customers.add_customer.assert_called_once_with(
            name="Aya", phone="0550", address="Algiers"
        )
        self.assertEqual(dialog.selected_client_id, 18)
        dialog.accept.assert_called_once_with()

    def test_scroll_at_end_requests_next_page_only_when_idle(self):
        bar = SimpleNamespace(maximum=lambda: 100)
        dialog = SimpleNamespace(
            table=SimpleNamespace(verticalScrollBar=lambda: bar),
            has_more_data=True,
            is_loading=False,
            load_clients=MagicMock(),
        )

        ClientSelectionDialog.on_table_scroll(dialog, 100)
        dialog.is_loading = True
        ClientSelectionDialog.on_table_scroll(dialog, 100)

        dialog.load_clients.assert_called_once_with(reset=False)


class CustomerDataLoaderTests(QtWidgetTestCase):
    def _dialog(self, payments, sales=None):
        manager = SimpleNamespace(client_payments=payments)
        if sales is not None:
            manager.sales = sales
        return SimpleNamespace(
            manager=manager,
            selected_customer_id=6,
            current_available_versements=[],
            tbl_active=QTableWidget(0, 6),
            tbl_ongoing=QTableWidget(0, 6),
            lbl_balance=QLabel(),
            btn_print_a4=QPushButton(),
            btn_print_ticket=QPushButton(),
            _print_free_versement=MagicMock(),
            _delete_payment=MagicMock(),
            _actions=SimpleNamespace(cancel_sale_acompte=MagicMock()),
        )

    def _history_dialog(self, payments, sales=None):
        dialog = self._dialog(payments, sales=sales)
        dialog.tree_history = QTreeWidget()
        dialog.tree_history.setColumnCount(5)
        dialog.combo_filter_history = QComboBox()
        dialog.combo_filter_history.addItem("Toutes", "ALL")
        dialog._print_single = MagicMock()
        return dialog

    def test_active_versement_displays_operation_number_and_remaining_gold_weight(self):
        payments = MagicMock()
        payments.get_available_deposits.return_value = [{
            "id": 11,
            "operation_number": "VRS-000011",
            "payment_date": datetime.datetime(2026, 5, 24, 13, 0),
            "amount": 1000,
            "used_amount": 250,
            "remaining_amount": 750,
            "metal_rate_at_payment": 250,
        }]
        dialog = self._dialog(payments)

        DataLoader(dialog).load_active_versements()

        self.assertIn("VRS-000011", dialog.tbl_active.item(0, 0).text())
        self.assertEqual(dialog.tbl_active.item(0, 4).text(), "3.000 g")
        self.assertIn("750.00 DA", dialog.lbl_balance.text())
        self.assertIn("3.000 g", dialog.lbl_balance.text())
        self.assertTrue(dialog.btn_print_a4.isEnabled())
        buttons = dialog.tbl_active.cellWidget(0, 5).findChildren(QPushButton)
        pdf_button = next(button for button in buttons if "A4/A5" in button.text())
        delete_button = next(button for button in buttons if "A4/A5" not in button.text())

        pdf_button.click()
        dialog._print_free_versement.assert_called_once_with(payments.get_available_deposits.return_value[0])
        delete_button.click()
        dialog._delete_payment.assert_called_once_with(payments.get_available_deposits.return_value[0])

    def test_active_versement_accepts_new_free_versement_shape(self):
        payments = MagicMock()
        payments.get_available_deposits.return_value = [{
            "id": 22,
            "display_number": "V-000022",
            "opened_at": datetime.datetime(2026, 6, 3, 11, 30),
            "total_amount": 1000,
            "used_amount": 250,
            "available_amount": 750,
            "total_weight": 2,
            "document_type": "VERSEMENT_LIBRE",
        }]
        dialog = self._dialog(payments)

        DataLoader(dialog).load_active_versements()

        self.assertIn("V-000022", dialog.tbl_active.item(0, 0).text())
        self.assertEqual(dialog.tbl_active.item(0, 1).text(), "1,000.00 DA")
        self.assertEqual(dialog.tbl_active.item(0, 3).text(), "750.00 DA")
        self.assertEqual(dialog.tbl_active.item(0, 4).text(), "1.500 g")

    def test_active_versement_merges_top_level_free_balance(self):
        payments = MagicMock()
        payments.get_available_deposits.return_value = []
        payments.get_available_free_versements.return_value = [{
            "id": 30,
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "display_number": "V-000030",
            "opened_at": datetime.datetime(2026, 6, 3, 11, 30),
            "total_amount": 1000,
            "paid_amount": 1000,
            "used_amount": 250,
            "remaining_amount": 0,
            "available_amount": 750,
            "total_weight": 2,
        }]
        dialog = self._dialog(payments)

        DataLoader(dialog).load_active_versements()

        self.assertIn("V-000030", dialog.tbl_active.item(0, 0).text())
        self.assertEqual(dialog.tbl_active.item(0, 3).text(), "750.00 DA")
        self.assertEqual(dialog.tbl_active.item(0, 4).text(), "1.500 g")
        buttons = dialog.tbl_active.cellWidget(0, 5).findChildren(QPushButton)
        self.assertTrue(any("A4/A5" in button.text() for button in buttons))

    def test_no_available_versement_disables_global_print_buttons(self):
        payments = MagicMock()
        payments.get_available_deposits.return_value = []
        dialog = self._dialog(payments)

        DataLoader(dialog).load_active_versements()

        self.assertFalse(dialog.btn_print_a4.isEnabled())
        self.assertFalse(dialog.btn_print_ticket.isEnabled())
        self.assertIn("Aucun solde", dialog.lbl_balance.text())

    def test_aggregate_wallet_balance_has_no_direct_delete_button(self):
        payments = MagicMock()
        payments.get_available_deposits.return_value = [{
            "id": -999999,
            "payment_date": datetime.datetime(2026, 5, 24, 13, 0),
            "amount": 100,
            "used_amount": 0,
            "remaining_amount": 100,
        }]
        dialog = self._dialog(payments)

        DataLoader(dialog).load_active_versements()

        self.assertEqual(dialog.tbl_active.cellWidget(0, 5).findChildren(QPushButton), [])
        dialog._delete_payment.assert_not_called()

    def test_ongoing_product_acompte_shows_sale_and_distinct_versement_numbers(self):
        payments = MagicMock()
        payments.get_ongoing_product_acomptes.return_value = [{
            "sale_id": 321,
            "inventory_id": 5,
            "product_name": "Chain",
            "barcode": "C-1",
            "payment_date": datetime.datetime(2026, 5, 24, 10, 0),
            "operation_number": "VRS-000003",
            "amount": 500,
            "purchased_weight": 1.25,
        }]
        dialog = self._dialog(payments)

        DataLoader(dialog).load_ongoing_acomptes()

        self.assertEqual(dialog.tbl_ongoing.item(0, 2).text(), "#00321\nVRS-000003")
        self.assertIn("Chain", dialog.tbl_ongoing.item(0, 1).text())
        self.assertEqual(dialog.tbl_ongoing.item(0, 4).text(), "1.250 g")
        dialog.tbl_ongoing.cellWidget(0, 5).findChild(QPushButton).click()
        dialog._actions.cancel_sale_acompte.assert_called_once_with(321)

    def test_ongoing_product_acompte_includes_top_level_product_versement(self):
        payments = MagicMock()
        payments.get_ongoing_product_acomptes.return_value = []
        sales = MagicMock()
        sales.get_client_versements.return_value = [{
            "id": 41,
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_PRODUIT",
            "document_number": "V-000041",
            "opened_at": datetime.datetime(2026, 6, 2, 9, 15),
            "notes": "Bague reservee",
            "status": "OPEN",
            "total_amount": 1000,
            "paid_amount": 250,
            "remaining_amount": 750,
            "total_weight": 5,
            "paid_weight": 1,
            "remaining_weight": 4,
        }]
        dialog = self._dialog(payments, sales=sales)

        DataLoader(dialog).load_ongoing_acomptes()

        self.assertEqual(dialog.tbl_ongoing.rowCount(), 1)
        self.assertIn("Bague reservee", dialog.tbl_ongoing.item(0, 1).text())
        self.assertEqual(dialog.tbl_ongoing.item(0, 2).text(), "Sans facture\nV-000041")
        self.assertEqual(dialog.tbl_ongoing.item(0, 3).text(), "250.00 / 1,000.00 DA")
        self.assertEqual(dialog.tbl_ongoing.item(0, 4).text(), "1.000 / 5.000 g")
        dialog.tbl_ongoing.cellWidget(0, 5).findChild(QPushButton).click()
        dialog._delete_payment.assert_called_once()

    def test_history_grouping_keeps_product_sales_separate_from_free_payments(self):
        rows = [
            {"sale_id": 3, "inventory_id": 7, "product_name": "Ring", "barcode": "R", "amount": 10},
            {"sale_id": 3, "inventory_id": 7, "product_name": "Ring", "barcode": "R", "amount": 20},
            {"sale_id": None, "amount": 25},
        ]

        grouped, free, credit = DataLoader._group_payments(rows)

        self.assertEqual(grouped["3_7"]["total_amount"], 30.0)
        self.assertEqual(len(grouped["3_7"]["payments"]), 2)
        self.assertEqual(free, [{"sale_id": None, "amount": 25}])
        self.assertEqual(credit, [])

    def test_history_filter_selects_matching_product_without_free_balance_rows(self):
        rows = [
            {"sale_id": 3, "inventory_id": 7, "amount": 10},
            {"sale_id": 3, "inventory_id": 8, "amount": 20},
            {"sale_id": None, "amount": 25},
        ]

        filtered = DataLoader._filter_payments(rows, "3_7")

        self.assertEqual(filtered, [rows[0]])

    def test_history_grouping_keeps_credit_client_separate_from_product_payments(self):
        rows = [
            {
                "sale_id": 3,
                "document_type": "CREDIT_CLIENT",
                "payment_type": "LEGACY_CLIENT_CREDIT",
                "amount": 150,
            },
            {
                "sale_id": 3,
                "document_type": "VERSEMENT_PRODUIT",
                "payment_type": "ACOMPTE_PRODUIT",
                "amount": 20,
            },
            {
                "sale_id": None,
                "document_type": "VERSEMENT_LIBRE",
                "payment_type": "VERSEMENT_LIBRE",
                "amount": 25,
            },
        ]

        grouped, free, credit = DataLoader._group_payments(rows)

        self.assertEqual(len(grouped["3"]["payments"]), 1)
        self.assertEqual(free, [rows[2]])
        self.assertEqual(credit, [rows[0]])

    def test_history_displays_top_level_free_and_product_versements(self):
        payments = MagicMock()
        payments.get_payments_by_client.return_value = []
        sales = MagicMock()
        sales.get_client_versements.return_value = [
            {
                "id": 50,
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_LIBRE",
                "document_number": "V-000050",
                "opened_at": datetime.datetime(2026, 6, 1, 8, 30),
                "total_amount": 600,
                "paid_amount": 600,
                "used_amount": 100,
                "available_amount": 500,
                "notes": "Solde libre",
            },
            {
                "id": 51,
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_PRODUIT",
                "document_number": "V-000051",
                "opened_at": datetime.datetime(2026, 6, 2, 9, 15),
                "total_amount": 1000,
                "paid_amount": 250,
                "remaining_amount": 750,
                "remaining_weight": 4,
                "notes": "Bague reservee",
                "status": "OPEN",
            },
        ]
        dialog = self._history_dialog(payments, sales=sales)

        DataLoader(dialog).load_history()

        top_texts = [
            dialog.tree_history.topLevelItem(i).text(0)
            for i in range(dialog.tree_history.topLevelItemCount())
        ]
        self.assertTrue(any("V-000050" in text for text in top_texts))
        self.assertTrue(any("V-000051" in text for text in top_texts))
        self.assertIn("250.00 / 1,000.00 DA", [
            dialog.tree_history.topLevelItem(i).text(2)
            for i in range(dialog.tree_history.topLevelItemCount())
        ])


class CustomerActionWorkflowTests(unittest.TestCase):
    def _dialog(self):
        return SimpleNamespace(
            selected_customer_id=6,
            can_correct_sales=False,
            manager=SimpleNamespace(
                client_payments=MagicMock(),
                customers=MagicMock(),
                cash_box=MagicMock(),
                treasury=MagicMock(),
            ),
            _load_all_data=MagicMock(),
        )

    def test_weighted_free_deposit_records_payment_and_cashbox_link(self):
        dialog = self._dialog()
        dialog.manager.client_payments.add_free_deposit.return_value = 41
        data = {
            "amount": 1500,
            "notes": "Advance",
            "track_weight": True,
            "metal_rate_at_payment": 500,
            "metal_purity_at_payment": 750,
            "purchased_weight": 3,
            "apply_caisse": True,
            "location_id": 2,
            "currency_id": 1,
        }

        success = ActionHandler(dialog)._handle_deposit(data)

        self.assertTrue(success)
        payment_args = dialog.manager.client_payments.add_free_deposit.call_args.kwargs
        self.assertIn("Poids acquis: 3.000 g", payment_args["notes"])
        cash_args = payment_args["cash_transaction"]
        self.assertEqual(cash_args["location_id"], 2)
        self.assertEqual(cash_args["currency_id"], 1)
        self.assertEqual(cash_args["transaction_type"], "PAYMENT")
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_invalid_weighted_deposit_is_rejected_before_payment_write(self):
        dialog = self._dialog()
        data = {
            "amount": 100,
            "notes": "",
            "track_weight": True,
            "metal_rate_at_payment": 0,
            "metal_purity_at_payment": 750,
            "purchased_weight": 0,
        }

        with patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning:
            success = ActionHandler(dialog)._handle_deposit(data)

        self.assertFalse(success)
        warning.assert_called_once()
        dialog.manager.client_payments.add_free_deposit.assert_not_called()

    def test_failed_atomic_free_deposit_is_reported_without_separate_cash_write(self):
        dialog = self._dialog()
        dialog.manager.client_payments.add_free_deposit.return_value = None
        data = {
            "amount": 1500,
            "notes": "Advance",
            "track_weight": False,
            "metal_rate_at_payment": 0,
            "metal_purity_at_payment": 0,
            "purchased_weight": 0,
            "apply_caisse": True,
            "location_id": 2,
            "currency_id": 1,
        }

        with patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning:
            success = ActionHandler(dialog)._handle_deposit(data)

        self.assertFalse(success)
        warning.assert_called_once()
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_foreign_deposit_posts_customer_wallet_and_optional_cash_movement(self):
        dialog = self._dialog()
        dialog.manager.customers.add_amanat_transaction.return_value = 91
        data = {
            "amount": 12,
            "currency_id": 4,
            "notes": "EUR deposit",
            "apply_caisse": True,
            "location_id": 3,
        }

        success = ActionHandler(dialog)._handle_foreign_transaction("DEPOSIT", data)

        self.assertTrue(success)
        dialog.manager.customers.add_amanat_transaction.assert_called_once_with(
            6,
            "DEPOSIT",
            12,
            4,
            "EUR deposit",
            cash_transaction={"location_id": 3, "description": "Amanat | EUR deposit"},
        )
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_failed_foreign_wallet_and_cash_transaction_warns_without_separate_cash_write(self):
        dialog = self._dialog()
        dialog.manager.customers.add_amanat_transaction.return_value = None
        data = {
            "amount": 12,
            "currency_id": 4,
            "notes": "Gold return",
            "apply_caisse": True,
            "location_id": 3,
        }

        with patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning:
            success = ActionHandler(dialog)._handle_foreign_transaction("WITHDRAWAL", data)

        self.assertFalse(success)
        warning.assert_called_once()
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_withdrawal_consumes_payment_and_wallet_rows_then_records_cash_out(self):
        dialog = self._dialog()
        dialog.manager.client_payments.withdraw_deposits.return_value = 51
        data = {
            "amount": 70,
            "notes": "Return",
            "selected_deposits": [
                {"id": 9, "remaining_amount": 30},
                {"id": -999999, "remaining_amount": 40},
            ],
            "apply_caisse": True,
            "location_id": 2,
            "currency_id": 1,
        }

        success = ActionHandler(dialog)._handle_withdrawal(data)

        self.assertTrue(success)
        kwargs = dialog.manager.client_payments.withdraw_deposits.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 6)
        self.assertEqual(kwargs["selected_deposits"], data["selected_deposits"])
        self.assertEqual(kwargs["cash_transaction"]["location_id"], 2)
        self.assertEqual(kwargs["cash_transaction"]["description"], "Restitution Versement | Return")
        dialog.manager.client_payments.consume_payment.assert_not_called()
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_failed_atomic_withdrawal_warns_without_separate_writes(self):
        dialog = self._dialog()
        dialog.manager.client_payments.withdraw_deposits.return_value = None
        data = {
            "amount": 30,
            "notes": "Return",
            "selected_deposits": [{"id": 9, "remaining_amount": 30}],
            "apply_caisse": True,
            "location_id": 2,
            "currency_id": 1,
        }

        with patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning:
            success = ActionHandler(dialog)._handle_withdrawal(data)

        self.assertFalse(success)
        warning.assert_called_once()
        dialog.manager.client_payments.consume_payment.assert_not_called()
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_deleting_payment_delegates_atomic_cash_reversal_and_refreshes_display(self):
        dialog = self._dialog()
        dialog.manager.client_payments.delete_payment.return_value = True

        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.information"),
        ):
            ActionHandler(dialog).delete_payment({"id": 12, "amount": 75})

        dialog.manager.client_payments.delete_payment.assert_called_once_with(12)
        dialog.manager.cash_box.add_transaction.assert_not_called()
        dialog._load_all_data.assert_called_once_with()

    def test_refused_payment_deletion_does_not_change_data_or_refresh(self):
        dialog = self._dialog()

        with patch(
            "ui.dialogs.customer_detail_dialog._actions.QMessageBox.question",
            return_value=QMessageBox.No,
        ):
            ActionHandler(dialog).delete_payment({"id": 12, "amount": 75})

        dialog.manager.client_payments.delete_payment.assert_not_called()
        dialog.manager.customers.cancel_versement.assert_not_called()
        dialog._load_all_data.assert_not_called()

    def test_failed_standard_payment_deletion_warns_without_refresh(self):
        dialog = self._dialog()
        dialog.manager.client_payments.delete_payment.return_value = False

        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning,
            patch("ui.dialogs.customer_detail_dialog._actions.LegacyPaymentRefundDialog") as regularization,
        ):
            ActionHandler(dialog).delete_payment({"id": 12, "amount": 75})

        warning.assert_called_once()
        regularization.assert_not_called()
        dialog._load_all_data.assert_not_called()
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_admin_can_regularize_unlinked_legacy_sale_payment_from_dialog(self):
        dialog = self._dialog()
        dialog.can_correct_sales = True
        dialog.manager.treasury.get_all_locations.return_value = [{"id": 4, "name": "Caisse"}]
        dialog.manager.client_payments.delete_payment.side_effect = [False, True]
        regularization = MagicMock()
        regularization.exec.return_value = True
        regularization.get_data.return_value = {
            "location_id": 4,
            "reason": "Recu papier verifie",
        }

        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.information"),
            patch("ui.dialogs.customer_detail_dialog._actions.LegacyPaymentRefundDialog", return_value=regularization),
        ):
            ActionHandler(dialog).delete_payment({"id": 12, "sale_id": 7, "amount": 75})

        self.assertEqual(dialog.manager.client_payments.delete_payment.call_count, 2)
        dialog.manager.client_payments.delete_payment.assert_any_call(12)
        dialog.manager.client_payments.delete_payment.assert_any_call(
            12,
            manual_refund={"location_id": 4, "reason": "Recu papier verifie"},
        )
        dialog._load_all_data.assert_called_once_with()

    def test_deleting_wallet_versement_uses_wallet_cancellation_without_refund_posting(self):
        dialog = self._dialog()
        dialog.manager.customers.cancel_versement.return_value = True

        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.information"),
        ):
            ActionHandler(dialog).delete_payment({"id": -17, "amount": 40})

        dialog.manager.customers.cancel_versement.assert_called_once_with(17)
        dialog.manager.cash_box.add_transaction.assert_not_called()

    def test_failed_wallet_versement_deletion_warns_without_refresh(self):
        dialog = self._dialog()
        dialog.manager.customers.cancel_versement.return_value = False

        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning,
        ):
            ActionHandler(dialog).delete_payment({"id": -17, "amount": 40})

        warning.assert_called_once()
        dialog._load_all_data.assert_not_called()

    def test_cancelling_product_acompte_returns_it_to_free_balance_and_refreshes(self):
        dialog = self._dialog()
        dialog.manager.sales = MagicMock()
        dialog.manager.sales.delete_sale.return_value = True

        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.information"),
        ):
            ActionHandler(dialog).cancel_sale_acompte(321)

        dialog.manager.sales.delete_sale.assert_called_once_with(321)
        dialog._load_all_data.assert_called_once_with()

    def test_failed_or_refused_acompte_cancellation_does_not_refresh(self):
        dialog = self._dialog()
        dialog.manager.sales = MagicMock()

        with patch(
            "ui.dialogs.customer_detail_dialog._actions.QMessageBox.question",
            return_value=QMessageBox.No,
        ):
            ActionHandler(dialog).cancel_sale_acompte(321)
        dialog.manager.sales.delete_sale.assert_not_called()

        dialog.manager.sales.delete_sale.return_value = False
        with (
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.dialogs.customer_detail_dialog._actions.QMessageBox.warning") as warning,
        ):
            ActionHandler(dialog).cancel_sale_acompte(321)

        dialog.manager.sales.delete_sale.assert_called_once_with(321)
        warning.assert_called_once()
        dialog._load_all_data.assert_not_called()


class CustomerMiniDialogsTests(QtWidgetTestCase):
    def test_client_credit_editor_handles_empty_database_with_manual_client_name(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[]))
        )
        dialog = ClientCreditEditorDialog(manager)
        self.addCleanup(dialog.close)

        dialog.inp_client_name.setText("Client manuel")
        dialog.inp_object.setText("Bague")
        dialog.spin_amount.setValue(1000)
        dialog.spin_paid.setValue(250)

        payload = dialog.get_payload()

        self.assertIsNone(payload["client_id"])
        self.assertEqual(payload["client_name"], "Client manuel")
        self.assertEqual(payload["object_description"], "Bague")
        self.assertEqual(payload["remaining_amount_da"], 750)
        self.assertEqual(payload["remaining_weight_g"], 0)
        self.assertEqual(dialog._validate_payload(payload), "")
        self.assertGreaterEqual(dialog.inp_client_name.minimumHeight(), TOUCH_BUTTON_HEIGHT - 2)

    def test_client_credit_editor_uses_existing_client_selection(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[
                {"id": 5, "name": "Aya"}
            ]))
        )
        dialog = ClientCreditEditorDialog(manager, selected_client={"id": 5, "name": "Aya"})
        self.addCleanup(dialog.close)

        dialog.spin_weight.setValue(2.5)
        payload = dialog.get_payload()

        self.assertEqual(payload["client_id"], 5)
        self.assertEqual(payload["client_name"], "Aya")
        self.assertEqual(payload["weight_g"], 2.5)
        self.assertEqual(payload["remaining_weight_g"], 2.5)
        self.assertEqual(dialog._validate_payload(payload), "")

    def test_client_credit_editor_can_link_credit_to_inventory_item(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[
                {"id": 5, "name": "Aya"}
            ])),
            inventory=SimpleNamespace(get_inventory_items=MagicMock(return_value=[{
                "id": 44,
                "barcode": "BC44",
                "name": "Bague stock",
                "item_type": "WEIGHT",
                "remaining_weight": 1.75,
                "remaining_quantity": 1,
                "selling_price": 1250,
            }]))
        )
        dialog = ClientCreditEditorDialog(manager, selected_client={"id": 5, "name": "Aya"})
        self.addCleanup(dialog.close)

        dialog.combo_inventory.setCurrentIndex(1)
        payload = dialog.get_payload()

        self.assertEqual(payload["inventory_id"], 44)
        self.assertEqual(payload["object_description"], "Bague stock")
        self.assertEqual(payload["weight_g"], 1.75)
        self.assertEqual(payload["amount_da"], 1250)
        self.assertAlmostEqual(payload["price_per_gram_da"], 714.29, places=2)
        self.assertEqual(payload["remaining_weight_g"], 1.75)
        self.assertIn("BC44", payload["inventory_label"])
        self.assertEqual(dialog._validate_payload(payload), "")

    def test_client_credit_editor_rejects_invalid_values(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[]))
        )
        dialog = ClientCreditEditorDialog(manager)
        self.addCleanup(dialog.close)

        payload = dialog.get_payload()
        self.assertIn("client", dialog._validate_payload(payload).lower())

        dialog.inp_client_name.setText("Client manuel")
        payload = dialog.get_payload()
        self.assertIn("montant", dialog._validate_payload(payload).lower())

        dialog.spin_amount.setValue(100)
        dialog.spin_paid.setValue(150)
        payload = dialog.get_payload()
        self.assertIn("vers", dialog._validate_payload(payload).lower())

    def test_client_credit_dialogs_are_touch_keyboard_ready(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[])),
            client_credits=SimpleNamespace(list_credits=MagicMock(return_value=[])),
        )
        editor = ClientCreditEditorDialog(manager)
        management = ClientCreditManagementDialog(
            manager,
            selected_client={"id": 5, "name": "Aya"},
        )
        self.addCleanup(editor.close)
        self.addCleanup(management.close)

        for dialog in (editor, management):
            self.assertEqual(dialog.btn_keyboard.toolTip(), "Clavier")
            self.assertEqual(dialog.btn_keyboard.focusPolicy(), Qt.NoFocus)
            self.assertGreaterEqual(dialog.btn_keyboard.minimumHeight(), TOUCH_BUTTON_HEIGHT)
            dialog._fit_to_screen_top()
            screen = QApplication.primaryScreen()
            if screen is not None:
                self.assertEqual(dialog.y(), screen.availableGeometry().y())

        editor.show()
        management.show()
        self.app.processEvents()

        from ui.tools.virtual_keyboard import KeyboardFocusTracker

        focused = QApplication.focusWidget()
        if focused is not None:
            focused.clearFocus()
        editor._last_keyboard_target = editor.combo_inventory.lineEdit()
        editor.eventFilter(editor.inp_client_name, QEvent(QEvent.FocusIn))
        self.assertIs(editor._keyboard_target(), editor.inp_client_name)

        editor.eventFilter(editor.combo_client.lineEdit(), QEvent(QEvent.FocusIn))
        self.assertIs(editor._keyboard_target(), editor.combo_client.lineEdit())

        KeyboardFocusTracker.last_input_widget = editor.inp_object
        editor._last_keyboard_target = None
        self.assertIs(editor._keyboard_target(), editor.inp_object)

        editor.eventFilter(editor.combo_inventory.lineEdit(), QEvent(QEvent.FocusIn))
        self.assertIs(editor._keyboard_target(), editor.combo_inventory.lineEdit())

        editor.eventFilter(editor.spin_amount.lineEdit(), QEvent(QEvent.FocusIn))
        self.assertIs(editor._keyboard_target(), editor.spin_amount.lineEdit())

        editor.eventFilter(editor.txt_observation.viewport(), QEvent(QEvent.FocusIn))
        self.assertIs(editor._keyboard_target(), editor.txt_observation)

        management.eventFilter(management.txt_description.viewport(), QEvent(QEvent.FocusIn))
        self.assertIs(management._keyboard_target(), management.txt_description)

        editor.eventFilter(editor.txt_observation.viewport(), QEvent(QEvent.FocusIn))
        keyboard = MagicMock()
        keyboard.isVisible.return_value = True
        with patch("ui.tools.virtual_keyboard.VirtualKeyboardDialog", return_value=keyboard) as keyboard_type:
            editor.show_virtual_keyboard()
            self.assertIs(KeyboardFocusTracker.last_input_widget, editor.txt_observation)
            editor.reject()

        keyboard_type.assert_called_once_with(editor)
        keyboard.show.assert_called_once_with()
        keyboard.close.assert_called_once_with()

    def test_clients_tab_exposes_touch_search_form_and_keyboard_buttons(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[]))
        )
        with patch("ui.widgets.partners.clients_tab.defer_initial_load"):
            tab = ClientsTab(manager)
        self.addCleanup(tab.close)

        self.assertIn("VRS", tab.inp_search.placeholderText())
        self.assertGreaterEqual(tab.inp_search.minimumHeight(), TOUCH_BUTTON_HEIGHT - 2)
        self.assertGreaterEqual(tab.table.verticalHeader().defaultSectionSize(), TOUCH_TABLE_ROW_HEIGHT)
        self.assertGreaterEqual(tab.btn_search_keyboard.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(tab.btn_form_keyboard.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(tab.btn_credit_manage.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertEqual(tab.btn_credit_manage.property("permission_key"), "client_credit_create")
        self.assertEqual(tab.btn_credit_new.property("permission_key"), "client_credit_create")
        self.assertEqual(tab.btn_credit_edit.property("permission_key"), "client_credit_update")
        self.assertEqual(tab.btn_credit_publish.property("permission_key"), "client_credit_publish")
        self.assertIn("Gestion", tab.btn_credit_manage.text())
        self.assertEqual(tab.tabs.tabText(1), "Crédit client")
        self.assertEqual(tab.tbl_client_credit.columnCount(), 11)

    def test_clients_tab_credit_management_opens_credit_tab(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[])),
            client_credits=SimpleNamespace(list_staged_credit_rows=MagicMock(return_value=[])),
        )
        with patch("ui.widgets.partners.clients_tab.defer_initial_load"):
            tab = ClientsTab(manager)
        self.addCleanup(tab.close)

        tab.open_credit_client_management()

        self.assertIs(tab.tabs.currentWidget(), tab.credit_page)
        manager.client_credits.list_staged_credit_rows.assert_called()

    def test_clients_tab_credit_table_loads_rows_and_publish_requires_ready_state(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[])),
            client_credits=SimpleNamespace(
                list_staged_credit_rows=MagicMock(return_value=[{
                    "id": 7,
                    "client_id": 3,
                    "client_name": "Aya",
                    "credit_date": "2026-05-29",
                    "object_description": "Bague",
                    "weight_g": 2,
                    "amount_da": 1000,
                    "paid_amount_da": 100,
                    "remaining_amount_da": 900,
                    "remaining_weight_g": 1.8,
                    "validation_status": "NEEDS_REVIEW",
                    "published_sale_id": None,
                    "observation": "note",
                }]),
                publish_staged_credit_row=MagicMock(),
            ),
        )
        with patch("ui.widgets.partners.clients_tab.defer_initial_load"):
            tab = ClientsTab(manager)
        self.addCleanup(tab.close)

        tab.load_credit_client_data()
        tab.tbl_client_credit.selectRow(0)
        with patch("ui.widgets.partners.clients_tab.QMessageBox.warning") as warning:
            tab.publish_selected_credit()

        self.assertEqual(tab.tbl_client_credit.item(0, 0).text(), "Aya")
        self.assertEqual(tab.tbl_client_credit.item(0, 7).text(), "1.800")
        self.assertIn("Brouillon", tab.tbl_client_credit.item(0, 8).text())
        manager.client_credits.publish_staged_credit_row.assert_not_called()
        warning.assert_called_once()

    def test_deposit_selection_returns_checked_rows_and_total(self):
        first = {"id": 1, "payment_date": "2026-05-01", "remaining_amount": 25}
        second = {"id": 2, "payment_date": "2026-05-02", "remaining_amount": 40}
        dialog = DepositSelectionDialog([first, second], [second])
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.get_selected(), [second])
        self.assertIn("40.00 DA", dialog.lbl_total.text())
        self.assertGreaterEqual(dialog.table.verticalHeader().defaultSectionSize(), TOUCH_TABLE_ROW_HEIGHT)

    def test_deposit_selection_accepts_new_free_versement_shape(self):
        deposit = {
            "id": 3,
            "display_number": "V-000003",
            "opened_at": datetime.datetime(2026, 6, 3, 12, 15),
            "total_amount": 100,
            "used_amount": 25,
            "available_amount": 75,
        }
        dialog = DepositSelectionDialog([deposit], [deposit])
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.get_selected(), [deposit])
        self.assertIn("75.00 DA", dialog.lbl_total.text())
        self.assertIn("V-000003", dialog.table.item(0, 1).text())

    def test_print_choice_exposes_facture_and_versement_options_separately(self):
        paid_dialog = PrintChoiceDialog(True)
        self.addCleanup(paid_dialog.close)
        paid_dialog.chk_remise.setChecked(False)

        paid_dialog._choose(False, False)

        self.assertFalse(paid_dialog.is_acompte)
        self.assertFalse(paid_dialog.show_history)
        self.assertFalse(paid_dialog.show_discount)

        versement_dialog = PrintChoiceDialog(False)
        self.addCleanup(versement_dialog.close)
        versement_dialog._choose(True, True)
        self.assertTrue(versement_dialog.is_acompte)
        self.assertFalse(versement_dialog.show_discount)

    def test_transaction_dialog_has_touch_numpads_keyboard_and_summary_confirmation(self):
        locations = [{"id": 3, "name": "Caisse", "type": "REGISTER"}]
        currencies = [{"id": 1, "code": "DZD"}, {"id": 2, "code": "OR", "exchange_rate": 9000, "symbol": "g"}]
        dialog = TransactionDialog("DEPOSIT", locations, currencies)
        self.addCleanup(dialog.close)

        buttons = dialog.findChildren(QPushButton)
        numpad_buttons = [button for button in buttons if button.toolTip() == "Pav\u00e9 num\u00e9rique"]
        keyboard_buttons = [button for button in buttons if button.toolTip() == "Clavier"]

        self.assertGreaterEqual(len(numpad_buttons), 3)
        self.assertEqual(len(keyboard_buttons), 1)
        self.assertGreaterEqual(numpad_buttons[0].minimumHeight(), TOUCH_BUTTON_HEIGHT)

        dialog.inp_amount.setText("1200")
        with patch(
            "ui.dialogs.customer_detail_dialog.dialogs.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            dialog.accept()

        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertIn("Montant: 1,200.00", question.call_args.args[2])

    def test_transaction_dialog_can_hide_weightless_product_option(self):
        locations = [{"id": 3, "name": "Caisse", "type": "REGISTER"}]
        currencies = [{"id": 1, "code": "DZD"}, {"id": 2, "code": "OR", "exchange_rate": 9000, "symbol": "g"}]
        dialog = TransactionDialog("DEPOSIT", locations, currencies, allow_weight_deposit=False)
        self.addCleanup(dialog.close)

        self.assertTrue(dialog.chk_weight.isHidden())
        self.assertTrue(dialog.weight_fields.isHidden())
        dialog.chk_weight.setChecked(True)
        dialog.inp_amount.setText("1200")

        data = dialog.get_data()
        self.assertFalse(data["track_weight"])
        self.assertEqual(data["metal_rate_at_payment"], 0.0)
        self.assertEqual(data["metal_purity_at_payment"], 0.0)
        self.assertEqual(data["purchased_weight"], 0.0)


class TillAuditAndCloseDialogTests(QtWidgetTestCase):
    def _manager(self):
        currencies = [{"id": 1, "code": "DZD", "symbol": "DA"}]
        return SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=lambda: currencies),
            cash_box=SimpleNamespace(get_balance=lambda **_kwargs: 100.0),
            sessions=MagicMock(),
            current_user={"id": 8},
        )

    def _pos_parent(self):
        parent = QWidget()
        parent.session_info = {"location_id": 3}
        parent.current_user_id = 9
        self.addCleanup(parent.close)
        return parent

    def test_close_session_returns_physical_counts_and_requires_confirmation_for_gap(self):
        dialog = CloseSessionDialog(self._manager(), 10, "Sales", self._pos_parent())
        self.addCleanup(dialog.close)
        dialog._fit_to_screen_top()
        screen = QApplication.primaryScreen()
        if screen is not None:
            self.assertEqual(dialog.y(), screen.availableGeometry().y() + 8)
        self.assertEqual(dialog.table.columnCount(), 5)
        self.assertGreater(dialog.table.verticalHeader().defaultSectionSize(), TOUCH_BUTTON_HEIGHT)
        self.assertGreater(dialog.table.rowHeight(0), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(dialog.btn_numpad.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertEqual(len(dialog.count_numpad_buttons), dialog.table.rowCount())
        spin = dialog.table.cellWidget(0, 2)
        pad = MagicMock()
        with patch("ui.dialogs.close_session.VirtualNumpad", return_value=pad) as pad_type:
            dialog.count_numpad_buttons[0].click()
        pad_type.assert_called_once()
        self.assertIs(pad_type.call_args.kwargs["target_widget"], spin)
        pad.exec.assert_called_once_with()
        spin.setValue(75.0)
        dialog.txt_notes.setText("counted")
        dialog.accept = MagicMock()

        with (
            patch(
                "ui.dialogs.close_session.QMessageBox.warning",
                side_effect=[QMessageBox.No, QMessageBox.Yes],
            ),
            patch(
                "ui.dialogs.close_session.QMessageBox.question",
                return_value=QMessageBox.Yes,
            ) as question,
        ):
            dialog.validate_and_accept()
            dialog.validate_and_accept()

        dialog.accept.assert_called_once_with()
        self.assertIn("Verifier les montants", question.call_args.args[2])
        counts, notes = dialog.get_data()
        self.assertEqual(counts, {1: 75.0})
        self.assertEqual(notes, "counted")

    def test_audit_uses_parent_location_and_records_default_note(self):
        manager = self._manager()
        manager.sessions.perform_multi_currency_audit.return_value = True
        dialog = AuditDialog(manager, 20, self._pos_parent())
        self.addCleanup(dialog.close)
        dialog.accept = MagicMock()

        dialog.save_audit()

        manager.sessions.perform_multi_currency_audit.assert_called_once_with(
            20, 9, {1: 100.0}, "Audit rapide (Spot Check)"
        )
        dialog.accept.assert_called_once_with()

    def test_major_audit_difference_can_be_cancelled_without_database_write(self):
        manager = self._manager()
        dialog = AuditDialog(manager, 20, self._pos_parent())
        self.addCleanup(dialog.close)
        dialog.table.cellWidget(0, 2).setValue(50.0)
        dialog.close_keyboard = MagicMock()

        with patch(
            "ui.dialogs.audit_dialog.QMessageBox.warning",
            return_value=QMessageBox.No,
        ):
            dialog.save_audit()

        dialog.close_keyboard.assert_called_once_with()
        manager.sessions.perform_multi_currency_audit.assert_not_called()

    def test_failed_audit_save_reports_error_and_keeps_dialog_open(self):
        manager = self._manager()
        manager.sessions.perform_multi_currency_audit.return_value = False
        dialog = AuditDialog(manager, 20, self._pos_parent())
        self.addCleanup(dialog.close)
        dialog.accept = MagicMock()

        with patch("ui.dialogs.audit_dialog.QMessageBox.critical") as critical:
            dialog.save_audit()

        critical.assert_called_once()
        dialog.accept.assert_not_called()


if __name__ == "__main__":
    unittest.main()
