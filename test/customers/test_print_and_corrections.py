import datetime
import json
import os
import sys
import tempfile
import types
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt, QDate
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QMessageBox,
    QTreeWidgetItem,
)

try:
    import qtawesome as qta
except ModuleNotFoundError:
    qta = types.ModuleType("qtawesome")
    qta.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qta

from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.dialogs.customer_detail_dialog import customer_detail_dialog as detail_module
from ui.dialogs.customer_detail_dialog import _print_handler as print_module
from ui.dialogs.customer_detail_dialog import _ui_builder as builder_module
from ui.dialogs.customer_detail_dialog._print_handler import PrintHandler
from ui.dialogs.customer_detail_dialog._ui_builder import UIBuilder
from ui.dialogs.customer_detail_dialog.customer_detail_dialog import CustomerDetailDialog
from ui.widgets.payment import clients as clients_module
from ui.widgets.payment import correction_dialog as correction_module
from ui.widgets.payment.clients import ClientExcelTab
from ui.widgets.payment.correction_dialog import SaleCorrectionDialog


def customer_manager():
    return SimpleNamespace(
        client_payments=MagicMock(),
        sales=MagicMock(),
        invoice_notes=MagicMock(),
    )


def payment_dialog(manager=None):
    return SimpleNamespace(
        customer={"name": "Aya", "phone": "0550"},
        selected_customer_id=8,
        current_available_versements=[],
        manager=manager or customer_manager(),
    )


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


class CustomerDialogAndBuilderTests(QtWidgetTestCase):
    def test_dialog_builds_customer_panels_and_loads_data_once(self):
        manager = customer_manager()
        with patch.object(detail_module.DataLoader, "load_all") as load_all:
            dialog = self.keep_widget(
                CustomerDetailDialog({"id": 4, "name": "Aya", "phone": "0550"}, manager)
            )

        self.assertEqual(dialog.selected_customer_id, 4)
        self.assertEqual(dialog.lbl_name.text(), "Aya")
        self.assertEqual(dialog.tabs.count(), 2)
        self.assertEqual(dialog.tbl_active.columnCount(), 6)
        self.assertEqual(dialog.tbl_ongoing.columnCount(), 6)
        self.assertEqual(dialog.combo_filter_history.currentData(), "ALL")
        load_all.assert_called_once_with()

    def test_dialog_compatibility_methods_delegate_to_helper_components(self):
        manager = customer_manager()
        with patch.object(detail_module.DataLoader, "load_all"):
            dialog = self.keep_widget(CustomerDetailDialog({"id": 4, "name": "Aya"}, manager))
        dialog._data = MagicMock()
        dialog._actions = MagicMock()
        dialog._printer = MagicMock()
        dialog._printer.get_config.return_value = {"shop_name": "Gold"}

        dialog._load_active_versements()
        dialog._load_ongoing_acomptes()
        dialog._load_history()
        dialog._apply_history_filter(2)
        dialog._open_transaction("DEPOSIT")
        dialog._delete_payment({"id": 2})
        dialog._print_global_versement()
        dialog._print_thermal_global()
        dialog._print_single({"sale_id": 7}, True)
        dialog._print_all_ongoing_acomptes(False)
        dialog._show_product_details_dialog(7)

        dialog._data.load_active_versements.assert_called_once_with()
        dialog._data.load_ongoing_acomptes.assert_called_once_with()
        self.assertEqual(dialog._data.load_history.call_count, 2)
        dialog._actions.open_transaction.assert_called_once_with("DEPOSIT")
        dialog._actions.delete_payment.assert_called_once_with({"id": 2})
        dialog._printer.print_single.assert_called_once_with({"sale_id": 7}, True)
        dialog._actions.show_product_details_dialog.assert_called_once_with(7)
        self.assertEqual(dialog._config(), {"shop_name": "Gold"})

    def test_header_buttons_and_history_context_menu_dispatch_actions(self):
        manager = customer_manager()
        with patch.object(detail_module.DataLoader, "load_all"):
            dialog = self.keep_widget(CustomerDetailDialog({"id": 4, "name": "Aya"}, manager))
        dialog._open_transaction = MagicMock()
        dialog.btn_deposit.click()
        dialog.btn_withdraw.click()
        dialog._open_transaction.assert_any_call("DEPOSIT")
        dialog._open_transaction.assert_any_call("WITHDRAWAL")

        item = QTreeWidgetItem(dialog.tree_history)
        item.setData(0, Qt.UserRole, 321)
        dialog.tree_history.itemAt = MagicMock(return_value=item)
        dialog._show_product_details_dialog = MagicMock()
        action = object()
        menu = MagicMock()
        menu.addAction.return_value = action
        menu.exec.return_value = action
        with patch.object(UIBuilder, "_make_context_menu", return_value=menu):
            dialog._ui._show_history_context_menu(QPoint(0, 0))

        dialog._show_product_details_dialog.assert_called_once_with(321)


class PrintHandlerWorkflowTests(QtWidgetTestCase):
    def test_config_and_weight_conversion_handle_rates_and_legacy_weight(self):
        handler = PrintHandler(payment_dialog())
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path("config.json").write_text(
                    json.dumps({"invoice_path": "docs", "shop_name": "Gold"}),
                    encoding="utf-8",
                )
                self.assertEqual(handler.get_config()["invoice_path"], "docs")
            finally:
                os.chdir(original_cwd)

        rows = handler._versements_with_print_weight(
            [
                {"amount": 100, "remaining_amount": 50, "metal_rate_at_payment": 25},
                {"amount": 100, "remaining_amount": 25, "purchased_weight": 4},
                {"amount": 30, "remaining_amount": 10},
            ]
        )
        self.assertEqual([row["weight"] for row in rows], [2.0, 1.0, 0.0])

    def test_global_pdf_passes_remaining_weight_and_opens_generated_receipt(self):
        dialog = payment_dialog()
        dialog.customer = {"name": "Ay/a", "phone": "0550"}
        dialog.current_available_versements = [
            {
                "id": 11,
                "operation_number": "VRS-000011",
                "amount": 100,
                "remaining_amount": 50,
                "metal_rate_at_payment": 25,
            }
        ]
        handler = PrintHandler(dialog)
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler, "get_config", return_value={"invoice_path": directory}
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_global_versement_receipt",
            return_value=str(Path(directory) / "receipt.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl") as open_url:
            handler.print_global_versement()

        data, output = generate.call_args.args
        self.assertEqual(data["versements"][0]["operation_number"], "VRS-000011")
        self.assertEqual(data["versements"][0]["weight"], 2.0)
        self.assertIn(os.path.join("Aya", ""), output)
        open_url.assert_called_once()

    def test_global_pdf_generates_without_manual_versement_number_prompt(self):
        manager = customer_manager()
        dialog = payment_dialog(manager)
        dialog.current_available_versements = [
            {
                "id": 11,
                "versement_operation_id": 11,
                "operation_number": "VRS-000011",
                "amount": 100,
                "remaining_amount": 50,
                "metal_rate_at_payment": 25,
            }
        ]
        handler = PrintHandler(dialog)
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler, "get_config", return_value={"invoice_path": directory}
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_global_versement_receipt",
            return_value=str(Path(directory) / "receipt.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl"):
            handler.print_global_versement()

        data = generate.call_args.args[0]
        self.assertEqual(data["versements"][0]["operation_number"], "VRS-000011")

    def test_global_pdf_normalizes_top_level_free_versement_document_number(self):
        dialog = payment_dialog()
        dialog.current_available_versements = [
            {
                "id": 41,
                "source_kind": "CLIENT_VERSEMENT",
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_LIBRE",
                "document_number": "V-000041",
                "opened_at": datetime.datetime(2026, 6, 5, 9, 30),
                "paid_amount": 7000,
                "used_amount": 2000,
                "available_amount": 5000,
                "total_weight": 2,
                "available_weight": 1.25,
            }
        ]
        handler = PrintHandler(dialog)
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler, "get_config", return_value={"invoice_path": directory}
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_global_versement_receipt",
            return_value=str(Path(directory) / "receipt.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl"):
            handler.print_global_versement()

        data = generate.call_args.args[0]
        row = data["versements"][0]
        self.assertEqual(row["operation_number"], "V-000041")
        self.assertEqual(row["receipt_number"], "V-000041")
        self.assertEqual(row["weight"], 1.25)

    def test_single_free_versement_pdf_prints_only_selected_balance(self):
        dialog = payment_dialog()
        selected = {
            "id": 41,
            "source_kind": "CLIENT_VERSEMENT",
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "document_number": "V-000041",
            "paid_amount": 7000,
            "available_amount": 5000,
        }
        other = {
            "id": 42,
            "source_kind": "CLIENT_VERSEMENT",
            "document_type": "VERSEMENT",
            "versement_type": "VERSEMENT_LIBRE",
            "document_number": "V-000042",
            "paid_amount": 9000,
            "available_amount": 9000,
        }
        dialog.current_available_versements = [selected, other]
        handler = PrintHandler(dialog)
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler, "get_config", return_value={"invoice_path": directory}
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_global_versement_receipt",
            return_value=str(Path(directory) / "receipt.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl"):
            handler.print_free_versement(selected)

        data = generate.call_args.args[0]
        self.assertEqual(len(data["versements"]), 1)
        self.assertEqual(data["versements"][0]["operation_number"], "V-000041")
        self.assertEqual(data["versements"][0]["paid_amount"], 7000)

    def test_global_pdf_outputs_file_even_when_pdf_printer_is_configured(self):
        dialog = payment_dialog()
        dialog.current_available_versements = [
            {"operation_number": "VRS-000014", "amount": 40, "remaining_amount": 40}
        ]
        handler = PrintHandler(dialog)
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler,
            "get_config",
            return_value={
                "invoice_path": directory,
                "pdf_config": {"printer_name": "Office PDF"},
            },
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_global_versement_receipt",
            return_value=str(Path(directory) / "receipt.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl") as open_url:
            handler.print_global_versement()

        self.assertEqual(generate.call_args.kwargs["direct_printer_name"], "")
        open_url.assert_called_once()

    def test_global_thermal_print_includes_numbered_versements_and_theme(self):
        dialog = payment_dialog()
        dialog.current_available_versements = [
            {"operation_number": "VRS-000012", "amount": 40, "remaining_amount": 40}
        ]
        handler = PrintHandler(dialog)
        with patch.object(
            handler,
            "get_config",
            return_value={"thermal_config": {"printer_name": "Thermal", "print_profile": "compact"}},
        ), patch.object(print_module, "print_thermal_bon_versement") as print_thermal:
            handler.print_thermal_global()

        package = print_thermal.call_args.args[0]
        self.assertEqual(package["versements"][0]["operation_number"], "VRS-000012")
        self.assertEqual(print_thermal.call_args.kwargs["printer_name"], "Thermal")
        self.assertEqual(print_thermal.call_args.kwargs["theme"], "compact")

    def test_single_facture_pdf_uses_configured_pdf_printer(self):
        handler = PrintHandler(payment_dialog())
        with patch.object(print_module, "generate_invoice_pdf") as generate:
            handler._print_single_pdf(
                sale_id=7,
                cust_name="Aya",
                is_acompte=False,
                net=100,
                total_weight=2,
                exact_paid_weight=2,
                total_paid=100,
                total_brut=120,
                remainder=0,
                final_history=[],
                items=[{"name": "Ring"}],
                user_discount=True,
                cfg={"pdf_config": {"printer_name": "Office PDF"}},
            )

        self.assertEqual(generate.call_args.kwargs["direct_printer_name"], "Office PDF")
        self.assertFalse(generate.call_args.kwargs["open_pdf"])

    def test_all_ongoing_pdf_aggregates_items_and_vrs_history(self):
        manager = customer_manager()
        manager.client_payments.get_ongoing_product_acomptes.return_value = [
            {
                "sale_id": 321,
                "product_name": "Chain",
                "amount": 50,
                "purchased_weight": 0.5,
                "sold_weight": 2.0,
                "sold_price": 200,
            },
            {
                "sale_id": 321,
                "product_name": "Ring",
                "amount": 30,
                "purchased_weight": 0.3,
                "sold_weight": 1.0,
                "sold_price": 100,
            },
        ]
        manager.client_payments.get_payments_by_client.return_value = [
            {
                "id": 5,
                "sale_id": 321,
                "operation_number": "VRS-000005",
                "payment_date": datetime.datetime(2026, 5, 24, 8, 0),
                "amount": 80,
                "purchased_weight": 0.8,
            }
        ]
        handler = PrintHandler(payment_dialog(manager))
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler, "get_config", return_value={"invoice_path": directory}
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_product_versement_receipt",
            return_value=str(Path(directory) / "ongoing.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl"):
            handler.print_all_ongoing_acomptes()

        package = generate.call_args.args[0]
        self.assertEqual(package["sale_id"], 321)
        self.assertEqual(package["total_price"], 300)
        self.assertEqual(package["total_paid"], 80)
        self.assertEqual(package["exact_paid_weight"], 0.8)
        self.assertEqual(package["remaining_amount"], 220)
        self.assertEqual(package["remaining_weight"], 2.2)
        self.assertEqual(package["versements"][0]["operation_number"], "VRS-000005")
        self.assertEqual(package["product_name"], "Articles Multiples")

    def test_all_ongoing_pdf_exports_top_level_product_versement_without_active_acompte(self):
        manager = customer_manager()
        manager.client_payments.get_ongoing_product_acomptes.return_value = []
        manager.sales.get_client_versements.return_value = [
            {
                "id": 41,
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_PRODUIT",
                "display_number": "V-000041",
                "opened_at": datetime.datetime(2026, 6, 3, 11, 30),
                "total_amount": 1000,
                "paid_amount": 250,
                "remaining_amount": 750,
                "total_weight": 5,
                "paid_weight": 1,
                "notes": "Bague reservee",
                "status": "OPEN",
            }
        ]
        handler = PrintHandler(payment_dialog(manager))
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler,
            "get_config",
            return_value={
                "invoice_path": directory,
                "pdf_config": {"printer_name": "Office PDF"},
            },
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_product_versement_receipt",
            return_value=str(Path(directory) / "empty.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl") as open_url, patch.object(
            print_module.QMessageBox,
            "warning",
        ) as warning:
            handler.print_all_ongoing_acomptes(is_thermal=False)

        package = generate.call_args.args[0]
        self.assertEqual(package["items"][0]["name"], "Bague reservee")
        self.assertEqual(package["items"][0]["cart_line_total"], 1000)
        self.assertEqual(package["items"][0]["allocated_payment"], 250)
        self.assertEqual(package["items"][0]["cart_sold_weight"], 5)
        self.assertEqual(package["items"][0]["item_paid_weight"], 1)
        self.assertEqual(package["versements"][0]["operation_number"], "V-000041")
        self.assertEqual(package["versements"][0]["amount"], 250)
        self.assertEqual(package["total_price"], 1000)
        self.assertEqual(package["total_paid"], 250)
        self.assertEqual(package["remaining_amount"], 750)
        self.assertEqual(package["remaining_weight"], 4)
        self.assertEqual(package["product_name"], "Bague reservee")
        self.assertEqual(generate.call_args.kwargs["direct_printer_name"], "")
        open_url.assert_called_once()
        warning.assert_not_called()
        manager.client_payments.get_payments_by_client.assert_not_called()

    def test_all_ongoing_pdf_uses_top_level_versement_payment_history(self):
        manager = customer_manager()
        manager.client_payments.get_ongoing_product_acomptes.return_value = []
        manager.sales.get_client_versements.return_value = [
            {
                "id": 8,
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_PRODUIT",
                "display_number": "V-000008",
                "opened_at": datetime.datetime(2026, 6, 4, 13, 2),
                "total_amount": 300000,
                "paid_amount": 300000,
                "remaining_amount": 0,
                "total_weight": 7.185,
                "paid_weight": 7.185,
                "remaining_weight": 0,
                "notes": "Creer un versement",
                "status": "OPEN",
            }
        ]
        manager.sales.get_versement_details.return_value = {
            "id": 8,
            "document_number": "V-000008",
            "versement_type": "VERSEMENT_PRODUIT",
            "items": [
                {
                    "description": "Bracelet reserve",
                    "total_amount": 300000,
                    "total_weight": 7.185,
                    "paid_weight": 7.185,
                }
            ],
            "payments_history": [
                {
                    "id": 101,
                    "payment_date": datetime.datetime(2026, 6, 4, 10, 15),
                    "amount_base": 120000,
                    "paid_weight": 2.85,
                    "payment_method": "CASH",
                    "source_type": "CASH",
                    "notes": "Premier paiement",
                },
                {
                    "id": 102,
                    "payment_date": datetime.datetime(2026, 6, 4, 13, 2),
                    "amount_base": 180000,
                    "paid_weight": 4.335,
                    "payment_method": "CASH",
                    "source_type": "CASH",
                    "notes": "Deuxieme paiement",
                },
            ],
        }
        handler = PrintHandler(payment_dialog(manager))
        with tempfile.TemporaryDirectory() as directory, patch.object(
            handler, "get_config", return_value={"invoice_path": directory}
        ), patch.object(
            print_module.ReceiptGenerator,
            "generate_product_versement_receipt",
            return_value=str(Path(directory) / "versement.pdf"),
        ) as generate, patch.object(print_module.QDesktopServices, "openUrl"):
            handler.print_all_ongoing_acomptes(is_thermal=False)

        package = generate.call_args.args[0]
        self.assertEqual([row["id"] for row in package["versements"]], [101, 102])
        self.assertEqual([row["operation_number"] for row in package["versements"]], ["V-000008", "V-000008"])
        self.assertEqual([row["amount"] for row in package["versements"]], [120000, 180000])
        self.assertEqual([row["weight"] for row in package["versements"]], [2.85, 4.335])
        self.assertNotIn(8, [row["id"] for row in package["versements"]])
        self.assertEqual(package["items"][0]["name"], "Bracelet reserve")
        manager.sales.get_versement_details.assert_called_once_with(8)
        manager.client_payments.get_payments_by_client.assert_not_called()

    def test_top_level_versement_pdf_history_hides_reversed_internal_payments(self):
        history = PrintHandler._merge_row_versement_history(
            [],
            [
                {
                    "id": 41,
                    "document_type": "VERSEMENT",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "display_number": "V-000041",
                    "opened_at": datetime.datetime(2026, 6, 4, 12, 0),
                    "paid_amount": 300,
                    "paid_weight": 3,
                    "payments_history": [
                        {
                            "id": 77,
                            "payment_date": datetime.datetime(2026, 6, 4, 9, 0),
                            "amount_base": 100,
                            "paid_weight": 1,
                            "source_type": "CASH",
                            "payment_method": "CASH",
                        },
                        {
                            "id": 91,
                            "payment_date": datetime.datetime(2026, 6, 4, 10, 0),
                            "amount_base": -100,
                            "paid_weight": -1,
                            "source_type": "CORRECTION",
                            "payment_method": "REVERSAL",
                            "notes": "REVERSAL_OF_CVP:77 | Annulation",
                        },
                        {
                            "id": 78,
                            "payment_date": datetime.datetime(2026, 6, 4, 11, 0),
                            "amount_base": 200,
                            "paid_weight": 2,
                            "source_type": "CASH",
                            "payment_method": "CASH",
                        },
                    ],
                }
            ],
        )

        self.assertEqual([row["id"] for row in history], [78])
        self.assertEqual(history[0]["amount"], 200)
        self.assertEqual(history[0]["operation_number"], "V-000041")

    def test_top_level_versement_pdf_history_does_not_fallback_when_all_payments_are_reversed(self):
        history = PrintHandler._merge_row_versement_history(
            [],
            [
                {
                    "id": 41,
                    "document_type": "VERSEMENT",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "display_number": "V-000041",
                    "opened_at": datetime.datetime(2026, 6, 4, 12, 0),
                    "paid_amount": 100,
                    "paid_weight": 1,
                    "payments_history": [
                        {
                            "id": 77,
                            "payment_date": datetime.datetime(2026, 6, 4, 9, 0),
                            "amount_base": 100,
                            "paid_weight": 1,
                            "source_type": "CASH",
                            "payment_method": "CASH",
                        },
                        {
                            "id": 91,
                            "payment_date": datetime.datetime(2026, 6, 4, 10, 0),
                            "amount_base": -100,
                            "paid_weight": -1,
                            "source_type": "CORRECTION",
                            "payment_method": "REVERSAL",
                            "notes": "REVERSAL_OF_CVP:77 | Annulation",
                        },
                    ],
                }
            ],
        )

        self.assertEqual(history, [])

    def test_all_ongoing_thermal_still_requires_active_acompte(self):
        manager = customer_manager()
        manager.client_payments.get_ongoing_product_acomptes.return_value = []
        handler = PrintHandler(payment_dialog(manager))
        with patch.object(print_module.QMessageBox, "warning") as warning, patch.object(
            print_module,
            "print_thermal_bon_versement",
        ) as print_thermal:
            handler.print_all_ongoing_acomptes(is_thermal=True)

        warning.assert_called_once()
        print_thermal.assert_not_called()

    def test_row_versement_history_sorts_mixed_date_types(self):
        history = PrintHandler._merge_row_versement_history(
            [
                {
                    "id": 7,
                    "operation_number": "V-000007",
                    "payment_date": datetime.datetime(2026, 6, 4, 12, 0),
                    "amount": 100,
                    "weight": 1,
                }
            ],
            [
                {
                    "id": 5,
                    "document_type": "VERSEMENT",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "display_number": "V-000005",
                    "opened_at": "2026-06-03 09:00",
                    "paid_amount": 50,
                    "paid_weight": 0.5,
                }
            ],
        )

        self.assertEqual([row["operation_number"] for row in history], ["V-000005", "V-000007"])

    def test_payment_helpers_filter_by_inventory_and_keep_operation_identity(self):
        related = PrintHandler._get_related_payments(
            [
                {"sale_id": 7, "inventory_id": 2, "payment_date": 2},
                {"sale_id": 7, "inventory_id": 1, "payment_date": 3},
                {"sale_id": 7, "inventory_id": 1, "payment_date": 1},
                {"sale_id": 8, "inventory_id": 1, "payment_date": 0},
            ],
            7,
            "Chain",
            1,
        )
        self.assertEqual([row["payment_date"] for row in related], [1, 3])
        history = PrintHandler._build_payment_history(
            [
                {
                    "id": -8,
                    "operation_number": "VRS-000008",
                    "versement_operation_id": 8,
                    "payment_date": "2026-05-24",
                    "amount": 90,
                }
            ],
            avg_ppg=45,
        )
        self.assertEqual(history[0]["id"], 8)
        self.assertEqual(history[0]["operation_number"], "VRS-000008")
        self.assertEqual(history[0]["weight"], 2)

    def test_fetch_sale_items_selects_product_and_allocates_discounted_value(self):
        manager = customer_manager()
        manager.sales.get_sale_details.return_value = {
            "total_amount": 300,
            "final_amount": 270,
            "items": [
                {
                    "inventory_id": 2,
                    "item_name": "Chain",
                    "sold_price": 200,
                    "sold_weight": 4,
                    "item_paid_weight": 2,
                    "is_delivered": True,
                },
                {
                    "inventory_id": 3,
                    "item_name": "Ring",
                    "sold_price": 100,
                    "sold_weight": 1,
                    "is_delivered": False,
                },
            ],
        }
        handler = PrintHandler(payment_dialog(manager))

        items, brut, net, avg_ppg, weight, paid_weight, delivered = handler._fetch_sale_items(
            321, target_inventory_id=2
        )

        self.assertEqual([item["name"] for item in items], ["Chain"])
        self.assertEqual(brut, 200)
        self.assertEqual(net, 180)
        self.assertEqual(avg_ppg, 45)
        self.assertEqual(weight, 4)
        self.assertEqual(paid_weight, 2)
        self.assertTrue(delivered)
        self.assertEqual(items[0]["allocated_payment"], 90)

    def test_single_print_flow_passes_vrs_history_and_edited_notes_to_pdf(self):
        manager = customer_manager()
        manager.client_payments.get_payments_by_client.return_value = [
            {
                "id": 4,
                "sale_id": 7,
                "inventory_id": 2,
                "operation_number": "VRS-000004",
                "payment_date": datetime.datetime(2026, 5, 24),
                "amount": 60,
                "purchased_weight": 1,
            }
        ]
        handler = PrintHandler(payment_dialog(manager))
        handler._fetch_sale_items = MagicMock(
            return_value=(
                [{"name": "Chain", "custom_note": ""}],
                100,
                90,
                60,
                1.5,
                1,
                False,
            )
        )
        choice = MagicMock(
            is_acompte=True, show_history=True, show_discount=False
        )
        choice.exec.return_value = True
        item_dialog = MagicMock()
        item_dialog.exec.return_value = True
        item_dialog.get_modified_items.return_value = [{"custom_note": "Certificate"}]

        with patch.object(print_module, "PrintChoiceDialog", return_value=choice), patch.object(
            print_module, "InvoiceItemsDialog", return_value=item_dialog
        ), patch.object(handler, "_print_single_pdf") as render:
            handler.print_single(
                {"sale_id": 7, "product_name": "Chain", "inventory_id": 2},
                is_thermal=False,
            )

        args = render.call_args.args
        final_history = args[9]
        items = args[10]
        self.assertEqual(final_history[0]["operation_number"], "VRS-000004")
        self.assertEqual(items[0]["custom_note"], "Certificate")
        self.assertEqual(args[8], 30)


class ClientExcelTabTests(QtWidgetTestCase):
    def make_tab(self, can_correct_sales=False):
        manager = SimpleNamespace(sales=MagicMock())
        with patch.object(clients_module, "defer_initial_load") as deferred:
            tab = self.keep_widget(
                ClientExcelTab(manager, current_user={"id": 1}, can_correct_sales=can_correct_sales)
            )
        deferred.assert_called_once_with(tab, tab.refresh_data)
        return tab, manager

    @staticmethod
    def rows():
        date = datetime.datetime(2026, 5, 24, 11, 30)
        return [
            {
                "NO": "00321",
                "record_type": "SALE",
                "document_type": "FACTURE",
                "sale_id": 321,
                "client_id": 8,
                "Nom": "Aya",
                "Dates": date,
                "Objets": "Chain",
                "Poids": 2,
                "Prix": 200,
                "Vers": 50,
                "Reste_DA": 150,
                "Reste_g": 1.5,
                "Etat": "Partial",
            },
            {
                "NO": "VRS-000004",
                "record_type": "PAYMENT",
                "document_type": "VERSEMENT",
                "client_document_type": "VERSEMENT_PRODUIT",
                "versement_type": "FACTURE",
                "sale_id": 321,
                "facture_number": "00321",
                "payment_id": 4,
                "client_id": 8,
                "Nom": "Aya",
                "Dates": date,
                "Objets": "Facture N 00321",
                "Poids": 1,
                "Vers": 50,
                "Reste_DA": 150,
                "Reste_g": 1.5,
                "Etat": "Partial",
            },
            {
                "NO": "VRS-000005",
                "record_type": "PAYMENT",
                "document_type": "VERSEMENT",
                "client_document_type": "VERSEMENT_LIBRE",
                "versement_type": "LIBRE",
                "client_id": 8,
                "Nom": "Aya",
                "Dates": date,
                "Objets": "Versement libre",
                "Poids": 0.5,
                "Vers": 75,
                "Disponible": 60,
                "Etat": "UNUSED",
            },
        ]

    def test_register_table_keeps_columns_content_sized_with_horizontal_scroll(self):
        tab, _manager = self.make_tab()
        header = tab.tbl.horizontalHeader()

        self.assertFalse(header.stretchLastSection())
        self.assertEqual(tab.tbl.horizontalScrollMode(), QAbstractItemView.ScrollPerPixel)
        self.assertEqual(tab.tbl.horizontalScrollBarPolicy(), Qt.ScrollBarAsNeeded)
        self.assertEqual(tab.tbl.textElideMode(), Qt.ElideNone)
        self.assertFalse(tab.tbl.wordWrap())
        self.assertEqual(header.sectionResizeMode(5), QHeaderView.Interactive)
        self.assertEqual(header.sectionResizeMode(13), QHeaderView.Interactive)
        self.assertTrue(tab.tbl.isSortingEnabled())
        self.assertTrue(header.isSortIndicatorShown())
        self.assertEqual(header.sortIndicatorSection(), 4)
        self.assertEqual(header.sortIndicatorOrder(), Qt.DescendingOrder)

        long_object = "Bracelet or 750 avec certificat fournisseur Atelier Nord et gravure detaillee"
        long_observation = "Crédit client avec observation complete visible dans le registre"
        row = dict(self.rows()[0], Objets=long_object, Observation=long_observation)

        tab._append_data_to_table([row])

        self.assertGreaterEqual(tab.tbl.columnWidth(5), tab.COLUMN_MIN_WIDTHS[5])
        self.assertGreaterEqual(tab.tbl.columnWidth(13), tab.COLUMN_MIN_WIDTHS[13])
        self.assertGreaterEqual(tab.tbl.horizontalHeader().length(), sum(tab.COLUMN_MIN_WIDTHS.values()))
        self.assertEqual(tab.tbl.item(0, 5).toolTip(), long_object)
        self.assertEqual(tab.tbl.item(0, 13).toolTip(), long_observation)

    def test_register_table_sorts_by_date_desc_by_default_and_numeric_headers(self):
        tab, _manager = self.make_tab()
        old_row = dict(
            self.rows()[0],
            NO="OLD",
            Dates=datetime.datetime(2026, 5, 1, 8, 0),
            Vers=900,
        )
        new_row = dict(
            self.rows()[1],
            NO="NEW",
            Dates=datetime.datetime(2026, 5, 24, 8, 0),
            Vers=10,
        )

        tab._append_data_to_table([old_row, new_row])

        self.assertEqual(tab.tbl.item(0, 0).text(), "NEW")

        tab.tbl.sortItems(8, Qt.DescendingOrder)

        self.assertEqual(tab.tbl.item(0, 0).text(), "OLD")

    def test_loading_documents_forwards_filters_and_keeps_vrs_as_primary_number(self):
        tab, manager = self.make_tab()
        manager.sales.get_excel_style_transactions_paginated.return_value = self.rows()
        tab.search_bar.setText("  Aya  ")
        tab.combo_debt.blockSignals(True)
        tab.combo_type.blockSignals(True)
        tab.combo_debt.setCurrentIndex(1)
        tab.combo_type.setCurrentIndex(2)
        tab.combo_debt.blockSignals(False)
        tab.combo_type.blockSignals(False)
        tab.date_start.blockSignals(True)
        tab.date_end.blockSignals(True)
        tab.date_start.setDate(QDate(2026, 5, 1))
        tab.date_end.setDate(QDate(2026, 5, 24))
        tab.date_start.blockSignals(False)
        tab.date_end.blockSignals(False)

        tab.load_excel_data(reset=True)

        kwargs = manager.sales.get_excel_style_transactions_paginated.call_args.kwargs
        self.assertEqual(kwargs["search_text"], "Aya")
        self.assertEqual(kwargs["debt_status"], "WITH_DEBT")
        self.assertEqual(kwargs["payment_type"], "VERSEMENT")
        self.assertEqual(kwargs["source_filter"], "ALL")
        self.assertEqual((kwargs["start_date"], kwargs["end_date"]), ("2026-05-01", "2026-05-24"))
        self.assertEqual(tab.tbl.item(1, 0).text(), "VRS-000004")
        self.assertEqual(tab.tbl.item(1, 2).text(), "00321")
        self.assertEqual(tab.tbl.item(2, 2).text(), "-")
        self.assertIn("Factures : 1", tab.lbl_summary.text())
        self.assertIn("VL libres : 1", tab.lbl_summary.text())
        self.assertIn("VP produits : 1", tab.lbl_summary.text())
        self.assertIn("60.00 DA", tab.lbl_summary.text())

    def test_register_labels_free_product_and_credit_documents_separately(self):
        tab, _manager = self.make_tab()
        product, free = self.rows()[1], self.rows()[2]
        credit = dict(
            product,
            NO="CC-000001",
            record_type="PAYMENT",
            document_type="CREDIT_CLIENT",
            client_document_type="CREDIT_CLIENT",
            versement_type="CREDIT_CLIENT",
            payment_type="CREDIT_CLIENT",
            Disponible=500,
        )

        tab.tbl.setSortingEnabled(False)
        tab._append_data_to_table([product, free, credit])

        self.assertEqual(tab.tbl.item(0, 1).text(), "Versement sur produit")
        self.assertEqual(tab.tbl.item(0, 9).text(), "-")
        self.assertEqual(tab.tbl.item(1, 1).text(), "Versement libre")
        self.assertIn("60.00", tab.tbl.item(1, 9).text())
        self.assertEqual(tab.tbl.item(2, 1).text(), "Règlement crédit client")
        self.assertEqual(tab.tbl.item(2, 9).text(), "-")

    def test_register_renders_new_top_level_versement_document_fields(self):
        tab, _manager = self.make_tab()
        row = {
            "id": 41,
            "document_type": "VERSEMENT",
            "document_number": "V-000041",
            "client_id": 8,
            "client_name": "Aya",
            "opened_at": datetime.datetime(2026, 5, 25, 9, 15),
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "notes": "Bague reservee",
            "total_amount": Decimal("1000.00"),
            "paid_amount": Decimal("250.00"),
            "remaining_amount": Decimal("750.00"),
            "total_weight": Decimal("5.000"),
            "paid_weight": Decimal("1.000"),
            "remaining_weight": Decimal("4.000"),
        }

        tab.tbl.setSortingEnabled(False)
        tab._append_data_to_table([row])

        self.assertEqual(tab.tbl.item(0, 0).text(), "V-000041")
        self.assertEqual(tab.tbl.item(0, 1).text(), "Versement sur produit")
        self.assertEqual(tab.tbl.item(0, 3).text(), "Aya")
        self.assertEqual(tab.tbl.item(0, 5).text(), "Bague reservee")
        self.assertEqual(tab.tbl.item(0, 7).text(), "1,000.00")
        self.assertEqual(tab.tbl.item(0, 8).text(), "250.00")
        self.assertEqual(tab.tbl.item(0, 10).text(), "750.00")
        self.assertEqual(tab.tbl.item(0, 11).text(), "4.00")
        self.assertEqual(tab.tbl.item(0, 12).text(), "Ouvert")
        self.assertFalse(bool(tab.tbl.item(0, 0).data(tab.ROLE_SALE_ID)))
        self.assertEqual(tab.tbl.item(0, 0).data(tab.ROLE_VERSEMENT_ID), 41)
        self.assertFalse(ClientExcelTab._is_product_versement({"document_type": "FACTURE"}))

    def test_top_level_versement_row_opens_payment_history_by_versement_id(self):
        tab, manager = self.make_tab()
        row = {
            "id": 41,
            "document_type": "VERSEMENT",
            "document_number": "V-000041",
            "client_id": 8,
            "client_name": "Aya",
            "opened_at": datetime.datetime(2026, 5, 25, 9, 15),
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "notes": "Bague reservee",
            "total_amount": Decimal("1000.00"),
            "paid_amount": Decimal("250.00"),
            "remaining_amount": Decimal("750.00"),
            "total_weight": Decimal("5.000"),
            "paid_weight": Decimal("1.000"),
            "remaining_weight": Decimal("4.000"),
        }

        tab.tbl.setSortingEnabled(False)
        tab._append_data_to_table([row])
        tab.tbl.selectRow(0)
        tab.tbl.setCurrentCell(0, 0)
        tab._on_selection_changed()

        self.assertTrue(tab.btn_sale_payments.isEnabled())
        with patch("ui.widgets.sales.sales.payment_history_dialog.PaymentHistoryDialog") as dialog:
            tab._open_selected_document()

        dialog.assert_called_once_with(None, manager, parent=tab, versement_id=41)
        dialog.return_value.exec.assert_called_once_with()

    def test_register_renders_weight_versement_items_and_filter(self):
        tab, manager = self.make_tab()
        row = {
            "id": 42,
            "document_type": "VERSEMENT",
            "document_number": "V-000042",
            "client_document_type": "VERSEMENT_POIDS",
            "client_id": 8,
            "client_name": "Aya",
            "opened_at": datetime.datetime(2026, 5, 26, 10, 0),
            "status": "OPEN",
            "items": [
                {"description": "Lingot 18K"},
                {"item_name": "Bracelet poids"},
            ],
            "total_amount": Decimal("1200.00"),
            "paid_amount": Decimal("300.00"),
            "remaining_amount": Decimal("900.00"),
            "total_weight": Decimal("6.000"),
            "paid_weight": Decimal("1.500"),
            "remaining_weight": Decimal("4.500"),
        }

        tab.tbl.setSortingEnabled(False)
        tab._append_data_to_table([row])

        self.assertEqual(tab.tbl.item(0, 1).text(), "Versement poids")
        self.assertEqual(tab.tbl.item(0, 5).text(), "Lingot 18K + Bracelet poids")
        self.assertEqual(tab.tbl.item(0, 6).text(), "6.00")
        self.assertEqual(tab.tbl.item(0, 8).text(), "300.00")
        self.assertEqual(tab.tbl.item(0, 10).text(), "900.00")
        self.assertEqual(tab.tbl.item(0, 11).text(), "4.50")
        self.assertTrue(ClientExcelTab._is_product_versement(row))
        self.assertTrue(ClientExcelTab._is_weight_versement(row))

        manager.sales.get_excel_style_transactions_paginated.return_value = []
        tab.combo_type.blockSignals(True)
        tab.combo_type.setCurrentIndex(tab.combo_type.findText("Versements poids"))
        tab.combo_type.blockSignals(False)
        tab.load_excel_data(reset=True)

        kwargs = manager.sales.get_excel_style_transactions_paginated.call_args.kwargs
        self.assertEqual(kwargs["payment_type"], "WEIGHT")

    def test_source_filter_forwards_legacy_credit_choice(self):
        tab, manager = self.make_tab()
        manager.sales.get_excel_style_transactions_paginated.return_value = []
        self.assertEqual(tab.combo_source.itemText(0), "Toutes les origines")
        self.assertEqual(tab.combo_source.itemText(1), "Documents normaux")
        self.assertEqual(tab.combo_source.itemText(2), "Origine crédit client")
        tab.combo_source.blockSignals(True)
        tab.combo_source.setCurrentIndex(2)
        tab.combo_source.blockSignals(False)

        tab.load_excel_data(reset=True)

        kwargs = manager.sales.get_excel_style_transactions_paginated.call_args.kwargs
        self.assertEqual(kwargs["source_filter"], "LEGACY_CLIENT_CREDIT")

    def test_empty_backend_keeps_tab_ready_for_fresh_database(self):
        tab, manager = self.make_tab()
        manager.sales.get_excel_style_transactions_paginated.return_value = []

        tab.load_excel_data(reset=True)

        self.assertEqual(tab.tbl.rowCount(), 0)
        self.assertEqual(tab.loaded_documents, [])
        self.assertEqual(tab.loaded_document_keys, set())
        self.assertFalse(tab.has_more_data)
        self.assertFalse(tab.btn_details.isEnabled())
        self.assertFalse(tab.btn_sale_payments.isEnabled())
        self.assertIn("Factures : 0", tab.lbl_summary.text())
        self.assertIn("VL libres : 0", tab.lbl_summary.text())
        self.assertIn("VP produits : 0", tab.lbl_summary.text())

    def test_existing_rows_without_legacy_fields_still_render_as_normal_factures(self):
        tab, _manager = self.make_tab()
        row = dict(self.rows()[0])
        for key in (
            "source_type",
            "is_legacy_credit",
            "legacy_source_ref",
            "legacy_import_batch_id",
            "legacy_description",
        ):
            row.pop(key, None)

        tab._append_data_to_table([row])

        self.assertEqual(tab.tbl.item(0, 1).text(), "Facture")
        self.assertFalse(bool(tab.tbl.item(0, 0).data(tab.ROLE_IS_LEGACY_CREDIT)))
        self.assertEqual(tab.tbl.item(0, 13).text(), "")
        self.assertEqual(tab.tbl.item(0, 0).data(tab.ROLE_SALE_ID), 321)

    def test_source_badges_show_normal_and_opening_balance(self):
        tab, _manager = self.make_tab()
        normal = dict(self.rows()[0], source_type="NORMAL")
        opening = dict(
            self.rows()[0],
            NO="OPEN-001",
            sale_id=902,
            source_type="LEGACY_OPENING_BALANCE",
            Observation="Initial balance",
        )

        tab._append_data_to_table([normal, opening])

        self.assertEqual(tab.tbl.item(0, 13).text(), "Normal")
        self.assertEqual(tab.tbl.item(1, 1).text(), "Balance initiale")
        self.assertIn("Balance initiale", tab.tbl.item(1, 13).text())
        self.assertEqual(tab.tbl.item(1, 0).background().color(), QColor("#fff8e1"))

    def test_selection_opens_sale_payments_for_linked_vrs_and_details_for_free_vrs(self):
        tab, _manager = self.make_tab()
        tab._append_data_to_table(self.rows()[1:])
        tab._open_sale_payments = MagicMock()
        tab._open_selected_client_details = MagicMock()

        tab.tbl.selectRow(0)
        tab._open_selected_document()
        tab._open_sale_payments.assert_called_once_with(321)
        self.assertTrue(tab.btn_sale_payments.isEnabled())

        tab.tbl.selectRow(1)
        tab._open_selected_document()
        tab._open_selected_client_details.assert_called_once_with()
        self.assertFalse(tab.btn_sale_payments.isEnabled())

    def test_legacy_credit_row_shows_nature_and_source_observation(self):
        tab, _manager = self.make_tab()
        row = {
            "NO": "00901",
            "record_type": "SALE",
            "document_type": "FACTURE",
            "source_type": "LEGACY_CLIENT_CREDIT",
            "is_legacy_credit": "1",
            "sale_id": 901,
            "client_id": 8,
            "Nom": "Aya",
            "Dates": "2026-01-15",
            "Objets": "Ancien solde",
            "Poids": Decimal("2.500"),
            "Prix": Decimal("200.00"),
            "Vers": Decimal("50.00"),
            "Reste_DA": Decimal("150.00"),
            "Reste_g": Decimal("1.250"),
            "Etat": "Partial",
            "Observation": "Solde repris",
            "legacy_source_ref": "CC-2026-R9",
            "legacy_description": "Credit Client 2026",
        }

        tab._append_data_to_table([row])

        self.assertEqual(tab.tbl.item(0, 1).text(), "Crédit client")
        self.assertEqual(tab.tbl.item(0, 1).foreground().color(), QColor("#8e44ad"))
        self.assertEqual(tab.tbl.item(0, 0).background().color(), QColor("#f7f0fb"))
        self.assertIn("Crédit client", tab.tbl.item(0, 0).toolTip())
        observation = tab.tbl.item(0, 13).text()
        self.assertIn("Crédit client", observation)
        self.assertIn("CC-2026-R9", observation)
        self.assertIn("Solde repris", observation)

    def test_legacy_credit_with_sale_keeps_payment_history_navigation(self):
        tab, _manager = self.make_tab()
        row = dict(self.rows()[0], source_type="LEGACY_CLIENT_CREDIT", is_legacy_credit=True)
        tab._append_data_to_table([row])
        tab._open_sale_payments = MagicMock()
        tab._open_selected_client_details = MagicMock()

        tab.tbl.selectRow(0)
        tab._open_selected_document()

        tab._open_sale_payments.assert_called_once_with(321)
        tab._open_selected_client_details.assert_not_called()
        self.assertTrue(tab.btn_sale_payments.isEnabled())

    def test_legacy_credit_without_sale_opens_client_details(self):
        tab, _manager = self.make_tab()
        row = dict(
            self.rows()[0],
            NO="LEGACY-001",
            sale_id=None,
            source_type="LEGACY_CLIENT_CREDIT",
            is_legacy_credit=True,
        )
        tab._append_data_to_table([row])
        tab._open_sale_payments = MagicMock()
        tab._open_selected_client_details = MagicMock()

        tab.tbl.selectRow(0)
        tab._open_selected_document()

        tab._open_selected_client_details.assert_called_once_with()
        tab._open_sale_payments.assert_not_called()
        self.assertFalse(tab.btn_sale_payments.isEnabled())

    def test_legacy_credit_without_sale_shows_clear_payment_message(self):
        tab, _manager = self.make_tab()
        row = dict(
            self.rows()[0],
            NO="LEGACY-001",
            sale_id=None,
            source_type="LEGACY_CLIENT_CREDIT",
            is_legacy_credit=True,
        )
        tab._append_data_to_table([row])
        tab.tbl.setCurrentItem(tab.tbl.item(0, 0))
        tab.tbl.setCurrentCell(0, 0)
        tab.tbl.selectRow(0)

        with patch.object(clients_module.QMessageBox, "information") as information:
            tab._open_selected_sale_payments()

        information.assert_called_once()
        args = information.call_args.args
        self.assertIn("Cr", args[1])
        self.assertIn("facture", args[2].lower())

    def test_context_menu_hides_correction_and_keeps_safe_legacy_actions(self):
        tab, _manager = self.make_tab(can_correct_sales=True)
        row = dict(self.rows()[0], source_type="LEGACY_CLIENT_CREDIT", is_legacy_credit=True)
        tab._append_data_to_table([row])

        class FakeMenu:
            last = None

            def __init__(self, *_args, **_kwargs):
                self.labels = []
                FakeMenu.last = self

            def setStyleSheet(self, *_args):
                pass

            def addAction(self, *_args):
                label = _args[-1]
                self.labels.append(label)
                return object()

            def addSeparator(self):
                self.labels.append("---")

            def exec(self, *_args):
                return None

        menu_pos = tab.tbl.visualItemRect(tab.tbl.item(0, 0)).center()
        with patch.object(clients_module, "QMenu", FakeMenu):
            tab._show_context_menu(menu_pos)

        labels = FakeMenu.last.labels
        self.assertTrue(any("origine" in label.lower() for label in labels))
        self.assertTrue(any("facture et paiements" in label for label in labels))
        self.assertFalse(any("Correction" in label for label in labels))

    def test_legacy_source_info_handles_missing_batch(self):
        tab, _manager = self.make_tab()
        row = dict(self.rows()[0], source_type="LEGACY_CLIENT_CREDIT", is_legacy_credit=True)
        tab._append_data_to_table([row])
        tab.tbl.setCurrentCell(0, 0)
        tab.tbl.selectRow(0)

        with patch.object(clients_module.QMessageBox, "information") as information:
            tab._show_legacy_source_info()

        information.assert_called_once()
        self.assertIn("Crédit client", information.call_args.args[2])

    def test_legacy_credit_correction_is_blocked_even_for_admin(self):
        tab, _manager = self.make_tab(can_correct_sales=True)
        row = dict(self.rows()[0], source_type="LEGACY_CLIENT_CREDIT", is_legacy_credit=True)
        tab._append_data_to_table([row])
        tab.tbl.setCurrentCell(0, 0)
        tab.tbl.selectRow(0)

        with patch.object(clients_module.QMessageBox, "warning") as warning, \
             patch("ui.widgets.payment.correction_dialog.SaleCorrectionDialog") as dialog:
            tab._open_correction_dialog(321)

        warning.assert_called_once()
        dialog.assert_not_called()

    def test_summary_includes_legacy_credit_totals_only_for_factures(self):
        tab, _manager = self.make_tab()
        legacy_facture = dict(
            self.rows()[0],
            source_type="LEGACY_CLIENT_CREDIT",
            is_legacy_credit=True,
            Reste_DA=Decimal("150.00"),
            Reste_g=Decimal("1.25"),
        )
        legacy_payment = dict(
            self.rows()[1],
            source_type="LEGACY_CLIENT_CREDIT",
            is_legacy_credit=True,
            Reste_DA=Decimal("999.00"),
            Reste_g=Decimal("9.99"),
        )
        tab.loaded_documents = [legacy_facture, legacy_payment, self.rows()[2]]

        tab._update_loaded_summary()

        summary = tab.lbl_summary.text()
        self.assertIn("Factures : 0", summary)
        self.assertIn("VL libres : 1", summary)
        self.assertIn("VP produits : 0", summary)
        self.assertIn("Crédit client : 1", summary)
        self.assertIn("Solde Crédit client : 150.00 DA", summary)
        self.assertIn("Poids Crédit client : 1.25 g", summary)
        self.assertNotIn("999.00", summary)

    def test_summary_deduplicates_legacy_factures_even_if_loaded_twice(self):
        tab, _manager = self.make_tab()
        legacy_facture = dict(
            self.rows()[0],
            source_type="LEGACY_CLIENT_CREDIT",
            is_legacy_credit=True,
            Reste_DA=Decimal("150.00"),
            Reste_g=Decimal("1.25"),
        )
        tab.loaded_documents = [legacy_facture, dict(legacy_facture)]

        tab._update_loaded_summary()

        summary = tab.lbl_summary.text()
        self.assertIn("Crédit client : 1", summary)
        self.assertIn("Solde Crédit client : 150.00 DA", summary)
        self.assertNotIn("300.00", summary)

    def test_summary_does_not_double_count_legacy_duplicate_from_lazy_pages(self):
        tab, manager = self.make_tab()
        legacy_facture = dict(
            self.rows()[0],
            source_type="LEGACY_CLIENT_CREDIT",
            is_legacy_credit=True,
        )
        tab.page_limit = 1
        manager.sales.get_excel_style_transactions_paginated.side_effect = [
            [legacy_facture],
            [legacy_facture],
        ]

        tab.load_excel_data(reset=True)
        tab.load_excel_data(reset=False)

        summary = tab.lbl_summary.text()
        self.assertEqual(len(tab.loaded_documents), 1)
        self.assertIn("Crédit client : 1", summary)
        self.assertIn("Solde Crédit client : 150.00 DA", summary)

    def test_lazy_scroll_loads_next_page_only_when_more_data_is_available(self):
        tab, _manager = self.make_tab()
        tab.tbl.verticalScrollBar().setMaximum(100)
        tab.load_excel_data = MagicMock()

        tab._on_table_scroll(55)
        tab._on_table_scroll(49)
        self.assertEqual(tab.load_excel_data.call_count, 1)
        tab.load_excel_data.assert_called_with(reset=False)

    def test_pagination_appends_documents_and_stops_after_short_page(self):
        tab, manager = self.make_tab()
        tab.page_limit = 2
        manager.sales.get_excel_style_transactions_paginated.side_effect = [
            self.rows()[:2],
            self.rows()[2:],
        ]

        tab.load_excel_data(reset=True)
        tab.load_excel_data(reset=False)

        self.assertEqual(tab.tbl.rowCount(), 3)
        self.assertEqual(tab.current_offset, 4)
        self.assertFalse(tab.has_more_data)
        self.assertEqual(
            manager.sales.get_excel_style_transactions_paginated.call_args_list[1].kwargs["offset"],
            2,
        )

    def test_reset_clears_loaded_rows_and_document_keys(self):
        tab, manager = self.make_tab()
        manager.sales.get_excel_style_transactions_paginated.return_value = self.rows()[:1]

        tab.load_excel_data(reset=True)
        self.assertEqual(tab.tbl.rowCount(), 1)
        self.assertTrue(tab.loaded_documents)
        self.assertTrue(tab.loaded_document_keys)

        manager.sales.get_excel_style_transactions_paginated.reset_mock()
        manager.sales.get_excel_style_transactions_paginated.return_value = []
        tab.load_excel_data(reset=True)

        self.assertEqual(tab.tbl.rowCount(), 0)
        self.assertEqual(tab.loaded_documents, [])
        self.assertEqual(tab.loaded_document_keys, set())
        self.assertEqual(tab.current_offset, 0)

    def test_lazy_loading_keeps_source_filter_on_next_page(self):
        tab, manager = self.make_tab()
        tab.page_limit = 1
        tab.combo_source.blockSignals(True)
        tab.combo_source.setCurrentIndex(2)
        tab.combo_source.blockSignals(False)
        manager.sales.get_excel_style_transactions_paginated.side_effect = [
            self.rows()[:1],
            self.rows()[1:2],
        ]

        tab.load_excel_data(reset=True)
        tab.load_excel_data(reset=False)

        self.assertEqual(
            manager.sales.get_excel_style_transactions_paginated.call_args_list[0].kwargs["source_filter"],
            "LEGACY_CLIENT_CREDIT",
        )
        self.assertEqual(
            manager.sales.get_excel_style_transactions_paginated.call_args_list[1].kwargs["source_filter"],
            "LEGACY_CLIENT_CREDIT",
        )

    def test_overlapping_lazy_pages_do_not_duplicate_numbered_documents(self):
        tab, manager = self.make_tab()
        tab.page_limit = 2
        manager.sales.get_excel_style_transactions_paginated.side_effect = [
            self.rows()[:2],
            [self.rows()[1], self.rows()[2]],
        ]

        tab.load_excel_data(reset=True)
        tab.load_excel_data(reset=False)

        shown_numbers = [tab.tbl.item(row, 0).text() for row in range(tab.tbl.rowCount())]
        self.assertEqual(shown_numbers, ["00321", "VRS-000004", "VRS-000005"])
        self.assertEqual(len(tab.loaded_documents), 3)
        self.assertIn("VL libres : 1", tab.lbl_summary.text())
        self.assertIn("VP produits : 1", tab.lbl_summary.text())

    def test_current_month_filter_changes_both_dates_with_one_reload(self):
        tab, manager = self.make_tab()
        manager.sales.get_excel_style_transactions_paginated.return_value = []

        tab._show_current_month()

        manager.sales.get_excel_style_transactions_paginated.assert_called_once()
        kwargs = manager.sales.get_excel_style_transactions_paginated.call_args.kwargs
        self.assertEqual(kwargs["start_date"][:7], kwargs["end_date"][:7])

    def test_pending_lazy_load_does_not_issue_a_second_backend_request(self):
        tab, manager = self.make_tab()
        tab.is_loading = True

        tab.load_excel_data(reset=False)

        manager.sales.get_excel_style_transactions_paginated.assert_not_called()

    def test_data_load_failure_releases_loading_guard_without_adding_rows(self):
        tab, manager = self.make_tab()
        manager.sales.get_excel_style_transactions_paginated.side_effect = RuntimeError("db unavailable")

        tab.load_excel_data(reset=True)

        self.assertFalse(tab.is_loading)
        self.assertEqual(tab.tbl.rowCount(), 0)

    def test_correction_dialog_is_permission_gated_then_refreshes_after_acceptance(self):
        denied, _manager = self.make_tab(can_correct_sales=False)
        with patch.object(clients_module.QMessageBox, "warning") as warning:
            denied._open_correction_dialog(321)
        warning.assert_called_once()

        allowed, _manager = self.make_tab(can_correct_sales=True)
        allowed.load_excel_data = MagicMock()
        with patch("ui.widgets.payment.correction_dialog.SaleCorrectionDialog") as dialog:
            dialog.return_value.exec.return_value = True
            allowed._open_correction_dialog(321)
        dialog.assert_called_once_with(321, allowed.manager, allowed, current_user={"id": 1})
        allowed.load_excel_data.assert_called_once_with(reset=True)

    def test_client_details_look_up_selected_customer_and_reload_after_close(self):
        cursor = ScriptedCursor(responses=[{"id": 8, "name": "Aya"}])
        tab, _manager = self.make_tab(can_correct_sales=True)
        tab.manager.db = FakeDB(FakeConnection(cursor))
        tab._append_data_to_table([self.rows()[0]])
        tab.tbl.selectRow(0)
        tab.load_excel_data = MagicMock()

        with patch("ui.dialogs.customer_detail_dialog.CustomerDetailDialog") as dialog:
            tab._open_selected_client_details()

        dialog.assert_called_once_with(
            {"id": 8, "name": "Aya"},
            tab.manager,
            parent=tab,
            can_correct_sales=True,
        )
        dialog.return_value.showMaximized.assert_called_once_with()
        dialog.return_value.exec.assert_called_once_with()
        tab.load_excel_data.assert_called_once_with(reset=True)

    def test_client_details_uses_selected_row_when_current_row_is_not_set(self):
        cursor = ScriptedCursor(responses=[{"id": 8, "name": "Aya"}])
        tab, _manager = self.make_tab(can_correct_sales=True)
        tab.manager.db = FakeDB(FakeConnection(cursor))
        tab._append_data_to_table([self.rows()[0]])
        tab.tbl.clearSelection()
        tab.tbl.item(0, 0).setSelected(True)
        tab.load_excel_data = MagicMock()

        with patch("ui.dialogs.customer_detail_dialog.CustomerDetailDialog") as dialog:
            tab._open_selected_client_details()

        dialog.assert_called_once()
        tab.load_excel_data.assert_called_once_with(reset=True)

    def test_unlinked_versement_cannot_open_facture_payments(self):
        tab, _manager = self.make_tab()
        tab._append_data_to_table([self.rows()[2]])
        tab.tbl.selectRow(0)

        with patch.object(clients_module.QMessageBox, "information") as information:
            tab._open_selected_sale_payments()

        information.assert_called_once()


class SaleCorrectionDialogTests(QtWidgetTestCase):
    def make_dialog(self, extra_connections=()):
        load_cursor = ScriptedCursor(
            responses=[
                {
                    "client_id": 8,
                    "final_amount": 200,
                    "paid_amount": 50,
                    "total_weight": 4,
                    "paid_weight": 1,
                },
                {"id": 11, "name": "Chain", "barcode": "C-1"},
            ]
        )
        manager = SimpleNamespace(
            db=FakeDB(FakeConnection(load_cursor), *extra_connections),
            sales=MagicMock(),
        )
        dialog = self.keep_widget(SaleCorrectionDialog(321, manager))
        dialog.inp_reason.setText("Correction test")
        return dialog, manager

    def test_load_data_and_live_remainder_calculations_show_current_sale(self):
        dialog, _manager = self.make_dialog()

        self.assertEqual(dialog.sale_client_id, 8)
        self.assertEqual(dialog.current_inventory_id, 11)
        self.assertEqual(dialog.sale_item_count, 1)
        self.assertIn("Chain", dialog.lbl_current_product.text())
        self.assertEqual(dialog.lbl_rest_money.text(), "150.00")
        self.assertEqual(dialog.lbl_rest_weight.text(), "3.00")
        dialog.inp_paid_amount.setText("80")
        dialog.inp_paid_weight.setText("2.5")
        self.assertEqual(dialog.lbl_rest_money.text(), "120.00")
        self.assertEqual(dialog.lbl_rest_weight.text(), "1.50")

    def test_partial_correction_calculates_status_and_calls_sales_service(self):
        dialog, manager = self.make_dialog()
        manager.sales.force_correct_sale_and_item.return_value = True
        dialog.inp_paid_amount.setText("80")
        dialog.inp_paid_weight.setText("2")
        dialog.accept = MagicMock()

        with patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes), patch.object(
            correction_module.QMessageBox, "information"
        ):
            dialog.save_correction()

        data = manager.sales.force_correct_sale_and_item.call_args.args[1]
        self.assertEqual(data["payment_status"], "Partial")
        self.assertEqual(data["remaining_amount"], 120)
        self.assertEqual(data["remaining_weight"], 2)
        self.assertEqual(data["correction_reason"], "Correction test")
        self.assertEqual(data["user_id"], 1)
        self.assertIsNone(data["new_inventory_id"])
        dialog.accept.assert_called_once_with()

    def test_overpayment_is_rejected_before_persisting_correction(self):
        dialog, manager = self.make_dialog()
        dialog.inp_paid_amount.setText("250")

        with patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes), patch.object(
            correction_module.QMessageBox, "warning"
        ) as warning:
            dialog.save_correction()

        warning.assert_called_once()
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_declined_or_nonnumeric_correction_never_reaches_sales_service(self):
        dialog, manager = self.make_dialog()
        with patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.No):
            dialog.save_correction()
        manager.sales.force_correct_sale_and_item.assert_not_called()

        dialog.inp_paid_amount.setText("not-a-number")
        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "warning") as warning,
        ):
            dialog.save_correction()

        warning.assert_called_once()
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_nonfinite_correction_values_are_rejected(self):
        dialog, manager = self.make_dialog()
        dialog.inp_final_amount.setText("nan")

        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes) as question,
            patch.object(correction_module.QMessageBox, "warning") as warning,
        ):
            dialog.save_correction()

        warning.assert_called_once()
        question.assert_not_called()
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_correction_reason_is_required_before_persisting(self):
        dialog, manager = self.make_dialog()
        dialog.inp_reason.clear()

        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "warning") as warning,
        ):
            dialog.save_correction()

        warning.assert_called_once()
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_load_failure_blocks_any_subsequent_correction_attempt(self):
        manager = SimpleNamespace(
            db=FakeDB(FakeConnection(ScriptedCursor(responses=[RuntimeError("load failed")]))),
            sales=MagicMock(),
        )
        with patch.object(correction_module.QMessageBox, "critical"):
            dialog = self.keep_widget(SaleCorrectionDialog(321, manager))

        with patch.object(correction_module.QMessageBox, "warning") as warning:
            dialog.save_correction()

        warning.assert_called_once()
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_negative_weight_and_overpaid_weight_are_rejected(self):
        negative, negative_manager = self.make_dialog()
        negative.inp_paid_weight.setText("-1")
        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "warning") as warning,
        ):
            negative.save_correction()
        warning.assert_called_once()
        negative_manager.sales.force_correct_sale_and_item.assert_not_called()

        overpaid, overpaid_manager = self.make_dialog()
        overpaid.inp_paid_weight.setText("4.1")
        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "warning") as warning,
        ):
            overpaid.save_correction()
        warning.assert_called_once()
        overpaid_manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_correction_classifies_unpaid_and_paid_boundary_values(self):
        unpaid, unpaid_manager = self.make_dialog()
        unpaid_manager.sales.force_correct_sale_and_item.return_value = True
        unpaid.inp_paid_amount.setText("0")
        unpaid.inp_paid_weight.setText("0")
        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "information"),
        ):
            unpaid.save_correction()
        self.assertEqual(
            unpaid_manager.sales.force_correct_sale_and_item.call_args.args[1]["payment_status"],
            "Unpaid",
        )

        paid, paid_manager = self.make_dialog()
        paid_manager.sales.force_correct_sale_and_item.return_value = True
        paid.inp_paid_amount.setText("199.96")
        paid.inp_paid_weight.setText("3.996")
        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "information"),
        ):
            paid.save_correction()
        self.assertEqual(
            paid_manager.sales.force_correct_sale_and_item.call_args.args[1]["payment_status"],
            "Paid",
        )

    def test_reserved_replacement_for_other_customer_is_rejected(self):
        candidate = FakeConnection(
            ScriptedCursor(
                responses=[{"id": 12, "status": "Reserved", "reserved_for_client_id": 99}]
            )
        )
        dialog, manager = self.make_dialog((candidate,))
        dialog.inp_new_barcode.setText("NEW-1")

        with patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes), patch.object(
            correction_module.QMessageBox, "warning"
        ) as warning:
            dialog.save_correction()

        warning.assert_called_once()
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_multi_item_sale_replacement_is_rejected_without_inventory_lookup(self):
        dialog, manager = self.make_dialog()
        dialog.sale_item_count = 2
        dialog.inp_new_barcode.setText("NEW-1")

        with (
            patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(correction_module.QMessageBox, "warning") as warning,
        ):
            dialog.save_correction()

        warning.assert_called_once()
        self.assertEqual(manager.db.connection_calls, 1)
        manager.sales.force_correct_sale_and_item.assert_not_called()

    def test_available_replacement_is_forwarded_and_failed_save_keeps_dialog_open(self):
        candidate = FakeConnection(
            ScriptedCursor(
                responses=[{"id": 12, "status": "Available", "reserved_for_client_id": None}]
            )
        )
        dialog, manager = self.make_dialog((candidate,))
        manager.sales.force_correct_sale_and_item.return_value = False
        dialog.inp_new_barcode.setText("NEW-1")
        dialog.accept = MagicMock()

        with patch.object(correction_module.QMessageBox, "question", return_value=QMessageBox.Yes), patch.object(
            correction_module.QMessageBox, "warning"
        ) as warning:
            dialog.save_correction()

        data = manager.sales.force_correct_sale_and_item.call_args.args[1]
        self.assertEqual(data["new_inventory_id"], 12)
        warning.assert_called_once()
        dialog.accept.assert_not_called()


if __name__ == "__main__":
    unittest.main()
