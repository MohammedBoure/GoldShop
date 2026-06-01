import unittest
from unittest.mock import MagicMock

from database import LabDataManager
import database.inventory_count_manager as count_module
from database.inventory_count_manager import InventoryCountManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class InventoryCountManagerTests(unittest.TestCase):
    def _queries(self, cursor):
        return "\n".join(query for query, _params in cursor.executed)

    def test_create_session_reserves_number_snapshots_inventory_and_updates_summary(self):
        cursor = ScriptedCursor(
            responses=[
                [],
                [],
                {"count_sequence": 5},
            ],
            lastrowid=31,
        )
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        count_id = manager.create_session(user_id=4, notes="Inventaire general")

        queries = self._queries(cursor)
        self.assertEqual(count_id, 31)
        self.assertIn("InventoryCountDocumentSequence", queries)
        self.assertIn("INSERT INTO InventoryCountSessions", queries)
        self.assertIn("INSERT IGNORE INTO InventoryCountItems", queries)
        self.assertIn("UPDATE InventoryCountSessions", queries)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)

    def test_count_inventory_item_marks_difference_and_refreshes_summary(self):
        cursor = ScriptedCursor(
            responses=[
                {
                    "id": 11,
                    "count_id": 3,
                    "inventory_id": 7,
                    "snapshot_item_type": "WEIGHT",
                    "expected_remaining_weight": 5,
                    "expected_remaining_quantity": 0,
                }
            ]
        )
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        ok = manager.count_inventory_item(3, 7, counted_weight=4.5, user_id=2)

        updates = [
            (query, params)
            for query, params in cursor.executed
            if "UPDATE InventoryCountItems" in query and "count_status = %s" in query
        ]
        self.assertTrue(ok)
        self.assertEqual(updates[0][1][0], "DIFFERENT")
        self.assertEqual(updates[0][1][1], 4.5)
        self.assertEqual(updates[0][1][3], "MANUAL")
        self.assertEqual(conn.commits, 1)

    def test_count_unknown_barcode_records_extra_physical_item(self):
        cursor = ScriptedCursor(responses=[[], []], lastrowid=99)
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        result = manager.count_barcode(8, "NEW-001", counted_weight=2.75, observed_name="Piece inconnue")

        queries = self._queries(cursor)
        self.assertEqual(result, "EXTRA")
        self.assertIn("SELECT *\n                FROM InventoryCountItems", queries)
        self.assertIn("INSERT INTO InventoryCountExtraItems", queries)
        self.assertIn("UPDATE InventoryCountSessions", queries)
        self.assertEqual(conn.commits, 1)

    def test_count_barcode_lazily_inserts_existing_inventory_item(self):
        row = {
            "id": 77,
            "count_id": 8,
            "inventory_id": 12,
            "snapshot_barcode": "STK-012",
            "snapshot_name": "Bague stock",
            "snapshot_item_type": "WEIGHT",
            "expected_remaining_weight": 4.25,
            "expected_remaining_quantity": 0,
        }
        cursor = ScriptedCursor(responses=[[], [], row])
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        result = manager.count_barcode(8, "STK-012", user_id=3)

        queries = self._queries(cursor)
        self.assertEqual(result, "COUNTED")
        self.assertIn("INSERT INTO InventoryCountItems", queries)
        self.assertNotIn("INSERT INTO InventoryCountExtraItems", queries)
        self.assertIn("UPDATE InventoryCountItems", queries)
        self.assertEqual(conn.commits, 1)

    def test_remaining_inventory_items_excludes_already_scanned_stock(self):
        expected = [{"inventory_id": 12, "snapshot_barcode": "STK-012"}]
        cursor = ScriptedCursor(responses=[expected])
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        rows = manager.get_remaining_inventory_items(8, limit=25, offset=50)

        queries = self._queries(cursor)
        self.assertEqual(rows, expected)
        self.assertIn("ici.count_status = 'NOT_COUNTED'", queries)
        self.assertIn("UNION ALL", queries)
        self.assertIn("FROM Inventory i", queries)
        self.assertIn("NOT EXISTS", queries)
        self.assertIn("InventoryCountItems ici", queries)

    def test_count_statistics_groups_scanned_stock(self):
        totals = {"item_count": 2, "total_weight": 8, "total_quantity": 0, "total_value": 85000}
        by_supplier = [{"label": "Atelier A", "item_count": 2, "total_weight": 8, "total_quantity": 0, "total_value": 85000}]
        by_metal = [{"label": "Or 750", "item_count": 2, "total_weight": 8, "total_quantity": 0, "total_value": 85000}]
        by_category = [{"label": "Bracelets", "item_count": 1, "total_weight": 5, "total_quantity": 0, "total_value": 52500}]
        cursor = ScriptedCursor(responses=[totals, by_supplier, by_metal, by_category])
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        stats = manager.get_count_statistics(8)

        queries = self._queries(cursor)
        self.assertEqual(stats["totals"], totals)
        self.assertEqual(stats["by_supplier"], by_supplier)
        self.assertEqual(stats["by_metal"], by_metal)
        self.assertEqual(stats["by_category"], by_category)
        self.assertIn("ici.count_status IN ('FOUND', 'DIFFERENT')", queries)
        self.assertIn("LEFT JOIN Suppliers", queries)
        self.assertIn("LEFT JOIN MetalTypes", queries)
        self.assertIn("LEFT JOIN Categories", queries)

    def test_apply_mark_lost_updates_inventory_and_records_adjustment(self):
        cursor = ScriptedCursor(
            responses=[
                {"id": 44, "count_id": 6, "inventory_id": 12},
                {"id": 12, "barcode": "A12", "name": "Bague", "status": "Available"},
            ],
            lastrowid=501,
        )
        conn = FakeConnection(cursor)
        manager = InventoryCountManager(FakeDB(conn))

        adjustment_id = manager.apply_adjustment(
            6,
            "MARK_LOST",
            count_item_id=44,
            user_id=3,
            notes="Absent physiquement",
        )

        queries = self._queries(cursor)
        self.assertEqual(adjustment_id, 501)
        self.assertIn("UPDATE Inventory", queries)
        self.assertIn("status = 'Lost'", queries)
        self.assertIn("INSERT INTO InventoryCountAdjustments", queries)
        self.assertEqual(conn.commits, 1)

    def test_lab_data_manager_exposes_inventory_counts_manager(self):
        manager = LabDataManager(MagicMock())

        self.assertIsInstance(manager.inventory_counts, count_module.InventoryCountManager)


if __name__ == "__main__":
    unittest.main()
