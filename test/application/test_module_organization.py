from contextlib import ExitStack, contextmanager
import importlib
import os
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import MagicMock, patch

from flask import Flask

import database.base as database_base
import database.client_manager as client_module
import database.client_command_payments_manager as command_payments_module
import database.client_commands_manager as commands_module
import database.client_payment_manager as payment_module
import database.client_versement_items_manager as versement_items_module
import database.client_versement_payments_manager as versement_payments_module
import database.client_versements_manager as versements_module
import database.inventory_manager as inventory_module
import database.repair_manager as repair_module
import database.reports_manager as reports_module
import database.sales_manager.sale_reader as sale_reader_module
import database.statistics_manager as statistics_module
import database.supplier_manager as supplier_module
import database.treasury_manager as treasury_module
from web.routes.core import register_core_routes
from web.routes.operations import register_operation_routes
from web.routes.partners import register_partner_routes


@contextmanager
def isolated_app_module():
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
    previous = sys.modules.pop("app", None)
    try:
        with ExitStack() as stack:
            for module, name in targets:
                stack.enter_context(patch.object(module, name, return_value=MagicMock(name=name)))
            yield importlib.import_module("app")
    finally:
        sys.modules.pop("app", None)
        if previous is not None:
            sys.modules["app"] = previous


class CompatibilityAliasTests(unittest.TestCase):
    def test_legacy_root_imports_reference_the_organized_modules(self):
        aliases = [
            ("duckdns_updater", "services.duckdns"),
            ("permission_profiles", "permissions.profiles"),
            ("permissions_catalog", "permissions.catalog"),
            ("web_security", "web.security"),
        ]
        for legacy_name, organized_name in aliases:
            with self.subTest(legacy_name=legacy_name):
                legacy = importlib.import_module(legacy_name)
                organized = importlib.import_module(organized_name)
                self.assertIs(legacy, organized)

    def test_patching_a_legacy_service_entry_point_changes_the_organized_module(self):
        legacy = importlib.import_module("duckdns_updater")
        organized = importlib.import_module("services.duckdns")
        with patch.object(legacy, "detect_public_ip", return_value="203.0.113.10") as detector:
            self.assertEqual(organized.detect_public_ip(), "203.0.113.10")
        detector.assert_called_once_with()

    def test_table_aligned_versement_managers_keep_legacy_implementation(self):
        self.assertTrue(issubclass(
            versements_module.ClientVersementsManager,
            payment_module.ClientPaymentManager,
        ))
        self.assertTrue(issubclass(
            versement_items_module.ClientVersementItemsManager,
            versements_module.ClientVersementsManager,
        ))
        self.assertTrue(issubclass(
            versement_payments_module.ClientVersementPaymentsManager,
            versements_module.ClientVersementsManager,
        ))

    def test_table_aligned_command_managers_keep_shared_implementation(self):
        self.assertTrue(issubclass(
            command_payments_module.ClientCommandPaymentsManager,
            commands_module.ClientCommandsManager,
        ))

    def test_lab_data_manager_exposes_table_aligned_versement_accessors(self):
        from database import LabDataManager

        manager = LabDataManager(MagicMock())
        self.assertIsInstance(manager.client_versements, versements_module.ClientVersementsManager)
        self.assertIsInstance(
            manager.client_versement_items,
            versement_items_module.ClientVersementItemsManager,
        )
        self.assertIsInstance(
            manager.client_versement_payments,
            versement_payments_module.ClientVersementPaymentsManager,
        )
        self.assertIsInstance(manager.client_commands, commands_module.ClientCommandsManager)
        self.assertIsInstance(
            manager.client_command_payments,
            command_payments_module.ClientCommandPaymentsManager,
        )


class RoutePackageTests(unittest.TestCase):
    def test_route_registration_is_grouped_by_business_area(self):
        app = Flask("route-organization")
        api = SimpleNamespace()
        groups = {
            "web.routes.core": register_core_routes(app, api),
            "web.routes.partners": register_partner_routes(app, api),
            "web.routes.operations": register_operation_routes(app, api),
        }

        expected = {
            "web.routes.core": {"index", "api_v1_sales", "api_v1_inventory", "api_v1_gold_price_update"},
            "web.routes.partners": {"api_v1_clients", "api_v1_suppliers", "api_v1_payments"},
            "web.routes.operations": {"api_v1_expenses", "api_v1_repairs", "api_v1_report_daily", "api_v1_search"},
        }
        for module_name, handler_names in expected.items():
            with self.subTest(module_name=module_name):
                self.assertTrue(handler_names.issubset(groups[module_name]))
                for handler_name in handler_names:
                    self.assertEqual(groups[module_name][handler_name].__module__, module_name)

    def test_application_exports_the_registered_package_handlers(self):
        with isolated_app_module() as root_app:
            expected_modules = {
                "api_v1_sales": "web.routes.core",
                "api_v1_clients": "web.routes.partners",
                "api_v1_payments": "web.routes.partners",
                "api_v1_expenses": "web.routes.operations",
                "api_v1_search": "web.routes.operations",
            }
            for endpoint, module_name in expected_modules.items():
                with self.subTest(endpoint=endpoint):
                    handler = root_app.flask_app.view_functions[endpoint]
                    self.assertIs(getattr(root_app, endpoint), handler)
                    self.assertEqual(handler.__module__, module_name)

            methods_by_path = {
                rule.rule: rule.methods
                for rule in root_app.flask_app.url_map.iter_rules()
            }
            self.assertIn("POST", methods_by_path["/api/v1/market-price/gold"])
            self.assertIn("GET", methods_by_path["/api/v1/auth/check"])


class UiPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_public_ui_packages_export_classes_composed_from_moved_modules(self):
        from ui.auto_permissions import AutoPermissionController, AutoPermissionRegistry, set_permission_scope
        from ui.auto_permissions.binding import AutoPermissionBindingMixin
        from ui.auto_permissions.discovery import AutoPermissionDiscoveryMixin
        from ui.auto_permissions.registry import AutoPermissionRegistry as RegistryImplementation
        from ui.auto_permissions.support import set_permission_scope as scope_implementation
        from ui.main_window import MainWindow
        from ui.main_window.appearance import MainWindowAppearanceMixin
        from ui.main_window.background import MainWindowBackgroundMixin
        from ui.main_window.pages import MainWindowPagesMixin
        from ui.main_window.permissions import MainWindowPermissionsMixin

        for mixin in (
            MainWindowAppearanceMixin,
            MainWindowBackgroundMixin,
            MainWindowPagesMixin,
            MainWindowPermissionsMixin,
        ):
            self.assertIn(mixin, MainWindow.__mro__)
        for mixin in (AutoPermissionBindingMixin, AutoPermissionDiscoveryMixin):
            self.assertIn(mixin, AutoPermissionController.__mro__)
        self.assertIs(AutoPermissionRegistry, RegistryImplementation)
        self.assertIs(set_permission_scope, scope_implementation)

    def test_main_window_constructs_through_the_package_entry_point(self):
        from ui.main_window import MainWindow

        users = SimpleNamespace(get_user_permissions=lambda _user: [])
        manager = SimpleNamespace(users=users)
        current_user = {"id": 1, "username": "admin", "role": "Admin", "permissions": "[]"}
        with patch("ui.main_window.QTimer.singleShot"):
            window = MainWindow(manager, current_user)
        try:
            self.assertEqual(window.content_area.count(), 13)
            self.assertTrue(hasattr(window, "setup_duckdns_timer"))
            self.assertTrue(hasattr(window, "refresh_auto_permission_discovery_now"))
        finally:
            window._stop_background_workers()
            window.deleteLater()


if __name__ == "__main__":
    unittest.main()
