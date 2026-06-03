import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QMessageBox

try:
    import qtawesome as qta  # noqa: F401
except ModuleNotFoundError:
    qta = types.ModuleType("qtawesome")
    qta.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qta

from ui.account_switcher_dialog import AccountSwitcherDialog
from ui.login_dialog import LoginDialog
from ui.touch_design import TOUCH_BUTTON_HEIGHT


def active_license():
    return SimpleNamespace(
        activated=True,
        trial_active=False,
        can_run=True,
        days_remaining=0,
        request_code="REQ-TEST",
        reason="ok",
    )


class UsersDouble:
    def __init__(self, users, authenticated=None):
        self._users = users
        self._authenticated = authenticated

    def get_all_users(self):
        return list(self._users)

    def authenticate(self, username, password):
        return self._authenticated


class DataManagerDouble:
    def __init__(self, users, authenticated=None):
        self.users = UsersDouble(users, authenticated)


class TouchAuthWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def build_login_dialog(self, data_manager):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        session_path = os.path.join(temp_dir.name, "session.json")
        legacy_path = os.path.join(temp_dir.name, "legacy-session.json")
        with patch("ui.login_dialog.check_license", return_value=active_license()), patch(
            "ui.login_dialog.SESSION_FILE", session_path
        ), patch("ui.login_dialog.LEGACY_SESSION_FILE", legacy_path):
            return LoginDialog(data_manager)

    def test_login_dialog_has_touch_keyboard_and_password_toggle(self):
        manager = DataManagerDouble(
            [{"username": "admin", "full_name": "Admin", "role": "Admin", "is_active": True}]
        )
        dialog = self.build_login_dialog(manager)

        self.assertGreaterEqual(dialog.btn_vkb.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertGreaterEqual(dialog.btn_toggle_password.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertEqual(dialog.inp_password.echoMode(), QLineEdit.Password)
        self.assertGreaterEqual(dialog.minimumWidth(), 780)
        self.assertEqual(dialog.login_shell.objectName(), "login_shell")
        self.assertEqual(dialog.login_brand_panel.objectName(), "login_brand_panel")
        self.assertIsInstance(dialog.login_credentials_frame.layout(), QHBoxLayout)
        self.assertIsInstance(dialog.login_actions_frame.layout(), QHBoxLayout)
        self.assertIs(dialog.login_credentials_frame.layout().itemAt(0).widget(), dialog.inp_username)
        self.assertIs(dialog.login_actions_frame.layout().itemAt(0).widget(), dialog.btn_login)
        self.assertEqual(dialog.btn_toggle_password.text(), "")
        self.assertLessEqual(dialog.btn_toggle_password.width(), 54)
        self.assertEqual(dialog.btn_copy_request_code.text(), "Copier")
        self.assertEqual(dialog.btn_activate_license.text(), "Activer")

        dialog.btn_toggle_password.click()
        self.assertEqual(dialog.inp_password.echoMode(), QLineEdit.Normal)
        self.assertEqual(dialog.btn_toggle_password.text(), "")
        self.assertIn("Masquer", dialog.btn_toggle_password.toolTip())

    def test_wrong_password_shows_clear_touch_message(self):
        manager = DataManagerDouble(
            [{"username": "sales", "full_name": "Sales", "role": "Sales", "is_active": True, "permissions": ["sales_view"]}],
            authenticated=None,
        )
        dialog = self.build_login_dialog(manager)
        dialog.inp_username.setText("sales")
        dialog.inp_password.setText("bad")

        with patch("ui.login_dialog.check_license", return_value=active_license()), patch.object(
            QMessageBox, "critical"
        ) as critical:
            dialog.handle_login()

        critical.assert_called_once()
        self.assertIn("incorrect", dialog.lbl_login_message.text())
        self.assertFalse(dialog.lbl_login_message.isHidden())

    def test_account_switcher_uses_large_saved_account_rows(self):
        user = {
            "username": "sales",
            "full_name": "Sales",
            "role": "Sales",
            "is_active": True,
            "permissions": ["sales_view"],
        }
        manager = DataManagerDouble([user], authenticated=user)
        with patch("ui.account_switcher_dialog.load_saved_accounts", return_value=[user]), patch(
            "ui.account_switcher_dialog.get_saved_account_password", return_value="secret"
        ):
            dialog = AccountSwitcherDialog(manager, {"username": "admin", "role": "Admin"})
            item = dialog.accounts_list.item(0)
            self.assertGreaterEqual(item.sizeHint().height(), 60)

            dialog.login_selected_account()

        self.assertEqual(dialog.action, "switch")
        self.assertEqual(dialog.selected_user["username"], "sales")

    def test_account_switcher_exposes_global_logout_action(self):
        manager = DataManagerDouble([])
        dialog = AccountSwitcherDialog(
            manager,
            {"username": "admin", "role": "Admin"},
            can_logout_all=True,
        )

        self.assertEqual(dialog.btn_logout_all.text(), "Déconnecter tous les comptes")
        self.assertTrue(dialog.btn_logout_all.isEnabled())

        dialog.logout_all_requested()

        self.assertEqual(dialog.action, "logout_all")

        disabled_dialog = AccountSwitcherDialog(
            manager,
            {"username": "admin", "role": "Admin"},
            can_logout=False,
        )
        self.assertFalse(disabled_dialog.btn_logout_all.isEnabled())

    def test_account_switcher_blocks_permissionless_saved_account(self):
        user = {
            "username": "limited",
            "full_name": "Limited",
            "role": "Sales",
            "is_active": True,
            "permissions": "[]",
        }
        manager = DataManagerDouble([user], authenticated=user)
        with patch("ui.account_switcher_dialog.load_saved_accounts", return_value=[user]), patch(
            "ui.account_switcher_dialog.get_saved_account_password", return_value="secret"
        ), patch.object(QMessageBox, "warning") as warning:
            dialog = AccountSwitcherDialog(manager, {"username": "admin", "role": "Admin"})
            dialog.login_selected_account()

        warning.assert_called_once()
        self.assertIsNone(dialog.action)
        self.assertIn("aucune autorisation", dialog.message_label.text())


if __name__ == "__main__":
    unittest.main()
