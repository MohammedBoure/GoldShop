import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMessageBox, QPushButton, QWidget

from database import active_user_id
from ui.main_window import MainWindow
from ui.widgets.settings.users_view import (
    PermissionProfileDialog,
    PermissionsTreeDialog,
    UsersManagementView,
)


PERMISSION_TREE = [
    {
        "key": "nav_sales",
        "label": "Sales",
        "children": [
            {"key": "sales_view", "label": "View sales"},
            {"key": "act_pos_discount", "label": "Discount", "auto": True},
        ],
    },
    {
        "key": "nav_settings",
        "label": "Settings",
        "children": [
            {"key": "act_users_manage", "label": "Manage users"},
        ],
    },
]

PROFILES = [
    {
        "id": "cashier",
        "name": "Cashier",
        "description": "Sales access",
        "system": True,
        "permissions": ["nav_sales", "sales_view"],
    },
    {
        "id": "security",
        "name": "Security",
        "description": "User management",
        "system": False,
        "permissions": ["nav_settings", "act_users_manage"],
    },
]


class InMemoryUsers:
    def __init__(self):
        self.user = None

    def add_user(self, username, _password, full_name, role, permissions=None):
        self.user = {
            "id": 42,
            "username": username,
            "full_name": full_name,
            "role": role,
            "is_active": True,
            "permissions": permissions or "[]",
        }
        return self.user["id"]

    def get_all_users(self):
        return [self.user] if self.user else []

    def get_user_permissions(self, user):
        return json.loads(user.get("permissions", "[]"))

    def update_permissions(self, user_id, permissions):
        if self.user and self.user["id"] == user_id:
            self.user["permissions"] = permissions
        return True


class UsersManagementViewUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.users = MagicMock()
        self.users.get_all_users.return_value = []
        self.manager = SimpleNamespace(users=self.users)
        patches = [
            patch("ui.widgets.settings.users_view.defer_initial_load"),
            patch("ui.widgets.settings.users_view.get_permission_tree", return_value=PERMISSION_TREE),
            patch(
                "ui.widgets.settings.users_view.get_auto_permissions_registry_path",
                return_value=Path("__missing_permissions_registry__.json"),
            ),
            patch(
                "ui.widgets.settings.users_view.load_permission_profiles",
                side_effect=lambda: [dict(profile) for profile in PROFILES],
            ),
            patch(
                "ui.widgets.settings.users_view.resolve_profile_permissions",
                side_effect=lambda profile: list(profile.get("permissions", [])),
            ),
        ]
        for active_patch in patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)
        self.view = UsersManagementView(self.manager)
        self.addCleanup(self.view.deleteLater)

    def _permission_item(self, key, parent=None):
        parent = parent or self.view.tree_perms
        for index in range(parent.childCount() if hasattr(parent, "childCount") else parent.topLevelItemCount()):
            item = parent.child(index) if hasattr(parent, "child") else parent.topLevelItem(index)
            if item.data(0, Qt.UserRole) == key:
                return item
            found = self._permission_item(key, item)
            if found:
                return found
        return None

    def _select_profile(self, profile_id):
        index = self.view.cmb_permission_profile.findData(profile_id)
        self.assertGreaterEqual(index, 0)
        self.view.cmb_permission_profile.setCurrentIndex(index)

    def test_initial_view_builds_permission_tree_and_profiles(self):
        self.assertEqual(self.view.tree_perms.topLevelItemCount(), 2)
        self.assertEqual(self.view.cmb_permission_profile.count(), 2)
        self.assertEqual(self.view.lbl_perm_count.text(), "0/5 selections")
        self.assertIn("Profil systeme", self.view.lbl_profile_description.text())
        self.assertFalse(self.view.btn_delete_profile.isEnabled())
        self.assertGreaterEqual(self.view.btn_form_keyboard.minimumHeight(), 48)
        self.assertGreaterEqual(self.view.btn_perm_search_keyboard.minimumHeight(), 48)
        self.assertEqual(self.view.inp_password.echoMode(), QLineEdit.Password)
        self.view.btn_toggle_user_password.click()
        self.assertEqual(self.view.inp_password.echoMode(), QLineEdit.Normal)

    def test_loading_and_selecting_user_populates_editor_and_permissions(self):
        self.users.get_all_users.return_value = [
            {
                "id": 8,
                "username": "clerk",
                "full_name": "Counter Clerk",
                "role": "Manager",
                "is_active": False,
                "permissions": '["nav_sales", "sales_view"]',
            }
        ]

        self.view.load_users()
        self.assertEqual(self.view.table.rowCount(), 1)
        self.assertEqual(self.view.lbl_user_count.text(), "1 utilisateur")
        self.assertEqual(self.view.table.item(0, 3).text(), "Inactif")

        self.view.table.setCurrentCell(0, 0)
        self.view.on_table_click()
        self.assertEqual(self.view.current_edit_id, 8)
        self.assertEqual(self.view.inp_username.text(), "clerk")
        self.assertEqual(self.view.combo_role.currentText(), "Manager")
        self.assertFalse(self.view.chk_active.isChecked())
        self.assertEqual(
            set(json.loads(self.view.get_selected_permissions())),
            {"nav_sales", "sales_view"},
        )

    def test_creating_user_sends_form_data_and_selected_permissions(self):
        self.view.inp_username.setText("  clerk  ")
        self.view.inp_fullname.setText("Counter Clerk")
        self.view.inp_password.setText("secret")
        self.view.combo_role.setCurrentText("Sales")
        self.view.set_permissions_from_json('["nav_sales", "sales_view"]')

        with patch(
            "ui.widgets.settings.users_view.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            self.view.save_user()

        self.users.add_user.assert_called_once_with(
            "clerk",
            "secret",
            "Counter Clerk",
            "Sales",
            permissions='["nav_sales", "sales_view"]',
        )
        question.assert_called_once()
        self.users.update_user.assert_not_called()
        self.assertEqual(self.view.inp_username.text(), "")
        self.assertEqual(self.view.get_selected_permissions(), "[]")

    def test_creation_requires_username_and_password(self):
        with patch("ui.widgets.settings.users_view.QMessageBox.warning") as warning:
            self.view.save_user()
            self.view.inp_username.setText("clerk")
            self.view.save_user()

        self.assertEqual(warning.call_count, 2)
        self.users.add_user.assert_not_called()

    def test_editing_user_updates_permissions_and_only_changes_non_empty_password(self):
        self.view.current_edit_id = 9
        self.view.inp_username.setText("existing")
        self.view.inp_fullname.setText("New Name")
        self.view.combo_role.setCurrentText("Admin")
        self.view.chk_active.setChecked(False)
        self.view.set_permissions_from_json('["nav_settings", "act_users_manage"]')

        with patch(
            "ui.widgets.settings.users_view.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            self.view.save_user()

        self.users.update_user.assert_called_once_with(9, "New Name", "Admin", False)
        self.users.update_permissions.assert_called_once_with(
            9, '["nav_settings", "act_users_manage"]'
        )
        question.assert_called_once()
        self.users.change_password.assert_not_called()
        self.users.add_user.assert_not_called()

        self.view.current_edit_id = 9
        self.view.inp_username.setText("existing")
        self.view.inp_password.setText("replacement")
        self.view.save_user()
        self.users.change_password.assert_called_once_with(9, "replacement")

    def test_sensitive_permission_changes_require_confirmation_before_save(self):
        self.view.current_edit_id = 9
        self.view._current_permissions_json = "[]"
        self.view.inp_username.setText("existing")
        self.view.inp_fullname.setText("Security Admin")
        self.view.combo_role.setCurrentText("Admin")
        self.view.chk_active.setChecked(True)
        self.view.set_permissions_from_json('["nav_settings", "act_users_manage"]')

        with patch(
            "ui.widgets.settings.users_view.QMessageBox.question",
            return_value=QMessageBox.No,
        ) as question:
            self.view.save_user()

        question.assert_called_once()
        self.assertIn("sensibles", question.call_args.args[1])
        self.users.update_user.assert_not_called()
        self.users.update_permissions.assert_not_called()

    def test_versement_sensitive_permissions_are_flagged(self):
        self.assertTrue(UsersManagementView._is_sensitive_permission_key("act_versement_regularise_facture"))
        self.assertTrue(UsersManagementView._is_sensitive_permission_key("act_versement_withdraw_free"))

    def test_confirmed_deletion_removes_selected_user_and_resets_editor(self):
        self.view.current_edit_id = 12
        self.view.inp_username.setText("obsolete")
        with patch(
            "ui.widgets.settings.users_view.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            self.view.delete_user()

        self.users.delete_user.assert_called_once_with(12)
        self.assertIsNone(self.view.current_edit_id)
        self.assertEqual(self.view.inp_username.text(), "")

    def test_user_search_filters_by_role_and_status(self):
        self.users.get_all_users.return_value = [
            {
                "id": 1,
                "username": "sale",
                "full_name": "Sale User",
                "role": "Sales",
                "is_active": True,
                "permissions": "[]",
            },
            {
                "id": 2,
                "username": "locked",
                "full_name": "Former Manager",
                "role": "Manager",
                "is_active": False,
                "permissions": "[]",
            },
        ]
        self.view.load_users()

        self.view.inp_user_search.setText("inactif")

        self.assertTrue(self.view.table.isRowHidden(0))
        self.assertFalse(self.view.table.isRowHidden(1))

    def test_permission_tree_propagates_selection_and_supports_auto_filter(self):
        sales = self._permission_item("nav_sales")
        discount = self._permission_item("act_pos_discount")
        settings = self._permission_item("nav_settings")
        sales.setCheckState(0, Qt.Checked)

        self.assertEqual(discount.checkState(0), Qt.Checked)
        self.assertEqual(
            set(json.loads(self.view.get_selected_permissions())),
            {"nav_sales", "sales_view", "act_pos_discount"},
        )

        self.view.chk_auto_only.setChecked(True)
        self.assertFalse(sales.isHidden())
        self.assertFalse(discount.isHidden())
        self.assertTrue(settings.isHidden())

    def test_invalid_stored_permission_data_is_treated_as_no_permissions(self):
        self.view.set_permissions_from_json('["nav_settings", "act_users_manage"]')
        self.view.set_permissions_from_json("{invalid json")

        self.assertEqual(self.view.get_selected_permissions(), "[]")
        self.assertEqual(self.view.lbl_perm_count.text(), "0/5 selections")

    def test_applying_and_granting_profile_updates_existing_user_permissions(self):
        self._select_profile("security")
        self.view.apply_selected_profile()
        self.assertEqual(
            json.loads(self.view.get_selected_permissions()),
            ["nav_settings", "act_users_manage"],
        )

        self.view.current_edit_id = 22
        with (
            patch(
                "ui.widgets.settings.users_view.QMessageBox.question",
                return_value=QMessageBox.Yes,
            ),
            patch("ui.widgets.settings.users_view.QMessageBox.information") as information,
        ):
            self.view.grant_selected_profile_to_user()

        self.users.update_permissions.assert_called_once_with(
            22, '["nav_settings", "act_users_manage"]'
        )
        information.assert_called_once()

    def test_granting_profile_to_new_user_applies_form_without_writing_repository(self):
        self._select_profile("security")
        with patch("ui.widgets.settings.users_view.QMessageBox.information") as information:
            self.view.grant_selected_profile_to_user()

        self.users.update_permissions.assert_not_called()
        self.assertEqual(
            json.loads(self.view.get_selected_permissions()),
            ["nav_settings", "act_users_manage"],
        )
        information.assert_called_once()

    def test_saving_and_deleting_custom_profile_uses_selected_permissions(self):
        self.view.set_permissions_from_json('["nav_settings", "act_users_manage"]')
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_data.return_value = ("Auditor", "Can manage users")
        with (
            patch("ui.widgets.settings.users_view.PermissionProfileDialog", return_value=dialog),
            patch(
                "ui.widgets.settings.users_view.save_permission_profile",
                return_value={"id": "auditor"},
            ) as save_profile,
            patch("ui.widgets.settings.users_view.QMessageBox.information"),
        ):
            self.view.save_current_profile()

        save_profile.assert_called_once_with(
            "Auditor",
            ["nav_settings", "act_users_manage"],
            description="Can manage users",
            profile_id=None,
        )

        self._select_profile("security")
        with (
            patch(
                "ui.widgets.settings.users_view.QMessageBox.question",
                return_value=QMessageBox.Yes,
            ),
            patch("ui.widgets.settings.users_view.delete_permission_profile") as delete_profile,
        ):
            self.view.delete_selected_profile()
        delete_profile.assert_called_once_with("security")

    def test_system_profile_is_not_deleted_even_when_delete_method_is_invoked(self):
        self._select_profile("cashier")
        with (
            patch("ui.widgets.settings.users_view.QMessageBox.information") as information,
            patch("ui.widgets.settings.users_view.delete_permission_profile") as delete_profile,
        ):
            self.view.delete_selected_profile()

        delete_profile.assert_not_called()
        information.assert_called_once()

    def test_profile_actions_handle_empty_cancelled_declined_and_error_paths(self):
        self.view.cmb_permission_profile.setCurrentIndex(-1)
        self.view.apply_selected_profile()
        self.view.grant_selected_profile_to_user()

        self.view.set_permissions_from_json("[]")
        with patch("ui.widgets.settings.users_view.QMessageBox.warning") as warning:
            self.view.save_current_profile()
        warning.assert_called_once()

        self.view.set_permissions_from_json('["nav_settings"]')
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Rejected
        with patch("ui.widgets.settings.users_view.PermissionProfileDialog", return_value=dialog):
            self.view.save_current_profile()

        dialog.exec.assert_called_once()

        dialog.exec.return_value = QDialog.Accepted
        dialog.get_data.return_value = ("", "")
        with (
            patch("ui.widgets.settings.users_view.PermissionProfileDialog", return_value=dialog),
            patch("ui.widgets.settings.users_view.QMessageBox.warning") as warning,
        ):
            self.view.save_current_profile()
        warning.assert_called_once()

        self._select_profile("security")
        dialog.get_data.return_value = ("Security", "Updated")
        with (
            patch("ui.widgets.settings.users_view.PermissionProfileDialog", return_value=dialog),
            patch("ui.widgets.settings.users_view.save_permission_profile", side_effect=RuntimeError("disk")),
            patch("ui.widgets.settings.users_view.QMessageBox.critical") as critical,
        ):
            self.view.save_current_profile()
        critical.assert_called_once()

        with (
            patch("ui.widgets.settings.users_view.QMessageBox.question", return_value=QMessageBox.No),
            patch("ui.widgets.settings.users_view.delete_permission_profile") as delete_profile,
        ):
            self.view.delete_selected_profile()
        delete_profile.assert_not_called()

        with (
            patch("ui.widgets.settings.users_view.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.settings.users_view.delete_permission_profile", side_effect=RuntimeError("locked")),
            patch("ui.widgets.settings.users_view.QMessageBox.critical") as critical,
        ):
            self.view.delete_selected_profile()
        critical.assert_called_once()

    def test_granting_existing_profile_decline_and_repository_failure_are_reported(self):
        self._select_profile("security")
        self.view.current_edit_id = 22

        with patch("ui.widgets.settings.users_view.QMessageBox.question", return_value=QMessageBox.No):
            self.view.grant_selected_profile_to_user()
        self.users.update_permissions.assert_not_called()

        self.users.update_permissions.side_effect = RuntimeError("write failed")
        with (
            patch("ui.widgets.settings.users_view.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("ui.widgets.settings.users_view.QMessageBox.critical") as critical,
        ):
            self.view.grant_selected_profile_to_user()
        critical.assert_called_once()

    def test_repository_creation_failure_is_reported_and_form_is_retained(self):
        self.view.inp_username.setText("clerk")
        self.view.inp_password.setText("secret")
        self.users.add_user.side_effect = RuntimeError("duplicate username")
        with patch("ui.widgets.settings.users_view.QMessageBox.critical") as critical:
            self.view.save_user()

        critical.assert_called_once()
        self.assertEqual(self.view.inp_username.text(), "clerk")
        self.assertEqual(self.view.inp_password.text(), "secret")

    def test_delete_without_selection_or_declined_confirmation_does_not_delete(self):
        with patch("ui.widgets.settings.users_view.QMessageBox.information") as information:
            self.view.delete_user()
        information.assert_called_once()
        self.users.delete_user.assert_not_called()

        self.view.current_edit_id = 12
        with patch("ui.widgets.settings.users_view.QMessageBox.question", return_value=QMessageBox.No):
            self.view.delete_user()
        self.users.delete_user.assert_not_called()

    def test_large_view_acceptance_transfers_permissions_and_filter_state(self):
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Accepted
        dialog.get_selected_permissions.return_value = '["nav_settings", "act_users_manage"]'
        dialog.inp_perm_search.text.return_value = "act_users_manage"
        dialog.chk_auto_only.isChecked.return_value = False
        with patch("ui.widgets.settings.users_view.PermissionsTreeDialog", return_value=dialog):
            self.view.open_permissions_large_view()

        self.assertEqual(
            json.loads(self.view.get_selected_permissions()),
            ["nav_settings", "act_users_manage"],
        )
        self.assertEqual(self.view.inp_perm_search.text(), "act_users_manage")
        self.assertFalse(self.view.chk_auto_only.isChecked())

    def test_large_view_rejection_keeps_existing_permissions_and_filters(self):
        self.view.set_permissions_from_json('["nav_sales"]')
        self.view.inp_perm_search.setText("sales")
        self.view.chk_auto_only.setChecked(False)
        dialog = MagicMock()
        dialog.exec.return_value = QDialog.Rejected

        with patch("ui.widgets.settings.users_view.PermissionsTreeDialog", return_value=dialog):
            self.view.open_permissions_large_view()

        self.assertEqual(json.loads(self.view.get_selected_permissions()), ["nav_sales"])
        self.assertEqual(self.view.inp_perm_search.text(), "sales")

    def test_runtime_permission_refresh_paths_preserve_search_and_selection(self):
        class RuntimeWindow(QWidget):
            def __init__(self, child):
                super().__init__()
                child.setParent(self)
                self.counts = {"tables": 1, "columns": 3, "items": 4}
                self.refresh_auto_permission_discovery_now = MagicMock(return_value=self.counts)
                self.auto_permissions = SimpleNamespace(scan=MagicMock())

            def _auto_permission_registry_counts(self):
                return self.counts

        runtime_window = RuntimeWindow(self.view)
        self.addCleanup(runtime_window.deleteLater)
        self.view.set_permissions_from_json('["nav_sales"]')
        self.view.inp_perm_search.setText("sales")
        self.view.chk_auto_only.setChecked(True)
        self.view._runtime_permission_refreshing = True

        self.view.refresh_runtime_permissions(force=True, show_message=True)
        runtime_window.refresh_auto_permission_discovery_now.assert_not_called()

        self.view._runtime_permission_refreshing = False
        with (
            patch("ui.widgets.settings.users_view.QApplication.setOverrideCursor") as set_cursor,
            patch("ui.widgets.settings.users_view.QApplication.restoreOverrideCursor") as restore_cursor,
            patch("ui.widgets.settings.users_view.QMessageBox.information") as information,
        ):
            self.view.refresh_runtime_permissions(force=True, show_message=True)

        set_cursor.assert_called_once_with(Qt.WaitCursor)
        restore_cursor.assert_called_once_with()
        runtime_window.refresh_auto_permission_discovery_now.assert_called_once_with()
        information.assert_called_once()
        self.assertEqual(self.view.inp_perm_search.text(), "sales")
        self.assertTrue(self.view.chk_auto_only.isChecked())
        self.assertEqual(json.loads(self.view.get_selected_permissions()), ["nav_sales"])

        runtime_window.refresh_auto_permission_discovery_now.reset_mock()
        self.view.refresh_runtime_permissions(force=False, show_message=False)
        runtime_window.refresh_auto_permission_discovery_now.assert_not_called()
        runtime_window.auto_permissions.scan.assert_called()

    def test_runtime_permission_helpers_cover_default_and_fallback_paths(self):
        class EmptyWindow(QWidget):
            def __init__(self, child):
                super().__init__()
                child.setParent(self)

        empty_window = EmptyWindow(self.view)
        self.addCleanup(empty_window.deleteLater)
        self.assertEqual(self.view._runtime_permission_counts(), {"tables": 0, "columns": 0, "items": 0})
        self.assertFalse(self.view._runtime_permissions_ready({"tables": 2, "columns": 3}))
        self.assertTrue(self.view._runtime_permissions_ready({"tables": 2, "columns": 4}))
        self.assertEqual(self.view._discover_runtime_permissions(), {"tables": 0, "columns": 0, "items": 0})

    def test_permission_static_helpers_and_summary_edge_cases(self):
        self.assertEqual(UsersManagementView._permissions_from_json('["a", "", 3]'), ["a", "3"])
        self.assertEqual(UsersManagementView._permissions_from_json('"[\\"a\\"]"'), ["a"])
        self.assertEqual(UsersManagementView._permissions_from_json('{"bad": true}'), [])
        self.assertEqual(UsersManagementView._fold_search_text("Réglages"), "reglages")
        self.assertEqual(UsersManagementView._fallback_permission_icon(None), "fa5s.folder")
        self.assertEqual(UsersManagementView._fallback_permission_icon("tool_export"), "fa5s.tools")
        self.assertEqual(UsersManagementView._fallback_permission_icon("auto_scope.table"), "fa5s.window-maximize")
        self.assertEqual(UsersManagementView._fallback_permission_icon("custom"), "fa5s.circle")

        view_without_tree = SimpleNamespace()
        self.assertEqual(UsersManagementView._permission_label_map(view_without_tree), {})
        self.assertEqual(UsersManagementView._format_permission_list(view_without_tree, []), "- Aucun changement")
        long_keys = [f"perm_{index}" for index in range(12)]
        self.assertIn("+2 autre", UsersManagementView._format_permission_list(view_without_tree, long_keys))
        self.assertTrue(UsersManagementView.confirm_permission_changes(view_without_tree, "[]", '["a"]'))

        self.view.current_edit_id = 33
        self.view._current_permissions_json = ""
        self.view._users_cache = [{"id": 33, "permissions": '["cached"]'}]
        self.assertEqual(UsersManagementView._stored_permissions_for_current_user(self.view), '["cached"]')
        self.view._users_cache = []
        self.assertEqual(UsersManagementView._stored_permissions_for_current_user(self.view), "[]")
        self.assertTrue(self.view.confirm_permission_changes('["nav_sales"]', '["nav_sales"]'))

    def test_large_permissions_dialog_round_trips_checked_values_and_filter(self):
        with patch("ui.widgets.settings.users_view.apply_dialog_theme"):
            dialog = PermissionsTreeDialog(permissions_json='["nav_sales", "sales_view"]')
        self.addCleanup(dialog.deleteLater)

        self.assertGreaterEqual(dialog.btn_search_keyboard.minimumHeight(), 48)
        dialog.inp_perm_search.setText("key: act_pos_discount")
        sales = dialog.tree_perms.topLevelItem(0)
        settings = dialog.tree_perms.topLevelItem(1)
        self.assertFalse(sales.isHidden())
        self.assertTrue(settings.isHidden())

        dialog.set_all_permissions_state(Qt.Checked)
        self.assertEqual(
            set(json.loads(dialog.get_selected_permissions())),
            {"nav_sales", "sales_view", "act_pos_discount", "nav_settings", "act_users_manage"},
        )

    def test_large_permissions_dialog_shows_and_searches_versement_workflow_keys(self):
        versement_tree = [{
            "key": "nav_versement",
            "label": "Versements et dettes",
            "children": [
                {"key": "versement_view", "label": "Consulter details versements"},
                {"key": "act_versement_add", "label": "Ajouter paiement ou versement"},
                {"key": "act_versement_print", "label": "Imprimer Bon de Versement"},
                {"key": "act_versement_create_facture", "label": "Creer facture depuis versement complet"},
                {"key": "act_versement_reverse_payment", "label": "Annuler paiement de versement"},
                {"key": "act_versement_regularise_facture", "label": "Regulariser facture liee au versement"},
                {"key": "act_versement_withdraw_free", "label": "Retirer versement libre"},
            ],
        }]

        def find_item(parent, key):
            for index in range(parent.childCount() if hasattr(parent, "childCount") else parent.topLevelItemCount()):
                item = parent.child(index) if hasattr(parent, "child") else parent.topLevelItem(index)
                if item.data(0, Qt.UserRole) == key:
                    return item
                found = find_item(item, key)
                if found:
                    return found
            return None

        with patch("ui.widgets.settings.users_view.apply_dialog_theme"), patch(
            "ui.widgets.settings.users_view.get_permission_tree",
            return_value=versement_tree,
        ):
            dialog = PermissionsTreeDialog(search_text="retirer")
        self.addCleanup(dialog.deleteLater)

        withdraw_item = find_item(dialog.tree_perms, "act_versement_withdraw_free")
        regularise_item = find_item(dialog.tree_perms, "act_versement_regularise_facture")
        self.assertIsNotNone(withdraw_item)
        self.assertIsNotNone(regularise_item)
        self.assertFalse(withdraw_item.isHidden())
        self.assertTrue(regularise_item.isHidden())

    def test_profile_dialog_returns_trimmed_form_values(self):
        with patch("ui.widgets.settings.users_view.apply_dialog_theme"):
            dialog = PermissionProfileDialog(name=" Auditor ", description=" Review users ")
        self.addCleanup(dialog.deleteLater)
        keyboard_buttons = [button for button in dialog.findChildren(QPushButton) if button.text() == "Clavier"]
        self.assertEqual(len(keyboard_buttons), 1)
        self.assertGreaterEqual(keyboard_buttons[0].minimumHeight(), 48)
        self.assertEqual(dialog.get_data(), ("Auditor", "Review users"))


class UserPermissionEnforcementIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_created_user_permissions_restrict_main_window_and_loaded_controls(self):
        users = InMemoryUsers()
        manager = SimpleNamespace(users=users)
        with (
            patch("ui.widgets.settings.users_view.defer_initial_load"),
            patch("ui.widgets.settings.users_view.load_permission_profiles", return_value=[]),
        ):
            editor = UsersManagementView(manager)
        self.addCleanup(editor.deleteLater)
        editor.inp_username.setText("security-clerk")
        editor.inp_fullname.setText("Security Clerk")
        editor.inp_password.setText("secret")
        editor.combo_role.setCurrentText("Manager")
        editor.set_permissions_from_json('["act_user_manage"]')

        with patch(
            "ui.widgets.settings.users_view.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ):
            editor.save_user()

        self.assertEqual(
            set(json.loads(users.user["permissions"])),
            {"nav_settings", "tab_users", "act_user_manage"},
        )
        user_context_token = active_user_id.set(None)
        self.addCleanup(active_user_id.reset, user_context_token)
        with (
            patch("ui.main_window.QTimer.singleShot"),
            patch("ui.main_window.AutoPermissionController.install_global"),
            patch("ui.main_window.appearance.os.path.exists", return_value=False),
        ):
            window = MainWindow(manager, users.user)
        self.addCleanup(window._stop_background_workers)
        self.addCleanup(window.deleteLater)

        self.assertTrue(window.has_permission("act_user_manage"))
        self.assertTrue(window.has_permission("tab_users"))
        self.assertTrue(window.has_permission("nav_settings"))
        self.assertFalse(window.has_permission("tab_config"))
        self.assertEqual(
            {button.property("permission_key") for button in window.nav_group.buttons()},
            {"nav_settings"},
        )

        settings_tabs = window._load_page(7)
        self.assertEqual(settings_tabs.count(), 1)
        self.assertEqual(settings_tabs.tabText(0), "Utilisateurs")

        root = QWidget()
        self.addCleanup(root.deleteLater)
        manage_users = QPushButton("Manage users", root)
        manage_users.setProperty("permission_key", "act_user_manage")
        system_settings = QPushButton("System settings", root)
        system_settings.setProperty("permission_key", "act_sys_settings")
        window.auto_permissions.bind(root, "nav_settings", "Parametres")

        self.assertFalse(manage_users.isHidden())
        self.assertTrue(system_settings.isHidden())

        users.update_permissions(users.user["id"], '["act_sys_settings"]')
        window.auto_permissions._safe_scan(root)

        self.assertTrue(manage_users.isHidden())
        self.assertFalse(system_settings.isHidden())


if __name__ == "__main__":
    unittest.main()
