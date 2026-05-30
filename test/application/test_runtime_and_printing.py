import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, Mock, patch

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    from PySide6.QtGui import QIcon

    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

import main
import utils


class PrintUtilityTests(unittest.TestCase):
    def test_format_number_handles_integer_fraction_and_invalid_text(self):
        self.assertEqual(utils.format_number(1500), "1,500")
        self.assertEqual(utils.format_number("1500.25"), "1,500.25")
        with self.assertLogs("utils", level="ERROR"):
            self.assertEqual(utils.format_number("unknown"), "unknown")

    def test_column_anchors_respect_rtl_alignment_and_percentage_width(self):
        columns = {
            "amount": {"width_percent": 50, "align": "right", "offset": 0},
            "name": {"width_percent": 50, "align": "center", "offset": 2},
        }
        anchors = utils.get_column_anchors(200, 10, columns, ["amount", "name"], direction="rtl")
        self.assertEqual(anchors["amount"]["x"], 190)
        self.assertEqual(anchors["amount"]["ta"], utils.win32con.TA_RIGHT)
        self.assertEqual(anchors["name"]["x"], 57)
        self.assertEqual(anchors["name"]["ta"], utils.win32con.TA_CENTER)

    def test_column_anchors_use_literal_pixel_widths_when_total_exceeds_percent_range(self):
        columns = {
            "left": {"width_percent": 80, "align": "left", "offset": 1},
            "right": {"width_percent": 60, "align": "right", "offset": 0},
        }
        anchors = utils.get_column_anchors(300, 20, columns, ["left", "right"], direction="ltr")
        self.assertEqual(anchors["left"]["x"], 21)
        self.assertEqual(anchors["right"]["x"], 160)

    def test_calculate_and_print_configures_paper_runs_render_and_closes_device(self):
        device_mode = types.SimpleNamespace(PaperSize=None, PaperLength=None, Fields=0)
        device_context = MagicMock()
        render = Mock(side_effect=[120, None])
        with (
            patch.object(
                utils,
                "print_settings",
                {"default": {"bottom_margin": 50, "extra_bottom_feed_pixels": 100}},
            ),
            patch.object(utils.win32print, "OpenPrinter", return_value="printer") as open_printer,
            patch.object(utils.win32print, "GetPrinter", return_value={"pDevMode": device_mode}),
            patch.object(utils.win32print, "ClosePrinter") as close_printer,
            patch.object(utils.win32gui, "CreateDC", return_value="dc-handle"),
            patch.object(utils.win32ui, "CreateDCFromHandle", return_value=device_context),
        ):
            utils.calculate_and_print({"id": 1}, render, "Receipt", "TSC", theme="default", language="fr")

        expected_length = int(((120 + 50 + 100) / 96) * 25.4 * 10)
        self.assertEqual(device_mode.PaperSize, 0)
        self.assertEqual(device_mode.PaperLength, expected_length)
        self.assertTrue(device_mode.Fields & utils.win32con.DM_PAPERSIZE)
        open_printer.assert_called_once_with("TSC")
        close_printer.assert_called_once_with("printer")
        device_context.StartDoc.assert_called_once_with("Receipt")
        device_context.EndDoc.assert_called_once_with()
        device_context.DeleteDC.assert_called_once_with()
        self.assertEqual(render.call_args_list[0].kwargs["calculate_only"], True)
        self.assertEqual(render.call_args_list[1].kwargs["hDC"], device_context)

    def test_calculate_and_print_closes_page_even_if_final_render_fails(self):
        device_mode = types.SimpleNamespace(PaperSize=None, PaperLength=None, Fields=0)
        device_context = MagicMock()
        render = Mock(side_effect=[30, RuntimeError("printer failure")])
        with (
            patch.object(
                utils,
                "print_settings",
                {"default": {"bottom_margin": 50, "extra_bottom_feed_pixels": 100}},
            ),
            patch.object(utils.win32print, "OpenPrinter", return_value="printer"),
            patch.object(utils.win32print, "GetPrinter", return_value={"pDevMode": device_mode}),
            patch.object(utils.win32print, "ClosePrinter"),
            patch.object(utils.win32gui, "CreateDC", return_value="dc-handle"),
            patch.object(utils.win32ui, "CreateDCFromHandle", return_value=device_context),
        ):
            with self.assertRaises(RuntimeError):
                utils.calculate_and_print({}, render, "Receipt", "TSC")
        device_context.EndPage.assert_called_once_with()
        device_context.EndDoc.assert_called_once_with()
        device_context.DeleteDC.assert_called_once_with()


class MainRuntimeTests(unittest.TestCase):
    def test_runtime_directory_uses_executable_parent_for_frozen_build(self):
        with (
            patch.object(main.sys, "frozen", True, create=True),
            patch.object(main.sys, "executable", str(Path("C:/Apps/GoldShop/GoldShop.exe"))),
            patch.object(main.os, "chdir") as change_dir,
        ):
            main.configure_runtime_directory()
        self.assertEqual(change_dir.call_args.args[0].name, "GoldShop")

    def test_start_flask_server_creates_only_one_daemon_thread(self):
        qt_app = types.SimpleNamespace()
        thread = MagicMock()
        with patch.object(main.threading, "Thread", return_value=thread) as thread_cls:
            main.start_flask_server(qt_app)
            main.start_flask_server(qt_app)
        thread_cls.assert_called_once_with(
            target=main.run_flask_server,
            name="FlaskWebServer",
            daemon=True,
        )
        thread.start.assert_called_once_with()
        self.assertIs(qt_app.flask_thread, thread)

    def test_run_flask_server_starts_embedded_flask_configuration(self):
        fake_app = MagicMock()
        fake_module = types.ModuleType("app")
        fake_module.flask_app = fake_app
        with patch.dict(sys.modules, {"app": fake_module}):
            main.run_flask_server()
        fake_app.run.assert_called_once_with(
            host="0.0.0.0",
            port=8000,
            debug=False,
            use_reloader=False,
        )

    def test_successful_login_builds_window_and_schedules_web_server(self):
        qt_app = MagicMock()
        qt_app.exec.return_value = 12
        connection = MagicMock()
        db = MagicMock()
        db.get_db_connection.return_value = connection
        login = MagicMock()
        login.exec.return_value = main.QDialog.Accepted
        login.authenticated_user = {"username": "admin", "role": "Admin"}
        window = MagicMock()
        ui_main_window = importlib.import_module("ui.main_window")

        with (
            patch.object(main, "QApplication", return_value=qt_app),
            patch.object(main, "GlobalFocusSelectFilter", return_value=MagicMock()),
            patch.object(main, "GlobalTouchScrollFilter", return_value=MagicMock()),
            patch.object(main, "Database", return_value=db),
            patch.object(main, "LabDataManager", return_value=MagicMock()),
            patch.object(main, "LoginDialog", return_value=login),
            patch.object(ui_main_window, "MainWindow", return_value=window),
            patch.object(main.QTimer, "singleShot") as single_shot,
            patch.object(main.sys, "exit", side_effect=SystemExit(12)),
        ):
            with self.assertRaises(SystemExit) as exit_result:
                main.main()

        self.assertEqual(exit_result.exception.code, 12)
        window.show.assert_called_once_with()
        self.assertEqual(single_shot.call_args.args[0], 1500)
        qt_app.exec.assert_called_once_with()

    def test_account_menu_switch_replaces_main_window_without_restart(self):
        ui_main_window = importlib.import_module("ui.main_window")
        window = ui_main_window.MainWindow.__new__(ui_main_window.MainWindow)
        window.data_manager = MagicMock()
        window.current_user = {"id": 1, "username": "admin", "role": "Admin"}
        window.has_permission = MagicMock(return_value=True)
        window._skip_exit_confirmation = False
        window.close = MagicMock(return_value=True)

        dialog = MagicMock()
        dialog.exec.return_value = ui_main_window.QDialog.Accepted
        dialog.action = "switch"
        dialog.selected_user = {"id": 2, "username": "seller", "role": "User"}
        replacement = MagicMock()
        app = types.SimpleNamespace()

        with (
            patch.object(ui_main_window, "AccountSwitcherDialog", return_value=dialog) as account_dialog,
            patch.object(ui_main_window, "MainWindow", return_value=replacement) as main_window,
            patch.object(ui_main_window.QApplication, "instance", return_value=app),
        ):
            window.open_account_menu()

        account_dialog.assert_called_once_with(
            window.data_manager,
            window.current_user,
            window,
            can_switch=True,
            can_logout=True,
            can_logout_all=True,
        )
        main_window.assert_called_once_with(window.data_manager, dialog.selected_user)
        replacement.show.assert_called_once_with()
        self.assertIs(app.current_main_window, replacement)
        window.close.assert_called_once_with()
        self.assertFalse(window._skip_exit_confirmation)

    def test_account_menu_can_request_real_logout(self):
        ui_main_window = importlib.import_module("ui.main_window")
        window = ui_main_window.MainWindow.__new__(ui_main_window.MainWindow)
        window.data_manager = MagicMock()
        window.current_user = {"id": 1, "username": "admin", "role": "Admin"}
        window.has_permission = MagicMock(return_value=True)
        window.logout_app = MagicMock()

        dialog = MagicMock()
        dialog.exec.return_value = ui_main_window.QDialog.Accepted
        dialog.action = "logout"

        with patch.object(ui_main_window, "AccountSwitcherDialog", return_value=dialog):
            window.open_account_menu()

        window.logout_app.assert_called_once_with()

    def test_account_menu_can_request_global_logout(self):
        ui_main_window = importlib.import_module("ui.main_window")
        window = ui_main_window.MainWindow.__new__(ui_main_window.MainWindow)
        window.data_manager = MagicMock()
        window.current_user = {"id": 1, "username": "admin", "role": "Admin"}
        window.has_permission = MagicMock(return_value=True)
        window.logout_all_accounts = MagicMock()

        dialog = MagicMock()
        dialog.exec.return_value = ui_main_window.QDialog.Accepted
        dialog.action = "logout_all"

        with patch.object(ui_main_window, "AccountSwitcherDialog", return_value=dialog):
            window.open_account_menu()

        window.logout_all_accounts.assert_called_once_with()

    def test_global_logout_issues_runtime_command_after_confirmation(self):
        ui_main_window = importlib.import_module("ui.main_window")
        original_message_box = ui_main_window.QMessageBox

        class ConfirmationDialog:
            Warning = original_message_box.Warning
            Yes = original_message_box.Yes
            No = original_message_box.No
            created = []

            def __init__(self, parent):
                self.parent = parent
                self.buttons = {}
                self.exec = MagicMock(return_value=self.Yes)
                ConfirmationDialog.created.append(self)

            def setIcon(self, *_args):
                pass

            def setWindowTitle(self, *_args):
                pass

            def setText(self, *_args):
                pass

            def setInformativeText(self, *_args):
                pass

            def setStandardButtons(self, *_args):
                pass

            def setDefaultButton(self, *_args):
                pass

            def button(self, button):
                self.buttons[button] = MagicMock()
                return self.buttons[button]

            @staticmethod
            def critical(*_args):
                raise AssertionError("critical should not be shown")

        window = ui_main_window.MainWindow.__new__(ui_main_window.MainWindow)
        window.data_manager = MagicMock()
        window.data_manager.db = object()
        window.current_user = {"id": 1, "username": "admin", "role": "Admin"}
        command = {"id": "cmd-1"}

        with (
            patch.object(ui_main_window, "QMessageBox", ConfirmationDialog),
            patch.object(ui_main_window, "apply_dialog_theme"),
            patch("services.runtime_control.create_force_logout_command", return_value=command) as create_command,
            patch("services.runtime_control.execute_force_logout_command") as execute_command,
        ):
            window.logout_all_accounts()

        self.assertIs(ConfirmationDialog.created[0].parent, window)
        create_command.assert_called_once_with(window.data_manager.db, issued_by="ui:admin")
        execute_command.assert_called_once_with(command, exit_delay_seconds=0.5)


if __name__ == "__main__":
    unittest.main()
