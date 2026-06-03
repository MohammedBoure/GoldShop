import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtCore import Qt, QRect
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton, QHeaderView

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.sales.multi_currency_dialog._payment_calculator import PaymentCalculator
from ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog import MultiCurrencyPaymentDialog
from ui.widgets.sales.payment_distribution_dialog import PaymentDistributionDialog
from ui.widgets.sales.wallet_source_selection_dialog import WalletSourceSelectionDialog
from ui.widgets.sales.weighted_versement_conversion_dialog import WeightedVersementConversionDialog
from ui.touch_design import TOUCH_BUTTON_HEIGHT


class FakeSpin:
    def __init__(self, value=0.0):
        self._value = value
        self.blockSignals = MagicMock()

    def value(self):
        return self._value

    def setValue(self, value):
        self._value = value


class DistributionTable:
    def __init__(self, row_count):
        self.remaining_labels = [MagicMock() for _ in range(row_count)]
        self.status_items = [MagicMock() for _ in range(row_count)]

    def cellWidget(self, row, column):
        return self.remaining_labels[row]

    def item(self, row, column):
        return self.status_items[row]


class DistributionHarness:
    fill_remaining_for_item = PaymentDistributionDialog.fill_remaining_for_item
    clear_item_allocation = PaymentDistributionDialog.clear_item_allocation
    clear_all = PaymentDistributionDialog.clear_all
    auto_distribute = PaymentDistributionDialog.auto_distribute
    calculate_remaining = PaymentDistributionDialog.calculate_remaining
    validate = PaymentDistributionDialog.validate

    def __init__(self, items, paid, allocations=None):
        self.cart_items = items
        self.total_paid = paid
        allocations = allocations or [0.0 for _ in items]
        self.spinboxes = [FakeSpin(value) for value in allocations]
        self.lbl_remaining = MagicMock()
        self.table = DistributionTable(len(items))
        self.accept = MagicMock()


class PaymentDistributionLogicTests(unittest.TestCase):
    def test_distribution_is_required_only_for_real_partial_payment(self):
        items = [{"cart_line_total": 100}, {"cart_line_total": 50}]

        self.assertTrue(PaymentDistributionDialog.requires_distribution(items, 80))
        self.assertFalse(PaymentDistributionDialog.requires_distribution(items, 150))
        self.assertFalse(PaymentDistributionDialog.requires_distribution(items, 0))
        self.assertFalse(PaymentDistributionDialog.requires_distribution([items[0]], 80))

    def test_fill_remaining_stops_at_selected_item_price(self):
        dialog = DistributionHarness(
            [{"cart_line_total": 50}, {"cart_line_total": 100}],
            paid=100,
            allocations=[20, 10],
        )

        dialog.fill_remaining_for_item(0)

        self.assertEqual(dialog.spinboxes[0].value(), 50)

    def test_auto_distribution_fills_items_in_order(self):
        dialog = DistributionHarness(
            [{"cart_line_total": 100}, {"cart_line_total": 80}],
            paid=120,
        )
        dialog.calculate_remaining = MagicMock()

        dialog.auto_distribute()

        self.assertEqual([spin.value() for spin in dialog.spinboxes], [100, 20])
        dialog.calculate_remaining.assert_called()

    def test_calculate_remaining_reports_weight_debt_and_completed_piece(self):
        dialog = DistributionHarness(
            [
                {"cart_line_total": 100, "item_type": "WEIGHT", "cart_sold_weight": 10},
                {"cart_line_total": 20, "item_type": "PIECE"},
            ],
            paid=70,
            allocations=[50, 20],
        )

        dialog.calculate_remaining()

        dialog.table.remaining_labels[0].setText.assert_called_once_with("5.000 g")
        dialog.table.remaining_labels[1].setText.assert_called_once_with("0 DA")
        self.assertEqual(dialog.table.status_items[0].setText.call_count, 1)
        self.assertEqual(dialog.table.status_items[1].setText.call_count, 1)

    def test_validate_refuses_incomplete_distribution(self):
        dialog = DistributionHarness([{"cart_line_total": 100}], paid=80, allocations=[20])

        with patch("ui.widgets.sales.payment_distribution_dialog.QMessageBox.warning") as warning:
            dialog.validate()

        warning.assert_called_once()
        dialog.accept.assert_not_called()

    def test_validate_records_paid_weight_and_remaining_weight(self):
        items = [
            {"cart_line_total": 100, "item_type": "WEIGHT", "cart_sold_weight": 10},
            {"cart_line_total": 20, "item_type": "PIECE"},
        ]
        dialog = DistributionHarness(items, paid=70, allocations=[50, 20])

        dialog.validate()

        self.assertEqual(items[0]["allocated_payment"], 50)
        self.assertEqual(items[0]["allocated_paid_weight"], 5.0)
        self.assertEqual(items[0]["remaining_weight"], 5.0)
        self.assertEqual(items[1]["allocated_paid_weight"], 0.0)
        dialog.accept.assert_called_once_with()


class PaymentDistributionTouchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_distribution_dialog_exposes_numpad_buttons_for_allocations(self):
        dialog = PaymentDistributionDialog(
            [{"name": "Ring", "cart_line_total": 100, "item_type": "WEIGHT", "cart_sold_weight": 2}],
            total_paid=50,
        )
        self.addCleanup(dialog.close)

        buttons = dialog.findChildren(QPushButton)
        numpad_buttons = [button for button in buttons if button.toolTip() == "Pav\u00e9 num\u00e9rique"]

        self.assertEqual(len(numpad_buttons), 1)
        self.assertGreaterEqual(numpad_buttons[0].minimumHeight(), TOUCH_BUTTON_HEIGHT)


class WeightedConversionLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_item_purity_prefers_valid_field_and_defaults_to_standard_gold(self):
        self.assertEqual(WeightedVersementConversionDialog._item_purity({"purity_value": "875"}), 875.0)
        self.assertEqual(WeightedVersementConversionDialog._item_purity({"purity": "bad"}), 750.0)

    def test_source_purity_is_weight_averaged(self):
        dialog = SimpleNamespace(source_entries=[
            {"source_weight": 2, "source_purity": 750},
            {"source_weight": 1, "source_purity": 900},
            {"source_weight": 0, "source_purity": 999},
        ])

        purity = WeightedVersementConversionDialog._weighted_source_purity(dialog)

        self.assertEqual(purity, 800.0)

    def test_conversions_include_user_adjusted_product_weight(self):
        dialog = SimpleNamespace(
            rows=[{"item_index": 3, "weighted_amount": 50, "source_weight": 2}],
            _spins={0: FakeSpin(1.2346)},
        )

        conversions = WeightedVersementConversionDialog.get_conversions(dialog)

        self.assertEqual(conversions[0]["product_weight"], 1.235)
        self.assertEqual(conversions[0]["item_index"], 3)

    def test_populate_rows_allocates_weighted_amount_between_eligible_items(self):
        class ConversionSpin(FakeSpin):
            def __getattr__(self, _name):
                return lambda *_args, **_kwargs: None

        dialog = SimpleNamespace(
            items=[
                {
                    "name": "Chain", "item_type": "WEIGHT",
                    "allocated_payment": 40, "cart_sold_weight": 5, "metal_purity": 750,
                },
                {
                    "name": "Ring", "item_type": "WEIGHT",
                    "allocated_payment": 60, "cart_sold_weight": 6, "metal_purity": 900,
                },
                {"name": "Box", "item_type": "PIECE", "allocated_payment": 30},
            ],
            weighted_amount=50.0,
            weighted_weight=5.0,
            table=MagicMock(),
            _spins={},
            rows=[],
            _weighted_source_purity=lambda: 750.0,
            _item_purity=WeightedVersementConversionDialog._item_purity,
            _right_item=lambda text: text,
            _center_item=lambda text: text,
        )

        with patch(
            "ui.widgets.sales.weighted_versement_conversion_dialog.QDoubleSpinBox",
            ConversionSpin,
        ):
            WeightedVersementConversionDialog._populate_rows(dialog)

        self.assertEqual(len(dialog.rows), 2)
        self.assertEqual(dialog.rows[0]["weighted_amount"], 20.0)
        self.assertEqual(dialog.rows[1]["weighted_amount"], 30.0)
        self.assertAlmostEqual(dialog._spins[1].value(), 2.5)
        self.assertEqual(dialog.table.insertRow.call_count, 2)

    def test_weighted_conversion_dialog_exposes_touch_numpad_button(self):
        dialog = WeightedVersementConversionDialog(
            items=[{
                "name": "Chain",
                "item_type": "WEIGHT",
                "allocated_payment": 100,
                "cart_sold_weight": 2,
                "metal_purity": 750,
            }],
            weighted_amount=100,
            weighted_weight=1,
            source_entries=[{"source_weight": 1, "source_purity": 750}],
        )
        self.addCleanup(dialog.close)

        buttons = dialog.findChildren(QPushButton)
        numpad_buttons = [button for button in buttons if button.toolTip() == "Pave numerique"]

        self.assertEqual(len(numpad_buttons), 1)
        self.assertEqual(dialog.table.columnCount(), 6)
        self.assertLessEqual(numpad_buttons[0].maximumHeight(), 46)

    def test_weighted_conversion_dialog_fill_row_uses_full_product_weight(self):
        dialog = WeightedVersementConversionDialog(
            items=[{
                "name": "Chain",
                "item_type": "WEIGHT",
                "allocated_payment": 100,
                "cart_sold_weight": 2,
                "metal_purity": 750,
            }],
            weighted_amount=50,
            weighted_weight=0.5,
            source_entries=[{"source_weight": 0.5, "source_purity": 750}],
        )
        self.addCleanup(dialog.close)

        dialog._spins[0].setValue(0.25)
        dialog.fill_row_maximum(0)

        self.assertEqual(dialog._spins[0].value(), 2.0)


class MultiPaymentHarness:
    _deposit_remaining_amount = staticmethod(MultiCurrencyPaymentDialog._deposit_remaining_amount)
    _deposit_weight_for_amount = staticmethod(MultiCurrencyPaymentDialog._deposit_weight_for_amount)
    _wallet_plan_amount = staticmethod(MultiCurrencyPaymentDialog._wallet_plan_amount)
    _build_wallet_usage_plan = MultiCurrencyPaymentDialog._build_wallet_usage_plan
    _current_conversion_key = MultiCurrencyPaymentDialog._current_conversion_key
    _update_summary_strip = MultiCurrencyPaymentDialog._update_summary_strip
    _document_preview = MultiCurrencyPaymentDialog._document_preview
    _update_decision_panel = MultiCurrencyPaymentDialog._update_decision_panel
    _update_wallet_conversion_status = MultiCurrencyPaymentDialog._update_wallet_conversion_status
    _update_weight_label = MultiCurrencyPaymentDialog._update_weight_label
    _update_action_button = MultiCurrencyPaymentDialog._update_action_button
    _prepare_cart_allocations = MultiCurrencyPaymentDialog._prepare_cart_allocations
    _apply_direct_cart_allocation = MultiCurrencyPaymentDialog._apply_direct_cart_allocation
    _prepare_zero_payment_allocations = MultiCurrencyPaymentDialog._prepare_zero_payment_allocations
    _ensure_weighted_wallet_conversion = MultiCurrencyPaymentDialog._ensure_weighted_wallet_conversion
    _confirm_final_payment = MultiCurrencyPaymentDialog._confirm_final_payment
    get_result = MultiCurrencyPaymentDialog.get_result
    calculate_current_state = MultiCurrencyPaymentDialog.calculate_current_state
    use_max_wallet = MultiCurrencyPaymentDialog.use_max_wallet

    def __init__(self):
        self.net_to_pay_base = 100.0
        self.discount_base = 0.0
        self.total_weight = 10.0
        self.total_paid_dzd = 0.0
        self.wallet_used = 0.0
        self.wallet_balance = 0.0
        self.cart_items = []
        self.available_deposits = []
        self.calculator = PaymentCalculator(100, 10, tolerance=10)
        self.is_forced_paid = False
        self.manual_wallet_plan = None
        self.weighted_wallet_plan = None
        self.weighted_wallet_conversions = []
        self._conversion_state_key = None
        self._last_state_is_full = False
        self.lbl_summary_due = MagicMock()
        self.lbl_summary_cash = MagicMock()
        self.lbl_summary_wallet = MagicMock()
        self.lbl_summary_remaining = MagicMock()
        self.lbl_summary_weight = MagicMock()
        self.lbl_decision_title = MagicMock()
        self.lbl_decision_detail = MagicMock()
        self.lbl_payment_sources = MagicMock()
        self.lbl_payment_result = MagicMock()
        self.lbl_wallet_conversion_status = MagicMock()
        self.btn_prepare_weight_conversion = MagicMock()
        self.lbl_weight_info = MagicMock()
        self.btn_main_action = MagicMock()
        self.btn_force_paid = MagicMock()
        self.spin_wallet = FakeSpin()


class MultiCurrencyPaymentDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_geometry_uses_screen_width_and_reserves_keyboard_space(self):
        screen = QRect(0, 0, 1200, 800)

        target = MultiCurrencyPaymentDialog._target_dialog_geometry(screen)

        self.assertEqual(target.width(), 936)
        self.assertEqual(target.y(), 8)
        self.assertEqual(
            screen.height() - (target.y() + target.height()),
            MultiCurrencyPaymentDialog._keyboard_reserved_height(screen.height()),
        )

    def test_dialog_layout_is_scrollable_and_width_oriented(self):
        dialog = MultiCurrencyPaymentDialog(
            net_to_pay_base=1000.0,
            discount_base=0.0,
            currencies=[
                {"id": 1, "code": "DZD", "exchange_rate": 1.0, "is_base": True},
                {"id": 2, "code": "EUR", "exchange_rate": 150.0},
            ],
            manager=SimpleNamespace(currencies=SimpleNamespace(update_exchange_rate=MagicMock())),
            client_id=7,
            cart_items=[{"item_type": "WEIGHT", "cart_sold_weight": 2}],
            available_deposits=[{"remaining_amount": 100, "metal_rate_at_payment": 50}],
        )
        self.addCleanup(dialog.close)

        expected = MultiCurrencyPaymentDialog._target_dialog_geometry(
            QApplication.primaryScreen().availableGeometry()
        )
        self.assertEqual(dialog.width(), expected.width())
        self.assertEqual(dialog.height(), expected.height())
        self.assertTrue(dialog.content_scroll.widgetResizable())
        self.assertEqual(dialog.content_scroll.horizontalScrollBarPolicy(), Qt.ScrollBarAlwaysOff)
        self.assertEqual(dialog.table.verticalHeader().defaultSectionSize(), 58)
        self.assertLessEqual(dialog.layout().itemAt(0).widget().height(), 86)
        self.assertEqual(dialog.table.horizontalHeader().sectionResizeMode(2), QHeaderView.Fixed)
        self.assertEqual(dialog.table.horizontalHeader().sectionResizeMode(4), QHeaderView.Stretch)
        self.assertEqual(dialog.table.columnWidth(2), 230)
        self.assertEqual(dialog.spin_wallet.maximumWidth(), 178)
        bottom_bar = dialog.layout().itemAt(dialog.layout().count() - 1).widget()
        self.assertEqual(bottom_bar.layout().spacing(), 6)
        self.assertEqual(dialog.btn_force_paid.maximumWidth(), 220)
        self.assertEqual(dialog.btn_main_action.maximumWidth(), 300)

    def test_wallet_weight_balance_supports_rate_and_legacy_purchase_ratio(self):
        weight = MultiCurrencyPaymentDialog._wallet_weight_balance([
            {"remaining_amount": 90, "available_weight": 1.5, "metal_rate_at_payment": 0},
            {"remaining_amount": 40, "metal_rate_at_payment": 20},
            {"remaining_amount": 50, "amount": 100, "purchased_weight": 4},
            {"remaining_amount": 10},
        ])

        self.assertEqual(weight, 5.5)

    def test_wallet_plan_consumes_positive_deposits_in_order(self):
        dialog = MultiPaymentHarness()
        dialog.available_deposits = [
            {"id": 0, "remaining_amount": 0, "metal_rate_at_payment": 10},
            {"id": 1, "remaining_amount": 30, "metal_rate_at_payment": 10, "metal_purity_at_payment": 750},
            {"id": 2, "amount": 50, "used_amount": 10},
        ]

        plan = dialog._build_wallet_usage_plan(50)

        self.assertEqual([entry["amount"] for entry in plan["entries"]], [30, 20])
        self.assertEqual(plan["weighted_weight"], 3.0)
        self.assertEqual(plan["weighted_amount"], 30.0)

    def test_wallet_plan_preserves_top_level_free_versement_source(self):
        dialog = MultiPaymentHarness()
        dialog.available_deposits = [
            {
                "id": 55,
                "source_free_versement_id": 12,
                "remaining_amount": 40,
                "metal_rate_at_payment": 20,
            },
        ]

        plan = dialog._build_wallet_usage_plan(25)

        self.assertIsNone(plan["entries"][0]["source_payment_id"])
        self.assertEqual(plan["entries"][0]["source_free_versement_id"], 12)

    def test_wallet_plan_uses_manual_source_selection_when_present(self):
        dialog = MultiPaymentHarness()
        dialog.available_deposits = [
            {"id": 1, "remaining_amount": 5000},
            {"id": 2, "remaining_amount": 5000, "metal_rate_at_payment": 10000},
        ]
        dialog.manual_wallet_plan = {
            "weighted_amount": 5000.0,
            "weighted_weight": 0.5,
            "entries": [
                {"source_payment_id": 1, "amount": 5000.0, "source_weight": 0.0, "is_weighted": False},
                {"source_payment_id": 2, "amount": 5000.0, "source_weight": 0.5, "is_weighted": True},
            ],
        }

        plan = dialog._build_wallet_usage_plan(10000)

        self.assertEqual([entry["source_payment_id"] for entry in plan["entries"]], [1, 2])
        self.assertEqual(plan["weighted_amount"], 5000.0)
        self.assertEqual(plan["weighted_weight"], 0.5)

    def test_wallet_source_selection_dialog_builds_mixed_cash_and_weight_plan(self):
        dialog = WalletSourceSelectionDialog(
            [
                {"id": 1, "remaining_amount": 10000},
                {
                    "id": 2,
                    "source_free_versement_id": 22,
                    "remaining_amount": 10000,
                    "metal_rate_at_payment": 10000,
                    "metal_purity_at_payment": 750,
                },
            ],
            max_amount=10000,
        )
        self.addCleanup(dialog.close)

        dialog.rows[0]["amount_spin"].setValue(5000)
        dialog.rows[1]["weight_spin"].setValue(0.5)

        plan = dialog.get_plan()

        self.assertEqual([entry["amount"] for entry in plan["entries"]], [5000.0, 5000.0])
        self.assertFalse(plan["entries"][0]["is_weighted"])
        self.assertTrue(plan["entries"][1]["is_weighted"])
        self.assertEqual(plan["entries"][1]["source_free_versement_id"], 22)
        self.assertEqual(plan["weighted_weight"], 0.5)

    def test_wallet_source_selection_dialog_uses_explicit_available_weight(self):
        dialog = WalletSourceSelectionDialog(
            [{
                "id": 1,
                "source_free_versement_id": 22,
                "remaining_amount": 5000,
                "available_weight": 1.0,
                "versement_type": "VERSEMENT_LIBRE",
            }],
            max_amount=5000,
        )
        self.addCleanup(dialog.close)

        dialog.rows[0]["weight_spin"].setValue(0.5)
        plan = dialog.get_plan()

        self.assertTrue(plan["entries"][0]["is_weighted"])
        self.assertEqual(plan["entries"][0]["amount"], 2500.0)
        self.assertEqual(plan["entries"][0]["source_weight"], 0.5)
        self.assertEqual(plan["weighted_weight"], 0.5)

    def test_wallet_source_selection_dialog_filters_unavailable_linked_sources(self):
        dialog = WalletSourceSelectionDialog(
            [
                {"id": 1, "remaining_amount": 0},
                {"id": 2, "remaining_amount": 1000, "linked_sale_id": 7},
                {"id": 3, "remaining_amount": 1000, "parent_free_versement_id": 1},
                {"id": 4, "remaining_amount": 1000, "versement_type": "VERSEMENT_PRODUIT"},
                {"id": 5, "remaining_amount": 1000, "versement_type": "VERSEMENT_LIBRE"},
                {"id": 6, "remaining_amount": 1000},
            ],
            max_amount=1000,
        )
        self.addCleanup(dialog.close)

        kept_ids = [row["deposit"]["id"] for row in dialog.rows]

        self.assertEqual(kept_ids, [5, 6])

    def test_wallet_source_selection_dialog_exposes_touch_numpad_buttons(self):
        dialog = WalletSourceSelectionDialog(
            [
                {"id": 1, "remaining_amount": 1000},
                {"id": 2, "remaining_amount": 1000, "metal_rate_at_payment": 1000},
            ],
            max_amount=1000,
        )
        self.addCleanup(dialog.close)

        buttons = dialog.findChildren(QPushButton)
        numpad_buttons = [button for button in buttons if button.toolTip() == "Pave numerique"]

        self.assertEqual(len(numpad_buttons), 4)
        self.assertEqual(dialog.table.columnCount(), 6)
        self.assertLessEqual(numpad_buttons[0].maximumHeight(), 46)

    def test_wallet_source_selection_dialog_fill_row_respects_remaining_limit(self):
        dialog = WalletSourceSelectionDialog(
            [
                {"id": 1, "remaining_amount": 800},
                {"id": 2, "remaining_amount": 800, "metal_rate_at_payment": 100},
            ],
            max_amount=1000,
        )
        self.addCleanup(dialog.close)

        dialog.rows[0]["amount_spin"].setValue(700)
        dialog.fill_row_maximum(1, mode="amount")

        self.assertEqual(dialog.rows[1]["amount_spin"].value(), 300.0)

    def test_wallet_source_selection_dialog_fill_weight_row_sets_linked_amount(self):
        dialog = WalletSourceSelectionDialog(
            [{"id": 1, "remaining_amount": 500, "metal_rate_at_payment": 100}],
            max_amount=300,
        )
        self.addCleanup(dialog.close)

        dialog.fill_row_maximum(0, mode="weight")

        self.assertEqual(dialog.rows[0]["amount_spin"].value(), 300.0)
        self.assertEqual(dialog.rows[0]["weight_spin"].value(), 3.0)

    def test_conversion_key_changes_with_payment_and_cart_assignment(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 20
        dialog.total_paid_dzd = 80
        dialog.cart_items = [{"id": 9, "allocated_payment": 100, "cart_sold_weight": 2, "metal_purity": 750}]

        first = dialog._current_conversion_key()
        dialog.cart_items[0]["allocated_payment"] = 90

        self.assertNotEqual(first, dialog._current_conversion_key())

    def test_summary_displays_remaining_and_weighted_wallet_amount(self):
        dialog = MultiPaymentHarness()
        dialog.available_deposits = [{"remaining_amount": 40, "metal_rate_at_payment": 20}]
        state = dialog.calculator.compute([], wallet_used=40)

        dialog._update_summary_strip(state)

        dialog.lbl_summary_remaining.setText.assert_called_once_with("60.00 DA")
        dialog.lbl_summary_weight.setText.assert_called_once_with("40.00 DA / 2.000 g")

    def test_wallet_conversion_status_clears_state_without_weighted_deposit(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 25
        dialog.available_deposits = [{"remaining_amount": 25}]
        dialog.weighted_wallet_plan = {"old": True}
        dialog.weighted_wallet_conversions = [{"product_weight": 1}]

        dialog._update_wallet_conversion_status()

        dialog.btn_prepare_weight_conversion.hide.assert_called_once_with()
        self.assertIn("Versement libre utilise", dialog.lbl_wallet_conversion_status.setText.call_args.args[0])
        self.assertEqual(dialog.weighted_wallet_conversions, [])
        self.assertIsNone(dialog.weighted_wallet_plan)

    def test_wallet_conversion_status_reuses_prepared_conversion_for_full_payment(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 30
        dialog.total_paid_dzd = 70
        dialog.available_deposits = [{"remaining_amount": 30, "metal_rate_at_payment": 10}]
        dialog._last_state_is_full = True
        dialog.weighted_wallet_conversions = [{"product_weight": 2.25}]
        dialog._conversion_state_key = dialog._current_conversion_key()

        dialog._update_wallet_conversion_status()

        dialog.btn_prepare_weight_conversion.show.assert_called_once_with()
        self.assertIn("2.250", dialog.lbl_wallet_conversion_status.setText.call_args.args[0])
        self.assertIn("Poids lie", dialog.lbl_wallet_conversion_status.setText.call_args.args[0])

    def test_wallet_conversion_status_waits_until_payment_is_complete(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 20
        dialog.available_deposits = [{"remaining_amount": 20, "metal_rate_at_payment": 10}]

        dialog._update_wallet_conversion_status()

        dialog.btn_prepare_weight_conversion.hide.assert_called_once_with()
        self.assertIn("prevu", dialog.lbl_wallet_conversion_status.setText.call_args.args[0])
        self.assertIn("lie aux produits", dialog.lbl_wallet_conversion_status.setText.call_args.args[0])

    def test_decision_panel_announces_facture_or_versement_result(self):
        dialog = MultiPaymentHarness()
        partial = dialog.calculator.compute([], wallet_used=20)
        full = dialog.calculator.compute([{"currency_id": 1, "code": "DZD", "amount": 100, "rate": 1}])

        dialog._update_decision_panel(partial)
        self.assertEqual(dialog.lbl_decision_title.setText.call_args.args[0], "Versement produit")
        self.assertIn("Versement libre", dialog.lbl_payment_sources.setText.call_args.args[0])

        dialog._update_decision_panel(full)
        self.assertEqual(dialog.lbl_decision_title.setText.call_args.args[0], "Facture payee")

    def test_action_button_shows_partial_debt_and_force_payment(self):
        dialog = MultiPaymentHarness()
        state = dialog.calculator.compute([], wallet_used=20)

        dialog._update_weight_label(state)
        dialog._update_action_button(state)

        self.assertIn("8.000", dialog.lbl_weight_info.setText.call_args.args[0])
        self.assertIn("Creer un versement", dialog.btn_main_action.setText.call_args.args[0])
        self.assertIn("8.000", dialog.btn_main_action.setText.call_args.args[0])
        dialog.btn_force_paid.show.assert_called_once_with()

    def test_action_button_handles_change_and_exact_payment(self):
        dialog = MultiPaymentHarness()
        overpaid = dialog.calculator.compute([{"currency_id": 1, "code": "DZD", "amount": 125, "rate": 1}])
        exact = dialog.calculator.compute([{"currency_id": 1, "code": "DZD", "amount": 100, "rate": 1}])

        dialog._update_action_button(overpaid)
        self.assertIn("facture payee", dialog.btn_main_action.setText.call_args.args[0])
        self.assertIn("25.00", dialog.btn_main_action.setText.call_args.args[0])
        dialog._update_action_button(exact)

        self.assertEqual(dialog.btn_main_action.setText.call_args.args[0], "Confirmer la facture payee")
        self.assertEqual(dialog.btn_force_paid.hide.call_count, 2)

    def test_calculate_current_state_caches_payments_and_updates_equivalents(self):
        dialog = MultiPaymentHarness()
        dialog._read_currency_rows = lambda: [
            {"currency_id": 1, "code": "DZD", "amount": 50, "rate": 1},
            {"currency_id": 2, "code": "EUR", "amount": 0, "rate": 100},
        ]
        dialog._current_wallet_used = lambda: 25
        labels = [MagicMock(), MagicMock()]
        dialog.table = MagicMock()
        dialog.table.cellWidget.side_effect = lambda row, column: labels[row]
        dialog._update_weight_label = MagicMock()
        dialog._update_summary_strip = MagicMock()
        dialog._update_wallet_conversion_status = MagicMock()
        dialog._update_action_button = MagicMock()

        total = dialog.calculate_current_state()

        self.assertEqual(total, 75.0)
        self.assertEqual(dialog.payments[1]["amount"], 50.0)
        self.assertEqual(dialog.payments[1]["code"], "DZD")
        self.assertEqual(dialog.wallet_used, 25.0)
        labels[0].setText.assert_called_once_with("50.00")
        labels[1].setText.assert_called_once_with("0.00")

    def test_completed_cart_allocation_sets_full_paid_weight(self):
        dialog = MultiPaymentHarness()
        dialog.cart_items = [
            {"item_type": "WEIGHT", "cart_line_total": 80, "cart_sold_weight": 4},
            {"item_type": "PIECE", "cart_line_total": 20},
        ]

        with patch("ui.widgets.sales.payment_distribution_dialog.PaymentDistributionDialog") as distribution:
            result = dialog._prepare_cart_allocations(95, 0, remaining=5)

        self.assertTrue(result)
        distribution.assert_not_called()
        self.assertEqual(dialog.cart_items[0]["allocated_paid_weight"], 4.0)
        self.assertEqual(dialog.cart_items[1]["allocated_paid_weight"], 0.0)

    def test_single_item_partial_payment_allocates_without_distribution_dialog(self):
        dialog = MultiPaymentHarness()
        dialog.cart_items = [{
            "cart_line_total": 100,
            "item_type": "WEIGHT",
            "cart_sold_weight": 5,
        }]

        with patch("ui.widgets.sales.payment_distribution_dialog.PaymentDistributionDialog") as distribution:
            distribution.requires_distribution.return_value = False
            result = dialog._prepare_cart_allocations(40, 0, remaining=60)

        self.assertTrue(result)
        distribution.assert_not_called()
        self.assertEqual(dialog.cart_items[0]["allocated_payment"], 40)
        self.assertEqual(dialog.cart_items[0]["allocated_paid_weight"], 2.0)
        self.assertEqual(dialog.cart_items[0]["remaining_weight"], 3.0)

    def test_zero_payment_does_not_open_distribution_dialog(self):
        dialog = MultiPaymentHarness()
        dialog.cart_items = [{"cart_line_total": 100, "item_type": "WEIGHT", "cart_sold_weight": 3}]

        with patch("ui.widgets.sales.payment_distribution_dialog.PaymentDistributionDialog") as distribution:
            distribution.requires_distribution.return_value = False
            result = dialog._prepare_cart_allocations(0, 0, remaining=100)

        self.assertTrue(result)
        distribution.assert_not_called()
        self.assertEqual(dialog.cart_items[0]["allocated_payment"], 0.0)
        self.assertEqual(dialog.cart_items[0]["remaining_weight"], 3.0)

    def test_cancelled_partial_distribution_restores_original_cart_prices(self):
        dialog = MultiPaymentHarness()
        dialog.net_to_pay_base = 90
        dialog.discount_base = 10
        dialog.cart_items = [{"cart_line_total": 100, "item_type": "WEIGHT", "cart_sold_weight": 3}]

        with patch(
            "ui.widgets.sales.payment_distribution_dialog.PaymentDistributionDialog"
        ) as distribution:
            distribution.requires_distribution.return_value = True
            distribution.return_value.exec.return_value = QDialog.Rejected
            result = dialog._prepare_cart_allocations(30, 0, remaining=60)

        self.assertFalse(result)
        self.assertEqual(dialog.cart_items[0]["cart_line_total"], 100)
        self.assertEqual(distribution.call_args.args[0][0]["cart_line_total"], 100)

    def test_weighted_conversion_requires_an_eligible_weight_item(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 20
        dialog.available_deposits = [{"remaining_amount": 20, "metal_rate_at_payment": 10}]
        dialog.cart_items = [{"item_type": "PIECE", "allocated_payment": 20}]

        with patch(
            "ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog.QMessageBox.warning"
        ) as warning:
            result = dialog._ensure_weighted_wallet_conversion()

        self.assertFalse(result)
        warning.assert_called_once()

    def test_cash_only_wallet_skips_conversion_dialog(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 20
        dialog.available_deposits = [{"remaining_amount": 20}]

        self.assertTrue(dialog._ensure_weighted_wallet_conversion())
        self.assertEqual(dialog.weighted_wallet_conversions, [])

    def test_weighted_conversion_records_accepted_dialog_result(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_used = 20
        dialog.available_deposits = [{"id": 4, "remaining_amount": 20, "metal_rate_at_payment": 10}]
        dialog.cart_items = [{
            "id": 1, "item_type": "WEIGHT", "allocated_payment": 20, "cart_sold_weight": 2,
        }]

        with patch(
            "ui.widgets.sales.weighted_versement_conversion_dialog.WeightedVersementConversionDialog"
        ) as conversion:
            conversion.return_value.exec.return_value = QDialog.Accepted
            conversion.return_value.get_conversions.return_value = [{"product_weight": 1.8}]
            result = dialog._ensure_weighted_wallet_conversion()

        self.assertTrue(result)
        self.assertEqual(dialog.weighted_wallet_conversions, [{"product_weight": 1.8}])
        self.assertIsNotNone(dialog._conversion_state_key)

    def test_rejected_confirmation_resets_forced_payment(self):
        dialog = MultiPaymentHarness()
        dialog.is_forced_paid = True

        with patch(
            "ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog.QMessageBox.question",
            return_value=QMessageBox.No,
        ):
            result = dialog._confirm_final_payment(extra_discount=5)

        self.assertFalse(result)
        self.assertFalse(dialog.is_forced_paid)

    def test_full_confirmation_uses_facture_language_without_versement(self):
        dialog = MultiPaymentHarness()
        dialog.total_paid_dzd = 100
        dialog.wallet_used = 0

        with patch(
            "ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            result = dialog._confirm_final_payment(extra_discount=0)

        self.assertTrue(result)
        title = question.call_args.args[1]
        message = question.call_args.args[2]
        self.assertIn("facture payee", title.lower())
        self.assertNotIn("versement", f"{title}\n{message}".lower())

    def test_partial_confirmation_announces_product_versement_and_wallet_exit(self):
        dialog = MultiPaymentHarness()
        dialog.total_paid_dzd = 40
        dialog.wallet_used = 10

        with patch(
            "ui.widgets.sales.multi_currency_dialog.multi_currency_payment_dialog.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            result = dialog._confirm_final_payment(extra_discount=0)

        self.assertTrue(result)
        title = question.call_args.args[1]
        message = question.call_args.args[2]
        self.assertIn("Creer un versement", title)
        self.assertIn("creera un versement", message)
        self.assertIn("sortira du solde libre", message)

    def test_get_result_returns_current_calculation_only(self):
        dialog = MultiPaymentHarness()
        dialog._read_currency_rows = lambda: [
            {"currency_id": 1, "code": "DZD", "amount": 70, "rate": 1},
        ]
        dialog._current_wallet_used = lambda: 20
        label = MagicMock()
        dialog.table = MagicMock()
        dialog.table.cellWidget.return_value = label
        dialog._update_weight_label = MagicMock()
        dialog._update_summary_strip = MagicMock()
        dialog._update_wallet_conversion_status = MagicMock()
        dialog._update_action_button = MagicMock()

        payments, total_paid, extra_discount, wallet_used = dialog.get_result()

        self.assertEqual(payments[1]["amount"], 70.0)
        self.assertEqual(total_paid, 70.0)
        self.assertEqual(extra_discount, 0.0)
        self.assertEqual(wallet_used, 20.0)

    def test_use_max_wallet_does_not_exceed_sale_total(self):
        dialog = MultiPaymentHarness()
        dialog.wallet_balance = 140

        dialog.use_max_wallet()

        self.assertEqual(dialog.spin_wallet.value(), 100.0)


if __name__ == "__main__":
    unittest.main()
