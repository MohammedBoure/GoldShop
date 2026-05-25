import os
import sys
import types
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QDialog,
    QDoubleSpinBox,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
)

try:
    import qtawesome as qta
except ModuleNotFoundError:
    qta = types.ModuleType("qtawesome")
    qta.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qta

from ui.dialogs import category_selection as category_module
from ui.dialogs import margin_update as margin_module
from ui.dialogs.category_selection import CategorySelectionDialog
from ui.dialogs.margin_update import MarginUpdateDialog
from ui.dialogs.product_name_selection import ProductNameSelectionDialog
from ui.dialogs.supplier_selection import SupplierSelectionDialog
from ui.tools import focus_filter as focus_module
from ui.tools import market_view as market_module
from ui.tools import touch_scroll_filter as touch_module
from ui.tools import zakat_calculator as zakat_module
from ui.tools.focus_filter import GlobalFocusSelectFilter
from ui.tools.market_view import AutoFetcherThread, MarketView
from ui.tools.touch_scroll_filter import configure_touch_scroll
from ui.tools.zakat_calculator import DetailsDialog, ZakatCalculatorDialog


def make_selection_manager():
    return SimpleNamespace(
        categories=MagicMock(),
        product_names=MagicMock(),
        suppliers=MagicMock(),
    )


def make_zakat_manager():
    manager = SimpleNamespace(
        currencies=MagicMock(),
        cash_box=MagicMock(),
        clients=MagicMock(),
        customers=MagicMock(),
        suppliers=MagicMock(),
    )
    manager.currencies.get_all_currencies.return_value = [
        {"code": "DZD", "exchange_rate": 1},
        {"code": "EUR", "exchange_rate": 145},
    ]
    manager.cash_box.get_treasury_status.return_value = []
    manager.clients.get_all_clients.return_value = []
    manager.customers.get_all_customers_with_balances.return_value = []
    manager.suppliers.get_all_suppliers.return_value = []
    return manager


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch.object(qta, "icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)

    def keep_widget(self, widget):
        self.addCleanup(widget.close)
        return widget


class SelectionDialogWorkflowTests(QtWidgetTestCase):
    def test_category_dialog_filters_and_returns_reference_id(self):
        manager = make_selection_manager()
        manager.categories.get_all_categories.return_value = [
            {"id": 3, "name": "Rings"},
            {"id": 7, "name": "Chains"},
        ]
        dialog = self.keep_widget(CategorySelectionDialog(manager))

        dialog.filter_categories("chain")
        self.assertTrue(dialog.list_widget.item(0).isHidden())
        self.assertFalse(dialog.list_widget.item(1).isHidden())
        dialog.list_widget.setCurrentRow(1)
        self.assertEqual(dialog.get_selected_category_id(), 7)

    def test_supplier_dialog_filters_and_returns_reference_id(self):
        manager = make_selection_manager()
        manager.suppliers.get_all_suppliers.return_value = [
            {"id": 2, "name": "Atelier"},
            {"id": 8, "name": "Maison Or"},
        ]
        dialog = self.keep_widget(SupplierSelectionDialog(manager))

        dialog.search_bar.setText("maison")
        self.assertTrue(dialog.list_widget.item(0).isHidden())
        dialog.list_widget.setCurrentRow(1)
        self.assertEqual(dialog.get_selected_supplier_id(), 8)

    def test_product_name_dialog_loads_direct_source_and_handles_empty_selection(self):
        manager = make_selection_manager()
        manager.product_names.get_all_product_names.return_value = [
            {"name": "Bracelet"},
            {"name": "Chain"},
        ]
        dialog = self.keep_widget(ProductNameSelectionDialog(manager))

        self.assertIsNone(dialog.get_selected_name())
        dialog.filter_names("brace")
        dialog.list_widget.setCurrentRow(0)
        self.assertEqual(dialog.get_selected_name(), "Bracelet")
        self.assertTrue(dialog.list_widget.item(1).isHidden())

    def test_selection_dialog_reuses_keyboard_and_closes_it_on_reject(self):
        manager = make_selection_manager()
        manager.categories.get_all_categories.return_value = []
        dialog = self.keep_widget(CategorySelectionDialog(manager))
        keyboard = MagicMock()
        keyboard.isVisible.return_value = True

        with patch.object(category_module, "VirtualKeyboardDialog", return_value=keyboard) as keyboard_type:
            dialog.show_virtual_keyboard()
            dialog.show_virtual_keyboard()
            dialog.reject()

        keyboard_type.assert_called_once_with(dialog)
        self.assertEqual(keyboard.show.call_count, 2)
        keyboard.close.assert_called_once_with()


class MarginUpdateDialogTests(QtWidgetTestCase):
    def make_dialog(self):
        manager = SimpleNamespace(inventory=MagicMock())
        return self.keep_widget(MarginUpdateDialog(manager)), manager

    def test_margin_suffix_tracks_selected_calculation_type(self):
        dialog, _manager = self.make_dialog()
        self.assertEqual(dialog.spin_new_margin.suffix(), " %")

        dialog.combo_margin_type.setCurrentIndex(1)

        self.assertEqual(dialog.combo_margin_type.currentData(), "FIXED")
        self.assertEqual(dialog.spin_new_margin.suffix(), " DA/g")

    def test_invalid_weight_interval_is_rejected_before_write(self):
        dialog, manager = self.make_dialog()
        dialog.spin_min_weight.setValue(9)
        dialog.spin_max_weight.setValue(2)

        with patch.object(margin_module.QMessageBox, "warning") as warning:
            dialog.apply_update()

        warning.assert_called_once()
        manager.inventory.update_margin_by_weight_range.assert_not_called()

    def test_declined_confirmation_does_not_update_inventory(self):
        dialog, manager = self.make_dialog()
        dialog.spin_new_margin.setValue(12)

        with patch.object(
            margin_module.QMessageBox, "question", return_value=QMessageBox.No
        ):
            dialog.apply_update()

        manager.inventory.update_margin_by_weight_range.assert_not_called()
        self.assertEqual(dialog.result(), QDialog.Rejected)

    def test_accepted_update_reports_affected_items_and_closes_dialog(self):
        dialog, manager = self.make_dialog()
        dialog.spin_min_weight.setValue(1)
        dialog.spin_max_weight.setValue(4)
        dialog.spin_new_margin.setValue(25)
        manager.inventory.update_margin_by_weight_range.return_value = 3

        with patch.object(
            margin_module.QMessageBox, "question", return_value=QMessageBox.Yes
        ), patch.object(margin_module.QMessageBox, "information") as information:
            dialog.apply_update()

        manager.inventory.update_margin_by_weight_range.assert_called_once_with(
            1.0, 4.0, "PERCENTAGE", 25.0
        )
        information.assert_called_once()
        self.assertEqual(dialog.result(), QDialog.Accepted)

    def test_zero_and_failed_updates_leave_dialog_open_with_feedback(self):
        for returned, method_name in ((0, "information"), (-1, "critical")):
            dialog, manager = self.make_dialog()
            manager.inventory.update_margin_by_weight_range.return_value = returned
            with self.subTest(returned=returned), patch.object(
                margin_module.QMessageBox, "question", return_value=QMessageBox.Yes
            ), patch.object(margin_module.QMessageBox, method_name) as feedback:
                dialog.apply_update()
            feedback.assert_called_once()
            self.assertEqual(dialog.result(), QDialog.Rejected)


class MarketViewWorkflowTests(QtWidgetTestCase):
    def make_view(self):
        manager = SimpleNamespace(market=MagicMock())
        with patch.object(market_module, "defer_initial_load") as defer:
            view = self.keep_widget(MarketView(manager))
        defer.assert_called_once_with(view, view.refresh_data)
        return view, manager

    def test_refresh_view_populates_priority_cards_and_rate_table(self):
        view, manager = self.make_view()
        manager.market.get_latest_rates.return_value = [
            {
                "currency_name": "Euro",
                "buy_price": 245,
                "sell_price": 247.5,
                "retrieved_at": datetime(2026, 5, 25, 10, 30),
            },
            {
                "currency_name": "Other",
                "buy_price": 1,
                "sell_price": 2,
                "retrieved_at": "today",
            },
        ]

        view.refresh_view()

        self.assertEqual(view.table.rowCount(), 2)
        self.assertEqual(view.table.item(0, 0).text(), "Euro")
        self.assertEqual(view.table.item(0, 2).text(), "247.50 DA")
        self.assertEqual(view.table.item(0, 3).text(), "25/05/2026 10:30")
        widgets = [
            view.cards_layout.itemAt(index).widget()
            for index in range(view.cards_layout.count())
        ]
        self.assertEqual(sum(widget is not None for widget in widgets), 1)

    def test_conversion_uses_current_sell_price_and_clears_invalid_input(self):
        view, manager = self.make_view()
        manager.market.get_latest_rates.return_value = [{"sell_price": 245.5}]
        view.input_amount.setText("2")

        view.calculate_conversion()
        self.assertEqual(view.lbl_conv_result.text(), "491.00 DA")

        view.input_amount.setText("invalid")
        view.calculate_conversion()
        self.assertEqual(view.lbl_conv_result.text(), "0.00 DA")

    def test_refresh_schedules_single_visible_auto_update(self):
        view, _manager = self.make_view()
        view.refresh_view = MagicMock()
        view.start_auto_update = MagicMock()

        with patch.object(market_module.QTimer, "singleShot") as single_shot:
            view.refresh_data()
        view.refresh_view.assert_called_once_with()
        single_shot.assert_called_once_with(1000, view._start_auto_update_once)

        with patch.object(view, "isVisible", return_value=True):
            view._start_auto_update_once()
            view._start_auto_update_once()
        view.start_auto_update.assert_called_once_with()

    def test_fetcher_thread_persists_online_rates_and_reports_success(self):
        manager = SimpleNamespace(market=MagicMock())
        manager.market.fetch_latest_rates_online.return_value = [{"currency": "EUR"}]
        thread = AutoFetcherThread(manager)
        received = []
        thread.finished.connect(lambda success, message: received.append((success, message)))

        thread.run()

        manager.market.save_rates_to_db.assert_called_once_with([{"currency": "EUR"}])
        self.assertEqual(received, [(True, "Success")])

    def test_fetcher_thread_reports_empty_and_failed_fetches(self):
        for returned, raised, expected in (
            ([], None, "No data"),
            (None, RuntimeError("offline"), "offline"),
        ):
            manager = SimpleNamespace(market=MagicMock())
            if raised is None:
                manager.market.fetch_latest_rates_online.return_value = returned
            else:
                manager.market.fetch_latest_rates_online.side_effect = raised
            thread = AutoFetcherThread(manager)
            received = []
            thread.finished.connect(
                lambda success, message, received=received: received.append((success, message))
            )

            with self.subTest(expected=expected):
                thread.run()

            self.assertEqual(received, [(False, expected)])
            manager.market.save_rates_to_db.assert_not_called()


class ZakatCalculatorWorkflowTests(QtWidgetTestCase):
    def make_dialog(self):
        manager = make_zakat_manager()
        dialog = self.keep_widget(ZakatCalculatorDialog(manager))
        return dialog, manager

    def test_details_dialog_formats_currency_and_metal_quantities(self):
        dialog = self.keep_widget(
            DetailsDialog(
                "Balances",
                [
                    {"name": "Cash", "type": "DZD", "amount": 1234.5},
                    {"name": "Silver", "type": "Argent (g)", "amount": 2.125},
                    {"name": "Gold", "type": "Or (g)", "amount": 1.5},
                ],
            )
        )

        self.assertEqual(dialog.table.item(0, 2).text(), "1,234.50 DA")
        self.assertEqual(dialog.table.item(1, 2).text(), "2.125 g")
        self.assertEqual(dialog.table.item(2, 2).text(), "1.500 g")

    def test_treasury_loader_values_cash_metals_and_foreign_currency(self):
        dialog, manager = self.make_dialog()
        manager.cash_box.get_treasury_status.return_value = [
            {
                "name": "Main",
                "type": "SAFE",
                "balances": {"DZD": 100, "OR": 2, "ARG": 3, "EUR": 1},
            },
            {"name": "Empty", "type": "CASHBOX", "balances": {"DZD": 0}},
        ]

        dialog.load_treasury_data()

        self.assertEqual(dialog.tree.topLevelItemCount(), 1)
        self.assertEqual(dialog.total_liquidity_dzd, 24995.0)
        self.assertIn("24,995.00", dialog.lbl_total_cash.text())

    def test_calculation_applies_nissab_and_subtracts_liabilities(self):
        dialog, _manager = self.make_dialog()
        dialog.spin_gold_price.setValue(100)
        dialog.spin_silver_price.setValue(10)
        dialog.spin_stock_dzd.setValue(10000)
        dialog.spin_debts_dzd.setValue(100)
        dialog.spin_credits_gold.setValue(2)
        dialog.total_liquidity_dzd = 0

        dialog.calculate_totals()

        self.assertIn("8,500.00", dialog.lbl_nissab.text())
        self.assertEqual(dialog.lbl_net.text(), "10,100.00 DA")
        self.assertEqual(dialog.lbl_zakat.text(), "252.50 DA")

        dialog.spin_stock_dzd.setValue(0)
        dialog.spin_credits_gold.setValue(0)
        dialog.calculate_totals()
        self.assertEqual(dialog.lbl_zakat.text(), "0.00 DA")

    def test_client_import_classifies_receivables_and_customer_deposits(self):
        dialog, manager = self.make_dialog()
        manager.clients.get_all_clients.return_value = [{"id": 1, "name": "Aya"}]
        manager.clients.get_client_current_balances.return_value = [
            {"code": "DZD", "balance": 300},
            {"code": "OR", "balance": 2},
            {"code": "ARG", "balance": 4},
            {"code": "DZD", "balance": -5},
        ]
        manager.customers.get_all_customers_with_balances.return_value = [
            {
                "id": 2,
                "balances": [
                    {"code": "DZD", "balance": 50},
                    {"code": "OR", "balance": 1},
                    {"code": "ARG", "balance": 3},
                ],
            }
        ]

        with patch.object(zakat_module.QMessageBox, "information") as information:
            dialog.auto_fetch_clients()

        self.assertEqual(dialog.spin_credits_dzd.value(), 300)
        self.assertEqual(dialog.spin_credits_gold.value(), 2)
        self.assertEqual(dialog.spin_credits_silver.value(), 4)
        self.assertEqual(dialog.spin_client_deposits_dzd.value(), 50)
        self.assertEqual(dialog.spin_client_deposits_gold.value(), 1)
        self.assertEqual(dialog.spin_client_deposits_silver.value(), 3)
        information.assert_called_once()

    def test_supplier_import_classifies_debts_by_asset_type(self):
        dialog, manager = self.make_dialog()
        manager.suppliers.get_all_suppliers.return_value = [{"id": 7}]
        manager.suppliers.get_supplier_current_balances.return_value = [
            {"type": "CURRENCY", "name": "DZD", "balance": 75},
            {"type": "METAL", "name": "OR", "balance": 2.5},
            {"type": "METAL", "name": "ARG", "balance": 5},
        ]

        with patch.object(zakat_module.QMessageBox, "information") as information:
            dialog.auto_fetch_suppliers()

        self.assertEqual(dialog.spin_debts_dzd.value(), 75)
        self.assertEqual(dialog.spin_debts_gold.value(), 2.5)
        self.assertEqual(dialog.spin_debts_silver.value(), 5)
        information.assert_called_once()

    def test_detail_views_only_pass_matching_balances_to_dialog(self):
        dialog, manager = self.make_dialog()
        manager.clients.get_all_clients.return_value = [{"id": 1, "name": "Aya"}]
        manager.clients.get_client_current_balances.return_value = [
            {"code": "DZD", "balance": 100},
            {"code": "OR", "balance": 3},
        ]
        manager.suppliers.get_all_suppliers.return_value = [{"id": 4, "name": "Atelier"}]
        manager.suppliers.get_supplier_current_balances.return_value = [
            {"type": "CURRENCY", "name": "DZD", "balance": 40},
            {"type": "METAL", "name": "ARG", "balance": 6},
        ]

        with patch.object(zakat_module, "DetailsDialog") as detail_type:
            dialog.show_client_details("OR", "CREANCE")
            client_rows = detail_type.call_args.args[1]
            dialog.show_supplier_details("ARG")
            supplier_rows = detail_type.call_args.args[1]

        self.assertEqual(client_rows, [{"name": "Aya", "type": "Or (g)", "amount": 3.0}])
        self.assertEqual(
            supplier_rows, [{"name": "Atelier", "type": "Argent (g)", "amount": 6.0}]
        )
        self.assertEqual(detail_type.return_value.exec.call_count, 2)


class GlobalInputFilterTests(QtWidgetTestCase):
    def test_focus_filter_schedules_selection_for_text_and_numeric_fields(self):
        event_filter = GlobalFocusSelectFilter()
        line = self.keep_widget(QLineEdit("value"))
        spin = self.keep_widget(QDoubleSpinBox())

        with patch.object(focus_module.QTimer, "singleShot") as single_shot:
            event_filter.eventFilter(line, QEvent(QEvent.FocusIn))
            event_filter.eventFilter(spin, QEvent(QEvent.MouseButtonRelease))

        self.assertEqual(single_shot.call_count, 2)
        self.assertEqual(single_shot.call_args_list[0].args[0], 0)
        self.assertEqual(single_shot.call_args_list[1].args[0], 0)

    def test_touch_scroll_configures_item_view_once_with_mouse_drag(self):
        table = self.keep_widget(QTableWidget())
        scroller = MagicMock()
        properties = MagicMock()
        scroller.scrollerProperties.return_value = properties

        with patch.object(touch_module.QScroller, "grabGesture") as grab, patch.object(
            touch_module.QScroller, "scroller", return_value=scroller
        ):
            configure_touch_scroll(table)
            configure_touch_scroll(table)

        self.assertEqual(grab.call_count, 2)
        self.assertEqual(table.horizontalScrollMode(), QAbstractItemView.ScrollPerPixel)
        self.assertEqual(table.verticalScrollMode(), QAbstractItemView.ScrollPerPixel)
        self.assertTrue(table.viewport().property(touch_module._CONFIGURED_PROP))
        scroller.setScrollerProperties.assert_called_once_with(properties)

    def test_touch_scroll_respects_opt_out_and_text_edit_avoids_mouse_grab(self):
        disabled = self.keep_widget(QTableWidget())
        disabled.setProperty(touch_module._OPT_OUT_PROP, True)
        editor = self.keep_widget(QPlainTextEdit())
        scroller = MagicMock()
        scroller.scrollerProperties.return_value = MagicMock()

        with patch.object(touch_module.QScroller, "grabGesture") as grab, patch.object(
            touch_module.QScroller, "scroller", return_value=scroller
        ):
            configure_touch_scroll(disabled)
            configure_touch_scroll(editor)

        grab.assert_called_once_with(editor.viewport(), touch_module.QScroller.TouchGesture)


if __name__ == "__main__":
    unittest.main()
