import sys
import types
import unittest
from unittest.mock import patch

try:
    import mysql.connector  # noqa: F401
except ModuleNotFoundError:
    mysql_module = types.ModuleType("mysql")
    connector_module = types.ModuleType("mysql.connector")
    pooling_module = types.ModuleType("mysql.connector.pooling")
    connector_module.Error = Exception
    connector_module.connect = lambda *_args, **_kwargs: None
    pooling_module.MySQLConnectionPool = object
    connector_module.pooling = pooling_module
    mysql_module.connector = connector_module
    sys.modules["mysql"] = mysql_module
    sys.modules["mysql.connector"] = connector_module
    sys.modules["mysql.connector.pooling"] = pooling_module

try:
    import sqlalchemy  # noqa: F401
except ModuleNotFoundError:
    sqlalchemy_module = types.ModuleType("sqlalchemy")
    sqlalchemy_module.create_engine = lambda *_args, **_kwargs: None
    sqlalchemy_module.text = lambda value: value
    sys.modules["sqlalchemy"] = sqlalchemy_module

try:
    import dotenv  # noqa: F401
except ModuleNotFoundError:
    dotenv_module = types.ModuleType("dotenv")
    dotenv_module.load_dotenv = lambda *_args, **_kwargs: None
    sys.modules["dotenv"] = dotenv_module

from database.cash_box_manager import CashBoxManager
from database.client_payment_manager import ClientPaymentManager
from database.sales_manager.sale_payment_processor import SalePaymentProcessor
from database.sales_manager.sale_writer import SaleWriter
from database.versement_operations import (
    CREDIT_CLIENT,
    VERSEMENT_LIBRE,
    VERSEMENT_PRODUIT,
    ensure_client_payment_receipt,
    format_credit_client_receipt_number,
)
from test.support import FakeConnection, FakeDB, ScriptedCursor


def params_for(cursor, fragment):
    for query, params in cursor.executed:
        if fragment in query:
            return params
    raise AssertionError(f"Query fragment not executed: {fragment}")


def sql_text(cursor):
    return "\n".join(query for query, _params in cursor.executed)


class VersementNumberingPolicyTests(unittest.TestCase):
    def _weight_sale_item(self, **overrides):
        item = {
            "id": 4,
            "item_type": "WEIGHT",
            "selling_price": 100,
            "weight": 5,
            "quantity": 1,
            "metal_cost_per_gram": 10,
            "labor_cost_per_gram": 2,
        }
        item.update(overrides)
        return item

    def test_full_dzd_sale_creates_facture_only_without_client_payment_or_versement_operation(self):
        cursor = ScriptedCursor(
            responses=[{"remaining_weight": 5, "remaining_quantity": 1}],
            lastrowid=31,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        success, sale_id = writer.create_sale_transaction(
            client_id=8,
            items=[self._weight_sale_item()],
            discount=0,
            paid_amount=100,
        )

        self.assertTrue(success)
        self.assertEqual(sale_id, 31)
        sale_params = params_for(cursor, "INSERT INTO Sales")
        self.assertEqual(sale_params[10], "Paid")
        self.assertIn("INSERT INTO SaleItems", sql_text(cursor))
        self.assertNotIn("ClientPayments", sql_text(cursor))
        self.assertNotIn("VersementOperations", sql_text(cursor))
        self.assertNotIn("ClientVersementReceiptSequence", sql_text(cursor))
        self.assertEqual(conn.commits, 1)

    def test_full_multi_currency_sale_records_cash_facture_movements_only(self):
        cursor = ScriptedCursor(lastrowid=41)
        conn = FakeConnection(cursor)
        cash_box = CashBoxManager(FakeDB(conn))

        cash_box.add_transaction(
            2, 1, 60, "SALE", "Vente #31 DZD",
            session_id=10, related_sale_id=31, client_id=8,
            client_operation_type="FACTURE_VENTE",
        )
        cash_box.add_transaction(
            2, 3, 40, "SALE", "Vente #31 EUR",
            session_id=10, related_sale_id=31, client_id=8,
            client_operation_type="FACTURE_VENTE",
        )

        self.assertEqual(len(cursor.executed), 2)
        self.assertTrue(all("INSERT INTO MoneyTransactions" in query for query, _params in cursor.executed))
        self.assertEqual([params[4] for _query, params in cursor.executed], ["FACTURE_VENTE", "FACTURE_VENTE"])
        self.assertEqual([params[3] for _query, params in cursor.executed], ["SALE", "SALE"])
        self.assertNotIn("ClientPayments", sql_text(cursor))
        self.assertNotIn("VersementOperations", sql_text(cursor))
        self.assertNotIn("ClientVersementReceiptSequence", sql_text(cursor))
        self.assertEqual(conn.commits, 2)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(12, "VP-000012"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=77)
    def test_partial_sale_payment_creates_product_versement(self, ensure_operation, ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 5,
                    "client_id": 8,
                    "final_amount": 100,
                    "paid_amount": 0,
                    "total_weight": 5,
                    "remaining_weight": 5,
                    "paid_weight": 0,
                    "payment_status": "Unpaid",
                    "source_type": "NORMAL",
                },
                [],
                [],
            ],
            lastrowid=52,
        )
        processor = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(processor.add_payment(5, 40, current_gold_rate=20, notes="partial"))

        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[5], "ACOMPTE_PRODUIT")
        self.assertEqual(inserted[6], VERSEMENT_PRODUIT)
        self.assertEqual(inserted[7], 12)
        self.assertEqual(inserted[8], "VP-000012")
        ensure_receipt.assert_called_once_with(cursor, VERSEMENT_PRODUIT)
        ensure_operation.assert_called_once_with(
            cursor,
            client_id=8,
            sale_id=5,
            payment_type="ACOMPTE_PRODUIT",
            sale_source_type="NORMAL",
        )

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(13, "VP-000013"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=78)
    def test_later_payment_that_closes_partial_facture_stays_product_versement(self, _ensure_operation, ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 6,
                    "client_id": 8,
                    "final_amount": 100,
                    "paid_amount": 80,
                    "total_weight": 5,
                    "remaining_weight": 1,
                    "paid_weight": 4,
                    "payment_status": "Partial",
                    "source_type": "NORMAL",
                },
                [],
                [],
            ],
        )
        processor = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(processor.add_payment(6, 50, current_gold_rate=20, notes="final"))

        sale_update = params_for(cursor, "UPDATE Sales")
        self.assertEqual(sale_update[2], "Paid")
        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[5], "PAIEMENT_FACTURE")
        self.assertEqual(inserted[6], VERSEMENT_PRODUIT)
        self.assertEqual(inserted[8], "VP-000013")
        ensure_receipt.assert_called_once_with(cursor, VERSEMENT_PRODUIT)

    def test_free_versement_is_visible_as_available_free_balance_only(self):
        cursor = ScriptedCursor(
            responses=[
                [{
                    "id": 21,
                    "client_id": 8,
                    "sale_id": None,
                    "inventory_id": None,
                    "amount": 150,
                    "used_amount": 25,
                    "remaining_amount": 125,
                    "payment_type": VERSEMENT_LIBRE,
                    "document_type": VERSEMENT_LIBRE,
                    "receipt_sequence": 3,
                    "receipt_number": "VL-000003",
                    "versement_operation_id": 9,
                    "operation_number": "",
                }],
                {"net": 0},
            ]
        )
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        deposits = manager.get_available_deposits(8)

        self.assertEqual(len(deposits), 1)
        self.assertEqual(deposits[0]["id"], 21)
        self.assertEqual(deposits[0]["operation_number"], "VL-000003")
        query = cursor.executed[0][0]
        self.assertIn("cp.payment_type = 'VERSEMENT_LIBRE'", query)
        self.assertIn("cp.sale_id IS NULL", query)
        self.assertIn("cp.inventory_id IS NULL", query)
        self.assertIn("cp.document_type = 'VERSEMENT_LIBRE'", query)

    @patch("database.client_payment_manager.attach_source_payment_to_operation")
    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(14, "VP-000014"))
    @patch("database.client_payment_manager.ensure_versement_operation", return_value=79)
    def test_using_free_versement_on_product_consumes_free_balance_and_links_product_payment(
        self,
        ensure_operation,
        ensure_receipt,
        attach_source,
    ):
        cursor = ScriptedCursor(
            responses=[
                {
                    "amount": 150,
                    "used_amount": 25,
                    "payment_type": VERSEMENT_LIBRE,
                    "document_type": VERSEMENT_LIBRE,
                    "sale_id": None,
                    "inventory_id": None,
                },
                [],
                [],
            ],
            lastrowid=61,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_payment(
            8,
            75,
            sale_id=31,
            inventory_id=4,
            source_payment_id=21,
            notes="free balance converted to product",
        )

        self.assertEqual(payment_id, 61)
        self.assertIn("FOR UPDATE", cursor.executed[0][0])
        self.assertEqual(cursor.executed[1][1], (75.0, 21))
        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[1], 31)
        self.assertEqual(inserted[3], 4)
        self.assertEqual(inserted[5], "ACOMPTE_PRODUIT")
        self.assertEqual(inserted[6], VERSEMENT_PRODUIT)
        self.assertEqual(inserted[8], "VP-000014")
        self.assertEqual(inserted[14], 21)
        ensure_operation.assert_called_once_with(
            cursor,
            client_id=8,
            sale_id=31,
            payment_type="ACOMPTE_PRODUIT",
            source_payment_id=21,
            versement_operation_id=None,
        )
        ensure_receipt.assert_called_once_with(cursor, VERSEMENT_PRODUIT)
        attach_source.assert_called_once_with(cursor, 79, 61)
        self.assertEqual(conn.commits, 1)

    def test_credit_client_never_consumes_regular_versement_numbering(self):
        cursor = ScriptedCursor(responses=[None, {"receipt_sequence": 15}])

        self.assertEqual(ensure_client_payment_receipt(cursor, CREDIT_CLIENT), (None, ""))
        self.assertEqual(ensure_client_payment_receipt(cursor, VERSEMENT_PRODUIT), (15, "VP-000015"))
        self.assertEqual(len(cursor.executed), 2)
        self.assertIn("ClientVersementReceiptSequence", cursor.executed[0][0])

        credit_number = format_credit_client_receipt_number(fallback_id=44)
        self.assertEqual(credit_number, "CC-000044")
        self.assertFalse(credit_number.startswith(("VL-", "VP-", "VRS-")))


if __name__ == "__main__":
    unittest.main()
