import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from ui.widgets.settings.thermal_printer_tab import LogoSettingsDialog, ThermalPrinterTab


def tiny_image(width=24, height=12, color=QColor("black")):
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(color)
    return image


class ThermalPrinterTabWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _make_tab(self, config=None, save_callback=None, printers=None):
        cfg = config or {"thermal_config": {"printer_name": "Thermal-80"}}
        callback = save_callback or MagicMock()
        qr_mock = MagicMock(return_value=tiny_image(20, 20, QColor("white")))
        barcode_mock = MagicMock(return_value=tiny_image(80, 20, QColor("black")))
        patches = [
            patch.object(ThermalPrinterTab, "get_system_printers", return_value=printers or ["Thermal-80"]),
            patch.object(ThermalPrinterTab, "generate_qr_image", qr_mock),
            patch.object(ThermalPrinterTab, "generate_barcode_image", barcode_mock),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        tab = ThermalPrinterTab(cfg, callback)
        self.addCleanup(tab.close)
        return tab, cfg, callback, qr_mock, barcode_mock

    def test_initializes_theme_config_and_saves_widget_values(self):
        config = {
            "thermal_config": {
                "active_theme": "Counter",
                "printer_name": "Thermal-80",
                "store_name": "Old Store",
                "margin": 12,
                "themes": {},
            }
        }
        save_callback = MagicMock()
        tab, cfg, callback, _qr, _barcode = self._make_tab(config, save_callback)

        tab.inp_name.setText("GoldShop Touch")
        tab.inp_activity.setText("Vente bijoux")
        tab.inp_address.setText("Jijel")
        tab.inp_phone.setText("031")
        tab.inp_mobile.setText("0555")
        tab.inp_qr_link.setText("https://example.test")
        tab.inp_qr_text.setText("Scan me")
        tab.cmb_qr_pos.setCurrentIndex(0)
        tab.chk_show_barcode.setChecked(False)
        tab.chk_show_item_barcode.setChecked(False)
        tab.chk_show_weight.setChecked(False)
        tab.chk_show_history.setChecked(False)
        tab.spin_w.setValue(420)
        tab.spin_cx.setValue(210)
        tab.spin_m.setValue(8)
        tab.spin_f_title.setValue(28)
        tab.spin_f_norm.setValue(18)
        tab.spin_barcode_height.setValue(36)
        tab.spin_qr_size.setValue(64)
        tab.save_config_local()

        tc = cfg["thermal_config"]
        self.assertEqual(tc["active_theme"], "Counter")
        self.assertEqual(tc["store_name"], "GoldShop Touch")
        self.assertEqual(tc["activity"], "Vente bijoux")
        self.assertEqual(tc["qr_link"], "https://example.test")
        self.assertEqual(tc["qr_size"], 64)
        self.assertFalse(tc["show_barcode"])
        self.assertFalse(tc["show_item_barcode"])
        self.assertFalse(tc["show_weight"])
        self.assertFalse(tc["show_history"])
        self.assertEqual(tc["page_width"], 420)
        self.assertEqual(tc["font_normal"], 18)
        self.assertIn("Counter", tc["themes"])
        callback.assert_called_once_with()

    def test_generate_preview_covers_facture_versement_and_rapid_modes(self):
        tab, _cfg, _callback, qr_mock, barcode_mock = self._make_tab()
        tab.inp_qr_link.setText("https://goldshop.test")
        tab.chk_show_barcode.setChecked(True)
        tab.chk_show_item_barcode.setChecked(True)
        tab.chk_show_weight.setChecked(True)
        tab.chk_show_history.setChecked(True)

        tab.cmb_test_mode.setCurrentIndex(0)
        tab.generate_preview()
        self.assertFalse(tab.lbl_preview.pixmap().isNull())
        self.assertTrue(any(call.args[0] == "F-000006" for call in barcode_mock.call_args_list))

        tab.cmb_test_mode.setCurrentIndex(1)
        tab.generate_preview()
        self.assertTrue(any(call.args[0] == "V-000016" for call in barcode_mock.call_args_list))

        tab.chk_show_barcode.setChecked(False)
        tab.chk_show_item_barcode.setChecked(False)
        tab.cmb_qr_pos.setCurrentIndex(1)
        tab.cmb_test_mode.setCurrentIndex(2)
        tab.generate_preview()
        self.assertFalse(tab.lbl_preview.pixmap().isNull())
        self.assertTrue(qr_mock.called)

        tab.chk_show_barcode.setChecked(True)
        tab.generate_preview()
        self.assertTrue(any(call.args[0] == "TR-20260416" for call in barcode_mock.call_args_list))

    def test_theme_lifecycle_creates_duplicates_renames_switches_and_deletes(self):
        tab, cfg, _callback, _qr, _barcode = self._make_tab()

        with patch.object(tab, "_theme_name_from_user", return_value="Receipt"):
            tab.create_theme()
        self.assertEqual(tab.current_theme_name, "Receipt")
        self.assertIn("Receipt", cfg["thermal_config"]["themes"])

        tab.spin_m.setValue(33)
        with patch.object(tab, "_theme_name_from_user", return_value="Receipt Copy"):
            tab.duplicate_theme()
        self.assertEqual(tab.current_theme_name, "Receipt Copy")
        self.assertEqual(cfg["thermal_config"]["themes"]["Receipt Copy"]["margin"], 33)

        with patch.object(tab, "_theme_name_from_user", return_value="Renamed Receipt"):
            tab.rename_theme()
        self.assertEqual(tab.current_theme_name, "Renamed Receipt")
        self.assertNotIn("Receipt Copy", cfg["thermal_config"]["themes"])

        cfg["thermal_config"]["themes"]["Plain"] = {
            "printer_name": "Thermal-80",
            "store_name": "Plain Store",
            "margin": 7,
            "page_width": 360,
            "center_x": 180,
            "font_title": 24,
            "font_normal": 16,
            "show_barcode": False,
            "show_history": False,
            "show_item_barcode": False,
            "show_weight": False,
        }
        tab._refresh_theme_combo()
        tab.on_theme_changed("Plain")
        self.assertEqual(tab.current_theme_name, "Plain")
        self.assertEqual(tab.inp_name.text(), "Plain Store")
        self.assertEqual(tab.spin_m.value(), 7)
        self.assertFalse(tab.chk_show_barcode.isChecked())

        with patch("ui.widgets.settings.thermal_printer_tab.QMessageBox.question", return_value=QMessageBox.Yes):
            tab.delete_theme()
        self.assertNotIn("Plain", cfg["thermal_config"]["themes"])
        self.assertIn(tab.current_theme_name, cfg["thermal_config"]["themes"])

    def test_theme_validation_rejects_empty_duplicate_and_last_delete(self):
        tab, _cfg, _callback, _qr, _barcode = self._make_tab()

        with patch("ui.widgets.settings.thermal_printer_tab.QInputDialog.getText", return_value=("", True)), patch(
            "ui.widgets.settings.thermal_printer_tab.QMessageBox.warning"
        ) as warning:
            self.assertIsNone(tab._theme_name_from_user("Title", "Label"))
        warning.assert_called_once()

        with patch.object(tab, "_theme_name_from_user", return_value=tab.current_theme_name), patch(
            "ui.widgets.settings.thermal_printer_tab.QMessageBox.warning"
        ) as warning:
            tab.create_theme()
        warning.assert_called_once()

        tab.config["thermal_config"]["themes"] = {
            tab.current_theme_name: tab.config["thermal_config"]["themes"][tab.current_theme_name]
        }
        with patch("ui.widgets.settings.thermal_printer_tab.QMessageBox.warning") as warning:
            tab.delete_theme()
        warning.assert_called_once()

    def test_logo_actions_update_settings_and_preview(self):
        tab, _cfg, _callback, _qr, _barcode = self._make_tab()
        with tempfile.TemporaryDirectory() as directory:
            logo_path = os.path.join(directory, "logo.png")
            image = QImage(6, 4, QImage.Format_RGB32)
            image.fill(QColor("white"))
            self.assertTrue(image.save(logo_path))

            with patch(
                "ui.widgets.settings.thermal_printer_tab.QFileDialog.getOpenFileName",
                return_value=(logo_path, "Images (*.png)"),
            ):
                tab.browse_logo_file()
            self.assertEqual(tab.lbl_logo.text(), logo_path)
            self.assertEqual(tab.logo_settings, {"scale": 100, "threshold": 127})

            class AcceptedLogoDialog:
                def __init__(self, *_args, **_kwargs):
                    pass

                def exec(self):
                    return QDialog.Accepted

                def get_final_settings(self):
                    return {"scale": 75, "threshold": 80}

            with patch("ui.widgets.settings.thermal_printer_tab.LogoSettingsDialog", AcceptedLogoDialog):
                tab.open_logo_dialog()
            self.assertEqual(tab.logo_settings, {"scale": 75, "threshold": 80})

            tab.generate_preview()
            self.assertFalse(tab.lbl_preview.pixmap().isNull())

        tab.clear_logo()
        self.assertEqual(tab.lbl_logo.text(), "Aucun logo")

    def test_open_logo_dialog_warns_when_logo_missing(self):
        tab, _cfg, _callback, _qr, _barcode = self._make_tab()
        tab.lbl_logo.setText("missing-logo.png")

        with patch("ui.widgets.settings.thermal_printer_tab.QMessageBox.warning") as warning:
            tab.open_logo_dialog()

        warning.assert_called_once()

    def test_execute_real_print_validates_printer_and_uses_selected_width(self):
        tab, _cfg, _callback, _qr, _barcode = self._make_tab()

        tab.cmb_printer.setCurrentText("")
        with patch("ui.widgets.settings.thermal_printer_tab.QMessageBox.warning") as warning:
            tab.execute_real_print()
        warning.assert_called_once()

        tab.cmb_printer.setCurrentText("Thermal-80")
        fake_printer = MagicMock()
        fake_printer.pageRect.return_value.width.return_value = 840
        fake_painter = MagicMock()
        fake_painter.begin.return_value = False
        with patch("ui.widgets.settings.thermal_printer_tab.QPrinter", return_value=fake_printer), patch(
            "ui.widgets.settings.thermal_printer_tab.QPainter",
            return_value=fake_painter,
        ), patch("ui.widgets.settings.thermal_printer_tab.QMessageBox.critical") as critical:
            tab.execute_real_print()
        critical.assert_called_once()

        fake_painter.begin.return_value = True
        tab.spin_w.setValue(420)
        with patch("ui.widgets.settings.thermal_printer_tab.QPrinter", return_value=fake_printer), patch(
            "ui.widgets.settings.thermal_printer_tab.QPainter",
            return_value=fake_painter,
        ), patch.object(tab, "draw_receipt_content", return_value=500) as draw:
            tab.execute_real_print()
        fake_printer.setPrinterName.assert_called_with("Thermal-80")
        fake_painter.scale.assert_called_with(2.0, 2.0)
        draw.assert_called_once_with(fake_painter, 420)
        fake_painter.end.assert_called()

    def test_system_printer_and_image_generation_fallbacks_are_safe(self):
        with patch("ui.widgets.settings.thermal_printer_tab.QPrinterInfo.availablePrinterNames", return_value=["A"]):
            self.assertEqual(ThermalPrinterTab.get_system_printers(object()), ["A"])
        with patch("ui.widgets.settings.thermal_printer_tab.QPrinterInfo.availablePrinterNames", side_effect=RuntimeError):
            self.assertEqual(ThermalPrinterTab.get_system_printers(object()), [])

        with patch("builtins.__import__", side_effect=ImportError):
            self.assertIsNone(ThermalPrinterTab.generate_qr_image(object(), "x", 20))
            self.assertIsNone(ThermalPrinterTab.generate_barcode_image(object(), "x", 20, 20))


class LogoSettingsDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_logo_settings_dialog_applies_filters_and_returns_values(self):
        with tempfile.TemporaryDirectory() as directory:
            logo_path = os.path.join(directory, "logo.png")
            image = QImage(2, 1, QImage.Format_RGB32)
            image.setPixelColor(0, 0, QColor(10, 10, 10))
            image.setPixelColor(1, 0, QColor(240, 240, 240))
            self.assertTrue(image.save(logo_path))

            dialog = LogoSettingsDialog(logo_path, {"scale": 120, "threshold": 100})
            self.addCleanup(dialog.close)
            dialog.sld_scale.setValue(50)
            dialog.sld_threshold.setValue(150)
            dialog.apply_filters()
            settings = dialog.get_final_settings()

        self.assertEqual(settings, {"scale": 50, "threshold": 150})
        self.assertFalse(dialog.preview_label.pixmap().isNull())


if __name__ == "__main__":
    unittest.main()
