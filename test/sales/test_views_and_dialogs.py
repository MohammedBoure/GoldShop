import datetime
import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QDialog,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.sales.sales.daily_sales_actions import DailySalesActions
from ui.widgets.sales.sales.daily_sales_dialog import DailySalesDialog
from ui.widgets.sales.sales.daily_sales_ui import DailySalesUI, SalesPeriodDialog
from ui.widgets.sales.sales.invoice_dialogs import AddNoteDialog, InvoiceItemsDialog
from ui.widgets.sales.sales.payment_history_dialog import (
    PERM_VERSEMENT_ADD,
    PERM_VERSEMENT_CREATE_FACTURE,
    PERM_VERSEMENT_PRINT,
    PERM_VERSEMENT_REGULARISE_FACTURE,
    PERM_VERSEMENT_REVERSE_PAYMENT,
    PERM_VERSEMENT_VIEW,
    PERM_VERSEMENT_WITHDRAW_FREE,
    PaymentHistoryDialog,
    VersementEntryDialog,
    VersementPaymentReversalDialog,
)
from ui.widgets.sales.sales.sale_details_dialog import SaleDetailsDialog
from ui.dialogs.customer_detail_dialog._data_loader import (
    _is_free_versement_row,
    _row_available_amount,
)


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)
        self.addCleanup(self._cleanup_qt_widgets)

    def _cleanup_qt_widgets(self):
        for widget in QApplication.topLevelWidgets():
            try:
                widget.close()
                widget.deleteLater()
            except RuntimeError:
                continue
        self.app.processEvents()


class ScrollBar:
    def __init__(self, value, minimum=0, maximum=200):
        self._value = value
        self._minimum = minimum
        self._maximum = maximum

    def value(self):
        return self._value

    def minimum(self):
        return self._minimum

    def maximum(self):
        return self._maximum

    def setValue(self, value):
        self._value = value


class CustomerDetailFreeVersementHelpersTests(unittest.TestCase):
    def test_free_versement_helpers_keep_credit_and_product_rows_separate(self):
        free_row = {
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "total_amount": 1000,
            "used_amount": 350,
            "available_amount": 650,
        }
        credit_row = {
            "document_type": "CREDIT_CLIENT",
            "payment_type": "CREDIT_CLIENT",
            "amount": 1000,
            "used_amount": 0,
        }
        product_row = {
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_PRODUIT",
            "sale_id": 44,
            "amount": 1000,
        }

        self.assertTrue(_is_free_versement_row(free_row))
        self.assertEqual(_row_available_amount(free_row), 650.0)
        self.assertFalse(_is_free_versement_row(credit_row))
        self.assertFalse(_is_free_versement_row(product_row))


class DailySalesUIBehaviorTests(QtWidgetTestCase):
    def test_period_dialog_returns_date_and_time_values(self):
        start = QDateTime.fromString("2026-05-01 08:15", "yyyy-MM-dd HH:mm")
        end = QDateTime.fromString("2026-05-05 18:30", "yyyy-MM-dd HH:mm")
        dialog = SalesPeriodDialog(start, end)
        self.addCleanup(dialog.close)

        selected_start, selected_end = dialog.selected_range()

        self.assertEqual(selected_start.toString("yyyy-MM-dd HH:mm"), "2026-05-01 08:15")
        self.assertEqual(selected_end.toString("yyyy-MM-dd HH:mm"), "2026-05-05 18:30")

    def test_accepting_period_updates_filter_and_reloads_from_first_page(self):
        original_start = QDateTime.fromString("2026-04-01 00:00", "yyyy-MM-dd HH:mm")
        original_end = QDateTime.fromString("2026-04-02 23:59", "yyyy-MM-dd HH:mm")
        new_start = QDateTime.fromString("2026-05-10 09:00", "yyyy-MM-dd HH:mm")
        new_end = QDateTime.fromString("2026-05-10 21:00", "yyyy-MM-dd HH:mm")
        view = SimpleNamespace(
            period_start=original_start,
            period_end=original_end,
            _update_period_button_text=MagicMock(),
            load_sales=MagicMock(),
        )

        with patch("ui.widgets.sales.sales.daily_sales_ui.SalesPeriodDialog") as dialog_type:
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.selected_range.return_value = (new_start, new_end)
            DailySalesUI.open_period_dialog(view)

        self.assertEqual(view.period_start, new_start)
        self.assertEqual(view.period_end, new_end)
        view._update_period_button_text.assert_called_once_with()
        view.load_sales.assert_called_once_with(reset=True)

    def test_invalid_period_warns_without_refreshing_results(self):
        start = QDateTime.fromString("2026-05-12 15:00", "yyyy-MM-dd HH:mm")
        end = QDateTime.fromString("2026-05-12 09:00", "yyyy-MM-dd HH:mm")
        view = SimpleNamespace(
            period_start=end,
            period_end=start,
            _update_period_button_text=MagicMock(),
            load_sales=MagicMock(),
        )

        with (
            patch("ui.widgets.sales.sales.daily_sales_ui.SalesPeriodDialog") as dialog_type,
            patch("ui.widgets.sales.sales.daily_sales_ui.QMessageBox.warning") as warning,
        ):
            dialog_type.return_value.exec.return_value = QDialog.Accepted
            dialog_type.return_value.selected_range.return_value = (start, end)
            DailySalesUI.open_period_dialog(view)

        warning.assert_called_once()
        view._update_period_button_text.assert_not_called()
        view.load_sales.assert_not_called()

    def test_safe_scroll_moves_half_a_page_and_clamps_boundaries(self):
        bar = ScrollBar(30)
        view = SimpleNamespace(
            table=SimpleNamespace(
                verticalScrollBar=lambda: bar,
                viewport=lambda: SimpleNamespace(height=lambda: 100),
            )
        )

        DailySalesUI.safe_scroll(view, "up")
        self.assertEqual(bar.value(), 0)

        bar._value = 180
        DailySalesUI.safe_scroll(view, "down")
        self.assertEqual(bar.value(), 200)

    def test_sales_ui_uses_lazy_scroll_without_manual_arrow_or_page_buttons(self):
        class View(QDialog, DailySalesUI):
            def load_sales(self, reset=True):
                self.last_reset = reset

            def _on_row_double_clicked(self, *_args):
                pass

            def show_virtual_keyboard(self):
                pass

        view = View()
        self.addCleanup(view.deleteLater)

        view.init_ui()

        self.assertEqual(view.table.verticalScrollBarPolicy(), Qt.ScrollBarAsNeeded)
        self.assertFalse(hasattr(view, "btn_scroll_up"))
        self.assertFalse(hasattr(view, "btn_scroll_down"))
        self.assertFalse(hasattr(view, "btn_previous_page"))
        self.assertFalse(hasattr(view, "btn_next_page"))
        self.assertTrue(hasattr(view, "btn_direct_pdf_print"))
        self.assertTrue(view.btn_direct_pdf_print.isCheckable())

    def test_document_filter_and_search_controls_reload_first_page(self):
        class View(QDialog, DailySalesUI):
            def __init__(self):
                super().__init__()
                self.load_calls = []

            def load_sales(self, reset=True):
                self.load_calls.append(reset)

            def _on_row_double_clicked(self, *_args):
                pass

            def show_virtual_keyboard(self):
                pass

        view = View()
        self.addCleanup(view.deleteLater)

        view.init_ui()
        filters = [view.combo_document_filter.itemData(index) for index in range(view.combo_document_filter.count())]
        view.combo_document_filter.setCurrentIndex(filters.index("FACTURE"))
        view.search_client.setText("F-000042")
        view.search_client.returnPressed.emit()

        self.assertEqual(filters, ["ALL", "FACTURE", "VERSEMENT_PRODUIT", "VERSEMENT_LIBRE", "CREDIT_CLIENT"])
        self.assertEqual(view.load_calls, [True, True])


class DailySalesDialogBehaviorTests(QtWidgetTestCase):
    def test_virtual_keyboard_is_reused_and_closed_when_visible(self):
        view = SimpleNamespace(vkb=None)
        keyboard = MagicMock()
        keyboard.isVisible.return_value = True

        with patch("ui.widgets.sales.sales.daily_sales_dialog.VirtualKeyboardDialog", return_value=keyboard) as kb_type:
            DailySalesDialog.show_virtual_keyboard(view)
            DailySalesDialog.show_virtual_keyboard(view)
            DailySalesDialog._close_keyboard(view)

        kb_type.assert_called_once_with(view)
        self.assertEqual(keyboard.show.call_count, 2)
        self.assertEqual(keyboard.raise_.call_count, 2)
        keyboard.close.assert_called_once_with()

    def test_repeated_load_is_ignored_while_current_refresh_is_running(self):
        view = SimpleNamespace(is_loading_sales=True, current_page=3, _fetch_sales_activity=MagicMock())

        DailySalesActions.load_sales(view, reset=True)

        self.assertEqual(view.current_page, 3)
        view._fetch_sales_activity.assert_not_called()

    def test_numeric_top_level_versement_number_is_displayed_with_v_prefix(self):
        row = {
            "document_number": "7",
            "document_sequence": 2,
            "versement_id": 7,
        }

        number = DailySalesActions._top_level_versement_number(row)

        self.assertEqual(number, "V-000002")

    def test_print_versement_receipt_generates_pdf_without_manual_number_prompt(self):
        details = {
            "id": 321,
            "client_name": "Aya",
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_amount": 15000,
            "remaining_weight": 1.5,
            "items": [{"sold_weight": 2.0, "weight": 2.0, "sold_price": 20000, "item_paid_weight": 0.5}],
            "payments_history": [{
                "id": 5,
                "versement_operation_id": 8,
                "operation_number": "VRS-000008",
                "payment_date": datetime.datetime(2026, 5, 24, 8, 0),
                "amount": 5000,
                "weight": 0.5,
            }],
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)),
        )

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_product_versement_receipt",
            return_value=os.path.join(directory, "receipt.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ):
            DailySalesActions.print_versement_receipt(view, 321)

        data = generate.call_args.args[0]
        self.assertEqual(data["total_paid"], 5000)
        self.assertEqual(data["remaining_amount"], 15000)
        self.assertEqual(data["remaining_weight"], 1.5)

    def test_print_versement_receipt_uses_source_versement_id_for_linked_sale(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            sales=SimpleNamespace(get_sale_details=MagicMock(return_value={
                "id": 321,
                "source_versement_id": 88,
            })),
        )
        view.print_versement_document_receipt = MagicMock()

        DailySalesActions.print_versement_receipt(view, 321)

        view.print_versement_document_receipt.assert_called_once_with(88)

    def test_print_sale_passes_official_facture_number_to_pdf(self):
        details = {
            "id": 321,
            "facture_number": "F-000006",
            "sale_date": datetime.datetime(2026, 5, 24, 9, 0),
            "client_name": "Aya",
            "total_amount": 100,
            "final_amount": 100,
            "paid_amount": 100,
            "items": [{"item_name": "Bague", "sold_weight": 1.0, "sold_price": 100, "item_paid_weight": 1.0}],
            "payments_history": [],
        }
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_modified_items.return_value = details["items"]
        dialog.should_show_history.return_value = False
        dialog.get_printable_payment_history.return_value = []
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))
        view.chk_show_discount = SimpleNamespace(isChecked=lambda: True)

        with patch(
            "ui.widgets.sales.sales.daily_sales_actions.InvoiceItemsDialog",
            return_value=dialog,
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.generate_invoice_pdf",
        ) as generate:
            DailySalesActions.print_sale(view, 321, False)

        self.assertEqual(generate.call_args.kwargs["facture_number"], "F-000006")
        self.assertIn("printed_at", generate.call_args.kwargs)
        self.assertNotEqual(generate.call_args.kwargs["printed_at"], details["sale_date"])
        self.assertNotIn("sale_date", generate.call_args.kwargs)

    def test_print_sale_direct_pdf_uses_configured_pdf_printer(self):
        details = {
            "id": 321,
            "facture_number": "F-000006",
            "client_name": "Aya",
            "total_amount": 100,
            "final_amount": 100,
            "paid_amount": 100,
            "items": [{"item_name": "Bague", "sold_weight": 1.0, "sold_price": 100, "item_paid_weight": 1.0}],
            "payments_history": [],
        }
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_modified_items.return_value = details["items"]
        dialog.should_show_history.return_value = False
        dialog.get_printable_payment_history.return_value = []
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))
        view.chk_show_discount = SimpleNamespace(isChecked=lambda: True)
        view.btn_direct_pdf_print = SimpleNamespace(isChecked=lambda: True)

        with patch(
            "ui.widgets.sales.sales.daily_sales_actions.InvoiceItemsDialog",
            return_value=dialog,
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({}, {"printer_name": "Office PDF"}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.generate_invoice_pdf",
        ) as generate:
            DailySalesActions.print_sale(view, 321, False)

        self.assertEqual(generate.call_args.kwargs["direct_printer_name"], "Office PDF")
        self.assertFalse(generate.call_args.kwargs["open_pdf"])

    def test_pdf_direct_toggle_requires_configured_printer(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.btn_direct_pdf_print = MagicMock()

        with patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({}, {"printer_name": ""}),
        ), patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.warning") as warning:
            DailySalesActions.toggle_pdf_direct_print(view, True)

        warning.assert_called_once()
        view.btn_direct_pdf_print.setChecked.assert_called_once_with(False)

    def test_print_sale_passes_official_facture_number_to_thermal_printer(self):
        details = {
            "id": 321,
            "facture_number": "F-000006",
            "client_name": "Aya",
            "total_amount": 100,
            "final_amount": 100,
            "paid_amount": 100,
            "items": [{"item_name": "Bague", "sold_weight": 1.0, "sold_price": 100, "item_paid_weight": 1.0}],
            "payments_history": [],
        }
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_modified_items.return_value = details["items"]
        dialog.should_show_history.return_value = False
        dialog.get_printable_payment_history.return_value = []
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))
        view.chk_show_discount = SimpleNamespace(isChecked=lambda: True)

        with patch(
            "ui.widgets.sales.sales.daily_sales_actions.InvoiceItemsDialog",
            return_value=dialog,
        ), patch(
            "ui.tools.print_functions.print_thermal_facture",
        ) as print_thermal:
            DailySalesActions.print_sale(view, 321, True)

        self.assertEqual(print_thermal.call_args.args[0]["facture_number"], "F-000006")
        self.assertIn("printed_at", print_thermal.call_args.args[0])
        self.assertNotEqual(print_thermal.call_args.args[0]["printed_at"], details.get("sale_date"))

    def test_print_versement_document_receipt_preserves_facture_reference_from_source_sale_row(self):
        details = {
            "id": 7,
            "client_name": "Aya",
            "document_number": "V-000016",
            "versement_number": "V-000016",
            "versement_type": "VERSEMENT_PRODUIT",
            "total_amount": 248196.73,
            "paid_amount": 248196.73,
            "remaining_amount": 0,
            "total_weight": 5.499,
            "paid_weight": 5.499,
            "remaining_weight": 0,
            "items": [],
            "payments_history": [{
                "id": 12,
                "amount_base": 248196.73,
                "paid_weight": 5.499,
                "payment_date": datetime.datetime(2026, 6, 3, 1, 22),
            }],
        }
        row = {
            "id": 321,
            "source_id": 321,
            "sale_id": 321,
            "activity_document_type": "FACTURE",
            "document_number": "F-000006",
            "display_number": "F-000006",
            "source_versement_id": 7,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
        )

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_product_versement_receipt",
            return_value=os.path.join(directory, "receipt.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ):
            DailySalesActions.print_versement_document_receipt(view, row)

        data = generate.call_args.args[0]
        self.assertEqual(data["sale_id"], 321)
        self.assertEqual(data["facture_number"], "F-000006")
        self.assertEqual(data["versements"][0]["operation_number"], "V-000016")
        self.assertEqual(details["linked_sale_id"], 321)

    def test_print_top_level_product_versement_uses_per_item_amounts(self):
        details = {
            "id": 41,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "total_amount": 80000,
            "paid_amount": 50000,
            "remaining_amount": 30000,
            "total_weight": 8,
            "paid_weight": 5,
            "remaining_weight": 3,
            "items": [
                {
                    "inventory_id": 101,
                    "description": "Produit A",
                    "total_amount": 50000,
                    "total_weight": 5,
                    "paid_weight": 2,
                    "item_paid_amount": 20000,
                    "item_remaining_amount": 30000,
                    "item_remaining_weight": 3,
                    "status": "OPEN",
                },
                {
                    "inventory_id": 102,
                    "description": "Produit B",
                    "total_amount": 30000,
                    "total_weight": 3,
                    "paid_weight": 3,
                    "item_paid_amount": 30000,
                    "item_remaining_amount": 0,
                    "item_remaining_weight": 0,
                    "status": "DELIVERED",
                },
            ],
            "payments_history": [{
                "id": 77,
                "amount_base": 50000,
                "paid_weight": 5,
                "payment_date": datetime.datetime(2026, 6, 6, 12, 0),
            }],
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
        )

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_product_versement_receipt",
            return_value=os.path.join(directory, "receipt.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ):
            DailySalesActions.print_versement_document_receipt(view, 41)

        items = generate.call_args.args[0]["items"]
        self.assertEqual(items[0]["name"], "Produit A")
        self.assertEqual(items[0]["allocated_payment"], 20000)
        self.assertEqual(items[0]["item_remaining_amount"], 30000)
        self.assertEqual(items[0]["item_remaining_weight"], 3)
        self.assertEqual(items[1]["name"], "Produit B")
        self.assertEqual(items[1]["allocated_payment"], 30000)
        self.assertEqual(items[1]["item_remaining_amount"], 0)
        self.assertEqual(items[1]["item_remaining_weight"], 0)

    def test_daily_sales_action_button_preserves_sale_row_on_click(self):
        sale = {
            "id": 99,
            "activity_document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_PRODUIT",
            "client_id": 2,
            "client_name": "Aya",
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.print_sale = MagicMock()
        view.show_versement_history = MagicMock()
        view._print_versement_action_receipt = MagicMock()
        view.withdraw_free_versement = MagicMock()
        view.show_versement_reversal_action = MagicMock()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock())
        )

        widget = DailySalesActions._build_action_buttons(view, sale)
        self.addCleanup(widget.deleteLater)
        print_buttons = [
            button for button in widget.findChildren(QPushButton)
            if button.toolTip() == "Imprimer Bon de Versement"
        ]
        detail_buttons = [
            button for button in widget.findChildren(QPushButton)
            if button.toolTip() == "Details du versement et de ses paiements"
        ]
        reversal_buttons = [
            button for button in widget.findChildren(QPushButton)
            if button.toolTip() == "Annuler / corriger un paiement du versement"
        ]

        self.assertEqual(len(detail_buttons), 1)
        self.assertEqual(detail_buttons[0].property("permission_key"), PERM_VERSEMENT_VIEW)
        self.assertEqual(len(print_buttons), 1)
        self.assertEqual(print_buttons[0].property("permission_key"), PERM_VERSEMENT_PRINT)
        print_buttons[0].click()
        self.assertEqual(len(reversal_buttons), 1)
        self.assertEqual(reversal_buttons[0].property("permission_key"), PERM_VERSEMENT_REVERSE_PAYMENT)
        self.assertTrue(reversal_buttons[0].isEnabled())
        reversal_buttons[0].click()

        view._print_versement_action_receipt.assert_called_once_with(sale)
        view.show_versement_reversal_action.assert_called_once_with(99, row=sale)

    def test_daily_sales_free_withdraw_button_uses_dedicated_permission(self):
        sale = {
            "id": 44,
            "source_id": 44,
            "versement_id": 44,
            "activity_document_type": "VERSEMENT",
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "client_id": 2,
            "client_name": "Aya",
            "remaining_amount": 2500,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock())
        )
        view.has_permission = lambda key: key != PERM_VERSEMENT_WITHDRAW_FREE
        view.show_versement_history = MagicMock()
        view._print_versement_action_receipt = MagicMock()
        view.show_versement_reversal_action = MagicMock()
        view.withdraw_free_versement = MagicMock()

        widget = DailySalesActions._build_action_buttons(view, sale)
        self.addCleanup(widget.deleteLater)
        withdraw_buttons = [
            button for button in widget.findChildren(QPushButton)
            if button.property("permission_key") == PERM_VERSEMENT_WITHDRAW_FREE
        ]

        self.assertEqual(len(withdraw_buttons), 1)
        self.assertFalse(withdraw_buttons[0].isEnabled())
        withdraw_buttons[0].click()
        view.withdraw_free_versement.assert_not_called()

    def test_daily_sales_reversal_action_is_available_only_on_versement_rows(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.print_sale = MagicMock()
        view.print_versement_receipt = MagicMock()
        view.show_payment_history = MagicMock()
        view.retour_sale = MagicMock()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock())
        )

        widget = DailySalesActions._build_action_buttons(view, {
            "id": 321,
            "activity_document_type": "FACTURE",
            "document_type": "FACTURE",
        })
        self.addCleanup(widget.deleteLater)

        self.assertFalse(any(
            button.toolTip() == "Annuler / corriger un paiement du versement"
            for button in widget.findChildren(QPushButton)
        ))

    def test_daily_sales_row_actions_follow_facture_vs_versement_document_type(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.print_sale = MagicMock()
        view.print_versement_receipt = MagicMock()
        view.show_payment_history = MagicMock()
        view.show_versement_history = MagicMock()
        view._print_versement_action_receipt = MagicMock()
        view.show_versement_reversal_action = MagicMock()
        view.retour_sale = MagicMock()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock())
        )

        facture_widget = DailySalesActions._build_action_buttons(view, {
            "id": 11,
            "activity_document_type": "FACTURE",
            "document_type": "FACTURE",
        })
        self.addCleanup(facture_widget.deleteLater)
        facture_tooltips = {
            button.toolTip(): button.isEnabled()
            for button in facture_widget.findChildren(QPushButton)
        }

        self.assertTrue(facture_tooltips["Imprimer Facture (A4/A5)"])
        self.assertTrue(facture_tooltips["Imprimer Facture (Thermique)"])
        self.assertFalse(any(
            tooltip == "Annuler / corriger un paiement du versement"
            for tooltip in facture_tooltips
        ))

        versement_widget = DailySalesActions._build_action_buttons(view, {
            "id": 41,
            "source_id": 41,
            "versement_id": 41,
            "activity_document_type": "VERSEMENT",
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_PRODUIT",
        })
        self.addCleanup(versement_widget.deleteLater)
        versement_tooltips = [
            button.toolTip()
            for button in versement_widget.findChildren(QPushButton)
        ]

        self.assertIn("Details du versement et de ses paiements", versement_tooltips)
        self.assertIn("Imprimer Bon de Versement", versement_tooltips)
        self.assertIn("Annuler / corriger un paiement du versement", versement_tooltips)
        self.assertFalse(any("Imprimer Facture" in tooltip for tooltip in versement_tooltips))

    def test_daily_sales_fill_row_renders_facture_and_versement_documents(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.table = QTableWidget(0, 10)
        self.addCleanup(view.table.deleteLater)
        view.print_sale = MagicMock()
        view.print_versement_receipt = MagicMock()
        view.show_payment_history = MagicMock()
        view.show_versement_history = MagicMock()
        view.show_free_versement_history = MagicMock()
        view._print_versement_action_receipt = MagicMock()
        view.show_versement_reversal_action = MagicMock()
        view.withdraw_free_versement = MagicMock()
        view.retour_sale = MagicMock()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock())
        )
        view.table.setRowCount(3)
        sale_date = datetime.datetime(2026, 6, 7, 9, 30)
        rows = [
            {
                "id": 101,
                "activity_document_type": "FACTURE",
                "document_type": "FACTURE",
                "document_number": "F-000101",
                "client_id": 8,
                "sale_date": sale_date,
                "total_amount": 10000,
                "final_amount": 9000,
                "paid_amount": 9000,
                "remaining_weight": 0,
            },
            {
                "id": 41,
                "source_id": 41,
                "versement_id": 41,
                "activity_document_type": "VERSEMENT",
                "document_type": "VERSEMENT",
                "document_number": "V-000041",
                "versement_type": "VERSEMENT_PRODUIT",
                "client_id": 8,
                "sale_date": sale_date,
                "total_amount": 50000,
                "final_amount": 50000,
                "paid_amount": 20000,
                "remaining_amount": 30000,
                "remaining_weight": 3,
            },
            {
                "id": 44,
                "source_id": 44,
                "versement_id": 44,
                "activity_document_type": "VERSEMENT",
                "document_type": "VERSEMENT",
                "document_number": "V-000044",
                "versement_type": "VERSEMENT_LIBRE",
                "client_id": 8,
                "sale_date": sale_date,
                "total_amount": 7000,
                "final_amount": 7000,
                "paid_amount": 7000,
                "remaining_amount": 2500,
                "used_amount": 4500,
                "remaining_weight": 0,
            },
        ]

        for row_index, row in enumerate(rows):
            DailySalesActions._fill_row(view, row_index, row, "Aya")

        self.assertEqual(view.table.item(0, 0).text(), "F-000101\nFacture")
        self.assertIn("Totalit", view.table.item(0, 7).text())
        self.assertEqual(view.table.item(1, 0).text(), "V-000041\nVersement produit")
        self.assertIn("Pay", view.table.item(1, 7).text())
        self.assertEqual(view.table.item(1, 8).text(), "3.000 g")
        self.assertEqual(view.table.item(2, 0).text(), "V-000044\nVersement libre")
        self.assertIn("Solde libre", view.table.item(2, 8).text())

        facture_tooltips = [button.toolTip() for button in view.table.cellWidget(0, 9).findChildren(QPushButton)]
        product_tooltips = [button.toolTip() for button in view.table.cellWidget(1, 9).findChildren(QPushButton)]
        free_tooltips = [button.toolTip() for button in view.table.cellWidget(2, 9).findChildren(QPushButton)]
        self.assertIn("Imprimer Facture (A4/A5)", facture_tooltips)
        self.assertIn("Details du versement et de ses paiements", product_tooltips)
        self.assertIn("Annuler / corriger un paiement du versement", product_tooltips)
        self.assertIn("Retirer / restituer ce versement libre", free_tooltips)

    def test_daily_sales_row_double_click_routes_to_document_details(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.table = QTableWidget(3, 10)
        self.addCleanup(view.table.deleteLater)
        view._show_sale_details = MagicMock()
        view.show_versement_history = MagicMock()
        view.show_free_versement_history = MagicMock()

        facture_item = QTableWidgetItem("F-000101")
        facture_item.setData(Qt.UserRole, 101)
        facture_item.setData(Qt.UserRole + 1, "FACTURE")
        view.table.setItem(0, 0, facture_item)
        versement_item = QTableWidgetItem("V-000041")
        versement_item.setData(Qt.UserRole, 41)
        versement_item.setData(Qt.UserRole + 1, "VERSEMENT")
        versement_item.setData(Qt.UserRole + 3, 41)
        view.table.setItem(1, 0, versement_item)
        free_item = QTableWidgetItem("V-000044")
        free_item.setData(Qt.UserRole, 44)
        free_item.setData(Qt.UserRole + 1, "VERSEMENT_LIBRE")
        free_item.setData(Qt.UserRole + 2, 8)
        view.table.setItem(2, 0, free_item)

        DailySalesActions._on_row_double_clicked(view, 0, 0)
        DailySalesActions._on_row_double_clicked(view, 1, 0)
        DailySalesActions._on_row_double_clicked(view, 2, 0)
        DailySalesActions._on_row_double_clicked(view, 0, 9)

        view._show_sale_details.assert_called_once_with(101)
        view.show_versement_history.assert_called_once_with(41)
        view.show_free_versement_history.assert_called_once_with(8)

    def test_daily_sales_direct_actions_block_without_permissions(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
            sales=SimpleNamespace(get_versement_details=MagicMock()),
        )
        view.has_permission = lambda _key: False

        with (
            patch("ui.widgets.sales.sales.daily_sales_actions.PaymentHistoryDialog") as history_dialog,
            patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.warning") as warning,
        ):
            DailySalesActions.show_payment_history(view, 101)
            DailySalesActions.show_versement_history(view, 41)
            DailySalesActions.show_free_versement_history(view, 8)
            DailySalesActions.show_versement_reversal_action(view, 41)
            DailySalesActions.print_versement_document_receipt(view, 41)

        self.assertEqual(warning.call_count, 5)
        history_dialog.assert_not_called()
        view.manager.sales.get_versement_details.assert_not_called()

    def test_daily_sales_versement_buttons_disable_each_denied_permission(self):
        sale = {
            "id": 44,
            "source_id": 44,
            "versement_id": 44,
            "activity_document_type": "VERSEMENT",
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "client_id": 8,
            "remaining_amount": 2500,
            "paid_amount": 7000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock())
        )
        view.has_permission = lambda key: key == PERM_VERSEMENT_VIEW
        view.show_versement_history = MagicMock()
        view._print_versement_action_receipt = MagicMock()
        view.show_versement_reversal_action = MagicMock()
        view.withdraw_free_versement = MagicMock()

        widget = DailySalesActions._build_action_buttons(view, sale)
        self.addCleanup(widget.deleteLater)
        buttons = {button.property("permission_key"): button for button in widget.findChildren(QPushButton)}

        self.assertTrue(buttons[PERM_VERSEMENT_VIEW].isEnabled())
        self.assertFalse(buttons[PERM_VERSEMENT_PRINT].isEnabled())
        self.assertFalse(buttons[PERM_VERSEMENT_REVERSE_PAYMENT].isEnabled())
        self.assertFalse(buttons[PERM_VERSEMENT_WITHDRAW_FREE].isEnabled())
        self.assertIn("Acces refuse", buttons[PERM_VERSEMENT_PRINT].toolTip())
        buttons[PERM_VERSEMENT_VIEW].click()
        buttons[PERM_VERSEMENT_PRINT].click()
        buttons[PERM_VERSEMENT_REVERSE_PAYMENT].click()
        buttons[PERM_VERSEMENT_WITHDRAW_FREE].click()
        view.show_versement_history.assert_called_once_with(44)
        view._print_versement_action_receipt.assert_not_called()
        view.show_versement_reversal_action.assert_not_called()
        view.withdraw_free_versement.assert_not_called()

    def test_daily_sales_reversal_action_opens_payment_history_reversal_flow(self):
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()
        view.load_sales = MagicMock()

        with patch("ui.widgets.sales.sales.daily_sales_actions.PaymentHistoryDialog") as history_dialog:
            dialog = history_dialog.return_value
            dialog._open_reverse_versement_payment_dialog = MagicMock()

            DailySalesActions.show_versement_reversal_action(view, 41)

        history_dialog.assert_called_once_with(None, view.manager, parent=view, versement_id=41)
        dialog._open_reverse_versement_payment_dialog.assert_called_once()
        dialog.close.assert_called_once()
        view.load_sales.assert_called_once_with(reset=False)

    def test_print_free_versement_receipt_uses_free_receipt_template(self):
        payment = {
            "id": 44,
            "client_id": 2,
            "client_name": "Aya",
            "phone": "0555",
            "document_type": "VERSEMENT_LIBRE",
            "payment_type": "VERSEMENT_LIBRE",
            "versement_operation_id": 14,
            "operation_number": "VL-000014",
            "amount": 6000,
            "remaining_amount": 6000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_global_versement_receipt",
            return_value=os.path.join(directory, "free.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ):
            DailySalesActions.print_free_versement_receipt(view, payment)

        data = generate.call_args.args[0]
        self.assertEqual(data["customer_name"], "Aya")
        self.assertIn("payment_date", data["versements"][0])
        self.assertEqual(data["versements"][0]["used_amount"], 0)
        self.assertEqual(data["versements"][0]["remaining_amount"], 6000)
        self.assertEqual(data["versements"][0]["document_type"], "VERSEMENT_LIBRE")

    def test_print_free_versement_direct_pdf_uses_configured_printer_and_skips_open(self):
        payment = {
            "id": 44,
            "client_id": 2,
            "client_name": "Aya",
            "phone": "0555",
            "document_type": "VERSEMENT_LIBRE",
            "payment_type": "VERSEMENT_LIBRE",
            "amount": 6000,
            "remaining_amount": 6000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()
        view.btn_direct_pdf_print = SimpleNamespace(isChecked=lambda: True)

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {"printer_name": "Office PDF"}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_global_versement_receipt",
            return_value=os.path.join(directory, "free.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ) as open_url:
            DailySalesActions.print_free_versement_receipt(view, payment)

        self.assertEqual(generate.call_args.kwargs["direct_printer_name"], "Office PDF")
        open_url.assert_not_called()

    def test_print_free_versement_receipt_accepts_activity_marked_row(self):
        payment = {
            "id": 45,
            "client_id": 2,
            "client_name": "Aya",
            "phone": "0555",
            "activity_document_type": "VERSEMENT_LIBRE",
            "is_free_versement_activity": True,
            "operation_number": "VL-000045",
            "display_paid_amount": 7000,
            "remaining_amount": 7000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_global_versement_receipt",
            return_value=os.path.join(directory, "free.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information",
        ) as information:
            DailySalesActions.print_free_versement_receipt(view, payment)

        information.assert_not_called()
        data = generate.call_args.args[0]
        self.assertEqual(data["customer_name"], "Aya")
        self.assertEqual(data["versements"][0]["amount"], 7000)
        self.assertEqual(data["versements"][0]["operation_number"], "VL-000045")

    def test_print_versement_document_receipt_falls_back_to_free_row_data(self):
        payment = {
            "id": 45,
            "client_id": 2,
            "client_name": "Aya",
            "phone": "0555",
            "activity_document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "operation_number": "VL-000045",
            "display_paid_amount": 7000,
            "remaining_amount": 7000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_global_versement_receipt",
            return_value=os.path.join(directory, "free.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information",
        ) as information:
            DailySalesActions.print_versement_document_receipt(view, payment)

        information.assert_not_called()
        data = generate.call_args.args[0]
        self.assertEqual(data["customer_name"], "Aya")
        self.assertEqual(data["versements"][0]["document_type"], "VERSEMENT_LIBRE")

    def test_print_free_versement_receipt_accepts_legacy_vrs_free_row_with_zero_links(self):
        payment = {
            "id": 46,
            "client_id": "2",
            "client_name": "Aya",
            "phone": "0555",
            "sale_id": "0",
            "inventory_id": "0",
            "operation_number": "VRS-000046",
            "amount": 8000,
            "remaining_amount": 8000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_global_versement_receipt",
            return_value=os.path.join(directory, "free.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information",
        ) as information:
            DailySalesActions.print_free_versement_receipt(view, payment)

        information.assert_not_called()
        data = generate.call_args.args[0]
        self.assertEqual(data["versements"][0]["operation_number"], "VRS-000046")
        self.assertEqual(data["versements"][0]["document_type"], "VERSEMENT_LIBRE")
        self.assertEqual(data["versements"][0]["payment_type"], "VERSEMENT_LIBRE")

    def test_print_free_versement_receipt_routes_product_activity_to_product_receipt(self):
        payment = {
            "id": 321,
            "client_id": 2,
            "client_name": "Aya",
            "activity_document_type": "VERSEMENT_PRODUIT",
            "is_payment_activity": True,
            "amount": 5000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()
        view.print_versement_receipt = MagicMock()

        with patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information") as information:
            DailySalesActions.print_free_versement_receipt(view, payment)

        view.print_versement_receipt.assert_called_once_with(321)
        information.assert_not_called()

    def test_print_versement_document_receipt_routes_product_activity_to_sale_receipt(self):
        payment = {
            "id": 321,
            "client_id": 2,
            "client_name": "Aya",
            "activity_document_type": "VERSEMENT_PRODUIT",
            "is_payment_activity": True,
            "amount": 5000,
        }
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace()
        view.print_versement_receipt = MagicMock()

        with patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information") as information:
            DailySalesActions.print_versement_document_receipt(view, payment)

        view.print_versement_receipt.assert_called_once_with(321)
        information.assert_not_called()

    def test_withdraw_top_level_free_versement_activity_records_wallet_use_audit(self):
        payment = {
            "id": 44,
            "source_id": 44,
            "versement_id": 44,
            "client_id": 2,
            "client_name": "Aya",
            "activity_document_type": "VERSEMENT_LIBRE",
            "document_type": "VERSEMENT_LIBRE",
            "versement_type": "VERSEMENT_LIBRE",
            "payment_type": "VERSEMENT_LIBRE",
            "is_free_versement_activity": True,
            "amount": 6000,
            "remaining_amount": 2500,
        }
        client_payments = SimpleNamespace(withdraw_deposits=MagicMock(return_value=91))
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(client_payments=client_payments)
        view.load_sales = MagicMock()

        with (
            patch("ui.widgets.sales.sales.daily_sales_actions.TransactionDialog") as transaction_dialog,
            patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information"),
        ):
            DailySalesActions.withdraw_free_versement(view, payment)

        client_payments.withdraw_deposits.assert_called_once()
        kwargs = client_payments.withdraw_deposits.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 2)
        self.assertEqual(kwargs["amount"], 2500)
        self.assertEqual(kwargs["selected_deposits"][0]["client_versement_id"], 44)
        self.assertEqual(kwargs["selected_deposits"][0]["source_kind"], "CLIENT_VERSEMENT")
        self.assertEqual(kwargs["selected_deposits"][0]["document_type"], "VERSEMENT")
        self.assertEqual(kwargs["selected_deposits"][0]["versement_type"], "VERSEMENT_LIBRE")
        self.assertIn("Retrait / abandon", kwargs["notes"])
        transaction_dialog.assert_not_called()
        view.load_sales.assert_called_once_with(reset=False)

    def test_free_available_amount_respects_zero_remaining_for_free_versement(self):
        payment = {
            "id": 332,
            "payment_id": 332,
            "client_id": 268,
            "activity_document_type": "VERSEMENT_LIBRE",
            "document_type": "VERSEMENT_LIBRE",
            "payment_type": "VERSEMENT_LIBRE",
            "amount": 15000,
            "total_amount": 15000,
            "paid_amount": 15000,
            "remaining_amount": 0,
        }

        self.assertEqual(DailySalesActions._free_available_amount(payment), 0.0)

    def test_withdraw_free_versement_uses_selected_free_balance(self):
        payment = {
            "id": 44,
            "client_id": 2,
            "client_name": "Aya",
            "document_type": "VERSEMENT_LIBRE",
            "payment_type": "VERSEMENT_LIBRE",
            "amount": 6000,
            "remaining_amount": 2500,
        }
        client_payments = SimpleNamespace(withdraw_deposits=MagicMock(return_value=91))
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            client_payments=client_payments,
            treasury=SimpleNamespace(get_all_locations=MagicMock(return_value=[{"id": 3, "name": "Caisse", "type": "REGISTER"}])),
            currencies=SimpleNamespace(get_all_currencies=MagicMock(return_value=[{"id": 1, "code": "DZD"}])),
        )
        view.load_sales = MagicMock()
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_data.return_value = {
            "amount": 2500,
            "currency_id": 1,
            "notes": "retour",
            "apply_caisse": True,
            "location_id": 3,
            "selected_deposits": [payment],
        }

        with (
            patch("ui.widgets.sales.sales.daily_sales_actions.TransactionDialog", return_value=dialog),
            patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.information"),
        ):
            DailySalesActions.withdraw_free_versement(view, payment)

        kwargs = client_payments.withdraw_deposits.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 2)
        self.assertEqual(kwargs["amount"], 2500)
        self.assertEqual(kwargs["selected_deposits"], [payment])
        self.assertEqual(kwargs["cash_transaction"]["location_id"], 3)
        self.assertEqual(kwargs["cash_transaction"]["currency_id"], 1)
        self.assertIn("Restitution Versement libre", kwargs["cash_transaction"]["description"])
        view.load_sales.assert_called_once_with(reset=False)

class SaleDetailsDialogBehaviorTests(QtWidgetTestCase):
    def test_sale_details_renders_inventory_context_for_sold_item(self):
        inventory = MagicMock()
        inventory.get_item_by_id.return_value = {
            "category_name": "Bracelet",
            "metal_type_name": "Gold 18k",
            "supplier_name": "Atlas",
        }
        details = {
            "id": 18,
            "items": [{"inventory_id": 7, "item_name": "Chain", "sold_weight": 2.5, "sold_price": 3000}],
        }

        dialog = SaleDetailsDialog(SimpleNamespace(inventory=inventory), details)
        self.addCleanup(dialog.close)

        self.assertIn("Chain", dialog.table.item(0, 1).text())
        self.assertIn("Bracelet", dialog.table.item(0, 1).text())
        self.assertEqual(dialog.table.item(0, 3).text(), "2.50 g")

    def test_single_label_uses_sold_price_and_weight_from_sale(self):
        full_item = {"barcode": "B-7", "selling_price": 10, "weight": 1}
        inventory = MagicMock()
        inventory.get_item_by_id.return_value = full_item
        dialog = SimpleNamespace(
            manager=SimpleNamespace(inventory=inventory),
            get_label_config=lambda: {"printer_name": "Label"},
        )
        sold_item = {"inventory_id": 7, "sold_price": 8500, "sold_weight": 3.4}

        with patch("ui.widgets.sales.sales.sale_details_dialog.LabelPrintPreviewDialog") as preview:
            SaleDetailsDialog.open_single_barcode_dialog(dialog, sold_item)

        passed_item = preview.call_args.args[1]
        self.assertEqual(passed_item["selling_price"], 8500)
        self.assertEqual(passed_item["weight"], 3.4)
        preview.return_value.exec.assert_called_once_with()

    def test_batch_label_print_warns_when_no_printer_is_configured(self):
        dialog = SimpleNamespace(
            details={"items": [{"barcode": "A"}]},
            get_label_config=lambda: {"printer_name": ""},
        )

        with (
            patch("ui.widgets.sales.sales.sale_details_dialog.QMessageBox.warning") as warning,
            patch("ui.widgets.sales.sales.sale_details_dialog.LocalLabelPrinter.send_to_printer") as send,
        ):
            SaleDetailsDialog.open_all_barcodes_dialog(dialog)

        warning.assert_called_once()
        send.assert_not_called()

    def test_batch_label_print_reports_service_failure_without_raising(self):
        dialog = SimpleNamespace(
            details={"items": [{"barcode": "A", "sold_price": 50}]},
            manager=SimpleNamespace(inventory=MagicMock()),
            get_label_config=lambda: {"printer_name": "Label"},
        )

        with (
            patch("ui.widgets.sales.sales.sale_details_dialog.LocalLabelPrinter.create_jewelry_label", side_effect=OSError("offline")),
            patch("ui.widgets.sales.sales.sale_details_dialog.QMessageBox.information") as information,
            patch("builtins.print"),
        ):
            SaleDetailsDialog.open_all_barcodes_dialog(dialog)

        information.assert_called_once()
        self.assertIn("0/1", information.call_args.args[2])


class InvoiceDialogsBehaviorTests(QtWidgetTestCase):
    def test_invoice_items_uses_saved_notes_and_pdf_history_preference(self):
        manager = SimpleNamespace(invoice_notes=SimpleNamespace(get_all_notes=lambda: ["Gift", "Sized"]))
        sale = {"id": 3, "items": [{"item_name": "Ring"}]}

        with patch(
            "ui.widgets.sales.sales.invoice_dialogs.PdfHelper.load_pdf_config",
            return_value=({}, {"display": {"show_history": False}}),
        ):
            dialog = InvoiceItemsDialog(sale, manager)
        self.addCleanup(dialog.close)

        dialog.inputs[0].setCurrentText("Gift")
        self.assertEqual(dialog.get_modified_items()[0]["custom_note"], "Gift")
        self.assertFalse(dialog.should_show_history())
        self.assertNotIn("custom_note", sale["items"][0])

    def test_invoice_dialog_hides_full_initial_payment_from_history(self):
        manager = SimpleNamespace(invoice_notes=SimpleNamespace(get_all_notes=lambda: []))
        sale = {
            "id": 3,
            "sale_date": datetime.datetime(2026, 5, 24, 9, 0),
            "final_amount": 20000,
            "paid_amount": 20000,
            "remaining_amount": 0,
            "remaining_weight": 0,
            "total_weight": 2.0,
            "payment_status": "Paid",
            "items": [{"item_name": "Ring"}],
            "payments_history": [{
                "id": 9,
                "document_type": "VERSEMENT_PRODUIT",
                "payment_type": "PAIEMENT_FACTURE",
                "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                "amount": 20000,
                "weight": 2.0,
                "operation_number": "VRS-000009",
            }],
        }

        with patch(
            "ui.widgets.sales.sales.invoice_dialogs.PdfHelper.load_pdf_config",
            return_value=({}, {"display": {"show_history": True}}),
        ):
            dialog = InvoiceItemsDialog(sale, manager)
        self.addCleanup(dialog.close)

        self.assertFalse(dialog.chk_show_history.isEnabled())
        self.assertFalse(dialog.should_show_history())
        self.assertEqual(dialog.get_printable_payment_history(), [])

    def test_invoice_dialog_keeps_real_partial_facture_versement_history(self):
        manager = SimpleNamespace(invoice_notes=SimpleNamespace(get_all_notes=lambda: []))
        sale = {
            "id": 3,
            "sale_date": datetime.datetime(2026, 5, 24, 9, 0),
            "final_amount": 20000,
            "paid_amount": 20000,
            "remaining_amount": 0,
            "remaining_weight": 0,
            "total_weight": 2.0,
            "payment_status": "Paid",
            "items": [{"item_name": "Ring"}],
            "payments_history": [
                {
                    "id": 9,
                    "document_type": "VERSEMENT_PRODUIT",
                    "payment_type": "ACOMPTE_PRODUIT",
                    "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                    "amount": 5000,
                    "weight": 0.5,
                },
                {
                    "id": 10,
                    "document_type": "VERSEMENT_LIBRE",
                    "payment_type": "VERSEMENT_LIBRE",
                    "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                    "amount": 3000,
                },
                {
                    "id": 11,
                    "document_type": "CREDIT_CLIENT",
                    "payment_type": "LEGACY_CLIENT_CREDIT",
                    "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                    "amount": 2000,
                },
            ],
        }

        with patch(
            "ui.widgets.sales.sales.invoice_dialogs.PdfHelper.load_pdf_config",
            return_value=({}, {"display": {"show_history": True}}),
        ):
            dialog = InvoiceItemsDialog(sale, manager)
        self.addCleanup(dialog.close)

        self.assertTrue(dialog.chk_show_history.isEnabled())
        self.assertTrue(dialog.should_show_history())
        self.assertEqual([payment["id"] for payment in dialog.get_printable_payment_history()], [9])

    def test_adding_note_updates_each_item_selector(self):
        note_store = SimpleNamespace(add_note=MagicMock(return_value=True))
        inputs = [MagicMock(), MagicMock()]
        dialog = SimpleNamespace(
            manager=SimpleNamespace(invoice_notes=note_store),
            inputs=inputs,
            saved_notes=["", "Old"],
        )

        with (
            patch("ui.widgets.sales.sales.invoice_dialogs.AddNoteDialog") as note_dialog,
            patch("ui.widgets.sales.sales.invoice_dialogs.QMessageBox.information") as information,
        ):
            note_dialog.return_value.exec.return_value = QDialog.Accepted
            note_dialog.return_value.get_text.return_value = "New"
            InvoiceItemsDialog.add_new_note_to_db(dialog)

        note_store.add_note.assert_called_once_with("New")
        self.assertEqual(dialog.saved_notes, ["", "New", "Old"])
        for combo in inputs:
            combo.addItems.assert_called_once_with(["", "New", "Old"])
            combo.setCurrentText.assert_called_once_with("New")
        information.assert_called_once()

    def test_add_note_text_is_trimmed_before_storage(self):
        dialog = SimpleNamespace(input_note=SimpleNamespace(text=lambda: "  Resized  "))

        self.assertEqual(AddNoteDialog.get_text(dialog), "Resized")


class PaymentHistoryDialogBehaviorTests(QtWidgetTestCase):
    def test_history_displays_distinct_versement_number_and_related_payment(self):
        payment = {
            "id": 12,
            "operation_number": "VRS-000003",
            "document_type": "VERSEMENT_PRODUIT",
            "payment_type": "ACOMPTE_PRODUIT",
            "payment_date": datetime.datetime(2026, 5, 24, 13, 15),
            "amount": 9000,
            "weight": 1.25,
            "note": "Advance",
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(
                get_sale_details=lambda _sale_id: {
                    "client_name": "Aya",
                    "final_amount": 20000,
                    "paid_amount": 9000,
                    "remaining_amount": 11000,
                    "payment_status": "Partial",
                    "payments_history": [payment],
                }
            )
        )

        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.item(0, 0).text(), "VRS-000003\nPaiement #12")
        self.assertEqual(dialog.table.item(0, 1).text(), "2026-05-24 13:15")
        self.assertIn("Vente #00321", dialog.windowTitle())

    def test_facture_from_product_versement_displays_source_payments(self):
        payment = {
            "id": 16,
            "operation_number": "V-000006",
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "payment_date": datetime.datetime(2026, 6, 7, 11, 59),
            "amount": 25000,
            "amount_base": 25000,
            "paid_weight": 0.598,
            "metal_rate_reference": 41806.02,
            "note": "Creer un versement #5",
        }
        details = {
            "id": 332,
            "client_name": "Aya",
            "document_number": "F-000012",
            "source_versement_id": 5,
            "final_amount": 58910.38,
            "paid_amount": 58910.38,
            "remaining_amount": 0,
            "remaining_weight": 0,
            "payment_status": "Paid",
            "payments_history": [payment],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))

        dialog = PaymentHistoryDialog(332, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 0).text(), "V-000006\nPaiement #16")
        self.assertEqual(dialog.table.item(0, 2).text(), "Paiement du versement")
        self.assertEqual(dialog.table.item(0, 4).text(), "0.598 g")
        self.assertIn("total 25,000.00 DA / 0.598 g", dialog.payments_title.text())
        self.assertFalse(dialog.lbl_empty.isVisible())

    def test_facture_from_versement_history_filters_and_shows_all_product_payments(self):
        details = {
            "id": 332,
            "client_name": "Aya",
            "document_number": "F-000012",
            "source_versement_id": 5,
            "final_amount": 35000,
            "paid_amount": 35000,
            "remaining_amount": 0,
            "remaining_weight": 0,
            "payment_status": "Paid",
            "payments_history": [
                {
                    "id": 16,
                    "operation_number": "V-000005",
                    "payment_document_type": "PAIEMENT_VERSEMENT",
                    "payment_date": datetime.datetime(2026, 6, 7, 11, 59),
                    "amount": 20000,
                    "amount_base": 20000,
                    "paid_weight": 2.0,
                    "metal_rate_reference": 10000,
                    "note": "Paiement initial",
                },
                {
                    "id": 17,
                    "operation_number": "V-000005",
                    "document_type": "VERSEMENT_PRODUIT",
                    "payment_type": "PAIEMENT_FACTURE",
                    "payment_date": datetime.datetime(2026, 6, 8, 9, 30),
                    "amount": 15000,
                    "weight": 1.25,
                    "note": "Solde",
                },
                {
                    "id": 18,
                    "document_type": "VERSEMENT_LIBRE",
                    "payment_type": "VERSEMENT_LIBRE",
                    "amount": 5000,
                },
                {
                    "id": 19,
                    "document_type": "CREDIT_CLIENT",
                    "payment_type": "LEGACY_CLIENT_CREDIT",
                    "amount": 3000,
                },
            ],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))

        dialog = PaymentHistoryDialog(332, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertEqual(dialog.table.item(0, 0).text(), "V-000005\nPaiement #16")
        self.assertEqual(dialog.table.item(0, 2).text(), "Paiement du versement")
        self.assertEqual(dialog.table.item(0, 4).text(), "2.000 g")
        self.assertEqual(dialog.table.item(0, 5).text(), "10,000.00 DA/g")
        self.assertEqual(dialog.table.item(1, 0).text(), "V-000005\nPaiement #17")
        self.assertEqual(dialog.table.item(1, 2).text(), "Versement sur produit")
        self.assertEqual(dialog.table.item(1, 4).text(), "1.250 g")
        self.assertEqual(dialog.table.item(1, 5).text(), "12,000.00 DA/g")
        self.assertIn("total 35,000.00 DA / 3.250 g", dialog.payments_title.text())
        self.assertTrue(dialog.btn_print.isEnabled())
        self.assertFalse(dialog.btn_add_versement.isEnabled())

    def test_missing_sale_details_opens_empty_history_instead_of_crashing(self):
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=lambda _sale_id: None))

        dialog = PaymentHistoryDialog(404, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertFalse(dialog.btn_add_versement.isEnabled())

    def test_payment_history_exposes_details_and_add_versement_action(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
            "items": [{
                "item_name": "Bague Lotus",
                "category_name": "Bagues",
                "metal_invoice_name": "Or",
                "inventory_metal_purity": 750,
                "supplier_name": "Atelier Nord",
                "sold_weight": 2.0,
                "sold_price": 20000,
                "item_paid_weight": 0.5,
                "is_delivered": True,
            }],
            "payments_history": [],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=lambda _sale_id: details))

        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        self.assertTrue(dialog.btn_add_versement.isEnabled())
        self.assertIn("produit", dialog.btn_add_versement.text().lower())
        self.assertTrue(dialog.windowState() & Qt.WindowMaximized)
        self.assertIn("Reste", dialog.lbl_remaining.text())
        self.assertEqual(dialog.items_table.rowCount(), 1)
        article_text = dialog.items_table.item(0, 0).text()
        self.assertIn("Bague Lotus", article_text)
        self.assertIn("Bagues", article_text)
        self.assertIn("750", article_text)
        self.assertIn("Atelier Nord", article_text)

    def test_versement_history_displays_full_item_metadata_and_selectable_cells(self):
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "total_amount": 50000,
            "paid_amount": 20000,
            "remaining_amount": 30000,
            "total_weight": 5,
            "paid_weight": 2,
            "remaining_weight": 3,
            "status": "OPEN",
            "items": [{
                "description": "Reservation mariage",
                "item_name": "Bague Lotus",
                "item_barcode": "BR-007",
                "category_name": "Bagues",
                "metal_invoice_name": "Or",
                "metal_purity": 750,
                "supplier_name": "Atelier Nord",
                "location_name": "Vitrine A",
                "total_weight": 5,
                "paid_weight": 2,
                "total_amount": 50000,
                "item_paid_amount": 20000,
                "item_remaining_amount": 30000,
                "remaining_weight": 3,
            }],
            "payments_history": [],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)))

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        article_text = dialog.items_table.item(0, 0).text()
        self.assertIn("Bague Lotus", article_text)
        self.assertIn("Code: BR-007", article_text)
        self.assertIn("Reservation mariage", article_text)
        self.assertIn("Bagues", article_text)
        self.assertIn("750", article_text)
        self.assertIn("Atelier Nord", article_text)
        self.assertIn("Vitrine A", article_text)
        self.assertTrue(dialog.items_table.editTriggers() & QAbstractItemView.DoubleClicked)
        self.assertTrue(dialog.table.editTriggers() & QAbstractItemView.DoubleClicked)

    def test_sale_versement_entry_does_not_offer_free_deposit_mode(self):
        details = {
            "id": 321,
            "client_id": 8,
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
        }

        dialog = VersementEntryDialog(details, SimpleNamespace(), allow_free=False)
        self.addCleanup(dialog.close)

        modes = [dialog.combo_mode.itemData(index) for index in range(dialog.combo_mode.count())]
        self.assertEqual(modes, [VersementEntryDialog.MODE_SALE])

    def test_versement_entry_dialog_is_compact_top_aligned_and_has_keyboards(self):
        details = {
            "id": 321,
            "client_id": 8,
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
            "items": [
                {
                    "item_name": "Bracelet",
                    "category_name": "Bracelets",
                    "metal_invoice_name": "Or",
                    "metal_purity": 750,
                    "supplier_name": "Atelier",
                }
            ],
        }

        dialog = VersementEntryDialog(details, SimpleNamespace())
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()

        self.assertFalse(dialog.windowState() & Qt.WindowMaximized)
        self.assertLessEqual(dialog.height(), 560)
        self.assertEqual(dialog.y(), 0)
        self.assertTrue(dialog.btn_amount_numpad.isEnabled())
        self.assertTrue(dialog.btn_rate_numpad.isEnabled())
        self.assertTrue(dialog.btn_purity_numpad.isEnabled())
        self.assertTrue(dialog.btn_keyboard.isEnabled())
        product_text = dialog.lbl_product_info.text()
        self.assertIn("Bracelet", product_text)
        self.assertIn("Bracelets", product_text)
        self.assertIn("750", product_text)
        self.assertIn("Atelier", product_text)

    def test_versement_entry_keyboard_button_opens_virtual_keyboard(self):
        details = {
            "id": 321,
            "client_id": 8,
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
        }
        dialog = VersementEntryDialog(details, SimpleNamespace())
        self.addCleanup(dialog.close)

        with patch("ui.widgets.sales.sales.payment_history_dialog.VirtualKeyboardDialog") as keyboard:
            dialog.show_virtual_keyboard()

        keyboard.assert_called_once_with(dialog)
        keyboard.return_value.show.assert_called_once_with()
        keyboard.return_value.raise_.assert_called_once_with()

    def test_numeric_keypad_updates_spin_value(self):
        details = {
            "id": 321,
            "client_id": 8,
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
        }
        dialog = VersementEntryDialog(details, SimpleNamespace())
        self.addCleanup(dialog.close)

        with patch("ui.widgets.sales.sales.payment_history_dialog.VirtualNumpad") as numpad:
            pad = numpad.return_value
            pad.exec.return_value = QDialog.Accepted
            pad.get_value.return_value = "12345.50"

            dialog._open_spin_numpad(dialog.spin_amount, "Saisir le montant")

        self.assertEqual(dialog.spin_amount.value(), 12345.50)

    def test_add_sale_versement_uses_rate_and_refreshes_history(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_amount": 15000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
            "items": [{"item_name": "Bague", "sold_weight": 2.0, "sold_price": 20000, "item_paid_weight": 0.5}],
            "payments_history": [],
        }
        updated = dict(
            details,
            paid_amount=10000,
            remaining_amount=10000,
            remaining_weight=1.0,
            items=[{"item_name": "Bague", "sold_weight": 2.0, "sold_price": 20000, "item_paid_weight": 1.0}],
            payments_history=[{
                "id": 3,
                "amount": 5000,
                "weight": 0.5,
                "payment_date": "2026-05-30",
                "document_type": "VERSEMENT_PRODUIT",
                "payment_type": "ACOMPTE_PRODUIT",
            }],
        )
        sales = SimpleNamespace(
            get_sale_details=MagicMock(side_effect=[details, updated]),
            add_payment=MagicMock(return_value=True),
        )
        manager = SimpleNamespace(sales=sales)
        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementEntryDialog") as entry_dialog,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information"),
        ):
            entry_dialog.MODE_SALE = "SALE"
            entry_dialog.MODE_FREE = "FREE"
            entry = entry_dialog.return_value
            entry.exec.return_value = QDialog.Accepted
            entry.get_payment_data.return_value = {
                "mode": "SALE",
                "amount": 5000.0,
                "current_gold_rate": 12000.0,
                "apply_caisse": False,
                "notes": "part",
            }

            dialog._open_add_versement_dialog()

        entry_dialog.assert_called_once()
        self.assertFalse(entry_dialog.call_args.kwargs["allow_free"])
        sales.add_payment.assert_called_once()
        args, kwargs = sales.add_payment.call_args
        self.assertEqual(args[:2], (321, 5000.0))
        self.assertEqual(kwargs["current_gold_rate"], 12000.0)
        self.assertEqual(kwargs["notes"], "part")
        self.assertEqual(sales.get_sale_details.call_count, 2)
        self.assertIn("10,000.00", dialog.lbl_remaining.text())
        self.assertIn("reste 1.000 g", dialog.lbl_weight.text())
        self.assertEqual(dialog.items_table.item(0, 3).text(), "1.000 g")
        self.assertEqual(dialog.items_table.item(0, 4).text(), "1.000 g")

    def test_full_initial_facture_does_not_show_fake_versement_history(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "sale_date": datetime.datetime(2026, 5, 24, 9, 0),
            "final_amount": 20000,
            "paid_amount": 20000,
            "remaining_amount": 0,
            "remaining_weight": 0,
            "total_weight": 2.0,
            "payment_status": "Paid",
            "items": [{"item_name": "Bague", "sold_weight": 2.0, "sold_price": 20000, "item_paid_weight": 2.0}],
            "payments_history": [{
                "id": 5,
                "document_type": "VERSEMENT_PRODUIT",
                "payment_type": "PAIEMENT_FACTURE",
                "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                "amount": 20000,
                "weight": 2.0,
            }],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))

        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertFalse(dialog.btn_add_versement.isEnabled())
        self.assertFalse(dialog.btn_print.isEnabled())
        self.assertIn("sans versement produit", dialog.lbl_empty.text())

    def test_paid_partial_facture_keeps_product_versement_history(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "sale_date": datetime.datetime(2026, 5, 24, 9, 0),
            "final_amount": 20000,
            "paid_amount": 20000,
            "remaining_amount": 0,
            "remaining_weight": 0,
            "total_weight": 2.0,
            "payment_status": "Paid",
            "items": [{"item_name": "Bague", "sold_weight": 2.0, "sold_price": 20000, "item_paid_weight": 2.0}],
            "payments_history": [
                {
                    "id": 5,
                    "document_type": "VERSEMENT_PRODUIT",
                    "payment_type": "ACOMPTE_PRODUIT",
                    "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                    "amount": 5000,
                    "weight": 0.5,
                },
                {
                    "id": 6,
                    "document_type": "VERSEMENT_PRODUIT",
                    "payment_type": "PAIEMENT_FACTURE",
                    "payment_date": datetime.datetime(2026, 5, 30, 11, 0),
                    "amount": 15000,
                    "weight": 1.5,
                },
            ],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))

        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertIn("Versement sur produit", dialog.table.item(1, 2).text())
        self.assertTrue(dialog.btn_print.isEnabled())

    def test_credit_client_history_uses_credit_labels_and_disables_versement_print(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "source_type": "LEGACY_CLIENT_CREDIT",
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_amount": 15000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
            "payments_history": [{
                "id": 5,
                "document_type": "CREDIT_CLIENT",
                "payment_type": "LEGACY_CLIENT_CREDIT",
                "payment_date": datetime.datetime(2026, 5, 24, 9, 0),
                "amount": 5000,
                "weight": 0.5,
            }],
        }
        manager = SimpleNamespace(sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)))

        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        self.assertIn("credit", dialog.btn_add_versement.text().lower())
        self.assertIn("Reglement credit client", dialog.table.item(0, 2).text())
        self.assertFalse(dialog.btn_print.isEnabled())

    def test_payment_history_buttons_expose_static_versement_permissions(self):
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "total_amount": 12500,
            "paid_amount": 5000,
            "remaining_amount": 7500,
            "total_weight": 2.5,
            "paid_weight": 1.0,
            "remaining_weight": 1.5,
            "payments_history": [],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.property("permission_scope_key"), "nav_versement")
        self.assertEqual(dialog.btn_add_versement.property("permission_key"), PERM_VERSEMENT_ADD)
        self.assertEqual(dialog.btn_print.property("permission_key"), PERM_VERSEMENT_PRINT)
        self.assertEqual(dialog.btn_reverse_payment.property("permission_key"), PERM_VERSEMENT_REVERSE_PAYMENT)
        self.assertEqual(dialog.btn_settle_versement.property("permission_key"), PERM_VERSEMENT_REGULARISE_FACTURE)
        self.assertEqual(dialog.btn_create_facture.property("permission_key"), PERM_VERSEMENT_CREATE_FACTURE)

    def test_payment_history_versement_actions_respect_parent_permissions(self):
        class PermissionParent(QWidget):
            def has_permission(self, _key):
                return False

        payment = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 2.5,
            "source_type": "CASH",
            "payment_method": "CASH",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "PAID",
            "total_amount": 12500,
            "paid_amount": 12500,
            "remaining_amount": 0,
            "total_weight": 2.5,
            "paid_weight": 2.5,
            "remaining_weight": 0,
            "payments_history": [payment],
        }
        parent = PermissionParent()
        self.addCleanup(parent.deleteLater)
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, parent=parent, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertFalse(dialog.btn_add_versement.isEnabled())
        self.assertFalse(dialog.btn_print.isEnabled())
        self.assertFalse(dialog.btn_reverse_payment.isEnabled())
        self.assertFalse(dialog.btn_create_facture.isVisible())
        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.warning") as warning,
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementPaymentReversalDialog") as reversal_dialog,
        ):
            dialog._open_add_versement_dialog()
            dialog.print_receipt_via_parent()
            dialog._create_facture_from_versement()
            dialog._open_reverse_versement_payment_dialog()

        self.assertEqual(warning.call_count, 4)
        reversal_dialog.assert_not_called()
        manager.client_payments.reverse_versement_payment.assert_not_called()

    def test_final_internal_versement_payment_offers_facture_creation(self):
        from database.system_logger import active_user_id

        active_user_token = active_user_id.set(None)
        self.addCleanup(active_user_id.reset, active_user_token)

        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "total_amount": 12500,
            "paid_amount": 5000,
            "remaining_amount": 7500,
            "total_weight": 2.5,
            "paid_weight": 1.0,
            "remaining_weight": 1.5,
            "payments_history": [],
        }
        completed = dict(
            details,
            status="PAID",
            paid_amount=12500,
            remaining_amount=0,
            paid_weight=2.5,
            remaining_weight=0,
            payments_history=[{
                "id": 77,
                "payment_document_type": "PAIEMENT_VERSEMENT",
                "amount_base": 7500,
                "paid_weight": 1.5,
                "source_type": "CASH",
                "payment_method": "CASH",
            }],
        )
        invoiced = dict(completed, status="INVOICED", linked_sale_id=55, facture_number="F-000055")
        sales = SimpleNamespace(
            get_versement_details=MagicMock(side_effect=[details, completed, invoiced]),
            create_facture_from_versement=MagicMock(return_value=(True, 55)),
        )
        client_payments = SimpleNamespace(
            add_versement_payment=MagicMock(return_value=77),
            reverse_versement_payment=MagicMock(),
        )
        manager = SimpleNamespace(sales=sales, client_payments=client_payments)
        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementPaymentEntryDialog") as entry_dialog,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.question", return_value=QMessageBox.Yes) as question,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information") as information,
        ):
            entry = entry_dialog.return_value
            entry.exec.return_value = QDialog.Accepted
            entry.get_data.return_value = {
                "amount": 7500.0,
                "current_gold_rate": 5000.0,
                "paid_weight": 1.5,
                "apply_caisse": False,
                "notes": "solde",
            }

            dialog._open_add_versement_dialog()

        client_payments.add_versement_payment.assert_called_once()
        sales.create_facture_from_versement.assert_called_once_with(41, user_id=None)
        self.assertEqual(sales.get_versement_details.call_count, 3)
        question.assert_called_once()
        information.assert_called_once()
        self.assertIn("F-000055", information.call_args.args[2])
        self.assertNotIn("#00055", information.call_args.args[2])
        self.assertFalse(dialog.btn_create_facture.isVisible())

    def test_versement_history_shows_each_payment_rate_from_its_record(self):
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "total_amount": 50000,
            "paid_amount": 32000,
            "remaining_amount": 18000,
            "total_weight": 5.0,
            "paid_weight": 3.0,
            "remaining_weight": 2.0,
            "payments_history": [
                {
                    "id": 77,
                    "amount_base": 20000,
                    "paid_weight": 2.0,
                    "metal_rate_reference": 10000,
                    "payment_date": datetime.datetime(2026, 6, 6, 10, 0),
                },
                {
                    "id": 78,
                    "amount_base": 12000,
                    "paid_weight": 1.0,
                    "payment_date": datetime.datetime(2026, 6, 7, 11, 30),
                },
            ],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )
        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertEqual(dialog.table.item(0, 4).text(), "2.000 g")
        self.assertEqual(dialog.table.item(0, 5).text(), "10,000.00 DA/g")
        self.assertEqual(dialog.table.item(1, 4).text(), "1.000 g")
        self.assertEqual(dialog.table.item(1, 5).text(), "12,000.00 DA/g")

    def test_add_weighted_free_versement_creates_free_document_with_weight(self):
        client_payments = SimpleNamespace(
            create_versement=MagicMock(return_value=88),
            create_free_versement=MagicMock(return_value=77),
            get_payments_by_client=MagicMock(return_value=[]),
        )
        manager = SimpleNamespace(client_payments=client_payments)
        dialog = PaymentHistoryDialog(None, manager, client_id=8)
        self.addCleanup(dialog.close)

        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementEntryDialog") as entry_dialog,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information"),
        ):
            entry_dialog.MODE_SALE = "SALE"
            entry_dialog.MODE_FREE = "FREE"
            entry = entry_dialog.return_value
            entry.exec.return_value = QDialog.Accepted
            entry.get_payment_data.return_value = {
                "mode": "FREE",
                "amount": 2500.0,
                "current_gold_rate": 10000.0,
                "purchased_weight": 0.25,
                "metal_purity_at_payment": 750.0,
                "track_weight": True,
                "apply_caisse": False,
                "notes": "avance",
            }

            dialog._open_add_versement_dialog()

        self.assertTrue(entry_dialog.call_args.kwargs["allow_free"])
        client_payments.create_versement.assert_called_once()
        kwargs = client_payments.create_versement.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 8)
        self.assertEqual(kwargs["versement_type"], "VERSEMENT_LIBRE")
        self.assertEqual(kwargs["total_amount"], 2500.0)
        self.assertEqual(kwargs["total_weight"], 0.25)
        self.assertEqual(kwargs["initial_payment_amount"], 2500.0)
        self.assertEqual(kwargs["initial_paid_weight"], 0.25)
        self.assertEqual(kwargs["metal_purity"], 750.0)
        self.assertEqual(kwargs["metal_rate_reference"], 10000.0)
        self.assertIn("Poids acquis", kwargs["notes"])
        client_payments.create_free_versement.assert_not_called()

    def test_add_free_versement_creates_top_level_free_document(self):
        client_payments = SimpleNamespace(
            create_versement=MagicMock(return_value=77),
            create_free_versement=MagicMock(return_value=88),
            get_payments_by_client=MagicMock(return_value=[]),
        )
        manager = SimpleNamespace(client_payments=client_payments)
        dialog = PaymentHistoryDialog(None, manager, client_id=8)
        self.addCleanup(dialog.close)

        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementEntryDialog") as entry_dialog,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information"),
        ):
            entry_dialog.MODE_SALE = "SALE"
            entry_dialog.MODE_FREE = "FREE"
            entry = entry_dialog.return_value
            entry.exec.return_value = QDialog.Accepted
            entry.get_payment_data.return_value = {
                "mode": "FREE",
                "amount": 2500.0,
                "current_gold_rate": 10000.0,
                "purchased_weight": 0.0,
                "metal_purity_at_payment": 750.0,
                "track_weight": False,
                "apply_caisse": False,
                "notes": "avance",
            }

            dialog._open_add_versement_dialog()

        client_payments.create_free_versement.assert_called_once()
        kwargs = client_payments.create_free_versement.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 8)
        self.assertEqual(kwargs["amount"], 2500.0)
        self.assertEqual(kwargs["notes"], "avance")
        client_payments.create_versement.assert_not_called()

    def test_sale_payment_dialog_rejects_free_versement_payload(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "payment_status": "Partial",
            "payments_history": [],
        }
        sales = SimpleNamespace(get_sale_details=MagicMock(return_value=details))
        client_payments = SimpleNamespace(
            create_free_versement=MagicMock(),
            create_versement=MagicMock(),
        )
        manager = SimpleNamespace(sales=sales, client_payments=client_payments)
        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementEntryDialog") as entry_dialog,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.warning") as warning,
        ):
            entry_dialog.MODE_SALE = "SALE"
            entry_dialog.MODE_FREE = "FREE"
            entry = entry_dialog.return_value
            entry.exec.return_value = QDialog.Accepted
            entry.get_payment_data.return_value = {
                "mode": "FREE",
                "amount": 2500.0,
                "current_gold_rate": 10000.0,
                "apply_caisse": False,
                "notes": "avance",
            }

            dialog._open_add_versement_dialog()

        warning.assert_called_once()
        client_payments.create_free_versement.assert_not_called()
        client_payments.create_versement.assert_not_called()

    def test_versement_reversal_dialog_displays_reversible_payment_details(self):
        payment = {
            "id": 77,
            "payment_date": datetime.datetime(2026, 6, 3, 10, 15),
            "amount_base": 12500,
            "paid_weight": 2.5,
            "source_type": "CASH",
            "payment_method": "CASH",
            "money_transaction_id": 55,
            "notes": "Acompte",
        }

        dialog = VersementPaymentReversalDialog(
            {"id": 41, "document_number": "V-000041", "client_name": "Aya"},
            [payment],
        )
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 0).text(), "#77")
        self.assertEqual(dialog.table.item(0, 5).text(), "5,000.00 DA/g")
        self.assertEqual(dialog.table.item(0, 6).text(), "Mouvement lié")
        self.assertIn("12,500.00 DA", dialog.lbl_details.text())
        self.assertEqual(dialog.selected_payment()["id"], 77)
        self.assertEqual(dialog.reason(), "Correction paiement versement")
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.Accepted)

    def test_versement_history_opens_reversal_dialog_and_calls_backend(self):
        from database.system_logger import active_user_id

        active_user_token = active_user_id.set(None)
        self.addCleanup(active_user_id.reset, active_user_token)

        payment = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "payment_date": datetime.datetime(2026, 6, 3, 10, 15),
            "amount_base": 12500,
            "paid_weight": 2.5,
            "source_type": "CASH",
            "payment_method": "CASH",
            "money_transaction_id": 55,
            "notes": "Acompte",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "PAID",
            "total_amount": 12500,
            "paid_amount": 12500,
            "remaining_amount": 0,
            "total_weight": 2.5,
            "paid_weight": 2.5,
            "remaining_weight": 0,
            "payments_history": [payment],
        }
        reversed_details = dict(details, status="OPEN", paid_amount=0, paid_weight=0, payments_history=[
            payment,
            {
                "id": 91,
                "amount_base": -12500,
                "paid_weight": -2.5,
                "source_type": "CORRECTION",
                "payment_method": "REVERSAL",
                "notes": "REVERSAL_OF_CVP:77",
            },
        ])
        sales = SimpleNamespace(get_versement_details=MagicMock(side_effect=[details, reversed_details]))
        client_payments = SimpleNamespace(reverse_versement_payment=MagicMock(return_value=91))
        manager = SimpleNamespace(sales=sales, client_payments=client_payments)
        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertFalse(dialog.btn_reverse_payment.isHidden())
        self.assertTrue(dialog.btn_reverse_payment.isEnabled())
        self.assertIn("(1)", dialog.btn_reverse_payment.text())

        with (
            patch("ui.widgets.sales.sales.payment_history_dialog.VersementPaymentReversalDialog") as reversal_dialog,
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information"),
        ):
            instance = reversal_dialog.return_value
            instance.exec.return_value = QDialog.Accepted
            instance.selected_payment.return_value = payment
            instance.reason.return_value = "Erreur de saisie"

            dialog._open_reverse_versement_payment_dialog()

        client_payments.reverse_versement_payment.assert_called_once_with(
            77,
            user_id=None,
            reason="Erreur de saisie",
        )
        self.assertFalse(dialog.btn_reverse_payment.isEnabled())

    def test_versement_history_hides_already_reversed_payment_from_reversal_list(self):
        original = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 2.5,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Acompte",
        }
        reversal = {
            "id": 91,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": -12500,
            "paid_weight": -2.5,
            "source_type": "CORRECTION",
            "payment_method": "REVERSAL",
            "notes": "REVERSAL_OF_CVP:77 | Annulation",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "payments_history": [original, reversal],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog._reversible_versement_payments(), [])
        self.assertFalse(dialog.btn_reverse_payment.isHidden())
        self.assertFalse(dialog.btn_reverse_payment.isEnabled())

    def test_versement_reversal_shows_diagnostics_when_no_payment_is_reversible(self):
        original = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 2.5,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Acompte",
        }
        reversal = {
            "id": 91,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": -12500,
            "paid_weight": -2.5,
            "source_type": "CORRECTION",
            "payment_method": "REVERSAL",
            "notes": "REVERSAL_OF_CVP:77 | Annulation",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "payments_history": [original, reversal],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        with patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information") as information:
            dialog._open_reverse_versement_payment_dialog()

        manager.client_payments.reverse_versement_payment.assert_not_called()
        information.assert_called_once()
        message = information.call_args.args[2]
        self.assertIn("Diagnostic:", message)
        self.assertIn("paiement deja annule", message)
        self.assertIn("ligne de correction", message)

    def test_versement_history_keeps_reversal_available_when_only_display_sale_id_exists(self):
        payment = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 0,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Acompte",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "PAID",
            "sale_id": 55,
            "linked_sale_id": None,
            "payments_history": [payment],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual([row["id"] for row in dialog._reversible_versement_payments()], [77])
        self.assertFalse(dialog.btn_reverse_payment.isHidden())
        self.assertTrue(dialog.btn_reverse_payment.isEnabled())

    def test_versement_history_allows_reversal_for_orphan_invoiced_versement(self):
        payment = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 0,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Acompte",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "INVOICED",
            "sale_id": None,
            "linked_sale_id": None,
            "source_facture_sale_id": None,
            "facture_number": None,
            "payments_history": [payment],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual([row["id"] for row in dialog._reversible_versement_payments()], [77])
        self.assertFalse(dialog.btn_reverse_payment.isHidden())
        self.assertTrue(dialog.btn_reverse_payment.isEnabled())

    def test_versement_history_blocks_reversal_when_source_facture_exists(self):
        payment = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 0,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Acompte",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "INVOICED",
            "sale_id": 55,
            "linked_sale_id": None,
            "source_facture_sale_id": 55,
            "facture_number": "F-000055",
            "payments_history": [payment],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog._reversible_versement_payments(), [])
        self.assertEqual(dialog._last_reversal_diagnostics[0]["reason"], "linked_facture")
        self.assertFalse(dialog.btn_reverse_payment.isHidden())
        self.assertFalse(dialog.btn_reverse_payment.isEnabled())
        self.assertFalse(dialog.btn_create_facture.isVisible())
        self.assertFalse(dialog.btn_create_facture.isEnabled())
        self.assertFalse(dialog.btn_settle_versement.isHidden())
        self.assertFalse(dialog.btn_settle_versement.isEnabled())

        with patch("ui.widgets.sales.sales.payment_history_dialog.VersementSettlementDialog") as settlement_dialog:
            settlement_dialog.return_value.exec.return_value = QDialog.Rejected
            dialog._open_reverse_versement_payment_dialog()

        settlement_dialog.assert_called_once()
        self.assertEqual(settlement_dialog.call_args.args[1], "F-000055")
        self.assertEqual(settlement_dialog.call_args.args[2], 55)
        self.assertFalse(settlement_dialog.call_args.args[3])

    def test_versement_reversal_opens_settlement_for_linked_sale_blocker(self):
        payment = {
            "id": 77,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 12500,
            "paid_weight": 0,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Acompte",
        }
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "INVOICED",
            "sale_id": 327,
            "linked_sale_id": 327,
            "source_facture_sale_id": None,
            "facture_number": "",
            "payments_history": [payment],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(
                get_versement_details=MagicMock(return_value=details),
                delete_sale=MagicMock(return_value=True),
            ),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog._reversible_versement_payments(), [])
        self.assertEqual(dialog._last_reversal_diagnostics[0]["reason"], "linked_facture")
        self.assertFalse(dialog.btn_reverse_payment.isEnabled())
        self.assertFalse(dialog.btn_settle_versement.isHidden())
        self.assertTrue(dialog.btn_settle_versement.isEnabled())

        with patch("ui.widgets.sales.sales.payment_history_dialog.VersementSettlementDialog") as settlement_dialog:
            settlement_dialog.return_value.exec.return_value = QDialog.Rejected
            dialog._open_reverse_versement_payment_dialog()

        settlement_dialog.assert_called_once()
        self.assertEqual(settlement_dialog.call_args.args[1], "#00327")
        self.assertEqual(settlement_dialog.call_args.args[2], 327)
        self.assertTrue(settlement_dialog.call_args.args[3])
        manager.sales.delete_sale.assert_not_called()
        manager.client_payments.reverse_versement_payment.assert_not_called()

    def test_versement_settlement_cancels_linked_sale_and_reenables_payment_reversal(self):
        payment = {
            "id": 2,
            "payment_document_type": "PAIEMENT_VERSEMENT",
            "amount_base": 52939.70,
            "paid_weight": 1.230,
            "source_type": "CASH",
            "payment_method": "CASH",
            "notes": "Paiement initial",
        }
        linked_details = {
            "id": 2,
            "client_id": 99,
            "client_name": "abdi hanet",
            "document_number": "V-000002",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "INVOICED",
            "sale_id": 327,
            "linked_sale_id": 327,
            "source_facture_sale_id": None,
            "facture_number": "",
            "paid_amount": 52939.70,
            "paid_weight": 1.230,
            "payments_history": [payment],
        }
        released_details = dict(linked_details)
        released_details.update({
            "status": "PAID",
            "linked_sale_id": None,
            "source_facture_sale_id": None,
            "facture_number": None,
        })
        parent = QWidget()
        parent.load_sales = MagicMock()
        self.addCleanup(parent.deleteLater)
        manager = SimpleNamespace(
            sales=SimpleNamespace(
                get_versement_details=MagicMock(side_effect=[linked_details, released_details]),
                delete_sale=MagicMock(return_value=True),
            ),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, parent=parent, versement_id=2)
        self.addCleanup(dialog.close)

        self.assertFalse(dialog.btn_reverse_payment.isEnabled())
        self.assertTrue(dialog.btn_settle_versement.isEnabled())

        with patch(
            "ui.widgets.sales.sales.payment_history_dialog.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ), patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.information"):
            dialog._cancel_linked_facture_for_settlement(327)

        manager.sales.delete_sale.assert_called_once_with(327)
        parent.load_sales.assert_called_once_with(reset=False)
        self.assertTrue(dialog.btn_reverse_payment.isEnabled())
        self.assertTrue(dialog.btn_settle_versement.isHidden())
        manager.client_payments.reverse_versement_payment.assert_not_called()

    def test_versement_settlement_direct_call_requires_regularise_permission(self):
        class PermissionParent(QWidget):
            def has_permission(self, key):
                return key != PERM_VERSEMENT_REGULARISE_FACTURE

        details = {
            "id": 2,
            "client_id": 99,
            "client_name": "Aya",
            "document_number": "V-000002",
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "INVOICED",
            "linked_sale_id": 327,
            "payments_history": [],
        }
        parent = PermissionParent()
        self.addCleanup(parent.deleteLater)
        manager = SimpleNamespace(
            sales=SimpleNamespace(
                get_versement_details=MagicMock(return_value=details),
                delete_sale=MagicMock(return_value=True),
            ),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )

        dialog = PaymentHistoryDialog(None, manager, parent=parent, versement_id=2)
        self.addCleanup(dialog.close)

        self.assertFalse(dialog.btn_settle_versement.isEnabled())
        with patch("ui.widgets.sales.sales.payment_history_dialog.QMessageBox.warning") as warning, patch(
            "ui.widgets.sales.sales.payment_history_dialog.VersementSettlementDialog"
        ) as settlement_dialog:
            dialog._open_versement_settlement_dialog()
            dialog._cancel_linked_facture_for_settlement(327)

        self.assertEqual(warning.call_count, 2)
        settlement_dialog.assert_not_called()
        manager.sales.delete_sale.assert_not_called()

    def test_withdraw_free_versement_direct_call_requires_withdraw_permission(self):
        payment = {
            "id": 44,
            "client_id": 2,
            "client_name": "Aya",
            "document_type": "VERSEMENT_LIBRE",
            "payment_type": "VERSEMENT_LIBRE",
            "amount": 6000,
            "remaining_amount": 2500,
        }
        client_payments = SimpleNamespace(withdraw_deposits=MagicMock(return_value=91))
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(client_payments=client_payments)
        view.has_permission = lambda key: key != PERM_VERSEMENT_WITHDRAW_FREE

        with patch("ui.widgets.sales.sales.daily_sales_actions.QMessageBox.warning") as warning:
            DailySalesActions.withdraw_free_versement(view, payment)

        warning.assert_called_once()
        client_payments.withdraw_deposits.assert_not_called()

    def test_receipt_request_preserves_sale_id_when_delegating_to_parent(self):
        parent = MagicMock()
        view = SimpleNamespace(
            parent=lambda: parent,
            sale_id=321,
            versement_id=None,
            payments=[{"document_type": "VERSEMENT_PRODUIT", "amount": 1000}],
            _is_credit_source=lambda: False,
        )

        PaymentHistoryDialog.print_receipt_via_parent(view)

        parent.print_versement_receipt.assert_called_once_with(321)

    def test_receipt_button_prints_pdf_locally_without_parent_delegate(self):
        details = {
            "id": 321,
            "client_id": 8,
            "client_name": "Aya",
            "final_amount": 20000,
            "paid_amount": 5000,
            "remaining_amount": 15000,
            "remaining_weight": 1.5,
            "total_weight": 2.0,
            "items": [{"item_name": "Bague", "sold_weight": 2.0, "sold_price": 20000, "item_paid_weight": 0.5}],
            "payments_history": [{
                "id": 5,
                "versement_operation_id": 8,
                "operation_number": "VRS-000008",
                "payment_date": datetime.datetime(2026, 5, 24, 8, 0),
                "amount": 5000,
                "weight": 0.5,
            }],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)),
        )
        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        def fake_generate(data, path):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("pdf")
            return path

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.payment_history_dialog.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.payment_history_dialog.ReceiptGenerator.generate_product_versement_receipt",
            side_effect=fake_generate,
        ) as generate, patch(
            "ui.widgets.sales.sales.payment_history_dialog.QDesktopServices.openUrl",
        ) as open_url:
            dialog.print_receipt_via_parent()

        data = generate.call_args.args[0]
        self.assertEqual(data["total_paid"], 5000)
        self.assertEqual(data["remaining_amount"], 15000)
        self.assertEqual(data["remaining_weight"], 1.5)
        open_url.assert_called_once()

    def test_versement_history_prints_top_level_items_with_their_own_remaining_values(self):
        details = {
            "id": 41,
            "client_id": 8,
            "client_name": "Aya",
            "document_number": "V-000041",
            "versement_type": "VERSEMENT_PRODUIT",
            "total_amount": 80000,
            "paid_amount": 50000,
            "remaining_amount": 30000,
            "total_weight": 8,
            "paid_weight": 5,
            "remaining_weight": 3,
            "items": [
                {
                    "inventory_id": 101,
                    "description": "Produit A",
                    "total_amount": 50000,
                    "total_weight": 5,
                    "paid_weight": 2,
                    "item_paid_amount": 20000,
                    "item_remaining_amount": 30000,
                    "item_remaining_weight": 3,
                    "status": "OPEN",
                },
                {
                    "inventory_id": 102,
                    "description": "Produit B",
                    "total_amount": 30000,
                    "total_weight": 3,
                    "paid_weight": 3,
                    "item_paid_amount": 30000,
                    "item_remaining_amount": 0,
                    "item_remaining_weight": 0,
                    "status": "DELIVERED",
                },
            ],
            "payments_history": [{
                "id": 77,
                "amount_base": 50000,
                "paid_weight": 5,
                "payment_date": datetime.datetime(2026, 6, 6, 12, 0),
            }],
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_versement_details=MagicMock(return_value=details)),
            client_payments=SimpleNamespace(reverse_versement_payment=MagicMock()),
        )
        dialog = PaymentHistoryDialog(None, manager, versement_id=41)
        self.addCleanup(dialog.close)

        def fake_generate(data, path):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("pdf")
            return path

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.widgets.sales.sales.payment_history_dialog.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.payment_history_dialog.ReceiptGenerator.generate_product_versement_receipt",
            side_effect=fake_generate,
        ) as generate, patch(
            "ui.widgets.sales.sales.payment_history_dialog.QDesktopServices.openUrl",
        ):
            dialog.print_receipt_via_parent()

        items = generate.call_args.args[0]["items"]
        self.assertEqual(items[0]["allocated_payment"], 20000)
        self.assertEqual(items[0]["item_remaining_weight"], 3)
        self.assertEqual(items[1]["allocated_payment"], 30000)
        self.assertEqual(items[1]["item_remaining_weight"], 0)


if __name__ == "__main__":
    unittest.main()
