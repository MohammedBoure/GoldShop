import unittest

from database.cash_box_manager import CashBoxManager
from database.client_commands_manager import ClientCommandsManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class ClientCommandManagerTests(unittest.TestCase):
    def _queries(self, cursor):
        return "\n".join(query for query, _ in cursor.executed)

    def test_create_command_with_initial_cash_payment_records_command_payment_and_cashbox(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                {"command_sequence": 3},
                [],
                {
                    "id": 44,
                    "client_id": 9,
                    "status": "PENDING",
                    "total_amount": 1000,
                    "paid_amount": 0,
                },
            ],
            lastrowid=44,
        )
        conn = FakeConnection(cursor)
        manager = ClientCommandsManager(FakeDB(conn))

        command_id = manager.create_command(
            client_id=9,
            product_name="Bague commande",
            expected_delivery_date="2026-07-15",
            item_type="WEIGHT",
            weight=5,
            selling_price=1000,
            total_amount=1000,
            initial_payment_amount=250,
            cash_transaction={"location_id": 2, "session_id": 10, "currency_id": 1},
            user_id=4,
        )

        queries = self._queries(cursor)
        self.assertEqual(command_id, 44)
        self.assertIn("ClientCommandDocumentSequence", queries)
        self.assertIn("INSERT INTO ClientCommands", queries)
        self.assertIn("INSERT INTO ClientCommandPayments", queries)
        self.assertIn("INSERT INTO MoneyTransactions", queries)
        self.assertIn("related_client_command_id", queries)
        self.assertEqual(conn.commits, 1)

    def test_add_command_payment_consumes_free_versement_source(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 44,
                    "client_id": 9,
                    "status": "CONFIRMED",
                    "total_amount": 800,
                    "paid_amount": 100,
                },
                {
                    "id": 12,
                    "versement_type": "VERSEMENT_LIBRE",
                    "total_amount": 500,
                    "used_amount": 100,
                    "status": "PAID",
                },
            ],
            lastrowid=88,
        )
        conn = FakeConnection(cursor)
        manager = ClientCommandsManager(FakeDB(conn))

        payment_id = manager.add_command_payment(
            44,
            200,
            source_free_versement_id=12,
        )

        queries = self._queries(cursor)
        self.assertEqual(payment_id, 88)
        self.assertIn("UPDATE ClientVersements", queries)
        self.assertIn("INSERT INTO ClientCommandPayments", queries)
        self.assertEqual(cursor.executed[2][1], (200.0, 12))
        self.assertEqual(conn.commits, 1)

    def test_create_inventory_from_command_copies_product_fields(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 44,
                    "client_id": 9,
                    "linked_inventory_id": None,
                    "barcode": "CMD-ITEM",
                    "product_name": "Bracelet commande",
                    "category_id": 2,
                    "metal_type_id": 1,
                    "item_type": "WEIGHT",
                    "weight": 4.5,
                    "quantity": 1,
                    "metal_cost_per_gram": 100,
                    "labor_cost_per_gram": 20,
                    "total_cost": 540,
                    "initial_cost": 540,
                    "profit_margin": 50,
                    "margin_type": "FIXED",
                    "selling_price": 765,
                    "location_id": 3,
                    "supplier_id": 6,
                    "image_url": None,
                },
            ],
            lastrowid=77,
        )
        conn = FakeConnection(cursor)
        manager = ClientCommandsManager(FakeDB(conn))

        inventory_id = manager.create_inventory_from_command(44)

        queries = self._queries(cursor)
        self.assertEqual(inventory_id, 77)
        self.assertIn("INSERT INTO Inventory", queries)
        self.assertIn("UPDATE ClientCommands", queries)
        self.assertEqual(conn.commits, 1)

    def test_list_commands_joins_client_and_filters(self):
        cursor = ScriptedCursor(responses=[[]])
        manager = ClientCommandsManager(FakeDB(FakeConnection(cursor)))

        rows = manager.get_commands(client_id=9, status="READY", search_text="bag")

        query, params = cursor.executed[0]
        self.assertEqual(rows, [])
        self.assertIn("LEFT JOIN Clients", query)
        self.assertIn("cc.client_id = %s", query)
        self.assertIn("cc.status = %s", query)
        self.assertIn("cc.product_name LIKE %s", query)
        self.assertIn(9, params)
        self.assertIn("READY", params)
        self.assertIn("%bag%", params)

    def test_cash_box_register_client_command_payment_links_command_context(self):
        cursor = ScriptedCursor(lastrowid=91)
        conn = FakeConnection(cursor)
        manager = CashBoxManager(FakeDB(conn))

        transaction_id = manager.register_client_command_payment(
            2,
            1,
            100,
            command_id=44,
            command_payment_id=55,
            client_id=9,
        )

        queries = self._queries(cursor)
        params = cursor.executed[0][1]
        self.assertEqual(transaction_id, 91)
        self.assertIn("related_client_command_id", queries)
        self.assertEqual(params[11], 44)
        self.assertEqual(params[12], 55)
        self.assertEqual(params[16], 9)


if __name__ == "__main__":
    unittest.main()

