import unittest
from types import SimpleNamespace
from unittest.mock import patch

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
            ClientCommandPaymentDialog,
            ClientCommandsView,
        )
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog, QPushButton

        manager = SimpleNamespace(
            client_commands=SimpleNamespace(get_commands=lambda **_kwargs: []),
            clients=SimpleNamespace(
                get_all_clients=lambda: [{"id": 7, "name": "Client A", "phone": "0550"}],
                get_client_by_id=lambda client_id: {"id": client_id, "name": "Client A", "phone": "0550"},
            ),
            client_payments=SimpleNamespace(get_available_free_versements=lambda _client_id: []),
            categories=SimpleNamespace(get_all_categories=lambda: [{"id": 2, "name": "Bagues"}]),
            metal_types=SimpleNamespace(get_all_metal_types=lambda: [{"id": 1, "name": "Or 18K"}]),
            storage_locations=SimpleNamespace(get_all_locations=lambda: [{"id": 3, "name": "Vitrine"}]),
            treasury=SimpleNamespace(get_all_locations=lambda only_active=True: [{"id": 5, "name": "Caisse"}]),
            suppliers=SimpleNamespace(
                get_all_suppliers=lambda: [{"id": 4, "name": "Atelier", "phone": "021"}],
                get_supplier_by_id=lambda supplier_id: {"id": supplier_id, "name": "Atelier", "phone": "021"},
            ),
        )

        view = ClientCommandsView(manager)
        try:
            self.assertEqual(view.table.columnCount(), 12)
            self.assertEqual(view.btn_new.property("permission_key"), "client_command_create")
            self.assertEqual(view.btn_new.property("ui_element_type"), "action")
            self.assertEqual(view.btn_payment.property("permission_key"), "client_command_payment")
            self.assertEqual(view.btn_inventory.property("permission_key"), "client_command_inventory")

            scoped = view._bind_dialog(QDialog(view), "client_command_view", "Details commande client")
            try:
                self.assertEqual(scoped.property("permission_scope_key"), "client_command_view")
                self.assertEqual(scoped.property("permission_scope_label"), "Details commande client")
            finally:
                scoped.deleteLater()

            dialog = ClientCommandEditorDialog(manager)
            try:
                self.assertEqual(dialog.btn_save.property("permission_key"), "client_command_create")
                self.assertEqual(dialog.btn_save.property("ui_element_type"), "action")
                self.assertEqual(dialog.tabs.count(), 4)
                self.assertEqual(dialog.btn_keyboard.toolTip(), "Clavier")
                self.assertEqual(dialog.btn_keyboard.focusPolicy(), Qt.NoFocus)
                self.assertGreaterEqual(dialog.btn_select_client.minimumHeight(), 48)
                self.assertGreaterEqual(dialog.btn_select_supplier.minimumHeight(), 48)
                self.assertTrue(dialog.btn_next.isEnabled())
                dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
                self.assertFalse(dialog.btn_next.isEnabled())
                numpad_buttons = [
                    button
                    for button in dialog.findChildren(QPushButton)
                    if button.toolTip() == "Pave numerique"
                ]
                self.assertGreaterEqual(len(numpad_buttons), 8)
                with patch(
                    "ui.widgets.client_commands.client_commands_view.ClientSelectionDialog"
                ) as selection_dialog:
                    selection_dialog.return_value.exec.return_value = QDialog.Accepted
                    selection_dialog.return_value.selected_client_id = 7
                    dialog._open_client_selection()
                self.assertEqual(dialog.client_combo.currentData(), 7)
                self.assertIn("Client A", dialog.client_display.text())
                with patch(
                    "ui.widgets.client_commands.client_commands_view.SupplierSelectionDialog"
                ) as selection_dialog:
                    selection_dialog.return_value.exec.return_value = QDialog.Accepted
                    selection_dialog.return_value.get_selected_supplier_id.return_value = 4
                    dialog._open_supplier_selection()
                self.assertEqual(dialog.supplier_combo.currentData(), 4)
                self.assertIn("Atelier", dialog.supplier_display.text())
                self.assertFalse(hasattr(dialog, "barcode"))
                self.assertFalse(hasattr(dialog, "location_combo"))
                self.assertFalse(hasattr(dialog, "image_url"))
                self.assertFalse(hasattr(dialog, "item_type"))
                dialog.product_name.setText("Bague speciale")
                dialog.weight.setValue(1.25)
                dialog.selling_price.setValue(25000)
                payload = dialog.get_payload()
                self.assertEqual(payload["client_id"], 7)
                self.assertEqual(payload["product_name"], "Bague speciale")
                self.assertEqual(payload["total_amount"], 25000)
                self.assertIsNone(payload["barcode"])
                self.assertEqual(payload["item_type"], "WEIGHT")
                self.assertEqual(payload["quantity"], 1)
                self.assertIsNone(payload["location_id"])
                self.assertEqual(payload["supplier_id"], 4)
                self.assertIsNone(payload["image_url"])
                self.assertIn("metal_cost_per_gram", payload)
                self.assertIn("labor_cost_per_gram", payload)
                self.assertIn("margin_type", payload)
            finally:
                dialog.deleteLater()

            edit_dialog = ClientCommandEditorDialog(
                manager,
                command={
                    "client_id": 7,
                    "product_name": "Bague speciale",
                    "item_type": "WEIGHT",
                    "weight": 1.25,
                    "quantity": 1,
                    "total_amount": 25000,
                    "status": "PENDING",
                },
            )
            try:
                self.assertEqual(edit_dialog.btn_save.property("permission_key"), "client_command_update")
            finally:
                edit_dialog.deleteLater()

            payment_dialog = ClientCommandPaymentDialog(
                manager,
                {"client_id": 7, "total_amount": 25000, "paid_amount": 10000},
            )
            try:
                self.assertEqual(payment_dialog.btn_save.property("permission_key"), "client_command_payment")
                self.assertEqual(payment_dialog.btn_save.property("ui_element_type"), "action")
            finally:
                payment_dialog.deleteLater()
        finally:
            view.deleteLater()

    def test_client_command_editor_builds_initial_payment_payloads(self):
        from ui.widgets.client_commands.client_commands_view import ClientCommandEditorDialog

        manager = SimpleNamespace(
            clients=SimpleNamespace(get_all_clients=lambda: [{"id": 7, "name": "Client A"}]),
            client_payments=SimpleNamespace(get_available_free_versements=lambda _client_id: [{
                "id": 12,
                "display_number": "V-000012",
                "remaining_amount": 9000,
            }]),
            categories=SimpleNamespace(get_all_categories=lambda: []),
            metal_types=SimpleNamespace(get_all_metal_types=lambda: []),
            storage_locations=SimpleNamespace(get_all_locations=lambda: []),
            treasury=SimpleNamespace(get_all_locations=lambda only_active=True: [{"id": 5, "name": "Caisse"}]),
            suppliers=SimpleNamespace(get_all_suppliers=lambda: []),
        )

        dialog = ClientCommandEditorDialog(manager)
        try:
            dialog._set_selected_client(7, "Client A")
            dialog.product_name.setText("Commande test")
            dialog.weight.setValue(1.0)
            dialog.selling_price.setValue(10000)
            dialog.initial_payment.setValue(5000)

            dialog.payment_method.setCurrentIndex(dialog.payment_method.findData("CASH"))
            dialog.payment_location.setCurrentIndex(1)
            cash_payload = dialog.get_payload()
            self.assertEqual(cash_payload["cash_transaction"]["location_id"], 5)

            dialog.payment_method.setCurrentIndex(dialog.payment_method.findData("VERSEMENT_LIBRE"))
            dialog.source_free.setCurrentIndex(1)
            free_payload = dialog.get_payload()
            self.assertEqual(free_payload["source_free_versement_id"], 12)
            self.assertEqual(free_payload["source_amount_to_use"], 5000)
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
