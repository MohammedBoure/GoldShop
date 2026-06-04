import json
import unittest
from unittest.mock import Mock, patch

from database.client_manager import ClientManager
from database.client_credit_manager import ClientCreditManager
from database.client_payment_manager import ClientPaymentManager
from database.customer_manager import CustomerManager
from database.system_logger import active_user_id
from test.support import FakeConnection, FakeDB, ScriptedCursor

ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}
LIMITED_USER = {"id": 4, "role": "Sales", "is_active": True, "permissions": "[]"}


class ClientManagerTests(unittest.TestCase):
    def test_add_client_inserts_contact_information(self):
        cursor = ScriptedCursor(lastrowid=12)
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_client("Aya", "0550", "Alger", "vip"), 12)
        self.assertEqual(cursor.executed[0][1], ("Aya", "0550", "Alger", "vip"))

    def test_update_client_updates_requested_row(self):
        cursor = ScriptedCursor()
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_client(4, "Aya", "1", "A", "N"))
        self.assertEqual(cursor.executed[0][1], ("Aya", "1", "A", "N", 4))

    def test_delete_client_is_blocked_when_sales_exist(self):
        cursor = ScriptedCursor(responses=[(2,)])
        conn = FakeConnection(cursor)
        manager = ClientManager(FakeDB(conn))
        self.assertFalse(manager.delete_client(3))
        self.assertEqual(conn.commits, 0)
        self.assertEqual(len(cursor.executed), 1)

    def test_delete_client_removes_initial_balances_then_client(self):
        cursor = ScriptedCursor(responses=[(0,), [], []])
        conn = FakeConnection(cursor)
        manager = ClientManager(FakeDB(conn))
        self.assertTrue(manager.delete_client(3))
        self.assertIn("PartnerInitialBalances", cursor.executed[1][0])
        self.assertIn("DELETE FROM Clients", cursor.executed[2][0])
        self.assertEqual(conn.commits, 1)

    def test_current_balances_removes_insignificant_zero_rows(self):
        cursor = ScriptedCursor(
            responses=[[
                {"type": "CURRENCY", "name": "DZD", "balance": 50},
                {"type": "METAL", "name": "OR", "balance": 0.0001},
            ]]
        )
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_client_current_balances(2), [{"type": "CURRENCY", "name": "DZD", "balance": 50}])

    def test_set_initial_balances_writes_currency_and_metal_assets(self):
        cursor = ScriptedCursor()
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        assets = [
            {"type": "CURRENCY", "id": 1, "amount": 100},
            {"type": "METAL", "id": 4, "amount": 2.5},
        ]
        self.assertTrue(manager.set_initial_balances(8, assets))
        self.assertEqual(cursor.executed[1][1], (8, 1, None, 100))
        self.assertEqual(cursor.executed[2][1], (8, None, 4, 2.5))

    def test_manual_client_credit_is_recorded_as_legacy_credit_sale(self):
        cursor = ScriptedCursor(responses=[ADMIN], lastrowid=91)
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        sale_id = manager.create_credit(
            8,
            amount_da=1500,
            weight_g=2.25,
            credit_date="2026-05-29 00:00:00",
            source_ref="MAN-1",
            description="Credit manuel",
            user_id=9,
        )

        self.assertEqual(sale_id, 91)
        query, params = cursor.executed[1]
        self.assertIn("INSERT INTO Sales", query)
        self.assertIn("source_type", query)
        self.assertEqual(params[0], 8)
        self.assertEqual(params[2], "2.25")
        self.assertEqual(params[3], "1500")
        self.assertEqual(params[6], "0")
        self.assertEqual(params[10], "LEGACY_CLIENT_CREDIT")
        self.assertEqual(conn.commits, 1)

    def test_manual_client_credit_requires_amount_or_weight(self):
        manager = ClientCreditManager(FakeDB())

        with self.assertRaises(ValueError):
            manager.create_credit(8, user_id=9)

    def test_stage_client_credit_rows_writes_structured_review_table(self):
        cursor = ScriptedCursor(responses=[ADMIN], lastrowid=73)
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        count = manager.stage_credit_rows(
            12,
            [{
                "row_number": 4,
                "client_id": 8,
                "client_name": "Client Review",
                "credit_date": "2026-05-01",
                "amount_da": 1200,
                "paid_amount_da": 200,
                "remaining_amount_da": 1000,
                "weight_g": 1.5,
                "observation": "Ancien Excel",
                "validation_status": "READY",
            }],
            replace=True,
            user_id=9,
        )

        self.assertEqual(count, 1)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("DELETE FROM LegacyClientCreditRows", statements)
        self.assertIn("INSERT INTO LegacyClientCreditRows", statements)
        insert_params = next(
            params for query, params in cursor.executed if "INSERT INTO LegacyClientCreditRows" in query
        )
        self.assertEqual(insert_params[0], 12)
        self.assertEqual(insert_params[4], 8)
        self.assertEqual(insert_params[5], "Client Review")
        self.assertEqual(insert_params[15], "READY")
        self.assertEqual(conn.commits, 1)

    def test_manual_credit_batch_is_created_for_in_app_management(self):
        cursor = ScriptedCursor(responses=[None], lastrowid=12)
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        batch_id = manager.get_or_create_manual_batch(user_id=9)

        self.assertEqual(batch_id, 12)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("FROM LegacyImportBatches", statements)
        self.assertIn("INSERT INTO LegacyImportBatches", statements)
        insert_params = cursor.executed[1][1]
        self.assertEqual(insert_params, ("manual-client-credit", 9))
        self.assertEqual(conn.commits, 1)

    def test_list_staged_client_credit_uses_live_published_sale_balance(self):
        cursor = ScriptedCursor(responses=[[
            {
                "id": 7,
                "client_id": 8,
                "client_name": "Aya",
                "credit_date": "2026-05-29",
                "object_description": "Bague",
                "weight_g": "2.000",
                "amount_da": "20000.00",
                "paid_amount_da": "5000.00",
                "remaining_amount_da": "15000.00",
                "normalized_values_json": json.dumps({"remaining_weight_g": "1.500"}),
                "validation_status": "PUBLISHED",
                "published_sale_id": 91,
                "live_final_amount_da": "18000.00",
                "live_paid_amount_da": "9000.00",
                "live_paid_weight_g": "1.100",
                "live_remaining_weight_g": "0.900",
                "live_total_weight_g": "2.000",
                "live_payment_status": "Partial",
            }
        ]])
        manager = ClientCreditManager(FakeDB(FakeConnection(cursor)))

        rows = manager.list_staged_credit_rows()

        self.assertIn("LEFT JOIN Sales", cursor.executed[0][0])
        self.assertEqual(rows[0]["amount_da"], "18000.00")
        self.assertEqual(rows[0]["paid_amount_da"], "9000.00")
        self.assertEqual(rows[0]["remaining_amount_da"], "9000.00")
        self.assertEqual(rows[0]["paid_weight_g"], "1.100")
        self.assertEqual(rows[0]["remaining_weight_g"], "0.900")
        self.assertEqual(rows[0]["payment_status"], "Partial")

    def test_update_staged_client_credit_rejects_published_rows(self):
        cursor = ScriptedCursor(responses=[ADMIN, {"validation_status": "PUBLISHED", "published_sale_id": 91}])
        manager = ClientCreditManager(FakeDB(FakeConnection(cursor)))

        with self.assertRaises(ValueError):
            manager.update_staged_credit_row(
                7,
                client_id=8,
                client_name="Aya",
                amount_da=100,
                weight_g=0,
                paid_amount_da=0,
                user_id=9,
            )

    def test_update_staged_client_credit_updates_full_editable_payload(self):
        cursor = ScriptedCursor(responses=[ADMIN, {"validation_status": "NEEDS_REVIEW", "published_sale_id": None}])
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        self.assertTrue(manager.update_staged_credit_row(
            7,
            client_id=8,
            client_name="Aya",
            credit_date="2026-05-29",
            object_description="Bague",
            weight_g=2,
            amount_da=1000,
            paid_amount_da=250,
            observation="note",
            validation_status="READY",
            user_id=9,
        ))

        update_params = cursor.executed[2][1]
        self.assertEqual(update_params[0], 8)
        self.assertEqual(update_params[1], "Aya")
        self.assertEqual(update_params[5], "1000")
        self.assertEqual(update_params[6], "250")
        self.assertEqual(update_params[7], "750.00")
        self.assertEqual(update_params[9], "READY")
        self.assertEqual(conn.commits, 1)

    def test_update_staged_client_credit_accepts_empty_optional_text_fields(self):
        cursor = ScriptedCursor(responses=[ADMIN, {"validation_status": "NEEDS_REVIEW", "published_sale_id": None}])
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        self.assertTrue(manager.update_staged_credit_row(
            7,
            client_id=8,
            client_name=None,
            credit_date="2026-05-29",
            object_description=None,
            weight_g=2,
            amount_da=1000,
            paid_amount_da=250,
            observation=None,
            validation_status="READY",
            validation_message=None,
            user_id=9,
        ))

        update_params = cursor.executed[2][1]
        self.assertEqual(update_params[1], "")
        self.assertIsNone(update_params[3])
        self.assertIsNone(update_params[8])
        self.assertEqual(update_params[9], "READY")
        self.assertIsNone(update_params[10])
        self.assertEqual(conn.commits, 1)

    def test_publish_staged_client_credit_creates_sale_payment_and_marks_rows(self):
        staged_row = {
            "id": 7,
            "batch_id": 12,
            "import_row_id": 44,
            "client_id": None,
            "client_name": "Client Review",
            "credit_date": "2026-05-01",
            "object_description": "Bague",
            "weight_g": "1.500",
            "amount_da": "1200.00",
            "paid_amount_da": "200.00",
            "remaining_amount_da": "1000.00",
            "row_identity": "row-ref",
            "validation_status": "READY",
            "published_sale_id": None,
        }
        cursor = ScriptedCursor(responses=[ADMIN, staged_row, None], lastrowid=91)
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        sale_id = manager.publish_staged_credit_row(7, user_id=9)

        self.assertEqual(sale_id, 91)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("INSERT INTO Clients", statements)
        self.assertIn("INSERT INTO Sales", statements)
        self.assertIn("INSERT INTO ClientPayments", statements)
        self.assertIn("UPDATE LegacyClientCreditRows", statements)
        self.assertIn("UPDATE LegacyImportRows", statements)
        sale_params = next(
            params for query, params in cursor.executed if "INSERT INTO Sales" in query
        )
        self.assertEqual(sale_params[7], "0.250")
        self.assertEqual(sale_params[8], "1.250")
        self.assertEqual(sale_params[10], "LEGACY_CLIENT_CREDIT")
        self.assertEqual(sale_params[11], 12)
        self.assertEqual(sale_params[12], 44)
        self.assertEqual(conn.commits, 1)

    def test_publish_staged_client_credit_with_inventory_sells_real_stock_item(self):
        staged_row = {
            "id": 7,
            "batch_id": 12,
            "import_row_id": None,
            "client_id": 8,
            "client_name": "Client Review",
            "credit_date": "2026-05-01",
            "object_description": "Bague stock",
            "weight_g": "1.500",
            "amount_da": "1200.00",
            "paid_amount_da": "0.00",
            "remaining_amount_da": "1200.00",
            "row_identity": "row-ref",
            "validation_status": "READY",
            "published_sale_id": None,
            "normalized_values_json": json.dumps({
                "inventory_id": 44,
                "inventory_label": "BC44 - Bague stock",
                "inventory_item_type": "WEIGHT",
            }),
        }
        inventory = {
            "id": 44,
            "name": "Bague stock",
            "status": "Available",
            "item_type": "WEIGHT",
            "remaining_weight": "1.500",
            "remaining_quantity": 1,
            "metal_cost_per_gram": "300",
            "labor_cost_per_gram": "20",
            "selling_price": "1200.00",
            "reserved_for_client_id": None,
        }
        cursor = ScriptedCursor(responses=[ADMIN, staged_row, inventory], lastrowid=91)
        conn = FakeConnection(cursor)
        manager = ClientCreditManager(FakeDB(conn))

        sale_id = manager.publish_staged_credit_row(7, user_id=9)

        self.assertEqual(sale_id, 91)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("INSERT INTO SaleItems", statements)
        self.assertIn("UPDATE Inventory", statements)
        self.assertIn("INSERT INTO ProductHistory", statements)
        sale_item_params = next(
            params for query, params in cursor.executed if "INSERT INTO SaleItems" in query
        )
        self.assertEqual(sale_item_params[1], 44)
        self.assertEqual(sale_item_params[3], "1.500")
        inventory_params = next(
            params for query, params in cursor.executed if "UPDATE Inventory" in query
        )
        self.assertEqual(inventory_params[0], "0")
        self.assertEqual(inventory_params[2], "Sold")
        self.assertEqual(conn.commits, 1)

    def test_publish_staged_client_credit_requires_publish_permission(self):
        cursor = ScriptedCursor(responses=[LIMITED_USER])
        manager = ClientCreditManager(FakeDB(FakeConnection(cursor)))

        with self.assertRaises(PermissionError):
            manager.publish_staged_credit_row(7, user_id=4)

    def test_nonpositive_payment_is_rejected_before_database_access(self):
        manager = ClientManager(FakeDB())
        self.assertFalse(manager.record_payment(4, 0))
        self.assertFalse(manager.record_payment(4, -5))

    def test_cash_payment_reduces_oldest_facon_debt(self):
        cursor = ScriptedCursor(
            responses=[
                {"code": "DZD", "symbol": "DA"},
                None,
                {"receipt_sequence": 11},
                [],
                [{"id": 7, "paid_amount": 0, "total_facon": 50}],
                [],
                [],
            ],
            lastrowid=32,
        )
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        with patch("database.client_manager.ensure_versement_operation", return_value=21), patch(
            "database.client_manager.attach_source_payment_to_operation"
        ):
            self.assertTrue(manager.record_payment(4, 30, 1, "payment"))
        sale_update = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE Sales SET paid_amount = %s" in " ".join(query.split())
        )
        self.assertEqual(sale_update[1], (30.0, 7))
        final_status_update = next(
            query
            for query, params in cursor.executed
            if "UPDATE Sales SET payment_status = 'Paid'" in " ".join(query.split())
        )
        self.assertIn("remaining_weight <= 0", final_status_update)

    def test_gold_payment_reduces_oldest_remaining_weight(self):
        cursor = ScriptedCursor(
            responses=[
                {"code": "OR", "symbol": "g"},
                None,
                {"receipt_sequence": 11},
                [],
                [{"id": 7, "remaining_weight": 5, "paid_weight": 1, "final_amount": 0, "paid_amount": 0, "total_facon": 0}],
                [],
                [],
            ],
            lastrowid=33,
        )
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        with patch("database.client_manager.ensure_versement_operation", return_value=22), patch(
            "database.client_manager.attach_source_payment_to_operation"
        ):
            self.assertTrue(manager.record_payment(4, 2, 4, "gold"))
        sale_update = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE Sales SET remaining_weight = %s, paid_weight = %s" in " ".join(query.split())
        )
        self.assertEqual(sale_update[1], (3.0, 3.0, 7))

    def test_paginated_client_search_parameterizes_text_and_limits_page(self):
        cursor = ScriptedCursor(responses=[[{"id": 1}]])
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_clients_paginated("Ay", 20, 40), [{"id": 1}])
        query, params = cursor.executed[0]
        self.assertIn("LIMIT 20 OFFSET 40", query)
        self.assertEqual(params, ("%Ay%", "%Ay%"))

    def test_total_dzd_debt_uses_initial_balance_and_unpaid_sales_for_client(self):
        cursor = ScriptedCursor(responses=[(55.5,)])
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_client_total_debt(6), 55.5)
        self.assertEqual(cursor.executed[0][1], (6, 6))

    def test_client_balances_alias_delegates_to_unified_balance_reader(self):
        manager = ClientManager(FakeDB())
        manager.get_client_current_balances = Mock(return_value=[{"name": "DZD", "balance": 20}])
        self.assertEqual(manager.get_client_balances(9), [{"name": "DZD", "balance": 20}])
        manager.get_client_current_balances.assert_called_once_with(9)

    def test_client_list_and_single_reader_return_requested_rows(self):
        all_rows = [{"id": 2, "name": "Aya", "total_debt": 10}]
        one_row = {"id": 2, "name": "Aya"}
        all_cursor = ScriptedCursor(responses=[all_rows])
        one_cursor = ScriptedCursor(responses=[one_row])
        manager = ClientManager(FakeDB(FakeConnection(all_cursor), FakeConnection(one_cursor)))
        self.assertEqual(manager.get_all_clients(), all_rows)
        self.assertEqual(manager.get_client_by_id(2), one_row)
        self.assertIn("total_gold_debt", all_cursor.executed[0][0])
        self.assertEqual(one_cursor.executed[0][1], (2,))

    def test_excess_gold_payment_reduces_legacy_initial_balance(self):
        cursor = ScriptedCursor(
            responses=[
                {"code": "OR", "symbol": "g"},
                None,
                {"receipt_sequence": 11},
                [],
                [{"id": 7, "remaining_weight": 1, "paid_weight": 0, "final_amount": 0, "paid_amount": 0, "total_facon": 0}],
                [],
                [],
                [],
            ],
            lastrowid=34,
        )
        manager = ClientManager(FakeDB(FakeConnection(cursor)))
        with patch("database.client_manager.ensure_versement_operation", return_value=23), patch(
            "database.client_manager.attach_source_payment_to_operation"
        ):
            self.assertTrue(manager.record_payment(4, 3, 4, "gold excess"))
        balance_update = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE PartnerInitialBalances SET initial_amount = initial_amount - %s" in " ".join(query.split())
        )
        self.assertEqual(balance_update[1], (2.0, 4))


class ClientPaymentManagerTests(unittest.TestCase):
    def test_add_payment_rejects_nonpositive_amount(self):
        manager = ClientPaymentManager(FakeDB())
        self.assertIsNone(manager.add_payment(1, 0))

    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(12, "VL-000012"))
    def test_add_payment_links_explicit_versement_operation(self, _receipt):
        cursor = ScriptedCursor(responses=[[], []], lastrowid=14)
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        new_id = manager.add_payment(3, 75, versement_operation_id=77)
        self.assertEqual(new_id, 14)
        self.assertEqual(cursor.executed[0][1][2], 77)
        self.assertEqual(cursor.executed[1][1], (14, 77))
        self.assertEqual(conn.commits, 1)

    @patch("database.client_payment_manager.attach_source_payment_to_operation")
    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(12, "VP-000012"))
    @patch("database.client_payment_manager.ensure_versement_operation", return_value=77)
    def test_add_payment_with_product_context_records_product_versement(
        self, ensure_operation, ensure_receipt, attach
    ):
        cursor = ScriptedCursor(lastrowid=14)
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        new_id = manager.add_payment(3, 75, sale_id=8, inventory_id=4)

        self.assertEqual(new_id, 14)
        ensure_operation.assert_called_once_with(
            cursor,
            client_id=3,
            sale_id=8,
            payment_type="ACOMPTE_PRODUIT",
            source_payment_id=None,
            versement_operation_id=None,
        )
        ensure_receipt.assert_called_once_with(cursor, "VERSEMENT_PRODUIT")
        insert_params = cursor.executed[0][1]
        self.assertEqual(insert_params[1], 8)
        self.assertEqual(insert_params[3], 4)
        self.assertEqual(insert_params[5], "ACOMPTE_PRODUIT")
        self.assertEqual(insert_params[6], "VERSEMENT_PRODUIT")
        self.assertEqual(insert_params[7], 12)
        self.assertEqual(insert_params[8], "VP-000012")
        attach.assert_called_once_with(cursor, 77, 14)
        self.assertEqual(conn.commits, 1)

    @patch("database.client_payment_manager.attach_source_payment_to_operation")
    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(12, "VP-000012"))
    @patch("database.client_payment_manager.ensure_versement_operation", return_value=77)
    def test_add_payment_with_source_consumes_free_balance(
        self, ensure_operation, _ensure_receipt, attach
    ):
        cursor = ScriptedCursor(
            responses=[
                {
                    "amount": 100,
                    "used_amount": 25,
                    "payment_type": "VERSEMENT_LIBRE",
                    "document_type": "VERSEMENT_LIBRE",
                    "sale_id": None,
                    "inventory_id": None,
                },
                [],
                [],
            ],
            lastrowid=14,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        new_id = manager.add_payment(3, 50, sale_id=8, inventory_id=4, source_payment_id=12)

        self.assertEqual(new_id, 14)
        self.assertIn("FOR UPDATE", cursor.executed[0][0])
        self.assertEqual(cursor.executed[1][1], (50.0, 12))
        insert_params = cursor.executed[2][1]
        self.assertEqual(insert_params[14], 12)
        ensure_operation.assert_called_once_with(
            cursor,
            client_id=3,
            sale_id=8,
            payment_type="ACOMPTE_PRODUIT",
            source_payment_id=12,
            versement_operation_id=None,
        )
        attach.assert_called_once_with(cursor, 77, 14)
        self.assertEqual(conn.commits, 1)

    @patch("database.client_payment_manager.attach_source_payment_to_operation")
    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(12, "VP-000012"))
    @patch("database.client_payment_manager.ensure_versement_operation", return_value=77)
    def test_add_payment_rejects_credit_client_as_source(
        self, ensure_operation, ensure_receipt, attach
    ):
        cursor = ScriptedCursor(responses=[{
            "amount": 100,
            "used_amount": 0,
            "payment_type": "CREDIT_CLIENT",
            "document_type": "",
            "sale_id": None,
            "inventory_id": None,
        }])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertIsNone(manager.add_payment(3, 50, sale_id=8, inventory_id=4, source_payment_id=12))

        ensure_operation.assert_not_called()
        ensure_receipt.assert_not_called()
        attach.assert_not_called()
        self.assertEqual(conn.rollbacks, 1)

    @patch("database.client_payment_manager.attach_source_payment_to_operation")
    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(12, "VL-000012"))
    @patch("database.client_payment_manager.ensure_versement_operation", return_value=77)
    def test_free_deposit_commits_payment_and_cash_movement_in_one_transaction(self, _ensure, _receipt, attach):
        cursor = ScriptedCursor(lastrowid=14)
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_free_deposit(
            3,
            75,
            user_id=8,
            notes="counter deposit",
            cash_transaction={
                "location_id": 2,
                "currency_id": 1,
                "transaction_type": "PAYMENT",
                "description": "Versement Libre | counter deposit",
                "session_id": 9,
            },
        )

        self.assertEqual(payment_id, 14)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertTrue(conn.closed)
        self.assertIn("ClientPayments", cursor.executed[0][0])
        self.assertIn("MoneyTransactions", cursor.executed[1][0])
        self.assertEqual(
            cursor.executed[1][1],
            (2, 1, 75.0, "PAYMENT", "VERSEMENT_LIBRE", "Versement Libre | counter deposit", 9, 14, 3, 8),
        )
        attach.assert_called_once_with(cursor, 77, 14)

    @patch("database.client_payment_manager.attach_source_payment_to_operation")
    @patch("database.client_payment_manager.ensure_client_payment_receipt", return_value=(12, "VL-000012"))
    @patch("database.client_payment_manager.ensure_versement_operation", return_value=77)
    def test_free_deposit_rolls_back_payment_if_cash_movement_fails(self, _ensure, _receipt, _attach):
        cursor = ScriptedCursor(responses=[[], RuntimeError("cash insert failed")], lastrowid=14)
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        payment_id = manager.add_free_deposit(
            3,
            75,
            cash_transaction={"location_id": 2, "currency_id": 1},
        )

        self.assertIsNone(payment_id)
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)
        self.assertIn("ClientPayments", cursor.executed[0][0])
        self.assertIn("MoneyTransactions", cursor.executed[1][0])

    def test_free_deposit_rejects_cash_recording_without_location(self):
        manager = ClientPaymentManager(FakeDB())

        self.assertIsNone(manager.add_free_deposit(3, 75, cash_transaction={"currency_id": 1}))

    @patch("database.client_payment_manager.ensure_versement_operation", return_value=None)
    def test_free_deposit_rolls_back_when_operation_number_cannot_be_created(self, _ensure):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertIsNone(manager.add_free_deposit(3, 75))
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)
        self.assertFalse(any("ClientPayments" in query for query, _params in cursor.executed))

    def test_consume_payment_rejects_invalid_amount_and_accepts_wallet_marker(self):
        manager = ClientPaymentManager(FakeDB())
        self.assertFalse(manager.consume_payment(3, 0))
        self.assertTrue(manager.consume_payment(-999999, 20))

    def test_consume_payment_commits_when_deposit_has_balance(self):
        cursor = ScriptedCursor(responses=[{"amount": 100, "used_amount": 20}, []])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        self.assertTrue(manager.consume_payment(9, 30))
        self.assertEqual(cursor.executed[1][1], (30.0, 9))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_consume_payment_rolls_back_when_deposit_is_insufficient(self):
        cursor = ScriptedCursor(responses=[{"amount": 100, "used_amount": 90}])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        self.assertFalse(manager.consume_payment(9, 30))
        self.assertEqual(conn.rollbacks, 1)

    def test_consume_payment_tolerance_never_writes_more_than_remaining_balance(self):
        cursor = ScriptedCursor(responses=[{"amount": 100, "used_amount": 90}, []])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertTrue(manager.consume_payment(9, 10.04))
        self.assertEqual(cursor.executed[1][1], (10.0, 9))
        self.assertEqual(conn.commits, 1)

    def test_consume_payment_rejects_fully_consumed_balance_even_with_tolerance(self):
        cursor = ScriptedCursor(responses=[{"amount": 100, "used_amount": 100}])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertFalse(manager.consume_payment(9, 0.04))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(len(cursor.executed), 1)

    def test_consume_missing_payment_rolls_back_locked_transaction(self):
        cursor = ScriptedCursor(responses=[None])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        self.assertFalse(manager.consume_payment(999, 10))
        self.assertEqual(conn.rollbacks, 1)
        self.assertTrue(conn.closed)

    def test_withdrawal_consumes_selected_versements_wallet_and_cash_atomically(self):
        cursor = ScriptedCursor(
            responses=[
                {"client_id": 6, "amount": 30, "used_amount": 0, "payment_type": "VERSEMENT_LIBRE"},
                [],
                [],
                [
                    {"transaction_type": "DEPOSIT", "amount": 50},
                    {"transaction_type": "WITHDRAWAL", "amount": 10},
                ],
                [],
                [],
                [],
            ],
            lastrowid=51,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        withdrawal_id = manager.withdraw_deposits(
            6,
            [{"id": 9}, {"id": -999999}],
            70,
            user_id=8,
            notes="Return",
            cash_transaction={
                "location_id": 2,
                "currency_id": 1,
                "description": "Restitution Versement | Return",
                "session_id": 4,
            },
        )

        self.assertEqual(withdrawal_id, 51)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertEqual(cursor.executed[1][1], (30.0, 30.0, 9))
        self.assertEqual(cursor.executed[2][1], (30.0, 30.0, 9))
        self.assertEqual(cursor.executed[4][1], (6, 40.0, "Retrait manuel: Return", 8))
        self.assertEqual(cursor.executed[5][1], (6, 70.0, 70.0, 8, "Restitution Dépôt: Return"))
        self.assertEqual(
            cursor.executed[6][1],
            (2, 1, -70.0, "Restitution Versement | Return", 4, 51, 6, 8),
        )
        self.assertTrue(conn.closed)

    def test_withdrawal_uses_stored_remaining_amount_for_legacy_free_rows(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "client_id": 6,
                    "amount": 15000,
                    "used_amount": 15000,
                    "remaining_amount": 15000,
                    "payment_type": "VERSEMENT_LIBRE",
                    "document_type": "VERSEMENT_LIBRE",
                },
                [],
                [],
                [],
            ],
            lastrowid=52,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        withdrawal_id = manager.withdraw_deposits(6, [{"id": 9}], 15000, user_id=8)

        self.assertEqual(withdrawal_id, 52)
        self.assertEqual(cursor.executed[1][1], (15000.0, 15000.0, 9))
        self.assertEqual(cursor.executed[2][1], (15000.0, 15000.0, 9))
        self.assertEqual(cursor.executed[3][1], (6, 15000.0, 15000.0, 8, "Restitution Dépôt: "))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_withdrawal_consumes_top_level_free_versement(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 30,
                    "client_id": 6,
                    "versement_type": "VERSEMENT_LIBRE",
                    "status": "PAID",
                    "total_amount": 1000,
                    "paid_amount": 1000,
                    "used_amount": 250,
                    "available_amount": 750,
                    "linked_sale_id": None,
                    "source_free_versement_id": None,
                },
            ],
            lastrowid=53,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        withdrawal_id = manager.withdraw_deposits(
            6,
            [{
                "id": 30,
                "source_kind": "CLIENT_VERSEMENT",
                "document_type": "VERSEMENT",
                "versement_type": "VERSEMENT_LIBRE",
            }],
            750,
            user_id=8,
        )

        self.assertEqual(withdrawal_id, 53)
        self.assertIn("FROM ClientVersements", cursor.executed[0][0])
        self.assertIn("UPDATE ClientVersements", cursor.executed[1][0])
        self.assertEqual(cursor.executed[1][1], (750.0, 30))
        self.assertEqual(cursor.executed[2][1], (6, 750.0, 750.0, 8, "Restitution Dépôt: "))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_withdrawal_rolls_back_consumed_balance_when_cash_write_fails(self):
        cursor = ScriptedCursor(
            responses=[
                {"client_id": 6, "amount": 30, "used_amount": 0, "payment_type": "VERSEMENT_LIBRE"},
                [],
                [],
                [],
                RuntimeError("cash write failed"),
            ],
            lastrowid=51,
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        result = manager.withdraw_deposits(
            6,
            [{"id": 9}],
            30,
            cash_transaction={"location_id": 2, "currency_id": 1},
        )

        self.assertIsNone(result)
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)
        self.assertIn("UPDATE ClientPayments", cursor.executed[1][0])
        self.assertIn("MoneyTransactions", cursor.executed[4][0])

    def test_withdrawal_rejects_stale_displayed_amount_and_rolls_back(self):
        cursor = ScriptedCursor(
            responses=[
                {"client_id": 6, "amount": 25, "used_amount": 5, "payment_type": "VERSEMENT_LIBRE"},
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        result = manager.withdraw_deposits(6, [{"id": 9}], 30)

        self.assertIsNone(result)
        self.assertEqual(conn.rollbacks, 1)
        self.assertFalse(any("'WALLET_USE'" in query for query, _params in cursor.executed))
        self.assertFalse(any("MoneyTransactions" in query for query, _params in cursor.executed))

    def test_withdrawal_rejects_versement_owned_by_another_client(self):
        cursor = ScriptedCursor(
            responses=[
                {"client_id": 99, "amount": 30, "used_amount": 0, "payment_type": "VERSEMENT_LIBRE"},
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        result = manager.withdraw_deposits(6, [{"id": 9}], 30)

        self.assertIsNone(result)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(len(cursor.executed), 1)

    def test_withdrawal_rejects_product_payment_with_legacy_free_type(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "client_id": 6,
                    "sale_id": 12,
                    "inventory_id": 4,
                    "amount": 30,
                    "used_amount": 0,
                    "payment_type": "VERSEMENT_LIBRE",
                    "document_type": "VERSEMENT_PRODUIT",
                },
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        result = manager.withdraw_deposits(6, [{"id": 9}], 30)

        self.assertIsNone(result)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(len(cursor.executed), 1)

    def test_available_deposits_include_positive_wallet_amanat(self):
        cursor = ScriptedCursor(
            responses=[
                [{"id": 1, "versement_operation_id": 5, "operation_number": ""}],
                {"net": 44},
            ]
        )
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))
        deposits = manager.get_available_deposits(7)
        self.assertEqual(deposits[0]["operation_number"], "VRS-000005")
        self.assertEqual(deposits[1]["id"], -999999)
        self.assertEqual(deposits[1]["remaining_amount"], 44.0)

    def test_available_deposits_query_only_returns_free_balances(self):
        cursor = ScriptedCursor(responses=[[], {"net": 0}])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.get_available_deposits(7), [])

        query = cursor.executed[0][0]
        self.assertIn("cp.payment_type = 'VERSEMENT_LIBRE'", query)
        self.assertIn("cp.sale_id IS NULL", query)
        self.assertIn("cp.inventory_id IS NULL", query)
        self.assertIn("cp.document_type = 'VERSEMENT_LIBRE'", query)

    def test_available_deposits_do_not_add_empty_wallet_balance(self):
        cursor = ScriptedCursor(responses=[[{"id": 1, "versement_operation_id": None, "operation_number": ""}], {"net": 0}])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(len(manager.get_available_deposits(7)), 1)

    def test_ongoing_acompte_uses_exact_payment_when_available(self):
        cursor = ScriptedCursor(
            responses=[[
                {"exact_item_payment": 90, "versement_operation_id": 2, "operation_number": ""},
            ]]
        )
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))
        row = manager.get_ongoing_product_acomptes(7)[0]
        self.assertEqual(row["amount"], 90.0)
        self.assertEqual(row["payment_type"], "ACOMPTE_PRODUIT")
        self.assertEqual(row["operation_number"], "VRS-000002")

    def test_ongoing_acompte_calculates_discounted_paid_value(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "exact_item_payment": 0,
                    "sold_price": 100,
                    "sold_weight": 10,
                    "purchased_weight": 2,
                    "total_amount": 100,
                    "final_amount": 80,
                    "versement_operation_id": None,
                    "operation_number": "",
                }
            ]]
        )
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_ongoing_product_acomptes(7)[0]["amount"], 16.0)

    def test_normalize_operation_numbers_preserves_existing_number(self):
        rows = [{"versement_operation_id": 3, "operation_number": "OLD-3"}]
        self.assertEqual(ClientPaymentManager._normalize_operation_numbers(rows)[0]["operation_number"], "OLD-3")

    def test_remaining_weight_distribution_updates_items_proportionally(self):
        cursor = ScriptedCursor(
            responses=[[
                {"id": 1, "inventory_id": 10, "sold_weight": 4},
                {"id": 2, "inventory_id": 11, "sold_weight": 6},
            ]]
        )
        manager = ClientPaymentManager(FakeDB())
        manager._distribute_remaining_weight_to_inventory(cursor, 7, 5)
        self.assertEqual(cursor.executed[1][1], (2.0, 1))
        self.assertEqual(cursor.executed[2][1], (2.0, 2.0, 2.0, 10))
        self.assertEqual(cursor.executed[3][1], (3.0, 2))
        self.assertEqual(cursor.executed[4][1], (3.0, 3.0, 3.0, 11))

    def test_payment_listing_unifies_wallet_rows_and_generates_operation_numbers(self):
        rows = [
            {"id": 5, "versement_operation_id": 14, "operation_number": ""},
            {"id": -2, "versement_operation_id": None, "operation_number": ""},
        ]
        cursor = ScriptedCursor(responses=[rows])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))
        result = manager.get_payments_by_client(7)
        self.assertEqual(result[0]["operation_number"], "VRS-000014")
        self.assertEqual(result[1]["operation_number"], "")
        self.assertEqual(cursor.executed[0][1], (7, 7, 7))
        self.assertIn("ClientWalletTransactions", cursor.executed[0][0])
        self.assertIn("LEGACY_CLIENT_CREDIT", cursor.executed[0][0])
        self.assertIn("LEGACY_OPENING_BALANCE", cursor.executed[0][0])

    def test_payment_history_date_range_is_applied_and_numbers_are_normalized(self):
        cursor = ScriptedCursor(responses=[[{"versement_operation_id": 18, "operation_number": ""}]])
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_all_payments_history("2026-05-01", "2026-05-31")
        self.assertEqual(rows[0]["operation_number"], "VRS-000018")
        self.assertEqual(cursor.executed[0][1], ("2026-05-01", "2026-05-31"))
        self.assertIn("BETWEEN %s AND %s", cursor.executed[0][0])

    def test_delete_consumed_free_payment_is_rejected_and_rolled_back(self):
        cursor = ScriptedCursor(responses=[{"id": 12, "sale_id": None, "used_amount": 5}])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        self.assertFalse(manager.delete_payment(12))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)
        self.assertTrue(conn.closed)

    def test_delete_free_payment_archives_and_removes_linked_cash_movement(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": None, "used_amount": 0, "amount": 75},
                [{
                    "location_id": 4,
                    "currency_id": 1,
                    "amount": 75,
                    "session_id": 9,
                    "related_sale_id": None,
                    "client_id": 6,
                }],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertTrue(manager.delete_payment(12))
        self.assertIn("related_payment_id", cursor.executed[1][0])
        self.assertIn("OperationalDeletionArchive", cursor.executed[2][0])
        self.assertIn("DELETE FROM MoneyTransactions", cursor.executed[3][0])
        self.assertIn("DELETE FROM ClientPayments", cursor.executed[4][0])
        self.assertFalse(any("'REFUND'" in query for query, _params in cursor.executed))
        self.assertEqual(conn.commits, 1)

    def test_delete_unlinked_free_payment_does_not_invent_cash_refund(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": None, "used_amount": 0, "amount": 75},
                [],
                [],
            ]
        )
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.delete_payment(12))
        self.assertFalse(any("'REFUND'" in query for query, _params in cursor.executed))

    def test_delete_payment_rolls_back_if_archive_cannot_be_written(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": None, "used_amount": 0, "amount": 75},
                [{
                    "location_id": 4,
                    "currency_id": 1,
                    "amount": 75,
                    "session_id": 9,
                    "related_sale_id": None,
                    "client_id": 6,
                }],
                RuntimeError("archive write failed"),
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertFalse(manager.delete_payment(12))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)
        self.assertFalse(any("DELETE FROM ClientPayments" in query for query, _params in cursor.executed))

    def test_delete_sale_payment_recomputes_sale_and_inventory_remaining_weight(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": 7, "amount": 30, "purchased_weight": 2},
                {"id": 7, "final_amount": 100, "total_weight": 10, "paid_amount": 50, "paid_weight": 5},
                [{
                    "id": 99,
                    "location_id": 2,
                    "currency_id": 1,
                    "amount": 30,
                    "session_id": 8,
                    "related_sale_id": 7,
                    "client_id": 6,
                }],
                [],
                [],
                {"final_amount": 100, "total_weight": 10, "paid_amount": 50, "paid_weight": 5},
                [],
                [{"id": 4, "inventory_id": 11, "sold_weight": 10}],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        self.assertTrue(manager.delete_payment(12))
        self.assertIn("OperationalDeletionArchive", cursor.executed[3][0])
        self.assertIn("DELETE FROM MoneyTransactions", cursor.executed[4][0])
        self.assertEqual(cursor.executed[6][1], (20.0, "Partial", 3.0, 7.0, 7))
        self.assertEqual(cursor.executed[8][1], (3.0, 4))
        self.assertEqual(cursor.executed[9][1], (7.0, 7.0, 7.0, 11))
        self.assertEqual(cursor.executed[10][1], (12,))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_delete_direct_sale_payment_without_cash_link_is_archived(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": 7, "amount": 30, "used_amount": 30},
                [],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))

        self.assertTrue(manager.delete_payment(12))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(any("OperationalDeletionArchive" in query for query, _params in cursor.executed))
        self.assertFalse(any("'REFUND'" in query for query, _params in cursor.executed))

    def test_admin_can_archive_delete_unlinked_legacy_sale_payment_with_reason(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 12,
                    "client_id": 6,
                    "sale_id": 7,
                    "amount": 30,
                    "currency_id": 1,
                    "purchased_weight": 2,
                },
                {"id": 7, "final_amount": 100, "total_weight": 10, "paid_amount": 50, "paid_weight": 5},
                [],
                [],
                {"final_amount": 100, "total_weight": 10, "paid_amount": 50, "paid_weight": 5},
                [],
                [{"id": 4, "inventory_id": 11, "sold_weight": 10}],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        token = active_user_id.set(7)
        try:
            with patch("database.system_logger._insert_log"):
                self.assertTrue(manager.delete_payment(
                    12,
                    manual_refund={"location_id": 4, "reason": "Ticket papier verifie"},
                ))
        finally:
            active_user_id.reset(token)

        self.assertTrue(any("OperationalDeletionArchive" in query for query, _params in cursor.executed))
        self.assertFalse(any("INSERT INTO MoneyTransactions" in query for query, _params in cursor.executed))
        self.assertFalse(any("LEGACY_PAYMENT_REFUND" in query for query, _params in cursor.executed))
        self.assertEqual(conn.commits, 1)

    def test_legacy_payment_delete_no_longer_requires_refund_operator(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": 7, "amount": 30, "currency_id": 1},
                [],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        token = active_user_id.set(8)
        try:
            self.assertTrue(manager.delete_payment(
                12,
                manual_refund={"location_id": 4, "reason": "Archive"},
            ))
        finally:
            active_user_id.reset(token)

        self.assertEqual(conn.commits, 1)
        self.assertFalse(any("FROM Users" in query for query, _params in cursor.executed))
        self.assertFalse(any("INSERT INTO MoneyTransactions" in query for query, _params in cursor.executed))

    def test_legacy_payment_delete_ignores_inactive_cash_location(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 12, "client_id": 6, "sale_id": 7, "amount": 30, "currency_id": 1},
                [],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        token = active_user_id.set(7)
        try:
            self.assertTrue(manager.delete_payment(
                12,
                manual_refund={"location_id": 4, "reason": "Archive"},
            ))
        finally:
            active_user_id.reset(token)

        self.assertEqual(conn.commits, 1)
        self.assertFalse(any("FROM TreasuryLocations" in query for query, _params in cursor.executed))
        self.assertFalse(any("INSERT INTO MoneyTransactions" in query for query, _params in cursor.executed))

    def test_legacy_payment_delete_does_not_require_documented_refund_reason(self):
        for manual_refund in (
            {"location_id": 4, "reason": ""},
            {"location_id": None, "reason": "Archive"},
        ):
            with self.subTest(manual_refund=manual_refund):
                cursor = ScriptedCursor(
                    responses=[
                        {"id": 12, "client_id": 6, "sale_id": 7, "amount": 30},
                        [],
                        [],
                        [],
                        [],
                        [],
                    ]
                )
                conn = FakeConnection(cursor)
                manager = ClientPaymentManager(FakeDB(conn))
                token = active_user_id.set(7)
                try:
                    self.assertTrue(manager.delete_payment(12, manual_refund=manual_refund))
                finally:
                    active_user_id.reset(token)

                self.assertFalse(any("FROM Users" in query for query, _params in cursor.executed))
                self.assertEqual(conn.commits, 1)

    def test_delete_sale_payment_funded_from_free_balance_releases_its_source(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 12,
                    "client_id": 6,
                    "sale_id": 7,
                    "source_payment_id": 33,
                    "amount": 30,
                    "used_amount": 30,
                },
                None,
                [],
                [],
                [],
                [],
                [],
            ]
        )
        manager = ClientPaymentManager(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.delete_payment(12))
        source_update = next(
            (query, params) for query, params in cursor.executed
            if "GREATEST(0, used_amount - %s)" in query
        )
        self.assertEqual(source_update[1], (30.0, 33))
        self.assertFalse(any("'REFUND'" in query for query, _params in cursor.executed))

    def test_inventory_refresh_uses_official_remaining_weight_from_sale(self):
        cursor = ScriptedCursor(responses=[{"remaining_weight": 2.75}])
        conn = FakeConnection(cursor)
        manager = ClientPaymentManager(FakeDB(conn))
        manager._distribute_remaining_weight_to_inventory = Mock()
        manager._update_inventory_status_from_sale(15)
        manager._distribute_remaining_weight_to_inventory.assert_called_once_with(cursor, 15, 2.75)
        self.assertEqual(conn.commits, 1)


class CustomerWalletTests(unittest.TestCase):
    def test_add_customer_returns_identifier_and_stores_contact_fields(self):
        cursor = ScriptedCursor(lastrowid=21)
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))
        self.assertEqual(manager.add_customer("Nadia", "0550", "Alger", "vip"), 21)
        self.assertEqual(cursor.executed[0][1], ("Nadia", "0550", "Alger", "vip"))
        self.assertEqual(conn.commits, 1)

    def test_aggregate_balances_separates_amanat_and_debts(self):
        cursor = ScriptedCursor(
            responses=[
                [{"id": 1, "code": "DZD", "symbol": "DA"}, {"id": 4, "code": "OR", "symbol": "g"}],
                [{"id": 8, "name": "Aya"}],
                [{"client_id": 8, "currency_id": 1, "net_balance": 100}],
                [
                    {"partner_id": 8, "currency_id": 1, "metal_type_id": None, "init_bal": 20},
                    {"partner_id": 8, "currency_id": None, "metal_type_id": 1, "init_bal": 2},
                ],
                [{"client_id": 8, "dzd_debt": 30, "gold_debt": 1}],
            ]
        )
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))
        customer = manager.get_all_customers_with_balances()[0]
        debts = {item["code"]: item["amount"] for item in customer["debts"]}
        balances = {item["code"]: item["balance"] for item in customer["balances"]}
        self.assertEqual(debts, {"DZD": 50.0, "OR": 3.0})
        self.assertEqual(balances, {"DZD": 50.0, "OR": -3.0})

    def test_invalid_wallet_transaction_is_rejected(self):
        manager = CustomerManager(FakeDB())
        self.assertIsNone(manager.add_transaction(1, "BAD", 50, 1, "x"))
        self.assertIsNone(manager.add_transaction(1, "DEPOSIT", 0, 1, "x"))

    def test_plain_deposit_is_stored_as_amanat_without_touching_sales(self):
        cursor = ScriptedCursor(responses=[{"code": "DZD", "symbol": "DA"}, []], lastrowid=91)
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_transaction(1, "DEPOSIT", 50, 1, "Amanat"), 91)
        self.assertIn("ClientWalletTransactions", cursor.executed[1][0])
        self.assertEqual(len(cursor.executed), 2)

    def test_withdrawal_is_stored_directly_even_when_note_mentions_debt(self):
        cursor = ScriptedCursor(responses=[{"code": "DZD", "symbol": "DA"}, []], lastrowid=92)
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_transaction(1, "WITHDRAWAL", 20, 1, "Règlement de dette"), 92)
        self.assertEqual(cursor.executed[1][1], (1, 1, "WITHDRAWAL", 20, "Règlement de dette", 1))
        self.assertEqual(len(cursor.executed), 2)

    def test_foreign_amanat_deposit_commits_wallet_and_cash_in_one_transaction(self):
        cursor = ScriptedCursor(lastrowid=91)
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))

        transaction_id = manager.add_amanat_transaction(
            6,
            "DEPOSIT",
            12,
            3,
            "EUR deposit",
            8,
            cash_transaction={
                "location_id": 4,
                "description": "Amanat | EUR deposit",
                "session_id": 9,
            },
        )

        self.assertEqual(transaction_id, 91)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertEqual(cursor.executed[0][1], (6, 3, "DEPOSIT", 12.0, "EUR deposit", 8))
        self.assertEqual(
            cursor.executed[1][1],
            (4, 3, 12.0, "DEPOSIT", "Amanat | EUR deposit", 9, 6, 8),
        )
        self.assertTrue(conn.closed)

    def test_foreign_amanat_withdrawal_checks_balance_and_posts_negative_cash(self):
        cursor = ScriptedCursor(
            responses=[
                [
                    {"transaction_type": "DEPOSIT", "amount": 40, "description": "EUR deposit"},
                    {"transaction_type": "WITHDRAWAL", "amount": 5, "description": "Earlier return"},
                ],
                [],
                [],
            ],
            lastrowid=92,
        )
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))

        transaction_id = manager.add_amanat_transaction(
            6,
            "WITHDRAWAL",
            20,
            3,
            "EUR return",
            8,
            cash_transaction={"location_id": 4, "description": "Amanat | EUR return"},
        )

        self.assertEqual(transaction_id, 92)
        self.assertIn("FOR UPDATE", cursor.executed[0][0])
        self.assertEqual(cursor.executed[1][1], (6, 3, "WITHDRAWAL", 20.0, "EUR return", 8))
        self.assertEqual(
            cursor.executed[2][1],
            (4, 3, -20.0, "WITHDRAWAL", "Amanat | EUR return", None, 6, 8),
        )
        self.assertEqual(conn.commits, 1)

    def test_foreign_amanat_cash_failure_rolls_back_wallet_movement(self):
        cursor = ScriptedCursor(responses=[[], RuntimeError("cash write failed")], lastrowid=91)
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))

        transaction_id = manager.add_amanat_transaction(
            6,
            "DEPOSIT",
            12,
            3,
            "EUR deposit",
            cash_transaction={"location_id": 4},
        )

        self.assertIsNone(transaction_id)
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)
        self.assertIn("ClientWalletTransactions", cursor.executed[0][0])
        self.assertIn("MoneyTransactions", cursor.executed[1][0])

    def test_foreign_amanat_withdrawal_rejects_debt_payment_as_available_balance(self):
        cursor = ScriptedCursor(
            responses=[[
                {"transaction_type": "DEPOSIT", "amount": 100, "description": "REGLEMENT_DETTE|Gold"},
                {"transaction_type": "DEPOSIT", "amount": 10, "description": "Amanat"},
            ]]
        )
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))

        self.assertIsNone(manager.add_amanat_transaction(6, "WITHDRAWAL", 20, 4, "Gold return"))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(len(cursor.executed), 1)

    def test_cash_debt_payment_consumes_debt_and_saves_surplus_as_amanat(self):
        cursor = ScriptedCursor(
            responses=[
                {"code": "DZD", "symbol": "DA"},
                [{"id": 7, "final_amount": 50, "paid_amount": 20, "total_facon": 50}],
                [],
                [],
                [],
                [],
            ],
            lastrowid=93,
        )
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))

        trans_id = manager.add_transaction(4, "DEPOSIT", 50, 1, "Règlement de dette caisse")

        self.assertEqual(trans_id, 93)
        self.assertEqual(cursor.executed[2][1], (30.0, 7))
        self.assertEqual(cursor.executed[4][1], (4, 1, 30.0, "REGLEMENT_DETTE|Règlement de dette caisse (Règlement Dette)", 1))
        self.assertEqual(cursor.executed[5][1], (4, 1, 20.0, "Règlement de dette caisse (Amanat)", 1))
        self.assertEqual(conn.commits, 1)

    def test_gold_debt_payment_reduces_sale_remaining_weight(self):
        cursor = ScriptedCursor(
            responses=[
                {"code": "OR", "symbol": "g"},
                [{"id": 17, "remaining_weight": 3, "paid_weight": 1}],
                [],
                [],
                [],
            ],
            lastrowid=94,
        )
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.add_transaction(4, "DEPOSIT", 2.5, 4, "Règlement de dette or"), 94)
        self.assertEqual(cursor.executed[2][1], (2.5, 2.5, 17))
        self.assertEqual(cursor.executed[4][1], (4, 4, 2.5, "REGLEMENT_DETTE|Règlement de dette or (Règlement Dette)", 1))

    def test_history_exposes_hidden_debt_payment_marker_to_the_ui(self):
        rows = [{"id": 3, "description": "REGLEMENT_DETTE|Versement", "transaction_type": "DEBT_PAYMENT"}]
        cursor = ScriptedCursor(responses=[rows])
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.get_customer_history(8), rows)
        self.assertIn("THEN 'DEBT_PAYMENT'", cursor.executed[0][0])
        self.assertEqual(cursor.executed[0][1], (8,))

    def test_cancel_versement_removes_wallet_and_matching_cash_entry(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "client_id": 4,
                    "currency_id": 1,
                    "amount": 50,
                    "transaction_type": "DEPOSIT",
                    "transaction_date": "2026-05-24",
                },
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))
        self.assertTrue(manager.cancel_versement(6))
        self.assertEqual(cursor.executed[2][1], (4, 1, 50.0, "DEPOSIT", "2026-05-24"))
        self.assertEqual(conn.commits, 1)

    def test_cancel_withdrawal_targets_negative_cash_movement_in_same_currency(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "client_id": 4,
                    "currency_id": 3,
                    "amount": 20,
                    "transaction_type": "WITHDRAWAL",
                    "transaction_date": "2026-05-24",
                },
                [],
                [],
            ]
        )
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))

        self.assertTrue(manager.cancel_versement(7))
        query, params = cursor.executed[2]
        self.assertIn("currency_id = %s", query)
        self.assertEqual(params, (4, 3, -20.0, "WITHDRAWAL", "2026-05-24"))

    def test_cancel_versement_does_not_delete_anything_when_number_is_missing(self):
        cursor = ScriptedCursor(responses=[None])
        conn = FakeConnection(cursor)
        manager = CustomerManager(FakeDB(conn))

        self.assertFalse(manager.cancel_versement(404))
        self.assertEqual(len(cursor.executed), 1)
        self.assertEqual(conn.commits, 0)

    def test_paginated_customer_search_exposes_amanat_summaries(self):
        cursor = ScriptedCursor(responses=[[{"id": 3, "total_amanat_dzd": 40}]])
        manager = CustomerManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_clients_paginated("Na", 10, 20)
        self.assertEqual(rows[0]["total_amanat_dzd"], 40)
        self.assertIn("total_amanat_gold", cursor.executed[0][0])
        self.assertEqual(cursor.executed[0][1], ("%Na%", "%Na%", 10, 20))

    def test_customer_lookup_update_and_wallet_mutations_target_selected_rows(self):
        lookup = FakeConnection(ScriptedCursor(responses=[{"id": 8, "name": "Nadia"}]))
        update = FakeConnection(ScriptedCursor())
        edit_wallet = FakeConnection(ScriptedCursor())
        delete_wallet = FakeConnection(ScriptedCursor())
        cancel_sale = FakeConnection(ScriptedCursor())
        manager = CustomerManager(FakeDB(lookup, update, edit_wallet, delete_wallet, cancel_sale))
        self.assertEqual(manager.get_customer_by_id(8)["name"], "Nadia")
        self.assertTrue(manager.update_customer(8, "Nadia", "1", "A", "vip"))
        self.assertTrue(manager.update_wallet_transaction(12, 55, "edited"))
        self.assertTrue(manager.delete_wallet_transaction(13))
        self.assertTrue(manager.cancel_sale_payment(7, 25))
        self.assertEqual(lookup.cursor_instance.executed[0][1], (8,))
        self.assertEqual(update.cursor_instance.executed[0][1], ("Nadia", "1", "A", "vip", 8))
        self.assertEqual(edit_wallet.cursor_instance.executed[0][1], (55, "edited", 12))
        self.assertEqual(delete_wallet.cursor_instance.executed[0][1], (13,))
        self.assertEqual(cancel_sale.cursor_instance.executed[0][1], (25, 7))


if __name__ == "__main__":
    unittest.main()
