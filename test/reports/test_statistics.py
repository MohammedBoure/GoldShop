import unittest

from database.statistics_manager import StatisticsManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class EquivalentWeightTests(unittest.TestCase):
    def test_gold_weights_are_normalized_to_750(self):
        items = [
            {"weight": 10, "purity_value": 750},
            {"weight": 4, "purity_value": 875},
        ]
        self.assertEqual(StatisticsManager._calculate_equivalent_weight(items, 750), 14.667)

    def test_silver_weights_are_normalized_to_925(self):
        items = [
            {"weight": 10, "purity_value": 925},
            {"weight": 3, "purity_value": 800},
        ]
        self.assertEqual(StatisticsManager._calculate_equivalent_weight(items, 925), 12.595)

    def test_invalid_reference_purity_returns_zero(self):
        self.assertEqual(StatisticsManager._calculate_equivalent_weight([{"weight": 10, "purity_value": 750}], 0), 0.0)

    def test_missing_or_zero_purity_does_not_contribute(self):
        items = [{"weight": 10}, {"weight": 5, "purity_value": 0}, {"weight": None, "purity_value": 750}]
        self.assertEqual(StatisticsManager._calculate_equivalent_weight(items, 750), 0.0)


class DashboardMetricsTests(unittest.TestCase):
    def test_metrics_include_equivalent_inventory_and_supplier_debts(self):
        cursor = ScriptedCursor(
            responses=[
                [{"name": "Or 750", "weight": 10, "purity_value": 750}, {"name": "Or 875", "weight": 2, "purity_value": 875}],
                [{"name": "Argent 925", "weight": 7, "purity_value": 925}],
                [{"name": "Coffre (OR)", "weight": 4}],
                [{"name": "Coffre (ARG)", "weight": 5}],
                {"balance": 2500},
                {"debts": 130},
                {"total_debt": 500},
                {"total_debt": 6},
                {"total_debt": 2},
            ]
        )
        manager = StatisticsManager(FakeDB(FakeConnection(cursor)))
        metrics = manager.get_dashboard_metrics()
        self.assertEqual(metrics["gold_inventory_equivalent_750"], 12.333)
        self.assertEqual(metrics["silver_inventory_equivalent_925"], 7.0)
        self.assertEqual(metrics["total_cash_dzd"], 2500.0)
        self.assertEqual(metrics["client_debts"], 130.0)
        self.assertEqual(metrics["supplier_debts"], 500.0)
        self.assertEqual(metrics["supplier_debts_gold"], 6.0)
        self.assertEqual(metrics["supplier_debts_silver"], 2.0)

    def test_inventory_queries_require_remaining_real_stock(self):
        cursor = ScriptedCursor(responses=[[], [], [], [], {"balance": 0}, {"debts": 0}, {"total_debt": 0}, {"total_debt": 0}, {"total_debt": 0}])
        StatisticsManager(FakeDB(FakeConnection(cursor))).get_dashboard_metrics()
        gold_query = cursor.executed[0][0]
        silver_query = cursor.executed[1][0]
        for query in (gold_query, silver_query):
            self.assertIn("remaining_weight", query)
            self.assertIn("remaining_quantity", query)

    def test_database_failure_preserves_safe_default_metrics(self):
        class BrokenDB:
            def get_db_connection(self):
                raise RuntimeError("offline")

        with self.assertLogs(level="ERROR"):
            metrics = StatisticsManager(BrokenDB()).get_dashboard_metrics()
        self.assertEqual(metrics["gold_inventory_by_karat"], [])
        self.assertEqual(metrics["gold_inventory_equivalent_750"], 0.0)
        self.assertEqual(metrics["supplier_debts_gold"], 0.0)

    def test_sales_trend_passes_requested_day_window(self):
        cursor = ScriptedCursor(responses=[[{"date": "2026-01-01", "daily_value": 44}]])
        manager = StatisticsManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_sales_trend(12)[0]["daily_value"], 44)
        self.assertEqual(cursor.executed[0][1], (12,))
        self.assertIn("COALESCE(source_type, 'NORMAL') = 'NORMAL'", cursor.executed[0][0])

    def test_purchase_trend_passes_requested_day_window(self):
        cursor = ScriptedCursor(responses=[[{"date": "2026-01-01", "daily_cost": 33}]])
        manager = StatisticsManager(FakeDB(FakeConnection(cursor)))
        self.assertEqual(manager.get_purchases_trend(9)[0]["daily_cost"], 33)
        self.assertEqual(cursor.executed[0][1], (9,))
        self.assertIn("LEFT JOIN SupplierOperations so", cursor.executed[0][0])
        self.assertIn("COALESCE(so.source_kind, 'MANUAL') <> 'SUPPLIER_CREDIT'", cursor.executed[0][0])
        self.assertIn("so.operation_type = 'GOODS_RECEIPT'", cursor.executed[0][0])

    def test_active_alerts_formats_dormant_items(self):
        cursor = ScriptedCursor(
            responses=[
                [{"id": 1, "Details": "Stock Epuise", "Val": 0}],
                [{"id": 2, "Details": "Invendu", "Val": 190}],
            ]
        )
        manager = StatisticsManager(FakeDB(FakeConnection(cursor)))
        alerts = manager.get_active_alerts()
        self.assertEqual(alerts[1]["Details"], "Depuis 190 jours")
        self.assertEqual(alerts[1]["Val"], "Dormant")


if __name__ == "__main__":
    unittest.main()
