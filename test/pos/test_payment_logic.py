import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTableWidget

from ui.widgets.sales.multi_currency_dialog._payment_calculator import PaymentCalculator
from ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog import MultiCurrencyPaymentDialog
from ui.widgets.sales.POS.pos_cart_manager import POSCartManager
from ui.widgets.sales.POS.pos_checkout_manager import POSCheckoutManager
from ui.widgets.sales.POS.pos_client_manager import POSClientManager
from ui.widgets.sales.POS.pos_discount_manager import POSDiscountManager
from ui.widgets.sales.POS.pos_reserved_item_handler import POSReservedItemHandler
from ui.widgets.sales.POS.pos_session_manager import POSSessionManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class PaymentCalculatorTests(unittest.TestCase):
    def test_payment_rows_and_wallet_reduce_remaining_balance(self):
        calculator = PaymentCalculator(1000, 10, tolerance=1)
        state = calculator.compute(
            [
                {"currency_id": 1, "code": "DZD", "amount": 300, "rate": 1},
                {"currency_id": 2, "code": "EUR", "amount": 2, "rate": 100},
                {"currency_id": 3, "code": "EMPTY", "amount": 0, "rate": 1},
            ],
            wallet_used=100,
        )
        self.assertEqual(state.total_paid_dzd, 500.0)
        self.assertEqual(state.total_collected, 600.0)
        self.assertEqual(state.remaining, 400.0)
        self.assertEqual(state.remaining_grams, 4.0)
        self.assertEqual(set(state.payments), {1, 2})
        self.assertFalse(state.is_fully_paid)

    def test_amount_inside_tolerance_is_fully_paid_without_change(self):
        state = PaymentCalculator(100, 1, tolerance=5).compute(
            [{"currency_id": 1, "code": "DZD", "amount": 97, "rate": 1}]
        )
        self.assertTrue(state.is_fully_paid)
        self.assertFalse(state.has_change)

    def test_overpayment_reports_change(self):
        state = PaymentCalculator(100, 1, tolerance=1).compute(
            [{"currency_id": 1, "code": "DZD", "amount": 112, "rate": 1}]
        )
        self.assertTrue(state.is_fully_paid)
        self.assertTrue(state.has_change)
        self.assertEqual(state.change_amount, 12.0)

    def test_solder_calculates_missing_amount_in_selected_currency(self):
        calculator = PaymentCalculator(1000, 10)
        rows = [
            {"amount": 2, "rate": 100},
            {"amount": 0, "rate": 20},
        ]
        self.assertEqual(calculator.solder(1, rows, wallet_used=100), 35.0)

    def test_solder_returns_zero_when_paid_or_selected_rate_invalid(self):
        calculator = PaymentCalculator(100, 1)
        self.assertEqual(calculator.solder(1, [{"amount": 100, "rate": 1}, {"amount": 0, "rate": 1}]), 0.0)
        self.assertEqual(calculator.solder(0, [{"amount": 0, "rate": 0}]), 0.0)

    def test_force_paid_discount_is_only_the_positive_shortfall(self):
        calculator = PaymentCalculator(100, 1)
        self.assertEqual(calculator.extra_discount_for_force_paid(70, 10), 20.0)
        self.assertEqual(calculator.extra_discount_for_force_paid(110, 0), 0.0)


class MultiCurrencyPaymentDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_zero_cash_checkout_can_confirm_unpaid_versement(self):
        manager = SimpleNamespace(
            currencies=SimpleNamespace(update_exchange_rate=MagicMock()),
        )
        item = {
            "id": 12,
            "name": "Bague",
            "item_type": "WEIGHT",
            "cart_line_total": 1000.0,
            "cart_sold_weight": 10.0,
        }
        dialog = MultiCurrencyPaymentDialog(
            net_to_pay_base=1000.0,
            discount_base=0.0,
            currencies=[{"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}],
            manager=manager,
            client_id=7,
            cart_items=[item],
        )
        self.addCleanup(dialog.close)
        dialog.table.cellWidget(0, 2).setValue(0)

        with patch(
            "ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            dialog.handle_finish()

        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertEqual(item["allocated_payment"], 0.0)
        self.assertEqual(item["allocated_paid_weight"], 0.0)
        self.assertEqual(item["remaining_weight"], 10.0)

    def test_single_item_partial_cash_checkout_confirms_product_versement(self):
        manager = SimpleNamespace(
            currencies=SimpleNamespace(update_exchange_rate=MagicMock()),
        )
        item = {
            "id": 12,
            "name": "Bague",
            "item_type": "WEIGHT",
            "cart_line_total": 1000.0,
            "cart_sold_weight": 10.0,
        }
        dialog = MultiCurrencyPaymentDialog(
            net_to_pay_base=1000.0,
            discount_base=0.0,
            currencies=[{"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}],
            manager=manager,
            client_id=7,
            cart_items=[item],
        )
        self.addCleanup(dialog.close)
        dialog.table.cellWidget(0, 2).setValue(400)

        with patch(
            "ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            dialog.handle_finish()

        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertEqual(item["allocated_payment"], 400.0)
        self.assertEqual(item["allocated_paid_weight"], 4.0)
        self.assertEqual(item["remaining_weight"], 6.0)


class CheckoutLogicHarness(POSCheckoutManager):
    def __init__(self):
        self.cart_items = []
        self.session_info = {"user_id": 7}
        self.manager = SimpleNamespace()


class ReservedCheckoutHarness(POSReservedItemHandler, POSCheckoutManager):
    def __init__(self):
        self.cart_items = []
        self.session_info = {"user_id": 7}
        self.manager = SimpleNamespace()


class POSCheckoutHelperTests(unittest.TestCase):
    def test_prepare_sale_items_maps_cart_fields_for_database_sale(self):
        harness = CheckoutLogicHarness()
        rows = harness._prepare_sale_items([
            {"id": 4, "cart_line_total": 90, "cart_sold_weight": 3, "cart_sold_qty": 1}
        ])
        self.assertEqual(rows[0]["selling_price"], 90)
        self.assertEqual(rows[0]["weight"], 3)
        self.assertEqual(rows[0]["quantity"], 1)

    def test_quick_dzd_full_checkout_creates_facture_only(self):
        class AcceptingMessage:
            Question = 1
            AcceptRole = 2
            RejectRole = 3

            def __init__(self, parent=None):
                self._accepted = MagicMock()

            def setWindowTitle(self, *_args):
                pass

            def setText(self, *_args):
                pass

            def setIcon(self, *_args):
                pass

            def addButton(self, _text, role):
                button = MagicMock()
                if role == self.AcceptRole:
                    self._accepted = button
                return button

            def exec(self):
                return None

            def clickedButton(self):
                return self._accepted

        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            client_payments=SimpleNamespace(
                create_versement=MagicMock(),
                add_versement_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock(return_value=(True, 55))),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )

        with (
            patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox", AcceptingMessage),
            patch("ui.widgets.sales.POS.pos_checkout_manager.apply_touch_button_defaults", side_effect=lambda button, **_kwargs: button),
        ):
            harness.quick_checkout_dzd()

        harness.manager.sales.create_sale_transaction.assert_called_once()
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.manager.client_payments.add_versement_payment.assert_not_called()
        cash_kwargs = harness.manager.cash_box.add_transaction.call_args.kwargs
        self.assertEqual(cash_kwargs["transaction_type"], "SALE")
        self.assertEqual(cash_kwargs["client_operation_type"], "FACTURE_VENTE")
        self.assertEqual(cash_kwargs["related_sale_id"], 55)
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_quick_dzd_full_checkout_ignores_reentrant_request_before_reset(self):
        class AcceptingMessage:
            Question = 1
            AcceptRole = 2
            RejectRole = 3

            def __init__(self, parent=None):
                self._accepted = MagicMock()

            def setWindowTitle(self, *_args):
                pass

            def setText(self, *_args):
                pass

            def setIcon(self, *_args):
                pass

            def addButton(self, _text, role):
                button = MagicMock()
                if role == self.AcceptRole:
                    self._accepted = button
                return button

            def exec(self):
                return None

            def clickedButton(self):
                return self._accepted

        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()

        def create_sale_once(**_kwargs):
            harness.quick_checkout_dzd()
            return True, 55

        harness.manager = SimpleNamespace(
            client_payments=SimpleNamespace(
                create_versement=MagicMock(),
                add_versement_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock(side_effect=create_sale_once)),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )

        with (
            patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox", AcceptingMessage),
            patch("ui.widgets.sales.POS.pos_checkout_manager.apply_touch_button_defaults", side_effect=lambda button, **_kwargs: button),
        ):
            harness.quick_checkout_dzd()

        harness.manager.sales.create_sale_transaction.assert_called_once()
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.manager.client_payments.add_versement_payment.assert_not_called()
        harness.manager.cash_box.add_transaction.assert_called_once()
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_quick_dzd_full_checkout_treats_available_item_as_facture_even_with_stale_versement_fields(self):
        class AcceptingMessage:
            Question = 1
            AcceptRole = 2
            RejectRole = 3

            def __init__(self, parent=None):
                self._accepted = MagicMock()

            def setWindowTitle(self, *_args):
                pass

            def setText(self, *_args):
                pass

            def setIcon(self, *_args):
                pass

            def addButton(self, _text, role):
                button = MagicMock()
                if role == self.AcceptRole:
                    self._accepted = button
                return button

            def exec(self):
                return None

            def clickedButton(self):
                return self._accepted

        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "status": "Available",
            "client_versement_id": 41,
            "original_sale_id": 77,
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness._apply_versement_to_old_sale = MagicMock()
        harness.get_old_sale_id = MagicMock()
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            client_payments=SimpleNamespace(
                create_versement=MagicMock(),
                add_versement_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock(return_value=(True, 55))),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )

        with (
            patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox", AcceptingMessage),
            patch("ui.widgets.sales.POS.pos_checkout_manager.apply_touch_button_defaults", side_effect=lambda button, **_kwargs: button),
        ):
            harness.quick_checkout_dzd()

        harness.manager.sales.create_sale_transaction.assert_called_once()
        harness._apply_versement_to_old_sale.assert_not_called()
        harness.get_old_sale_id.assert_not_called()
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.manager.client_payments.add_versement_payment.assert_not_called()
        cash_kwargs = harness.manager.cash_box.add_transaction.call_args.kwargs
        self.assertEqual(cash_kwargs["transaction_type"], "SALE")
        self.assertEqual(cash_kwargs["client_operation_type"], "FACTURE_VENTE")
        self.assertEqual(cash_kwargs["related_sale_id"], 55)

    def test_quick_dzd_reserved_checkout_uses_existing_versement_without_legacy_sale(self):
        class AcceptingMessage:
            Question = 1
            AcceptRole = 2
            RejectRole = 3

            def __init__(self, parent=None):
                self._accepted = MagicMock()

            def setWindowTitle(self, *_args):
                pass

            def setText(self, *_args):
                pass

            def setIcon(self, *_args):
                pass

            def addButton(self, _text, role):
                button = MagicMock()
                if role == self.AcceptRole:
                    self._accepted = button
                return button

            def exec(self):
                return None

            def clickedButton(self):
                return self._accepted

        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Reserved Ring",
            "status": "Partially_Sold",
            "client_versement_id": 41,
            "item_type": "WEIGHT",
            "cart_line_total": 120.0,
            "cart_sold_weight": 3.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.get_old_sale_id = MagicMock()
        harness._has_ui_permission = MagicMock(return_value=True)
        harness._apply_versement_to_old_sale = MagicMock(return_value=True)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            client_payments=SimpleNamespace(
                create_versement=MagicMock(),
                add_versement_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock()),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )

        with (
            patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox", AcceptingMessage),
            patch("ui.widgets.sales.POS.pos_checkout_manager.apply_touch_button_defaults", side_effect=lambda button, **_kwargs: button),
        ):
            harness.quick_checkout_dzd()

        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.get_old_sale_id.assert_not_called()
        harness._apply_versement_to_old_sale.assert_called_once()
        args = harness._apply_versement_to_old_sale.call_args.args
        self.assertEqual(args[0], 3)
        self.assertEqual(args[1]["client_versement_id"], 41)
        self.assertEqual(args[2], 120.0)
        self.assertIsNone(args[3])
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_multi_currency_checkout_creates_paid_sale(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                add_payment=MagicMock(),
                consume_payment=MagicMock(),
                create_versement=MagicMock(),
                add_versement_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock(return_value=(True, 55))),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({1: {"amount": 100.0, "rate": 1.0, "code": "DZD"}}, 100.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog):
            harness.checkout()

        harness.manager.sales.create_sale_transaction.assert_called_once()
        kwargs = harness.manager.sales.create_sale_transaction.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 3)
        self.assertEqual(kwargs["paid_amount"], 100.0)
        harness.manager.cash_box.add_transaction.assert_called_once()
        cash_kwargs = harness.manager.cash_box.add_transaction.call_args.kwargs
        self.assertEqual(cash_kwargs["transaction_type"], "SALE")
        self.assertEqual(cash_kwargs["related_sale_id"], 55)
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.manager.client_payments.add_versement_payment.assert_not_called()
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_multi_currency_reserved_payment_stays_in_same_versement_and_factures_once(self):
        harness = ReservedCheckoutHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Reserved Ring",
            "status": "Partially_Sold",
            "client_versement_id": 41,
            "item_type": "WEIGHT",
            "cart_line_total": 120.0,
            "cart_sold_weight": 3.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness._has_ui_permission = MagicMock(return_value=True)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True},
                {"id": 3, "code": "EUR", "exchange_rate": 100.0, "is_base": False},
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                create_versement=MagicMock(),
                add_versement_payment=MagicMock(return_value=91),
            ),
            sales=SimpleNamespace(
                create_sale_transaction=MagicMock(),
                process_reserved_item_payment=MagicMock(),
                get_versement_details=MagicMock(return_value={
                    "id": 41,
                    "status": "PAID",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "linked_sale_id": None,
                    "sale_id": None,
                }),
                create_facture_from_versement=MagicMock(return_value=(True, 55)),
            ),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({1: {"amount": 120.0, "rate": 1.0, "code": "DZD"}}, 120.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with (
            patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog),
            patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.information") as information,
        ):
            harness.checkout()

        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.manager.sales.process_reserved_item_payment.assert_not_called()
        payment_call = harness.manager.client_payments.add_versement_payment.call_args
        self.assertEqual(payment_call.args[:2], (41, 120.0))
        self.assertEqual(payment_call.kwargs["paid_weight"], 3.0)
        self.assertEqual(payment_call.kwargs["inventory_id"], 4)
        self.assertEqual(payment_call.kwargs["cash_transaction"]["transaction_type"], "VERSEMENT_PAYMENT")
        harness.manager.sales.create_facture_from_versement.assert_called_once_with(41, user_id=7)
        information.assert_called_once()
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_multi_currency_checkout_reports_sale_creation_failure(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                add_payment=MagicMock(),
                consume_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock(return_value=(False, "DB error"))),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({1: {"amount": 100.0, "rate": 1.0, "code": "DZD"}}, 100.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog), patch(
            "ui.widgets.sales.POS.pos_checkout_manager.QMessageBox.critical"
        ) as critical:
            harness.checkout()

        critical.assert_called_once()
        self.assertIn("DB error", critical.call_args.args[2])
        harness.manager.client_payments.add_payment.assert_not_called()
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_not_called()

    def test_multi_currency_checkout_creates_versement_for_unpaid_cart(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                create_versement=MagicMock(return_value=66),
                add_versement_payment=MagicMock(),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock()),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({}, 0.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog):
            harness.checkout()

        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness.manager.client_payments.create_versement.assert_called_once()
        kwargs = harness.manager.client_payments.create_versement.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 3)
        self.assertEqual(kwargs["versement_type"], "VERSEMENT_PRODUIT")
        self.assertEqual(kwargs["total_amount"], 100.0)
        self.assertEqual(kwargs["total_weight"], 5.0)
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_partial_dzd_checkout_creates_product_versement_only(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
            "allocated_payment": 40.0,
            "allocated_paid_weight": 2.0,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                create_versement=MagicMock(return_value=66),
                add_versement_payment=MagicMock(return_value=91),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock()),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({1: {"amount": 40.0, "rate": 1.0, "code": "DZD"}}, 40.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog):
            harness.checkout()

        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness.manager.client_payments.create_versement.assert_called_once()
        versement_kwargs = harness.manager.client_payments.create_versement.call_args.kwargs
        self.assertEqual(versement_kwargs["versement_type"], "VERSEMENT_PRODUIT")
        self.assertEqual(versement_kwargs["initial_payment_amount"], 0.0)
        harness.manager.client_payments.add_versement_payment.assert_called_once()
        payment_call = harness.manager.client_payments.add_versement_payment.call_args
        self.assertEqual(payment_call.args[:2], (66, 40.0))
        self.assertEqual(payment_call.kwargs["paid_weight"], 2.0)
        self.assertEqual(payment_call.kwargs["current_gold_rate"], 20.0)
        self.assertEqual(payment_call.kwargs["cash_transaction"]["transaction_type"], "VERSEMENT_PAYMENT")
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_partial_multi_currency_checkout_creates_product_versement_only(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
            "allocated_payment": 40.0,
            "allocated_paid_weight": 2.0,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True},
                {"id": 3, "code": "EUR", "exchange_rate": 100.0, "is_base": False},
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                create_versement=MagicMock(return_value=66),
                add_versement_payment=MagicMock(side_effect=[91, 92]),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock()),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = (
            {
                1: {"amount": 20.0, "rate": 1.0, "code": "DZD"},
                3: {"amount": 0.2, "rate": 100.0, "code": "EUR"},
            },
            40.0,
            0.0,
            0.0,
        )
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog):
            harness.checkout()

        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness.manager.client_payments.create_versement.assert_called_once()
        calls = harness.manager.client_payments.add_versement_payment.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[:2], (66, 20.0))
        self.assertEqual(calls[0].kwargs["currency_id"], 1)
        self.assertEqual(calls[0].kwargs["paid_weight"], 1.0)
        self.assertEqual(calls[0].kwargs["current_gold_rate"], 20.0)
        self.assertEqual(calls[1].args[:2], (66, 20.0))
        self.assertEqual(calls[1].kwargs["currency_id"], 3)
        self.assertEqual(calls[1].kwargs["paid_weight"], 1.0)
        self.assertEqual(calls[1].kwargs["current_gold_rate"], 20.0)
        self.assertEqual(calls[1].kwargs["cash_transaction"]["amount"], 0.2)
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_called_once_with(keep_client_id=3)

    def test_partial_checkout_requires_versement_add_permission(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
            "allocated_payment": 40.0,
            "allocated_paid_weight": 2.0,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness._has_ui_permission = MagicMock(return_value=False)
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
                create_versement=MagicMock(return_value=66),
                add_versement_payment=MagicMock(return_value=91),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock()),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({1: {"amount": 40.0, "rate": 1.0, "code": "DZD"}}, 40.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog), patch(
            "ui.widgets.sales.POS.pos_checkout_manager.QMessageBox.warning"
        ) as warning:
            harness.checkout()

        warning.assert_called_once()
        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness.manager.client_payments.create_versement.assert_not_called()
        harness.manager.client_payments.add_versement_payment.assert_not_called()
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_not_called()

    def test_create_versement_for_new_items_direct_call_requires_permission(self):
        harness = CheckoutLogicHarness()
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness._has_ui_permission = MagicMock(return_value=False)
        harness.manager = SimpleNamespace(
            client_payments=SimpleNamespace(
                create_versement=MagicMock(return_value=66),
                add_versement_payment=MagicMock(return_value=91),
            )
        )
        item = {
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "allocated_payment": 50.0,
            "allocated_paid_weight": 2.5,
        }

        with patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox.warning") as warning:
            versement_id = harness._create_versement_for_new_items(
                client_id=3,
                items=[item],
                discount_ratio=1.0,
                payments_dict={1: {"amount": 50.0, "rate": 1.0, "code": "DZD"}},
            )

        self.assertIsNone(versement_id)
        warning.assert_called_once()
        harness.manager.client_payments.create_versement.assert_not_called()

    def test_reserved_checkout_without_versement_or_legacy_sale_is_rejected(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "name": "Reserved Ring",
            "status": "Partially_Sold",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "cart_sold_qty": 1,
            "allocated_payment": 40.0,
            "allocated_paid_weight": 2.0,
        }]
        harness.calculated_discount_amount = 0.0
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.inp_barcode = MagicMock()
        harness.verify_session_active = MagicMock(return_value=True)
        harness.get_valid_client_id = MagicMock(return_value=3)
        harness.get_old_sale_id = MagicMock(return_value=None)
        harness._apply_versement_to_old_sale = MagicMock()
        harness.reset_pos = MagicMock()
        harness.manager = SimpleNamespace(
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True}
            ])),
            client_payments=SimpleNamespace(
                get_available_deposits=MagicMock(return_value=[]),
                get_available_free_versements=MagicMock(return_value=[]),
            ),
            sales=SimpleNamespace(create_sale_transaction=MagicMock()),
            cash_box=SimpleNamespace(add_transaction=MagicMock()),
        )
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_result.return_value = ({1: {"amount": 40.0, "rate": 1.0, "code": "DZD"}}, 40.0, 0.0, 0.0)
        dialog.weighted_wallet_plan = None
        dialog.wallet_used = 0.0

        with (
            patch("ui.widgets.sales.multi_currency_dialog.MultiCurrencyPaymentDialog", return_value=dialog),
            patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox.warning") as warning,
            patch("ui.widgets.sales.POS.pos_checkout_manager.QMessageBox.critical") as critical,
        ):
            harness.checkout()

        warning.assert_called_once()
        critical.assert_called_once()
        harness.manager.sales.create_sale_transaction.assert_not_called()
        harness._apply_versement_to_old_sale.assert_not_called()
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.reset_pos.assert_not_called()

    def test_product_versement_records_paid_weight_without_double_counting_wallet(self):
        harness = CheckoutLogicHarness()
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.manager = SimpleNamespace(
            client_payments=SimpleNamespace(
                create_versement=MagicMock(return_value=66),
                add_versement_payment=MagicMock(side_effect=[91, 92]),
                consume_payment=MagicMock(),
            )
        )
        item = {
            "id": 4,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_line_total": 100.0,
            "cart_sold_weight": 5.0,
            "allocated_payment": 50.0,
            "allocated_paid_weight": 2.5,
            "wallet_source_applications": [
                {"source_payment_id": 33, "amount": 20.0, "applied_weight": 1.0},
            ],
        }

        versement_id = harness._create_versement_for_new_items(
            client_id=3,
            items=[item],
            discount_ratio=1.0,
            payments_dict={1: {"amount": 30.0, "rate": 1.0, "code": "DZD"}},
        )

        self.assertEqual(versement_id, 66)
        calls = harness.manager.client_payments.add_versement_payment.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[:2], (66, 20.0))
        self.assertEqual(calls[0].kwargs["paid_weight"], 1.0)
        self.assertEqual(calls[0].kwargs["current_gold_rate"], 20.0)
        self.assertEqual(calls[0].kwargs["source_client_payment_id"], 33)
        self.assertEqual(calls[1].args[:2], (66, 30.0))
        self.assertEqual(calls[1].kwargs["paid_weight"], 1.5)
        self.assertEqual(calls[1].kwargs["current_gold_rate"], 20.0)
        self.assertEqual(calls[1].kwargs["cash_transaction"]["transaction_type"], "VERSEMENT_PAYMENT")
        harness.manager.client_payments.consume_payment.assert_called_once_with(33, 20.0)

    def test_split_reserved_uses_partial_sale_status_only(self):
        harness = CheckoutLogicHarness()
        harness.cart_items = [{"id": 1, "status": "Available"}, {"id": 2, "status": "Partially_Sold"}]
        new_items, reserved_items = harness._split_new_reserved()
        self.assertEqual([item["id"] for item in new_items], [1])
        self.assertEqual([item["id"] for item in reserved_items], [2])

    def test_deposit_weight_uses_recorded_rate_then_purchase_ratio(self):
        self.assertEqual(POSCheckoutManager._deposit_remaining_amount({"remaining_amount": 70}), 70.0)
        self.assertEqual(MultiCurrencyPaymentDialog._deposit_remaining_amount({"remaining_amount": 70}), 70.0)
        self.assertEqual(POSCheckoutManager._deposit_remaining_amount({"amount": 100, "used_amount": 30}), 70.0)
        self.assertEqual(
            POSCheckoutManager._deposit_weight_for_amount({"remaining_amount": 100, "available_weight": 2}, 25),
            0.5,
        )
        self.assertEqual(
            POSCheckoutManager._deposit_weight_for_amount({"metal_rate_at_payment": 10}, 25),
            2.5,
        )
        self.assertEqual(
            POSCheckoutManager._deposit_weight_for_amount({"amount": 100, "purchased_weight": 4}, 25),
            1.0,
        )

    def test_wallet_plan_consumes_oldest_deposits_and_tracks_weighted_part(self):
        harness = CheckoutLogicHarness()
        plan = harness._build_wallet_usage_plan(
            90,
            [
                {
                    "id": 1, "remaining_amount": 40, "metal_rate_at_payment": 20,
                    "metal_purity_at_payment": 750,
                },
                {"id": -999999, "remaining_amount": 100},
            ],
        )
        self.assertEqual([entry["amount"] for entry in plan["entries"]], [40, 50])
        self.assertEqual(plan["weighted_amount"], 40.0)
        self.assertEqual(plan["weighted_weight"], 2.0)
        self.assertTrue(plan["entries"][0]["is_weighted"])
        self.assertFalse(plan["entries"][1]["is_weighted"])

    def test_wallet_plan_consumption_sources_preserve_manual_source_amount(self):
        plan = {
            "entries": [
                {"source_payment_id": 7, "amount": 120, "source_amount": 100},
                {"source_free_versement_id": 12, "amount": 60, "source_amount": 50},
            ]
        }

        sources = POSCheckoutManager._wallet_plan_consumption_sources(plan)

        self.assertEqual(sources[0]["id"], 7)
        self.assertEqual(sources[0]["remaining_amount"], 100.0)
        self.assertEqual(sources[1]["source_free_versement_id"], 12)
        self.assertEqual(sources[1]["remaining_amount"], 50.0)

    def test_item_purity_uses_first_valid_purity_or_standard_gold(self):
        self.assertEqual(POSCheckoutManager._item_purity({"metal_purity": "875"}), 875.0)
        self.assertEqual(POSCheckoutManager._item_purity({"purity": "bad"}), 750.0)

    def test_weighted_wallet_conversion_combines_gold_and_cash_weight(self):
        harness = CheckoutLogicHarness()
        items = [{
            "cart_sold_weight": 10,
            "cart_line_total": 100,
            "allocated_payment": 50,
            "item_discount_ratio": 1,
            "metal_purity": 750,
            "item_status": "RESERVED",
        }]
        plan = {
            "entries": [{
                "source_payment_id": 41, "amount": 30, "source_weight": 3,
                "source_purity": 750, "source_rate": 10, "is_weighted": True,
            }]
        }
        harness._apply_weighted_wallet_conversion_result(
            items, plan, [{"item_index": 0, "weighted_amount": 30, "product_weight": 3, "source_weight": 3}]
        )
        self.assertEqual(items[0]["allocated_paid_weight"], 5.0)
        self.assertEqual(items[0]["weighted_wallet_amount"], 30.0)
        self.assertEqual(items[0]["wallet_source_applications"][0]["source_payment_id"], 41)
        self.assertEqual(items[0]["wallet_source_applications"][0]["applied_weight"], 3.0)

    def test_weighted_wallet_conversion_values_source_weight_at_product_rate(self):
        harness = CheckoutLogicHarness()
        items = [{
            "cart_sold_weight": 1,
            "cart_line_total": 120,
            "allocated_payment": 100,
            "item_discount_ratio": 1,
            "metal_purity": 750,
            "item_status": "RESERVED",
        }]
        plan = {
            "entries": [{
                "source_payment_id": 41, "amount": 100, "source_amount": 100,
                "source_weight": 1, "source_purity": 750, "source_rate": 100,
                "is_weighted": True,
            }]
        }

        harness._apply_weighted_wallet_conversion_result(
            items, plan, [{"item_index": 0, "weighted_amount": 100, "product_weight": 1, "source_weight": 1}]
        )

        app = items[0]["wallet_source_applications"][0]
        self.assertEqual(items[0]["allocated_payment"], 120.0)
        self.assertEqual(items[0]["allocated_paid_weight"], 1.0)
        self.assertEqual(items[0]["weighted_wallet_amount"], 120.0)
        self.assertEqual(items[0]["weighted_wallet_source_amount"], 100.0)
        self.assertEqual(app["amount"], 120.0)
        self.assertEqual(app["source_amount"], 100.0)

    def test_weighted_wallet_legacy_distribution_ignores_piece_items(self):
        harness = CheckoutLogicHarness()
        items = [
            {
                "item_type": "WEIGHT", "allocated_payment": 50, "cart_sold_weight": 5,
                "cart_line_total": 100, "item_discount_ratio": 1, "item_status": "RESERVED",
            },
            {"item_type": "PIECE", "allocated_payment": 50, "cart_sold_weight": 0},
        ]
        harness._apply_weighted_wallet_to_items(items, 30, 2)
        self.assertEqual(items[0]["weighted_wallet_amount"], 30.0)
        self.assertEqual(items[0]["allocated_paid_weight"], 3.0)
        self.assertNotIn("weighted_wallet_amount", items[1])

    def test_cash_wallet_sources_are_assigned_to_product_items(self):
        harness = CheckoutLogicHarness()
        items = [
            {
                "id": 4, "item_type": "WEIGHT", "allocated_payment": 60,
                "allocated_paid_weight": 3, "cart_sold_weight": 3,
            },
            {
                "id": 5, "item_type": "WEIGHT", "allocated_payment": 40,
                "allocated_paid_weight": 2, "cart_sold_weight": 2,
            },
        ]
        plan = {
            "entries": [
                {"source_payment_id": 33, "amount": 70, "is_weighted": False},
                {"source_payment_id": -999999, "amount": 20, "is_weighted": False},
            ]
        }

        harness._assign_wallet_sources_to_items(items, plan)

        self.assertEqual(items[0]["wallet_source_applications"][0]["source_payment_id"], 33)
        self.assertEqual(items[0]["wallet_source_applications"][0]["amount"], 60.0)
        self.assertEqual(items[0]["wallet_source_applications"][0]["applied_weight"], 3.0)
        self.assertEqual(items[1]["wallet_source_applications"][0]["source_payment_id"], 33)
        self.assertEqual(items[1]["wallet_source_applications"][0]["amount"], 10.0)
        self.assertEqual(items[1]["wallet_source_applications"][0]["applied_weight"], 0.5)

    def test_record_payments_splits_wallet_source_and_cash_remainder(self):
        harness = CheckoutLogicHarness()
        harness.manager = SimpleNamespace(
            client_payments=MagicMock(),
            sales=MagicMock(),
        )
        harness.manager.client_payments.add_payment.side_effect = [81, 82]
        item = {
            "id": 4, "name": "Ring", "item_type": "WEIGHT",
            "cart_sold_weight": 5, "cart_line_total": 100, "allocated_payment": 50,
            "allocated_paid_weight": 2.5, "metal_purity": 750,
            "wallet_source_applications": [{"source_payment_id": 33, "amount": 20, "applied_weight": 1}],
        }
        harness._record_payments_for_new_items([item], sale_id=5, client_id=2, discount_ratio=1)
        calls = harness.manager.client_payments.add_payment.call_args_list
        self.assertEqual(calls[0].kwargs["source_payment_id"], 33)
        self.assertEqual(calls[0].kwargs["amount"], 20.0)
        self.assertEqual(calls[0].kwargs["payment_type"], "ACOMPTE_PRODUIT")
        self.assertEqual(calls[1].kwargs["source_payment_id"], None)
        self.assertEqual(calls[1].kwargs["amount"], 30.0)
        self.assertEqual(calls[1].kwargs["payment_type"], "ACOMPTE_PRODUIT")
        self.assertTrue(item["wallet_source_applications"][0]["converted_to_product_payment"])
        self.assertEqual(harness._converted_wallet_source_amounts([item]), {33: 20.0})
        harness.manager.sales.recalculate_sale_status.assert_called_once_with(5)

    def test_full_initial_sale_does_not_record_client_payment_rows(self):
        harness = CheckoutLogicHarness()
        harness.manager = SimpleNamespace(
            client_payments=MagicMock(),
            sales=MagicMock(),
        )
        item = {
            "id": 4, "name": "Ring", "item_type": "WEIGHT",
            "cart_sold_weight": 5, "cart_line_total": 100, "allocated_payment": 100,
            "allocated_paid_weight": 5, "metal_purity": 750,
        }
        harness._record_payments_for_new_items(
            [item],
            sale_id=5,
            client_id=2,
            discount_ratio=1,
            sale_is_fully_paid=True,
        )
        harness.manager.client_payments.add_payment.assert_not_called()
        harness.manager.sales.recalculate_sale_status.assert_not_called()

    def test_full_initial_sale_does_not_convert_wallet_source_to_product_versement(self):
        harness = CheckoutLogicHarness()
        harness.manager = SimpleNamespace(
            client_payments=MagicMock(),
            sales=MagicMock(),
        )
        harness.manager.client_payments.add_payment.return_value = 81
        item = {
            "id": 4, "name": "Ring", "item_type": "WEIGHT",
            "cart_sold_weight": 5, "cart_line_total": 100, "allocated_payment": 100,
            "allocated_paid_weight": 5, "metal_purity": 750,
            "wallet_source_applications": [
                {"source_payment_id": 33, "amount": 20, "applied_weight": 1},
            ],
        }

        harness._record_payments_for_new_items(
            [item],
            sale_id=5,
            client_id=2,
            discount_ratio=1,
            sale_is_fully_paid=True,
        )

        harness.manager.client_payments.add_payment.assert_not_called()
        harness.manager.client_payments.consume_payment.assert_not_called()
        self.assertNotIn("converted_to_product_payment", item["wallet_source_applications"][0])
        self.assertEqual(harness._converted_wallet_source_amounts([item]), {})
        harness.manager.sales.recalculate_sale_status.assert_not_called()

    def test_cashbox_buckets_split_full_facture_from_reserved_product_payment(self):
        harness = CheckoutLogicHarness()
        harness.session_info = {"id": 10, "location_id": 2, "user_id": 7}
        harness.manager = SimpleNamespace(cash_box=MagicMock())
        new_item = {"allocated_payment": 80}
        reserved_item = {"allocated_payment": 20, "_old_sale_id": 44}

        buckets = harness._cashbox_document_buckets(
            [new_item],
            [reserved_item],
            new_sale_id=31,
            new_sale_is_fully_paid=True,
        )
        harness._record_cashbox_payments(
            {1: {"amount": 100, "rate": 1, "code": "DZD"}},
            buckets,
            client_id=6,
        )

        calls = harness.manager.cash_box.add_transaction.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].kwargs["amount"], 80.0)
        self.assertEqual(calls[0].kwargs["transaction_type"], "SALE")
        self.assertEqual(calls[0].kwargs["client_operation_type"], "FACTURE_VENTE")
        self.assertEqual(calls[0].kwargs["related_sale_id"], 31)
        self.assertEqual(calls[1].kwargs["amount"], 20.0)
        self.assertEqual(calls[1].kwargs["transaction_type"], "DEBT_PAYMENT")
        self.assertEqual(calls[1].kwargs["client_operation_type"], "VERSEMENT_PRODUIT")
        self.assertEqual(calls[1].kwargs["related_sale_id"], 44)

    def test_consume_wallet_writes_wallet_withdrawal_and_consumes_deposit(self):
        harness = CheckoutLogicHarness()
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        harness.manager = SimpleNamespace(
            db=FakeDB(conn),
            client_payments=MagicMock(),
        )
        harness._consume_wallet(
            4, 60,
            [{"id": 9, "remaining_amount": 20}, {"id": -999999, "remaining_amount": 80}],
            12,
        )
        harness.manager.client_payments.consume_payment.assert_called_once_with(9, 20.0)
        self.assertEqual(cursor.executed[0][1], (4, 40.0, "Paiement par Solde - Vente #12", 7))
        self.assertEqual(conn.commits, 1)

    def test_consume_wallet_skips_already_converted_source_payment(self):
        harness = CheckoutLogicHarness()
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        harness.manager = SimpleNamespace(
            db=FakeDB(conn),
            client_payments=MagicMock(),
        )
        harness._consume_wallet(
            4, 60,
            [{"id": 9, "remaining_amount": 20}, {"id": -999999, "remaining_amount": 80}],
            12,
            already_consumed_sources={9: 20},
        )
        harness.manager.client_payments.consume_payment.assert_not_called()
        self.assertEqual(cursor.executed[0][1], (4, 40.0, "Paiement par Solde - Vente #12", 7))
        self.assertEqual(conn.commits, 1)


class ReservedHandlerHarness(POSReservedItemHandler):
    def __init__(self):
        self.session_info = {"user_id": 8}
        self.manager = SimpleNamespace(
            sale_items=MagicMock(),
            sales=MagicMock(),
        )


class POSReservedItemTests(unittest.TestCase):
    def test_get_old_sale_id_delegates_to_sale_item_manager(self):
        harness = ReservedHandlerHarness()
        harness.manager.sale_items.get_latest_sale_id_for_item.return_value = 20
        self.assertEqual(harness.get_old_sale_id(5), 20)
        harness.manager.sale_items.get_latest_sale_id_for_item.assert_called_once_with(5)

    def test_reserved_weight_payment_uses_explicit_allocated_weight(self):
        harness = ReservedHandlerHarness()
        harness.manager.sales.process_reserved_item_payment.return_value = True
        item = {
            "id": 6, "name": "Chain", "item_type": "WEIGHT", "cart_sold_weight": 10,
            "cart_line_total": 100, "allocated_paid_weight": 3, "item_discount_ratio": 1,
            "metal_purity_at_sale": 875,
        }
        self.assertTrue(harness._apply_versement_to_old_sale(3, item, 30, 14))
        kwargs = harness.manager.sales.process_reserved_item_payment.call_args.kwargs
        self.assertEqual(kwargs["paid_weight"], 3.0)
        self.assertEqual(kwargs["metal_rate"], 10.0)
        self.assertEqual(kwargs["metal_purity_at_payment"], 875.0)

    def test_reserved_payment_skips_zero_amount_without_versement(self):
        harness = ReservedHandlerHarness()
        item = {
            "id": 6, "name": "Chain", "item_type": "WEIGHT", "cart_sold_weight": 10,
            "cart_line_total": 100, "allocated_paid_weight": 0, "item_discount_ratio": 1,
        }

        self.assertTrue(harness._apply_versement_to_old_sale(3, item, 0, 14))

        harness.manager.sales.process_reserved_item_payment.assert_not_called()

    def test_reserved_payment_splits_source_application_and_remaining_cash(self):
        harness = ReservedHandlerHarness()
        harness.manager.sales.process_reserved_item_payment.return_value = True
        item = {
            "id": 7, "name": "Ring", "item_type": "WEIGHT", "cart_sold_weight": 5,
            "cart_line_total": 100, "allocated_paid_weight": 2.5, "item_discount_ratio": 1,
            "metal_purity_at_sale": 750,
            "wallet_source_applications": [
                {"source_payment_id": 33, "amount": 20, "applied_weight": 1},
            ],
        }
        self.assertTrue(harness._apply_versement_to_old_sale(3, item, 50, 15))
        calls = harness.manager.sales.process_reserved_item_payment.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].kwargs["source_payment_id"], 33)
        self.assertEqual(calls[0].kwargs["paid_weight"], 1.0)
        self.assertTrue(item["wallet_source_applications"][0]["converted_to_product_payment"])
        self.assertEqual(calls[1].kwargs["amount_paid"], 30.0)
        self.assertEqual(calls[1].kwargs["paid_weight"], 1.5)

    def test_reserved_payment_returns_false_when_product_versement_fails(self):
        harness = ReservedHandlerHarness()
        harness.manager.sales.process_reserved_item_payment.return_value = False
        item = {
            "id": 7, "name": "Ring", "item_type": "WEIGHT", "cart_sold_weight": 5,
            "cart_line_total": 100, "allocated_paid_weight": 2.5, "item_discount_ratio": 1,
        }

        self.assertFalse(harness._apply_versement_to_old_sale(3, item, 50, 15))

    def test_reserved_payment_direct_call_requires_versement_add_permission(self):
        harness = ReservedHandlerHarness()
        harness._has_ui_permission = MagicMock(return_value=False)
        harness.manager.sales.process_reserved_item_payment.return_value = True
        item = {
            "id": 7,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_sold_weight": 5,
            "cart_line_total": 100,
            "allocated_paid_weight": 2.5,
            "item_discount_ratio": 1,
        }

        with patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.warning") as warning:
            self.assertFalse(harness._apply_versement_to_old_sale(3, item, 50, 15))

        warning.assert_called_once()
        harness.manager.sales.process_reserved_item_payment.assert_not_called()

    def test_completed_product_versement_payment_creates_facture_automatically(self):
        harness = ReservedHandlerHarness()
        harness.session_info = {"id": 10, "user_id": 8, "location_id": 2}
        harness.manager.client_payments = MagicMock()
        harness.manager.client_payments.add_versement_payment.return_value = 77
        harness.manager.sales.get_versement_details.return_value = {
            "id": 41,
            "status": "PAID",
            "versement_type": "VERSEMENT_PRODUIT",
            "linked_sale_id": None,
            "sale_id": None,
        }
        harness.manager.sales.create_facture_from_versement.return_value = (True, 55)
        item = {
            "id": 7,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.44,
            "cart_line_total": 104164.6,
            "allocated_paid_weight": 1.269,
            "item_discount_ratio": 1,
            "client_versement_id": 41,
        }

        with (
            patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.question") as question,
            patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.information") as information,
        ):
            self.assertTrue(harness._apply_versement_to_old_sale(51, item, 54164.6, None))

        harness.manager.client_payments.add_versement_payment.assert_called_once()
        payment_call = harness.manager.client_payments.add_versement_payment.call_args
        self.assertEqual(payment_call.args[:2], (41, 54164.6))
        self.assertEqual(payment_call.kwargs["inventory_id"], 7)
        self.assertEqual(payment_call.kwargs["cash_transaction"]["transaction_type"], "VERSEMENT_PAYMENT")
        harness.manager.sales.process_reserved_item_payment.assert_not_called()
        harness.manager.sales.get_versement_details.assert_called_once_with(41)
        harness.manager.sales.create_facture_from_versement.assert_called_once_with(41, user_id=8)
        question.assert_not_called()
        information.assert_called_once()

    def test_completed_product_versement_facture_creation_requires_permission(self):
        harness = ReservedHandlerHarness()
        harness.session_info = {"id": 10, "user_id": 8, "location_id": 2}
        harness._has_ui_permission = lambda key: key != "act_versement_create_facture"
        harness.manager.client_payments = MagicMock()
        harness.manager.client_payments.add_versement_payment.return_value = 77
        harness.manager.sales.get_versement_details.return_value = {
            "id": 41,
            "status": "PAID",
            "versement_type": "VERSEMENT_PRODUIT",
            "linked_sale_id": None,
            "sale_id": None,
        }
        harness.manager.sales.create_facture_from_versement.return_value = (True, 55)
        item = {
            "id": 7,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.44,
            "cart_line_total": 104164.6,
            "allocated_paid_weight": 1.269,
            "item_discount_ratio": 1,
            "client_versement_id": 41,
        }

        with patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.warning") as warning:
            self.assertTrue(harness._apply_versement_to_old_sale(51, item, 54164.6, None))

        warning.assert_called_once()
        harness.manager.client_payments.add_versement_payment.assert_called_once()
        harness.manager.sales.create_facture_from_versement.assert_not_called()

    def test_completed_product_versement_does_not_create_duplicate_facture(self):
        harness = ReservedHandlerHarness()
        harness.session_info = {"id": 10, "user_id": 8, "location_id": 2}
        harness.manager.sales.get_versement_details.return_value = {
            "id": 41,
            "status": "PAID",
            "versement_type": "VERSEMENT_PRODUIT",
            "linked_sale_id": 55,
            "sale_id": None,
        }

        sale_id = harness._offer_facture_for_completed_versement(41)

        self.assertEqual(sale_id, 55)
        harness.manager.sales.create_facture_from_versement.assert_not_called()

    def test_completed_product_versement_facture_failure_is_reported_once(self):
        harness = ReservedHandlerHarness()
        harness.session_info = {"id": 10, "user_id": 8, "location_id": 2}
        harness.manager.sales.get_versement_details.return_value = {
            "id": 41,
            "status": "PAID",
            "versement_type": "VERSEMENT_PRODUIT",
            "linked_sale_id": None,
            "sale_id": None,
        }
        harness.manager.sales.create_facture_from_versement.return_value = (False, "creation failed")

        with patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.warning") as warning:
            sale_id = harness._offer_facture_for_completed_versement(41)

        self.assertIsNone(sale_id)
        harness.manager.sales.create_facture_from_versement.assert_called_once_with(41, user_id=8)
        warning.assert_called_once()
        self.assertIn("creation failed", warning.call_args.args[2])

    def test_offer_facture_ignores_non_paid_or_non_product_versements(self):
        cases = [
            {"status": "OPEN", "versement_type": "VERSEMENT_PRODUIT"},
            {"status": "PAID", "versement_type": "VERSEMENT_LIBRE"},
        ]

        for details in cases:
            with self.subTest(details=details):
                harness = ReservedHandlerHarness()
                harness.session_info = {"id": 10, "user_id": 8, "location_id": 2}
                harness.manager.sales.get_versement_details.return_value = {
                    "id": 41,
                    "linked_sale_id": None,
                    "sale_id": None,
                    **details,
                }

                self.assertIsNone(harness._offer_facture_for_completed_versement(41))

                harness.manager.sales.create_facture_from_versement.assert_not_called()

    def test_reserved_payment_scales_oversized_wallet_source_to_requested_amount(self):
        harness = ReservedHandlerHarness()
        harness.manager.sales.process_reserved_item_payment.return_value = True
        item = {
            "id": 7,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_sold_weight": 5,
            "cart_line_total": 100,
            "allocated_paid_weight": 2.5,
            "item_discount_ratio": 1,
            "metal_purity_at_sale": 750,
            "wallet_source_applications": [
                {"source_payment_id": 33, "amount": 80, "source_amount": 80, "applied_weight": 4},
            ],
        }

        self.assertTrue(harness._apply_versement_to_old_sale(3, item, 50, 15))

        harness.manager.sales.process_reserved_item_payment.assert_called_once()
        kwargs = harness.manager.sales.process_reserved_item_payment.call_args.kwargs
        self.assertEqual(kwargs["amount_paid"], 50.0)
        self.assertEqual(kwargs["paid_weight"], 2.5)
        self.assertEqual(kwargs["source_payment_id"], 33)
        self.assertEqual(kwargs["source_amount_to_use"], 50.0)
        self.assertTrue(item["wallet_source_applications"][0]["converted_to_product_payment"])

    def test_reserved_payment_without_versement_or_legacy_sale_is_rejected(self):
        harness = ReservedHandlerHarness()
        harness.session_info = {"id": 10, "user_id": 8, "location_id": 2}
        harness.manager.client_payments = MagicMock()
        item = {
            "id": 7,
            "name": "Ring",
            "item_type": "WEIGHT",
            "cart_sold_weight": 5,
            "cart_line_total": 100,
            "allocated_paid_weight": 2.5,
            "item_discount_ratio": 1,
        }

        with patch("ui.widgets.sales.POS.pos_reserved_item_handler.QMessageBox.warning") as warning:
            self.assertFalse(harness._apply_versement_to_old_sale(3, item, 50, None))

        warning.assert_called_once()
        harness.manager.client_payments.add_versement_payment.assert_not_called()
        harness.manager.sales.process_reserved_item_payment.assert_not_called()


class CartLogicHarness(POSCartManager):
    def __init__(self):
        self.cart_items = []
        self.refresh_cart = MagicMock()


class CartDisplayHarness(POSCartManager):
    def __init__(self, cart_items):
        self.cart_items = cart_items
        self.cart_table = QTableWidget()
        self.cart_table.setColumnCount(6)
        self.update_totals = MagicMock()
        self.inp_barcode = MagicMock()


class POSCartLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_weight_item_percentage_margin_uses_remaining_weight_for_cart_total(self):
        harness = CartLogicHarness()
        harness.add_item_to_cart_logic({
            "id": 3,
            "item_type": "WEIGHT",
            "weight": 5,
            "remaining_weight": 2,
            "metal_cost_per_gram": 100,
            "labor_cost_per_gram": 20,
            "profit_margin": 25,
            "margin_type": "PERCENTAGE",
        })
        item = harness.cart_items[0]
        self.assertEqual(item["cart_unit_price"], 750.0)
        self.assertEqual(item["cart_line_total"], 300.0)
        self.assertEqual(item["cart_sold_weight"], 2.0)
        harness.refresh_cart.assert_called_once_with()

    def test_partially_sold_unit_item_uses_exact_remaining_debt(self):
        harness = CartLogicHarness()
        harness.add_item_to_cart_logic({
            "id": 4,
            "item_type": "PIECE",
            "remaining_quantity": 1,
            "selling_price": 300,
            "status": "Partially_Sold",
            "exact_remaining_debt": 95,
        })
        item = harness.cart_items[0]
        self.assertEqual(item["cart_unit_price"], 95)
        self.assertEqual(item["cart_line_total"], 95)

    def test_partially_sold_weight_item_uses_existing_versement_remainder(self):
        harness = CartLogicHarness()
        harness.add_item_to_cart_logic({
            "id": 4,
            "item_type": "WEIGHT",
            "weight": 10,
            "remaining_weight": 6,
            "metal_cost_per_gram": 100,
            "labor_cost_per_gram": 20,
            "profit_margin": 0,
            "margin_type": "FIXED",
            "status": "Partially_Sold",
            "exact_remaining_debt": 450,
        })

        item = harness.cart_items[0]
        self.assertEqual(item["cart_sold_weight"], 6.0)
        self.assertEqual(item["cart_max_weight"], 6.0)
        self.assertEqual(item["cart_original_weight"], 10.0)
        self.assertEqual(item["cart_line_total"], 450.0)

    def test_partially_sold_weight_item_infers_original_weight_from_paid_remainder(self):
        harness = CartLogicHarness()
        harness.add_item_to_cart_logic({
            "id": 4,
            "item_type": "WEIGHT",
            "weight": 6,
            "remaining_weight": 6,
            "paid_weight": 4,
            "metal_cost_per_gram": 100,
            "labor_cost_per_gram": 20,
            "profit_margin": 0,
            "margin_type": "FIXED",
            "status": "Partially_Sold",
            "exact_remaining_debt": 450,
        })

        item = harness.cart_items[0]
        self.assertEqual(item["cart_sold_weight"], 6.0)
        self.assertEqual(item["cart_max_weight"], 6.0)
        self.assertEqual(item["cart_original_weight"], 10.0)

    def test_partially_sold_weight_display_separates_original_and_remaining_weight(self):
        harness = CartDisplayHarness([{
            "id": 4,
            "barcode": "R-4",
            "name": "Reserved Ring",
            "item_type": "WEIGHT",
            "status": "Partially_Sold",
            "cart_original_weight": 10.0,
            "cart_max_weight": 6.0,
            "cart_sold_weight": 6.0,
            "cart_line_total": 450.0,
        }])
        self.addCleanup(harness.cart_table.close)

        with patch("ui.widgets.sales.POS.pos_cart_manager.qta.icon", return_value=QIcon()):
            harness.refresh_cart()

        self.assertEqual(harness.cart_table.item(0, 2).text(), "10.00 g")
        sell_button = harness.cart_table.cellWidget(0, 3).layout().itemAt(0).widget()
        self.assertEqual(sell_button.text(), "6.00 g")

    def test_reserved_item_auto_selects_reserved_client_before_cart_add(self):
        class ReservedMessage:
            Information = 1
            AcceptRole = 2
            ActionRole = 3

            def __init__(self, parent=None):
                self._continue = MagicMock()

            def setWindowTitle(self, *_args):
                pass

            def setText(self, *_args):
                pass

            def setIcon(self, *_args):
                pass

            def addButton(self, _text, role):
                button = MagicMock()
                if role == self.AcceptRole:
                    self._continue = button
                return button

            def exec(self):
                return None

            def clickedButton(self):
                return self._continue

        harness = CartLogicHarness()
        harness.load_clients = MagicMock()
        harness.clients_data = [{"id": 7, "name": "Nadia"}]
        harness.manager = MagicMock()

        with patch("ui.widgets.sales.POS.pos_cart_manager.QMessageBox", ReservedMessage):
            harness.add_item_to_cart_logic({
                "id": 14,
                "name": "Reserved Chain",
                "item_type": "WEIGHT",
                "reserved_for_client_id": 7,
                "weight": 10,
                "remaining_weight": 4,
                "metal_cost_per_gram": 100,
                "labor_cost_per_gram": 20,
                "profit_margin": 0,
                "margin_type": "FIXED",
                "status": "Partially_Sold",
                "exact_remaining_debt": 480,
            })

        harness.load_clients.assert_called_once_with(keep_client_id=7, is_reserved_auto=True)
        self.assertEqual(harness.cart_items[0]["reserved_for_client_id"], 7)
        self.assertEqual(harness.cart_items[0]["cart_line_total"], 480.0)
        harness.refresh_cart.assert_called_once_with()

    def test_edit_partially_sold_weight_reprices_from_exact_remaining_debt(self):
        class AcceptedNumpad:
            def __init__(self, *_args, **_kwargs):
                pass

            def exec(self):
                return QDialog.Accepted

            def get_value(self):
                return "3"

        harness = CartLogicHarness()
        harness.cart_items = [{
            "id": 4,
            "item_type": "WEIGHT",
            "status": "Partially_Sold",
            "cart_max_weight": 6.0,
            "cart_sold_weight": 6.0,
            "cart_line_total": 450.0,
            "exact_remaining_debt": 450.0,
        }]

        with patch("ui.tools.virtual_numpad.VirtualNumpad", AcceptedNumpad):
            harness.edit_cart_amount(0)

        self.assertEqual(harness.cart_items[0]["cart_sold_weight"], 3.0)
        self.assertEqual(harness.cart_items[0]["cart_line_total"], 225.0)
        harness.refresh_cart.assert_called_once_with()

    def test_delete_clicked_removes_item_and_refocuses_barcode(self):
        harness = CartLogicHarness()
        harness.cart_items = [{"id": 1}, {"id": 2}]
        harness.inp_barcode = MagicMock()

        harness.on_delete_clicked(0)

        self.assertEqual(harness.cart_items, [{"id": 2}])
        harness.refresh_cart.assert_called_once_with()
        harness.inp_barcode.setFocus.assert_called_once_with()

    def test_clear_cart_confirmation_yes_empties_cart_without_business_side_effects(self):
        harness = CartDisplayHarness([
            {"id": 1, "cart_line_total": 100, "cart_sold_weight": 2},
            {"id": 2, "cart_line_total": 50, "cart_sold_weight": 0},
        ])
        self.addCleanup(harness.cart_table.close)

        with patch("ui.widgets.sales.POS.pos_cart_manager.QMessageBox.question", return_value=QMessageBox.Yes):
            harness.clear_cart_with_confirmation()

        self.assertEqual(harness.cart_items, [])
        self.assertEqual(harness.cart_table.rowCount(), 0)
        harness.inp_barcode.setFocus.assert_called()

    def test_clear_cart_confirmation_no_keeps_cart(self):
        harness = CartDisplayHarness([
            {"id": 1, "cart_line_total": 100, "cart_sold_weight": 2},
        ])
        self.addCleanup(harness.cart_table.close)

        with patch("ui.widgets.sales.POS.pos_cart_manager.QMessageBox.question", return_value=QMessageBox.No):
            harness.clear_cart_with_confirmation()

        self.assertEqual(harness.cart_items, [{"id": 1, "cart_line_total": 100, "cart_sold_weight": 2}])
        harness.inp_barcode.setFocus.assert_called_once_with()


class DiscountLogicHarness(POSDiscountManager):
    def __init__(self, cart_items, mode="NONE"):
        self.cart_items = cart_items
        self.current_discount_mode = mode
        self.discount_percent = 0.0
        self.final_price_val = 0.0
        self.calculated_discount_amount = 0.0
        self.target_price_per_gram = 0.0
        self.fixed_discount_amount = 0.0
        self.lbl_total_raw = MagicMock()
        self.lbl_total_weight = MagicMock()
        self.lbl_avg_price_per_gram = MagicMock()
        self.btn_discount_pct = MagicMock()
        self.btn_discount_value = MagicMock()
        self.lbl_discount_amount_display = MagicMock()
        self.lbl_net_to_pay = MagicMock()
        self.btn_price_per_gram = MagicMock()


class POSDiscountLogicTests(unittest.TestCase):
    def test_percentage_discount_calculates_final_price_and_displayed_net(self):
        harness = DiscountLogicHarness([{"cart_line_total": 200, "cart_sold_weight": 2}], "PERCENT")
        harness.discount_percent = 10
        harness.update_totals()
        self.assertEqual(harness.calculated_discount_amount, 20.0)
        self.assertEqual(harness.final_price_val, 180.0)
        harness.lbl_net_to_pay.setText.assert_called_once_with("180.00 DA")

    def test_price_per_gram_mode_recalculates_discount_from_total_weight(self):
        harness = DiscountLogicHarness([{"cart_line_total": 300, "cart_sold_weight": 2}], "PRICE_PER_GRAM")
        harness.target_price_per_gram = 120
        harness.update_totals()
        self.assertEqual(harness.final_price_val, 240)
        self.assertEqual(harness.calculated_discount_amount, 60)
        self.assertEqual(harness.discount_percent, 20)

    def test_final_price_mode_preserves_fixed_discount_when_cart_grows(self):
        harness = DiscountLogicHarness([{"cart_line_total": 300}], "FINAL_PRICE")
        harness.fixed_discount_amount = 50
        harness.update_totals()
        self.assertEqual(harness.final_price_val, 250)
        harness.cart_items.append({"cart_line_total": 100})
        harness.update_totals()
        self.assertEqual(harness.calculated_discount_amount, 50)
        self.assertEqual(harness.final_price_val, 350)

    def test_empty_cart_resets_all_discount_modes(self):
        harness = DiscountLogicHarness([], "PERCENT")
        harness.discount_percent = 25
        harness.fixed_discount_amount = 10
        harness.update_totals()
        self.assertEqual(harness.current_discount_mode, "NONE")
        self.assertEqual(harness.final_price_val, 0)
        self.assertEqual(harness.calculated_discount_amount, 0)


class ClientLogicHarness(POSClientManager):
    def __init__(self):
        self.manager = SimpleNamespace(
            customers=MagicMock(),
            client_payments=MagicMock(),
        )
        self.manager.client_payments.get_available_deposits.return_value = []
        self.manager.client_payments.get_available_free_versements.return_value = []
        self.clients_data = []
        self.current_client_id = None
        self.btn_select_client = MagicMock()
        self.lbl_client_balance = MagicMock()


class POSClientLogicTests(unittest.TestCase):
    def test_load_clients_selects_walk_in_client_by_name(self):
        harness = ClientLogicHarness()
        harness.manager.customers.get_all_customers_with_balances.return_value = [
            {"id": 6, "name": "Aya"},
            {"id": 1, "name": "Client Passager"},
        ]
        harness.manager.client_payments.get_available_deposits.return_value = []
        harness.load_clients()
        self.assertEqual(harness.current_client_id, 1)
        harness.btn_select_client.setText.assert_called_once_with(" Client Passager")

    def test_selected_client_balance_displays_cash_and_weighted_versements(self):
        harness = ClientLogicHarness()
        harness.clients_data = [{"id": 7, "name": "Nadia"}]
        harness.manager.client_payments.get_available_deposits.return_value = [
            {"remaining_amount": 50, "metal_rate_at_payment": 10},
            {"remaining_amount": 25, "amount": 100, "purchased_weight": 4},
        ]
        harness.set_current_client(7, is_reserved_auto=True)
        balance_text = harness.lbl_client_balance.setText.call_args.args[0]
        self.assertIn("75.00 DA", balance_text)
        self.assertIn("6.000 g", balance_text)
        harness.lbl_client_balance.show.assert_called_once_with()
        harness.btn_select_client.setText.assert_called_once_with(" Nadia (Réservé)")

    def test_selected_client_balance_displays_top_level_free_versements(self):
        harness = ClientLogicHarness()
        harness.clients_data = [{"id": 7, "name": "Nadia"}]
        harness.manager.client_payments.get_available_deposits.return_value = []
        harness.manager.client_payments.get_available_free_versements.return_value = [
            {
                "id": 12,
                "versement_type": "VERSEMENT_LIBRE",
                "remaining_amount": 120,
                "total_amount": 300,
                "available_weight": 1.5,
            }
        ]

        harness.set_current_client(7)

        balance_text = harness.lbl_client_balance.setText.call_args.args[0]
        self.assertIn("120.00 DA", balance_text)
        self.assertIn("1.500 g", balance_text)
        harness.lbl_client_balance.show.assert_called_once_with()

    def test_pos_product_versement_opens_wallet_only_dialog(self):
        harness = ClientLogicHarness()
        harness.current_client_id = 7
        harness.clients_data = [{"id": 7, "name": "Nadia"}]
        harness.cart_items = [{"id": 4}]
        harness.session_info = {"id": 10, "user_id": 4}
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Rejected

        with patch("ui.widgets.sales.advanced_payment_dialog.AdvancedPaymentDialog", return_value=dialog) as dialog_cls:
            harness.open_advanced_payment_dialog()

        self.assertFalse(dialog_cls.call_args.kwargs["allow_cash_payment"])

    def test_pos_product_versement_direct_call_requires_permission(self):
        harness = ClientLogicHarness()
        harness.current_client_id = 7
        harness.clients_data = [{"id": 7, "name": "Nadia"}]
        harness.cart_items = [{"id": 4}]
        harness.session_info = {"id": 10, "user_id": 4}
        harness._has_ui_permission = MagicMock(return_value=False)

        with patch("ui.widgets.sales.POS.pos_client_manager.QMessageBox.warning") as warning, patch(
            "ui.widgets.sales.advanced_payment_dialog.AdvancedPaymentDialog"
        ) as dialog_cls:
            harness.open_advanced_payment_dialog()

        warning.assert_called_once()
        dialog_cls.assert_not_called()

    def test_pos_free_versement_direct_call_requires_permission(self):
        harness = ClientLogicHarness()
        harness.current_client_id = 7
        harness.session_info = {"id": 10, "user_id": 4, "location_id": 2}
        harness._has_ui_permission = MagicMock(return_value=False)

        with patch("ui.widgets.sales.POS.pos_client_manager.QMessageBox.warning") as warning, patch(
            "ui.dialogs.customer_detail_dialog.dialogs.TransactionDialog"
        ) as transaction_dialog:
            harness.add_client_versement()

        warning.assert_called_once()
        transaction_dialog.assert_not_called()
        harness.manager.client_payments.create_free_versement.assert_not_called()

    def test_free_versement_posts_payment_and_cash_entry_atomically(self):
        harness = ClientLogicHarness()
        harness.current_client_id = 7
        harness.session_info = {"id": 10, "user_id": 4, "location_id": 2}
        harness.manager.treasury = MagicMock()
        harness.manager.treasury.get_all_locations.return_value = [{"id": 2}]
        harness.manager.currencies = MagicMock()
        harness.manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]
        harness.manager.cash_box = MagicMock()
        harness.manager.client_payments.create_free_versement.return_value = 81
        harness.set_current_client = MagicMock()
        transaction_dialog = MagicMock()
        transaction_dialog.exec.return_value = True
        transaction_dialog.get_data.return_value = {
            "amount": 100,
            "currency_code": "DZD",
            "currency_id": 1,
            "notes": "Advance",
            "track_weight": False,
            "metal_rate_at_payment": 0,
            "metal_purity_at_payment": 0,
            "purchased_weight": 0,
            "apply_caisse": True,
            "location_id": 2,
        }

        with (
            patch("ui.dialogs.customer_detail_dialog.dialogs.TransactionDialog", return_value=transaction_dialog) as dialog_cls,
            patch("ui.widgets.sales.POS.pos_client_manager.QMessageBox.information"),
        ):
            harness.add_client_versement()

        self.assertFalse(dialog_cls.call_args.kwargs["allow_weight_deposit"])
        kwargs = harness.manager.client_payments.create_free_versement.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 7)
        self.assertEqual(kwargs["currency_id"], 1)
        self.assertEqual(kwargs["cash_transaction"]["session_id"], 10)
        self.assertEqual(kwargs["cash_transaction"]["location_id"], 2)
        harness.manager.client_payments.add_free_deposit.assert_not_called()
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.set_current_client.assert_called_once_with(7)

    def test_pos_free_versement_ignores_weight_payload(self):
        harness = ClientLogicHarness()
        harness.current_client_id = 7
        harness.session_info = {"id": 10, "user_id": 4, "location_id": 2}
        harness.manager.treasury = MagicMock()
        harness.manager.treasury.get_all_locations.return_value = [{"id": 2}]
        harness.manager.currencies = MagicMock()
        harness.manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]
        harness.manager.client_payments.create_free_versement.return_value = 82
        harness.set_current_client = MagicMock()
        transaction_dialog = MagicMock()
        transaction_dialog.exec.return_value = True
        transaction_dialog.get_data.return_value = {
            "amount": 100,
            "currency_code": "DZD",
            "currency_id": 1,
            "notes": "Advance",
            "track_weight": True,
            "metal_rate_at_payment": 500,
            "metal_purity_at_payment": 750,
            "purchased_weight": 0.2,
            "apply_caisse": False,
            "location_id": 2,
        }

        with (
            patch("ui.dialogs.customer_detail_dialog.dialogs.TransactionDialog", return_value=transaction_dialog) as dialog_cls,
            patch("ui.widgets.sales.POS.pos_client_manager.QMessageBox.information"),
        ):
            harness.add_client_versement()

        self.assertFalse(dialog_cls.call_args.kwargs["allow_weight_deposit"])
        kwargs = harness.manager.client_payments.create_free_versement.call_args.kwargs
        self.assertNotIn("metal_rate_at_payment", kwargs)
        self.assertNotIn("metal_purity_at_payment", kwargs)
        self.assertNotIn("purchased_weight", kwargs)
        self.assertNotIn("Poids acquis", kwargs["notes"])

    def test_foreign_amanat_deposit_posts_wallet_and_cash_atomically(self):
        harness = ClientLogicHarness()
        harness.current_client_id = 7
        harness.session_info = {"id": 10, "user_id": 4, "location_id": 2}
        harness.manager.treasury = MagicMock()
        harness.manager.treasury.get_all_locations.return_value = [{"id": 2}]
        harness.manager.currencies = MagicMock()
        harness.manager.currencies.get_all_currencies.return_value = [{"id": 3, "code": "EUR"}]
        harness.manager.cash_box = MagicMock()
        harness.manager.customers.add_amanat_transaction.return_value = 91
        harness.set_current_client = MagicMock()
        transaction_dialog = MagicMock()
        transaction_dialog.exec.return_value = True
        transaction_dialog.get_data.return_value = {
            "amount": 12,
            "currency_code": "EUR",
            "currency_id": 3,
            "notes": "Foreign deposit",
            "apply_caisse": True,
            "location_id": 2,
        }

        with patch("ui.dialogs.customer_detail_dialog.dialogs.TransactionDialog", return_value=transaction_dialog):
            harness.add_client_versement()

        args = harness.manager.customers.add_amanat_transaction.call_args
        self.assertEqual(args.args, (7, "DEPOSIT", 12.0, 3, "Foreign deposit", 4))
        self.assertEqual(args.kwargs["cash_transaction"]["location_id"], 2)
        self.assertEqual(args.kwargs["cash_transaction"]["session_id"], 10)
        harness.manager.cash_box.add_transaction.assert_not_called()
        harness.set_current_client.assert_called_once_with(7)


class SessionLogicHarness(POSSessionManager):
    def __init__(self, is_open):
        self.manager = SimpleNamespace(sessions=MagicMock())
        self.manager.sessions.is_register_open.return_value = is_open
        self.session_info = {"location_id": 2}
        self.request_close = MagicMock()


class POSSessionLogicTests(unittest.TestCase):
    def test_open_register_allows_sale_without_prompting_for_closure(self):
        harness = SessionLogicHarness(True)
        self.assertTrue(harness.verify_session_active())
        harness.request_close.assert_not_called()

    def test_closed_register_blocks_sale_and_requests_closure(self):
        harness = SessionLogicHarness(False)
        with patch("ui.widgets.sales.POS.pos_session_manager.QMessageBox.critical") as critical:
            self.assertFalse(harness.verify_session_active())
        critical.assert_called_once()
        harness.request_close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
