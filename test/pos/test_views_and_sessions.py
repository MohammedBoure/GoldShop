import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QMessageBox, QPushButton,
    QSizePolicy, QWidget,
)

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.widgets.sales.POS.pos_interface_widget import POSInterfaceWidget
from ui.widgets.sales.POS.pos_inventory_loader import POSInventoryLoader
from ui.widgets.sales.POS.pos_session_manager import POSSessionManager
from ui.widgets.sales.POS.pos_ui_builder import POSUIBuilder
from ui.touch_design import TOUCH_BUTTON_HEIGHT, TOUCH_TABLE_ROW_HEIGHT
from ui.widgets.sales.advanced_payment_dialog import AdvancedPaymentDialog
from ui.widgets.sales.sales_view import SalesView
from ui.widgets.sales.session_startwidget import SessionStartWidget
from ui.widgets.sales.weight_filter_dialog import WeightFilterDialog


def value_widget(value=0.0):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


def combo_widget(data=None, text=""):
    widget = MagicMock()
    widget.currentData.return_value = data
    widget.currentText.return_value = text
    return widget


class TableStore:
    def __init__(self):
        self.items = {}

    def setItem(self, row, column, item):
        self.items[(row, column)] = item

    def item(self, row, column):
        return self.items.get((row, column))


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)


class SalesViewWorkflowTests(unittest.TestCase):
    def test_active_session_routes_directly_into_pos(self):
        sessions = MagicMock()
        sessions.get_active_session_by_user.return_value = {
            "id": 9, "location_id": 2, "location_name": "Counter"
        }
        view = SimpleNamespace(
            manager=SimpleNamespace(sessions=sessions),
            current_user={"id": 5},
            on_start=MagicMock(),
        )

        SalesView.check_session(view)

        view.on_start.assert_called_once_with(9, 2, "Counter")

    def test_no_session_reuses_start_screen_and_refreshes_registers(self):
        start_widget = SimpleNamespace(refresh_data=MagicMock())
        view = SimpleNamespace(
            manager=SimpleNamespace(
                sessions=SimpleNamespace(get_active_session_by_user=lambda _user_id: None)
            ),
            current_user={"id": 5},
            _ensure_start_widget=lambda: (start_widget, False),
            stack=MagicMock(),
        )

        SalesView.check_session(view)

        view.stack.setCurrentWidget.assert_called_once_with(start_widget)
        start_widget.refresh_data.assert_called_once_with()

    def test_starting_session_replaces_previous_pos_and_passes_user_context(self):
        previous = MagicMock()
        replacement = MagicMock()
        view = SimpleNamespace(
            pos_widget=previous,
            manager=MagicMock(),
            current_user={"id": 7},
            on_close=MagicMock(),
            stack=MagicMock(),
        )

        with patch(
            "ui.widgets.sales.POS.pos_interface_widget.POSInterfaceWidget",
            return_value=replacement,
        ) as widget_type:
            SalesView.on_start(view, 10, 4, "Front")

        previous.deleteLater.assert_called_once_with()
        info = widget_type.call_args.args[1]
        self.assertEqual(info, {
            "id": 10, "location_id": 4, "location_name": "Front", "user_id": 7
        })
        view.stack.setCurrentWidget.assert_called_once_with(replacement)

    def test_successful_close_uses_default_counts_and_returns_to_start_screen(self):
        pos_widget = MagicMock()
        start_widget = SimpleNamespace(refresh_data=MagicMock())
        sessions = MagicMock()
        sessions.close_session_multi_currency.return_value = True
        view = SimpleNamespace(
            manager=SimpleNamespace(sessions=sessions),
            current_user={"id": 8},
            pos_widget=pos_widget,
            stack=MagicMock(),
            _ensure_start_widget=lambda: (start_widget, False),
        )

        SalesView.on_close(view, 20)

        sessions.close_session_multi_currency.assert_called_once_with(20, 8, {1: 0.0}, "")
        pos_widget.deleteLater.assert_called_once_with()
        self.assertIsNone(view.pos_widget)
        start_widget.refresh_data.assert_called_once_with()

    def test_failed_close_keeps_pos_open_and_warns_user(self):
        pos_widget = MagicMock()
        sessions = MagicMock()
        sessions.close_session_multi_currency.return_value = False
        view = SimpleNamespace(
            manager=SimpleNamespace(sessions=sessions),
            current_user={"id": 8},
            pos_widget=pos_widget,
        )

        with patch("ui.widgets.sales.sales_view.QMessageBox.warning") as warning:
            SalesView.on_close(view, 20, {1: 75.0}, "counted")

        warning.assert_called_once()
        self.assertIs(view.pos_widget, pos_widget)
        pos_widget.deleteLater.assert_not_called()

    def test_refresh_visible_pos_focuses_barcode_then_refreshes_cache(self):
        pos_widget = SimpleNamespace(inp_barcode=MagicMock(), load_inventory_cache=MagicMock())
        view = SimpleNamespace(
            pos_widget=pos_widget,
            stack=SimpleNamespace(currentWidget=lambda: pos_widget),
            _refresh_product_search=MagicMock(),
        )

        with patch("ui.widgets.sales.sales_view.QTimer.singleShot") as single_shot:
            SalesView.refresh_data(view)

        pos_widget.inp_barcode.setFocus.assert_called_once_with()
        single_shot.assert_called_once_with(0, view._refresh_product_search)


class POSInterfaceWorkflowTests(QtWidgetTestCase):
    def test_constructor_initializes_pos_state_before_building_ui(self):
        callback = MagicMock()
        with patch.object(POSInterfaceWidget, "init_ui") as init_ui:
            widget = POSInterfaceWidget(MagicMock(), {"location_id": 3}, callback)
        self.addCleanup(widget.close)

        self.assertEqual(widget.cart_items, [])
        self.assertEqual(widget.current_discount_mode, "NONE")
        self.assertEqual(widget.current_client_id, 1)
        self.assertIs(widget.on_close_session, callback)
        init_ui.assert_called_once_with()

    def test_quick_add_accept_refreshes_inventory_and_puts_new_item_in_cart(self):
        inventory = MagicMock()
        inventory.get_item_by_id.return_value = {"id": 17, "name": "Ring"}
        view = SimpleNamespace(
            manager=SimpleNamespace(inventory=inventory),
            session_info={"location_id": 6},
            load_inventory_cache=MagicMock(),
            add_item_to_cart_logic=MagicMock(),
        )

        with patch("ui.dialogs.quick_add_product.QuickAddProductDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.added_item_id = 17
            POSInterfaceWidget.open_quick_add_product(view)

        self.assertEqual(dialog_type.return_value.session_location_id, 6)
        view.load_inventory_cache.assert_called_once_with()
        inventory.get_item_by_id.assert_called_once_with(17)
        view.add_item_to_cart_logic.assert_called_once_with({"id": 17, "name": "Ring"})

    def test_cancelled_quick_add_does_not_refresh_or_modify_cart(self):
        view = SimpleNamespace(
            manager=SimpleNamespace(inventory=MagicMock()),
            session_info={"location_id": 6},
            load_inventory_cache=MagicMock(),
            add_item_to_cart_logic=MagicMock(),
        )

        with patch("ui.dialogs.quick_add_product.QuickAddProductDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Rejected
            POSInterfaceWidget.open_quick_add_product(view)

        view.load_inventory_cache.assert_not_called()
        view.add_item_to_cart_logic.assert_not_called()


class POSUIBuilderTests(QtWidgetTestCase):
    def test_builder_exposes_payment_controls_and_defers_inventory_load(self):
        host = QWidget()
        self.addCleanup(host.close)
        host.session_info = {"location_name": "Main"}
        callback_names = (
            "refresh_data", "open_quick_add_product", "perform_audit", "open_daily_sales",
            "request_close", "open_client_selection_dialog", "add_client_versement",
            "open_advanced_payment_dialog", "on_barcode_entered", "on_text_changed_auto_add",
            "on_completer_activated", "open_numpad_for_barcode", "open_weight_filter",
            "clear_cart_with_confirmation", "quick_checkout_dzd", "checkout",
            "open_numpad_for_discount_pct", "open_numpad_for_price_per_gram",
            "open_numpad_for_final_price", "load_inventory_cache",
        )
        for name in callback_names:
            setattr(host, name, MagicMock())

        with patch("ui.widgets.sales.POS.pos_ui_builder.QTimer.singleShot") as single_shot:
            POSUIBuilder.init_ui(host)

        self.assertEqual(host.cart_table.columnCount(), 6)
        self.assertGreaterEqual(host.cart_table.verticalHeader().defaultSectionSize(), TOUCH_TABLE_ROW_HEIGHT)
        self.assertGreaterEqual(host.btn_direct_checkout.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(host.btn_multi_checkout.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertEqual(host.btn_direct_checkout.text(), "")
        self.assertEqual(host.btn_multi_checkout.text(), "")
        self.assertEqual(host.btn_direct_checkout.toolTip(), "Paiement rapide DZD")
        self.assertEqual(host.btn_multi_checkout.toolTip(), "Paiement multi-devises")
        self.assertIsInstance(host.payment_bottom_frame.layout(), QHBoxLayout)
        self.assertIsInstance(host.btn_direct_checkout.parentWidget().layout(), QHBoxLayout)
        self.assertEqual(host.payment_actions_frame.objectName(), "pos_payment_actions")
        self.assertEqual(host.checkout_buttons_frame.objectName(), "pos_checkout_buttons")
        self.assertEqual(host.checkout_buttons_frame.layout().count(), 2)
        self.assertEqual(host.checkout_buttons_frame.layout().spacing(), 8)
        self.assertEqual(host.checkout_buttons_frame.layout().contentsMargins().top(), 0)
        self.assertEqual(host.checkout_buttons_frame.layout().contentsMargins().bottom(), 0)
        self.assertIs(host.checkout_buttons_frame.layout().itemAt(0).widget(), host.btn_direct_checkout)
        self.assertIs(host.checkout_buttons_frame.layout().itemAt(1).widget(), host.btn_multi_checkout)
        self.assertGreater(host.checkout_buttons_frame.width(), host.btn_direct_checkout.width())
        self.assertEqual(host.checkout_buttons_frame.height(), host.btn_direct_checkout.height())
        self.assertEqual(host.payment_bottom_frame.layout().contentsMargins().left(), 6)
        self.assertEqual(host.payment_bottom_frame.layout().contentsMargins().bottom(), 8)
        self.assertIs(host.payment_bottom_frame.layout().itemAt(0).widget(), host.totals_box)
        self.assertIs(host.payment_bottom_frame.layout().itemAt(1).widget(), host.payment_actions_frame)
        self.assertEqual(host.btn_direct_checkout.width(), 118)
        self.assertEqual(host.btn_direct_checkout.height(), 76)
        self.assertEqual(host.btn_direct_checkout.iconSize().width(), 36)
        self.assertGreater(host.btn_direct_checkout.width(), host.btn_direct_checkout.height())
        self.assertEqual(host.btn_direct_checkout.size(), host.btn_multi_checkout.size())
        self.assertEqual(host.btn_direct_checkout.sizePolicy().verticalPolicy(), QSizePolicy.Fixed)
        self.assertEqual(host.btn_multi_checkout.sizePolicy().verticalPolicy(), QSizePolicy.Fixed)
        self.assertGreaterEqual(host.btn_discount_pct.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(host.btn_price_per_gram.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(host.btn_discount_value.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        top_actions = [
            button for button in host.findChildren(QPushButton)
            if button.objectName().startswith("btn_pos_top_")
        ]
        self.assertEqual(len(top_actions), 5)
        self.assertTrue(all(button.text() == "" for button in top_actions))
        self.assertIn("Actualiser", {button.toolTip().split()[0] for button in top_actions})
        self.assertEqual(host.btn_add_versement.text(), "")
        self.assertEqual(host.btn_advanced_payment.text(), "")
        self.assertEqual(host.btn_add_versement.toolTip(), "Versement libre")
        self.assertEqual(host.btn_advanced_payment.toolTip(), "Versement produit")
        self.assertEqual(host.btn_add_versement.property("permission_key"), "act_versement_add")
        self.assertEqual(host.btn_advanced_payment.property("permission_key"), "act_versement_add")
        host.btn_add_versement.click()
        host.add_client_versement.assert_called_once_with()
        single_shot.assert_called_once_with(0, host.load_inventory_cache)

    def test_builder_disables_pos_versement_buttons_without_permission(self):
        host = QWidget()
        self.addCleanup(host.close)
        host.session_info = {"location_name": "Main"}
        callback_names = (
            "refresh_data", "open_quick_add_product", "perform_audit", "open_daily_sales",
            "request_close", "open_client_selection_dialog", "add_client_versement",
            "open_advanced_payment_dialog", "on_barcode_entered", "on_text_changed_auto_add",
            "on_completer_activated", "open_numpad_for_barcode", "open_weight_filter",
            "clear_cart_with_confirmation", "quick_checkout_dzd", "checkout",
            "open_numpad_for_discount_pct", "open_numpad_for_price_per_gram",
            "open_numpad_for_final_price", "load_inventory_cache",
        )
        for name in callback_names:
            setattr(host, name, MagicMock())
        host._has_ui_permission = lambda key: key != "act_versement_add"

        with patch("ui.widgets.sales.POS.pos_ui_builder.QTimer.singleShot"):
            POSUIBuilder.init_ui(host)

        self.assertFalse(host.btn_add_versement.isEnabled())
        self.assertFalse(host.btn_advanced_payment.isEnabled())
        self.assertIn("Acces refuse", host.btn_add_versement.toolTip())
        host.btn_add_versement.click()
        host.btn_advanced_payment.click()
        host.add_client_versement.assert_not_called()
        host.open_advanced_payment_dialog.assert_not_called()


class SessionStartWorkflowTests(unittest.TestCase):
    def test_register_change_loads_finance_balance_and_updates_opening_amount(self):
        view = SimpleNamespace(
            combo_registers=combo_widget(data=4),
            manager=SimpleNamespace(
                cash_box=SimpleNamespace(get_balance=MagicMock(return_value=175.5))
            ),
            lbl_real_balance=MagicMock(),
            spin_opening=MagicMock(),
            real_finance_balance=0.0,
            check_discrepancy=MagicMock(),
        )

        SessionStartWidget.on_register_changed(view)

        self.assertEqual(view.real_finance_balance, 175.5)
        view.lbl_real_balance.setText.assert_called_once_with("175.50 DZD")
        view.spin_opening.setValue.assert_called_once_with(175.5)
        view.check_discrepancy.assert_called_once_with()

    def test_open_session_declined_shortage_does_not_write_session(self):
        manager = SimpleNamespace(sessions=MagicMock())
        view = SimpleNamespace(
            combo_registers=combo_widget(data=2, text="Register"),
            spin_opening=value_widget(80),
            inp_note=SimpleNamespace(text=lambda: "short"),
            current_user={"id": 5},
            real_finance_balance=100,
            manager=manager,
            close_keyboard=MagicMock(),
            on_session_started=MagicMock(),
        )

        with patch(
            "ui.widgets.sales.session_startwidget.QMessageBox.warning",
            return_value=QMessageBox.No,
        ):
            SessionStartWidget.open_session(view)

        manager.sessions.open_session.assert_not_called()
        view.close_keyboard.assert_called_once_with()

    def test_open_session_passes_register_amount_note_and_callback(self):
        manager = SimpleNamespace(sessions=MagicMock())
        manager.sessions.open_session.return_value = 33
        view = SimpleNamespace(
            combo_registers=combo_widget(data=2, text="Register A"),
            spin_opening=value_widget(100),
            inp_note=SimpleNamespace(text=lambda: " start "),
            current_user={"id": 5},
            real_finance_balance=100,
            manager=manager,
            close_keyboard=MagicMock(),
            on_session_started=MagicMock(),
        )

        SessionStartWidget.open_session(view)

        manager.sessions.open_session.assert_called_once_with(2, 5, 100, "start")
        view.close_keyboard.assert_called_once_with()
        view.on_session_started.assert_called_once_with(33, 2, "Register A")


class POSSupportingDialogTests(QtWidgetTestCase):
    def test_weight_filter_clear_marks_dialog_as_reset(self):
        dialog = WeightFilterDialog(2, 7)
        self.addCleanup(dialog.close)

        dialog.clear_filter()

        self.assertTrue(dialog.cleared)
        self.assertEqual(dialog.val_min, 2.0)
        self.assertEqual(dialog.val_max, 7.0)

    def test_inventory_weight_filter_applies_selected_range_and_reloads_cache(self):
        view = SimpleNamespace(
            filter_min_weight=None,
            filter_max_weight=None,
            btn_weight_filter=MagicMock(),
            load_inventory_cache=MagicMock(),
            inp_barcode=MagicMock(),
        )

        with patch("ui.widgets.sales.weight_filter_dialog.WeightFilterDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.cleared = False
            dialog_type.return_value.val_min = 1.25
            dialog_type.return_value.val_max = 4.50
            POSInventoryLoader.open_weight_filter(view)

        self.assertEqual(view.filter_min_weight, 1.25)
        self.assertEqual(view.filter_max_weight, 4.50)
        view.load_inventory_cache.assert_called_once_with()
        self.assertIn("#e67e22", view.btn_weight_filter.setStyleSheet.call_args.args[0])

    def test_reset_weight_filter_removes_bounds_and_reloads_cache(self):
        view = SimpleNamespace(
            filter_min_weight=1.0,
            filter_max_weight=4.0,
            btn_weight_filter=MagicMock(),
            load_inventory_cache=MagicMock(),
            inp_barcode=MagicMock(),
        )

        with patch("ui.widgets.sales.weight_filter_dialog.WeightFilterDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.cleared = True
            POSInventoryLoader.open_weight_filter(view)

        self.assertIsNone(view.filter_min_weight)
        self.assertIsNone(view.filter_max_weight)
        view.load_inventory_cache.assert_called_once_with()
        self.assertIn("#7f8c8d", view.btn_weight_filter.setStyleSheet.call_args.args[0])

    def test_daily_sales_closure_refreshes_pos_inventory(self):
        view = SimpleNamespace(manager=MagicMock(), load_inventory_cache=MagicMock())

        with patch("ui.widgets.sales.sales.DailySalesDialog") as dialog_type:
            POSSessionManager.open_daily_sales(view)

        dialog_type.return_value.exec.assert_called_once_with()
        view.load_inventory_cache.assert_called_once_with()

    def test_close_session_dialog_passes_counted_values_to_sales_view(self):
        callback = MagicMock()
        manager = SimpleNamespace(users=MagicMock())
        manager.users.get_user_by_id.return_value = {"role": "Admin"}
        view = SimpleNamespace(
            manager=manager,
            session_info={"id": 11, "user_id": 4},
            on_close_session=callback,
        )

        with patch("ui.dialogs.close_session.CloseSessionDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = True
            dialog_type.return_value.get_data.return_value = ({1: 125.0}, "closed")
            POSSessionManager.request_close(view)

        callback.assert_called_once_with(11, {1: 125.0}, "closed")


class AdvancedPaymentHarness:
    update_table_and_calculations = AdvancedPaymentDialog.update_table_and_calculations
    handle_save = AdvancedPaymentDialog.handle_save
    _wallet_used = AdvancedPaymentDialog._wallet_used
    _cash_paid = AdvancedPaymentDialog._cash_paid
    _wallet_usage_plan = AdvancedPaymentDialog._wallet_usage_plan
    _wallet_plan_amount = staticmethod(AdvancedPaymentDialog._wallet_plan_amount)
    _wallet_plan_weight = staticmethod(AdvancedPaymentDialog._wallet_plan_weight)

    def __init__(self):
        self.cart_items = [{
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "metal_type_id": 1,
            "cart_sold_weight": 2.0,
            "labor_cost_per_gram": 10,
            "profit_margin": 0,
            "margin_type": "FIXED",
        }]
        self.metal_purities = {1: 750.0}
        self.active_discount_mode = "PCT"
        self.combo_ref_metal = combo_widget(data=750.0)
        self.spin_ref_price = value_widget(100.0)
        self.spin_total_paid = value_widget(90.0)
        self.allow_cash_payment = True
        self.spin_discount_pct = value_widget(10.0)
        self.spin_discount_value = value_widget(0.0)
        self.spin_final_price = value_widget(0.0)
        self.table = TableStore()
        self.lbl_total_brut = MagicMock()
        self.lbl_total_net = MagicMock()
        self.lbl_total_w_paid = MagicMock()


class AdvancedPaymentSaveHarness:
    handle_save = AdvancedPaymentDialog.handle_save
    _wallet_used = AdvancedPaymentDialog._wallet_used
    _cash_paid = AdvancedPaymentDialog._cash_paid
    _deposit_remaining_amount = staticmethod(AdvancedPaymentDialog._deposit_remaining_amount)
    _deposit_weight_for_amount = staticmethod(AdvancedPaymentDialog._deposit_weight_for_amount)
    _wallet_plan_amount = staticmethod(AdvancedPaymentDialog._wallet_plan_amount)
    _wallet_plan_weight = staticmethod(AdvancedPaymentDialog._wallet_plan_weight)
    _wallet_usage_plan = AdvancedPaymentDialog._wallet_usage_plan
    _build_wallet_usage_plan = AdvancedPaymentDialog._build_wallet_usage_plan
    _confirm_weighted_wallet_conversion = AdvancedPaymentDialog._confirm_weighted_wallet_conversion
    _apply_weighted_wallet_conversion_result = AdvancedPaymentDialog._apply_weighted_wallet_conversion_result
    _assign_weighted_wallet_sources = AdvancedPaymentDialog._assign_weighted_wallet_sources
    _positive_source_payment_id = staticmethod(AdvancedPaymentDialog._positive_source_payment_id)
    _positive_source_free_versement_id = staticmethod(AdvancedPaymentDialog._positive_source_free_versement_id)
    _converted_wallet_source_amounts = AdvancedPaymentDialog._converted_wallet_source_amounts
    _converted_free_versement_amounts = AdvancedPaymentDialog._converted_free_versement_amounts
    _item_weight_for_payment_amount = staticmethod(AdvancedPaymentDialog._item_weight_for_payment_amount)
    _assign_wallet_sources_to_items = AdvancedPaymentDialog._assign_wallet_sources_to_items
    _item_wallet_amount = staticmethod(AdvancedPaymentDialog._item_wallet_amount)
    _item_wallet_paid_weight = staticmethod(AdvancedPaymentDialog._item_wallet_paid_weight)
    _item_cash_amount = AdvancedPaymentDialog._item_cash_amount
    _record_versement_cash_payments = AdvancedPaymentDialog._record_versement_cash_payments
    _record_versement_wallet_payments = AdvancedPaymentDialog._record_versement_wallet_payments
    _consume_wallet = AdvancedPaymentDialog._consume_wallet
    _item_purity = staticmethod(AdvancedPaymentDialog._item_purity)
    _line_net_for_item = AdvancedPaymentDialog._line_net_for_item
    _item_total_weight = AdvancedPaymentDialog._item_total_weight
    _payments_dict_for_cash = AdvancedPaymentDialog._payments_dict_for_cash
    _advanced_versement_item_payload = AdvancedPaymentDialog._advanced_versement_item_payload
    _create_product_versement_for_available_item = AdvancedPaymentDialog._create_product_versement_for_available_item
    _lookup_latest_client_payment_id = AdvancedPaymentDialog._lookup_latest_client_payment_id
    _lookup_latest_versement_payment_id = AdvancedPaymentDialog._lookup_latest_versement_payment_id
    _apply_historic_dates = AdvancedPaymentDialog._apply_historic_dates
    _record_reserved_product_payment = AdvancedPaymentDialog._record_reserved_product_payment
    _offer_facture_for_completed_versement = AdvancedPaymentDialog._offer_facture_for_completed_versement
    _apply_versement_to_old_sale = AdvancedPaymentDialog._apply_versement_to_old_sale

    def __init__(self, item, manager, paid=0.0, wallet=0.0, deposits=None,
                 allow_cash_payment=True):
        date_value = MagicMock()
        date_value.toString.return_value = "2026-05-01 10:30:00"
        self.spin_total_paid = value_widget(paid)
        self.spin_wallet = value_widget(wallet)
        self.allow_cash_payment = allow_cash_payment
        self.date_edit = SimpleNamespace(dateTime=lambda: date_value)
        self.cart_items = [item]
        self.manager = manager
        self.client_id = 6
        self.session_info = {"id": 10, "user_id": 4, "location_id": 2}
        self.available_deposits = list(deposits or [])
        self.manual_wallet_plan = None
        self.weighted_wallet_plan = None
        self.weighted_wallet_conversions = []
        self.lbl_total_net = SimpleNamespace(text=lambda: "NET: 0.00 DA")
        self.lbl_total_w_paid = SimpleNamespace(text=lambda: "POIDS PAYE: 0.000 g")
        self.accept = MagicMock()


class AdvancedPaymentWorkflowTests(unittest.TestCase):
    def test_calculation_distributes_discount_and_paid_weight_to_sale_item(self):
        dialog = AdvancedPaymentHarness()

        dialog.update_table_and_calculations()

        item = dialog.cart_items[0]
        self.assertAlmostEqual(item["calculated_hist_unit_net"], 99.0)
        self.assertAlmostEqual(item["calculated_purchased_weight"], 90.0 / 99.0)
        self.assertEqual(dialog.table.item(0, 5).text(), "198.00")
        dialog.lbl_total_net.setText.assert_called_once_with("NET: 198.00 DA")

    def test_saving_available_item_creates_product_versement_instead_of_partial_facture(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 100.0,
            "calculated_line_net": 200.0,
            "calculated_purchased_weight": 1.5,
            "allocated_payment": 150.0,
            "allocated_paid_weight": 1.5,
            "calculated_item_discount": 20.0,
        }
        cursor = ScriptedCursor()
        connection = FakeConnection(cursor)
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(connection),
        )
        manager.client_payments.create_versement.return_value = 88
        manager.client_payments.add_versement_payment.return_value = 91
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=150.0)

        with (
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.information") as information,
        ):
            dialog.handle_save()

        manager.sales.create_sale_transaction.assert_not_called()
        manager.client_payments.create_versement.assert_called_once()
        versement_kwargs = manager.client_payments.create_versement.call_args.kwargs
        self.assertEqual(versement_kwargs["versement_type"], "VERSEMENT_PRODUIT")
        self.assertEqual(versement_kwargs["total_amount"], 200.0)
        payment_kwargs = manager.client_payments.add_versement_payment.call_args.kwargs
        self.assertEqual(payment_kwargs["paid_weight"], 1.5)
        self.assertEqual(payment_kwargs["inventory_id"], 7)
        self.assertIn("cash_transaction", payment_kwargs)
        manager.cash_box.add_transaction.assert_not_called()
        self.assertEqual(connection.commits, 1)
        self.assertEqual(len(cursor.executed), 3)
        information.assert_called_once()
        dialog.accept.assert_called_once_with()

    def test_advanced_payment_save_requires_versement_permission(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 100.0,
            "calculated_line_net": 200.0,
            "calculated_purchased_weight": 1.5,
            "allocated_payment": 150.0,
            "allocated_paid_weight": 1.5,
            "calculated_item_discount": 20.0,
        }
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(FakeConnection(ScriptedCursor())),
        )
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=150.0)
        dialog.has_permission = MagicMock(return_value=False)

        with patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.warning") as warning, patch(
            "ui.widgets.sales.advanced_payment_dialog.QMessageBox.question"
        ) as question:
            dialog.handle_save()

        warning.assert_called_once()
        question.assert_not_called()
        manager.client_payments.create_versement.assert_not_called()
        manager.sales.create_sale_transaction.assert_not_called()

    def test_saving_full_available_item_records_invoice_without_payment_row(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 100.0,
            "calculated_line_net": 200.0,
            "calculated_purchased_weight": 2.0,
            "allocated_payment": 200.0,
            "allocated_paid_weight": 2.0,
            "calculated_item_discount": 0.0,
        }
        cursor = ScriptedCursor()
        connection = FakeConnection(cursor)
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(connection),
        )
        manager.sales.create_sale_transaction.return_value = (True, 31)
        manager.cash_box.add_transaction.return_value = 51
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=200.0)

        with (
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.information"),
        ):
            dialog.handle_save()

        manager.client_payments.add_payment.assert_not_called()
        manager.client_payments.consume_payment.assert_not_called()
        manager.client_payments.create_versement.assert_not_called()
        cash_kwargs = manager.cash_box.add_transaction.call_args.kwargs
        self.assertEqual(cash_kwargs["related_sale_id"], 31)
        self.assertTrue(cash_kwargs["description"].startswith("Vente Hist."))
        self.assertEqual(connection.commits, 1)
        self.assertEqual(len(cursor.executed), 2)
        dialog.accept.assert_called_once_with()

    def test_pos_product_versement_requires_free_balance_not_cash(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 100.0,
            "calculated_line_net": 200.0,
            "calculated_purchased_weight": 1.5,
            "allocated_payment": 150.0,
            "allocated_paid_weight": 1.5,
            "calculated_item_discount": 20.0,
        }
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(FakeConnection(ScriptedCursor())),
        )
        dialog = AdvancedPaymentSaveHarness(
            item,
            manager,
            paid=150.0,
            wallet=0.0,
            allow_cash_payment=False,
        )

        with patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.warning") as warning:
            dialog.handle_save()

        warning.assert_called_once()
        manager.sales.create_sale_transaction.assert_not_called()
        manager.client_payments.create_versement.assert_not_called()

    def test_saving_reserved_item_links_existing_sale_payment_and_historic_dates(self):
        item = {
            "id": 8,
            "name": "Reserved Ring",
            "barcode": "R-8",
            "status": "Partially_Sold",
            "item_type": "WEIGHT",
            "cart_sold_weight": 1.0,
            "cart_line_total": 120.0,
            "item_discount_ratio": 1.0,
            "calculated_hist_unit_net": 120.0,
            "calculated_purchased_weight": 0.5,
            "allocated_payment": 60.0,
            "allocated_paid_weight": 0.5,
            "calculated_item_discount": 5.0,
        }
        lookup_cursor = ScriptedCursor(responses=[[(71,)]])
        update_cursor = ScriptedCursor()
        lookup_connection = FakeConnection(lookup_cursor)
        update_connection = FakeConnection(update_cursor)
        manager = SimpleNamespace(
            sales=MagicMock(),
            sale_items=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(lookup_connection, update_connection),
        )
        manager.sale_items.get_latest_sale_id_for_item.return_value = 22
        manager.sales.process_reserved_item_payment.return_value = True
        manager.cash_box.add_transaction.return_value = 81
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=60.0)

        with (
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.information"),
        ):
            dialog.handle_save()

        reserved_kwargs = manager.sales.process_reserved_item_payment.call_args.kwargs
        self.assertEqual(reserved_kwargs["old_sale_id"], 22)
        self.assertEqual(reserved_kwargs["paid_weight"], 0.5)
        cash_kwargs = manager.cash_box.add_transaction.call_args.kwargs
        self.assertEqual(cash_kwargs["related_payment_id"], 71)
        self.assertEqual(cash_kwargs["related_sale_id"], 22)
        self.assertEqual(update_connection.commits, 1)
        self.assertEqual(len(update_cursor.executed), 3)
        dialog.accept.assert_called_once_with()

    def test_saving_available_item_uses_free_versement_as_product_payment(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 100.0,
            "calculated_line_net": 200.0,
            "calculated_purchased_weight": 1.0,
            "allocated_payment": 100.0,
            "allocated_paid_weight": 1.0,
            "calculated_item_discount": 0.0,
        }
        cursor = ScriptedCursor()
        connection = FakeConnection(cursor)
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(connection),
        )
        manager.client_payments.create_versement.return_value = 88
        manager.client_payments.add_versement_payment.return_value = 91
        deposits = [{
            "id": 12,
            "source_free_versement_id": 12,
            "remaining_amount": 100.0,
            "metal_rate_at_payment": 0.0,
            "purchased_weight": 0.0,
        }]
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=0.0, wallet=100.0, deposits=deposits)

        with (
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.information"),
        ):
            dialog.handle_save()

        payment_kwargs = manager.client_payments.add_versement_payment.call_args.kwargs
        self.assertEqual(payment_kwargs["source_free_versement_id"], 12)
        self.assertEqual(manager.client_payments.add_versement_payment.call_args.args[1], 100.0)
        manager.client_payments.consume_free_versement.assert_not_called()
        manager.cash_box.add_transaction.assert_not_called()
        dialog.accept.assert_called_once_with()

    def test_weighted_free_versement_conversion_controls_paid_product_weight(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 100.0,
            "calculated_line_net": 200.0,
            "cart_line_total": 200.0,
            "item_discount_ratio": 1.0,
            "calculated_purchased_weight": 1.0,
            "allocated_payment": 100.0,
            "allocated_paid_weight": 1.0,
            "calculated_item_discount": 0.0,
            "metal_purity": 750.0,
        }
        cursor = ScriptedCursor()
        connection = FakeConnection(cursor)
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(connection),
        )
        manager.client_payments.create_versement.return_value = 88
        manager.client_payments.add_versement_payment.return_value = 91
        deposits = [{
            "id": 12,
            "source_free_versement_id": 12,
            "remaining_amount": 100.0,
            "metal_rate_at_payment": 50.0,
            "metal_purity_at_payment": 750.0,
            "purchased_weight": 2.0,
        }]
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=0.0, wallet=100.0, deposits=deposits)

        dialog_type = MagicMock()
        dialog_type.return_value.exec.return_value = True
        dialog_type.return_value.get_conversions.return_value = [{
            "item_index": 0,
            "weighted_amount": 100.0,
            "source_weight": 2.0,
            "product_purity": 750.0,
            "product_weight": 0.8,
        }]

        with (
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.information"),
            patch("ui.widgets.sales.weighted_versement_conversion_dialog.WeightedVersementConversionDialog", dialog_type),
        ):
            dialog.handle_save()

        payment_kwargs = manager.client_payments.add_versement_payment.call_args.kwargs
        self.assertEqual(payment_kwargs["source_free_versement_id"], 12)
        self.assertAlmostEqual(payment_kwargs["paid_weight"], 0.8)
        dialog.accept.assert_called_once_with()

    def test_manual_free_versement_plan_can_mix_amount_and_weight_sources(self):
        item = {
            "id": 7,
            "name": "Chain",
            "barcode": "C-7",
            "status": "Available",
            "item_type": "WEIGHT",
            "cart_sold_weight": 2.0,
            "calculated_hist_unit_net": 10000.0,
            "calculated_line_net": 20000.0,
            "cart_line_total": 20000.0,
            "item_discount_ratio": 1.0,
            "calculated_purchased_weight": 1.0,
            "allocated_payment": 10000.0,
            "allocated_paid_weight": 1.0,
            "calculated_item_discount": 0.0,
            "metal_purity": 750.0,
        }
        cursor = ScriptedCursor()
        connection = FakeConnection(cursor)
        manager = SimpleNamespace(
            sales=MagicMock(),
            client_payments=MagicMock(),
            cash_box=MagicMock(),
            db=FakeDB(connection),
        )
        manager.client_payments.create_versement.return_value = 88
        manager.client_payments.add_versement_payment.return_value = 91
        deposits = [
            {"id": 20, "source_free_versement_id": 20, "remaining_amount": 10000.0},
            {
                "id": 21,
                "source_free_versement_id": 21,
                "remaining_amount": 10000.0,
                "metal_rate_at_payment": 10000.0,
                "metal_purity_at_payment": 750.0,
                "purchased_weight": 1.0,
            },
        ]
        dialog = AdvancedPaymentSaveHarness(item, manager, paid=0.0, wallet=10000.0, deposits=deposits)
        dialog.manual_wallet_plan = {
            "weighted_amount": 5000.0,
            "weighted_weight": 0.5,
            "entries": [
                {
                    "source_payment_id": None,
                    "source_free_versement_id": 20,
                    "amount": 5000.0,
                    "source_weight": 0.0,
                    "is_weighted": False,
                },
                {
                    "source_payment_id": None,
                    "source_free_versement_id": 21,
                    "amount": 5000.0,
                    "source_weight": 0.5,
                    "source_rate": 10000.0,
                    "source_purity": 750.0,
                    "is_weighted": True,
                },
            ],
        }
        dialog_type = MagicMock()
        dialog_type.return_value.exec.return_value = True
        dialog_type.return_value.get_conversions.return_value = [{
            "item_index": 0,
            "weighted_amount": 5000.0,
            "source_weight": 0.5,
            "product_purity": 750.0,
            "product_weight": 0.5,
        }]

        with (
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.information"),
            patch("ui.widgets.sales.weighted_versement_conversion_dialog.WeightedVersementConversionDialog", dialog_type),
        ):
            dialog.handle_save()

        calls = manager.client_payments.add_versement_payment.call_args_list
        sources = {call.kwargs["source_free_versement_id"]: call for call in calls}
        self.assertEqual(set(sources), {20, 21})
        self.assertEqual(sources[20].args[1], 5000.0)
        self.assertEqual(sources[21].args[1], 5000.0)
        self.assertAlmostEqual(sources[21].kwargs["paid_weight"], 0.5)
        dialog.accept.assert_called_once_with()

    def test_save_rejects_zero_payment_before_any_backend_write(self):
        dialog = SimpleNamespace(
            spin_total_paid=value_widget(0),
            _cash_paid=lambda: 0.0,
            manager=SimpleNamespace(sales=MagicMock()),
        )

        with patch("ui.widgets.sales.advanced_payment_dialog.QMessageBox.warning") as warning:
            AdvancedPaymentDialog.handle_save(dialog)

        warning.assert_called_once()
        dialog.manager.sales.assert_not_called()


if __name__ == "__main__":
    unittest.main()
