import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from ui.widgets.sales.multi_currency_dialog._payment_calculator import PaymentCalculator
from ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog import MultiCurrencyPaymentDialog
from ui.widgets.sales.POS.pos_checkout_manager import POSCheckoutManager
from ui.widgets.sales.POS.pos_reserved_item_handler import POSReservedItemHandler
from tests.support import FakeConnection, FakeDB, ScriptedCursor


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


class CheckoutLogicHarness(POSCheckoutManager):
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
        self.assertEqual(calls[1].kwargs["source_payment_id"], None)
        self.assertEqual(calls[1].kwargs["amount"], 30.0)
        harness.manager.sales.recalculate_sale_status.assert_called_once_with(5)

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
        harness._apply_versement_to_old_sale(3, item, 30, 14)
        kwargs = harness.manager.sales.process_reserved_item_payment.call_args.kwargs
        self.assertEqual(kwargs["paid_weight"], 3.0)
        self.assertEqual(kwargs["metal_rate"], 10.0)
        self.assertEqual(kwargs["metal_purity_at_payment"], 875.0)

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
        harness._apply_versement_to_old_sale(3, item, 50, 15)
        calls = harness.manager.sales.process_reserved_item_payment.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].kwargs["source_payment_id"], 33)
        self.assertEqual(calls[0].kwargs["paid_weight"], 1.0)
        self.assertEqual(calls[1].kwargs["amount_paid"], 30.0)
        self.assertEqual(calls[1].kwargs["paid_weight"], 1.5)


if __name__ == "__main__":
    unittest.main()
