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
        for manager in (
            root_app.sale_reader,
            root_app.payment_manager,
            root_app.inventory_manager,
            root_app.client_manager,
            root_app.supplier_manager,
            root_app.stats_manager,
            root_app.repair_manager,
            root_app.treasury_manager,
            root_app.reports_manager,
        ):
            manager.reset_mock(return_value=True, side_effect=True)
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

    def test_sales_routes_forward_filters_return_details_and_report_missing_sale(self):
        rows = [{"sale_id": 13, "payment_status": "Partial"}]
        root_app.sale_reader.get_excel_style_transactions_paginated.return_value = rows
        response = self.client.get(
            "/api/v1/sales?page=2&per_page=999&search=Aya&debt_status=WITH_DEBT"
            "&payment_type=FACTURE&start_date=2026-05-01&end_date=2026-05-20"
        )
        payload = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["data"], rows)
        self.assertEqual(payload["meta"]["per_page"], 200)
        self.assertEqual(payload["meta"]["returned"], 1)
        root_app.sale_reader.get_excel_style_transactions_paginated.assert_called_once_with(
            search_text="Aya",
            debt_status="WITH_DEBT",
            payment_type="FACTURE",
            start_date="2026-05-01",
            end_date="2026-05-20",
            limit=200,
            offset=200,
            source_filter="ALL",
        )

        root_app.sale_reader.get_sale_details.return_value = {"id": 13, "items": [{"id": 2}]}
        detail = self.client.get("/api/v1/sales/13")
        self.assertEqual(detail.get_json()["data"]["items"][0]["id"], 2)
        root_app.sale_reader.get_sale_details.assert_called_once_with(13)

        root_app.sale_reader.get_sale_details.return_value = None
        missing = self.client.get("/api/v1/sales/999")
        self.assertEqual(missing.status_code, 404)
        self.assertFalse(missing.get_json()["success"])

    def test_sales_routes_forward_legacy_credit_source_filter(self):
        root_app.sale_reader.get_excel_style_transactions_paginated.return_value = []

        self.client.get("/api/v1/sales?source_filter=LEGACY_CLIENT_CREDIT")

        root_app.sale_reader.get_excel_style_transactions_paginated.assert_called_once_with(
            search_text="",
            debt_status="ALL",
            payment_type="ALL",
            start_date=None,
            end_date=None,
            limit=30,
            offset=0,
            source_filter="LEGACY_CLIENT_CREDIT",
        )

    def test_legacy_sales_route_forwards_source_filter(self):
        root_app.sale_reader.get_excel_style_transactions_paginated.return_value = []

        response = self.client.get("/api/sales?source_filter=NORMAL")

        self.assertEqual(response.status_code, 200)
        root_app.sale_reader.get_excel_style_transactions_paginated.assert_called_once_with(
            search_text="",
            debt_status="ALL",
            payment_type="ALL",
            start_date=None,
            end_date=None,
            limit=30,
            offset=0,
            source_filter="NORMAL",
        )

    def test_client_routes_cover_listing_balances_payments_and_unpaid_sales(self):
        root_app.client_manager.get_clients_paginated.return_value = [{"id": 7, "name": "Aya"}]
        with patch.object(root_app, "_fetch_one", return_value={"total": 41}) as fetch_one:
            listing = self.client.get("/api/v1/clients?page=2&per_page=999&search=Aya")
        listing_payload = listing.get_json()
        self.assertEqual(listing_payload["data"][0]["name"], "Aya")
        self.assertEqual(listing_payload["meta"]["total"], 41)
        root_app.client_manager.get_clients_paginated.assert_called_once_with(
            search_text="Aya", limit=200, offset=200
        )
        self.assertEqual(fetch_one.call_args.args[1], ["%Aya%", "%Aya%"])

        root_app.client_manager.get_client_by_id.return_value = {"id": 7, "name": "Aya"}
        root_app.client_manager.get_client_current_balances.return_value = [{"name": "DZD", "balance": 90}]
        root_app.payment_manager.get_payments_by_client.return_value = [{"id": 21, "amount": 10}]
        root_app.sale_reader.get_unpaid_items_for_client.return_value = [{"sale_id": 4}]
        self.assertEqual(self.client.get("/api/v1/clients/7").get_json()["data"]["name"], "Aya")
        self.assertEqual(self.client.get("/api/v1/clients/7/balances").get_json()["data"][0]["balance"], 90)
        self.assertEqual(self.client.get("/api/v1/clients/7/payments").get_json()["data"][0]["id"], 21)
        self.assertEqual(self.client.get("/api/v1/clients/7/unpaid-sales").get_json()["data"][0]["sale_id"], 4)

        with (
            patch.object(root_app, "_fetch_rows", return_value=[{"id": 14, "client_id": 7}]) as fetch_rows,
            patch.object(root_app, "_fetch_one", return_value={"total": 1}),
        ):
            sales = self.client.get("/api/v1/clients/7/sales?page=1&per_page=10")
        self.assertEqual(sales.get_json()["data"][0]["id"], 14)
        self.assertEqual(fetch_rows.call_args.args[1], (7, 10, 0))

    def test_client_subresources_return_404_before_child_lookups(self):
        root_app.client_manager.get_client_by_id.return_value = None
        for path in (
            "/api/v1/clients/404",
            "/api/v1/clients/404/balances",
            "/api/v1/clients/404/payments",
            "/api/v1/clients/404/unpaid-sales",
            "/api/v1/clients/404/sales",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
        root_app.client_manager.get_client_current_balances.assert_not_called()
        root_app.payment_manager.get_payments_by_client.assert_not_called()
        root_app.sale_reader.get_unpaid_items_for_client.assert_not_called()

    def test_supplier_routes_filter_page_return_balances_history_and_missing_resource(self):
        root_app.supplier_manager.get_all_suppliers.return_value = [
            {"id": 1, "name": "Atelier Ali", "phone": "100"},
            {"id": 2, "name": "Ali Or", "phone": "200"},
            {"id": 3, "name": "Samir", "phone": "300"},
        ]
        listing = self.client.get("/api/v1/suppliers?search=ali&page=2&per_page=1")
        self.assertEqual(listing.get_json()["data"], [{"id": 2, "name": "Ali Or", "phone": "200"}])
        self.assertEqual(listing.get_json()["meta"]["total"], 2)

        root_app.supplier_manager.get_supplier_current_balances.return_value = [{"code": "OR", "balance": 2.5}]
        root_app.supplier_manager.get_supplier_history.return_value = [{"type": "PAYMENT_CASH"}]
        with patch.object(root_app, "_fetch_one", side_effect=[{"id": 2, "name": "Ali"}, {"id": 2}, {"id": 2}]):
            detail = self.client.get("/api/v1/suppliers/2")
            balances = self.client.get("/api/v1/suppliers/2/balances")
            history = self.client.get(
                "/api/v1/suppliers/2/history?start_date=2026-05-01&end_date=2026-05-25"
            )
        self.assertEqual(detail.get_json()["data"]["name"], "Ali")
        self.assertEqual(balances.get_json()["data"][0]["code"], "OR")
        self.assertEqual(history.get_json()["meta"]["total"], 1)
        root_app.supplier_manager.get_supplier_history.assert_called_once_with(
            2, start_date="2026-05-01", end_date="2026-05-25"
        )

        with patch.object(root_app, "_fetch_one", return_value=None):
            self.assertEqual(self.client.get("/api/v1/suppliers/88").status_code, 404)
            self.assertEqual(self.client.get("/api/v1/suppliers/88/balances").status_code, 404)
            self.assertEqual(self.client.get("/api/v1/suppliers/88/history").status_code, 404)

    def test_payments_route_builds_filtered_paginated_read_query_and_ignores_bad_id(self):
        with (
            patch.object(root_app, "_fetch_one", return_value={"total": 225}) as fetch_one,
            patch.object(root_app, "_fetch_rows", return_value=[{"id": 31, "operation_number": "VRS-000031"}]) as fetch_rows,
        ):
            response = self.client.get(
                "/api/v1/payments?page=2&per_page=999&search=Aya&client_id=bad&sale_id=9"
                "&payment_type=VERSEMENT_LIBRE&start_date=2026-05-01&end_date=2026-05-25"
            )
        payload = response.get_json()
        self.assertEqual(payload["data"][0]["operation_number"], "VRS-000031")
        self.assertEqual(payload["meta"]["per_page"], 200)
        count_params = fetch_one.call_args.args[1]
        self.assertEqual(
            count_params,
            ["%Aya%", "%Aya%", "%Aya%", 9, "VERSEMENT_LIBRE", "2026-05-01", "2026-05-25"],
        )
        self.assertEqual(fetch_rows.call_args.args[1][-2:], [200, 200])

    def test_expenses_route_forwards_filters_and_clamps_pagination(self):
        with (
            patch.object(root_app, "_fetch_one", return_value={"total": 4}) as fetch_one,
            patch.object(root_app, "_fetch_rows", return_value=[{"id": 5, "expense_type": "OPERATIONAL"}]) as fetch_rows,
        ):
            response = self.client.get(
                "/api/v1/expenses?page=0&per_page=999&start_date=2026-05-01&end_date=2026-05-25"
                "&expense_type=OPERATIONAL&category_id=bad&location_id=2&currency_id=1&search=loyer"
            )
        payload = response.get_json()
        self.assertEqual(payload["data"][0]["id"], 5)
        self.assertEqual(payload["meta"]["page"], 1)
        self.assertEqual(
            fetch_one.call_args.args[1],
            ["2026-05-01", "2026-05-25", "OPERATIONAL", 2, 1, "%loyer%", "%loyer%", "%loyer%"],
        )
        self.assertEqual(fetch_rows.call_args.args[1][-2:], [200, 0])

    def test_repairs_routes_forward_range_status_return_stats_and_missing_repair(self):
        root_app.repair_manager.get_repairs_count.return_value = 450
        root_app.repair_manager.get_all_repairs.return_value = [{"id": 4, "status": "Ready"}]
        response = self.client.get(
            "/api/v1/repairs?page=2&per_page=999&status=Ready"
            "&start_date=2026-05-01&end_date=2026-05-25"
        )
        self.assertTrue(response.get_json()["meta"]["has_more"])
        root_app.repair_manager.get_repairs_count.assert_called_once_with(
            status_filter="Ready", start_date="2026-05-01", end_date="2026-05-25"
        )
        root_app.repair_manager.get_all_repairs.assert_called_once_with(
            status_filter="Ready", start_date="2026-05-01", end_date="2026-05-25",
            limit=200, offset=200
        )

        root_app.repair_manager.get_repair_by_id.return_value = {"id": 4, "status": "Ready"}
        root_app.repair_manager.get_repair_statistics.return_value = {"total_revenue": 100}
        self.assertEqual(self.client.get("/api/v1/repairs/4").get_json()["data"]["id"], 4)
        stats = self.client.get("/api/v1/repairs/stats?start_date=2026-05-01&end_date=2026-05-25")
        self.assertEqual(stats.get_json()["data"]["total_revenue"], 100)
        root_app.repair_manager.get_repair_statistics.assert_called_once_with(
            start_date="2026-05-01", end_date="2026-05-25"
        )
        root_app.repair_manager.get_repair_by_id.return_value = None
        self.assertEqual(self.client.get("/api/v1/repairs/404").status_code, 404)

    def test_treasury_routes_cover_locations_balances_and_filtered_transactions(self):
        root_app.treasury_manager.get_all_locations.return_value = [{"id": 2, "type": "REGISTER"}]
        root_app.treasury_manager.get_all_balances.return_value = [{"location_id": 2, "balance": 90}]
        locations = self.client.get("/api/v1/treasury/locations?type=REGISTER&include_inactive=true")
        balances = self.client.get("/api/v1/treasury/balances")
        self.assertEqual(locations.get_json()["meta"]["total"], 1)
        self.assertEqual(balances.get_json()["data"][0]["balance"], 90)
        root_app.treasury_manager.get_all_locations.assert_called_once_with(
            type_filter="REGISTER", only_active=False
        )

        with (
            patch.object(root_app, "_fetch_one", return_value={"total": 300}) as fetch_one,
            patch.object(root_app, "_fetch_rows", return_value=[{"id": 1, "amount": -25}]) as fetch_rows,
        ):
            transactions = self.client.get(
                "/api/v1/treasury/transactions?page=2&per_page=999&location_id=2&currency_id=1"
                "&transaction_type=EXPENSE&start_date=2026-05-01&end_date=2026-05-25"
            )
        self.assertEqual(transactions.get_json()["data"][0]["amount"], -25)
        self.assertEqual(
            fetch_one.call_args.args[1],
            [2, 1, "EXPENSE", "2026-05-01", "2026-05-25"],
        )
        self.assertEqual(fetch_rows.call_args.args[1][-2:], [200, 200])

    def test_daily_and_range_reports_forward_dates_and_return_payload(self):
        root_app.reports_manager.get_daily_summary.return_value = {"sales_total": 30}
        root_app.reports_manager.get_custom_range_summary.return_value = {"sales_total": 75}
        daily = self.client.get("/api/v1/reports/daily?date=2026-05-24")
        range_response = self.client.get("/api/v1/reports/range?start_date=2026-05-01")
        self.assertEqual(daily.get_json()["data"]["sales_total"], 30)
        self.assertEqual(daily.get_json()["meta"]["date"], "2026-05-24")
        self.assertEqual(range_response.get_json()["data"]["sales_total"], 75)
        root_app.reports_manager.get_daily_summary.assert_called_once_with("2026-05-24")
        root_app.reports_manager.get_custom_range_summary.assert_called_once_with("2026-05-01", "2026-05-01")

    def test_search_returns_all_business_result_groups_and_clamps_limit(self):
        result_sets = [
            [{"id": 1, "name": "Aya"}],
            [{"id": 2, "name": "Bague"}],
            [{"id": 3, "name": "Atelier Aya"}],
            [{"id": 4, "client_name": "Aya"}],
        ]
        with patch.object(root_app, "_fetch_rows", side_effect=result_sets) as fetch_rows:
            response = self.client.get("/api/v1/search?q=Aya&limit=999")
        payload = response.get_json()
        self.assertEqual(payload["data"]["clients"][0]["name"], "Aya")
        self.assertEqual(payload["data"]["inventory"][0]["name"], "Bague")
        self.assertEqual(payload["data"]["suppliers"][0]["id"], 3)
        self.assertEqual(payload["data"]["sales"][0]["id"], 4)
        self.assertEqual(payload["meta"], {"q": "Aya", "limit": 50})
        self.assertEqual(fetch_rows.call_count, 4)
        for call in fetch_rows.call_args_list:
            self.assertEqual(call.args[1], ("%Aya%", "%Aya%", 50))

    def test_business_api_failures_return_safe_json_errors(self):
        cases = [
            ("/api/v1/sales", root_app.sale_reader.get_excel_style_transactions_paginated),
            ("/api/v1/clients", root_app.client_manager.get_clients_paginated),
            ("/api/v1/suppliers", root_app.supplier_manager.get_all_suppliers),
            ("/api/v1/repairs", root_app.repair_manager.get_repairs_count),
            ("/api/v1/treasury/locations", root_app.treasury_manager.get_all_locations),
            ("/api/v1/treasury/balances", root_app.treasury_manager.get_all_balances),
            ("/api/v1/reports/daily", root_app.reports_manager.get_daily_summary),
        ]
        for path, method in cases:
            with self.subTest(path=path):
                method.side_effect = RuntimeError("manager unavailable")
                response = self.client.get(path)
                self.assertEqual(response.status_code, 500)
                self.assertFalse(response.get_json()["success"])
                self.assertIn("error", response.get_json())
                method.reset_mock(side_effect=True)

        for path in ("/api/v1/payments", "/api/v1/expenses", "/api/v1/treasury/transactions"):
            with self.subTest(path=path), patch.object(root_app, "_fetch_one", side_effect=RuntimeError("db unavailable")):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 500)
                self.assertFalse(response.get_json()["success"])
        with patch.object(root_app, "_fetch_rows", side_effect=RuntimeError("db unavailable")):
            self.assertEqual(self.client.get("/api/v1/search?q=Aya").status_code, 500)

    def test_primary_html_pages_render_expected_templates_without_api_authentication(self):
        pages = {
            "/sales": "sales.html",
            "/versements": "versements.html",
            "/inventory": "inventory.html",
            "/finance": "finance.html",
        }
        with patch.object(root_app, "render_template", side_effect=lambda name: f"rendered:{name}") as render:
            for path, template in pages.items():
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.get_data(as_text=True), f"rendered:{template}")
        self.assertEqual([call.args[0] for call in render.call_args_list], list(pages.values()))
        self.verify.assert_not_called()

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

    def test_runtime_force_logout_broadcasts_command_and_schedules_local_exit(self):
        command = {
            "id": "cmd-1",
            "url": root_app.DEFAULT_FORCE_LOGOUT_URL,
        }
        with (
            patch.object(root_app, "create_force_logout_command", return_value=command) as create_command,
            patch.object(root_app, "execute_force_logout_command") as execute_command,
        ):
            response = self.client.post(
                "/api/v1/runtime/force-logout",
                environ_base={"REMOTE_ADDR": "10.0.0.5"},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["data"]["command_id"], "cmd-1")
        self.assertEqual(payload["data"]["target"], "all_running_devices")
        self.assertEqual(response.headers["X-API-Mode"], "password-protected-write")
        create_command.assert_called_once_with(
            root_app.db,
            url=root_app.DEFAULT_FORCE_LOGOUT_URL,
            issued_by="10.0.0.5",
        )
        execute_command.assert_called_once_with(command, exit_delay_seconds=0.5)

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
