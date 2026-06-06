import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import permission_profiles
import permissions_catalog
import web_security


def reset_permission_catalog_state():
    invalidator = getattr(permissions_catalog, "invalidate_permission_catalog_cache", None)
    if invalidator:
        invalidator()


class WebPasswordTests(unittest.TestCase):
    def setUp(self):
        web_security._FAILED_ATTEMPTS.clear()

    def tearDown(self):
        web_security._FAILED_ATTEMPTS.clear()

    def test_configuration_detection_handles_missing_or_present_hash(self):
        self.assertFalse(web_security.web_password_configured({}))
        self.assertFalse(web_security.web_password_configured({"web_access": {"password_hash": "  "}}))
        self.assertTrue(web_security.web_password_configured({"web_access": {"password_hash": "hash"}}))

    def test_set_password_hashes_and_verifies_password(self):
        config = {}
        web_security.set_web_password(config, "secure-password")
        self.assertNotEqual(config["web_access"]["password_hash"], "secure-password")
        with patch.object(web_security, "_load_web_access", return_value=config["web_access"]):
            self.assertTrue(web_security.verify_web_password("secure-password"))
            self.assertFalse(web_security.verify_web_password("wrong-password"))

    def test_short_password_is_rejected(self):
        with self.assertRaises(ValueError):
            web_security.set_web_password({}, "short")

    def test_clear_password_removes_stored_hash(self):
        config = {"web_access": {"password_hash": "hash", "enabled": True}}
        web_security.clear_web_password(config)
        self.assertNotIn("password_hash", config["web_access"])
        self.assertTrue(config["web_access"]["enabled"])

    def test_missing_or_invalid_password_hash_never_authenticates(self):
        with patch.object(web_security, "_load_web_access", return_value={}):
            self.assertFalse(web_security.verify_web_password("secret"))
        with patch.object(web_security, "_load_web_access", return_value={"password_hash": "not-a-valid-hash"}):
            self.assertFalse(web_security.verify_web_password("secret"))

    @patch("web_security.time.monotonic", return_value=1000)
    def test_five_recent_failures_trigger_rate_limit(self, _clock):
        for _index in range(5):
            web_security.record_failed_login("host")
        self.assertTrue(web_security.login_is_rate_limited("host"))
        web_security.clear_failed_logins("host")
        self.assertFalse(web_security.login_is_rate_limited("host"))

    def test_expired_failures_do_not_trigger_rate_limit(self):
        with patch("web_security.time.monotonic", return_value=100):
            for _index in range(5):
                web_security.record_failed_login("host")
        with patch("web_security.time.monotonic", return_value=100 + web_security._ATTEMPT_WINDOW_SECONDS + 1):
            self.assertFalse(web_security.login_is_rate_limited("host"))


class PermissionCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.registry = Path(self.temp_dir.name) / "auto_permissions.json"
        self.env_patch = patch.dict(
            os.environ,
            {permissions_catalog.AUTO_PERMISSIONS_ENV: str(self.registry)},
        )
        self.env_patch.start()
        reset_permission_catalog_state()

    def tearDown(self):
        self.env_patch.stop()
        reset_permission_catalog_state()
        self.temp_dir.cleanup()

    def test_static_catalog_contains_partner_management_permissions(self):
        keys = permissions_catalog.get_static_permission_keys()
        self.assertIn("nav_partners", keys)
        self.assertIn("tab_suppliers", keys)
        self.assertIn("act_sup_manage", keys)
        self.assertIn("act_sup_legacy_import", keys)
        self.assertIn("act_sup_legacy_publish", keys)
        self.assertIn("act_sup_legacy_override", keys)
        for key in (
            "client_credit_create",
            "client_credit_update",
            "client_credit_publish",
            "supplier_operation_create",
            "supplier_payment_post",
            "supplier_statement_view",
            "supplier_statement_export",
            "supplier_import_stage",
            "supplier_import_publish",
            "supplier_reconciliation_override",
            "supplier_operation_reverse",
            "supplier_credit_create",
            "supplier_credit_update",
            "supplier_credit_publish",
            "legacy_credit_reverse",
        ):
            self.assertIn(key, keys)

    def test_static_catalog_contains_account_menu_permissions(self):
        keys = permissions_catalog.get_static_permission_keys()
        self.assertIn("footer_account", keys)
        self.assertIn("act_account_switch", keys)
        self.assertIn("act_account_logout", keys)

        expanded = permissions_catalog.expand_permission_keys(["act_account_switch"])
        self.assertIn("footer_account", expanded)
        self.assertIn("act_account_switch", expanded)

    def test_static_catalog_contains_metal_piece_finance_permissions(self):
        keys = permissions_catalog.get_static_permission_keys()
        self.assertIn("nav_finance", keys)
        self.assertIn("tab_metal_pieces", keys)
        self.assertIn("act_metal_piece_manage", keys)

        expanded = permissions_catalog.expand_permission_keys(["act_metal_piece_manage"])
        self.assertIn("nav_finance", expanded)
        self.assertIn("tab_metal_pieces", expanded)
        self.assertIn("act_metal_piece_manage", expanded)

    def test_static_catalog_contains_versement_workflow_permissions(self):
        keys = permissions_catalog.get_static_permission_keys()
        for key in (
            "nav_versement",
            "versement_view",
            "act_versement_add",
            "act_versement_print",
            "act_versement_create_facture",
            "act_versement_reverse_payment",
            "act_versement_regularise_facture",
            "act_versement_withdraw_free",
        ):
            self.assertIn(key, keys)
            self.assertIsNotNone(permissions_catalog.find_permission_node(
                permissions_catalog.get_permission_tree(),
                key,
            ))

        expanded = permissions_catalog.expand_permission_keys(["act_versement_reverse_payment"])
        self.assertIn("nav_versement", expanded)
        self.assertIn("act_versement_reverse_payment", expanded)

    def test_expand_permission_keys_adds_required_parent_access(self):
        expanded = permissions_catalog.expand_permission_keys(["act_sup_manage"])
        self.assertIn("nav_partners", expanded)
        self.assertIn("tab_suppliers", expanded)
        self.assertIn("act_sup_manage", expanded)
        self.assertLess(expanded.index("nav_partners"), expanded.index("act_sup_manage"))

    def test_admin_profile_resolves_legacy_credit_permissions(self):
        profile = permission_profiles.get_permission_profile("admin_full")
        permissions = permission_profiles.resolve_profile_permissions(profile)
        for key in (
            "client_credit_create",
            "client_credit_update",
            "client_credit_publish",
            "supplier_credit_create",
            "supplier_credit_update",
            "supplier_credit_publish",
            "legacy_credit_reverse",
        ):
            self.assertIn(key, permissions)

    def test_runtime_permission_is_attached_to_its_static_parent(self):
        self.registry.write_text(
            json.dumps(
                {
                    "permissions": {
                        "auto.action": {
                            "key": "auto.action",
                            "label": "Export",
                            "parent_key": "tab_suppliers",
                            "permission_target": True,
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        reset_permission_catalog_state()
        tree = permissions_catalog.get_permission_tree()
        supplier_node = permissions_catalog.find_permission_node(tree, "tab_suppliers")
        all_keys = permissions_catalog.flatten_permission_keys(supplier_node["children"])
        self.assertIn("auto.action", all_keys)

    def test_invalid_runtime_permission_without_parent_is_ignored(self):
        self.registry.write_text(
            json.dumps(
                {
                    "permissions": [{
                        "key": "auto.button",
                        "permission_target": True,
                    }]
                }
            ),
            encoding="utf-8",
        )
        reset_permission_catalog_state()
        self.assertEqual(permissions_catalog.load_auto_permission_items(), [])


class PermissionProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.profile_path = Path(self.temp_dir.name) / "profiles.json"
        self.env_patch = patch.dict(
            os.environ,
            {permission_profiles.PERMISSION_PROFILES_ENV: str(self.profile_path)},
        )
        self.env_patch.start()
        reset_permission_catalog_state()

    def tearDown(self):
        self.env_patch.stop()
        reset_permission_catalog_state()
        self.temp_dir.cleanup()

    def test_system_profiles_are_always_loaded(self):
        ids = [profile["id"] for profile in permission_profiles.load_permission_profiles()]
        self.assertIn("admin_full", ids)
        self.assertIn("sales_counter", ids)

    def test_custom_profile_is_saved_slugged_and_parent_permissions_are_expanded(self):
        profile = permission_profiles.save_permission_profile("Supplier Clerk", ["act_sup_manage", "act_sup_manage"])
        self.assertEqual(profile["id"], "supplier_clerk")
        self.assertIn("nav_partners", profile["permissions"])
        self.assertIn("tab_suppliers", profile["permissions"])
        loaded = permission_profiles.get_permission_profile("supplier_clerk")
        self.assertEqual(loaded["name"], "Supplier Clerk")

    def test_custom_profile_can_be_deleted(self):
        permission_profiles.save_permission_profile("Temporary", ["nav_dashboard"])
        permission_profiles.delete_permission_profile("temporary")
        self.assertIsNone(permission_profiles.get_permission_profile("temporary"))

    def test_system_profile_cannot_be_overwritten_or_deleted(self):
        with self.assertRaises(ValueError):
            permission_profiles.save_permission_profile("Admin", [], profile_id="admin_full")
        with self.assertRaises(ValueError):
            permission_profiles.delete_permission_profile("admin_full")

    def test_full_admin_profile_resolves_all_known_permissions(self):
        permissions = permission_profiles.resolve_profile_permissions(
            permission_profiles.get_permission_profile("admin_full")
        )
        self.assertIn("act_sup_manage", permissions)
        self.assertIn("dashboard_view", permissions)

    def test_backoffice_manager_profile_can_manage_metal_pieces(self):
        permissions = permission_profiles.resolve_profile_permissions(
            permission_profiles.get_permission_profile("backoffice_manager")
        )
        self.assertIn("tab_metal_pieces", permissions)
        self.assertIn("act_metal_piece_manage", permissions)

    def test_sales_profiles_resolve_versement_workflow_permissions(self):
        counter_permissions = permission_profiles.resolve_profile_permissions(
            permission_profiles.get_permission_profile("sales_counter")
        )
        self.assertIn("versement_view", counter_permissions)
        self.assertIn("act_versement_add", counter_permissions)
        self.assertIn("act_versement_print", counter_permissions)
        self.assertIn("act_versement_create_facture", counter_permissions)
        self.assertNotIn("act_versement_reverse_payment", counter_permissions)
        self.assertNotIn("act_versement_regularise_facture", counter_permissions)
        self.assertNotIn("act_versement_withdraw_free", counter_permissions)

        supervisor_permissions = permission_profiles.resolve_profile_permissions(
            permission_profiles.get_permission_profile("sales_supervisor")
        )
        self.assertIn("act_versement_reverse_payment", supervisor_permissions)
        self.assertIn("act_versement_regularise_facture", supervisor_permissions)
        self.assertIn("act_versement_withdraw_free", supervisor_permissions)

    def test_malformed_custom_profile_file_is_ignored(self):
        self.profile_path.write_text("{invalid", encoding="utf-8")
        profiles = permission_profiles.load_permission_profiles()
        self.assertTrue(all(profile["system"] for profile in profiles))


if __name__ == "__main__":
    unittest.main()
