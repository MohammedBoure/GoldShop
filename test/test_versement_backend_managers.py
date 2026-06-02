import unittest
from unittest.mock import patch

from database.cash_box_manager import CashBoxManager
from database.client_payment_manager import ClientPaymentManager
from database.sales_manager.sale_payment_processor import SalePaymentProcessor
from database.sales_manager.sale_reader import SaleReader
from database.sales_manager.sale_writer import SaleWriter
from test.support import FakeConnection, FakeDB, ScriptedCursor


class VersementBackendManagerTests(unittest.TestCase):
    def _queries(self, cursor):
        return "\n".join(query for query, _ in cursor.executed)

    def test_create_product_versement_creates_top_level_document_and_internal_payment(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"versement_sequence": 5},
                [],
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "total_amount": 1000,
                    "paid_amount": 0,
                    "total_weight": 0,
                    "paid_weight": 0,
                },
            ],
            lastrowid=41,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        versement_id = manager.create_versement(
            client_id=9,
            versement_type="VERSEMENT_PRODUIT",
            total_amount=1000,
            initial_payment_amount=250,
            notes="first payment",
        )

        queries = self._queries(cursor)
        self.assertEqual(versement_id, 41)
        self.assertIn("ClientVersementDocumentSequence", queries)
        self.assertIn("INSERT INTO ClientVersements", queries)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertNotIn("ClientVersementReceiptSequence", queries)
        self.assertNotIn("INSERT INTO ClientPayments", queries)
        self.assertEqual(conn.commits, 1)

    def test_later_payment_goes_inside_same_versement_without_new_document_number(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "total_amount": 1000,
                    "paid_amount": 250,
                    "total_weight": 0,
                    "paid_weight": 0,
                },
            ],
            lastrowid=77,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(41, 200, notes="second payment")

        queries = self._queries(cursor)
        self.assertEqual(payment_id, 77)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertNotIn("ClientVersementDocumentSequence", queries)
        self.assertNotIn("ClientVersementReceiptSequence", queries)
        self.assertNotIn("VersementOperations", queries)
        self.assertEqual(conn.commits, 1)

    def test_add_payment_delegates_to_internal_versement_payment_when_versement_id_is_given(self):
        manager = ClientPaymentManager(FakeDB())

        with patch.object(manager, "add_versement_payment", return_value=88) as mocked:
            payment_id = manager.add_payment(
                client_id=9,
                amount=125,
                client_versement_id=41,
                source_free_versement_id=12,
                source_payment_id=6,
                notes="inside versement",
            )

        self.assertEqual(payment_id, 88)
        mocked.assert_called_once()
        kwargs = mocked.call_args.kwargs
        self.assertEqual(mocked.call_args.args[:2], (41, 125.0))
        self.assertEqual(kwargs["source_free_versement_id"], 12)
        self.assertEqual(kwargs["source_client_payment_id"], 6)

    def test_using_free_versement_consumes_free_balance_for_product_payment(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "total_amount": 800,
                    "paid_amount": 0,
                    "total_weight": 0,
                    "paid_weight": 0,
                },
                {
                    "id": 12,
                    "versement_type": "VERSEMENT_LIBRE",
                    "total_amount": 500,
                    "used_amount": 100,
                    "status": "PAID",
                },
            ],
            lastrowid=78,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(
            41,
            200,
            source_free_versement_id=12,
        )

        queries = self._queries(cursor)
        self.assertEqual(payment_id, 78)
        self.assertIn("UPDATE ClientVersements\n            SET used_amount = used_amount + %s", queries)
        self.assertEqual(cursor.executed[2][1], (200.0, 12))
        self.assertEqual(conn.commits, 1)

    def test_available_free_versements_excludes_linked_or_derived_documents(self):
        cursor = ScriptedCursor(responses=[[]])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.get_available_free_versements(8), [])

        query = cursor.executed[0][0]
        self.assertIn("v.linked_sale_id IS NULL", query)
        self.assertIn("v.source_free_versement_id IS NULL", query)
        self.assertIn("v.versement_type = 'VERSEMENT_LIBRE'", query)
        self.assertIn("available_weight", query)
        self.assertIn("v.available_amount > 0.05", query)

    def test_weight_alias_normalizes_to_free_versement(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertEqual(manager._normalize_versement_type("VERSEMENT_POIDS"), "VERSEMENT_LIBRE")
        self.assertEqual(manager._normalize_versement_type("WEIGHT"), "VERSEMENT_LIBRE")

    def test_create_sale_transaction_rejects_partial_purchase_as_facture(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        ok, message = writer.create_sale_transaction(
            client_id=9,
            items=[{
                "id": 3,
                "item_type": "WEIGHT",
                "selling_price": 1000,
                "weight": 10,
                "metal_cost_per_gram": 20,
                "labor_cost_per_gram": 5,
            }],
            discount=0,
            paid_amount=300,
        )

        self.assertFalse(ok)
        self.assertIn("VERSEMENT", message)
        self.assertEqual(cursor.executed, [])
        self.assertEqual(conn.rollbacks, 1)

    def test_full_sale_creates_facture_number_without_versement_rows(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                None,
                [],
                {"facture_sequence": 3},
                [],
                [],
                {"remaining_weight": 10, "remaining_quantity": 1},
            ],
            lastrowid=22,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        ok, sale_id = writer.create_sale_transaction(
            client_id=9,
            items=[{
                "id": 3,
                "item_type": "WEIGHT",
                "selling_price": 1000,
                "weight": 10,
                "metal_cost_per_gram": 20,
                "labor_cost_per_gram": 5,
            }],
            discount=0,
            paid_amount=1000,
        )

        queries = self._queries(cursor)
        self.assertTrue(ok)
        self.assertEqual(sale_id, 22)
        self.assertIn("ClientFactureDocumentSequence", queries)
        self.assertNotIn("ClientVersementDocumentSequence", queries)
        self.assertNotIn("INSERT INTO ClientPayments", queries)
        self.assertNotIn("INSERT INTO ClientVersements", queries)
        self.assertEqual(conn.commits, 1)

    def test_completed_versement_can_be_converted_to_facture_with_separate_number(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "linked_sale_id": None,
                    "total_amount": 1000,
                    "paid_amount": 1000,
                    "total_weight": 10,
                    "paid_weight": 10,
                },
                [{
                    "id": 6,
                    "inventory_id": 3,
                    "total_amount": 1000,
                    "total_weight": 10,
                    "metal_rate_reference": 100,
                }],
                [],
                None,
                [],
                {"facture_sequence": 4},
            ],
            lastrowid=55,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        ok, sale_id = writer.create_facture_from_versement(41)

        queries = self._queries(cursor)
        self.assertTrue(ok)
        self.assertEqual(sale_id, 55)
        self.assertIn("source_versement_id", queries)
        self.assertIn("ClientFactureDocumentSequence", queries)
        self.assertNotIn("ClientVersementDocumentSequence", queries)
        self.assertNotIn("ClientVersementReceiptSequence", queries)
        self.assertEqual(conn.commits, 1)

    def test_reader_returns_top_level_versement_with_internal_payments(self):
        cursor = ScriptedCursor(responses=[
            {
                "id": 41,
                "document_type": "VERSEMENT",
                "document_sequence": 8,
                "document_number": "",
                "versement_sequence": 8,
                "versement_number": "",
                "client_id": 9,
                "client_name": "Aya",
            },
            [{"id": 1, "versement_id": 41, "description": "Ring"}],
            [{"id": 2, "versement_id": 41, "payment_document_type": "PAIEMENT_VERSEMENT"}],
        ])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        details = reader.get_versement_details(41)

        self.assertEqual(details["document_number"], "V-000008")
        self.assertEqual(details["display_number"], "V-000008")
        self.assertEqual(details["items"][0]["description"], "Ring")
        self.assertEqual(details["payments_history"][0]["payment_document_type"], "PAIEMENT_VERSEMENT")

    def test_reader_finds_facture_link_from_sale_source_versement_id(self):
        cursor = ScriptedCursor(responses=[
            {
                "id": 41,
                "document_type": "VERSEMENT",
                "document_sequence": 8,
                "document_number": "",
                "versement_sequence": 8,
                "versement_number": "",
                "linked_sale_id": None,
                "sale_id": 55,
                "facture_number": "F-000004",
                "client_id": 9,
                "client_name": "Aya",
            },
            [],
            [],
        ])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        details = reader.get_versement_details(41)

        self.assertEqual(details["document_number"], "V-000008")
        self.assertEqual(details["sale_id"], 55)
        self.assertEqual(details["linked_sale_id"], 55)
        self.assertEqual(details["facture_number"], "F-000004")
        self.assertIn("s2.source_versement_id = v.id", cursor.executed[0][0])

    def test_cash_box_links_internal_payment_without_reserving_document_numbers(self):
        cursor = ScriptedCursor(lastrowid=91)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        transaction_id = manager.register_versement_payment(
            2,
            1,
            150,
            versement_id=41,
            versement_payment_id=77,
            client_id=9,
        )

        queries = self._queries(cursor)
        self.assertEqual(transaction_id, 91)
        self.assertEqual(cursor.executed[0][1][9], 41)
        self.assertEqual(cursor.executed[0][1][10], 77)
        self.assertNotIn("ClientVersementDocumentSequence", queries)
        self.assertNotIn("ClientVersementReceiptSequence", queries)

    def test_sale_payment_processor_exposes_internal_versement_payment_path(self):
        processor = SalePaymentProcessor(FakeDB())

        with patch("database.client_payment_manager.ClientPaymentManager.add_versement_payment", return_value=66) as mocked:
            payment_id = processor.add_versement_payment(
                41,
                250,
                paid_weight=2.5,
                cash_transaction={"payment_method": "cash"},
                source_free_versement_id=12,
            )

        self.assertEqual(payment_id, 66)
        mocked.assert_called_once()
        self.assertEqual(mocked.call_args.args[:2], (41, 250))
        self.assertEqual(mocked.call_args.kwargs["source_free_versement_id"], 12)


if __name__ == "__main__":
    unittest.main()
