import json
import unittest
from unittest.mock import Mock, patch

from database.system_logger import active_user_id
from database.sales_manager import SalesManager
from database.sales_manager.sale_payment_processor import SalePaymentProcessor
from database.sales_manager.sale_reader import SaleReader
from database.sales_manager.sale_writer import SaleWriter
from test.support import FakeConnection, FakeDB, ScriptedCursor


def params_for(cursor, fragment):
    for query, params in cursor.executed:
        if fragment in query:
            return params
    raise AssertionError(f"Query fragment not executed: {fragment}")


class SalePaymentProcessorTests(unittest.TestCase):
    def test_static_helpers_handle_distribution_and_legacy_fallbacks(self):
        cursor = ScriptedCursor(responses=[[{
            "id": 1,
            "inventory_id": 10,
            "sold_weight": 4,
        }, {
            "id": 2,
            "inventory_id": 11,
            "sold_weight": 6,
        }]])

        SalePaymentProcessor._sync_sale_item_paid_weights(cursor, 9, 5)

        self.assertEqual(cursor.executed[1][1], (2.0, False, False, 1))
        self.assertEqual(cursor.executed[2][1], (2.0, 2.0, 2.0, 10))
        self.assertEqual(cursor.executed[3][1], (3.0, False, False, 2))
        self.assertEqual(cursor.executed[4][1], (3.0, 3.0, 3.0, 11))

        sale = {"final_amount": 120, "total_weight": 3}
        self.assertEqual(SalePaymentProcessor._sale_price_per_gram(sale), 40.0)
        self.assertEqual(SalePaymentProcessor._sale_price_per_gram({"final_amount": 0}), 0.0)
        self.assertEqual(SalePaymentProcessor._legacy_payment_rate(sale, 45), 45.0)
        self.assertEqual(SalePaymentProcessor._legacy_payment_rate(sale, 0), 40.0)
        self.assertEqual(SalePaymentProcessor._legacy_remaining_amount(50, 2, 45), 140.0)
        self.assertEqual(SalePaymentProcessor._positive_payment_id("12"), 12)
        self.assertEqual(SalePaymentProcessor._positive_payment_id("bad"), 0)
        self.assertEqual(SalePaymentProcessor._row_value({"amount": 7}, "amount", 0), 7)
        self.assertEqual(SalePaymentProcessor._row_value(("x", "y"), "amount", 1), "y")
        self.assertEqual(SalePaymentProcessor._row_value(("x",), "amount", 3, "fallback"), "fallback")

    def test_reserve_source_free_payment_accepts_only_available_free_sources(self):
        cursor = ScriptedCursor(responses=[
            (100, 20, "VERSEMENT_LIBRE", "VERSEMENT_LIBRE", None, None),
        ])

        self.assertTrue(SalePaymentProcessor._reserve_source_free_payment(cursor, 12, 30))
        self.assertEqual(cursor.executed[1][1], (30.0, 12))
        self.assertTrue(SalePaymentProcessor._reserve_source_free_payment(ScriptedCursor(), 0, 30))
        self.assertFalse(SalePaymentProcessor._reserve_source_free_payment(ScriptedCursor(), 12, 0))

        insufficient = ScriptedCursor(responses=[{
            "amount": 100,
            "used_amount": 99,
            "payment_type": "VERSEMENT_LIBRE",
            "document_type": "VERSEMENT_LIBRE",
            "sale_id": None,
            "inventory_id": None,
        }])
        self.assertFalse(SalePaymentProcessor._reserve_source_free_payment(insufficient, 12, 5))
        self.assertEqual(len(insufficient.executed), 1)

        non_free = ScriptedCursor(responses=[{
            "amount": 100,
            "used_amount": 0,
            "payment_type": "PAIEMENT_FACTURE",
            "document_type": "FACTURE",
            "sale_id": 9,
            "inventory_id": None,
        }])
        self.assertFalse(SalePaymentProcessor._reserve_source_free_payment(non_free, 12, 5))
        self.assertEqual(len(non_free.executed), 1)

    def test_rejects_nonpositive_payment_without_opening_transaction(self):
        manager = SalePaymentProcessor(FakeDB())
        self.assertFalse(manager.add_payment(1, 0))
        self.assertFalse(manager.add_payment(1, -10))

    def test_missing_sale_rolls_back_payment_transaction(self):
        cursor = ScriptedCursor(responses=[None])
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))
        self.assertFalse(manager.add_payment(77, 10))
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(12, "VP-000012"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=40)
    def test_partial_payment_delivers_proportional_weight(self, ensure_operation, ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 1,
                    "client_id": 8,
                    "final_amount": 100,
                    "paid_amount": 0,
                    "remaining_weight": 10,
                    "paid_weight": 0,
                },
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))
        self.assertTrue(manager.add_payment(1, 40, 2000, "part"))
        self.assertEqual(params_for(cursor, "UPDATE Sales"), (100, 40.0, "Partial", 4.0, 6.0, 1))
        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[2], 40)
        self.assertEqual(inserted[5], "ACOMPTE_PRODUIT")
        self.assertEqual(inserted[6], "VERSEMENT_PRODUIT")
        self.assertEqual(inserted[11], 4.0)
        ensure_receipt.assert_called_once_with(cursor, "VERSEMENT_PRODUIT")
        ensure_operation.assert_called_once()
        self.assertEqual(conn.commits, 1)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(13, "VP-000013"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=41)
    def test_final_payment_clamps_sale_total_and_delivers_all_weight(self, _ensure_operation, ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 2,
                    "client_id": 8,
                    "final_amount": 100,
                    "paid_amount": 80,
                    "remaining_weight": 2,
                    "paid_weight": 8,
                },
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.add_payment(2, 30))
        self.assertEqual(params_for(cursor, "UPDATE Sales"), (100, 100.0, "Paid", 10.0, 0.0, 2))
        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[3], 20.0)
        self.assertEqual(inserted[4], 20.0)
        self.assertEqual(inserted[5], "PAIEMENT_FACTURE")
        self.assertEqual(inserted[6], "VERSEMENT_PRODUIT")
        self.assertEqual(inserted[11], 2.0)
        ensure_receipt.assert_called_once_with(cursor, "VERSEMENT_PRODUIT")

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(14, "VP-000014"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=44)
    def test_add_payment_can_write_linked_cash_transaction(self, _ensure_operation, _ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 3,
                    "client_id": 8,
                    "final_amount": 100,
                    "paid_amount": 0,
                    "remaining_weight": 10,
                    "paid_weight": 0,
                },
                [],
                [],
                [],
            ],
            lastrowid=99,
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(
            manager.add_payment(
                3,
                40,
                2000,
                "part",
                cash_transaction={
                    "location_id": 4,
                    "currency_id": 1,
                    "transaction_type": "DEBT_PAYMENT",
                    "description": "Versement facture #00003",
                    "session_id": 12,
                },
                user_id=7,
            )
        )

        money_params = params_for(cursor, "INSERT INTO MoneyTransactions")
        money_query = next(query for query, _params in cursor.executed if "INSERT INTO MoneyTransactions" in query)
        self.assertIn("INSERT INTO MoneyTransactions", money_query)
        self.assertEqual(money_params, (4, 1, 40.0, "DEBT_PAYMENT", "VERSEMENT_PRODUIT", "Versement facture #00003", 12, 3, 99, 8, 7))

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(None, ""))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=None)
    def test_legacy_credit_payment_uses_current_gold_rate_for_remaining_weight(self, _ensure_operation, ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 9,
                    "client_id": 8,
                    "final_amount": 1200,
                    "paid_amount": 200,
                    "total_weight": 1.5,
                    "remaining_weight": 1.25,
                    "paid_weight": 0.25,
                    "source_type": "LEGACY_CLIENT_CREDIT",
                },
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.add_payment(9, 400, 1000, "credit"))

        self.assertEqual(params_for(cursor, "UPDATE Sales"), (1450.0, 600.0, "Partial", 0.65, 0.85, 9))
        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[6], "CREDIT_CLIENT")
        self.assertEqual(inserted[10], 1000.0)
        self.assertEqual(inserted[11], 0.4)
        ensure_receipt.assert_called_once_with(cursor, "CREDIT_CLIENT")

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(None, ""))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=None)
    def test_legacy_credit_payment_clamps_overpayment_to_remaining_weight(self, _ensure_operation, _ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 9,
                    "client_id": 8,
                    "final_amount": 1200,
                    "paid_amount": 200,
                    "total_weight": 1.5,
                    "remaining_weight": 1.25,
                    "paid_weight": 0.25,
                    "source_type": "LEGACY_CLIENT_CREDIT",
                },
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.add_payment(9, 2000, 1000, "credit"))

        self.assertEqual(params_for(cursor, "UPDATE Sales"), (1450.0, 1450.0, "Paid", 1.5, 0.0, 9))
        inserted = params_for(cursor, "INSERT INTO ClientPayments")
        self.assertEqual(inserted[3], 1250.0)
        self.assertEqual(inserted[4], 1250.0)
        self.assertEqual(inserted[6], "CREDIT_CLIENT")
        self.assertEqual(inserted[10], 1000.0)
        self.assertEqual(inserted[11], 1.25)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(15, "VP-000015"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=45)
    def test_sale_payment_syncs_product_paid_and_remaining_weight(self, _ensure_operation, _ensure_receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 5,
                    "client_id": 8,
                    "final_amount": 100,
                    "paid_amount": 0,
                    "total_weight": 10,
                    "remaining_weight": 10,
                    "paid_weight": 0,
                    "source_type": "NORMAL",
                },
                [],
                [{"id": 4, "inventory_id": 11, "sold_weight": 10}],
                [],
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.add_payment(5, 40, 1000, "part"))

        self.assertEqual(params_for(cursor, "UPDATE Sales"), (100, 40.0, "Partial", 4.0, 6.0, 5))
        self.assertEqual(params_for(cursor, "UPDATE SaleItems"), (4.0, False, False, 4))
        self.assertEqual(params_for(cursor, "UPDATE Inventory"), (6.0, 6.0, 6.0, 11))

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt")
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation")
    def test_add_payment_rejects_already_paid_sale_without_versement(self, ensure_operation, ensure_receipt):
        cursor = ScriptedCursor(
            responses=[{
                "id": 6,
                "client_id": 8,
                "final_amount": 100,
                "paid_amount": 100,
                "total_weight": 10,
                "remaining_weight": 0,
                "paid_weight": 10,
                "payment_status": "Paid",
                "source_type": "NORMAL",
            }]
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))

        self.assertFalse(manager.add_payment(6, 20, 1000, "closed"))

        self.assertEqual(conn.rollbacks, 1)
        self.assertFalse(any("INSERT INTO ClientPayments" in query for query, _params in cursor.executed))
        ensure_operation.assert_not_called()
        ensure_receipt.assert_not_called()

    def test_legacy_credit_payment_rejects_closed_credit_weight(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 9,
                    "client_id": 8,
                    "final_amount": 1200,
                    "paid_amount": 1200,
                    "total_weight": 1.5,
                    "remaining_weight": 0,
                    "paid_weight": 1.5,
                    "source_type": "LEGACY_CLIENT_CREDIT",
                },
            ]
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))

        self.assertFalse(manager.add_payment(9, 200, 1000, "closed credit"))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(len(cursor.executed), 1)

    def test_recalculation_marks_fully_paid_sale_as_paid(self):
        cursor = ScriptedCursor(
            responses=[
                {"total_amount": 100, "final_amount": 100, "total_weight": 10},
                {"total_paid": 100, "total_paid_weight": 10},
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))
        self.assertTrue(manager.recalculate_sale_status(2))
        self.assertEqual(params_for(cursor, "SET paid_amount = %s"), (100.0, 10.0, 0.0, "Paid", 2))
        self.assertEqual(conn.commits, 1)

    def test_recalculation_adjusts_invoice_when_full_weight_costs_more(self):
        cursor = ScriptedCursor(
            responses=[
                {"total_amount": 150, "final_amount": 100, "total_weight": 10},
                {"total_paid": 120, "total_paid_weight": 10},
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.recalculate_sale_status(3))
        self.assertEqual(params_for(cursor, "SET final_amount = %s"), (120.0, 150.0, 120.0, 3))
        self.assertEqual(params_for(cursor, "SET paid_amount = %s"), (120.0, 10.0, 0.0, "Paid", 3))

    def test_recalculation_returns_false_for_missing_sale(self):
        manager = SalePaymentProcessor(FakeDB(FakeConnection(ScriptedCursor(responses=[None]))))
        self.assertFalse(manager.recalculate_sale_status(999))

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(30, "VP-000030"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=70)
    def test_installment_payment_updates_multiple_items_wallet_and_cash_trace(self, _operation, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "total_amount": 100,
                    "final_amount": 100,
                    "total_weight": 10,
                    "paid_amount": 0,
                    "paid_weight": 0,
                    "remaining_weight": 10,
                    "payment_status": "Unpaid",
                    "source_type": "NORMAL",
                },
                [],
                [
                    {
                        "sale_item_id": 5,
                        "inventory_id": 11,
                        "sold_price": 50,
                        "sold_weight": 5,
                        "item_paid_weight": 0,
                        "is_delivered": False,
                    },
                    {
                        "sale_item_id": 6,
                        "inventory_id": 12,
                        "sold_price": 50,
                        "sold_weight": 5,
                        "item_paid_weight": 0,
                        "is_delivered": False,
                    },
                ],
                [],
                [],
                [],
                [],
                {"final_amount": 100, "paid_amount": 60, "remaining_weight": 4},
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_installment_payment(
            8,
            100,
            [{"sale_id": 5, "amount_allocated": 60, "inventory_ids": "11,12"}],
            session_id=3,
            user_id=7,
            current_gold_rate=10,
        ))

        self.assertEqual(cursor.executed[1][1], (60.0, 6.0, 6.0, 5))
        self.assertEqual(cursor.executed[3][1], (5.0, True, True, 5))
        self.assertEqual(cursor.executed[4][1], (5.0, "Sold", 11))
        self.assertEqual(cursor.executed[5][1], (1.0, False, False, 6))
        self.assertEqual(cursor.executed[6][1], (1.0, "Partially_Sold", 12))
        self.assertEqual(cursor.executed[8][1], ("Partial", 5))
        payment_params = cursor.executed[9][1]
        self.assertEqual(payment_params[0:4], (8, 5, 70, "11"))
        self.assertEqual(payment_params[6:8], ("ACOMPTE_PRODUIT", "VERSEMENT_PRODUIT"))
        self.assertEqual(payment_params[-2:], (10.0, 6.0))
        self.assertIn("ClientWalletTransactions", cursor.executed[10][0])
        self.assertEqual(cursor.executed[10][1], (8, 40.0, 7))
        self.assertIn("MoneyTransactions", cursor.executed[11][0])
        self.assertEqual(cursor.executed[11][1], (3, 100.0, "VERSEMENT_PRODUIT", "Versement client ID: 8", 3, 7))
        manager.recalculate_sale_status.assert_called_once_with(5)
        self.assertEqual(conn.commits, 1)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(31, "VP-000031"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=71)
    def test_reserved_payment_reserves_free_source_and_marks_item_partially_sold(self, _operation, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "amount": 200,
                    "used_amount": 20,
                    "payment_type": "VERSEMENT_LIBRE",
                    "document_type": "VERSEMENT_LIBRE",
                    "sale_id": None,
                    "inventory_id": None,
                },
                [],
                [],
                [],
                {"sold_weight": 5, "item_paid_weight": 1},
                [],
                [],
                [],
            ],
            lastrowid=88,
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_reserved_item_payment(
            8,
            12,
            44,
            60,
            5,
            2,
            30,
            7,
            "Bracelet",
            source_payment_id=21,
            metal_purity_at_payment=750,
            source_amount_to_use=40,
        ))

        self.assertEqual(cursor.executed[1][1], (40.0, 21))
        self.assertEqual(cursor.executed[3][1], (5, 5, 44))
        self.assertEqual(cursor.executed[5][1], (3.0, False, False, 44, 12))
        self.assertEqual(cursor.executed[6][1], (2, 12))
        self.assertEqual(cursor.executed[7][1], (30.0, 2, 750, 88))
        manager.recalculate_sale_status.assert_called_once_with(44)
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(32, "VP-000032"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=72)
    def test_reserved_payment_clamps_weight_and_marks_item_sold(self, _operation, _receipt):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"sold_weight": 5, "item_paid_weight": 4},
                [],
                [],
                [],
            ],
            lastrowid=89,
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_reserved_item_payment(
            8, 12, 44, 90, 0, 3, 45, 7, "Bracelet"
        ))

        self.assertEqual(cursor.executed[2][1], (5.0, True, True, 44, 12))
        self.assertIn("status = 'Sold'", cursor.executed[3][0])
        self.assertEqual(cursor.executed[4][1], (90.0, 1.0, 0.0, 89))
        manager.recalculate_sale_status.assert_called_once_with(44)

    def test_reserved_payment_rejects_unavailable_source_before_creating_payment(self):
        cursor = ScriptedCursor(responses=[{
            "amount": 100,
            "used_amount": 99,
            "payment_type": "VERSEMENT_LIBRE",
            "document_type": "VERSEMENT_LIBRE",
            "sale_id": None,
            "inventory_id": None,
        }])
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))

        self.assertFalse(manager.process_reserved_item_payment(
            8, 12, 44, 60, 0, 2, 30, 7, "Bracelet", source_payment_id=21
        ))

        self.assertEqual(conn.rollbacks, 1)
        self.assertFalse(any("INSERT INTO ClientPayments" in query for query, _params in cursor.executed))


class SaleReaderTests(unittest.TestCase):
    def test_get_all_sales_applies_requested_date_range(self):
        cursor = ScriptedCursor(responses=[[{"id": 3}]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))
        self.assertEqual(reader.get_all_sales("2026-05-01", "2026-05-31"), [{"id": 3}])
        self.assertEqual(cursor.executed[0][1], ("2026-05-01", "2026-05-31"))

    def test_sale_details_contains_items_and_generated_operation_number(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 5, "client_name": "Aya"},
                [{"inventory_id": 12, "item_name": "Ring"}],
                [{"id": 9, "versement_operation_id": 27, "operation_number": ""}],
            ]
        )
        reader = SaleReader(FakeDB(FakeConnection(cursor)))
        sale = reader.get_sale_details(5)
        self.assertEqual(sale["items"][0]["inventory_id"], 12)
        self.assertEqual(sale["payments_history"][0]["operation_number"], "VRS-000027")

    def test_sale_details_for_facture_from_versement_includes_source_payments(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 332, "client_name": "Aya", "source_versement_id": 5},
                [{"inventory_id": 12, "item_name": "Chain"}],
                [],
                [{
                    "id": 16,
                    "versement_id": 5,
                    "operation_number": "V-000006",
                    "payment_document_type": "PAIEMENT_VERSEMENT",
                    "payment_date": "2026-06-07 11:59:37",
                    "amount": 25000,
                    "amount_base": 25000,
                    "paid_weight": 0.598,
                    "metal_rate_reference": 41806.02,
                    "note": "Creer un versement #5",
                }],
            ]
        )
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        sale = reader.get_sale_details(332)

        queries = "\n".join(q for q, _ in cursor.executed)
        self.assertIn("FROM ClientVersementPayments cvp", queries)
        self.assertEqual(cursor.executed[-1][1], (5,))
        self.assertEqual(sale["payments_history"][0]["payment_document_type"], "PAIEMENT_VERSEMENT")
        self.assertEqual(sale["payments_history"][0]["operation_number"], "V-000006")
        self.assertEqual(sale["payments_history"][0]["paid_weight"], 0.598)
        self.assertEqual(sale["source_versement_payments_history"][0]["id"], 16)

    def test_sale_details_returns_none_if_header_does_not_exist(self):
        reader = SaleReader(FakeDB(FakeConnection(ScriptedCursor(responses=[None]))))
        self.assertIsNone(reader.get_sale_details(8))

    def test_operation_number_normalization_preserves_existing_value(self):
        rows = [{"versement_operation_id": 2, "operation_number": "PAY-2"}]
        self.assertEqual(SaleReader._normalize_operation_numbers(rows)[0]["operation_number"], "PAY-2")

    def test_unpaid_items_are_selected_for_requested_client(self):
        cursor = ScriptedCursor(responses=[[{"sale_id": 4}]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))
        self.assertEqual(reader.get_unpaid_items_for_client(19), [{"sale_id": 4}])
        self.assertEqual(cursor.executed[0][1], (19,))

    def test_transaction_listing_uses_and_searches_versement_document_number(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                [{"NO": "VRS-000323", "record_type": "PAYMENT", "document_type": "VERSEMENT"}],
            ]
        )
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_excel_style_transactions_paginated(
            search_text="VRS-000323",
            start_date="2026-05-01",
            end_date="2026-05-31",
        )

        query, params = cursor.executed[-1]
        self.assertEqual(rows[0]["NO"], "VRS-000323")
        self.assertIn("MAX(NULLIF(vo.operation_number, ''))", query)
        self.assertIn("LEFT JOIN VersementOperations vo", query)
        self.assertIn("vo.operation_number LIKE %s", query)
        self.assertNotIn("vo_search.sale_id = s.id", query)
        self.assertIn("GROUP BY", query)
        self.assertIn("SUM(cp.amount) AS Vers", query)
        self.assertIn("AS Disponible", query)
        self.assertIn("COALESCE(vo.created_at, cp.payment_date)", query)
        self.assertIn("FROM ClientVersements v", query)
        self.assertIn("v.versement_number LIKE %s", query)
        self.assertIn("ClientVersementItems cvi_search", query)
        self.assertEqual(params.count("%VRS-000323%"), 15)

    def test_transaction_listing_includes_top_level_client_versements(self):
        row = {
            "NO": "V-000041",
            "record_type": "PAYMENT",
            "document_type": "VERSEMENT",
            "client_document_type": "VERSEMENT_PRODUIT",
        }
        cursor = ScriptedCursor(responses=[[], [row]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_excel_style_transactions_paginated(payment_type="VERSEMENT")

        query, _params = cursor.executed[-1]
        self.assertEqual(rows, [row])
        self.assertIn("FROM ClientVersements v", query)
        self.assertIn("ClientVersementPayments cvp_visible", query)
        self.assertIn("COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')", query)
        self.assertIn("v.total_amount AS Prix", query)
        self.assertIn("v.paid_amount AS Vers", query)
        self.assertIn("v.available_amount", query)
        self.assertIn("AND document_type = 'VERSEMENT'", query)

    def test_transaction_listing_dates_top_level_versements_by_last_visible_payment(self):
        cursor = ScriptedCursor(responses=[[], []])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated(
            payment_type="VERSEMENT",
            start_date="2026-06-01",
            end_date="2026-06-07",
        )

        query, params = cursor.executed[-1]
        self.assertIn("MAX(cvp_latest.payment_date) AS last_payment_date", query)
        self.assertIn("COALESCE(cvp_last.last_payment_date, v.opened_at) AS Dates", query)
        self.assertIn("COALESCE(cvp_last.last_payment_date, v.opened_at) >= %s", query)
        self.assertIn("cvp_latest_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:'", query)
        self.assertIn("AND document_type = 'VERSEMENT'", query)
        self.assertEqual(list(params[-2:]), ["2026-06-01", "2026-06-07"])

    def test_transaction_listing_supports_document_and_availability_filters(self):
        cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated(
            debt_status="AVAILABLE",
            payment_type="FREE",
        )

        query, _params = cursor.executed[-1]
        self.assertIn("document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_LIBRE'", query)
        self.assertIn("Disponible > 0.05", query)

    def test_transaction_listing_can_select_only_factures(self):
        cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated(
            payment_type="INVOICE",
            debt_status="WITH_DEBT",
        )

        query, _params = cursor.executed[-1]
        self.assertIn("document_type = 'FACTURE'", query)
        self.assertIn("document_type = 'FACTURE' AND (Reste_g > 0.005 OR Reste_DA > 0.05)", query)

    def test_transaction_listing_includes_paid_factures_without_payment_rows(self):
        row = {"NO": "00031", "record_type": "SALE", "document_type": "FACTURE"}
        cursor = ScriptedCursor(responses=[[], [row]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_excel_style_transactions_paginated(payment_type="INVOICE")

        query, _params = cursor.executed[-1]
        self.assertEqual(rows, [row])
        self.assertIn("FROM Sales s", query)
        self.assertIn("WHERE s.client_id IS NOT NULL", query)
        self.assertIn("NULLIF(s.facture_number, '') LIKE 'F-%'", query)
        self.assertIn("CONCAT('F-', LPAD(s.facture_sequence, 6, '0'))", query)
        self.assertIn("CONCAT('F-', LPAD(MAX(s.facture_sequence), 6, '0'))", query)
        self.assertIn("NULLIF(s.facture_number, '')", query)
        self.assertIn("LPAD(s.id, 5, '0')", query)
        self.assertIn("MAX(NULLIF(s.facture_number, ''))", query)
        self.assertIn("LPAD(MAX(s.id), 5, '0')", query)
        self.assertNotIn("LPAD(cp.sale_id, 5, '0') END AS facture_number", query)
        self.assertNotIn("'Facture N° ', LPAD(cp.sale_id", query)
        self.assertNotIn("OR EXISTS (SELECT 1 FROM ClientPayments cp WHERE cp.sale_id = s.id)", query)

    def test_transaction_listing_prefers_new_facture_numbers_before_legacy_fallbacks(self):
        cursor = ScriptedCursor(responses=[[], []])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated()

        query, _params = cursor.executed[-1]
        self.assertIn("WHEN NULLIF(s.facture_number, '') LIKE 'F-%'", query)
        self.assertIn("WHEN COALESCE(s.facture_sequence, 0) > 0", query)
        self.assertIn("NULLIF(s.facture_number, '')", query)
        self.assertIn("LPAD(s.id, 5, '0')", query)
        self.assertIn("WHEN COALESCE(MAX(s.facture_sequence), 0) > 0", query)
        self.assertIn("MAX(NULLIF(s.facture_number, ''))", query)
        self.assertIn("LPAD(MAX(s.id), 5, '0')", query)

    def test_transaction_listing_supports_used_free_versements_and_linked_versements(self):
        consumed_cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(consumed_cursor)))
        reader.get_excel_style_transactions_paginated(debt_status="CONSUMED", payment_type="FREE")
        consumed_query, _params = consumed_cursor.executed[-1]
        self.assertIn("Disponible <= 0.05", consumed_query)
        self.assertIn("client_document_type = 'VERSEMENT_LIBRE'", consumed_query)

        product_cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(product_cursor)))
        reader.get_excel_style_transactions_paginated(payment_type="PRODUCT")
        product_query, _params = product_cursor.executed[-1]
        self.assertIn(
            "document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_PRODUIT'",
            product_query,
        )

        weight_cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(weight_cursor)))
        reader.get_excel_style_transactions_paginated(payment_type="WEIGHT")
        weight_query, _params = weight_cursor.executed[-1]
        self.assertIn("document_type = 'VERSEMENT' AND client_document_type = 'VERSEMENT_POIDS'", weight_query)

    def test_transaction_listing_keeps_credit_client_out_of_regular_versements(self):
        versement_cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(versement_cursor)))
        reader.get_excel_style_transactions_paginated(payment_type="VERSEMENT")
        versement_query, _params = versement_cursor.executed[-1]
        self.assertIn("THEN 'CREDIT_CLIENT'", versement_query)
        self.assertIn("ELSE 'VERSEMENT'", versement_query)
        self.assertIn("AND document_type = 'VERSEMENT'", versement_query)

        credit_cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(credit_cursor)))
        reader.get_excel_style_transactions_paginated(payment_type="CREDIT_CLIENT")
        credit_query, _params = credit_cursor.executed[-1]
        self.assertIn("AND client_document_type = 'CREDIT_CLIENT'", credit_query)

    def test_transaction_listing_bounds_untrusted_page_values(self):
        cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))
        reader.get_excel_style_transactions_paginated(limit=10000, offset=-5)
        query, _params = cursor.executed[-1]
        self.assertIn("LIMIT 500 OFFSET 0", query)

    def test_transaction_listing_default_source_filter_does_not_require_legacy_columns(self):
        cursor = ScriptedCursor(responses=[[], []])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_excel_style_transactions_paginated()

        self.assertEqual(rows, [])
        self.assertEqual(len(cursor.executed), 2)
        query, params = cursor.executed[-1]
        self.assertIn("'NORMAL' AS source_type", query)
        self.assertNotIn("COALESCE(s.source_type, 'NORMAL') IN", query)
        self.assertNotIn("AND source_type = %s", query)
        self.assertNotIn("AND COALESCE(source_type, 'NORMAL') = %s", query)
        self.assertEqual(params, ())

    def test_transaction_listing_filters_legacy_credit_when_sales_columns_exist(self):
        legacy_columns = [
            {"Field": "source_type"},
            {"Field": "legacy_source_ref"},
            {"Field": "legacy_import_batch_id"},
            {"Field": "legacy_description"},
        ]
        cursor = ScriptedCursor(responses=[legacy_columns, []])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        reader.get_excel_style_transactions_paginated(
            search_text="CC-2026",
            source_filter="LEGACY_CLIENT_CREDIT",
        )

        query, params = cursor.executed[-1]
        self.assertIn("s.legacy_source_ref AS legacy_source_ref", query)
        self.assertIn("s.legacy_description AS legacy_description", query)
        self.assertIn("s.legacy_source_ref LIKE %s", query)
        self.assertIn("s.legacy_description LIKE %s", query)
        self.assertIn("AND source_type = %s", query)
        self.assertEqual(params.count("%CC-2026%"), 19)
        self.assertEqual(params[-1], "LEGACY_CLIENT_CREDIT")

    def test_transaction_listing_returns_optional_legacy_fields_from_reader(self):
        legacy_columns = [
            {"Field": "source_type"},
            {"Field": "legacy_source_ref"},
            {"Field": "legacy_import_batch_id"},
            {"Field": "legacy_description"},
        ]
        legacy_row = {
            "NO": "00901",
            "record_type": "SALE",
            "document_type": "FACTURE",
            "source_type": "LEGACY_CLIENT_CREDIT",
            "is_legacy_credit": 1,
            "legacy_source_ref": "CC-2026-R9",
            "legacy_import_batch_id": 77,
            "legacy_description": "Opening client credit",
        }
        cursor = ScriptedCursor(responses=[legacy_columns, [legacy_row]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        rows = reader.get_excel_style_transactions_paginated(
            source_filter="LEGACY_CLIENT_CREDIT",
        )

        self.assertEqual(rows, [legacy_row])
        self.assertEqual(rows[0]["source_type"], "LEGACY_CLIENT_CREDIT")
        self.assertEqual(rows[0]["is_legacy_credit"], 1)
        self.assertEqual(rows[0]["legacy_source_ref"], "CC-2026-R9")
        self.assertEqual(rows[0]["legacy_import_batch_id"], 77)
        self.assertEqual(rows[0]["legacy_description"], "Opening client credit")

    def test_transaction_listing_returns_empty_legacy_filter_on_pre_upgrade_schema(self):
        cursor = ScriptedCursor(responses=[[]])
        reader = SaleReader(FakeDB(FakeConnection(cursor)))

        self.assertEqual(
            reader.get_excel_style_transactions_paginated(source_filter="LEGACY_CLIENT_CREDIT"),
            [],
        )

        self.assertEqual(len(cursor.executed), 1)
        self.assertIn("SHOW COLUMNS FROM Sales", cursor.executed[0][0])


class SaleWriterSynchronizationTests(unittest.TestCase):
    @patch("database.sales_manager.sale_writer.archive_operational_deletion")
    def test_release_stale_sale_references_archives_and_clears_active_links(self, archive):
        cursor = ScriptedCursor(
            responses=[
                [{"id": 41, "client_id": 8, "status": "INVOICED"}],
                [{"id": 5, "client_id": 8}],
                [{"id": 7, "operation_number": "VRS-000007"}],
                [{"id": 9, "client_id": 8}],
                [{"id": 10}, {"id": 11}],
                [{"id": 12}],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            ]
        )
        writer = SaleWriter(None)

        self.assertTrue(writer._release_stale_sale_references(cursor, 321, deleted_by_user_id=7))

        money_select = cursor.executed[4]
        self.assertIn("related_payment_id IN", money_select[0])
        self.assertEqual(money_select[1], (321, 9))
        money_delete = next(
            params for query, params in cursor.executed if "DELETE FROM MoneyTransactions" in query
        )
        self.assertEqual(money_delete, (10, 11))
        archive.assert_called_once()
        archive_args = archive.call_args.args
        self.assertEqual(archive_args[1], "FACTURE_STALE_LINK")
        self.assertEqual(archive_args[2], 321)
        self.assertEqual(archive_args[3]["ClientVersements"][0]["id"], 41)
        self.assertEqual(archive_args[3]["ClientPayments"][0]["id"], 9)
        self.assertEqual(archive.call_args.kwargs["client_id"], 8)
        self.assertEqual(archive.call_args.kwargs["deleted_by_user_id"], 7)

    def test_delete_sale_commits_when_missing_sale_only_has_stale_links(self):
        cursor = ScriptedCursor(responses=[None])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        writer._release_stale_sale_references = Mock(return_value=True)

        self.assertTrue(writer.delete_sale(404))

        writer._release_stale_sale_references.assert_called_once_with(cursor, 404, None)
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    @patch("database.sales_manager.sale_writer.ensure_facture_number", return_value=(6, "F-000006"))
    def test_create_sale_transaction_covers_piece_inventory_path(self, ensure_facture):
        cursor = ScriptedCursor(
            responses=[
                [],
                [],
                {"remaining_weight": 0, "remaining_quantity": 3},
                [],
                [],
            ],
            lastrowid=55,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        item = {
            "id": 12,
            "item_type": "PIECE",
            "selling_price": 200,
            "quantity": 2,
            "total_cost": 90,
            "cart_max_qty": 3,
            "allocated_payment": 200,
        }

        self.assertEqual(writer.create_sale_transaction(5, [item], 0, 200), (True, 55))

        sale_insert = cursor.executed[0][1]
        self.assertEqual(sale_insert[0], 5)
        self.assertEqual(sale_insert[2], 60.0)
        self.assertEqual(sale_insert[10], "Paid")
        sale_item_insert = cursor.executed[1][1]
        self.assertEqual(sale_item_insert, (55, 12, 200.0, 0.0, 60.0, 0.0, 0.0, True))
        inventory_update = cursor.executed[3][1]
        self.assertEqual(inventory_update, (0.0, 1, "Partially_Sold", "Partially_Sold", "Partially_Sold", 200.0, 5, 12))
        self.assertEqual(cursor.executed[4][1], (200.0, 0.0, 0.0, "Paid", 55))
        ensure_facture.assert_called_once_with(cursor, 55)
        self.assertEqual(conn.commits, 1)

    def test_partial_single_item_correction_updates_paid_and_remaining_weight(self):
        cursor = ScriptedCursor(responses=[[{"id": 1, "inventory_id": 10, "sold_weight": 10}]])
        writer = SaleWriter(None)
        writer._sync_sale_items_and_inventory(cursor, 3, 10, 4, "Partial")
        self.assertEqual(cursor.executed[1][1], (6.0, False, False, 1))
        self.assertEqual(cursor.executed[2][1], (4.0, "Partially_Sold", "Partially_Sold", "Partially_Sold", 10))

    def test_paid_correction_marks_all_items_delivered(self):
        cursor = ScriptedCursor(
            responses=[[
                {"id": 1, "inventory_id": 10, "sold_weight": 4},
                {"id": 2, "inventory_id": 11, "sold_weight": 6},
            ]]
        )
        writer = SaleWriter(None)
        writer._sync_sale_items_and_inventory(cursor, 4, 10, 0, "Paid")
        self.assertEqual(cursor.executed[1][1], (4.0, True, True, 1))
        self.assertEqual(cursor.executed[3][1], (6.0, True, True, 2))

    def test_single_item_weight_change_is_reflected_before_distribution(self):
        cursor = ScriptedCursor(responses=[[{"id": 1, "inventory_id": 10, "sold_weight": 8}]])
        writer = SaleWriter(None)
        writer._sync_sale_items_and_inventory(cursor, 5, 10, 2, "Partial")
        self.assertEqual(cursor.executed[1][1], (10, 1))
        self.assertEqual(cursor.executed[2][1], (8.0, False, False, 1))


class SaleWriterWorkflowCoverageTests(unittest.TestCase):
    def setUp(self):
        self.user_token = active_user_id.set(7)
        self.addCleanup(active_user_id.reset, self.user_token)

    @staticmethod
    def correction_operator(role="Sales", permissions='["act_sale_correction"]', is_active=1):
        return {
            "id": 7,
            "role": role,
            "is_active": is_active,
            "permissions": permissions,
        }

    @patch("database.sales_manager.sale_writer.archive_operational_deletion")
    def test_delete_sale_archives_releases_sources_and_removes_active_rows(self, archive):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 5,
                    "client_id": 2,
                    "paid_amount": 80,
                    "source_versement_id": 41,
                    "facture_number": "F-000005",
                },
                [{"id": 3, "inventory_id": 7, "sold_weight": 2, "sold_price": 100}],
                [{"id": 44, "source_payment_id": 17, "amount": 30}],
                [{"id": 55}],
                [{"id": 77}],
                {"id": 41, "status": "INVOICED"},
                {"weight": 2, "selling_price": 100},
                [],
                [{"source_payment_id": 17, "amount": 30}],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertTrue(writer.delete_sale(5))

        archive.assert_called_once()
        self.assertEqual(archive.call_args.args[1:3], ("FACTURE", 5))
        self.assertEqual(archive.call_args.kwargs["document_number"], "F-000005")
        self.assertEqual(archive.call_args.kwargs["deleted_by_user_id"], 7)
        inventory_update = next(
            params for query, params in cursor.executed if "UPDATE Inventory" in query
        )
        self.assertEqual(inventory_update, (2.0, 2.0, 1, 1, 7))
        source_release = next(
            params for query, params in cursor.executed
            if "SET used_amount = GREATEST(0, used_amount - %s)" in query
        )
        self.assertEqual(source_release, (30.0, 17))
        money_delete = next(
            params for query, params in cursor.executed if "DELETE FROM MoneyTransactions" in query
        )
        self.assertEqual(money_delete, (55,))
        versement_update = next(
            params for query, params in cursor.executed if "UPDATE ClientVersements" in query
        )
        self.assertEqual(versement_update, (5, 41))
        self.assertTrue(any("DELETE FROM Sales" in query for query, _params in cursor.executed))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_can_force_sale_correction_accepts_admin_or_permission_only(self):
        self.assertTrue(SaleWriter._can_force_sale_correction(self.correction_operator(role="Admin", permissions="[]")))
        self.assertTrue(SaleWriter._can_force_sale_correction(self.correction_operator()))
        self.assertFalse(SaleWriter._can_force_sale_correction(None))
        self.assertFalse(SaleWriter._can_force_sale_correction(self.correction_operator(is_active=0)))
        self.assertFalse(SaleWriter._can_force_sale_correction(self.correction_operator(permissions="not-json")))
        self.assertFalse(SaleWriter._can_force_sale_correction(self.correction_operator(permissions=[])))

    @patch("database.sales_manager.sale_writer.ensure_client_payment_receipt", return_value=(15, "VP-000015"))
    @patch("database.sales_manager.sale_writer.ensure_versement_operation", return_value=45)
    def test_force_correction_records_delta_replacement_and_audit(self, _operation, _receipt):
        cursor = ScriptedCursor(
            responses=[
                self.correction_operator(),
                {
                    "final_amount": 100,
                    "paid_amount": 50,
                    "total_weight": 5,
                    "paid_weight": 2,
                    "payment_status": "Partial",
                    "client_id": 2,
                },
                [{"id": 4, "inventory_id": 8}],
                {"id": 9, "status": "Available", "reserved_for_client_id": None},
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        writer._sync_sale_items_and_inventory = Mock()
        corrected = {
            "final_amount": 120,
            "paid_amount": 80,
            "total_weight": 6,
            "paid_weight": 4,
            "new_inventory_id": 9,
            "correction_reason": "Wrong item selected",
        }

        self.assertTrue(writer.force_correct_sale_and_item(3, corrected))

        money_params = next(
            params for query, params in cursor.executed if "INSERT INTO MoneyTransactions" in query
        )
        payment_params = next(
            params for query, params in cursor.executed if "INSERT INTO ClientPayments" in query
        )
        replacement_params = next(
            params for query, params in cursor.executed if "UPDATE SaleItems SET inventory_id" in query
        )
        history_rows = [
            params for query, params in cursor.executed if "INSERT INTO ProductHistory" in query
        ]
        audit_params = next(
            params for query, params in cursor.executed if "INSERT INTO SystemLogs" in query
        )
        audit_details = json.loads(audit_params[1])

        self.assertEqual(money_params[0:3], (30.0, "SALE_CORRECTION_DEPOSIT", "VERSEMENT_PRODUIT"))
        self.assertEqual(payment_params[0:5], (2, 3, 45, 30.0, 30.0))
        self.assertEqual(payment_params[-2:], ("Correction Admin: Wrong item selected", 7))
        self.assertEqual(replacement_params, (9, 4))
        self.assertEqual(len(history_rows), 2)
        self.assertEqual(history_rows[0][0:4], (8, 7, "Affecté à vente", "Disponible"))
        self.assertEqual(audit_params[0], 7)
        self.assertEqual(audit_details["reason"], "Wrong item selected")
        self.assertEqual(audit_details["old"]["inventory_id"], 8)
        self.assertEqual(audit_details["new"]["inventory_id"], 9)
        writer._sync_sale_items_and_inventory.assert_called_once_with(cursor, 3, 6.0, 2.0, "Partial")
        self.assertEqual(conn.commits, 1)

    def test_force_correction_decrease_records_withdrawal_without_negative_payment(self):
        cursor = ScriptedCursor(
            responses=[
                self.correction_operator(role="Admin", permissions="[]"),
                {
                    "final_amount": 100,
                    "paid_amount": 80,
                    "total_weight": 5,
                    "paid_weight": 4,
                    "payment_status": "Partial",
                    "client_id": 2,
                },
                [],
                [],
                [],
            ]
        )
        writer = SaleWriter(FakeDB(FakeConnection(cursor)))
        writer._sync_sale_items_and_inventory = Mock()

        self.assertTrue(writer.force_correct_sale_and_item(3, {
            "final_amount": 120,
            "paid_amount": 50,
            "total_weight": 6,
            "paid_weight": 2,
            "correction_reason": "Paid twice",
        }))

        money_params = next(
            params for query, params in cursor.executed if "INSERT INTO MoneyTransactions" in query
        )
        self.assertEqual(money_params[0:3], (-30.0, "SALE_CORRECTION_WITHDRAWAL", "VERSEMENT_PRODUIT"))
        self.assertFalse(any("INSERT INTO ClientPayments" in query for query, _params in cursor.executed))


class SalesManagerFacadeTests(unittest.TestCase):
    def setUp(self):
        self.manager = SalesManager(object())
        self.manager._writer = Mock()
        self.manager._payment = Mock()
        self.manager._reader = Mock()

    def test_writer_and_payment_facade_methods_forward_full_arguments(self):
        self.manager._writer.create_sale_transaction.return_value = "sale"
        self.manager._writer.create_facture_from_versement.return_value = "facture"
        self.manager._writer.delete_sale.return_value = True
        self.manager._writer.force_correct_sale_and_item.return_value = True
        self.manager._payment.add_payment.return_value = True
        self.manager._payment.process_installment_payment.return_value = True
        self.manager._payment.process_reserved_item_payment.return_value = True
        self.manager._payment.recalculate_sale_status.return_value = True
        self.manager._payment.add_versement_payment.return_value = True

        self.assertEqual(self.manager.create_sale_transaction(1, ["item"], 2, 3), "sale")
        self.assertEqual(self.manager.create_facture_from_versement(41, user_id=7), "facture")
        self.assertTrue(self.manager.delete_sale(5))
        self.assertTrue(self.manager.force_correct_sale_and_item(5, {"paid_amount": 10}))
        self.assertTrue(self.manager.add_payment(5, 10, 45000, "note"))
        self.assertTrue(self.manager.add_payment(
            5,
            10,
            45000,
            "note",
            cash_transaction={"location_id": 1},
            user_id=7,
        ))
        self.assertTrue(self.manager.process_installment_payment(8, 100, [{"sale_id": 5}], 3, 7, 45000))
        self.assertTrue(self.manager.process_reserved_item_payment(8, 12, 5, 60, 0, 2, 30000, 7, "Ring"))
        self.assertTrue(self.manager.process_reserved_item_payment(
            8,
            12,
            5,
            60,
            0,
            2,
            30000,
            7,
            "Ring",
            source_payment_id=21,
            metal_purity_at_payment=750,
            source_amount_to_use=40,
        ))
        self.assertTrue(self.manager.recalculate_sale_status(5))
        self.assertTrue(self.manager.add_versement_payment(
            41,
            100,
            paid_weight=1.5,
            current_gold_rate=42000,
            notes="next",
            cash_transaction={"location_id": 1},
            user_id=7,
            source_free_versement_id=9,
        ))

        self.manager._writer.create_sale_transaction.assert_called_once_with(1, ["item"], 2, 3)
        self.manager._writer.create_facture_from_versement.assert_called_once_with(41, user_id=7)
        self.manager._payment.add_payment.assert_any_call(5, 10, 45000, "note")
        self.manager._payment.add_payment.assert_any_call(
            5,
            10,
            45000,
            "note",
            cash_transaction={"location_id": 1},
            user_id=7,
        )
        self.manager._payment.process_reserved_item_payment.assert_any_call(
            8, 12, 5, 60, 0, 2, 30000, 7, "Ring", 21, 750, 40
        )
        self.manager._payment.add_versement_payment.assert_called_once_with(
            41,
            100,
            paid_weight=1.5,
            current_gold_rate=42000,
            notes="next",
            cash_transaction={"location_id": 1},
            user_id=7,
            source_free_versement_id=9,
        )

    def test_reader_facade_methods_forward_filters(self):
        self.manager._reader.get_all_sales.return_value = ["all"]
        self.manager._reader.get_sales_history.return_value = ["history"]
        self.manager._reader.get_sale_details.return_value = {"sale": 5}
        self.manager._reader.get_versement_details.return_value = {"versement": 41}
        self.manager._reader.get_client_versements.return_value = ["versements"]
        self.manager._reader.get_unpaid_items_for_client.return_value = ["unpaid"]
        self.manager._reader.get_excel_style_transactions.return_value = ["excel"]
        self.manager._reader.get_excel_style_transactions_paginated.return_value = ["page"]

        self.assertEqual(self.manager.get_all_sales("2026-06-01", "2026-06-07"), ["all"])
        self.assertEqual(self.manager.get_sales_history(), ["history"])
        self.assertEqual(self.manager.get_sale_details(5), {"sale": 5})
        self.assertEqual(self.manager.get_versement_details(41), {"versement": 41})
        self.assertEqual(self.manager.get_client_versements(8, "VERSEMENT_PRODUIT", "OPEN"), ["versements"])
        self.assertEqual(self.manager.get_unpaid_items_for_client(8), ["unpaid"])
        self.assertEqual(self.manager.get_excel_style_transactions("F-000006"), ["excel"])
        self.assertEqual(
            self.manager.get_excel_style_transactions_paginated(
                search_text="V-000041",
                debt_status="AVAILABLE",
                payment_type="VERSEMENT",
                start_date="2026-06-01",
                end_date="2026-06-07",
                limit=10,
                offset=20,
                source_filter="NORMAL",
            ),
            ["page"],
        )

        self.manager._reader.get_all_sales.assert_called_once_with("2026-06-01", "2026-06-07")
        self.manager._reader.get_client_versements.assert_called_once_with(8, "VERSEMENT_PRODUIT", "OPEN")
        self.manager._reader.get_excel_style_transactions_paginated.assert_called_once_with(
            search_text="V-000041",
            debt_status="AVAILABLE",
            payment_type="VERSEMENT",
            start_date="2026-06-01",
            end_date="2026-06-07",
            limit=10,
            offset=20,
            source_filter="NORMAL",
        )


if __name__ == "__main__":
    unittest.main()
