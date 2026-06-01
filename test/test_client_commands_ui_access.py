import unittest
from types import SimpleNamespace

from permissions.catalog import get_static_permission_keys
from permissions.profiles import get_permission_profile, resolve_profile_permissions
from ui.ui_customization import DEFAULT_SIDEBAR_GROUPS, DEFAULT_SIDEBAR_ITEMS


class ClientCommandsUiAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_sidebar_catalog_exposes_client_commands_page(self):
        commands_item = next(
            item for item in DEFAULT_SIDEBAR_ITEMS
            if item["key"] == "nav_client_commands"
        )

        self.assertEqual(commands_item["page_id"], 12)
        self.assertIn(
            "nav_client_commands",
            DEFAULT_SIDEBAR_GROUPS[0]["items"],
        )

    def test_permission_catalog_and_sales_profiles_include_client_commands(self):
        static_keys = set(get_static_permission_keys())
        for key in (
            "nav_client_commands",
            "client_command_view",
            "client_command_create",
            "client_command_payment",
            "client_command_update",
            "client_command_inventory",
            "client_command_cancel",
        ):
            self.assertIn(key, static_keys)

        sales_permissions = set(resolve_profile_permissions(get_permission_profile("sales_counter")))
        self.assertIn("nav_client_commands", sales_permissions)
        self.assertIn("client_command_create", sales_permissions)
        self.assertIn("client_command_payment", sales_permissions)

    def test_client_commands_view_and_editor_build_with_manager_services(self):
        from ui.widgets.client_commands.client_commands_view import (
            ClientCommandEditorDialog,
            ClientCommandsView,
        )

        manager = SimpleNamespace(
            client_commands=SimpleNamespace(get_commands=lambda **_kwargs: []),
            clients=SimpleNamespace(get_all_clients=lambda: [{"id": 7, "name": "Client A"}]),
            categories=SimpleNamespace(get_all_categories=lambda: [{"id": 2, "name": "Bagues"}]),
            metal_types=SimpleNamespace(get_all_metal_types=lambda: [{"id": 1, "name": "Or 18K"}]),
            storage_locations=SimpleNamespace(get_all_locations=lambda: [{"id": 3, "name": "Vitrine"}]),
            suppliers=SimpleNamespace(get_all_suppliers=lambda: [{"id": 4, "name": "Atelier"}]),
        )

        view = ClientCommandsView(manager)
        try:
            self.assertEqual(view.table.columnCount(), 12)
            dialog = ClientCommandEditorDialog(manager)
            try:
                dialog.client_combo.setCurrentIndex(1)
                dialog.product_name.setText("Bague speciale")
                dialog.total_amount.setValue(25000)
                payload = dialog.get_payload()
                self.assertEqual(payload["client_id"], 7)
                self.assertEqual(payload["product_name"], "Bague speciale")
                self.assertEqual(payload["total_amount"], 25000)
            finally:
                dialog.deleteLater()
        finally:
            view.deleteLater()


if __name__ == "__main__":
    unittest.main()
