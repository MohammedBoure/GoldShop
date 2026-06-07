import unittest
from decimal import Decimal
from unittest.mock import patch

from database.cash_box_manager import CashBoxManager
from database.base.views_indexes import VIEW_QUERIES
from database.client_payment_manager import ClientPaymentManager
from database.sales_manager.sale_payment_processor import SalePaymentProcessor
from database.sales_manager.sale_reader import SaleReader
from database.sales_manager.sale_writer import SaleWriter
from test.support import FakeConnection, FakeDB, ScriptedCursor


class VersementBackendManagerTests(unittest.TestCase):
    def _queries(self, cursor):
        return "\n".join(query for query, _ in cursor.executed)

    def _assert_active_versement_payment_filter(self, query):
        self.assertIn("ClientVersementPayments cvp_visible", query)
        self.assertIn("cvp_visible.versement_id = v.id", query)
        self.assertIn("GREATEST(COALESCE(cvp_visible.amount_base, 0), COALESCE(cvp_visible.amount, 0)) > 0.05", query)
        self.assertIn("COALESCE(cvp_visible.paid_weight, 0) > 0.005", query)
        self.assertIn("COALESCE(cvp_visible.source_type, '') <> 'CORRECTION'", query)
        self.assertIn("COALESCE(cvp_visible.payment_method, '') <> 'REVERSAL'", query)
        self.assertIn("ClientVersementPayments cvp_reversal", query)
        self.assertIn("cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_visible.id, '%')", query)

    def _assert_active_product_versement_item_filter(self, query):
        self.assertIn("ClientVersementItems cvi_visible", query)
        self.assertIn("cvi_visible.versement_id = v.id", query)
        self.assertIn("v.versement_type = 'VERSEMENT_PRODUIT'", query)
        self.assertIn("COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')", query)
        self.assertIn("COALESCE(cvi_visible.status, 'OPEN') <> 'CANCELLED'", query)
        self.assertIn("COALESCE(cvi_visible.total_amount, 0) > 0.05", query)
        self.assertIn("COALESCE(cvi_visible.total_weight, 0) > 0.005", query)
        self.assertIn("COALESCE(cvi_visible.remaining_weight, 0) > 0.005", query)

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

    def test_product_versement_item_reserves_inventory_without_sold_status(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"versement_sequence": 5},
            ],
            lastrowid=41,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        versement_id = manager.create_versement(
            client_id=9,
            versement_type="VERSEMENT_PRODUIT",
            total_amount=1000,
            total_weight=5,
            items=[{
                "inventory_id": 1200,
                "item_kind": "WEIGHT",
                "description": "Ring",
                "total_amount": 1000,
                "total_weight": 5,
                "paid_weight": 5,
            }],
            initial_payment_amount=0,
        )

        inventory_query, inventory_params = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE Inventory" in query
        )
        self.assertEqual(versement_id, 41)
        self.assertIn("status = 'Partially_Sold'", inventory_query)
        self.assertNotIn("THEN 'Sold'", inventory_query)
        self.assertIn("reserved_for_client_id = COALESCE(reserved_for_client_id, %s)", inventory_query)
        self.assertEqual(inventory_params, (5.0, 9, 1200))
        self.assertEqual(conn.commits, 1)

    def test_create_free_versement_creates_top_level_document_and_internal_payment(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"versement_sequence": 6},
                [],
                {
                    "id": 42,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_LIBRE",
                    "status": "OPEN",
                    "total_amount": 750,
                    "paid_amount": 0,
                    "total_weight": 0,
                    "paid_weight": 0,
                },
            ],
            lastrowid=42,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        versement_id = manager.create_free_versement(
            client_id=9,
            amount=750,
            user_id=4,
            notes="depot libre",
        )

        queries = self._queries(cursor)
        self.assertEqual(versement_id, 42)
        self.assertIn("ClientVersementDocumentSequence", queries)
        self.assertIn("INSERT INTO ClientVersements", queries)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertNotIn("INSERT INTO ClientPayments", queries)
        versement_insert_params = next(
            params for query, params in cursor.executed
            if "INSERT INTO ClientVersements" in query
        )
        self.assertEqual(versement_insert_params[3], "VERSEMENT_LIBRE")
        self.assertEqual(versement_insert_params[5], 750.0)
        payment_insert_params = next(
            params for query, params in cursor.executed
            if "INSERT INTO ClientVersementPayments" in query
        )
        self.assertEqual(payment_insert_params[2], 750.0)
        self.assertEqual(conn.commits, 1)

    def test_later_product_versement_payment_keeps_inventory_partially_sold_until_facture(self):
        cursor = ScriptedCursor(
            responses=[{
                "id": 41,
                "client_id": 9,
                "versement_type": "VERSEMENT_PRODUIT",
                "status": "OPEN",
                "total_amount": 1000,
                "paid_amount": 500,
                "total_weight": 5,
                "paid_weight": 2.5,
            }],
            lastrowid=77,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(
            41,
            500,
            paid_weight=2.5,
            inventory_id=1200,
            user_id=4,
        )

        inventory_query, inventory_params = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE Inventory" in query
        )
        self.assertEqual(payment_id, 77)
        self.assertIn("status = 'Partially_Sold'", inventory_query)
        self.assertNotIn("THEN 'Sold'", inventory_query)
        self.assertIn("reserved_for_client_id = COALESCE(reserved_for_client_id, %s)", inventory_query)
        self.assertEqual(inventory_params, (2.5, 9, 1200))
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

    def test_multi_product_later_payment_updates_only_target_versement_item(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "total_amount": 80000,
                    "paid_amount": 30000,
                    "total_weight": 8,
                    "paid_weight": 3,
                },
            ],
            lastrowid=77,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(
            41,
            20000,
            paid_weight=2.0,
            inventory_id=102,
            notes="complete product B",
        )

        self.assertEqual(payment_id, 77)
        insert_query, insert_params = next(
            (query, params)
            for query, params in cursor.executed
            if "INSERT INTO ClientVersementPayments" in query
        )
        self.assertIn("(versement_id, inventory_id, payment_date", insert_query)
        self.assertEqual(insert_params[0], 41)
        self.assertEqual(insert_params[1], 102)

        item_update_params = next(
            params for query, params in cursor.executed
            if "UPDATE ClientVersementItems" in query
            and "WHERE versement_id = %s AND inventory_id = %s" in query
        )
        self.assertEqual(item_update_params, (2.0, 2.0, 41, 102))
        self.assertNotIn(101, item_update_params)
        self.assertEqual(conn.commits, 1)

    def test_product_versement_payments_keep_each_payment_day_rate_and_weight(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "total_amount": 50000,
                    "paid_amount": 0,
                    "total_weight": 5,
                    "paid_weight": 0,
                },
                [],
                [],
                [],
                [],
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "total_amount": 50000,
                    "paid_amount": 20000,
                    "total_weight": 5,
                    "paid_weight": 2,
                },
                [],
                [],
                [],
                [],
            ],
            lastrowid=77,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        first_payment_id = manager.add_versement_payment(
            41,
            20000,
            paid_weight=2.0,
            current_gold_rate=10000,
            inventory_id=101,
            notes="payment at first rate",
        )
        second_payment_id = manager.add_versement_payment(
            41,
            12000,
            paid_weight=1.0,
            current_gold_rate=12000,
            inventory_id=101,
            notes="payment at second rate",
        )

        self.assertEqual(first_payment_id, 77)
        self.assertEqual(second_payment_id, 77)
        insert_params = [
            params
            for query, params in cursor.executed
            if "INSERT INTO ClientVersementPayments" in query
        ]
        self.assertEqual(len(insert_params), 2)
        self.assertEqual(insert_params[0][5], 2.0)
        self.assertEqual(insert_params[0][6], 10000.0)
        self.assertEqual(insert_params[1][5], 1.0)
        self.assertEqual(insert_params[1][6], 12000.0)

        versement_updates = [
            params
            for query, params in cursor.executed
            if "SET paid_amount = %s" in query
        ]
        self.assertEqual(versement_updates[0], (20000.0, 2.0, "OPEN", "OPEN", 41))
        self.assertEqual(versement_updates[1], (32000.0, 3.0, "OPEN", "OPEN", 41))
        self.assertEqual(conn.commits, 2)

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
                    "client_id": 9,
                    "versement_type": "VERSEMENT_LIBRE",
                    "total_amount": 500,
                    "used_amount": 100,
                    "available_amount": 400,
                    "status": "PAID",
                    "linked_sale_id": None,
                    "source_free_versement_id": None,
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

    def test_consume_free_versement_updates_available_balance_for_same_client(self):
        cursor = ScriptedCursor(responses=[{
            "id": 12,
            "client_id": 9,
            "versement_type": "VERSEMENT_LIBRE",
            "total_amount": 500,
            "used_amount": 100,
            "available_amount": 400,
            "status": "PAID",
            "linked_sale_id": None,
            "source_free_versement_id": None,
        }])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertTrue(manager.consume_free_versement(12, 250, client_id=9))

        self.assertIn("FOR UPDATE", cursor.executed[0][0])
        self.assertIn("UPDATE ClientVersements", cursor.executed[1][0])
        self.assertEqual(cursor.executed[1][1], (250.0, 12))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_consume_free_versement_rejects_non_active_or_non_top_level_sources(self):
        cases = [
            {
                "id": 12,
                "client_id": 8,
                "versement_type": "VERSEMENT_LIBRE",
                "total_amount": 500,
                "used_amount": 0,
                "available_amount": 500,
                "status": "PAID",
                "linked_sale_id": None,
                "source_free_versement_id": None,
            },
            {
                "id": 12,
                "client_id": 9,
                "versement_type": "VERSEMENT_LIBRE",
                "total_amount": 500,
                "used_amount": 0,
                "available_amount": 500,
                "status": "CANCELLED",
                "linked_sale_id": None,
                "source_free_versement_id": None,
            },
            {
                "id": 12,
                "client_id": 9,
                "versement_type": "VERSEMENT_LIBRE",
                "total_amount": 500,
                "used_amount": 0,
                "available_amount": 500,
                "status": "PAID",
                "linked_sale_id": 321,
                "source_free_versement_id": None,
            },
            {
                "id": 12,
                "client_id": 9,
                "versement_type": "VERSEMENT_LIBRE",
                "total_amount": 500,
                "used_amount": 0,
                "available_amount": 500,
                "status": "PAID",
                "linked_sale_id": None,
                "source_free_versement_id": 6,
            },
            {
                "id": 12,
                "client_id": 9,
                "versement_type": "VERSEMENT_PRODUIT",
                "total_amount": 500,
                "used_amount": 0,
                "available_amount": 500,
                "status": "OPEN",
                "linked_sale_id": None,
                "source_free_versement_id": None,
            },
        ]

        for source in cases:
            with self.subTest(source=source):
                cursor = ScriptedCursor(responses=[source])
                conn = FakeConnection(cursor)
                manager = ClientPaymentManager(FakeDB(conn))

                self.assertFalse(manager.consume_free_versement(12, 50, client_id=9))

                self.assertNotIn("UPDATE ClientVersements", self._queries(cursor))
                self.assertEqual(conn.commits, 0)
                self.assertEqual(conn.rollbacks, 1)

    def test_reverse_cash_versement_payment_records_negative_payment_without_cashbox_refund(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": 55,
                    "notes": "cash",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "PAID",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 800,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                },
                [],
                [],
                [],
            ],
            lastrowid=91,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(77, user_id=4, reason="Erreur caisse")

        queries = self._queries(cursor)
        self.assertEqual(reversal_id, 91)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertIn("UPDATE ClientVersements", queries)
        self.assertNotIn("DELETE FROM ClientVersementPayments", queries)
        self.assertNotIn("INSERT INTO MoneyTransactions", queries)
        reversal_params = next(
            params for query, params in cursor.executed
            if "INSERT INTO ClientVersementPayments" in query
        )
        self.assertEqual(reversal_params[2], -200.0)
        self.assertEqual(reversal_params[4], -200.0)
        self.assertIn("REVERSAL_OF_CVP:77", reversal_params[10])
        versement_update_params = next(
            params for query, params in cursor.executed
            if "SET paid_amount = %s" in query
        )
        self.assertEqual(versement_update_params, (600.0, 0.0, "OPEN", "OPEN", 41))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_delete_versement_payment_archives_and_removes_active_rows(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": 55,
                    "notes": "cash",
                    "user_id": 4,
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "PAID",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 800,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                },
                [{"id": 55, "amount": 200, "related_client_versement_payment_id": 77}],
                {"id": 41, "client_id": 9, "versement_number": "V-000041"},
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertTrue(manager.delete_versement_payment(77, user_id=4, reason="Erreur"))

        queries = self._queries(cursor)
        self.assertIn("OperationalDeletionArchive", queries)
        self.assertIn("DELETE FROM MoneyTransactions", queries)
        self.assertIn("DELETE FROM ClientVersementPayments", queries)
        self.assertNotIn("INSERT INTO ClientVersementPayments", queries)
        self.assertNotIn("INSERT INTO MoneyTransactions", queries)
        self.assertEqual(conn.commits, 1)

    def test_delete_versement_archives_document_and_removes_active_rows(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_number": "V-000041",
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "OPEN",
                    "used_amount": 0,
                    "linked_sale_id": None,
                    "user_id": 4,
                },
                [],
                [{"id": 5, "inventory_id": 12, "paid_weight": 2}],
                [{"id": 77, "amount": 200, "amount_base": 200, "paid_weight": 2}],
                [{"id": 55, "related_client_versement_id": 41}],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertTrue(manager.delete_versement(41, user_id=4, reason="Annulation"))

        queries = self._queries(cursor)
        self.assertIn("OperationalDeletionArchive", queries)
        self.assertIn("DELETE FROM MoneyTransactions", queries)
        self.assertIn("DELETE FROM ClientVersements", queries)
        self.assertIn("UPDATE Inventory", queries)
        self.assertNotIn("INSERT INTO MoneyTransactions", queries)
        self.assertNotIn("INSERT INTO ClientVersementPayments", queries)
        self.assertEqual(conn.commits, 1)

    def test_reverse_orphan_invoiced_versement_payment_without_cashbox_refund(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": 55,
                    "notes": "cash",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "INVOICED",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 800,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                },
                [],
                [],
                [],
            ],
            lastrowid=91,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(77, user_id=4, reason="Facture orpheline")

        queries = self._queries(cursor)
        self.assertEqual(reversal_id, 91)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertIn("UPDATE ClientVersements", queries)
        self.assertNotIn("INSERT INTO MoneyTransactions", queries)
        versement_update_params = next(
            params for query, params in cursor.executed
            if "SET paid_amount = %s" in query
        )
        self.assertEqual(versement_update_params, (600.0, 0.0, "OPEN", "OPEN", 41))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_reverse_invoiced_versement_payment_with_linked_sale_is_blocked(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": 55,
                    "notes": "cash",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "INVOICED",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 800,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": 321,
                },
            ],
            lastrowid=91,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(77, user_id=4)

        self.assertIsNone(reversal_id)
        self.assertNotIn("INSERT INTO ClientVersementPayments", self._queries(cursor))
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_reverse_invoiced_versement_payment_with_source_facture_is_blocked(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": 55,
                    "notes": "cash",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "INVOICED",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 800,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                    "source_facture_sale_id": 55,
                },
            ],
            lastrowid=91,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(77, user_id=4)

        self.assertIsNone(reversal_id)
        self.assertNotIn("INSERT INTO ClientVersementPayments", self._queries(cursor))
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_reverse_weight_only_versement_payment_releases_item_without_cash_refund(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 79,
                    "versement_id": 42,
                    "amount": 0,
                    "amount_base": 0,
                    "currency_id": 1,
                    "paid_weight": 3.5,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": None,
                    "notes": "poids",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "OPEN",
                    "versement_total_amount": 0,
                    "versement_paid_amount": 0,
                    "versement_used_amount": 0,
                    "versement_total_weight": 5,
                    "versement_paid_weight": 3.5,
                    "linked_sale_id": None,
                },
                [],
                [],
                [],
                [{"id": 501, "inventory_id": 1200, "total_weight": 5, "paid_weight": 3.5}],
            ],
            lastrowid=95,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(79, user_id=4, reason="Poids incorrect")

        queries = self._queries(cursor)
        self.assertEqual(reversal_id, 95)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertIn("UPDATE ClientVersementItems", queries)
        self.assertIn("UPDATE Inventory", queries)
        self.assertNotIn("INSERT INTO MoneyTransactions", queries)
        reversal_params = next(
            params for query, params in cursor.executed
            if "INSERT INTO ClientVersementPayments" in query
        )
        self.assertEqual(reversal_params[2], -0.0)
        self.assertEqual(reversal_params[5], -3.5)
        item_params = next(
            params for query, params in cursor.executed
            if "UPDATE ClientVersementItems" in query
        )
        self.assertEqual(item_params, (0.0, "OPEN", 501))
        inventory_query, inventory_params = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE Inventory" in query
        )
        self.assertIn("THEN 'Reserved'", inventory_query)
        self.assertIn("sold_at = CASE", inventory_query)
        self.assertIn("sold_price = CASE", inventory_query)
        self.assertEqual(inventory_params[-2:], (9, 1200))
        self.assertEqual(conn.commits, 1)

    def test_reverse_free_source_versement_payment_releases_source_without_cash_refund(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 78,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "VERSEMENT_LIBRE",
                    "source_free_versement_id": 12,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": None,
                    "notes": "",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "OPEN",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 300,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                },
                [],
                {"id": 12},
            ],
            lastrowid=92,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(78, user_id=4, reason="Source incorrecte")

        queries = self._queries(cursor)
        self.assertEqual(reversal_id, 92)
        self.assertIn("UPDATE ClientVersements\n                SET used_amount = GREATEST(0, used_amount - %s)", queries)
        self.assertIn("INSERT INTO ClientVersementPayments", queries)
        self.assertNotIn("INSERT INTO MoneyTransactions", queries)
        self.assertIn((200.0, 12), [params for _query, params in cursor.executed])
        versement_update_params = next(
            params for query, params in cursor.executed
            if "SET paid_amount = %s" in query
        )
        self.assertEqual(versement_update_params, (100.0, 0.0, "OPEN", "OPEN", 41))
        self.assertEqual(conn.commits, 1)

    def test_reverse_versement_payment_rejects_existing_reversal_marker(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "money_transaction_id": 55,
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "OPEN",
                    "versement_total_amount": 800,
                    "versement_paid_amount": 300,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                },
                {"id": 90},
            ],
            lastrowid=93,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(77, user_id=4)

        queries = self._queries(cursor)
        self.assertIsNone(reversal_id)
        self.assertNotIn("INSERT INTO ClientVersementPayments", queries)
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)

    def test_reverse_versement_payment_releases_only_original_payment_inventory_item(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "inventory_id": 102,
                    "amount": 20000,
                    "amount_base": 20000,
                    "currency_id": 1,
                    "paid_weight": 2.0,
                    "metal_rate_reference": 10000,
                    "source_type": "CASH",
                    "money_transaction_id": None,
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "OPEN",
                    "versement_total_amount": 80000,
                    "versement_paid_amount": 50000,
                    "versement_used_amount": 0,
                    "versement_total_weight": 8,
                    "versement_paid_weight": 5,
                    "linked_sale_id": None,
                },
                [],
                [],
                [],
                [{"id": 2, "inventory_id": 102, "total_weight": 3, "paid_weight": 3}],
            ],
            lastrowid=93,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(77, user_id=4, reason="wrong product split")

        self.assertEqual(reversal_id, 93)
        item_select_query, item_select_params = next(
            (query, params)
            for query, params in cursor.executed
            if "FROM ClientVersementItems" in query and "FOR UPDATE" in query
        )
        self.assertIn("AND inventory_id = %s", item_select_query)
        self.assertEqual(item_select_params, (41, 102))
        reversal_params = next(
            params for query, params in cursor.executed
            if "INSERT INTO ClientVersementPayments" in query
        )
        self.assertEqual(reversal_params[5], -2.0)
        self.assertEqual(reversal_params[6], 10000.0)
        item_update_params = next(
            params for query, params in cursor.executed
            if "UPDATE ClientVersementItems" in query and "WHERE id = %s" in query
        )
        self.assertEqual(item_update_params, (1.0, "OPEN", 2))
        self.assertEqual(conn.commits, 1)

    def test_reverse_free_versement_payment_reduces_available_document_amount(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 80,
                    "versement_id": 44,
                    "amount": 500,
                    "amount_base": 500,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": 57,
                    "notes": "free deposit",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_LIBRE",
                    "versement_status": "PAID",
                    "versement_total_amount": 500,
                    "versement_paid_amount": 500,
                    "versement_used_amount": 0,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                },
                [],
                [],
                [],
            ],
            lastrowid=94,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        reversal_id = manager.reverse_versement_payment(80, user_id=4, reason="Depot erronne")

        self.assertEqual(reversal_id, 94)
        total_update_params = next(
            params for query, params in cursor.executed
            if "SET total_amount = %s" in query
        )
        self.assertEqual(total_update_params[:5], (0.0, 0.0, 0.0, 0.0, "CANCELLED"))
        self.assertNotIn("INSERT INTO MoneyTransactions", self._queries(cursor))
        self.assertEqual(conn.commits, 1)

    def test_create_versement_rejects_empty_or_negative_payload_before_database(self):
        manager = ClientPaymentManager(FakeDB())

        invalid_payloads = [
            {"total_amount": 0, "total_weight": 0, "initial_payment_amount": 0},
            {"total_amount": 100, "total_weight": 0, "initial_payment_amount": -1},
        ]

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                self.assertIsNone(manager.create_versement(client_id=9, **payload))

    def test_create_empty_free_versement_marks_document_paid_without_payment_row(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"versement_sequence": 7},
            ],
            lastrowid=44,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        versement_id = manager.create_versement(
            client_id=9,
            versement_type="VERSEMENT_LIBRE",
            total_amount=400,
            initial_payment_amount=0,
            notes="wallet opening balance",
        )

        queries = self._queries(cursor)
        self.assertEqual(versement_id, 44)
        self.assertIn("SET status = 'PAID'", queries)
        self.assertNotIn("INSERT INTO ClientVersementPayments", queries)
        self.assertEqual(conn.commits, 1)

    def test_create_versement_rolls_back_when_insert_fails(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"versement_sequence": 8},
                RuntimeError("insert failed"),
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertIsNone(manager.create_versement(client_id=9, total_amount=500))

        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    def test_add_versement_payment_rolls_back_for_blocked_document_status(self):
        cursor = ScriptedCursor(responses=[{
            "id": 41,
            "client_id": 9,
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "INVOICED",
            "total_amount": 1000,
            "paid_amount": 500,
            "total_weight": 10,
            "paid_weight": 5,
        }])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(41, 100, user_id=4)

        self.assertIsNone(payment_id)
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    def test_add_versement_payment_rolls_back_when_cash_location_is_missing(self):
        cursor = ScriptedCursor(responses=[{
            "id": 41,
            "client_id": 9,
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "total_amount": 1000,
            "paid_amount": 100,
            "total_weight": 10,
            "paid_weight": 1,
        }])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(
            41,
            200,
            paid_weight=2,
            user_id=4,
            cash_transaction={"amount": 200},
        )

        self.assertIsNone(payment_id)
        self.assertEqual(conn.rollbacks, 1)
        self.assertIn("INSERT INTO ClientVersementPayments", self._queries(cursor))

    def test_add_versement_payment_rejects_non_positive_amount_before_database(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertIsNone(manager.add_versement_payment(41, 0, user_id=4))

    def test_add_versement_payment_rolls_back_when_free_source_is_unavailable(self):
        cursor = ScriptedCursor(responses=[
            {
                "id": 41,
                "client_id": 9,
                "versement_type": "VERSEMENT_PRODUIT",
                "status": "OPEN",
                "total_amount": 1000,
                "paid_amount": 100,
                "total_weight": 10,
                "paid_weight": 1,
            },
            None,
        ])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(
            41,
            200,
            source_free_versement_id=12,
            source_amount_to_use=200,
            user_id=4,
        )

        self.assertIsNone(payment_id)
        self.assertEqual(conn.rollbacks, 1)
        self.assertNotIn("INSERT INTO ClientVersementPayments", self._queries(cursor))

    def test_add_versement_payment_records_cash_transaction_when_location_is_valid(self):
        cursor = ScriptedCursor(responses=[{
            "id": 41,
            "client_id": 9,
            "versement_type": "VERSEMENT_PRODUIT",
            "status": "OPEN",
            "total_amount": 1000,
            "paid_amount": 100,
            "total_weight": 10,
            "paid_weight": 1,
        }], lastrowid=88)
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_versement_payment(
            41,
            200,
            paid_weight=2,
            user_id=4,
            cash_transaction={
                "location_id": 2,
                "currency_id": 1,
                "amount": 200,
                "transaction_type": "VERSEMENT_PAYMENT",
                "description": "Paiement test",
                "session_id": 7,
            },
        )

        queries = self._queries(cursor)
        self.assertEqual(payment_id, 88)
        self.assertIn("INSERT INTO MoneyTransactions", queries)
        self.assertIn("SET money_transaction_id = %s", queries)
        self.assertEqual(conn.commits, 1)

    def test_reverse_versement_payment_rejects_invalid_id_before_database(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertIsNone(manager.reverse_versement_payment("bad-id", user_id=4))

    def test_reverse_versement_payment_rolls_back_when_source_release_missing(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "VERSEMENT_LIBRE",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": None,
                    "notes": "wallet",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "OPEN",
                    "versement_total_amount": 1000,
                    "versement_paid_amount": 600,
                    "versement_used_amount": 0,
                    "versement_total_weight": 10,
                    "versement_paid_weight": 6,
                    "linked_sale_id": None,
                    "source_facture_sale_id": None,
                },
                [],
            ],
            lastrowid=94,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertIsNone(manager.reverse_versement_payment(77, user_id=4))

        self.assertEqual(conn.rollbacks, 1)
        self.assertNotIn("INSERT INTO ClientVersementPayments", self._queries(cursor))

    def test_reverse_free_versement_payment_rejects_release_when_balance_is_consumed(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 80,
                    "versement_id": 44,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "CASH",
                    "source_free_versement_id": None,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": None,
                    "notes": "free deposit",
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_LIBRE",
                    "versement_status": "PAID",
                    "versement_total_amount": 500,
                    "versement_paid_amount": 500,
                    "versement_used_amount": 400,
                    "versement_total_weight": 0,
                    "versement_paid_weight": 0,
                    "linked_sale_id": None,
                    "source_facture_sale_id": None,
                },
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertIsNone(manager.reverse_versement_payment(80, user_id=4))

        self.assertEqual(conn.rollbacks, 1)
        self.assertNotIn("INSERT INTO ClientVersementPayments", self._queries(cursor))

    def test_reverse_versement_payment_rolls_back_on_database_exception(self):
        cursor = ScriptedCursor(responses=[RuntimeError("db unavailable")])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertIsNone(manager.reverse_versement_payment(77, user_id=4))

        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    def test_delete_versement_payment_rejects_invalid_id_before_database(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertFalse(manager.delete_versement_payment("bad-id", user_id=4))

    def test_delete_versement_payment_rejects_blocked_source_and_consumed_free_balance(self):
        blocked_payment = {
            "id": 77,
            "versement_id": 41,
            "amount": 200,
            "amount_base": 200,
            "currency_id": 1,
            "paid_weight": 0,
            "source_type": "CASH",
            "source_free_versement_id": None,
            "source_client_payment_id": None,
            "legacy_client_payment_id": None,
            "money_transaction_id": None,
            "notes": "blocked",
            "versement_client_id": 9,
            "versement_type": "VERSEMENT_PRODUIT",
            "versement_status": "CANCELLED",
            "versement_total_amount": 1000,
            "versement_paid_amount": 200,
            "versement_used_amount": 0,
            "versement_total_weight": 0,
            "versement_paid_weight": 0,
            "linked_sale_id": None,
        }
        consumed_free_payment = {
            **blocked_payment,
            "versement_type": "VERSEMENT_LIBRE",
            "versement_status": "PAID",
            "versement_total_amount": 500,
            "versement_paid_amount": 500,
            "versement_used_amount": 400,
        }

        for payment in [blocked_payment, consumed_free_payment]:
            with self.subTest(payment=payment["versement_type"]):
                cursor = ScriptedCursor(responses=[payment])
                conn = FakeConnection(cursor)
                manager = ClientPaymentManager(FakeDB(conn))

                self.assertFalse(manager.delete_versement_payment(77, user_id=4))

                self.assertEqual(conn.rollbacks, 1)
                self.assertNotIn("DELETE FROM ClientVersementPayments", self._queries(cursor))

    def test_delete_versement_payment_rolls_back_when_source_release_is_missing(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 77,
                    "versement_id": 41,
                    "amount": 200,
                    "amount_base": 200,
                    "currency_id": 1,
                    "paid_weight": 0,
                    "source_type": "VERSEMENT_LIBRE",
                    "source_free_versement_id": 12,
                    "source_client_payment_id": None,
                    "legacy_client_payment_id": None,
                    "money_transaction_id": None,
                    "notes": "wallet",
                    "user_id": 4,
                    "versement_client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "versement_status": "OPEN",
                    "versement_total_amount": 1000,
                    "versement_paid_amount": 600,
                    "versement_used_amount": 0,
                    "versement_total_weight": 10,
                    "versement_paid_weight": 6,
                    "linked_sale_id": None,
                },
                [],
                None,
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertFalse(manager.delete_versement_payment(77, user_id=4))

        queries = self._queries(cursor)
        self.assertIn("OperationalDeletionArchive", queries)
        self.assertNotIn("DELETE FROM ClientVersementPayments", queries)
        self.assertEqual(conn.rollbacks, 1)

    def test_delete_versement_rejects_invalid_missing_linked_and_consumed_free(self):
        manager = ClientPaymentManager(FakeDB())
        self.assertFalse(manager.delete_versement("bad-id", user_id=4))

        scenarios = [
            ([None], 1),
            ([{"id": 41, "linked_sale_id": 300, "versement_type": "VERSEMENT_PRODUIT"}, None], 1),
            ([{
                "id": 41,
                "linked_sale_id": None,
                "versement_type": "VERSEMENT_LIBRE",
                "used_amount": 100,
            }, None], 1),
        ]

        for responses, expected_rollbacks in scenarios:
            with self.subTest(responses=responses):
                cursor = ScriptedCursor(responses=responses)
                conn = FakeConnection(cursor)
                manager = ClientPaymentManager(FakeDB(conn))

                self.assertFalse(manager.delete_versement(41, user_id=4))

                self.assertEqual(conn.rollbacks, expected_rollbacks)
                self.assertNotIn("DELETE FROM ClientVersements", self._queries(cursor))

    def test_reversal_helper_snapshots_and_blockers_describe_non_reversible_rows(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertIsNone(manager._versement_payment_reversal_snapshot(None))
        snapshot = manager._versement_payment_reversal_snapshot({
            "id": 77,
            "versement_id": 41,
            "amount": 100,
            "paid_weight": 2,
            "notes": "x" * 250,
        })
        self.assertEqual(snapshot["notes_preview"], "x" * 180)

        cases = [
            (None, "payment_not_found"),
            ({"versement_status": "CANCELLED", "amount": 10}, "blocked_status"),
            ({"source_type": "CORRECTION", "amount": 10}, "correction_or_reversal_row"),
            ({"payment_method": "REVERSAL", "amount": 10}, "correction_or_reversal_row"),
            ({"amount": 0, "paid_weight": 0}, "non_positive_amount_and_weight"),
            ({"amount": 10, "paid_weight": 0}, ""),
        ]

        for payment, blocker in cases:
            with self.subTest(blocker=blocker):
                self.assertEqual(manager._versement_payment_reversal_blocker(payment), blocker)
                self.assertEqual(manager._is_reversible_versement_payment(payment), not blocker)

    def test_release_versement_payment_source_handles_free_and_legacy_sources(self):
        free_cursor = ScriptedCursor(responses=[{"id": 12}])
        manager = ClientPaymentManager(FakeDB())

        self.assertTrue(manager._release_versement_payment_source(
            free_cursor,
            {"id": 77, "versement_id": 41, "source_type": "VERSEMENT_LIBRE", "source_free_versement_id": 12},
            Decimal("200"),
        ))
        self.assertIn("UPDATE ClientVersements", self._queries(free_cursor))

        missing_client_cursor = ScriptedCursor(responses=[None])
        self.assertFalse(manager._release_versement_payment_source(
            missing_client_cursor,
            {"id": 78, "versement_id": 41, "source_type": "CREDIT", "source_client_payment_id": 22},
            Decimal("50"),
        ))

        client_cursor = ScriptedCursor(responses=[{"id": 22}])
        self.assertTrue(manager._release_versement_payment_source(
            client_cursor,
            {"id": 78, "versement_id": 41, "source_type": "CREDIT", "source_client_payment_id": 22},
            Decimal("50"),
        ))
        self.assertIn("UPDATE ClientPayments", self._queries(client_cursor))

        orphan_free_cursor = ScriptedCursor()
        self.assertFalse(manager._release_versement_payment_source(
            orphan_free_cursor,
            {"id": 79, "versement_id": 41, "source_type": "VERSEMENT_LIBRE"},
            Decimal("50"),
        ))
        self.assertEqual(orphan_free_cursor.executed, [])

    def test_free_source_reservation_helper_validates_balance_and_updates_usage(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertTrue(manager._reserve_source_free_versement(ScriptedCursor(), None, 50, expected_client_id=9))
        self.assertFalse(manager._reserve_source_free_versement(ScriptedCursor(), 12, 0, expected_client_id=9))
        self.assertFalse(manager._reserve_source_free_versement(ScriptedCursor(responses=[None]), 12, 50, expected_client_id=9))
        self.assertFalse(manager._reserve_source_free_versement(
            ScriptedCursor(responses=[{"id": 12, "client_id": "bad", "versement_type": "VERSEMENT_LIBRE"}]),
            12,
            50,
            expected_client_id=9,
        ))
        blocked_cursor = ScriptedCursor(responses=[{
            "id": 12,
            "client_id": 9,
            "versement_type": "VERSEMENT_LIBRE",
            "total_amount": 100,
            "used_amount": 0,
            "available_amount": 100,
            "status": "PAID",
            "linked_sale_id": 300,
            "source_free_versement_id": None,
        }])
        self.assertFalse(manager._reserve_source_free_versement(blocked_cursor, 12, 50, expected_client_id=9))

        success_cursor = ScriptedCursor(responses=[{
            "id": 12,
            "client_id": 9,
            "versement_type": "VERSEMENT_LIBRE",
            "total_amount": 100,
            "used_amount": 20,
            "available_amount": None,
            "status": "PAID",
            "linked_sale_id": None,
            "source_free_versement_id": None,
        }])
        self.assertTrue(manager._reserve_source_free_versement(success_cursor, 12, 50, expected_client_id=9))
        self.assertIn("UPDATE ClientVersements", self._queries(success_cursor))

    def test_legacy_free_payment_reservation_helper_accepts_only_available_free_sources(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertTrue(manager._reserve_source_free_payment(ScriptedCursor(), None, 50))
        self.assertFalse(manager._reserve_source_free_payment(ScriptedCursor(), 22, 0))
        self.assertFalse(manager._reserve_source_free_payment(ScriptedCursor(responses=[None]), 22, 50))
        self.assertFalse(manager._reserve_source_free_payment(
            ScriptedCursor(responses=[{
                "amount": 100,
                "used_amount": 0,
                "payment_type": "CREDIT_CLIENT",
                "document_type": "CREDIT_CLIENT",
                "sale_id": None,
                "inventory_id": None,
            }]),
            22,
            50,
        ))
        self.assertFalse(manager._reserve_source_free_payment(
            ScriptedCursor(responses=[{
                "amount": 100,
                "used_amount": 90,
                "payment_type": "VERSEMENT_LIBRE",
                "document_type": "VERSEMENT_LIBRE",
                "sale_id": None,
                "inventory_id": None,
            }]),
            22,
            50,
        ))

        cursor = ScriptedCursor(responses=[{
            "amount": 100,
            "used_amount": 20,
            "payment_type": "VERSEMENT_LIBRE",
            "document_type": "VERSEMENT_LIBRE",
            "sale_id": None,
            "inventory_id": None,
        }])
        self.assertTrue(manager._reserve_source_free_payment(cursor, 22, 50))
        self.assertIn("UPDATE ClientPayments", self._queries(cursor))

    def test_insert_versement_item_normalizes_unknown_kind_and_skips_inventory_without_id(self):
        cursor = ScriptedCursor()
        manager = ClientPaymentManager(FakeDB())

        manager._insert_versement_item(
            cursor,
            41,
            9,
            {
                "item_kind": "ODD",
                "description": "Manual gram balance",
                "total_amount": 1000,
                "total_weight": 5,
                "paid_weight": 10,
                "metal_rate": 200,
            },
        )

        queries = self._queries(cursor)
        insert_params = next(params for query, params in cursor.executed if "INSERT INTO ClientVersementItems" in query)
        self.assertEqual(insert_params[2], "PRODUCT")
        self.assertEqual(insert_params[6], 5.0)
        self.assertEqual(insert_params[10], "DELIVERED")
        self.assertNotIn("UPDATE Inventory", queries)

    def test_insert_versement_payment_raises_when_target_document_is_missing(self):
        cursor = ScriptedCursor(responses=[None])
        manager = ClientPaymentManager(FakeDB())

        with self.assertRaises(ValueError):
            manager._insert_versement_payment(cursor, 404, 100)

    def test_available_free_versements_excludes_linked_or_derived_documents(self):
        cursor = ScriptedCursor(responses=[[]])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.get_available_free_versements(8), [])

        query = cursor.executed[0][0]
        self.assertIn("v.linked_sale_id IS NULL", query)
        self.assertIn("v.source_free_versement_id IS NULL", query)
        self.assertIn("v.versement_type = 'VERSEMENT_LIBRE'", query)
        self.assertIn("available_weight", query)
        self.assertIn("COALESCE(v.total_amount, 0) - COALESCE(v.used_amount, 0)", query)
        self.assertIn("> 0.05", query)
        self._assert_active_versement_payment_filter(query)

    def test_available_free_versements_formats_official_document_number(self):
        cursor = ScriptedCursor(responses=[[{
            "id": 44,
            "document_type": "VERSEMENT",
            "document_sequence": 17,
            "document_number": "",
            "total_amount": 500,
            "used_amount": 100,
            "remaining_amount": 400,
        }]])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        rows = manager.get_available_free_versements(8)

        self.assertEqual(rows[0]["display_number"], "V-000017")
        self.assertEqual(rows[0]["document_number"], "V-000017")

    def test_open_product_versement_for_inventory_returns_active_item_without_prior_payment(self):
        cursor = ScriptedCursor(responses=[{
            "client_versement_id": 41,
            "versement_sequence": 8,
            "versement_number": "",
            "versement_type": "VERSEMENT_PRODUIT",
            "client_id": 8,
            "versement_status": "OPEN",
            "total_amount": 1000,
            "paid_amount": 0,
            "remaining_amount": 1000,
            "total_weight": 10,
            "paid_weight": 0,
            "remaining_weight": 10,
            "versement_item_id": 3,
            "inventory_id": 12,
            "item_total_amount": 1000,
            "item_paid_weight": 0,
            "item_total_weight": 10,
            "item_remaining_weight": 10,
        }])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        row = manager.get_open_product_versement_for_inventory(12, client_id=8)

        query, params = cursor.executed[0]
        self.assertIsNotNone(row)
        self.assertEqual(row["client_versement_id"], 41)
        self.assertEqual(row["document_number"], "V-000008")
        self.assertIn("COALESCE(i.status, 'OPEN') <> 'CANCELLED'", query)
        self.assertIn("COALESCE(i.remaining_weight, 0) > 0.005", query)
        self.assertIn("cvp_item.inventory_id = i.inventory_id", query)
        self.assertIn("AS item_paid_amount", query)
        self.assertIn("AS item_remaining_amount", query)
        self.assertNotIn("ClientVersementPayments cvp_visible", query)
        self.assertEqual(params, (12, 8))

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
                [],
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
        inventory_query, inventory_params = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE Inventory" in query
        )
        self.assertIn("THEN 'Sold'", inventory_query)
        self.assertIn("reserved_for_client_id = NULL", inventory_query)
        self.assertEqual(inventory_params, (1000.0, 3))
        self.assertEqual(conn.commits, 1)

    def test_completed_versement_reuses_existing_source_facture(self):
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
                {"id": 55},
            ],
            lastrowid=99,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        ok, sale_id = writer.create_facture_from_versement(41)

        queries = self._queries(cursor)
        self.assertTrue(ok)
        self.assertEqual(sale_id, 55)
        self.assertIn("WHERE source_versement_id = %s", queries)
        self.assertIn("UPDATE ClientVersements", queries)
        self.assertNotIn("INSERT INTO Sales", queries)
        self.assertNotIn("ClientFactureDocumentSequence", queries)
        self.assertEqual(conn.commits, 1)

    def test_completed_versement_reuses_linked_facture_and_backfills_source_link(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "linked_sale_id": 55,
                    "total_amount": 1000,
                    "paid_amount": 1000,
                    "total_weight": 10,
                    "paid_weight": 10,
                },
                {"id": 55, "source_versement_id": None},
            ],
            lastrowid=99,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        ok, sale_id = writer.create_facture_from_versement(41)

        queries = self._queries(cursor)
        self.assertTrue(ok)
        self.assertEqual(sale_id, 55)
        self.assertIn("UPDATE Sales", queries)
        self.assertIn("SET source_versement_id = %s", queries)
        self.assertIn("UPDATE ClientVersements", queries)
        self.assertNotIn("INSERT INTO Sales", queries)
        self.assertNotIn("ClientFactureDocumentSequence", queries)
        self.assertEqual(conn.commits, 1)

    def test_completed_versement_with_stale_link_creates_active_facture(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 41,
                    "client_id": 9,
                    "versement_type": "VERSEMENT_PRODUIT",
                    "status": "INVOICED",
                    "linked_sale_id": 321,
                    "total_amount": 1000,
                    "paid_amount": 1000,
                    "total_weight": 10,
                    "paid_weight": 10,
                },
                None,
                [],
                [],
                [],
                [],
                None,
                [],
                {"facture_sequence": 5},
            ],
            lastrowid=56,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        ok, sale_id = writer.create_facture_from_versement(41)

        queries = self._queries(cursor)
        self.assertTrue(ok)
        self.assertEqual(sale_id, 56)
        self.assertIn("SET linked_sale_id = NULL", queries)
        self.assertIn("INSERT INTO Sales", queries)
        self.assertIn("source_versement_id", queries)
        self.assertIn("ClientFactureDocumentSequence", queries)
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
        self._assert_active_versement_payment_filter(cursor.executed[0][0])
        self._assert_active_product_versement_item_filter(cursor.executed[0][0])
        item_query = cursor.executed[1][0]
        self.assertIn("cvp_item.inventory_id = cvi.inventory_id", item_query)
        self.assertIn("AS item_paid_amount", item_query)
        self.assertIn("AS item_remaining_amount", item_query)
        self.assertIn("cat.name AS category_name", item_query)
        self.assertIn("mt.invoice_display_name AS metal_invoice_name", item_query)
        self.assertIn("mt.purity_value AS inventory_metal_purity", item_query)
        self.assertNotIn("mt.purity_value AS metal_purity", item_query)
        self.assertIn("sp.name AS supplier_name", item_query)
        self.assertIn("loc.name AS location_name", item_query)
        self.assertIn("inv.barcode AS barcode", item_query)

    def test_reader_returns_product_versement_with_active_items_without_payments(self):
        cursor = ScriptedCursor(responses=[
            {
                "id": 41,
                "document_type": "VERSEMENT",
                "document_sequence": 8,
                "document_number": "",
                "versement_sequence": 8,
                "versement_number": "",
                "versement_type": "VERSEMENT_PRODUIT",
                "status": "OPEN",
                "client_id": 9,
                "client_name": "Aya",
            },
            [{"id": 1, "versement_id": 41, "description": "Ring", "total_weight": 5}],
            [],
        ])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        details = reader.get_versement_details(41)

        query = cursor.executed[0][0]
        self.assertEqual(details["document_number"], "V-000008")
        self.assertEqual(details["items"][0]["description"], "Ring")
        self.assertEqual(details["payments_history"], [])
        self._assert_active_versement_payment_filter(query)
        self._assert_active_product_versement_item_filter(query)

    def test_reader_hides_empty_or_fully_reversed_top_level_versements_from_lists(self):
        cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        self.assertEqual(reader.get_client_versements(9), [])

        query = cursor.executed[0][0]
        self._assert_active_versement_payment_filter(query)
        self._assert_active_product_versement_item_filter(query)

    def test_reader_lists_product_versement_with_active_items_without_payments(self):
        cursor = ScriptedCursor(responses=[[
            {
                "id": 41,
                "document_type": "VERSEMENT",
                "document_sequence": 8,
                "document_number": "",
                "versement_sequence": 8,
                "versement_number": "",
                "versement_type": "VERSEMENT_PRODUIT",
                "status": "OPEN",
                "client_id": 9,
                "client_name": "Aya",
            },
        ]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_client_versements(9, versement_type="VERSEMENT_PRODUIT")

        query = cursor.executed[0][0]
        self.assertEqual(rows[0]["document_number"], "V-000008")
        self.assertEqual(rows[0]["versement_type"], "VERSEMENT_PRODUIT")
        self._assert_active_versement_payment_filter(query)
        self._assert_active_product_versement_item_filter(query)

    def test_client_documents_view_hides_empty_or_fully_reversed_top_level_versements(self):
        client_documents_view = next(
            query for query in VIEW_QUERIES
            if "ClientDocumentsView" in query
        )

        self.assertIn("FROM ClientVersements v", client_documents_view)
        self.assertIn("THEN 'CREDIT_CLIENT'", client_documents_view)
        self.assertIn("COALESCE(s.source_type, 'NORMAL') IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')", client_documents_view)
        self.assertIn("UPPER(COALESCE(s.payment_status, '')) NOT IN ('CANCELLED', 'CANCELED', 'ABANDONED')", client_documents_view)
        self.assertNotIn("'PAIEMENT_VERSEMENT' AS document_type", client_documents_view)
        self._assert_active_versement_payment_filter(client_documents_view)
        self._assert_active_product_versement_item_filter(client_documents_view)

    def test_reader_client_documents_lists_facture_created_from_versement(self):
        cursor = ScriptedCursor(responses=[[
            {
                "document_type": "FACTURE",
                "document_sequence": 6,
                "document_number": "",
                "source_id": 55,
                "source_versement_id": 41,
                "client_id": 9,
                "client_name": "Aya",
            },
        ]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_client_documents(9, document_type="FACTURE")

        query, params = cursor.executed[0]
        self.assertEqual(params, (9, "FACTURE"))
        self.assertIn("FROM ClientDocumentsView", query)
        self.assertEqual(rows[0]["document_number"], "F-000006")
        self.assertEqual(rows[0]["display_number"], "F-000006")
        self.assertEqual(rows[0]["source_versement_id"], 41)

    def test_reader_client_documents_filters_product_versements_only(self):
        cursor = ScriptedCursor(responses=[[
            {
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_PRODUIT",
                "document_sequence": 12,
                "document_number": "",
                "source_id": 41,
                "client_id": 9,
                "client_name": "Aya",
            },
        ]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_client_documents(9, document_type="VERSEMENT_PRODUIT")

        query, params = cursor.executed[0]
        self.assertEqual(params, (9, "VERSEMENT", "VERSEMENT_PRODUIT"))
        self.assertIn("document_type = %s", query)
        self.assertIn("versement_type = %s", query)
        self.assertEqual(rows[0]["document_number"], "V-000012")
        self.assertEqual(rows[0]["versement_type"], "VERSEMENT_PRODUIT")

    def test_reader_client_documents_filters_free_versements_only(self):
        cursor = ScriptedCursor(responses=[[
            {
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_LIBRE",
                "document_sequence": 13,
                "document_number": "",
                "source_id": 42,
                "client_id": 9,
                "client_name": "Aya",
            },
        ]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_client_documents(9, document_type="VERSEMENT_LIBRE")

        query, params = cursor.executed[0]
        self.assertEqual(params, (9, "VERSEMENT", "VERSEMENT_LIBRE"))
        self.assertIn("document_type = %s", query)
        self.assertIn("versement_type = %s", query)
        self.assertEqual(rows[0]["document_number"], "V-000013")
        self.assertEqual(rows[0]["versement_type"], "VERSEMENT_LIBRE")

    def test_reader_client_documents_keeps_credit_client_separate_from_factures(self):
        cursor = ScriptedCursor(responses=[[
            {
                "document_type": "CREDIT_CLIENT",
                "versement_type": "CREDIT_CLIENT",
                "document_sequence": None,
                "document_number": "",
                "source_id": 72,
                "client_id": 9,
                "client_name": "Aya",
            },
        ]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_client_documents(9, document_type="CREDIT_CLIENT")

        query, params = cursor.executed[0]
        self.assertEqual(params, (9, "CREDIT_CLIENT"))
        self.assertIn("document_type = %s", query)
        self.assertEqual(rows[0]["document_number"], "CC-000072")
        self.assertEqual(rows[0]["display_number"], "CC-000072")

    def test_reader_client_documents_search_uses_official_numbers_not_technical_ids(self):
        cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_client_documents(search_text="F-000006")

        query, params = cursor.executed[0]
        self.assertEqual(rows, [])
        self.assertEqual(params, ("%F-000006%", "%F-000006%"))
        self.assertIn("document_number LIKE %s", query)
        self.assertIn("client_name LIKE %s", query)
        self.assertNotIn("CAST(source_id AS CHAR)", query)
        self.assertIn("ORDER BY document_date DESC, document_type ASC, source_id DESC", query)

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
            [{"id": 2, "versement_id": 41, "payment_document_type": "PAIEMENT_VERSEMENT"}],
        ])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        details = reader.get_versement_details(41)

        self.assertEqual(details["document_number"], "V-000008")
        self.assertEqual(details["sale_id"], 55)
        self.assertIsNone(details["linked_sale_id"])
        self.assertEqual(details["source_facture_sale_id"], 55)
        self.assertEqual(details["facture_number"], "F-000004")
        self.assertIn("s2.source_versement_id = v.id", cursor.executed[0][0])

    def test_reader_prefers_source_facture_number_over_linked_technical_id_fallback(self):
        cursor = ScriptedCursor(responses=[[], []])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated()

        query = cursor.executed[-1][0]
        source_facture_index = query.index("WHEN NULLIF(s_source.facture_number, '') LIKE 'F-%'")
        linked_id_fallback_index = query.index("CASE WHEN s_linked.id IS NOT NULL THEN LPAD(s_linked.id, 5, '0') END")
        self.assertLess(source_facture_index, linked_id_fallback_index)

    def test_reader_excel_register_keeps_top_level_versement_type_business_value(self):
        cursor = ScriptedCursor(responses=[[], []])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated(payment_type="VERSEMENT_PRODUIT")

        query = cursor.executed[-1][0]
        self.assertIn("v.versement_type AS versement_type", query)
        self.assertIn("ELSE 'VERSEMENT_PRODUIT'", query)
        self.assertNotIn("ELSE 'FACTURE'\n                            END AS versement_type", query)
        self.assertIn("AND document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_PRODUIT'", query)
        self.assertIn("ORDER BY Dates DESC, record_type ASC, client_id DESC, NO DESC", query)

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
