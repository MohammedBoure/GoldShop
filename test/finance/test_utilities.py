import unittest
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from database.currency_manager import CurrencyManager
from database.inventory_manager import InventoryManager
from database.market_rates_manager import MarketRatesManager
from database.supplier_transaction_manager import SupplierTransactionManager
from database.system_logger import active_user_id
from database.versement_operations import (
    CREDIT_CLIENT,
    FACTURE_VENTE,
    VERSEMENT_LIBRE,
    VERSEMENT_PRODUIT,
    attach_source_payment_to_operation,
    classify_payment_document_type,
    ensure_client_payment_receipt,
    ensure_versement_operation,
    format_client_payment_receipt_number,
    format_credit_client_receipt_number,
    format_versement_operation_number,
    normalize_client_payment_number,
)
from test.support import FakeConnection, FakeDB, ScriptedCursor


class VersementOperationTests(unittest.TestCase):
    def test_number_is_generated_with_stable_prefix_and_padding(self):
        self.assertEqual(format_versement_operation_number(42), "VRS-000042")

    def test_existing_number_is_preserved(self):
        self.assertEqual(format_versement_operation_number(42, " LEGACY-4 "), "LEGACY-4")

    def test_invalid_id_without_existing_number_is_empty(self):
        self.assertEqual(format_versement_operation_number("not-an-id"), "")

    def test_payment_document_classification_keeps_factures_and_credit_out_of_versements(self):
        self.assertEqual(classify_payment_document_type("FACTURE_VENTE", sale_id=8), FACTURE_VENTE)
        self.assertEqual(classify_payment_document_type("SALE", sale_id=8), FACTURE_VENTE)
        self.assertEqual(classify_payment_document_type("LEGACY_CLIENT_CREDIT", sale_id=8), CREDIT_CLIENT)
        self.assertEqual(
            classify_payment_document_type("ACOMPTE_PRODUIT", sale_id=8),
            VERSEMENT_PRODUIT,
        )
        self.assertEqual(classify_payment_document_type(VERSEMENT_LIBRE), VERSEMENT_LIBRE)

    def test_receipt_sequence_is_reserved_only_for_regular_versements(self):
        cursor = ScriptedCursor(responses=[None, {"receipt_sequence": 9}])

        self.assertEqual(ensure_client_payment_receipt(cursor, VERSEMENT_PRODUIT), (9, "VP-000009"))
        self.assertEqual(ensure_client_payment_receipt(cursor, FACTURE_VENTE), (None, ""))
        self.assertEqual(ensure_client_payment_receipt(cursor, CREDIT_CLIENT), (None, ""))
        self.assertEqual(len(cursor.executed), 2)

    def test_credit_receipt_format_uses_separate_prefix_without_vl_vp_sequence(self):
        self.assertEqual(format_client_payment_receipt_number(CREDIT_CLIENT, 7), "CC-000007")
        self.assertEqual(format_credit_client_receipt_number(fallback_id=12), "CC-000012")
        self.assertEqual(
            format_credit_client_receipt_number(receipt_number="VL-000099", fallback_id=12),
            "CC-000012",
        )

    def test_credit_normalization_does_not_fall_back_to_vrs_numbers(self):
        row = {
            "id": 42,
            "document_type": CREDIT_CLIENT,
            "versement_operation_id": 77,
            "operation_number": "VRS-000077",
        }

        self.assertEqual(normalize_client_payment_number(row)["operation_number"], "CC-000042")

    def test_explicit_operation_id_is_returned_without_queries(self):
        cursor = ScriptedCursor()
        self.assertEqual(ensure_versement_operation(cursor, 3, versement_operation_id=12), 12)
        self.assertEqual(cursor.executed, [])

    def test_existing_sale_operation_is_reused(self):
        cursor = ScriptedCursor(responses=[(19,)])
        self.assertEqual(ensure_versement_operation(cursor, 3, sale_id=8), 19)
        self.assertEqual(len(cursor.executed), 1)

    def test_new_sale_operation_is_created_and_numbered(self):
        cursor = ScriptedCursor(responses=[None], lastrowid=27)
        self.assertEqual(ensure_versement_operation(cursor, 3, sale_id=8), 27)
        self.assertEqual(cursor.executed[1][1], (3, 8, "PRODUCT"))
        self.assertEqual(cursor.executed[2][1], ("VRS-000027", 27))

    def test_facture_payment_does_not_create_versement_operation(self):
        cursor = ScriptedCursor()
        self.assertIsNone(ensure_versement_operation(cursor, 3, sale_id=8, payment_type=FACTURE_VENTE))
        self.assertEqual(cursor.executed, [])

    def test_credit_payment_does_not_create_versement_operation(self):
        cursor = ScriptedCursor()
        self.assertIsNone(
            ensure_versement_operation(
                cursor,
                3,
                sale_id=8,
                payment_type="PAIEMENT_FACTURE",
                sale_source_type="LEGACY_CLIENT_CREDIT",
            )
        )
        self.assertEqual(cursor.executed, [])

    def test_free_versement_creates_a_free_operation(self):
        cursor = ScriptedCursor(lastrowid=31)
        self.assertEqual(ensure_versement_operation(cursor, 5, payment_type="VERSEMENT_LIBRE"), 31)
        self.assertEqual(cursor.executed[0][1], (5, None, "FREE"))

    def test_source_payment_reuses_its_operation(self):
        cursor = ScriptedCursor(responses=[{"versement_operation_id": 66}])
        self.assertEqual(ensure_versement_operation(cursor, 5, source_payment_id=4), 66)

    def test_attach_source_payment_ignores_missing_ids(self):
        cursor = ScriptedCursor()
        attach_source_payment_to_operation(cursor, None, 1)
        attach_source_payment_to_operation(cursor, 1, None)
        self.assertEqual(cursor.executed, [])

    def test_attach_source_payment_updates_operation(self):
        cursor = ScriptedCursor()
        attach_source_payment_to_operation(cursor, 12, 15)
        self.assertEqual(cursor.executed[0][1], (15, 12))

    def test_non_versement_payment_without_source_does_not_create_operation(self):
        cursor = ScriptedCursor()
        self.assertIsNone(ensure_versement_operation(cursor, 5, payment_type="CARD"))
        self.assertEqual(cursor.executed, [])

    def test_operation_creation_failure_returns_none_without_escaping(self):
        cursor = ScriptedCursor(responses=[RuntimeError("insert failed")])
        self.assertIsNone(ensure_versement_operation(cursor, 5, payment_type="VERSEMENT_LIBRE"))


class CurrencyConversionTests(unittest.TestCase):
    def setUp(self):
        self.manager = object.__new__(CurrencyManager)

    def test_same_currency_returns_original_amount(self):
        self.assertEqual(self.manager.convert_amount(7.25, 1, 1), 7.25)

    def test_amount_is_converted_through_base_exchange_rates(self):
        currencies = {1: {"exchange_rate": 1}, 4: {"exchange_rate": 12000}}
        self.manager.get_currency_by_id = currencies.get
        self.assertEqual(self.manager.convert_amount(24000, 1, 4), 2.0)

    def test_missing_currency_or_zero_target_rate_returns_zero(self):
        self.manager.get_currency_by_id = lambda currency_id: None
        self.assertEqual(self.manager.convert_amount(1, 1, 2), 0.0)
        self.manager.get_currency_by_id = lambda currency_id: {"exchange_rate": 0 if currency_id == 2 else 1}
        self.assertEqual(self.manager.convert_amount(1, 1, 2), 0.0)


class InventoryCalculationTests(unittest.TestCase):
    def test_real_stock_condition_checks_weight_and_piece_remainders(self):
        condition = InventoryManager._real_stock_condition("stock")
        self.assertIn("stock.item_type = 'WEIGHT'", condition)
        self.assertIn("stock.remaining_weight", condition)
        self.assertIn("stock.item_type = 'PIECE'", condition)
        self.assertIn("stock.remaining_quantity", condition)

    def test_weight_item_fixed_margin_computes_cost_and_selling_price(self):
        cursor = ScriptedCursor(lastrowid=9)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        item_id = manager.add_item(
            "Ring", weight=2, metal_cost_per_gram=100, labor_cost_per_gram=20,
            profit_margin=10, margin_type="FIXED",
        )
        params = cursor.executed[0][1]
        self.assertEqual(item_id, 9)
        self.assertEqual(params[11], 240)
        self.assertEqual(params[15], 260)

    def test_regular_inventory_add_with_supplier_tag_does_not_post_supplier_debt(self):
        cursor = ScriptedCursor(lastrowid=12)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))

        self.assertEqual(manager.add_item("Stock only", supplier_id=7, weight=1), 12)

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("INSERT INTO Inventory", statements)
        self.assertNotIn("SupplierOperations", statements)
        self.assertNotIn("SupplierTransactions", statements)

    def test_weight_item_percentage_margin_computes_selling_price(self):
        cursor = ScriptedCursor(lastrowid=10)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        manager.add_item(
            "Chain", weight=2, metal_cost_per_gram=100, labor_cost_per_gram=20,
            profit_margin=25, margin_type="PERCENTAGE",
        )
        self.assertEqual(cursor.executed[0][1][15], 300)

    def test_piece_item_keeps_entered_cost_and_selling_price(self):
        cursor = ScriptedCursor(lastrowid=11)
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        manager.add_item("Watch", item_type="PIECE", total_cost=500, selling_price=750)
        params = cursor.executed[0][1]
        self.assertEqual(params[11], 500)
        self.assertEqual(params[15], 750)

    def test_weight_sale_marks_remaining_stock_partial(self):
        cursor = ScriptedCursor(responses=[("WEIGHT", 10, 1)])
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_remaining_stock(4, sold_weight=3.5))
        self.assertEqual(cursor.executed[1][1], (6.5, "Partially_Sold", 4))

    def test_piece_sale_marks_depleted_stock_sold(self):
        cursor = ScriptedCursor(responses=[("PIECE", None, 2)])
        manager = InventoryManager(FakeDB(FakeConnection(cursor)))
        self.assertTrue(manager.update_remaining_stock(4, sold_qty=2))
        self.assertEqual(cursor.executed[1][1], (0, "Sold", 4))

    def test_invalid_reference_price_update_is_rejected(self):
        manager = InventoryManager(FakeDB())
        self.assertEqual(manager.update_market_price_by_reference(0, 100, [1]), -1)
        self.assertEqual(manager.update_market_price_by_reference(750, 100, []), -1)


class MarketRateParsingTests(unittest.TestCase):
    def setUp(self):
        self.manager = MarketRatesManager(None)

    def test_clean_price_handles_symbols_commas_and_invalid_small_values(self):
        self.assertEqual(self.manager._clean_price("282,50 DA"), 282.5)
        self.assertEqual(self.manager._clean_price("1 EUR"), 0.0)
        self.assertEqual(self.manager._clean_price("none"), 0.0)

    def test_smart_parser_extracts_known_currencies_without_duplicates(self):
        soup = BeautifulSoup(
            "<table><tr><td>Euro</td><td>280</td><td>282</td></tr>"
            "<tr><td>Euro</td><td>200</td><td>201</td></tr>"
            "<tr><td>Dollar US</td><td>236</td><td>238</td></tr></table>",
            "html.parser",
        )
        rates = self.manager._smart_parse(soup)
        self.assertEqual([rate["currency_name"] for rate in rates], ["Euro", "Dollar US"])
        self.assertEqual(rates[0]["buy_price"], 280.0)
        self.assertEqual(rates[0]["sell_price"], 282.0)

    def test_single_online_price_applies_default_sell_margin(self):
        soup = BeautifulSoup("<div>Riyal Qatari 64</div>", "html.parser")
        rate = self.manager._smart_parse(soup)[0]
        self.assertEqual(rate["buy_price"], 62.0)
        self.assertEqual(rate["sell_price"], 64.0)

    def test_fetch_online_returns_first_valid_source_with_multiple_rates(self):
        response = Mock(
            status_code=200,
            text="<div>Euro 280 282</div><div>Dollar US 236 238</div>",
        )
        with patch("database.market_rates_manager.requests.get", return_value=response) as request_get:
            rates = self.manager.fetch_latest_rates_online()
        self.assertEqual([rate["currency_name"] for rate in rates], ["Euro", "Dollar US"])
        request_get.assert_called_once()

    def test_fetch_online_falls_back_to_configured_rates_when_sources_fail(self):
        with patch("database.market_rates_manager.requests.get", side_effect=OSError("offline")):
            rates = self.manager.fetch_latest_rates_online()
        self.assertEqual(
            [rate["currency_name"] for rate in rates],
            ["Euro", "Dollar US", "Riyal Qatari", "Dirham UAE"],
        )
        self.assertEqual(rates[0]["sell_price"], 282.0)

    def test_save_rates_removes_invalid_rows_and_bulk_inserts_current_values(self):
        cursor = ScriptedCursor()
        conn = FakeConnection(cursor)
        manager = MarketRatesManager(FakeDB(conn))
        rates = [{"currency_name": "Euro", "buy_price": 280, "sell_price": 282, "retrieved_at": "now"}]
        manager.save_rates_to_db(rates)
        self.assertIn("DELETE FROM BlackMarketRates", cursor.executed[0][0])
        self.assertEqual(cursor.executed[1][1], [("Euro", 280, 282, "now")])
        self.assertEqual(conn.commits, 1)

    def test_latest_rates_returns_ordered_query_results(self):
        rows = [{"currency_name": "Euro", "sell_price": 282}]
        cursor = ScriptedCursor(responses=[rows])
        manager = MarketRatesManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_latest_rates(), rows)
        self.assertIn("MAX(retrieved_at)", cursor.executed[0][0])


class SupplierTransactionFacadeTests(unittest.TestCase):
    def setUp(self):
        token = active_user_id.set(9)
        self.addCleanup(active_user_id.reset, token)
        self.facade = object.__new__(SupplierTransactionManager)
        self.facade.suppliers = Mock()
        self.facade.suppliers.process_multi_mode_settlement.return_value = (True, "ok")

    def test_legacy_purchase_without_treasury_evidence_is_rejected(self):
        result = self.facade.add_transaction(2, "PURCHASE", 100, 3, 1, 5, "purchase")
        self.assertFalse(result)
        self.facade.suppliers.process_multi_mode_settlement.assert_not_called()

    def test_legacy_payment_without_treasury_evidence_is_rejected(self):
        self.assertFalse(self.facade.add_transaction(2, "PAYMENT", 0, 3, 6, 0, "pay"))
        self.facade.suppliers.process_multi_mode_settlement.assert_not_called()

    def test_empty_transaction_is_rejected(self):
        self.assertFalse(self.facade.add_transaction(2, "PAYMENT", 0, 0, None, 0, "none"))


if __name__ == "__main__":
    unittest.main()
