import json
import unittest
from unittest.mock import Mock, patch

from database.system_logger import active_user_id
from database.sales_manager.sale_payment_processor import SalePaymentProcessor
from database.sales_manager.sale_writer import SaleWriter
from test.support import FakeConnection, FakeDB, ScriptedCursor


class InstallmentPaymentExtendedTests(unittest.TestCase):
    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(10, "VP-000010"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=61)
    def test_partial_allocation_updates_item_and_deposits_unallocated_balance(self, _ensure, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {"total_amount": 100, "final_amount": 100, "total_weight": 10, "source_type": "NORMAL"},
                [],
                [{
                    "sale_item_id": 9,
                    "inventory_id": 4,
                    "sold_price": 100,
                    "sold_weight": 10,
                    "item_paid_weight": 0,
                    "is_delivered": False,
                }],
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

        result = manager.process_installment_payment(
            3, 100, [{"sale_id": 7, "amount_allocated": 60, "inventory_ids": "4,5"}],
            session_id=8, user_id=2, current_gold_rate=10,
        )

        self.assertTrue(result)
        self.assertEqual(cursor.executed[3][1], (6.0, False, False, 9))
        self.assertEqual(cursor.executed[4][1], (6.0, "Partially_Sold", 4))
        self.assertEqual(cursor.executed[7][1][2], 61)
        self.assertEqual(cursor.executed[7][1][7], "VERSEMENT_PRODUIT")
        self.assertIn("ClientWalletTransactions", cursor.executed[8][0])
        self.assertEqual(cursor.executed[8][1], (3, 40.0, 2))
        manager.recalculate_sale_status.assert_called_once_with(7)
        self.assertEqual(conn.commits, 1)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(11, "VP-000011"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=62)
    def test_final_installment_marks_delivered_item_and_paid_document(self, _ensure, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {"total_amount": 100, "final_amount": 100, "total_weight": 5, "source_type": "NORMAL"},
                [],
                [{
                    "sale_item_id": 5,
                    "inventory_id": 6,
                    "sold_price": 100,
                    "sold_weight": 5,
                    "item_paid_weight": 0,
                    "is_delivered": False,
                }],
                [],
                [],
                {"final_amount": 100, "paid_amount": 100, "remaining_weight": 0},
                [],
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_installment_payment(
            2, 100, [{"sale_id": 11, "amount_allocated": 100}], 4, current_gold_rate=20
        ))
        self.assertEqual(cursor.executed[3][1], (5.0, True, True, 5))
        self.assertEqual(cursor.executed[4][1], (5.0, "Sold", 6))
        self.assertEqual(cursor.executed[6][1], ("Paid", 11))
        self.assertEqual(cursor.executed[7][1][6], "PAIEMENT_FACTURE")
        self.assertEqual(cursor.executed[7][1][7], "VERSEMENT_PRODUIT")

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(None, ""))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=63)
    def test_legacy_installment_clamps_extra_money_to_remaining_weight(self, _ensure, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "total_amount": 1450,
                    "final_amount": 1200,
                    "total_weight": 1.5,
                    "paid_amount": 200,
                    "paid_weight": 0.25,
                    "remaining_weight": 1.25,
                    "source_type": "LEGACY_CLIENT_CREDIT",
                },
                [],
                [],
                {"final_amount": 1450, "paid_amount": 1450, "remaining_weight": 0},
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
            3, 2000, [{"sale_id": 12, "amount_allocated": 2000}], 8, current_gold_rate=1000
        ))

        self.assertEqual(cursor.executed[1][1], (1250.0, 1.25, 1.25, 12))
        self.assertEqual(cursor.executed[4][1], (1450.0, 12))
        self.assertEqual(cursor.executed[5][1], ("Paid", 12))
        payment_params = cursor.executed[6][1]
        self.assertEqual(payment_params[4], 1250.0)
        self.assertEqual(payment_params[5], 1250.0)
        self.assertEqual(payment_params[7], "CREDIT_CLIENT")
        self.assertEqual(payment_params[12], 1000.0)
        self.assertEqual(payment_params[13], 1.25)
        self.assertIn("ClientWalletTransactions", cursor.executed[7][0])
        self.assertEqual(cursor.executed[7][1], (3, 750.0, 1))
        manager.recalculate_sale_status.assert_called_once_with(12)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(12, "VP-000012"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=64)
    def test_installment_clamps_overpayment_to_invoice_and_keeps_surplus_free(self, ensure, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "total_amount": 100,
                    "final_amount": 100,
                    "total_weight": 5,
                    "paid_amount": 80,
                    "paid_weight": 4,
                    "remaining_weight": 1,
                    "payment_status": "Partial",
                    "source_type": "NORMAL",
                },
                [],
                [{
                    "sale_item_id": 5,
                    "inventory_id": 6,
                    "sold_price": 100,
                    "sold_weight": 5,
                    "item_paid_weight": 4,
                    "is_delivered": False,
                }],
                [],
                [],
                {"final_amount": 100, "paid_amount": 100, "remaining_weight": 0},
                [],
                [],
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_installment_payment(
            2, 50, [{"sale_id": 11, "amount_allocated": 50}], 4, current_gold_rate=20
        ))

        payment_params = cursor.executed[7][1]
        self.assertEqual(payment_params[4], 20.0)
        self.assertEqual(payment_params[5], 20.0)
        self.assertEqual(payment_params[7], "VERSEMENT_PRODUIT")
        self.assertIn("ClientWalletTransactions", cursor.executed[8][0])
        self.assertEqual(cursor.executed[8][1], (2, 30.0, 1))
        ensure.assert_called_once()

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt")
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation")
    def test_installment_on_already_paid_sale_becomes_free_balance_only(self, ensure, receipt):
        cursor = ScriptedCursor(responses=[{
            "total_amount": 100,
            "final_amount": 100,
            "total_weight": 5,
            "paid_amount": 100,
            "paid_weight": 5,
            "remaining_weight": 0,
            "payment_status": "Paid",
            "source_type": "NORMAL",
        }, [], []])
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.process_installment_payment(
            2,
            30,
            [{
                "sale_id": 11,
                "amount_allocated": 30,
                "payment_status": "Paid",
            }],
            4,
            current_gold_rate=20,
        ))

        self.assertFalse(any("INSERT INTO ClientPayments" in query for query, _params in cursor.executed))
        wallet_params = next(
            params for query, params in cursor.executed
            if "ClientWalletTransactions" in query
        )
        self.assertEqual(wallet_params, (2, 30.0, 1))
        ensure.assert_not_called()
        receipt.assert_not_called()

    def test_zero_allocation_creates_only_free_wallet_deposit_and_cash_entry(self):
        cursor = ScriptedCursor()
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.process_installment_payment(
            2, 30, [{"sale_id": 4, "amount_allocated": 0}], 5, user_id=9
        ))
        self.assertEqual(len(cursor.executed), 2)
        self.assertIn("ClientWalletTransactions", cursor.executed[0][0])
        self.assertIn("MoneyTransactions", cursor.executed[1][0])

    def test_installment_failure_returns_false(self):
        cursor = ScriptedCursor(responses=[RuntimeError("broken update")])
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertFalse(manager.process_installment_payment(
            2, 10, [{"sale_id": 1, "amount_allocated": 10}], 1
        ))


class ReservedPaymentExtendedTests(unittest.TestCase):
    def test_reserved_payment_rejects_zero_amount_without_db_write(self):
        cursor = ScriptedCursor()
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertFalse(manager.process_reserved_item_payment(
            2, 8, 12, 0, 0, 0, 45, 3, "Ring"
        ))
        self.assertEqual(cursor.executed, [])

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(20, "VP-000020"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=70)
    def test_reserved_payment_clamps_delivery_weight_and_updates_effective_rate(self, _ensure, _receipt):
        cursor = ScriptedCursor(
            responses=[
                {
                    "amount": 150,
                    "used_amount": 20,
                    "payment_type": "VERSEMENT_LIBRE",
                    "document_type": "VERSEMENT_LIBRE",
                    "sale_id": None,
                    "inventory_id": None,
                },
                [],
                [],
                [],
                {"sold_weight": 5, "item_paid_weight": 4},
                [],
                [],
                [],
            ],
            lastrowid=33,
        )
        conn = FakeConnection(cursor)
        manager = SalePaymentProcessor(FakeDB(conn))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_reserved_item_payment(
            2, 8, 12, 100, 5, 2, 45, 3, "Ring", source_payment_id=9,
            metal_purity_at_payment=750,
        ))

        self.assertIn("FOR UPDATE", cursor.executed[0][0])
        self.assertEqual(cursor.executed[1][1], (100.0, 9))
        insert_query = cursor.executed[2][0]
        insert_params = cursor.executed[2][1]
        self.assertEqual(insert_query.count("%s"), len(insert_params))
        self.assertEqual(insert_params[6], "VERSEMENT_PRODUIT")
        self.assertEqual(insert_params[14], 9)
        self.assertEqual(cursor.executed[3][1], (5, 5, 12))
        self.assertEqual(cursor.executed[5][1], (5.0, True, True, 12, 8))
        self.assertIn("status = 'Sold'", cursor.executed[6][0])
        self.assertEqual(cursor.executed[7][1], (100.0, 1.0, 750, 33))
        manager.recalculate_sale_status.assert_called_once_with(12)
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    @patch("database.sales_manager.sale_payment_processor.ensure_client_payment_receipt", return_value=(21, "VP-000021"))
    @patch("database.sales_manager.sale_payment_processor.ensure_versement_operation", return_value=71)
    def test_reserved_payment_without_matching_item_still_records_payment(self, _ensure, _receipt):
        cursor = ScriptedCursor(responses=[[], None, []], lastrowid=15)
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))
        manager.recalculate_sale_status = Mock(return_value=True)

        self.assertTrue(manager.process_reserved_item_payment(
            2, 8, 12, 30, 0, 0, 20, 3, "Ring"
        ))
        self.assertEqual(cursor.executed[2][1], (20, 0, 0.0, 15))
        manager.recalculate_sale_status.assert_called_once_with(12)

    def test_recalculation_without_payments_marks_sale_unpaid(self):
        cursor = ScriptedCursor(
            responses=[
                {"total_amount": 50, "final_amount": 50, "total_weight": 2},
                {"total_paid": None, "total_paid_weight": None},
                [],
            ]
        )
        manager = SalePaymentProcessor(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.recalculate_sale_status(6))
        self.assertEqual(cursor.executed[2][1], (0.0, 0.0, 2.0, "Unpaid", 6))


class SaleWriterExtendedTests(unittest.TestCase):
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

    def test_anonymous_unpaid_sale_is_rejected_as_facture(self):
        cursor = ScriptedCursor(lastrowid=90)
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        item = {
            "id": 3,
            "item_type": "WEIGHT",
            "selling_price": 100,
            "weight": 2,
            "metal_cost_per_gram": 20,
            "labor_cost_per_gram": 5,
        }

        ok, message = writer.create_sale_transaction(None, [item], 0, 0)
        self.assertFalse(ok)
        self.assertIn("VERSEMENT", message)
        self.assertEqual(cursor.executed, [])
        self.assertEqual(conn.rollbacks, 1)
        self.assertFalse(any("ClientWalletTransactions" in query for query, _params in cursor.executed))

    def test_create_sale_rolls_back_when_insert_fails(self):
        cursor = ScriptedCursor(responses=[RuntimeError("sale insert failed")])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        result, message = writer.create_sale_transaction(2, [], 0, 0)

        self.assertFalse(result)
        self.assertIn("sale insert failed", message)
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    @patch("database.sales_manager.sale_writer.ensure_versement_operation", return_value=42)
    def test_delete_paid_customer_sale_archives_and_releases_source_without_visible_refund(self, ensure):
        cursor = ScriptedCursor(
            responses=[
                {"id": 5, "client_id": 2, "paid_amount": 80},
                [{"inventory_id": 7, "sold_weight": 2, "sold_price": 100}],
                [],
                [{"id": 44, "location_id": 4, "currency_id": 1, "amount": 80, "session_id": 6}],
                [],
                [],
                [],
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
            ]
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertTrue(writer.delete_sale(5))

        queries = [query for query, _params in cursor.executed]
        self.assertFalse(any("'REFUND'" in query for query in queries))
        self.assertTrue(any("OperationalDeletionArchive" in query for query in queries))
        self.assertTrue(any("DELETE FROM MoneyTransactions" in query for query in queries))
        self.assertFalse(any("payment_type = 'VERSEMENT_LIBRE'" in query for query in queries))
        self.assertFalse(any("Transfert vers Versement Libre" in query for query in queries))
        self.assertFalse(
            any("'DEPOSIT'" in query and "MoneyTransactions" in query for query in queries)
        )
        source_update = next(
            params for query, params in cursor.executed
            if "SET used_amount = GREATEST(0, used_amount - %s)" in query
        )
        self.assertEqual(source_update, (30.0, 17))
        ensure.assert_not_called()
        self.assertEqual(conn.commits, 1)

    @patch("database.sales_manager.sale_writer.ensure_versement_operation", return_value=45)
    def test_force_correction_records_amount_delta_actor_and_swaps_inventory(self, _ensure):
        cursor = ScriptedCursor(
            responses=[
                self.correction_operator(),
                {"paid_amount": 50, "client_id": 2},
                [{"id": 4, "inventory_id": 8}],
                {"id": 9, "status": "Available", "reserved_for_client_id": None},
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
            "remaining_weight": 2,
            "payment_status": "Partial",
            "new_inventory_id": 9,
            "correction_reason": "Wrong item selected",
            "user_id": 999,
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
        self.assertEqual(money_params[0:3], (30.0, "SALE_CORRECTION_DEPOSIT", "VERSEMENT_PRODUIT"))
        self.assertEqual(payment_params[3:5], (30.0, 30.0))
        self.assertIn("Wrong item selected", money_params[3])
        self.assertEqual(money_params[5], 7)
        self.assertEqual(payment_params[5], "VERSEMENT_PRODUIT")
        self.assertEqual(payment_params[-2:], ("Correction Admin: Wrong item selected", 7))
        self.assertEqual(replacement_params, (9, 4))
        history_rows = [
            params for query, params in cursor.executed if "INSERT INTO ProductHistory" in query
        ]
        self.assertEqual(len(history_rows), 2)
        self.assertEqual(history_rows[0][0:2], (8, 7))
        audit_params = next(
            params for query, params in cursor.executed if "INSERT INTO SystemLogs" in query
        )
        self.assertEqual(audit_params[0], 7)
        audit_details = json.loads(audit_params[1])
        self.assertEqual(audit_details["reason"], "Wrong item selected")
        self.assertEqual(audit_details["operator_id"], 7)
        self.assertEqual(audit_details["operator_role"], "Sales")
        writer._sync_sale_items_and_inventory.assert_called_once_with(cursor, 3, 6.0, 2.0, "Partial")
        self.assertEqual(conn.commits, 1)

    def test_force_correction_rejects_missing_sale_and_rolls_back(self):
        cursor = ScriptedCursor(responses=[self.correction_operator(), None])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertFalse(writer.force_correct_sale_and_item(999, {"paid_amount": 0}))
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    def test_force_correction_recomputes_status_instead_of_trusting_dialog_data(self):
        cursor = ScriptedCursor(responses=[self.correction_operator(), {"paid_amount": 0, "client_id": 2}, []])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        writer._sync_sale_items_and_inventory = Mock()
        forged = {
            "final_amount": 100,
            "paid_amount": 0,
            "total_weight": 2,
            "paid_weight": 0,
            "remaining_weight": 0,
            "payment_status": "Paid",
            "new_inventory_id": None,
            "correction_reason": "Reset status",
            "user_id": 7,
        }

        self.assertTrue(writer.force_correct_sale_and_item(3, forged))
        update_params = cursor.executed[2][1]
        self.assertEqual(update_params[5:7], (2.0, "Unpaid"))
        writer._sync_sale_items_and_inventory.assert_called_once_with(cursor, 3, 2.0, 2.0, "Unpaid")

    def test_force_correction_rejects_nonfinite_amount_before_mutating_sale(self):
        cursor = ScriptedCursor(responses=[self.correction_operator(), {"paid_amount": 0, "client_id": 2}])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertFalse(writer.force_correct_sale_and_item(3, {
            "final_amount": float("nan"),
            "paid_amount": 0,
            "total_weight": 2,
            "paid_weight": 0,
            "correction_reason": "Bad numeric import",
            "user_id": 7,
        }))
        self.assertEqual(len(cursor.executed), 2)
        self.assertEqual(conn.rollbacks, 1)

    def test_force_correction_requires_reason_even_without_dialog(self):
        cursor = ScriptedCursor(responses=[self.correction_operator(), {"paid_amount": 0, "client_id": 2}])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertFalse(writer.force_correct_sale_and_item(3, {
            "final_amount": 100,
            "paid_amount": 0,
            "total_weight": 2,
            "paid_weight": 0,
        }))
        self.assertEqual(len(cursor.executed), 2)
        self.assertEqual(conn.rollbacks, 1)

    def test_force_correction_rechecks_replacement_availability_under_lock(self):
        cursor = ScriptedCursor(responses=[
            self.correction_operator(),
            {"paid_amount": 50, "client_id": 2},
            [{"id": 4, "inventory_id": 8}],
            {"id": 9, "status": "Sold", "reserved_for_client_id": None},
        ])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        corrected = {
            "final_amount": 120,
            "paid_amount": 50,
            "total_weight": 6,
            "paid_weight": 4,
            "new_inventory_id": 9,
            "correction_reason": "Replacement",
            "user_id": 7,
        }

        self.assertFalse(writer.force_correct_sale_and_item(3, corrected))
        self.assertIn("FOR UPDATE", cursor.executed[3][0])
        self.assertFalse(any("UPDATE Sales" in query for query, _params in cursor.executed))
        self.assertEqual(conn.rollbacks, 1)

    def test_force_correction_rejects_ambiguous_multi_item_replacement(self):
        cursor = ScriptedCursor(responses=[
            self.correction_operator(),
            {"paid_amount": 50, "client_id": 2},
            [{"id": 4, "inventory_id": 8}, {"id": 5, "inventory_id": 10}],
        ])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertFalse(writer.force_correct_sale_and_item(3, {
            "final_amount": 120,
            "paid_amount": 50,
            "total_weight": 6,
            "paid_weight": 4,
            "new_inventory_id": 9,
            "correction_reason": "Replacement",
            "user_id": 7,
        }))
        self.assertFalse(any("UPDATE Sales" in query for query, _params in cursor.executed))
        self.assertEqual(conn.rollbacks, 1)

    @patch("database.sales_manager.sale_writer.ensure_versement_operation", return_value=47)
    def test_force_correction_decrease_records_cash_withdrawal_without_negative_versement(self, ensure):
        cursor = ScriptedCursor(responses=[self.correction_operator(role="Admin", permissions="[]"), {"paid_amount": 80, "client_id": 2}, [], [], []])
        writer = SaleWriter(FakeDB(FakeConnection(cursor)))
        writer._sync_sale_items_and_inventory = Mock()

        self.assertTrue(writer.force_correct_sale_and_item(3, {
            "final_amount": 120,
            "paid_amount": 50,
            "total_weight": 6,
            "paid_weight": 2,
            "new_inventory_id": None,
            "correction_reason": "Paid amount entered twice",
            "user_id": 7,
        }))
        money_params = next(
            params for query, params in cursor.executed if "INSERT INTO MoneyTransactions" in query
        )
        self.assertEqual(money_params[0:2], (-30.0, "SALE_CORRECTION_WITHDRAWAL"))
        self.assertFalse(
            any("INSERT INTO ClientPayments" in query for query, _params in cursor.executed)
        )
        ensure.assert_not_called()

    def test_force_correction_rejects_anonymous_operator_before_sale_access(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        token = active_user_id.set(None)
        try:
            self.assertFalse(writer.force_correct_sale_and_item(3, {}))
        finally:
            active_user_id.reset(token)

        self.assertEqual(cursor.executed, [])
        self.assertEqual(conn.rollbacks, 1)

    def test_force_correction_rejects_inactive_or_unprivileged_operator(self):
        for operator in (
            self.correction_operator(permissions="[]"),
            self.correction_operator(role="Admin", permissions="[]", is_active=0),
        ):
            with self.subTest(operator=operator):
                cursor = ScriptedCursor(responses=[operator])
                conn = FakeConnection(cursor)
                writer = SaleWriter(FakeDB(conn))

                self.assertFalse(writer.force_correct_sale_and_item(3, {}))
                self.assertEqual(len(cursor.executed), 1)
                self.assertIn("FROM Users", cursor.executed[0][0])
                self.assertFalse(any("FROM Sales" in query for query, _params in cursor.executed))
                self.assertEqual(conn.rollbacks, 1)

    def test_sync_returns_without_updates_when_sale_has_no_items(self):
        cursor = ScriptedCursor(responses=[[]])
        SaleWriter(None)._sync_sale_items_and_inventory(cursor, 7, 2, 1, "Partial")
        self.assertEqual(len(cursor.executed), 1)


if __name__ == "__main__":
    unittest.main()
