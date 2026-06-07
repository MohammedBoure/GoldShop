import sys
import types
import unittest
import os
import json
import tempfile
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import qInstallMessageHandler
from PySide6.QtGui import QIcon, QPalette

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

try:
    import win32print  # noqa: F401
except ModuleNotFoundError:
    win32print = types.ModuleType("win32print")
    sys.modules["win32print"] = win32print

try:
    import barcode  # noqa: F401
except ModuleNotFoundError:
    barcode = types.ModuleType("barcode")
    barcode_writer = types.ModuleType("barcode.writer")
    barcode_writer.ImageWriter = object
    barcode.writer = barcode_writer
    sys.modules["barcode"] = barcode
    sys.modules["barcode.writer"] = barcode_writer

from ui.widgets.settings.interface_customization_tab import InterfaceCustomizationTab
from ui.widgets.settings.interface_customization_qss import InterfaceCustomizationQssMixin
from ui.widgets.settings.label_printer_tab import LabelPrinterSettingsTab
from ui.widgets.settings.pdf_printer_tab import PdfPrinterTab
from ui.widgets.settings.settings_tab import SettingsTab
from ui.widgets.settings.system_logs_tab import SystemLogsTab
from ui.widgets.settings.thermal_printer_tab import ThermalPrinterTab
from ui.widgets.settings.users_view import UsersManagementView
from ui.widgets.settings.web_access_settings import WebAccessSettingsGroup
from ui.tools import print_functions
from ui.ui_customization import (
    DARK_THEME_NAME,
    adapt_inline_stylesheet_for_theme,
    build_application_palette,
    build_application_stylesheet,
    ensure_ui_customization,
    sync_application_inline_styles,
)
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QFrame, QLineEdit, QPushButton, QSpinBox, QWidget


def text_widget(value=""):
    widget = MagicMock()
    widget.text.return_value = value
    widget.toPlainText.return_value = value
    return widget


def value_widget(value=0):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


def checked_widget(value=False):
    widget = MagicMock()
    widget.isChecked.return_value = value
    return widget


def combo_widget(text="", data=None):
    widget = MagicMock()
    widget.currentText.return_value = text
    widget.currentData.return_value = data
    return widget


class ListStore:
    def __init__(self, values=None):
        self.values = list(values or [])
        self._current_row = -1

    def count(self):
        return len(self.values)

    def item(self, index):
        return SimpleNamespace(text=lambda: self.values[index])

    def addItem(self, value):
        self.values.append(value)

    def currentRow(self):
        return self._current_row

    def takeItem(self, index):
        return self.values.pop(index)


class TableStore:
    def __init__(self, columns=4):
        self.cells = {}
        self.hidden = {}
        self.rows = 0
        self.columns = columns
        self.resized = []

    def setRowCount(self, count):
        self.rows = count
        if count == 0:
            self.cells = {}

    def insertRow(self, row):
        self.rows = max(self.rows, row + 1)

    def setItem(self, row, column, item):
        self.cells[(row, column)] = item

    def item(self, row, column):
        return self.cells.get((row, column))

    def rowCount(self):
        return self.rows

    def columnCount(self):
        return self.columns

    def setRowHidden(self, row, hidden):
        self.hidden[row] = hidden

    def resizeColumnToContents(self, column):
        self.resized.append(column)


class SettingsTabLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _controls_view(self):
        return SimpleNamespace(
            config={},
            inp_shop_name=text_widget("Gold Corner"),
            inp_shop_address=text_widget("Main Street"),
            inp_shop_phone=text_widget("123"),
            inp_shop_rc=text_widget("RC-2"),
            inp_shop_nif=text_widget("NIF-9"),
            inp_currency=text_widget("DA"),
            inp_invoice_path=text_widget("exports"),
            combo_default_gold=combo_widget(data=750.0),
            combo_default_silver=combo_widget(data=925.0),
            _duckdns_config_from_controls=MagicMock(
                return_value={"enabled": True, "domain": "shop", "token": "secret"}
            ),
            web_access_settings=MagicMock(),
            spin_zoom=value_widget(120),
            combo_app_theme=combo_widget(data=DARK_THEME_NAME),
            chk_auto_virtual_keyboard=checked_widget(True),
            chk_vkb_line_edit=checked_widget(True),
            chk_vkb_text_edit=checked_widget(False),
            chk_vkb_spin_box=checked_widget(True),
            chk_vkb_editable_combo=checked_widget(False),
            chk_vkb_combo_box=checked_widget(False),
            list_backup_paths=ListStore(["backup-a", "backup-b"]),
            chk_auto_backup=checked_widget(True),
            spin_interval=value_widget(15.5),
            inp_backup_password=text_widget("archive-key"),
            tab_thermal_printer=MagicMock(),
            tab_label_printer=MagicMock(),
            tab_pdf_printer=MagicMock(),
            tab_interface_customization=MagicMock(),
        )

    def test_sync_config_collects_fields_and_updates_loaded_setting_tabs(self):
        view = self._controls_view()
        view.web_access_settings.update_config.return_value = True

        result = SettingsTab._sync_config_from_controls(view)

        self.assertTrue(result)
        self.assertEqual(view.config["shop_name"], "Gold Corner")
        self.assertEqual(view.config["default_gold_purity"], 750.0)
        self.assertEqual(view.config["duckdns"]["domain"], "shop")
        self.assertEqual(view.config["ui_customization"]["active_theme"], DARK_THEME_NAME)
        self.assertTrue(view.config["auto_virtual_keyboard_enabled"])
        self.assertEqual(
            view.config["auto_virtual_keyboard_targets"],
            {
                "line_edit": True,
                "text_edit": False,
                "spin_box": True,
                "editable_combo": False,
                "combo_box": False,
            },
        )
        self.assertEqual(view.config["backup_paths"], ["backup-a", "backup-b"])
        self.assertEqual(view.config["auto_backup_interval"], 15.5)
        view.web_access_settings.update_config.assert_called_once_with(view.config)
        view.tab_thermal_printer.update_config_dict.assert_called_once_with()
        view.tab_label_printer.update_config_dict.assert_called_once_with()
        view.tab_pdf_printer.update_config_dict.assert_called_once_with()
        view.tab_interface_customization.update_config_dict.assert_called_once_with()

    def test_invalid_web_access_configuration_stops_secondary_updates(self):
        view = self._controls_view()
        view.web_access_settings.update_config.return_value = False

        self.assertFalse(SettingsTab._sync_config_from_controls(view))

        self.assertNotIn("zoom_level", view.config)
        view.tab_pdf_printer.update_config_dict.assert_not_called()

    def test_dark_application_theme_is_available_and_covers_common_widgets(self):
        config = {"ui_customization": {"active_theme": DARK_THEME_NAME}}
        ui_config = ensure_ui_customization(config)
        stylesheet = build_application_stylesheet(ui_config)

        self.assertEqual(ui_config["active_theme"], DARK_THEME_NAME)
        self.assertIn("QMenu", stylesheet)
        self.assertIn("QCalendarWidget", stylesheet)
        self.assertIn("QScrollBar:vertical", stylesheet)
        self.assertIn("QAbstractItemView", stylesheet)
        self.assertIn("QTabWidget::pane", stylesheet)
        self.assertIn("QToolTip", stylesheet)
        self.assertIn('QPushButton[permission_key="client_credit_publish"]', stylesheet)
        self.assertIn('QPushButton[permission_key="supplier_credit_publish"]', stylesheet)
        self.assertIn('QLabel[ui_element_type="display_field"]', stylesheet)
        self.assertIn("QGroupBox#supplierSidebarForm", stylesheet)
        self.assertIn("#111820", stylesheet)
        self.assertNotIn(">", stylesheet)

    def test_application_theme_uses_flat_container_surfaces(self):
        stylesheet = build_application_stylesheet(ensure_ui_customization({}))
        container_selectors = [
            "QFrame#card {",
            "QGroupBox {",
            "QTableWidget, QTableView, QTreeWidget, QListWidget {",
            "QTabWidget::pane {",
        ]

        for selector in container_selectors:
            start = stylesheet.index(selector)
            block = stylesheet[start : stylesheet.index("}", start)]
            self.assertIn("border: none;", block)
            self.assertIn("border-radius: 2px;", block)
            self.assertNotIn("border: 1px solid", block)

    def test_qss_reference_uses_valid_professional_rules_for_discovered_keys(self):
        builder = InterfaceCustomizationQssMixin()
        builder.ui_config = ensure_ui_customization({})
        builder._read_base_qss = lambda: "QPushButton { color: #24313f; }"
        builder._collect_source_qss_targets = lambda: {
            "object_names": {"btn_login": {"ui/login_dialog.py"}},
            "properties": {
                "permission_key": {"client_credit_publish"},
                "ui_element_type": {"display_field"},
            },
        }
        builder._collect_registry_qss_targets = lambda: {
            "classes": ["QPushButton", "QTableWidget"],
            "element_types": ["button", "display_field"],
            "selectors": [
                builder._format_reference_rule(
                    'QPushButton[permission_key="client_credit_publish"]',
                    "Publier credit client",
                )
            ],
        }

        reference = builder._build_qss_reference_text()

        self.assertNotIn("{ ... }", reference)
        self.assertIn('QPushButton[permission_key="client_credit_publish"] {', reference)
        self.assertIn("background-color: #0f766e", reference)
        self.assertIn('#btn_login {', reference)
        self.assertIn('*[ui_element_type="display_field"] {', reference)

    def test_dark_application_palette_uses_dark_base_colors(self):
        config = {"ui_customization": {"active_theme": DARK_THEME_NAME}}
        ui_config = ensure_ui_customization(config)
        palette = build_application_palette(ui_config)

        self.assertEqual(palette.color(QPalette.Window).name(), "#111820")
        self.assertEqual(palette.color(QPalette.Base).name(), "#17222c")
        self.assertEqual(palette.color(QPalette.Text).name(), "#eef4f8")

    def test_dark_theme_adapts_hardcoded_light_inline_stylesheets(self):
        config = {"ui_customization": {"active_theme": DARK_THEME_NAME}}
        ui_config = ensure_ui_customization(config)
        stylesheet = (
            "QFrame { background-color: white; border: 1px solid #dcdde1; }"
            "QLineEdit { background: #ffffff; color: #2c3e50; }"
            "QTableWidget { background-color: #f8f9fa; }"
            "QTableWidget { alternate-background-color: #f1f2f6; }"
            "QScrollArea { background-color: #f4f7fa; }"
            "QPushButton:hover { background: #fdfdfd; }"
            "QListWidget::item:hover { background-color:#f1f8ff; }"
            "QFrame#market { background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ffffff, stop:1 #f8f9fa); }"
            "QLabel#rgb { background-color: rgb(255, 255, 255); }"
        )

        adapted = adapt_inline_stylesheet_for_theme(stylesheet, ui_config)

        self.assertIn("background-color: #17222c", adapted)
        self.assertIn("background: #17222c", adapted)
        self.assertIn("background-color: #22303d", adapted)
        self.assertIn("QScrollArea { background-color: #111820", adapted)
        self.assertIn("color: #eef4f8", adapted)
        self.assertNotIn("background-color: white", adapted)
        self.assertNotIn("#ffffff", adapted)
        self.assertNotIn("#f4f7fa", adapted)
        self.assertNotIn("#fdfdfd", adapted)
        self.assertNotIn("#f1f8ff", adapted)
        self.assertNotIn("rgb(255, 255, 255)", adapted)

    def test_dark_theme_adapts_custom_qss_light_backgrounds(self):
        config = {
            "ui_customization": {
                "active_theme": DARK_THEME_NAME,
                "custom_qss": (
                    "QPushButton:hover { background-color: white; } "
                    "QWidget#panel { background:#f5fbff; border: 2px solid #eee; border-radius: 12px; }"
                ),
            }
        }

        stylesheet = build_application_stylesheet(ensure_ui_customization(config))

        self.assertNotIn("background-color: white", stylesheet)
        self.assertNotIn("background:#f5fbff", stylesheet)
        self.assertIn("QPushButton:hover { background-color: #17222c", stylesheet)
        self.assertIn("QWidget#panel { background: #22303d; border: none; border-radius: 2px; }", stylesheet)

    def test_inline_container_styles_are_flattened_in_light_theme(self):
        light_config = ensure_ui_customization({})
        frame = QFrame()
        frame.setStyleSheet("background-color: #f8f9fa; border: 2px solid #dcdde1; border-radius: 12px;")
        holder = QWidget()
        holder.setStyleSheet(
            "QGroupBox { border: 2px solid #dcdde1; border-radius: 10px; }"
            "QPushButton { border: 2px solid #dcdde1; border-radius: 10px; }"
            "QGroupBox::title { border: 1px solid #dcdde1; }"
        )

        try:
            sync_application_inline_styles(self.app, light_config)
            frame.show()
            holder.show()
            self.app.processEvents()

            self.assertIn("border: none", frame.styleSheet())
            self.assertIn("border-radius: 2px", frame.styleSheet())
            self.assertIn("QGroupBox { border: none; border-radius: 2px; }", holder.styleSheet())
            self.assertIn("QPushButton { border: 2px solid #dcdde1; border-radius: 10px; }", holder.styleSheet())
            self.assertIn("QGroupBox::title { border: 1px solid #dcdde1; }", holder.styleSheet())
        finally:
            frame.deleteLater()
            holder.deleteLater()
            sync_application_inline_styles(self.app, light_config)

    def test_inline_container_flattening_survives_dark_to_light_theme_switch(self):
        dark_config = ensure_ui_customization({"ui_customization": {"active_theme": DARK_THEME_NAME}})
        light_config = ensure_ui_customization({})
        frame = QFrame()
        frame.setStyleSheet("QFrame { background-color: white; border: 1px solid #dcdde1; border-radius: 12px; }")

        try:
            sync_application_inline_styles(self.app, dark_config)
            frame.show()
            self.app.processEvents()
            self.assertIn("background-color: #17222c", frame.styleSheet())
            self.assertIn("border: none", frame.styleSheet())
            self.assertIn("border-radius: 2px", frame.styleSheet())

            sync_application_inline_styles(self.app, light_config)
            self.assertIn("background-color: white", frame.styleSheet())
            self.assertIn("border: none", frame.styleSheet())
            self.assertIn("border-radius: 2px", frame.styleSheet())
            self.assertNotIn("#17222c", frame.styleSheet())
        finally:
            frame.deleteLater()
            sync_application_inline_styles(self.app, light_config)

    def test_dark_theme_syncs_and_restores_existing_inline_styles(self):
        dark_config = ensure_ui_customization({"ui_customization": {"active_theme": DARK_THEME_NAME}})
        light_config = ensure_ui_customization({})
        widget = QWidget()
        widget.setStyleSheet("QWidget { background-color: white; color: #2c3e50; border: 1px solid #dcdde1; }")

        try:
            sync_application_inline_styles(self.app, dark_config)
            widget.show()
            self.app.processEvents()
            self.assertIn("#17222c", widget.styleSheet())
            self.assertIn("#eef4f8", widget.styleSheet())

            sync_application_inline_styles(self.app, light_config)
            self.assertIn("background-color: white", widget.styleSheet())
            self.assertIn("color: #2c3e50", widget.styleSheet())
        finally:
            widget.deleteLater()
            sync_application_inline_styles(self.app, light_config)

    def test_dark_theme_adapts_inline_styles_set_after_sync(self):
        dark_config = ensure_ui_customization({"ui_customization": {"active_theme": DARK_THEME_NAME}})
        light_config = ensure_ui_customization({})
        widget = QWidget()

        try:
            sync_application_inline_styles(self.app, dark_config)
            widget.show()
            widget.setStyleSheet("QWidget { background-color: #f4f7fa; color: #2c3e50; }")
            self.app.processEvents()

            self.assertIn("#111820", widget.styleSheet())
            self.assertIn("#eef4f8", widget.styleSheet())
        finally:
            widget.deleteLater()
            sync_application_inline_styles(self.app, light_config)

    def test_dark_theme_keeps_inline_input_styles_legible(self):
        dark_config = ensure_ui_customization({"ui_customization": {"active_theme": DARK_THEME_NAME}})
        light_config = ensure_ui_customization({})
        line_edit = QLineEdit()
        combo = QComboBox()
        line_edit.setStyleSheet("font-size: 14px; padding: 5px;")
        combo.setStyleSheet("QComboBox { font-size: 14px; padding: 5px; }")

        try:
            sync_application_inline_styles(self.app, dark_config)
            line_edit.show()
            combo.show()
            self.app.processEvents()

            self.assertIn("background-color: #17222c", line_edit.styleSheet())
            self.assertIn("color: #eef4f8", line_edit.styleSheet())
            self.assertIn("QComboBox { background-color: #17222c", combo.styleSheet())
            self.assertIn("selection-background-color: #204f55", combo.styleSheet())

            sync_application_inline_styles(self.app, light_config)
            self.assertEqual(line_edit.styleSheet(), "font-size: 14px; padding: 5px;")
            self.assertEqual(combo.styleSheet(), "QComboBox { font-size: 14px; padding: 5px; }")
        finally:
            line_edit.deleteLater()
            combo.deleteLater()
            sync_application_inline_styles(self.app, light_config)

    def test_application_theme_stylesheet_parses_for_common_inputs(self):
        config = {"ui_customization": {"active_theme": DARK_THEME_NAME}}
        stylesheet = build_application_stylesheet(ensure_ui_customization(config))
        messages = []
        previous_handler = qInstallMessageHandler(lambda _mode, _context, message: messages.append(message))
        root = QWidget()
        widgets = [QLineEdit(root), QComboBox(root), QDoubleSpinBox(root), QSpinBox(root), QWidget(root)]

        try:
            root.setStyleSheet(stylesheet)
            for widget in widgets:
                widget.setStyleSheet(stylesheet)
            self.app.processEvents()
        finally:
            qInstallMessageHandler(previous_handler)
            root.setStyleSheet("")
            root.deleteLater()

        self.assertFalse([message for message in messages if "stylesheet" in message.lower()])

    def test_duckdns_completion_persists_status_and_reenables_button(self):
        view = SimpleNamespace(
            config={},
            _duckdns_config_from_controls=MagicMock(
                return_value={"enabled": True, "domain": "shop", "token": "token"}
            ),
            update_duckdns_status_label=MagicMock(),
            btn_duckdns_update=MagicMock(),
            chk_duckdns_enabled=checked_widget(True),
            _write_config=MagicMock(),
        )
        result = {
            "success": True,
            "status": "updated",
            "message": "ok",
            "ip": "198.51.100.2",
            "updated_at": "2026-05-25T10:00:00",
        }

        with patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information:
            SettingsTab._on_duckdns_update_finished(view, result)

        self.assertEqual(view.config["duckdns"]["last_status"], "updated")
        self.assertEqual(view.config["duckdns"]["last_ip"], "198.51.100.2")
        view.btn_duckdns_update.setEnabled.assert_called_once_with(True)
        view._write_config.assert_called_once_with(show_success=False)
        information.assert_called_once()

    def test_manual_backup_routes_all_paths_and_password_to_backup_service(self):
        backup = MagicMock()
        backup.create_multi_backup.return_value = (True, ["ok"])
        view = SimpleNamespace(
            list_backup_paths=ListStore(["first", "second"]),
            inp_backup_password=text_widget("zip-password"),
            manager=SimpleNamespace(db=SimpleNamespace(_backup=backup)),
        )

        with patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information:
            SettingsTab.action_backup(view)

        backup.create_multi_backup.assert_called_once_with(
            ["first", "second"], "zip-password", is_auto=False
        )
        information.assert_called_once()

    def test_secret_field_toggle_masks_and_reveals_temporarily(self):
        field = QLineEdit()
        field.setEchoMode(QLineEdit.Password)
        button = QPushButton("Afficher")

        SettingsTab._toggle_secret_field_visibility(SimpleNamespace(), field, button, True)
        self.assertEqual(field.echoMode(), QLineEdit.Normal)
        self.assertEqual(button.text(), "Masquer")

        SettingsTab._toggle_secret_field_visibility(SimpleNamespace(), field, button, False)
        self.assertEqual(field.echoMode(), QLineEdit.Password)
        self.assertEqual(button.text(), "Afficher")


class WebAccessSettingsLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _view(self, password="", confirmation="", clear=False):
        return SimpleNamespace(
            clear_password=checked_widget(clear),
            password=text_widget(password),
            confirm_password=text_widget(confirmation),
            _configured=True,
            _refresh_status=MagicMock(),
        )

    def test_password_mismatch_rejects_update_without_setting_password(self):
        view = self._view("new-password", "different")
        with (
            patch("ui.widgets.settings.web_access_settings.QMessageBox.warning") as warning,
            patch("ui.widgets.settings.web_access_settings.set_web_password") as setter,
        ):
            self.assertFalse(WebAccessSettingsGroup.update_config(view, {}))
        warning.assert_called_once()
        setter.assert_not_called()

    def test_confirmed_password_updates_config_and_status(self):
        view = self._view("new-password", "new-password")
        config = {}
        with patch("ui.widgets.settings.web_access_settings.set_web_password") as setter:
            self.assertTrue(WebAccessSettingsGroup.update_config(view, config))
        setter.assert_called_once_with(config, "new-password")
        self.assertTrue(view._configured)
        view.password.clear.assert_called_once_with()
        view._refresh_status.assert_called_once_with()

    def test_clear_password_path_disables_web_access_credentials(self):
        view = self._view(clear=True)
        config = {"web_access": {"password_hash": "hash"}}
        with patch("ui.widgets.settings.web_access_settings.clear_web_password") as clearer:
            self.assertTrue(WebAccessSettingsGroup.update_config(view, config))
        clearer.assert_called_once_with(config)
        self.assertFalse(view._configured)

    def test_web_password_fields_are_masked_with_temporary_reveal_button(self):
        group = WebAccessSettingsGroup({})
        self.addCleanup(group.deleteLater)

        self.assertEqual(group.password.echoMode(), QLineEdit.Password)
        self.assertEqual(group.confirm_password.echoMode(), QLineEdit.Password)
        self.assertGreaterEqual(group.btn_toggle_password.minimumHeight(), 48)
        self.assertGreaterEqual(group.btn_keyboard.minimumHeight(), 48)

        group.btn_toggle_password.click()
        self.assertEqual(group.password.echoMode(), QLineEdit.Normal)
        self.assertEqual(group.confirm_password.echoMode(), QLineEdit.Normal)
        self.assertEqual(group.btn_toggle_password.text(), "Masquer")

        group.btn_toggle_password.click()
        self.assertEqual(group.password.echoMode(), QLineEdit.Password)
        self.assertEqual(group.confirm_password.echoMode(), QLineEdit.Password)


class UsersManagementLogicTests(unittest.TestCase):
    def _view(self, edit_id=None, password="password"):
        return SimpleNamespace(
            manager=SimpleNamespace(users=MagicMock()),
            current_edit_id=edit_id,
            inp_username=text_widget("  clerk  "),
            inp_fullname=text_widget("Counter Clerk"),
            inp_password=text_widget(password),
            combo_role=combo_widget("Sales"),
            chk_active=checked_widget(True),
            get_selected_permissions=MagicMock(return_value='["nav_sales"]'),
            load_users=MagicMock(),
            clear_form=MagicMock(),
        )

    def test_new_user_is_created_with_selected_permissions(self):
        view = self._view()

        UsersManagementView.save_user(view)

        view.manager.users.add_user.assert_called_once_with(
            "clerk", "password", "Counter Clerk", "Sales", permissions='["nav_sales"]'
        )
        view.load_users.assert_called_once_with()
        view.clear_form.assert_called_once_with()

    def test_existing_user_updates_permissions_and_non_empty_password(self):
        view = self._view(edit_id=8, password="changed")

        UsersManagementView.save_user(view)

        view.manager.users.update_user.assert_called_once_with(8, "Counter Clerk", "Sales", True)
        view.manager.users.update_permissions.assert_called_once_with(8, '["nav_sales"]')
        view.manager.users.change_password.assert_called_once_with(8, "changed")
        view.manager.users.add_user.assert_not_called()

    def test_new_user_without_password_is_rejected(self):
        view = self._view(password="")
        with patch("ui.widgets.settings.users_view.QMessageBox.warning") as warning:
            UsersManagementView.save_user(view)
        warning.assert_called_once()
        view.manager.users.add_user.assert_not_called()

    def test_permission_search_folds_accents_and_technical_prefix(self):
        self.assertTrue(UsersManagementView._permission_search_contains("Reglages generaux", "reglages"))
        self.assertTrue(UsersManagementView._permission_search_contains("Reglages", "Reglages"))
        self.assertEqual(
            UsersManagementView._normalise_permission_search(
                SimpleNamespace(_fold_search_text=UsersManagementView._fold_search_text),
                "Cle: nav_settings",
            ),
            "nav_settings",
        )


class SystemLogsLogicTests(unittest.TestCase):
    def test_filter_params_include_optional_selection_and_pagination(self):
        view = SimpleNamespace(
            date_start=MagicMock(),
            date_end=MagicMock(),
            page_size=50,
            current_page=3,
            combo_users=combo_widget(data=7),
            combo_modules=combo_widget(data="Sales"),
            combo_action_types=combo_widget("UPDATE"),
            search_box=text_widget(" invoice "),
        )
        view.date_start.date.return_value.toString.return_value = "2026-05-01"
        view.date_end.date.return_value.toString.return_value = "2026-05-25"

        params = SystemLogsTab.get_filter_params(view)

        self.assertEqual(params["offset"], 100)
        self.assertEqual(params["user_id"], 7)
        self.assertEqual(params["module_name"], "Sales")
        self.assertEqual(params["action_type"], "UPDATE")
        self.assertEqual(params["search_text"], "invoice")

    def test_load_data_populates_rows_and_sets_pagination_bounds(self):
        details = {"description": "x" * 80}
        manager = SimpleNamespace(system_log=MagicMock())
        manager.system_log.get_logs.return_value = [
            {
                "log_date": "2026-05-25",
                "username": "admin",
                "module": "Sales",
                "action": "UPDATE",
                "details_dict": details,
            }
        ]
        manager.system_log.get_total_logs_count.return_value = 120
        view = SimpleNamespace(
            manager=manager,
            get_filter_params=MagicMock(return_value={"limit": 50, "offset": 50}),
            current_logs_data=[],
            page_size=50,
            current_page=2,
            total_pages=1,
            lbl_page_info=MagicMock(),
            btn_prev=MagicMock(),
            btn_next=MagicMock(),
            table=TableStore(),
        )

        SystemLogsTab.load_data(view)

        self.assertEqual(view.total_pages, 3)
        view.btn_prev.setEnabled.assert_called_once_with(True)
        view.btn_next.setEnabled.assert_called_once_with(True)
        self.assertIn("admin", view.table.item(0, 1).text())
        self.assertTrue(view.table.item(0, 3).text().endswith("..."))


class PrinterSettingsLogicTests(unittest.TestCase):
    def test_thermal_themes_are_initialized_and_duplicated_independently(self):
        view = SimpleNamespace(config={"thermal_config": {"active_theme": "Default", "margin": 12}})
        view._theme_from_config = MethodType(ThermalPrinterTab._theme_from_config, view)
        view._apply_theme_to_config = MethodType(ThermalPrinterTab._apply_theme_to_config, view)
        ThermalPrinterTab._ensure_theme_config(view)

        view._theme_name_from_user = MagicMock(return_value="Receipt Copy")
        view._store_current_theme_from_widgets = MagicMock()
        view._refresh_theme_combo = MagicMock()
        ThermalPrinterTab.duplicate_theme(view)

        themes = view.config["thermal_config"]["themes"]
        themes["Receipt Copy"]["margin"] = 99
        self.assertEqual(themes["Default"]["margin"], 12)
        self.assertEqual(view.config["thermal_config"]["active_theme"], "Receipt Copy")

    def test_pdf_widgets_map_invoice_and_versement_display_settings(self):
        view = SimpleNamespace(
            pdf_config={},
            cmb_printer=combo_widget("Office PDF"),
            cmb_page_size=combo_widget("A4"),
            spin_margin=value_widget(9),
            lbl_logo_path=text_widget("Aucun logo"),
            spin_f_shop=value_widget(20),
            spin_f_title=value_widget(18),
            spin_f_norm=value_widget(11),
            spin_f_th=value_widget(10),
            spin_f_qr=value_widget(8),
            btn_c_text=MagicMock(),
            btn_c_th=MagicMock(),
            btn_c_green=MagicMock(),
            btn_c_red=MagicMock(),
            btn_c_header_text=MagicMock(),
            btn_c_header_bg=MagicMock(),
            inp_qr_link=text_widget("https://shop"),
            inp_qr_text=text_widget("Visit"),
            spin_qr_size=value_widget(60),
            chk_show_qr=checked_widget(True),
            cmb_inv_bc_mode=combo_widget("Texte"),
            chk_rc=checked_widget(True),
            chk_hist=checked_widget(False),
            chk_weight=checked_widget(True),
            chk_item_note=checked_widget(False),
            chk_col_code=checked_widget(True),
            cmb_code_format=combo_widget("Code-Barres"),
            chk_reste_weight=checked_widget(True),
            chk_versement_items_section=checked_widget(False),
            chk_versement_payment_rate=checked_widget(False),
            spin_item_bc_w=value_widget(70),
            spin_item_bc_h=value_widget(20),
            inp_t_facture=text_widget("FACTURE"),
            inp_t_vers=text_widget("BON DE VERSEMENT"),
            inp_t_vers_libre=text_widget("BON LIBRE"),
            inp_t_vers_product=text_widget("BON PRODUIT"),
            inp_t_credit=text_widget("CREDIT CLIENT"),
            inp_t_arrete=text_widget("Total"),
            inp_p_paid=text_widget("Paid"),
            inp_p_debt=text_widget("Debt"),
            inp_a_paid=text_widget("Arabic paid"),
            inp_a_debt=text_widget("Arabic debt"),
            inp_v_items_title=text_widget("MES ARTICLES"),
            inp_v_payments_title=text_widget("MES PAIEMENTS"),
            inp_v_label_article=text_widget("Produit"),
            inp_v_label_code=text_widget("Ref"),
            inp_v_label_total_weight=text_widget("Poids reserve"),
            inp_v_label_total_amount=text_widget("Total reserve"),
            inp_v_label_paid_amount=text_widget("Montant acquis"),
            inp_v_label_paid_weight=text_widget("Poids acquis"),
            inp_v_label_remaining_amount=text_widget("Montant restant"),
            inp_v_label_remaining_weight=text_widget("Poids restant"),
            inp_v_label_payment_date=text_widget("Date versement"),
            inp_v_label_payment_amount=text_widget("Montant verse"),
            inp_v_label_payment_weight=text_widget("Poids verse"),
            inp_v_label_payment_rate=text_widget("Cours paiement"),
            inp_v_summary_invoice=text_widget("Total bon"),
            inp_v_summary_total_weight=text_widget("Poids global"),
            inp_v_summary_total_paid=text_widget("Total client"),
            inp_v_summary_paid_weight=text_widget("Poids client"),
            inp_v_summary_remaining_weight=text_widget("Reste client"),
        )
        view.btn_c_text.property.return_value = "#111111"
        view.btn_c_th.property.return_value = "#eeeeee"
        view.btn_c_green.property.return_value = "#00aa00"
        view.btn_c_red.property.return_value = "#aa0000"
        view.btn_c_header_text.property.return_value = "#1f2937"
        view.btn_c_header_bg.property.return_value = "#fef3c7"

        PdfPrinterTab._write_widgets_to_config(view)

        self.assertEqual(view.pdf_config["texts"]["title_versement"], "BON DE VERSEMENT")
        self.assertEqual(view.pdf_config["texts"]["title_versement_libre"], "BON LIBRE")
        self.assertEqual(view.pdf_config["texts"]["title_versement_produit"], "BON PRODUIT")
        self.assertEqual(view.pdf_config["texts"]["title_credit_client"], "CREDIT CLIENT")
        self.assertEqual(view.pdf_config["colors"]["header_text"], "#1f2937")
        self.assertEqual(view.pdf_config["colors"]["header_bg"], "#fef3c7")
        self.assertFalse(view.pdf_config["display"]["show_history"])
        self.assertFalse(view.pdf_config["display"]["show_versement_items_section"])
        self.assertFalse(view.pdf_config["display"]["show_versement_payment_rate"])
        self.assertEqual(view.pdf_config["codes"]["invoice_barcode_mode"], "Texte")
        self.assertEqual(view.pdf_config["printer_name"], "Office PDF")
        self.assertEqual(view.pdf_config["texts"]["versement_items_section_title"], "MES ARTICLES")
        self.assertEqual(view.pdf_config["texts"]["versement_payments_section_title"], "MES PAIEMENTS")
        self.assertEqual(view.pdf_config["texts"]["versement_label_payment_rate"], "Cours paiement")
        self.assertEqual(view.pdf_config["texts"]["versement_summary_total_paid"], "Total client")

    def test_pdf_printer_list_refreshes_detected_printers(self):
        class ComboStore:
            def __init__(self):
                self.items = []
                self.current_text = ""

            def currentText(self):
                return self.current_text

            def blockSignals(self, _blocked):
                pass

            def clear(self):
                self.items = []
                self.current_text = ""

            def addItem(self, item):
                self.items.append(item)

            def addItems(self, items):
                self.items.extend(items)

            def findText(self, text):
                try:
                    return self.items.index(text)
                except ValueError:
                    return -1

            def setCurrentText(self, text):
                self.current_text = text

        class LabelStore:
            def __init__(self):
                self.text = ""

            def setText(self, text):
                self.text = text

        view = SimpleNamespace(
            pdf_config={"printer_name": "Old PDF"},
            cmb_printer=ComboStore(),
            lbl_printer_status=LabelStore(),
            get_system_printers=lambda: ["Office PDF", "Laser"],
        )
        view._set_combo_text = MethodType(PdfPrinterTab._set_combo_text, view)
        view._update_printer_status = MethodType(PdfPrinterTab._update_printer_status, view)

        PdfPrinterTab.refresh_printer_list(view, "Office PDF")

        self.assertEqual(view.cmb_printer.items, ["", "Office PDF", "Laser"])
        self.assertEqual(view.cmb_printer.currentText(), "Office PDF")
        self.assertEqual(view.lbl_printer_status.text, "Imprimante selectionnee disponible.")

    def test_thermal_runtime_config_uses_active_theme_values(self):
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with open("config.json", "w", encoding="utf-8") as handle:
                    json.dump(
                        {
                            "thermal_config": {
                                "active_theme": "Receipt",
                                "store_name": "Old Store",
                                "show_barcode": True,
                                "themes": {
                                    "Receipt": {
                                        "store_name": "Active Store",
                                        "show_barcode": False,
                                        "qr_pos": "Désactivé",
                                    }
                                },
                            }
                        },
                        handle,
                    )

                config = print_functions.get_thermal_config()
            finally:
                os.chdir(original_cwd)

        self.assertEqual(config["store_name"], "Active Store")
        self.assertFalse(config["show_barcode"])
        self.assertEqual(config["qr_pos"], "Désactivé")

    def test_label_defaults_add_missing_elements_and_remove_invalid_theme(self):
        view = SimpleNamespace(cfg={"themes": {"broken": "value"}, "active_theme": "Custom"})
        for name in (
            "_element_defaults",
            "_ensure_theme_defaults",
            "_theme_from_config",
            "_apply_theme_to_config",
        ):
            setattr(view, name, MethodType(getattr(LabelPrinterSettingsTab, name), view))

        LabelPrinterSettingsTab._ensure_config_defaults(view)

        self.assertNotIn("broken", view.cfg["themes"])
        self.assertIn("Custom", view.cfg["themes"])
        self.assertIn("weight", view.cfg["elements"])
        self.assertEqual(view.cfg["elements"]["barcode"]["height_mm"], 6)


class InterfaceCustomizationLogicTests(unittest.TestCase):
    def test_qss_profile_storage_normalizes_name_and_activates_profile(self):
        view = SimpleNamespace(ui_config={}, _refresh_qss_profile_combo=MagicMock())
        view._qss_profiles = MethodType(InterfaceCustomizationTab._qss_profiles, view)

        result = InterfaceCustomizationTab._store_qss_profile(view, "  Store   Theme  ", "QWidget {}")

        self.assertTrue(result)
        self.assertEqual(view.ui_config["qss_profiles"]["Store Theme"], "QWidget {}")
        self.assertEqual(view.ui_config["active_qss_profile"], "Store Theme")
        view._refresh_qss_profile_combo.assert_called_once_with("Store Theme")

    def test_structure_override_records_visibility_text_and_state_description(self):
        view = SimpleNamespace(
            ui_config={"element_overrides": {}},
            chk_structure_visible=checked_widget(False),
            chk_structure_enabled=checked_widget(True),
            inp_structure_text=text_widget("Hidden action"),
            inp_structure_tooltip=text_widget(""),
        )

        override = InterfaceCustomizationTab._current_structure_override(view)
        InterfaceCustomizationTab._set_structure_override(view, "action.sale", override)
        status = InterfaceCustomizationTab._structure_state_text(view, "action.sale")

        self.assertEqual(override, {"visible": False, "text": "Hidden action"})
        self.assertEqual(status, "Masque, Texte")

    def test_layout_helpers_move_and_toggle_keys_without_duplicates(self):
        values = ["a", "b", "c"]
        self.assertTrue(InterfaceCustomizationTab._move_list_item(SimpleNamespace(), values, 1, -1))
        self.assertEqual(values, ["b", "a", "c"])
        InterfaceCustomizationTab._toggle_key_in_list(SimpleNamespace(), values, "a")
        InterfaceCustomizationTab._toggle_key_in_list(SimpleNamespace(), values, "d")
        self.assertEqual(values, ["b", "c", "d"])


if __name__ == "__main__":
    unittest.main()
