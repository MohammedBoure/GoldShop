import os
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from database.client_credit_manager import ClientCreditManager
from database.reports_manager import ReportsManager
from database.statistics_manager import StatisticsManager
from database.supplier_credit_manager import SupplierCreditManager
from database.system_logger import active_user_id
from test.support import FakeConnection, FakeDB, ScriptedCursor
from ui.widgets.partners.client_credit_dialog import ClientCreditEditorDialog
from ui.widgets.partners.clients_tab import ClientsTab
from ui.widgets.partners.supplier_ledger_dialogs import SupplierCreditDialog
from ui.widgets.partners.suppliers_view import SuppliersView
from database.sales_manager.sale_reader import SaleReader
from database.versement_operations import (
    CREDIT_CLIENT,
    VERSEMENT_LIBRE,
    VERSEMENT_PRODUIT,
    ensure_client_payment_receipt,
    format_credit_client_receipt_number,
    normalize_client_payment_number,
)


ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}
LEGACY_SALES_COLUMNS = [
    {"Field": "source_type"},
    {"Field": "legacy_source_ref"},
    {"Field": "legacy_import_batch_id"},
    {"Field": "legacy_description"},
]


class LegacyCreditDatabaseAcceptanceTests(unittest.TestCase):
    def test_credit_client_receipt_numbering_is_separate_from_vl_vp_sequence(self):
        cursor = ScriptedCursor(responses=[None, {"receipt_sequence": 4}])

        self.assertEqual(ensure_client_payment_receipt(cursor, CREDIT_CLIENT), (None, ""))
        self.assertEqual(ensure_client_payment_receipt(cursor, VERSEMENT_LIBRE), (4, "VL-000004"))

        self.assertEqual(len(cursor.executed), 2)
        self.assertIn("ClientVersementReceiptSequence", cursor.executed[0][0])
        self.assertIn("LAST_INSERT_ID", cursor.executed[1][0])

        credit_number = format_credit_client_receipt_number(fallback_id=18)
        self.assertEqual(credit_number, "CC-000018")
        self.assertFalse(credit_number.startswith(("VL-", "VP-", "VRS-")))

    def test_credit_client_normalization_keeps_legacy_rows_without_vl_vp_renumbering(self):
        legacy_credit = {
            "id": 18,
            "document_type": CREDIT_CLIENT,
            "receipt_number": "Credit-ancien-18",
            "operation_number": "VRS-000077",
            "versement_operation_id": 77,
        }

        normalized = normalize_client_payment_number(legacy_credit)

        self.assertEqual(normalized["receipt_number"], "Credit-ancien-18")
        self.assertEqual(normalized["operation_number"], "Credit-ancien-18")
        self.assertFalse(normalized["operation_number"].startswith(("VL-", "VP-", "VRS-")))

    def test_credit_client_appears_as_independent_document_in_transaction_reader(self):
        credit_row = {
            "NO": "CC-000018",
            "record_type": "PAYMENT",
            "document_type": "CREDIT_CLIENT",
            "client_document_type": "CREDIT_CLIENT",
            "versement_type": "CREDIT_CLIENT",
            "operation_number": "CC-000018",
            "Objets": "Credit client",
        }
        cursor = ScriptedCursor(responses=[LEGACY_SALES_COLUMNS, [credit_row]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_excel_style_transactions_paginated(payment_type="CREDIT_CLIENT")

        self.assertEqual(rows, [credit_row])
        query, _params = cursor.executed[-1]
        self.assertIn("THEN 'CREDIT_CLIENT'", query)
        self.assertIn("CASE", query)
        self.assertIn("WHEN", query)
        self.assertIn("THEN 'Credit client'", query)
        self.assertIn("AND client_document_type = 'CREDIT_CLIENT'", query)

    def test_regular_versement_filters_do_not_select_credit_client_documents(self):
        for payment_filter, expected_filter in (
            ("VERSEMENT", "AND document_type = 'VERSEMENT'"),
            ("VERSEMENT_LIBRE", "AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_LIBRE'"),
            ("VERSEMENT_PRODUIT", "AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_PRODUIT'"),
        ):
            cursor = ScriptedCursor(responses=[LEGACY_SALES_COLUMNS, []])
            reader = SaleReader(FakeDB(FakeConnection(cursor)))

            rows = reader.get_excel_style_transactions_paginated(payment_type=payment_filter)

            self.assertEqual(rows, [])
            query, _params = cursor.executed[-1]
            self.assertIn("THEN 'CREDIT_CLIENT'", query)
            self.assertIn("ELSE 'VERSEMENT'", query)
            self.assertIn(expected_filter, query)
            self.assertNotIn("AND client_document_type = 'CREDIT_CLIENT'", query)

        normal_cursor = ScriptedCursor(responses=[LEGACY_SALES_COLUMNS, []])
        reader = SaleReader(FakeDB(FakeConnection(normal_cursor)))
        reader.get_excel_style_transactions_paginated(source_filter="NORMAL")
        normal_query, normal_params = normal_cursor.executed[-1]
        self.assertIn("client_document_type <> 'CREDIT_CLIENT'", normal_query)
        self.assertEqual(normal_params[-1], "NORMAL")

    def test_client_credit_can_be_staged_then_published_to_sales(self):
        stage_cursor = ScriptedCursor(responses=[ADMIN], lastrowid=73)
        stage_conn = FakeConnection(stage_cursor)
        manager = ClientCreditManager(FakeDB(stage_conn))

        count = manager.stage_credit_rows(
            12,
            [{
                "row_number": 1,
                "client_id": 8,
                "client_name": "Client Review",
                "credit_date": "2026-05-29",
                "object_description": "Balance initiale",
                "amount_da": 1200,
                "paid_amount_da": 200,
                "remaining_amount_da": 1000,
                "weight_g": 1.5,
                "validation_status": "READY",
            }],
            replace=True,
            user_id=9,
        )

        self.assertEqual(count, 1)
        stage_sql = "\n".join(query for query, _params in stage_cursor.executed)
        self.assertIn("INSERT INTO LegacyClientCreditRows", stage_sql)

        staged_row = {
            "id": 73,
            "batch_id": 12,
            "import_row_id": None,
            "client_id": 8,
            "client_name": "Client Review",
            "credit_date": "2026-05-29",
            "object_description": "Balance initiale",
            "weight_g": "1.500",
            "amount_da": "1200.00",
            "paid_amount_da": "200.00",
            "remaining_amount_da": "1000.00",
            "row_identity": "client-row-ref",
            "validation_status": "READY",
            "published_sale_id": None,
        }
        publish_cursor = ScriptedCursor(responses=[ADMIN, staged_row], lastrowid=91)
        publish_conn = FakeConnection(publish_cursor)
        publisher = ClientCreditManager(FakeDB(publish_conn))

        sale_id = publisher.publish_staged_credit_row(73, user_id=9)

        self.assertEqual(sale_id, 91)
        publish_sql = "\n".join(query for query, _params in publish_cursor.executed)
        self.assertIn("INSERT INTO Sales", publish_sql)
        self.assertIn("UPDATE LegacyClientCreditRows", publish_sql)
        sale_params = next(
            params for query, params in publish_cursor.executed if "INSERT INTO Sales" in query
        )
        self.assertEqual(sale_params[10], "LEGACY_CLIENT_CREDIT")

    def test_supplier_credit_can_be_staged_then_published_to_supplier_operations(self):
        create_cursor = ScriptedCursor(responses=[ADMIN, None], lastrowid=34)
        manager = SupplierCreditManager(FakeDB(FakeConnection(create_cursor)))

        row_id = manager.create_supplier_credit_row(
            supplier_name="Supplier Review",
            account_code="LOCAL",
            operation_date="2026-05-29",
            operation_type="OPENING_BALANCE",
            ledger_domain="SUPPLIER",
            article_description="Balance initiale",
            raw_weight=3,
            input_purity=750,
            accounted_weight=3,
            labor_price_per_gram=0,
            labor_amount=0,
            money_amount=120,
            observation="review note",
            user_id=9,
        )

        self.assertEqual(row_id, 34)
        create_sql = "\n".join(query for query, _params in create_cursor.executed)
        self.assertIn("INSERT INTO LegacySupplierCreditRows", create_sql)
        self.assertIn("SUPPLIER_CREDIT", create_sql)

        staged_row = {
            "id": 34,
            "batch_id": 12,
            "supplier_id": 4,
            "supplier_account_id": 8,
            "supplier_name": None,
            "account_code": None,
            "operation_date": "2026-05-29",
            "article_description": "Balance initiale",
            "raw_weight": 3,
            "input_purity": 750,
            "accounted_weight": 3,
            "labor_price_per_gram": 0,
            "labor_amount": 0,
            "money_amount": 120,
            "observation": "review note",
            "validation_status": "READY",
            "published_operation_id": None,
        }
        account = {
            "id": 8,
            "supplier_id": 4,
            "code": "LOCAL",
            "name": "Local",
            "account_type": "LOCAL",
            "reference_metal_type_id": 1,
            "reference_purity": 750,
            "is_active": True,
        }
        publish_cursor = ScriptedCursor(
            responses=[ADMIN, staged_row, {"id": 4, "is_active": True}, account],
            lastrowid=88,
            rowcount=1,
        )
        publish_conn = FakeConnection(publish_cursor)
        publisher = SupplierCreditManager(FakeDB(publish_conn))

        success, message, operation_id = publisher.publish_supplier_credit_row(34, user_id=9)

        self.assertTrue(success, message)
        self.assertEqual(operation_id, 88)
        publish_sql = "\n".join(query for query, _params in publish_cursor.executed)
        self.assertIn("INSERT INTO SupplierOperations", publish_sql)
        self.assertIn("UPDATE LegacySupplierCreditRows", publish_sql)
        operation_params = next(
            params for query, params in publish_cursor.executed
            if "INSERT INTO SupplierOperations" in query
        )
        self.assertEqual(operation_params[2], "OPENING_BALANCE")
        self.assertEqual(operation_params[6], "SUPPLIER_CREDIT")


class LegacyCreditUiAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch("qtawesome.icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)

    def test_client_credit_dialog_validation_accepts_clean_manual_payload(self):
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[]))
        )
        dialog = ClientCreditEditorDialog(manager)
        self.addCleanup(dialog.close)

        self.assertIn("client", dialog._validate_payload(dialog.get_payload()).lower())
        dialog.inp_client_name.setText("Client Review")
        self.assertIn("montant", dialog._validate_payload(dialog.get_payload()).lower())
        dialog.inp_object.setText("Balance initiale")
        dialog.spin_amount.setValue(1000)
        dialog.spin_paid.setValue(250)

        payload = dialog.get_payload()

        self.assertEqual(payload["remaining_amount_da"], 750)
        self.assertEqual(dialog._validate_payload(payload), "")

    def test_client_credit_table_empty_state_and_publish_action(self):
        ready_credit = {
            "id": 7,
            "client_id": 3,
            "client_name": "Client Review",
            "credit_date": "2026-05-29",
            "object_description": "Balance initiale",
            "weight_g": 0,
            "amount_da": 1000,
            "paid_amount_da": 0,
            "remaining_amount_da": 1000,
            "validation_status": "READY",
            "published_sale_id": None,
            "observation": "",
        }
        service = SimpleNamespace(
            list_staged_credit_rows=MagicMock(side_effect=[[], [ready_credit], [ready_credit]]),
            publish_staged_credit_row=MagicMock(return_value=91),
        )
        manager = SimpleNamespace(
            clients=SimpleNamespace(get_clients_paginated=MagicMock(return_value=[])),
            client_credits=service,
        )
        with patch("ui.widgets.partners.clients_tab.defer_initial_load"):
            tab = ClientsTab(manager)
        self.addCleanup(tab.close)

        tab.load_credit_client_data()
        self.assertEqual(tab.tbl_client_credit.rowCount(), 0)
        self.assertFalse(tab.lbl_credit_empty.isHidden())
        self.assertIn("Aucun", tab.lbl_credit_empty.text())

        token = active_user_id.set(9)
        try:
            tab.load_credit_client_data()
            tab.tbl_client_credit.selectRow(0)
            with (
                patch("ui.widgets.partners.clients_tab.QMessageBox.question", return_value=QMessageBox.Yes),
                patch("ui.widgets.partners.clients_tab.QMessageBox.information"),
            ):
                tab.publish_selected_credit()
        finally:
            active_user_id.reset(token)

        service.publish_staged_credit_row.assert_called_once_with(7, user_id=9)

    def test_supplier_credit_dialog_validation_and_table_filters(self):
        dialog_manager = SimpleNamespace(
            suppliers=SimpleNamespace(get_suppliers_with_current_balances=MagicMock(return_value=[])),
            supplier_operations=SimpleNamespace(
                get_supplier_account_summary=MagicMock(return_value={"accounts": []})
            ),
        )
        dialog = SupplierCreditDialog(dialog_manager)
        self.addCleanup(dialog.close)

        self.assertIn("fournisseur", dialog._validation_error(dialog.get_payload()).lower())
        dialog.inp_supplier_name.setText("Supplier Review")
        self.assertIn("compte", dialog._validation_error(dialog.get_payload()).lower())

        view_manager = SimpleNamespace(suppliers=MagicMock(), supplier_credits=MagicMock())
        view_manager.suppliers.get_suppliers_with_current_balances.return_value = [
            {"id": 12, "name": "Supplier Review"}
        ]
        view_manager.supplier_credits.list_supplier_credit_rows.return_value = []
        with (
            patch("ui.widgets.partners.suppliers_view.defer_initial_load"),
            patch("ui.widgets.partners.suppliers_view.qta.icon", return_value=QIcon()),
        ):
            view = SuppliersView(view_manager)
        self.addCleanup(view.close)

        view._reload_credit_supplier_filter()
        view.combo_credit_supplier.setCurrentIndex(1)
        view.inp_credit_account.setText("LOCAL")
        view.combo_credit_status.setCurrentIndex(2)
        view.combo_credit_domain.setCurrentIndex(1)
        view.load_supplier_credit_rows()

        kwargs = view_manager.supplier_credits.list_supplier_credit_rows.call_args.kwargs
        self.assertEqual(kwargs["supplier_id"], 12)
        self.assertEqual(kwargs["account_code"], "LOCAL")
        self.assertEqual(kwargs["status"], "READY")
        self.assertEqual(kwargs["ledger_domain"], "SUPPLIER")

    def test_daily_credit_ui_paths_do_not_read_excel_workbooks(self):
        checked_files = [
            "ui/widgets/partners/clients_tab.py",
            "ui/widgets/partners/client_credit_dialog.py",
            "ui/widgets/partners/suppliers_view.py",
            "ui/widgets/partners/supplier_ledger_dialogs.py",
        ]
        forbidden_tokens = [
            "exel/",
            "exel\\",
            "Credit Client 2026.xls",
            "Credit Fournisseurs 2026.xls",
            "read_excel",
            "xlrd",
            "openpyxl",
        ]

        for file_name in checked_files:
            source = Path(file_name).read_text(encoding="utf-8")
            for token in forbidden_tokens:
                self.assertNotIn(token, source, f"{file_name} should not depend on {token}")


class LegacyCreditReportsAcceptanceTests(unittest.TestCase):
    def test_legacy_client_credit_is_excluded_from_daily_sales_summary(self):
        cursor = ScriptedCursor(
            responses=[
                {"count": 1, "total": 1000},
                {"total": 100},
                {"total": 200},
            ]
        )
        manager = ReportsManager(FakeDB(FakeConnection(cursor)))

        summary = manager.get_daily_summary("2026-05-29")

        self.assertEqual(summary["sales_count"], 1)
        self.assertIn("COALESCE(source_type, 'NORMAL') = 'NORMAL'", cursor.executed[0][0])

    def test_supplier_legacy_credit_does_not_inflate_purchase_trend(self):
        cursor = ScriptedCursor(responses=[[{"date": "2026-05-29", "daily_cost": 0}]])
        manager = StatisticsManager(FakeDB(FakeConnection(cursor)))

        rows = manager.get_purchases_trend(30)

        self.assertEqual(rows, [{"date": "2026-05-29", "daily_cost": 0}])
        query = cursor.executed[0][0]
        self.assertIn("LEFT JOIN SupplierOperations so", query)
        self.assertIn("COALESCE(so.source_kind, 'MANUAL') <> 'SUPPLIER_CREDIT'", query)
        self.assertIn("so.operation_type = 'GOODS_RECEIPT'", query)


if __name__ == "__main__":
    unittest.main()
