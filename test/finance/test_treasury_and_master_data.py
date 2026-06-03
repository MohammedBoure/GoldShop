import unittest

from database.category_manager import CategoryManager
from database.expense_category_manager import ExpenseCategoryManager
from database.history_manager import HistoryManager
from database.invoice_note_manager import InvoiceNoteManager
from database.metal_type_manager import MetalTypeManager
from database.product_name_manager import ProductNameManager
from database.storage_location_manager import StorageLocationManager
from database.treasury_manager import TreasuryManager
from database.base.schema_initializer import SchemaInitializer, SCHEMA_FINGERPRINT_KEY
from test.support import FakeConnection, FakeDB, ScriptedCursor


class CategoryManagerTests(unittest.TestCase):
    def test_add_category_includes_invoice_display_name(self):
        cursor = ScriptedCursor(lastrowid=4)
        manager = CategoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_category("Rings", "Bague"), 4)
        self.assertEqual(cursor.executed[0][1], ("Rings", "Bague"))

    def test_delete_category_refuses_category_containing_inventory(self):
        conn = FakeConnection(ScriptedCursor(responses=[(3,)]))
        manager = CategoryManager(FakeDB(conn))
        self.assertFalse(manager.delete_category(1))
        self.assertEqual(conn.commits, 0)

    def test_delete_empty_category_commits_removal(self):
        cursor = ScriptedCursor(responses=[(0,), []])
        conn = FakeConnection(cursor)
        manager = CategoryManager(FakeDB(conn))
        self.assertTrue(manager.delete_category(2))
        self.assertIn("DELETE FROM Categories", cursor.executed[1][0])
        self.assertEqual(conn.commits, 1)

    def test_get_category_by_id_uses_identifier(self):
        cursor = ScriptedCursor(responses=[{"id": 6, "name": "Chain"}])
        manager = CategoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_category_by_id(6)["name"], "Chain")
        self.assertEqual(cursor.executed[0][1], (6,))


class ProductNameManagerTests(unittest.TestCase):
    def test_add_product_name_strips_whitespace(self):
        cursor = ScriptedCursor(lastrowid=7)
        manager = ProductNameManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_product_name("  Bracelet  "), 7)
        self.assertEqual(cursor.executed[0][1], ("Bracelet",))

    def test_duplicate_product_name_returns_none(self):
        manager = ProductNameManager(FakeDB(FakeConnection(ScriptedCursor(lastrowid=0))))
        self.assertIsNone(manager.add_product_name("Ring"))

    def test_update_product_name_strips_new_value(self):
        cursor = ScriptedCursor()
        manager = ProductNameManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_product_name(2, "  New Name "))
        self.assertEqual(cursor.executed[0][1], ("New Name", 2))

    def test_get_all_product_names_returns_sorted_query_results(self):
        manager = ProductNameManager(FakeDB(FakeConnection(ScriptedCursor(responses=[[{"name": "A"}]]))))
        self.assertEqual(manager.get_all_product_names(), [{"name": "A"}])


class StorageAndMetalManagerTests(unittest.TestCase):
    def test_add_storage_location_returns_new_identifier(self):
        cursor = ScriptedCursor(lastrowid=13)
        manager = StorageLocationManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_location("Display"), 13)
        self.assertEqual(cursor.executed[0][1], ("Display",))

    def test_used_storage_location_cannot_be_deleted(self):
        conn = FakeConnection(ScriptedCursor(responses=[(1,)]))
        manager = StorageLocationManager(FakeDB(conn))
        self.assertFalse(manager.delete_location(9))
        self.assertEqual(conn.commits, 0)

    def test_add_metal_type_persists_purity_and_category(self):
        cursor = ScriptedCursor(lastrowid=16)
        manager = MetalTypeManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.add_metal_type("Gold 18K", 750, "GOLD", "gold", "Or"), 16)
        self.assertEqual(cursor.executed[0][1], ("Gold 18K", 750, "GOLD", "gold", "Or"))

    def test_metal_type_with_inventory_cannot_be_deleted(self):
        manager = MetalTypeManager(FakeDB(FakeConnection(ScriptedCursor(responses=[(2,)]))))
        self.assertFalse(manager.delete_metal_type(4))

    def test_available_metal_types_are_returned(self):
        manager = MetalTypeManager(FakeDB(FakeConnection(ScriptedCursor(responses=[[{"purity_value": 925}]]))))
        self.assertEqual(manager.get_all_metal_types(), [{"purity_value": 925}])


class InvoiceNoteManagerTests(unittest.TestCase):
    def test_blank_note_is_rejected_without_database_access(self):
        manager = InvoiceNoteManager(FakeDB())
        self.assertFalse(manager.add_note("  "))
        self.assertFalse(manager.update_note(1, ""))

    def test_add_note_trims_text_and_observes_insert_result(self):
        cursor = ScriptedCursor(rowcount=1)
        manager = InvoiceNoteManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.add_note("  Merci  "))
        self.assertEqual(cursor.executed[0][1], ("Merci",))

    def test_bulk_notes_filters_empty_entries(self):
        cursor = ScriptedCursor()
        manager = InvoiceNoteManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.add_notes_bulk(["  First ", "", "Second"]))
        self.assertEqual(cursor.executed[0][1], [("First",), ("Second",)])

    def test_all_notes_are_exposed_as_text_values(self):
        manager = InvoiceNoteManager(FakeDB(FakeConnection(ScriptedCursor(responses=[[("A",), ("B",)]]))))
        self.assertEqual(manager.get_all_notes(), ["A", "B"])

    def test_notes_with_ids_are_available_for_management_view(self):
        rows = [{"id": 3, "note_text": "Merci"}]
        cursor = ScriptedCursor(responses=[rows])
        manager = InvoiceNoteManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_all_notes_with_ids(), rows)
        self.assertIn("ORDER BY note_text ASC", cursor.executed[0][0])

    def test_update_and_delete_note_commit_selected_identifiers(self):
        update_conn = FakeConnection(ScriptedCursor())
        delete_conn = FakeConnection(ScriptedCursor())
        manager = InvoiceNoteManager(FakeDB(update_conn, delete_conn))
        self.assertTrue(manager.update_note(5, "  Nouveau  "))
        self.assertTrue(manager.delete_note(6))
        self.assertEqual(update_conn.cursor_instance.executed[0][1], ("Nouveau", 5))
        self.assertEqual(delete_conn.cursor_instance.executed[0][1], (6,))
        self.assertEqual(update_conn.commits, 1)
        self.assertEqual(delete_conn.commits, 1)

    def test_bulk_notes_rejects_only_blank_entries_without_database_access(self):
        manager = InvoiceNoteManager(FakeDB())
        self.assertFalse(manager.add_notes_bulk(["", "   "]))


class ExpenseCategoryAndHistoryTests(unittest.TestCase):
    def test_expense_category_add_returns_success_and_commits(self):
        conn = FakeConnection(ScriptedCursor())
        manager = ExpenseCategoryManager(FakeDB(conn))
        ok, _message = manager.add_category("Rent")
        self.assertTrue(ok)
        self.assertEqual(conn.commits, 1)

    def test_used_expense_category_is_protected_from_deletion(self):
        manager = ExpenseCategoryManager(FakeDB(FakeConnection(ScriptedCursor(responses=[(2,)]))))
        ok, message = manager.delete_category(1)
        self.assertFalse(ok)
        self.assertIn("utilis", message)

    def test_expense_category_update_and_unused_delete_are_committed(self):
        update_conn = FakeConnection(ScriptedCursor())
        delete_cursor = ScriptedCursor(responses=[(0,), []])
        delete_conn = FakeConnection(delete_cursor)
        manager = ExpenseCategoryManager(FakeDB(update_conn, delete_conn))
        self.assertTrue(manager.update_category(3, "Utilities")[0])
        self.assertTrue(manager.delete_category(4)[0])
        self.assertEqual(update_conn.cursor_instance.executed[0][1], ("Utilities", 3))
        self.assertEqual(delete_cursor.executed[1][1], (4,))
        self.assertEqual(update_conn.commits, 1)
        self.assertEqual(delete_conn.commits, 1)

    def test_expense_categories_are_loaded_in_display_order(self):
        rows = [{"id": 2, "name": "Rent"}]
        cursor = ScriptedCursor(responses=[rows])
        manager = ExpenseCategoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_all(), rows)
        self.assertIn("ORDER BY name ASC", cursor.executed[0][0])

    def test_history_event_stringifies_old_and_new_values(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = HistoryManager(FakeDB(conn))
        manager.log_product_event(3, 2, "UPDATE", 12.5, {"status": "Sold"}, "changed")
        self.assertEqual(cursor.executed[0][1], (3, 2, "UPDATE", "12.5", "{'status': 'Sold'}", "changed"))
        self.assertEqual(conn.commits, 1)

    def test_global_history_passes_requested_limit(self):
        cursor = ScriptedCursor(responses=[[{"action_type": "ADD"}]])
        manager = HistoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_global_history(25), [{"action_type": "ADD"}])
        self.assertEqual(cursor.executed[0][1], (25,))

    def test_product_history_is_filtered_to_selected_inventory_item(self):
        rows = [{"inventory_id": 8, "username": "admin"}]
        cursor = ScriptedCursor(responses=[rows])
        manager = HistoryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_product_history(8), rows)
        self.assertEqual(cursor.executed[0][1], (8,))
        self.assertIn("LEFT JOIN Users", cursor.executed[0][0])


class TreasuryManagerTests(unittest.TestCase):
    def test_invalid_treasury_location_type_is_rejected_without_database(self):
        self.assertFalse(TreasuryManager(FakeDB()).create_location("Bad", "ROOM"))

    def test_create_location_stores_valid_safe(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))
        self.assertTrue(manager.create_location("Main", "SAFE", "secure"))
        self.assertEqual(cursor.executed[0][1], ("Main", "SAFE", "secure"))
        self.assertEqual(conn.commits, 1)

    def test_add_treasury_metal_leaves_generated_net_weight_to_database(self):
        cursor = ScriptedCursor(lastrowid=33)
        manager = TreasuryManager(FakeDB(FakeConnection(cursor)))
        metal_id = manager.add_treasury_metal(1, 4, "scrap", False, 10, 1, 750)
        self.assertEqual(metal_id, 33)
        self.assertEqual(cursor.executed[0][1], (1, 4, "scrap", 10, 1, 750, False))
        self.assertNotIn("net_weight", cursor.executed[0][0])

    def test_add_treasury_metal_with_ledger_is_atomic(self):
        cursor = ScriptedCursor(lastrowid=33)
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))

        ok, message, metal_id = manager.add_treasury_metal_with_ledger(
            1, 4, gross_weight=10, loss_weight=1, purity=750,
            is_assayed=True, description="lot",
        )

        self.assertTrue(ok)
        self.assertEqual(metal_id, 33)
        self.assertIn("journal", message)
        self.assertEqual(cursor.executed[0][1], (1, 4, "lot", 10, 1, 750, True))
        self.assertEqual(cursor.executed[1][1][2], 9.0)
        self.assertIn("Entrée pièce #33", cursor.executed[1][1][3])
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_assay_direct_metal_with_ledger_withdraws_raw_and_adds_assayed_batch(self):
        cursor = ScriptedCursor(lastrowid=44)
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))

        ok, message, metal_id = manager.assay_direct_metal_with_ledger(
            2, source_currency_id=7, result_currency_id=4,
            gross_weight=10, loss_weight=0.6, purity=750,
            description="mixed batch",
        )

        self.assertTrue(ok)
        self.assertEqual(metal_id, 44)
        self.assertIn("Titrage", message)
        self.assertEqual(cursor.executed[0][1][0:3], (2, 7, -10.0))
        self.assertIn("Perte 0.600g", cursor.executed[0][1][3])
        self.assertEqual(cursor.executed[1][1], (2, 4, cursor.executed[1][1][2], 10.0, 0.6, 750.0))
        self.assertIn("mixed batch", cursor.executed[1][1][2])
        self.assertEqual(cursor.executed[2][1][0:3], (2, 4, 9.4))
        self.assertIn("Entree lot titre #44", cursor.executed[2][1][3])
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_withdraw_treasury_metals_with_ledger_consumes_selected_pieces(self):
        cursor = ScriptedCursor(
            responses=[[{"id": 7, "net_weight": 2.5}, {"id": 8, "net_weight": 1.5}]],
            rowcount=2,
        )
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))

        ok, message = manager.withdraw_treasury_metals_with_ledger(2, 4, [7, 8], "delivery")

        self.assertTrue(ok)
        self.assertIn("journal", message)
        self.assertEqual(cursor.executed[0][1], [7, 8, 2, 4])
        self.assertIn("UPDATE TreasuryMetals", cursor.executed[1][0])
        self.assertEqual(cursor.executed[1][1], [7, 8])
        self.assertEqual(cursor.executed[2][1][2], -4.0)
        self.assertIn("Sortie pièces: 7,8", cursor.executed[2][1][3])
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)

    def test_withdraw_unassayed_metal_consumes_fifo_and_partial_piece(self):
        cursor = ScriptedCursor(
            responses=[[
                {"id": 1, "gross_weight": 4, "loss_weight": 0, "net_weight": 4},
                {"id": 2, "gross_weight": 8, "loss_weight": 0.8, "net_weight": 7.2},
            ]]
        )
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))
        ok, _message = manager.withdraw_unassayed_metal(3, 4, 6)
        self.assertTrue(ok)
        self.assertEqual(cursor.executed[1][1], (1,))
        self.assertAlmostEqual(cursor.executed[2][1][0], 8 * (2 / 7.2))
        self.assertEqual(conn.commits, 1)

    def test_withdraw_rejects_insufficient_unassayed_balance(self):
        cursor = ScriptedCursor(responses=[[{"id": 1, "net_weight": 1, "gross_weight": 1, "loss_weight": 0}]])
        conn = FakeConnection(cursor)
        ok, message = TreasuryManager(FakeDB(conn)).withdraw_unassayed_metal(1, 4, 2)
        self.assertFalse(ok)
        self.assertIn("insuffisant", message)
        self.assertEqual(conn.commits, 0)

    def test_balance_transactions_are_formatted_as_in_and_out(self):
        cursor = ScriptedCursor(
            responses=[[
                {"amount": 5, "description": "in"},
                {"amount": -2, "description": "out", "orig_brut": 3, "orig_perte": 0.1},
            ]]
        )
        manager = TreasuryManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_balance_transactions(1, 4)
        self.assertEqual([row["type"] for row in rows], ["IN", "OUT"])
        self.assertEqual(rows[1]["brut"], 3.0)

    def test_active_register_filter_is_passed_to_location_query(self):
        cursor = ScriptedCursor(responses=[[{"id": 2, "type": "REGISTER"}]])
        manager = TreasuryManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_registers(), [{"id": 2, "type": "REGISTER"}])
        self.assertIn("is_active = TRUE", cursor.executed[0][0])
        self.assertEqual(cursor.executed[0][1], ("REGISTER",))

    def test_balances_are_grouped_by_location_and_preserve_currency_ids(self):
        cursor = ScriptedCursor(
            responses=[[
                {"location_id": 1, "location_name": "Safe", "location_type": "SAFE", "currency_id": 1,
                 "code": "DZD", "symbol": "DA", "balance": 40, "is_base": 1},
                {"location_id": 1, "location_name": "Safe", "location_type": "SAFE", "currency_id": 4,
                 "code": "OR", "symbol": "g", "balance": 2.5, "is_base": 0},
                {"location_id": 2, "location_name": "Cash", "location_type": "REGISTER", "currency_id": 1,
                 "code": "DZD", "symbol": "DA", "balance": -10, "is_base": 1},
            ]]
        )
        manager = TreasuryManager(FakeDB(FakeConnection(cursor)))
        rows = manager.get_all_balances()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["balances"][1]["currency_id"], 4)
        self.assertEqual(rows[0]["balances"][1]["amount"], 2.5)
        self.assertEqual(rows[1]["balances"][0]["amount"], -10.0)

    def test_internal_transfer_writes_balanced_linked_movements(self):
        cursor = ScriptedCursor(lastrowid=41)
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))
        ok, _message = manager.transfer_internal(1, 2, 4, 3.5, 9, "move")
        self.assertTrue(ok)
        self.assertEqual(cursor.executed[0][1], (1, 4, -3.5, "Transfert VERS loc #2. move"))
        self.assertEqual(cursor.executed[1][1], (2, 4, 3.5, "Transfert DEPUIS loc #1. move", 41))
        self.assertEqual(cursor.executed[2][1], (41, 41))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_batch_metal_transfer_updates_selected_pieces_before_ledger_entries(self):
        cursor = ScriptedCursor(lastrowid=52, rowcount=2)
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))
        ok, _message = manager.process_batch_transfer(
            [{"from_id": 1, "to_id": 2, "currency_id": 4, "amount": 6, "metal_ids": [10, 11]}],
            user_id=3,
            notes="physical",
        )
        self.assertTrue(ok)
        self.assertEqual(cursor.executed[0][1], [2, 10, 11, 1])
        self.assertEqual(cursor.executed[1][1][2], -6.0)
        self.assertIn("Pieces: 10,11", cursor.executed[1][1][3])
        self.assertEqual(cursor.executed[2][1][2], 6.0)
        self.assertEqual(conn.transactions, 1)
        self.assertEqual(conn.commits, 1)

    def test_batch_direct_metal_transfer_records_ledger_without_piece_update(self):
        cursor = ScriptedCursor(lastrowid=52)
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))

        ok, _message = manager.process_batch_transfer(
            [{
                "from_id": 1,
                "to_id": 2,
                "currency_id": 7,
                "currency_code": "OC",
                "movement_kind": "DIRECT",
                "amount": 3.4,
                "metal_ids": [],
            }],
            user_id=3,
            notes="manual control",
        )

        self.assertTrue(ok)
        self.assertNotIn("UPDATE TreasuryMetals", cursor.executed[0][0])
        self.assertEqual(cursor.executed[0][1][2], -3.4)
        self.assertIn("Mouvement direct", cursor.executed[0][1][3])
        self.assertIn("manual control", cursor.executed[0][1][3])
        self.assertEqual(cursor.executed[1][1][2], 3.4)
        self.assertEqual(conn.commits, 1)

    def test_batch_metal_transfer_rolls_back_when_selected_piece_is_unavailable(self):
        cursor = ScriptedCursor(rowcount=1)
        conn = FakeConnection(cursor)
        manager = TreasuryManager(FakeDB(conn))
        ok, message = manager.process_batch_transfer(
            [{"from_id": 1, "to_id": 2, "currency_id": 4, "amount": 6, "metal_ids": [10, 11]}],
            user_id=3,
        )
        self.assertFalse(ok)
        self.assertIn("disponibles", message)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)


class SchemaInitializerTests(unittest.TestCase):
    def test_schema_fingerprint_is_stable_sha256_value(self):
        fingerprint = SchemaInitializer._schema_fingerprint()
        self.assertEqual(len(fingerprint), 64)
        self.assertEqual(fingerprint, SchemaInitializer._schema_fingerprint())

    def test_schema_metadata_reports_matching_fingerprint_as_current(self):
        cursor = ScriptedCursor(responses=[[], ("abc",)])
        manager = SchemaInitializer(None)
        self.assertTrue(manager._is_schema_current(cursor, "abc"))
        self.assertEqual(cursor.executed[1][1], (SCHEMA_FINGERPRINT_KEY,))

    def test_default_admin_contains_catalog_permissions(self):
        cursor = ScriptedCursor()
        SchemaInitializer(None)._create_default_admin(cursor)
        params = cursor.executed[0][1]
        self.assertEqual(params[0], "admin")
        self.assertEqual(params[3], "Admin")
        self.assertIn("nav_settings", params[4])


if __name__ == "__main__":
    unittest.main()
