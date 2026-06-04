import unittest

from database.inventory_manager import InventoryManager
from database.sales_manager.sale_writer import SaleWriter
from test.support import FakeConnection, FakeDB, ScriptedCursor


class InventoryWorkflowTests(unittest.TestCase):
    def test_update_weight_item_recalculates_percentage_price(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))
        self.assertTrue(manager.update_item(
            3, "Chain", metal_type_id=1, weight=2, quantity=1, category_id=4,
            barcode="A", metal_cost_per_gram=100, labor_cost_per_gram=20,
            profit_margin=10, margin_type="PERCENTAGE", item_type="WEIGHT",
        ))
        params = cursor.executed[0][1]
        self.assertEqual(params[9], 240)
        self.assertEqual(params[12], 264)
        self.assertEqual(params[-1], 3)
        self.assertEqual(conn.commits, 1)

    def test_update_item_status_targets_requested_item(self):
        cursor = ScriptedCursor()
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_item_status(8, "Reserved"))
        self.assertEqual(cursor.executed[0][1], ("Reserved", 8))

    def test_remaining_stock_returns_false_if_item_is_absent(self):
        cursor = ScriptedCursor(responses=[None])
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertFalse(manager.update_remaining_stock(100, sold_weight=2))
        self.assertEqual(len(cursor.executed), 1)

    def test_available_inventory_filters_real_stock_category_and_text(self):
        cursor = ScriptedCursor(responses=[[{"id": 2}]])
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_inventory_items("Available", category_id=3, search_text="gold")
        self.assertEqual(rows, [{"id": 2}])
        query, params = cursor.executed[0]
        self.assertIn("remaining_weight", query)
        self.assertIn("i.category_id = %s", query)
        self.assertEqual(params, (3, "%gold%", "%gold%"))

    def test_paginated_inventory_returns_totals_and_applies_all_filters(self):
        cursor = ScriptedCursor(
            responses=[
                {"total": 4, "total_weight": 12.5},
                [{"id": 5}],
            ]
        )
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        rows, count, weight = manager.get_inventory_paginated(
            20, 40, "A", False, 2, 3, 4, sort_col=2, sort_dir="ASC",
            status_filter="SELLABLE", min_weight=1, max_weight=8,
        )
        self.assertEqual((rows, count, weight), ([{"id": 5}], 4, 12.5))
        data_query, data_params = cursor.executed[1]
        self.assertIn("ORDER BY i.name ASC", data_query)
        self.assertEqual(data_params, (2, 3, 4, "%A%", "%A%", "%A%", 1, 8, 20, 40))

    def test_paginated_inventory_can_skip_total_aggregation(self):
        cursor = ScriptedCursor(responses=[[{"id": 5}]])
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_inventory_paginated(10, 0, include_totals=False), ([{"id": 5}], 0, 0.0))
        self.assertEqual(len(cursor.executed), 1)

    def test_gold_price_update_returns_database_rowcount(self):
        cursor = ScriptedCursor(rowcount=6)
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))
        affected, _message = manager.update_gold_price_by_metal(4, 12500)
        self.assertEqual(affected, 6)
        self.assertEqual(cursor.executed[0][1], (12500, 12500, 12500, 12500, 4))
        self.assertEqual(conn.commits, 1)

    def test_bulk_margin_update_isolated_to_percentage_category(self):
        cursor = ScriptedCursor(rowcount=3)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.bulk_update_prices("CATEGORY", 9, 0, 4), 3)
        query, params = cursor.executed[0]
        self.assertIn("category_id = %s", query)
        self.assertIn("margin_type = 'PERCENTAGE'", query)
        self.assertEqual(params, (9, 4))

    def test_bulk_margin_update_rejects_unknown_operation(self):
        manager = InventoryManager(FakeDB(FakeConnection(ScriptedCursor())))
        self.assertEqual(manager.bulk_update_prices("ALL", None, 7, 10), -1)

    def test_weight_range_margin_update_keeps_requested_margin_type(self):
        cursor = ScriptedCursor(rowcount=2)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.update_margin_by_weight_range(2, 8, "FIXED", 300), 2)
        self.assertEqual(cursor.executed[0][1], (300, 300, 300, "FIXED", 2, 8))

    def test_reference_price_updates_inventory_and_market_currency(self):
        cursor = ScriptedCursor(responses=[[], (4,), []], rowcount=5)
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))
        result = manager.update_market_price_by_reference(750, 15000, [1, 2], "OR")
        self.assertEqual(result, 5)
        self.assertEqual(cursor.executed[0][1][-2:], (1, 2))
        self.assertEqual(cursor.executed[1][1], ("OR",))
        self.assertEqual(cursor.executed[2][1], (15000, "OR"))
        self.assertEqual(conn.commits, 1)

    def test_reference_price_rejects_invalid_inputs_without_database(self):
        manager = InventoryManager(FakeDB())
        self.assertEqual(manager.update_market_price_by_reference(0, 100, [1]), -1)
        self.assertEqual(manager.update_market_price_by_reference(750, 0, [1]), -1)
        self.assertEqual(manager.update_market_price_by_reference(750, 100, []), -1)

    def test_reserve_only_accepts_sellable_stock(self):
        good_cursor = ScriptedCursor(responses=[("Partially_Sold",), []])
        good = InventoryManager(FakeDB(FakeConnection(good_cursor)))
        self.assertTrue(good.reserve_item(4, 8))
        self.assertEqual(good_cursor.executed[1][1], (8, 4))
        blocked = InventoryManager(FakeDB(FakeConnection(ScriptedCursor(responses=[("Sold",)]))))
        self.assertFalse(blocked.reserve_item(4, 8))

    def test_release_item_clears_reservation(self):
        cursor = ScriptedCursor()
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.release_item(12))
        self.assertEqual(cursor.executed[0][1], (12,))
        self.assertIn("reserved_for_client_id = NULL", cursor.executed[0][0])

    def test_item_readers_use_identifiers_and_include_supplier_on_barcode_lookup(self):
        by_id_cursor = ScriptedCursor(responses=[{"id": 3, "name": "Ring"}])
        barcode_cursor = ScriptedCursor(responses=[{"id": 4, "supplier_name": "Gold Source"}])
        manager = InventoryManager(FakeDB(FakeConnection(by_id_cursor), FakeConnection(barcode_cursor)))
        self.assertEqual(manager.get_item_by_id(3)["name"], "Ring")
        self.assertEqual(manager.get_item_by_barcode("B-4")["supplier_name"], "Gold Source")
        self.assertEqual(by_id_cursor.executed[0][1], (3,))
        self.assertEqual(barcode_cursor.executed[0][1], ("B-4",))
        self.assertIn("LEFT JOIN Suppliers", barcode_cursor.executed[0][0])

    def test_inventory_status_filter_for_sold_rows_does_not_require_remaining_stock(self):
        cursor = ScriptedCursor(responses=[[{"id": 2, "status": "Sold"}]])
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_inventory_items("Sold"), [{"id": 2, "status": "Sold"}])
        query, params = cursor.executed[0]
        self.assertIn("i.status = %s", query)
        self.assertNotIn("remaining_weight", query)
        self.assertEqual(params, ("Sold",))

    def test_fixed_margin_bulk_update_can_be_scoped_to_selected_metal(self):
        cursor = ScriptedCursor(rowcount=4)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.bulk_update_prices("METAL", 6, 1, 250), 4)
        query, params = cursor.executed[0]
        self.assertIn("metal_type_id = %s", query)
        self.assertIn("margin_type = 'FIXED'", query)
        self.assertEqual(params, (6, 250))

    def test_legacy_reference_update_applies_adjustment_to_requested_margin_type(self):
        cursor = ScriptedCursor(rowcount=5)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.update_prices_by_reference(750, 15000, [2, 3], "FIXED", 100), 5)
        self.assertEqual(cursor.executed[0][1], ("FIXED", 100, "FIXED", 100, 15000, 750, 2, 3))
        self.assertIn("mt.id IN (%s,%s)", cursor.executed[0][0])

    def test_extended_item_update_persists_remaining_stock_and_reservation(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))
        self.assertTrue(manager.update_item_extended(
            9, "B9", "Ring", "WEIGHT", 1, 2, 4.0, 1, 100, 20,
            10, "FIXED", 480, 520, 3, 4, 1.5, 1, "Reserved", 7,
        ))
        params = cursor.executed[0][1]
        self.assertEqual(params[-5:], (1.5, 1, "Reserved", 7, 9))
        self.assertEqual(conn.commits, 1)

    def test_delete_item_commits_requested_inventory_identifier(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))
        self.assertTrue(manager.delete_item(22))
        self.assertEqual(cursor.executed[0][1], (22,))
        self.assertIn("SupplierOperationLines", cursor.executed[0][0])
        self.assertIn("InventoryCountItems", cursor.executed[1][0])
        self.assertIn("InventoryCountExtraItems", cursor.executed[2][0])
        self.assertIn("InventoryCountAdjustments", cursor.executed[3][0])
        self.assertEqual(cursor.executed[4][1], (22,))
        self.assertEqual(conn.commits, 1)

    def test_delete_item_detaches_inventory_count_references_before_delete(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))

        self.assertTrue(manager.delete_item(1874))

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertLess(statements.index("InventoryCountItems"), statements.index("DELETE FROM Inventory"))
        self.assertIn("SET inventory_id = NULL", statements)
        self.assertIn("SET linked_inventory_id = NULL", statements)
        self.assertEqual(cursor.executed[-1][1], (1874,))

    def test_delete_item_rejects_stock_linked_to_supplier_receipt(self):
        cursor = ScriptedCursor(responses=[[(1,)]])
        conn = FakeConnection(cursor)
        manager = InventoryManager(FakeDB(conn))

        self.assertFalse(manager.delete_item(22))

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("SupplierOperationLines", statements)
        self.assertNotIn("DELETE FROM Inventory", statements)
        self.assertEqual(conn.commits, 0)

    def test_legacy_reference_update_rejects_invalid_price_or_empty_selection(self):
        manager = InventoryManager(FakeDB())
        self.assertEqual(manager.update_prices_by_reference(0, 100, [1]), 0)
        self.assertEqual(manager.update_prices_by_reference(750, 0, [1]), 0)
        self.assertEqual(manager.update_prices_by_reference(750, 100, []), 0)


class SaleWriterTransactionTests(unittest.TestCase):
    def test_paid_weight_sale_updates_inventory_and_records_customer_acompte(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                None,
                [],
                {"facture_sequence": 3},
                [],
                [],
                {"remaining_weight": 2, "remaining_quantity": 1},
                [],
                [],
                [],
            ],
            lastrowid=30,
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        item = {
            "id": 9, "item_type": "WEIGHT", "selling_price": 200, "weight": 2,
            "quantity": 1, "allocated_payment": 200,
            "metal_cost_per_gram": 50, "labor_cost_per_gram": 10,
        }
        self.assertEqual(writer.create_sale_transaction(2, [item], 0, 200), (True, 30))
        sale_params = cursor.executed[0][1]
        self.assertEqual(sale_params, (2, 2.0, 120.0, 200.0, 0.0, 100.0, 200.0, 200.0, 2.0, 0.0, "Paid"))
        self.assertEqual(cursor.executed[7][1][0:3], (0.0, 0, "Sold"))
        self.assertFalse(any("ClientWalletTransactions" in query for query, _params in cursor.executed))
        self.assertFalse(any("ClientPayments" in query for query, _params in cursor.executed))
        self.assertFalse(any("VersementOperations" in query for query, _params in cursor.executed))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_partial_sale_is_rejected_as_facture(self):
        cursor = ScriptedCursor(lastrowid=31)
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        item = {
            "id": 8, "item_type": "WEIGHT", "selling_price": 100, "weight": 10,
            "allocated_payment": 20, "allocated_paid_weight": 3,
            "metal_cost_per_gram": 5, "labor_cost_per_gram": 0,
        }
        ok, message = writer.create_sale_transaction(2, [item], 0, 20)
        self.assertFalse(ok)
        self.assertIn("VERSEMENT", message)
        self.assertEqual(cursor.executed, [])
        self.assertEqual(conn.rollbacks, 1)

    def test_piece_sale_cost_is_proportional_to_selected_quantity(self):
        cursor = ScriptedCursor(
            responses=[[], None, [], {"facture_sequence": 4}, [], [], {"remaining_weight": 0, "remaining_quantity": 3}, [], []],
            lastrowid=41,
        )
        writer = SaleWriter(FakeDB(FakeConnection(cursor)))
        item = {
            "id": 7, "item_type": "PIECE", "selling_price": 200, "weight": 0,
            "quantity": 2, "cart_max_qty": 3, "total_cost": 300, "allocated_payment": 200,
        }
        self.assertTrue(writer.create_sale_transaction(1, [item], 0, 200)[0])
        self.assertEqual(cursor.executed[0][1][2], 200.0)
        self.assertEqual(cursor.executed[7][1][1], 1)

    def test_delete_missing_sale_returns_false_and_closes_raw_connection(self):
        cursor = ScriptedCursor(responses=[None])
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))
        self.assertFalse(writer.delete_sale(99))
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)
        self.assertTrue(conn.closed)

    def test_delete_missing_sale_releases_stale_versement_link(self):
        cursor = ScriptedCursor(
            responses=[
                None,
                [{
                    "id": 2,
                    "client_id": 99,
                    "linked_sale_id": 327,
                    "status": "INVOICED",
                    "document_number": "V-000002",
                }],
                [],
                [],
                [],
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertTrue(writer.delete_sale(327))

        queries = [query for query, _params in cursor.executed]
        self.assertTrue(any("FACTURE_STALE_LINK" in str(params) for _query, params in cursor.executed))
        release_query, release_params = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE ClientVersements" in query and "WHERE linked_sale_id = %s" in query
        )
        self.assertIn("status = CASE WHEN status = 'INVOICED'", release_query)
        self.assertEqual(release_params, (327,))
        self.assertTrue(any("UPDATE ClientCommands" in query for query in queries))
        self.assertTrue(any("UPDATE VersementOperations" in query for query in queries))
        self.assertTrue(any("DELETE FROM ClientPayments" in query for query in queries))
        self.assertTrue(any("DELETE FROM SaleItems" in query for query in queries))
        self.assertFalse(any("DELETE FROM Sales" in query for query in queries))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertTrue(conn.closed)

    def test_delete_unpaid_sale_clears_rows_after_no_refunds_are_needed(self):
        cursor = ScriptedCursor(
            responses=[
                {"client_id": 1, "paid_amount": 0},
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
        self.assertTrue(writer.delete_sale(4))
        queries = [query for query, _params in cursor.executed]
        self.assertTrue(any("UPDATE ClientVersements" in query for query in queries))
        self.assertTrue(any("DELETE FROM ClientPayments" in query for query in queries))
        self.assertTrue(any("DELETE FROM SaleItems" in query for query in queries))
        self.assertTrue(any("DELETE FROM Sales" in query for query in queries))
        self.assertEqual(conn.commits, 1)

    def test_delete_sale_releases_versement_linked_from_versement_side(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 327,
                    "client_id": 99,
                    "paid_amount": 52939.70,
                    "source_versement_id": None,
                    "facture_number": "00327",
                },
                [],
                [],
                [],
                [],
                {
                    "id": 2,
                    "linked_sale_id": 327,
                    "status": "INVOICED",
                    "versement_number": "V-000002",
                },
                [],
                [],
            ]
        )
        conn = FakeConnection(cursor)
        writer = SaleWriter(FakeDB(conn))

        self.assertTrue(writer.delete_sale(327))

        queries = [query for query, _params in cursor.executed]
        self.assertTrue(any("FROM ClientVersements" in query and "linked_sale_id = %s" in query for query in queries))
        release_query, release_params = next(
            (query, params)
            for query, params in cursor.executed
            if "UPDATE ClientVersements" in query and "status = CASE WHEN status = 'INVOICED'" in query
        )
        self.assertIn("linked_sale_id = %s OR id = %s", release_query)
        self.assertEqual(release_params, (327, 2))
        self.assertTrue(any("UPDATE ClientVersementItems" in query for query in queries))
        self.assertTrue(any("UPDATE VersementOperations" in query for query in queries))
        self.assertTrue(any("DELETE FROM ClientPayments" in query for query in queries))
        archive_params = next(
            params for query, params in cursor.executed
            if "OperationalDeletionArchive" in query
        )
        self.assertIn("V-000002", archive_params[6])
        self.assertEqual(conn.commits, 1)


if __name__ == "__main__":
    unittest.main()
