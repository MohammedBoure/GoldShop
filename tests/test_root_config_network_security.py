import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import config
import duckdns_updater
import permission_profiles
import permissions_catalog
import web_security


class RootConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.json"
        self.original_path = config.CONFIG_FILE
        config.CONFIG_FILE = self.config_path

    def tearDown(self):
        config.CONFIG_FILE = self.original_path
        self.temp_dir.cleanup()

    def test_merge_dict_preserves_nested_defaults_and_does_not_mutate_input(self):
        defaults = {"display": {"font": "Tahoma", "size": 12}, "mode": "default"}
        merged = config._merge_dict(defaults, {"display": {"size": 18}, "mode": "compact"})
        self.assertEqual(merged, {"display": {"font": "Tahoma", "size": 18}, "mode": "compact"})
        self.assertEqual(defaults["display"]["size"], 12)

    def test_missing_config_file_is_created_with_defaults(self):
        loaded = config.load_full_config()
        self.assertTrue(self.config_path.exists())
        self.assertEqual(loaded["print_settings"]["default"]["page_width_pixels"], 576)
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertIn("print_settings", saved)

    def test_invalid_json_uses_fresh_default_copy(self):
        self.config_path.write_text("{bad-json", encoding="utf-8")
        with self.assertLogs("config", level="ERROR"):
            first = config.load_full_config()
        first["languages"]["fr"] = "modified"
        with self.assertLogs("config", level="ERROR"):
            second = config.load_full_config()
        self.assertNotIn("fr", second["languages"])

    def test_partial_print_configuration_is_deeply_merged(self):
        self.config_path.write_text(
            json.dumps(
                {
                    "languages": {"fr": "Francais"},
                    "print_settings": {"default": {"margin": 77}},
                }
            ),
            encoding="utf-8",
        )
        languages, settings = config.load_config()
        self.assertEqual(languages, {"fr": "Francais"})
        self.assertEqual(settings["default"]["margin"], 77)
        self.assertEqual(settings["default"]["page_width_pixels"], 576)
        self.assertIn("compact", settings)

    def test_reload_config_replaces_exported_settings(self):
        old_languages, old_settings = config.languages, config.print_settings
        try:
            with patch.object(config, "load_config", return_value=({"ar": "Arabic"}, {"compact": {}})):
                config.reload_config()
            self.assertEqual(config.languages, {"ar": "Arabic"})
            self.assertEqual(config.print_settings, {"compact": {}})
        finally:
            config.languages, config.print_settings = old_languages, old_settings


class ExtendedDuckDnsTests(unittest.TestCase):
    def _response(self, status_code, text, reason=""):
        response = Mock()
        response.status_code = status_code
        response.text = text
        response.reason = reason
        response.ok = 200 <= status_code < 300
        response.raise_for_status.return_value = None
        return response

    def test_clean_domains_deduplicates_urls_and_removes_invalid_characters(self):
        cleaned = duckdns_updater.clean_domains(
            "https://Shop.duckdns.org/update, shop, bad*!name.duckdns.org, --SECOND--.duckdns.org"
        )
        self.assertEqual(cleaned, "shop,badname,second")

    def test_normalization_clamps_interval_and_returns_independent_defaults(self):
        first = duckdns_updater.normalize_duckdns_config({"interval_minutes": 1, "enabled": 1})
        second = duckdns_updater.normalize_duckdns_config({"interval_minutes": "bad"})
        self.assertEqual(first["interval_minutes"], 5.0)
        self.assertEqual(second["interval_minutes"], 30.0)
        first["last_ip"] = "changed"
        self.assertEqual(duckdns_updater.default_duckdns_config()["last_ip"], "")

    @patch("duckdns_updater.requests.get")
    def test_detect_public_ip_validates_address_returned_by_service(self, request_get):
        request_get.return_value = self._response(200, "203.0.113.9")
        self.assertEqual(duckdns_updater.detect_public_ip(timeout=4), "203.0.113.9")
        request_get.assert_called_once_with(duckdns_updater.PUBLIC_IP_URL, timeout=4)

        request_get.return_value = self._response(200, "not-an-ip")
        with self.assertRaises(ValueError):
            duckdns_updater.detect_public_ip()

    def test_disabled_and_missing_credentials_fail_before_public_ip_lookup(self):
        with patch("duckdns_updater.detect_public_ip") as detect:
            disabled = duckdns_updater.update_duckdns_record({"enabled": False})
            missing_domain = duckdns_updater.update_duckdns_record({"enabled": True, "token": "x"})
            missing_token = duckdns_updater.update_duckdns_record({"enabled": True, "domain": "shop"})
        self.assertEqual(disabled["status"], "disabled")
        self.assertEqual(missing_domain["status"], "missing_domain")
        self.assertEqual(missing_token["status"], "missing_token")
        detect.assert_not_called()

    @patch("duckdns_updater.detect_public_ip", side_effect=RuntimeError("offline"))
    def test_ip_detection_failure_keeps_previous_address(self, _detect):
        result = duckdns_updater.update_duckdns_record(
            {"enabled": True, "domain": "shop", "token": "secret", "last_ip": "1.2.3.4"}
        )
        self.assertEqual(result["status"], "ip_detection_error")
        self.assertEqual(result["ip"], "1.2.3.4")
        self.assertIn("offline", result["message"])

    @patch("duckdns_updater.time.sleep")
    @patch("duckdns_updater.detect_public_ip", return_value="203.0.113.9")
    @patch("duckdns_updater.requests.get", side_effect=duckdns_updater.requests.RequestException("down"))
    def test_network_errors_retry_then_report_detected_ip(self, request_get, _detect, sleep):
        result = duckdns_updater.update_duckdns_record(
            {"enabled": True, "domain": "shop", "token": "secret"},
            max_attempts=2,
        )
        self.assertEqual(result["status"], "network_error")
        self.assertEqual(result["detected_ip"], "203.0.113.9")
        self.assertEqual(request_get.call_count, 2)
        sleep.assert_called_once_with(duckdns_updater.RETRY_DELAY_SECONDS)


class WebSecurityCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "config.json"
        self.path.write_text("first", encoding="utf-8")
        self.old_stamp = web_security._CACHED_STAMP
        self.old_access = web_security._CACHED_WEB_ACCESS
        web_security._CACHED_STAMP = None
        web_security._CACHED_WEB_ACCESS = {}

    def tearDown(self):
        web_security._CACHED_STAMP = self.old_stamp
        web_security._CACHED_WEB_ACCESS = self.old_access
        self.temp_dir.cleanup()

    def test_load_web_access_caches_file_stamp_and_returns_copies(self):
        with (
            patch.object(web_security, "get_config_path", return_value=self.path),
            patch.object(
                web_security,
                "load_full_config",
                side_effect=[{"web_access": {"password_hash": "one"}}, {"web_access": {"password_hash": "two"}}],
            ) as loader,
        ):
            first = web_security._load_web_access()
            first["password_hash"] = "mutated"
            second = web_security._load_web_access()
            self.path.write_text("second-longer-value", encoding="utf-8")
            third = web_security._load_web_access()
        self.assertEqual(second["password_hash"], "one")
        self.assertEqual(third["password_hash"], "two")
        self.assertEqual(loader.call_count, 2)

    def test_non_string_password_never_reaches_hash_verifier(self):
        with (
            patch.object(web_security, "_load_web_access", return_value={"password_hash": "hash"}),
            patch.object(web_security, "check_password_hash") as checker,
        ):
            self.assertFalse(web_security.verify_web_password(None))
        checker.assert_not_called()


class RuntimePermissionCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.registry = Path(self.temp_dir.name) / "auto_permissions.json"
        self.env = patch.dict(
            os.environ,
            {permissions_catalog.AUTO_PERMISSIONS_ENV: str(self.registry)},
        )
        self.env.start()
        permissions_catalog.invalidate_permission_catalog_cache()

    def tearDown(self):
        permissions_catalog.invalidate_permission_catalog_cache()
        self.env.stop()
        self.temp_dir.cleanup()

    def test_legacy_table_column_creates_container_and_group_under_static_parent(self):
        self.registry.write_text(
            json.dumps(
                {
                    "permissions": [
                        {
                            "key": "auto.auto.clients.container.table.column.balance",
                            "parent_key": "auto.auto.clients.container.table",
                            "container_parent_key": "tab_clients",
                            "parent_label": "Soldes",
                            "label": "Balance",
                            "record_type": "table_column",
                            "permission_target": True,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        items = permissions_catalog.load_auto_permission_items()
        keys = {item["key"] for item in items}
        self.assertIn("auto.clients.container.table.column.balance", keys)
        self.assertIn("auto.clients.container.table", keys)

        tree = permissions_catalog.get_permission_tree()
        table_node = permissions_catalog.find_permission_node(tree, "auto.clients.container.table")
        columns = table_node["children"][0]["children"]
        self.assertEqual(columns[0]["key"], "auto.clients.container.table.column.balance")

    def test_static_permission_keys_are_not_duplicated_by_runtime_registry(self):
        self.registry.write_text(
            json.dumps(
                {
                    "permissions": [
                        {
                            "key": "act_sup_manage",
                            "parent_key": "tab_suppliers",
                            "label": "Duplicate",
                            "permission_target": True,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.assertEqual(permissions_catalog.load_auto_permission_items(), [])


class PermissionProfileNormalizationTests(unittest.TestCase):
    def test_string_permissions_are_decoded_deduplicated_and_invalid_strings_are_empty(self):
        self.assertEqual(
            permission_profiles._normalise_permissions('["nav_sales", "nav_sales", ""]'),
            ["nav_sales"],
        )
        self.assertEqual(permission_profiles._normalise_permissions("{invalid"), [])

    def test_slugify_has_stable_fallback_for_symbol_only_names(self):
        self.assertEqual(permission_profiles._slugify("Audit Manager"), "audit_manager")
        self.assertEqual(permission_profiles._slugify("***"), "profile")


if __name__ == "__main__":
    unittest.main()
