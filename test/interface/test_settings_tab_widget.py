import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QWidget,
)

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from ui.ui_customization import DARK_THEME_NAME, DEFAULT_THEME_NAME
from ui.widgets.settings.settings_tab import DuckDnsUpdateThread, SettingsTab


class _FakeCursor:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.executed = []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchall(self):
        return list(self.rows)


class _FakeConnection:
    def __init__(self, rows=None):
        self.cursor_obj = _FakeCursor(rows)

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _tb):
        return False

    def cursor(self, dictionary=False):
        self.cursor_dictionary = dictionary
        return self.cursor_obj


class _FakeDB:
    def __init__(self, rows=None):
        self.connection = _FakeConnection(rows)
        self._backup = MagicMock()
        self.restore_from_archive_zip_destructive = MagicMock()
        self.truncate_all_tables = MagicMock()

    def get_db_connection(self):
        return self.connection


class _SettingsMainWindow(QWidget):
    def __init__(self, child=None, role="Admin", discovery_counts=None):
        super().__init__()
        self.current_user = {"role": role}
        self.applied_ui_configs = []
        self.auto_backup_calls = 0
        self.duckdns_calls = 0
        self.zoom_scale = None
        self.refresh_ui_scaling = MagicMock()
        self.save_zoom_setting = MagicMock()
        self.refresh_auto_permission_discovery_now = MagicMock(
            return_value=discovery_counts or {"tables": 1, "columns": 2, "items": 3}
        )
        if child is not None:
            child.setParent(self)

    def apply_ui_customization_config(self, config):
        self.applied_ui_configs.append(config)

    def setup_auto_backup_timer(self):
        self.auto_backup_calls += 1

    def setup_duckdns_timer(self):
        self.duckdns_calls += 1


class SettingsTabWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.widgets = []
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.config_path = os.path.join(self.temp_dir.name, "config.json")
        self.icon_patch = patch(
            "ui.widgets.settings.settings_tab.qta.icon",
            return_value=QIcon(),
        )
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)
        self.defer_patch = patch("ui.widgets.settings.settings_tab.defer_initial_load")
        self.defer_initial_load = self.defer_patch.start()
        self.addCleanup(self.defer_patch.stop)
        self.config_patch = patch("ui.widgets.settings.settings_tab.CONFIG_FILE", self.config_path)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)

    def tearDown(self):
        for widget in self.widgets:
            widget.close()
            widget.deleteLater()

    def _manager(self, rows=None):
        return SimpleNamespace(db=_FakeDB(rows))

    def _settings(self, rows=None):
        settings = SettingsTab(self._manager(rows))
        self.widgets.append(settings)
        return settings

    def _button_by_text_prefix(self, root, prefix):
        matches = [
            button for button in root.findChildren(QPushButton)
            if button.text().startswith(prefix)
        ]
        self.assertEqual(len(matches), 1, prefix)
        return matches[0]

    def test_constructor_builds_core_tabs_and_lazy_placeholders_without_db_load(self):
        settings = self._settings()

        self.assertIsInstance(settings.tabs, QTabWidget)
        titles = [settings.tabs.tabText(index) for index in range(settings.tabs.count())]
        self.assertEqual(
            titles,
            [
                "Général",
                "Affichage",
                "Interface",
                "Imprimante Thermique",
                "Imprimante Etiquettes",
                "Parametres PDF",
                "Base de Données",
            ],
        )
        self.assertIs(settings.tab_general, settings.tabs.widget(0))
        self.assertIs(settings.tab_graphics, settings.tabs.widget(1))
        self.assertIs(settings.tab_db, settings.tabs.widget(6))
        self.assertIsInstance(settings.tab_general, QScrollArea)
        self.assertIsInstance(settings.tab_graphics, QScrollArea)
        self.assertIsInstance(settings.tab_db, QScrollArea)
        self.defer_initial_load.assert_called_once_with(settings, settings.refresh_data)

        lazy_widget = settings.tabs.widget(2)
        self.assertEqual(lazy_widget._lazy_attr_name, "tab_interface_customization")
        self.assertTrue(callable(lazy_widget._lazy_factory))
        self.assertIn("charge", lazy_widget.findChild(QLabel).text())
        self.assertIs(settings._load_lazy_tab_at(0), settings.tab_general)

    def test_lazy_tabs_replace_placeholder_and_store_created_widget(self):
        settings = self._settings()
        created = QWidget()
        self.widgets.append(created)
        settings.tabs.widget(2)._lazy_factory = MagicMock(return_value=created)

        built = settings._load_lazy_tab_at(2)

        self.assertIs(built, created)
        self.assertIs(settings.tab_interface_customization, created)
        self.assertIs(settings.tabs.widget(2), created)
        self.assertEqual(settings.tabs.tabText(2), "Interface")

    def test_lazy_tab_factories_build_expected_setting_widgets(self):
        settings = self._settings()
        interface_tab = QWidget()
        thermal_tab = QWidget()
        label_tab = QWidget()
        pdf_tab = QWidget()
        self.widgets.extend([interface_tab, thermal_tab, label_tab, pdf_tab])

        with (
            patch("ui.widgets.settings.interface_customization_tab.InterfaceCustomizationTab", return_value=interface_tab) as interface_type,
            patch("ui.widgets.settings.thermal_printer_tab.ThermalPrinterTab", return_value=thermal_tab) as thermal_type,
            patch("ui.widgets.settings.label_printer_tab.LabelPrinterSettingsTab", return_value=label_tab) as label_type,
            patch("ui.widgets.settings.pdf_printer_tab.PdfPrinterTab", return_value=pdf_tab) as pdf_type,
        ):
            self.assertIs(settings._create_interface_customization_tab(), interface_tab)
            self.assertIs(settings._create_thermal_printer_tab(), thermal_tab)
            self.assertIs(settings._create_label_printer_tab(), label_tab)
            self.assertIs(settings._create_pdf_printer_tab(), pdf_tab)

        interface_type.assert_called_once_with(settings.config, settings.save_config)
        thermal_type.assert_called_once_with(settings.config, settings.save_config)
        label_type.assert_called_once_with(settings.config["label_config"], settings.save_config)
        pdf_type.assert_called_once_with(settings.config, settings.save_config)

    def test_general_tab_controls_duckdns_and_default_metals(self):
        settings = self._settings()

        self.assertEqual(settings.inp_shop_name.text(), "Bijouterie GoldShop")
        self.assertEqual(settings.inp_invoice_path.text(), "./factures")
        self.assertIsInstance(settings.chk_duckdns_enabled, QCheckBox)
        self.assertFalse(settings.chk_duckdns_enabled.isChecked())
        self.assertFalse(settings.inp_duckdns_domain.isEnabled())
        self.assertFalse(settings.btn_duckdns_update.isEnabled())
        self.assertEqual(settings.inp_duckdns_token.echoMode(), QLineEdit.Password)
        self.assertIn("Aucune", settings.lbl_duckdns_status.text())

        settings.chk_duckdns_enabled.setChecked(True)
        self.assertTrue(settings.inp_duckdns_domain.isEnabled())
        self.assertTrue(settings.btn_duckdns_update.isEnabled())
        settings.btn_duckdns_toggle_token.click()
        self.assertEqual(settings.inp_duckdns_token.echoMode(), QLineEdit.Normal)
        self.assertEqual(settings.btn_duckdns_toggle_token.text(), "Masquer")

        self.assertEqual(settings.combo_default_gold.itemData(0), 730.0)
        self.assertEqual(settings.combo_default_silver.itemData(0), 925.0)

    def test_virtual_keyboard_is_created_once_and_reused_for_secret_fields(self):
        settings = self._settings()
        target = QLineEdit()
        self.widgets.append(target)
        keyboard = MagicMock()

        with patch("ui.tools.virtual_keyboard.VirtualKeyboardDialog", return_value=keyboard) as keyboard_type:
            settings._show_virtual_keyboard(target)
            settings._show_virtual_keyboard(target)

        keyboard_type.assert_called_once_with(settings)
        self.assertIs(settings._touch_keyboard, keyboard)
        self.assertEqual(keyboard.show.call_count, 2)
        self.assertEqual(keyboard.raise_.call_count, 2)

    def test_refresh_data_loads_database_metals_and_keeps_configured_selection(self):
        settings = self._settings([
            {"name": "Or 750", "purity_value": 750},
            {"name": "Argent 900", "purity_value": 900},
        ])
        settings.config["default_gold_purity"] = 750.0
        settings.config["default_silver_purity"] = 900.0

        settings.refresh_data()

        self.assertGreaterEqual(settings.combo_default_gold.count(), 3)
        self.assertEqual(settings.combo_default_gold.currentData(), 750.0)
        self.assertEqual(settings.combo_default_silver.currentData(), 900.0)
        cursor = settings.manager.db.connection.cursor_obj
        self.assertIn("MetalTypes", cursor.executed[0][0])

    def test_graphics_tab_controls_zoom_theme_keyboard_and_permissions_refresh_button(self):
        settings = self._settings()

        self.assertIsInstance(settings.combo_app_theme, QComboBox)
        self.assertEqual(settings.combo_app_theme.itemData(0), DEFAULT_THEME_NAME)
        self.assertEqual(settings.combo_app_theme.itemData(1), DARK_THEME_NAME)
        self.assertIsInstance(settings.slider_zoom, QSlider)
        self.assertIsInstance(settings.spin_zoom, QSpinBox)
        self.assertEqual(settings.slider_zoom.minimum(), 60)
        self.assertEqual(settings.slider_zoom.maximum(), 180)
        settings.slider_zoom.setValue(135)
        self.assertEqual(settings.spin_zoom.value(), 135)
        settings.spin_zoom.setValue(95)
        self.assertEqual(settings.slider_zoom.value(), 95)

        self.assertFalse(settings.chk_auto_virtual_keyboard.isChecked())
        self.assertTrue(settings.chk_vkb_line_edit.isChecked())
        self.assertFalse(settings.chk_vkb_spin_box.isChecked())
        self.assertEqual(
            settings.btn_refresh_auto_permissions.text(),
            "Actualiser les permissions des tableaux",
        )

    def test_database_tab_backup_controls_and_buttons_are_wired(self):
        settings = self._settings()

        self.assertIsInstance(settings.list_backup_paths, QListWidget)
        self.assertEqual(settings.list_backup_paths.count(), 0)
        self.assertIsInstance(settings.chk_auto_backup, QCheckBox)
        self.assertIsInstance(settings.spin_interval, QDoubleSpinBox)
        self.assertFalse(settings.spin_interval.isEnabled())
        self.assertFalse(settings.inp_backup_password.isEnabled())
        self.assertEqual(settings.inp_backup_password.echoMode(), QLineEdit.Password)
        settings.chk_auto_backup.setChecked(True)
        self.assertTrue(settings.spin_interval.isEnabled())
        self.assertTrue(settings.inp_backup_password.isEnabled())
        settings.btn_backup_toggle_password.click()
        self.assertEqual(settings.inp_backup_password.echoMode(), QLineEdit.Normal)
        self.assertEqual(settings.btn_backup_toggle_password.text(), "Masquer")

        self.assertIsNotNone(self._button_by_text_prefix(settings.tab_db, " Ajouter"))
        self.assertIsNotNone(self._button_by_text_prefix(settings.tab_db, " Supprimer"))
        self.assertIsNotNone(self._button_by_text_prefix(settings.tab_db, " Cr"))

    def test_add_remove_backup_path_avoids_duplicates_and_handles_no_selection(self):
        settings = self._settings()

        with patch("ui.widgets.settings.settings_tab.QFileDialog.getExistingDirectory", return_value="C:/backup"):
            settings.add_backup_path()
            settings.add_backup_path()

        self.assertEqual(settings.list_backup_paths.count(), 1)
        settings.remove_backup_path()
        self.assertEqual(settings.list_backup_paths.count(), 1)
        settings.list_backup_paths.setCurrentRow(0)
        settings.remove_backup_path()
        self.assertEqual(settings.list_backup_paths.count(), 0)

    def test_sync_and_write_config_collects_all_loaded_controls_and_notifies_main_window(self):
        settings = self._settings()
        main_window = _SettingsMainWindow(settings)
        self.widgets.append(main_window)
        settings.inp_shop_name.setText("Gold HQ")
        settings.inp_shop_address.setText("Street 1")
        settings.inp_shop_phone.setText("555")
        settings.inp_shop_rc.setText("RC")
        settings.inp_shop_nif.setText("NIF")
        settings.inp_currency.setText("DZD")
        settings.inp_invoice_path.setText("exports")
        settings.chk_duckdns_enabled.setChecked(True)
        settings.inp_duckdns_domain.setText("shop")
        settings.inp_duckdns_token.setText("token")
        settings.combo_app_theme.setCurrentIndex(settings.combo_app_theme.findData(DARK_THEME_NAME))
        settings.spin_zoom.setValue(125)
        settings.chk_auto_virtual_keyboard.setChecked(True)
        settings.chk_vkb_text_edit.setChecked(False)
        settings.list_backup_paths.addItem("backup-a")
        settings.chk_auto_backup.setChecked(True)
        settings.spin_interval.setValue(20.5)
        settings.inp_backup_password.setText("zip-key")
        settings.tab_thermal_printer = MagicMock()
        settings.tab_label_printer = MagicMock()
        settings.tab_pdf_printer = MagicMock()
        settings.tab_interface_customization = MagicMock()

        with (
            patch("ui.widgets.settings.web_access_settings.set_web_password", return_value=True),
            patch("ui.widgets.settings.web_access_settings.QMessageBox.warning") as web_warning,
            patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information,
            patch("ui.tools.virtual_keyboard.configure_auto_virtual_keyboard") as configure_keyboard,
        ):
            settings.save_config()

        self.assertFalse(web_warning.called)
        information.assert_called_once()
        with open(self.config_path, "r", encoding="utf-8") as handle:
            saved = __import__("json").load(handle)
        self.assertEqual(saved["shop_name"], "Gold HQ")
        self.assertEqual(saved["currency"], "DZD")
        self.assertEqual(saved["duckdns"]["domain"], "shop")
        self.assertEqual(saved["zoom_level"], 125)
        self.assertEqual(saved["backup_paths"], ["backup-a"])
        self.assertEqual(saved["auto_backup_password"], "zip-key")
        settings.tab_thermal_printer.update_config_dict.assert_called_once_with()
        settings.tab_label_printer.update_config_dict.assert_called_once_with()
        settings.tab_pdf_printer.update_config_dict.assert_called_once_with()
        settings.tab_interface_customization.update_config_dict.assert_called_once_with()
        self.assertEqual(main_window.auto_backup_calls, 1)
        self.assertEqual(main_window.duckdns_calls, 1)
        self.assertEqual(main_window.zoom_scale, 1.25)
        main_window.refresh_ui_scaling.assert_called()
        main_window.save_zoom_setting.assert_called()
        configure_keyboard.assert_called_once()

    def test_duckdns_update_validates_required_fields_and_starts_thread_when_valid(self):
        settings = self._settings()
        settings.chk_duckdns_enabled.setChecked(True)

        with patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning:
            settings.action_update_duckdns_now()
        warning.assert_called_once()

        settings.inp_duckdns_domain.setText("shop")
        with patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning:
            settings.action_update_duckdns_now()
        warning.assert_called_once()

        settings.inp_duckdns_token.setText("token")
        fake_thread = MagicMock()
        with patch("ui.widgets.settings.settings_tab.DuckDnsUpdateThread", return_value=fake_thread) as thread_type:
            settings.action_update_duckdns_now()

        thread_type.assert_called_once()
        self.assertFalse(settings.btn_duckdns_update.isEnabled())
        self.assertIn("Detection", settings.lbl_duckdns_status.text())
        fake_thread.result_ready.connect.assert_called_once_with(settings._on_duckdns_update_finished)
        fake_thread.finished.connect.assert_called_once_with(fake_thread.deleteLater)
        fake_thread.start.assert_called_once_with()

    def test_duckdns_update_thread_copies_config_and_emits_backend_result(self):
        source_config = {"domain": "shop", "nested": {"token": "secret"}}
        thread = DuckDnsUpdateThread(source_config, force=True)
        emitted = []
        thread.result_ready.connect(emitted.append)

        source_config["nested"]["token"] = "changed"
        with patch(
            "ui.widgets.settings.settings_tab.update_duckdns_record",
            return_value={"success": True, "ip": "203.0.113.9"},
        ) as updater:
            thread.run()

        updater.assert_called_once_with(
            {"domain": "shop", "nested": {"token": "secret"}},
            force=True,
        )
        self.assertEqual(emitted, [{"success": True, "ip": "203.0.113.9"}])

    def test_duckdns_update_finished_persists_success_or_warning_status(self):
        settings = self._settings()
        settings.chk_duckdns_enabled.setChecked(True)
        settings.inp_duckdns_domain.setText("shop")
        settings.inp_duckdns_token.setText("token")
        settings._write_config = MagicMock()

        with patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information:
            settings._on_duckdns_update_finished({
                "success": True,
                "status": "updated",
                "message": "ok",
                "ip": "203.0.113.4",
                "updated_at": "2026-06-07T10:00:00",
            })

        self.assertEqual(settings.config["duckdns"]["last_status"], "updated")
        self.assertIn("203.0.113.4", settings.lbl_duckdns_status.text())
        self.assertTrue(settings.btn_duckdns_update.isEnabled())
        settings._write_config.assert_called_once_with(show_success=False)
        information.assert_called_once()

        with patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning:
            settings._on_duckdns_update_finished({"success": False, "message": "bad token"})
        warning.assert_called_once()

    def test_manual_backup_restore_and_reset_paths_report_expected_outcomes(self):
        settings = self._settings()
        settings.list_backup_paths.addItem("C:/backup")
        settings.inp_backup_password.setText("zip")
        settings.manager.db._backup.create_multi_backup.return_value = (True, ["ok"])

        with patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information:
            settings.action_backup()
        settings.manager.db._backup.create_multi_backup.assert_called_once_with(
            ["C:/backup"], "zip", is_auto=False
        )
        information.assert_called_once()

        settings.manager.db.restore_from_archive_zip_destructive.return_value = (True, "done")
        with (
            patch("ui.widgets.settings.settings_tab.QFileDialog.getOpenFileName", return_value=("C:/backup/file.zip", "")),
            patch("ui.widgets.settings.settings_tab.QMessageBox.warning", return_value=QMessageBox.Yes) as restore_question,
            patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information,
        ):
            settings.action_restore()
        restore_question.assert_called_once()
        settings.manager.db.restore_from_archive_zip_destructive.assert_called_once_with("C:/backup/file.zip")
        information.assert_called_once()

        settings.manager.db.truncate_all_tables.return_value = (True, "ok")
        with (
            patch("ui.widgets.settings.settings_tab.QMessageBox.critical", return_value=QMessageBox.Yes) as critical,
            patch("ui.widgets.settings.settings_tab.QInputDialog.getText", return_value=("admin-pass", True)),
            patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information,
            patch("ui.widgets.settings.settings_tab.sys.exit") as exit_call,
        ):
            settings.action_reset_db()
        critical.assert_called_once()
        settings.manager.db.truncate_all_tables.assert_called_once_with("admin-pass")
        information.assert_called_once()
        exit_call.assert_called_once_with(0)

    def test_manual_backup_reports_empty_unavailable_and_failed_backup_paths(self):
        settings = self._settings()

        with patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning:
            settings.action_backup()
        warning.assert_called_once()

        settings.list_backup_paths.addItem("C:/backup")
        delattr(settings.manager.db, "_backup")
        with patch("ui.widgets.settings.settings_tab.QMessageBox.critical") as critical:
            settings.action_backup()
        critical.assert_called_once()

        settings.manager.db._backup = MagicMock()
        settings.manager.db._backup.create_multi_backup.return_value = (False, ["failed"])
        with patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning:
            settings.action_backup()
        warning.assert_called_once()

    def test_restore_and_reset_cancelled_or_unavailable_paths_do_not_mutate_database(self):
        settings = self._settings()

        with patch("ui.widgets.settings.settings_tab.QFileDialog.getOpenFileName", return_value=("", "")):
            settings.action_restore()
        settings.manager.db.restore_from_archive_zip_destructive.assert_not_called()

        with patch("ui.widgets.settings.settings_tab.QMessageBox.critical", return_value=QMessageBox.No):
            settings.action_reset_db()
        settings.manager.db.truncate_all_tables.assert_not_called()

        with (
            patch("ui.widgets.settings.settings_tab.QMessageBox.critical", return_value=QMessageBox.Yes),
            patch("ui.widgets.settings.settings_tab.QInputDialog.getText", return_value=("", True)),
            patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning,
        ):
            settings.action_reset_db()
        warning.assert_called_once()
        settings.manager.db.truncate_all_tables.assert_not_called()

    def test_refresh_auto_permissions_requires_admin_and_refreshes_open_user_views(self):
        settings = self._settings()
        non_admin_window = _SettingsMainWindow(settings, role="Seller")
        self.widgets.append(non_admin_window)

        with patch("ui.widgets.settings.settings_tab.QMessageBox.warning") as warning:
            settings.refresh_auto_permissions_catalog()
        warning.assert_called_once()
        non_admin_window.refresh_auto_permission_discovery_now.assert_not_called()

        admin_window = _SettingsMainWindow(settings, role="Admin", discovery_counts={"tables": 2, "columns": 5, "items": 8})
        self.widgets.append(admin_window)
        user_view = QWidget(admin_window)
        user_view.__class__ = type("UsersManagementView", (QWidget,), {})
        user_view.refresh_view_data = MagicMock()
        with (
            patch("ui.widgets.settings.settings_tab.QApplication.setOverrideCursor") as set_cursor,
            patch("ui.widgets.settings.settings_tab.QApplication.restoreOverrideCursor") as restore_cursor,
            patch("ui.widgets.settings.settings_tab.QMessageBox.information") as information,
        ):
            settings.refresh_auto_permissions_catalog()

        set_cursor.assert_called_once_with(Qt.WaitCursor)
        restore_cursor.assert_called_once_with()
        admin_window.refresh_auto_permission_discovery_now.assert_called_once_with()
        user_view.refresh_view_data.assert_called_once_with()
        information.assert_called_once()

    def test_load_config_merges_existing_file_and_get_system_printers_is_resilient(self):
        with open(self.config_path, "w", encoding="utf-8") as handle:
            handle.write('{"shop_name": "Loaded", "print_settings": {"default": {"margin": 99}}}')

        settings = self._settings()

        self.assertEqual(settings.config["shop_name"], "Loaded")
        self.assertEqual(settings.config["print_settings"]["default"]["margin"], 99)
        with patch("ui.widgets.settings.settings_tab.QPrinterInfo.availablePrinterNames", return_value=["A", "B"]):
            self.assertEqual(settings.get_system_printers(), ["A", "B"])
        with patch("ui.widgets.settings.settings_tab.QPrinterInfo.availablePrinterNames", side_effect=RuntimeError("boom")):
            self.assertEqual(settings.get_system_printers(), [])


if __name__ == "__main__":
    unittest.main()
