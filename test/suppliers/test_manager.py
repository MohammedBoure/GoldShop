import unittest

from database.supplier_manager import SupplierManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class SupplierValueHelpersTests(unittest.TestCase):
    def setUp(self):
        self.manager = SupplierManager(FakeDB())

    def test_to_float_accepts_numeric_strings_and_empty_values(self):
        self.assertEqual(self.manager._to_float("12.5"), 12.5)
        self.assertEqual(self.manager._to_float(None), 0.0)
        self.assertEqual(self.manager._to_float("bad"), 0.0)

    def test_silver_detection_supports_category_name_and_legacy_ids(self):
        self.assertTrue(self.manager._is_silver_asset(metal_category="SILVER"))
        self.assertTrue(self.manager._is_silver_asset(asset_name="Argent 925"))
        self.assertTrue(self.manager._is_silver_asset(6))
        self.assertFalse(self.manager._is_silver_asset(1, "Or 750", "GOLD"))

    def test_legacy_transaction_signs_are_stable(self):
        self.assertEqual(self.manager._legacy_sign("PURCHASE_GOODS"), 1)
        self.assertEqual(self.manager._legacy_sign("payment_cash"), -1)
        self.assertEqual(self.manager._legacy_sign("RETURN_GOODS"), -1)
        self.assertEqual(self.manager._legacy_sign("NOTE"), 0)

    def test_base_currency_supports_dictionary_tuple_and_default_rows(self):
        cursor = ScriptedCursor(responses=[{"id": 9, "exchange_rate": "2.5"}])
        self.assertEqual(self.manager._get_base_currency(cursor), (9, 2.5))
        cursor = ScriptedCursor(responses=[(3, 4.0)])
        self.assertEqual(self.manager._get_base_currency(cursor), (3, 4.0))
        cursor = ScriptedCursor(responses=[None])
        self.assertEqual(self.manager._get_base_currency(cursor), (1, 1.0))

    def test_silver_currency_uses_standard_silver_metal_id(self):
        self.assertEqual(self.manager._currency_code_to_metal_type_id(None, 2, "ARG"), 6)


class SupplierTransactionNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.manager = SupplierManager(FakeDB())

    def test_modern_currency_credit_is_a_positive_money_delta(self):
        row = {
            "currency_id": 1,
            "amount_credit": 120,
            "amount_debit": 0,
            "accounted_weight_credit": 0,
            "accounted_weight_debit": 0,
        }
        normalized = self.manager._normalize_transaction_row(row)
        self.assertEqual(normalized["money_delta"], 120.0)
        self.assertEqual(normalized["asset_type"], "CURRENCY")
        self.assertEqual(normalized["amount"], 120.0)

    def test_modern_silver_debit_is_a_negative_weight_delta(self):
        row = {
            "metal_type_id": 6,
            "resolved_metal_type_id": 6,
            "metal_category": "SILVER",
            "accounted_weight_debit": 4.2,
            "accounted_weight_credit": 0,
            "amount_debit": 0,
            "amount_credit": 0,
        }
        normalized = self.manager._normalize_transaction_row(row)
        self.assertEqual(normalized["weight_delta"], -4.2)
        self.assertTrue(normalized["is_silver"])
        self.assertEqual(normalized["asset_name"], "ARG")

    def test_mixed_transaction_is_preserved_as_mixed(self):
        row = {
            "currency_id": 1,
            "metal_type_id": 1,
            "amount_credit": 50,
            "amount_debit": 0,
            "accounted_weight_credit": 2,
            "accounted_weight_debit": 0,
        }
        normalized = self.manager._normalize_transaction_row(row)
        self.assertEqual(normalized["asset_type"], "MIXED")
        self.assertEqual(normalized["asset_name"], "OR+DZD")

    def test_legacy_purchase_and_payment_are_normalized(self):
        purchase = self.manager._normalize_transaction_row(
            {"type": "PURCHASE", "currency_id": 1, "amount": 90}
        )
        payment = self.manager._normalize_transaction_row(
            {"type": "PAYMENT", "metal_type_id": 1, "amount": 2}
        )
        self.assertEqual(purchase["money_delta"], 90.0)
        self.assertEqual(payment["weight_delta"], -2.0)
        self.assertEqual(purchase["supplier_account_code"], "DEFAULT")
        self.assertEqual(purchase["supplier_account_name"], "Default")

    def test_account_metadata_is_preserved_when_transaction_has_an_account(self):
        normalized = self.manager._normalize_transaction_row(
            {
                "type": "PURCHASE",
                "currency_id": 1,
                "amount": 50,
                "supplier_account_code": "IMPORT",
                "supplier_account_name": "Importation",
                "supplier_account_type": "IMPORT",
            }
        )

        self.assertEqual(normalized["supplier_account_code"], "IMPORT")
        self.assertEqual(normalized["supplier_account_name"], "Importation")
        self.assertEqual(normalized["supplier_account_type"], "IMPORT")


class SupplierBalanceTests(unittest.TestCase):
    def test_initial_balances_insert_only_nonzero_values(self):
        cursor = ScriptedCursor()
        manager = SupplierManager(FakeDB())
        manager._save_initial_balances(cursor, 4, 2, 1.5, 250, 3)
        self.assertEqual(len(cursor.executed), 3)
        self.assertEqual(cursor.executed[0][1], (4, 250.0))
        self.assertEqual(cursor.executed[1][1], (4, 2, 1.5))
        self.assertEqual(cursor.executed[2][1], (4, 3.0))

    def test_initial_balances_skip_zero_and_gold_without_metal_type(self):
        cursor = ScriptedCursor()
        manager = SupplierManager(FakeDB())
        manager._save_initial_balances(cursor, 4, None, 5, 0, 0)
        self.assertEqual(cursor.executed, [])

    def test_bulk_balance_summary_maps_view_rows_and_missing_suppliers(self):
        cursor = ScriptedCursor(
            responses=[[
                {
                    "supplier_id": 1,
                    "money_balance_dzd": "20",
                    "gold_balance_grams": 4.5,
                    "silver_balance_grams": None,
                }
            ]]
        )
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))
        manager.get_all_suppliers = lambda: [{"id": 1}, {"id": 2}]
        rows = manager.get_suppliers_with_current_balances()
        self.assertEqual(rows[0]["live_money"], 20.0)
        self.assertEqual(rows[0]["live_gold"], 4.5)
        self.assertEqual(rows[0]["live_silver"], 0.0)
        self.assertEqual(rows[1]["live_money"], 0.0)
        self.assertIn("SupplierBalanceView", cursor.executed[0][0])

    def test_bulk_balance_summary_uses_fallback_if_view_is_unavailable(self):
        class BrokenDB:
            def get_db_connection(self):
                raise RuntimeError("missing view")

        manager = SupplierManager(BrokenDB())
        manager.get_all_suppliers = lambda: [{"id": 8}]
        manager.get_supplier_current_balances = lambda supplier_id: [
            {"code": "DZD", "balance": 11},
            {"code": "OR", "balance": 2},
            {"code": "ARG", "balance": 3},
        ]
        with self.assertLogs(level="ERROR"):
            rows = manager.get_suppliers_with_current_balances()
        self.assertEqual(rows[0]["live_money"], 11.0)
        self.assertEqual(rows[0]["live_gold"], 2.0)
        self.assertEqual(rows[0]["live_silver"], 3.0)

    def test_current_balances_combine_initial_values_and_ledger_deltas(self):
        initial = [
            {"currency_id": 1, "initial_amount": 100},
            {"metal_type_id": 1, "metal_name": "Or", "metal_category": "GOLD", "initial_amount": 5},
            {"metal_type_id": 6, "metal_name": "Argent", "metal_category": "SILVER", "initial_amount": 8},
        ]
        cursor = ScriptedCursor(responses=[initial])
        manager = SupplierManager(FakeDB(FakeConnection(cursor)))
        manager.get_supplier_history = lambda supplier_id: [
            {"money_delta": -30, "weight_delta": -2, "is_silver": False},
            {"money_delta": 0, "weight_delta": 1.5, "is_silver": True},
        ]
        balances = manager.get_supplier_current_balances(9)
        values = {row["code"]: row["balance"] for row in balances}
        self.assertEqual(values, {"DZD": 70.0, "OR": 3.0, "ARG": 9.5})

    def test_supplier_balance_returns_gold_and_money_for_compatibility(self):
        manager = SupplierManager(FakeDB())
        manager.get_supplier_current_balances = lambda supplier_id: [
            {"code": "ARG", "balance": 9},
            {"code": "OR", "balance": 2.75},
            {"code": "DZD", "balance": 400},
        ]
        self.assertEqual(manager.get_supplier_balance(1), (2.75, 400.0))


class SupplierSettlementTests(unittest.TestCase):
    def test_purchase_money_creates_credit_and_positive_vault_movement(self):
        cursor = ScriptedCursor(responses=[(1, 1.0), [], []], lastrowid=41)
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))
        result, _message = manager.process_multi_mode_settlement(
            7,
            {
                "items": [{"mode": "MONEY", "source_id": 1, "value": 125, "paid_value": 125}],
                "coffre_id": 2,
                "apply_to_coffre": True,
                "is_purchase": True,
            },
            3,
            artisan_compatibility=True,
        )
        self.assertTrue(result)
        supplier_params = cursor.executed[1][1]
        vault_params = cursor.executed[2][1]
        self.assertEqual(supplier_params[1], "PURCHASE_MONEY")
        self.assertEqual(supplier_params[7], 125.0)
        self.assertEqual(vault_params[2], 125.0)
        self.assertEqual(vault_params[3], "SUPPLIER_PURCHASE")

    def test_metal_payment_creates_weight_debit_and_negative_vault_movement(self):
        cursor = ScriptedCursor(responses=[(1, 1.0), {"base_metal_type_id": 2}, [], []], lastrowid=51)
        conn = FakeConnection(cursor)
        manager = SupplierManager(FakeDB(conn))
        result, _message = manager.process_multi_mode_settlement(
            7,
            {
                "items": [{"mode": "METAL", "source_id": 4, "source_name": "OR", "value": 4, "paid_value": 4}],
                "coffre_id": 2,
                "apply_to_coffre": True,
                "is_purchase": False,
            },
            3,
            artisan_compatibility=True,
        )
        self.assertTrue(result)
        supplier_params = cursor.executed[2][1]
        vault_params = cursor.executed[3][1]
        self.assertEqual(supplier_params[1], "PAYMENT_METAL")
        self.assertEqual(supplier_params[4], 2)
        self.assertEqual(supplier_params[8], 4.0)
        self.assertEqual(vault_params[2], -4.0)
        self.assertEqual(vault_params[3], "SUPPLIER_PAYMENT")


if __name__ == "__main__":
    unittest.main()
