import datetime
from decimal import Decimal
from contextlib import ExitStack
import importlib
import json
import sys
import unittest
from unittest.mock import MagicMock, patch

import database.base as database_base
import database.client_manager as client_module
import database.client_payment_manager as payment_module
import database.inventory_manager as inventory_module
import database.repair_manager as repair_module
import database.reports_manager as reports_module
import database.sales_manager.sale_reader as sale_reader_module
import database.statistics_manager as statistics_module
import database.supplier_manager as supplier_module
import database.treasury_manager as treasury_module


def load_isolated_app_module():
    targets = [
        (database_base, "Database"),
        (client_module, "ClientManager"),
        (payment_module, "ClientPaymentManager"),
        (inventory_module, "InventoryManager"),
        (repair_module, "RepairManager"),
        (reports_module, "ReportsManager"),
        (sale_reader_module, "SaleReader"),
        (statistics_module, "StatisticsManager"),
        (supplier_module, "SupplierManager"),
        (treasury_module, "TreasuryManager"),
    ]
    with ExitStack() as stack:
        for module, name in targets:
            stack.enter_context(patch.object(module, name, return_value=MagicMock(name=name)))
        sys.modules.pop("app", None)
        return importlib.import_module("app")


root_app = load_isolated_app_module()


class AppHelperTests(unittest.TestCase):
    def test_language_normalization_and_deep_merge_support_localized_overrides(self):
        self.assertEqual(root_app._normalize_language("FR-fr"), "fr")
        self.assertEqual(root_app._normalize_language("ar_DZ"), "ar")
        self.assertIsNone(root_app._normalize_language("en"))
        self.assertEqual(
            root_app._deep_merge({"nav": {"home": "A", "sales": "B"}}, {"nav": {"sales": "C"}}),
            {"nav": {"home": "A", "sales": "C"}},
        )

    def test_translation_bundle_merges_selected_language_and_formats_keys(self):
        root_app._translation_bundle.cache_clear()
        with patch.object(
            root_app,
            "_load_language",
            side_effect=lambda lang: {
                "ar": {"welcome": "Hello {name}", "nested": {"base": "Base"}},
                "fr": {"nested": {"label": "Etiquette"}},
            }[lang],
        ):
            bundle = root_app._translation_bundle("fr")
            with root_app.flask_app.test_request_context("/"):
                root_app.g.lang = "ar"
                rendered = root_app._translate_key("welcome", name="Aya")
                missing = root_app._translate_key("unknown", default="Fallback")
        self.assertEqual(bundle["nested"], {"base": "Base", "label": "Etiquette"})
        self.assertEqual(rendered, "Hello Aya")
        self.assertEqual(missing, "Fallback")
        root_app._translation_bundle.cache_clear()

    def test_json_conversion_handles_business_scalar_and_collection_types(self):
        value = {
            "created": datetime.date(2026, 5, 25),
            "amount": Decimal("12.50"),
            "payload": b"gold",
            "ids": (1, Decimal("2.5")),
        }
        converted = root_app._to_jsonable(value)
        self.assertEqual(converted["created"], "2026-05-25")
        self.assertEqual(converted["amount"], 12.5)
        self.assertEqual(converted["payload"], "gold")
        self.assertEqual(converted["ids"], [1, 2.5])

    def test_request_argument_helpers_clamp_pages_parse_flags_and_complete_date_range(self):
        with root_app.flask_app.test_request_context(
            "/?page=0&per_page=999&enabled=YES&amount=bad&start_date=2026-05-01"
        ):
            self.assertEqual(root_app._page_args(), (1, 200, 0))
            self.assertTrue(root_app._bool_arg("enabled"))
            self.assertEqual(root_app._float_arg("amount", 7.5), 7.5)
            self.assertEqual(
                root_app._date_range_args(),
                ("2026-05-01", datetime.date.today().isoformat()),
            )

    def test_reference_rows_generates_allowlisted_query_and_optional_limit(self):
        with patch.object(root_app, "_fetch_rows", return_value=[{"id": 1}]) as fetch:
            self.assertEqual(root_app._reference_rows("invoice_notes", limit=3), [{"id": 1}])
            self.assertIsNone(root_app._reference_rows("not-a-table"))
        query, params = fetch.call_args.args
        self.assertIn("FROM InvoiceNotes", query)
        self.assertIn("LIMIT %s", query)
        self.assertEqual(params, [3])


class AuthenticatedApiTests(unittest.TestCase):
    def setUp(self):
        root_app.flask_app.config.update(TESTING=True)
        self.patchers = [
            patch.object(root_app, "web_password_configured", return_value=True),
            patch.object(root_app, "verify_web_password", return_value=True),
            patch.object(root_app, "login_is_rate_limited", return_value=False),
            patch.object(root_app, "clear_failed_logins"),
            patch.object(root_app, "record_failed_login"),
        ]
        self.web_configured, self.verify, self.rate_limit, self.clear, self.record = [
            patcher.start() for patcher in self.patchers
        ]
        self.client = root_app.flask_app.test_client()

    def tearDown(self):
        for patcher in reversed(self.patchers):
            patcher.stop()

    def test_api_rejects_missing_configuration_and_invalid_password(self):
        self.web_configured.return_value = False
        response = self.client.get("/api/v1/auth/check")
        self.assertEqual(response.status_code, 503)

        self.web_configured.return_value = True
        self.verify.return_value = False
        response = self.client.get("/api/v1/auth/check", environ_base={"REMOTE_ADDR": "10.0.0.8"})
        self.assertEqual(response.status_code, 401)
        self.record.assert_called_once_with("10.0.0.8")

    def test_api_rate_limit_precedes_verification(self):
        self.rate_limit.return_value = True
        response = self.client.get("/api/v1/auth/check")
        self.assertEqual(response.status_code, 429)
        self.verify.assert_not_called()

    def test_authenticated_request_clears_failures_sets_language_cookie_and_cors_headers(self):
        with patch.dict("os.environ", {"READ_API_ALLOWED_ORIGINS": "https://client.example"}):
            response = self.client.get(
                "/api/v1/auth/check?lang=fr",
                headers={"Origin": "https://client.example", root_app.WEB_PASSWORD_HEADER: "secret"},
            )
        self.assertEqual(response.status_code, 200)
        self.clear.assert_called_once()
        self.assertIn("goldshop_lang=fr", response.headers["Set-Cookie"])
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://client.example")
        self.assertEqual(response.headers["X-API-Mode"], "password-protected-read")

    def test_read_only_guard_blocks_non_allowed_write_and_options_is_available(self):
        blocked = self.client.put("/api/v1/clients")
        options = self.client.options("/api/v1/clients")
        self.assertEqual(blocked.status_code, 405)
        self.assertEqual(options.status_code, 204)

    def test_dashboard_clamps_days_and_returns_statistics(self):
        root_app.stats_manager.get_dashboard_metrics.return_value = {"cash": 10}
        root_app.stats_manager.get_sales_trend.return_value = ["sale"]
        root_app.stats_manager.get_purchases_trend.return_value = ["purchase"]
        root_app.stats_manager.get_active_alerts.return_value = ["alert"]
        response = self.client.get("/api/v1/dashboard?days=999")
        payload = response.get_json()
        self.assertEqual(payload["meta"]["days"], 365)
        self.assertEqual(payload["data"]["metrics"], {"cash": 10})
        root_app.stats_manager.get_sales_trend.assert_called_with(days=365)

    def test_inventory_endpoint_forwards_clamped_pagination_and_filters(self):
        root_app.inventory_manager.get_inventory_paginated.return_value = ([{"id": 1}], 450, 2.5)
        response = self.client.get(
            "/api/v1/inventory?page=2&per_page=999&show_zero_stock=true"
            "&category_id=4&sort_col=-2&sort_dir=ASC&min_weight=1.25"
        )
        payload = response.get_json()
        kwargs = root_app.inventory_manager.get_inventory_paginated.call_args.kwargs
        self.assertEqual(kwargs["limit"], 200)
        self.assertEqual(kwargs["offset"], 200)
        self.assertTrue(kwargs["show_zero_stock"])
        self.assertEqual(kwargs["category_id"], 4)
        self.assertEqual(kwargs["sort_col"], 0)
        self.assertEqual(kwargs["min_weight"], 1.25)
        self.assertTrue(payload["meta"]["has_more"])

    def test_gold_price_update_deduplicates_target_metals_and_can_skip_currency_update(self):
        reference = {"id": 1, "purity_value": 750, "metal_category": "GOLD"}
        targets = [{"id": 2}, {"id": 3}]
        root_app.inventory_manager.update_market_price_by_reference.return_value = 4
        with (
            patch.object(root_app, "_fetch_one", return_value=reference),
            patch.object(root_app, "_fetch_rows", return_value=targets),
        ):
            response = self.client.post(
                "/api/v1/market-price/gold",
                json={
                    "reference_metal_id": 1,
                    "new_price": 15000,
                    "target_metal_ids": [2, 2, 3],
                    "update_currency": "false",
                },
            )
        self.assertEqual(response.status_code, 200)
        root_app.inventory_manager.update_market_price_by_reference.assert_called_with(
            reference_purity=750.0,
            new_price=15000.0,
            target_metal_ids=[2, 3],
            currency_code=None,
        )
        self.assertFalse(response.get_json()["data"]["currency_updated"])
        self.assertEqual(response.headers["X-API-Mode"], "password-protected-write")

    def test_gold_price_update_rejects_invalid_payload_before_inventory_update(self):
        root_app.inventory_manager.update_market_price_by_reference.reset_mock()
        response = self.client.post(
            "/api/v1/market-price/gold",
            json={"reference_metal_id": 1, "new_price": -1, "target_metal_ids": []},
        )
        self.assertEqual(response.status_code, 400)
        root_app.inventory_manager.update_market_price_by_reference.assert_not_called()

    def test_reference_route_and_empty_search_return_stable_shapes(self):
        with patch.object(root_app, "_reference_rows", return_value=None):
            missing = self.client.get("/api/v1/references/missing")
        search = self.client.get("/api/v1/search?q=")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(
            search.get_json()["data"],
            {"clients": [], "inventory": [], "suppliers": [], "sales": []},
        )

    def test_report_monthly_clamps_calendar_arguments(self):
        root_app.reports_manager.get_monthly_summary.return_value = {"total": 10}
        response = self.client.get("/api/v1/reports/monthly?year=1900&month=15")
        self.assertEqual(response.status_code, 200)
        root_app.reports_manager.get_monthly_summary.assert_called_once_with(2000, 12)


if __name__ == "__main__":
    unittest.main()
