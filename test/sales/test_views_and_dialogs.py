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
from PySide6.QtWidgets import QApplication, QDialog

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
from ui.widgets.sales.sales.payment_history_dialog import PaymentHistoryDialog, VersementEntryDialog
from ui.widgets.sales.sales.sale_details_dialog import SaleDetailsDialog
from ui.tools.versement_receipt_numbers import ManualReceiptNumberDialog


class QtWidgetTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)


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

    def test_print_versement_receipt_prompts_and_saves_manual_number(self):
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
        client_payments = SimpleNamespace(update_versement_manual_receipt_number=MagicMock(return_value=True))
        view = type("DailySalesViewDouble", (DailySalesActions,), {})()
        view.manager = SimpleNamespace(
            sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)),
            client_payments=client_payments,
        )

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.tools.versement_receipt_numbers.ManualReceiptNumberDialog",
        ) as number_dialog, patch(
            "ui.widgets.sales.sales.daily_sales_actions.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.daily_sales_actions.ReceiptGenerator.generate_product_versement_receipt",
            return_value=os.path.join(directory, "receipt.pdf"),
        ) as generate, patch(
            "ui.widgets.sales.sales.daily_sales_actions.QDesktopServices.openUrl",
        ):
            number_dialog.return_value.exec.return_value = QDialog.Accepted
            number_dialog.return_value.manual_number.return_value = "REF-77"
            DailySalesActions.print_versement_receipt(view, 321)

        client_payments.update_versement_manual_receipt_number.assert_called_once_with(8, "REF-77")
        data = generate.call_args.args[0]
        self.assertEqual(data["manual_receipt_number"], "REF-77")
        self.assertEqual(data["versements"][0]["manual_receipt_number"], "REF-77")
        self.assertEqual(data["total_paid"], 5000)
        self.assertEqual(data["remaining_amount"], 15000)
        self.assertEqual(data["remaining_weight"], 1.5)

    def test_manual_receipt_number_dialog_has_numpad_and_keyboard_actions(self):
        dialog = ManualReceiptNumberDialog("12")
        self.addCleanup(dialog.close)

        with patch("ui.tools.versement_receipt_numbers.VirtualNumpad") as numpad:
            pad = numpad.return_value
            pad.exec.return_value = QDialog.Accepted
            pad.get_value.return_value = "007"
            dialog._open_numpad()

        self.assertEqual(dialog.manual_number(), "007")

        with patch("ui.tools.versement_receipt_numbers.VirtualKeyboardDialog") as keyboard:
            dialog._open_keyboard()

        keyboard.assert_called_once_with(dialog)
        keyboard.return_value.show.assert_called_once_with()
        keyboard.return_value.raise_.assert_called_once_with()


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
            "manual_receipt_number": "REF-12",
            "payment_date": datetime.datetime(2026, 5, 24, 13, 15),
            "amount": 9000,
            "weight": 1.25,
            "note": "Advance",
        }
        manager = SimpleNamespace(
            sales=SimpleNamespace(
                get_sale_details=lambda _sale_id: {"client_name": "Aya", "payments_history": [payment]}
            )
        )

        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.item(0, 0).text(), "VRS-000003 / REF-12\nPaiement #12")
        self.assertEqual(dialog.table.item(0, 1).text(), "2026-05-24 13:15")
        self.assertIn("Vente #00321", dialog.windowTitle())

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
                "metal_purity": 750,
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
        self.assertIn("facture", dialog.btn_add_versement.text().lower())
        self.assertTrue(dialog.windowState() & Qt.WindowMaximized)
        self.assertIn("Reste", dialog.lbl_remaining.text())
        self.assertEqual(dialog.items_table.rowCount(), 1)
        article_text = dialog.items_table.item(0, 0).text()
        self.assertIn("Bague Lotus", article_text)
        self.assertIn("Bagues", article_text)
        self.assertIn("750", article_text)
        self.assertIn("Atelier Nord", article_text)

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
            payments_history=[{"id": 3, "amount": 5000, "weight": 0.5, "payment_date": "2026-05-30"}],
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

    def test_add_free_versement_uses_client_payment_manager(self):
        client_payments = SimpleNamespace(
            add_free_deposit=MagicMock(return_value=88),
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
        client_payments.add_free_deposit.assert_called_once()
        kwargs = client_payments.add_free_deposit.call_args.kwargs
        self.assertEqual(kwargs["client_id"], 8)
        self.assertEqual(kwargs["amount"], 2500.0)
        self.assertIn("Poids acquis", kwargs["notes"])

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
        client_payments = SimpleNamespace(add_free_deposit=MagicMock())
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
        client_payments.add_free_deposit.assert_not_called()

    def test_receipt_request_preserves_sale_id_when_delegating_to_parent(self):
        parent = MagicMock()
        view = SimpleNamespace(parent=lambda: parent, sale_id=321)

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
        client_payments = SimpleNamespace(update_versement_manual_receipt_number=MagicMock(return_value=True))
        manager = SimpleNamespace(
            sales=SimpleNamespace(get_sale_details=MagicMock(return_value=details)),
            client_payments=client_payments,
        )
        dialog = PaymentHistoryDialog(321, manager)
        self.addCleanup(dialog.close)

        def fake_generate(data, path):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("pdf")
            return path

        with tempfile.TemporaryDirectory() as directory, patch(
            "ui.tools.versement_receipt_numbers.ManualReceiptNumberDialog",
        ) as number_dialog, patch(
            "ui.widgets.sales.sales.payment_history_dialog.PdfHelper.load_pdf_config",
            return_value=({"invoice_path": directory}, {}),
        ), patch(
            "ui.widgets.sales.sales.payment_history_dialog.ReceiptGenerator.generate_product_versement_receipt",
            side_effect=fake_generate,
        ) as generate, patch(
            "ui.widgets.sales.sales.payment_history_dialog.QDesktopServices.openUrl",
        ) as open_url:
            number_dialog.return_value.exec.return_value = QDialog.Accepted
            number_dialog.return_value.manual_number.return_value = "REF-77"
            dialog.print_receipt_via_parent()

        client_payments.update_versement_manual_receipt_number.assert_called_once_with(8, "REF-77")
        data = generate.call_args.args[0]
        self.assertEqual(data["manual_receipt_number"], "REF-77")
        self.assertEqual(data["versements"][0]["manual_receipt_number"], "REF-77")
        self.assertEqual(data["total_paid"], 5000)
        self.assertEqual(data["remaining_amount"], 15000)
        self.assertEqual(data["remaining_weight"], 1.5)
        open_url.assert_called_once()


if __name__ == "__main__":
    unittest.main()
