import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from ui.tools.invoice_generator import PdfHelper
from ui.widgets.settings.pdf_printer_tab import PdfLogoSettingsDialog, PdfPrinterTab


class CapturingTextDocument:
    html_values = []
    margins = []
    page_sizes = []

    def __init__(self):
        self.html = ""

    def setHtml(self, html):
        self.html = html
        self.__class__.html_values.append(html)

    def setDocumentMargin(self, margin):
        self.__class__.margins.append(margin)

    def setPageSize(self, size):
        self.__class__.page_sizes.append(size)

    def drawContents(self, _painter):
        return None


class PdfPrinterTabWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        CapturingTextDocument.html_values = []
        CapturingTextDocument.margins = []
        CapturingTextDocument.page_sizes = []

    def _make_tab(self, config=None, save_callback=None, printers=None):
        cfg = config or {"pdf_config": PdfHelper.default_pdf_config()}
        callback = save_callback or MagicMock()
        patches = [
            patch.object(PdfPrinterTab, "get_system_printers", return_value=printers or ["Office PDF"]),
            patch.object(PdfPrinterTab, "get_base64_barcode", return_value="data:image/png;base64,barcode"),
            patch.object(PdfPrinterTab, "get_base64_qr", return_value="data:image/png;base64,qr"),
            patch("ui.widgets.settings.pdf_printer_tab.QTextDocument", CapturingTextDocument),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        tab = PdfPrinterTab(cfg, callback)
        self.addCleanup(tab.close)
        return tab, cfg, callback

    def test_initializes_theme_config_and_saves_active_widget_values(self):
        cfg = {
            "pdf_config": {
                "active_theme": "Retail",
                "printer_name": "Office PDF",
                "page_size": "A4",
                "margin_mm": 12,
                "display": {
                    "show_versement_items_section": False,
                    "show_versement_payment_rate": False,
                },
                "texts": {
                    "title_facture": "FACTURE TEST",
                    "title_versement_produit": "BON TEST",
                },
            }
        }
        save_callback = MagicMock()

        tab, cfg, callback = self._make_tab(cfg, save_callback)
        tab.cmb_page_size.setCurrentText("A6")
        tab.spin_margin.setValue(5)
        tab.chk_versement_items_section.setChecked(True)
        tab.chk_versement_payment_rate.setChecked(True)
        tab.inp_v_label_payment_rate.setText("Cours du jour")
        tab.cmb_printer.setCurrentText("Office PDF")
        tab.save_config_local()

        pdf_config = cfg["pdf_config"]
        self.assertEqual(pdf_config["active_theme"], "Retail")
        self.assertIn("Retail", pdf_config["themes"])
        self.assertEqual(pdf_config["printer_name"], "Office PDF")
        self.assertEqual(pdf_config["page_size"], "A6")
        self.assertEqual(pdf_config["margin_mm"], 5)
        self.assertTrue(pdf_config["display"]["show_versement_items_section"])
        self.assertTrue(pdf_config["display"]["show_versement_payment_rate"])
        self.assertEqual(pdf_config["texts"]["versement_label_payment_rate"], "Cours du jour")
        callback.assert_called_once_with()

    def test_generate_preview_renders_facture_and_versement_options(self):
        tab, _cfg, _callback = self._make_tab()

        facture_html = CapturingTextDocument.html_values[-1]
        self.assertIn("FACTURE", facture_html)
        self.assertIn("F-000148", facture_html)
        self.assertIn("BILAN POIDS", facture_html)
        self.assertIn("data:image/png;base64,barcode", facture_html)

        tab.cmb_preview_type.setCurrentIndex(1)
        tab.inp_v_items_title.setText("ARTICLES RESERVES")
        tab.inp_v_label_payment_rate.setText("Cours paiement")
        tab.chk_versement_items_section.setChecked(True)
        tab.chk_versement_payment_rate.setChecked(True)
        tab.generate_preview()
        versement_html = CapturingTextDocument.html_values[-1]
        self.assertIn("VRS-000151", versement_html)
        self.assertIn("ARTICLES RESERVES", versement_html)
        self.assertIn("Cours paiement", versement_html)
        self.assertIn("41,666.67 DA/g", versement_html)

        tab.chk_versement_items_section.setChecked(False)
        tab.chk_versement_payment_rate.setChecked(False)
        tab.cmb_inv_bc_mode.setCurrentText("Texte uniquement")
        tab.generate_preview()
        compact_html = CapturingTextDocument.html_values[-1]
        self.assertNotIn("ARTICLES RESERVES", compact_html)
        self.assertNotIn("41,666.67 DA/g", compact_html)
        self.assertIn("VRS-000151", compact_html)

    def test_theme_lifecycle_creates_duplicates_renames_and_deletes(self):
        tab, cfg, _callback = self._make_tab()

        with patch.object(tab, "_theme_name_from_user", return_value="Retail"):
            tab.create_theme()
        self.assertEqual(tab.current_theme_name, "Retail")
        self.assertIn("Retail", cfg["pdf_config"]["themes"])

        tab.spin_margin.setValue(14)
        with patch.object(tab, "_theme_name_from_user", return_value="Retail Copy"):
            tab.duplicate_theme()
        self.assertEqual(tab.current_theme_name, "Retail Copy")
        self.assertEqual(cfg["pdf_config"]["themes"]["Retail Copy"]["margin_mm"], 14)

        with patch.object(tab, "_theme_name_from_user", return_value="Renamed Retail"):
            tab.rename_theme()
        self.assertEqual(tab.current_theme_name, "Renamed Retail")
        self.assertNotIn("Retail Copy", cfg["pdf_config"]["themes"])

        with patch("ui.widgets.settings.pdf_printer_tab.QMessageBox.question", return_value=QMessageBox.Yes):
            tab.delete_theme()
        self.assertNotIn("Renamed Retail", cfg["pdf_config"]["themes"])
        self.assertIn(tab.current_theme_name, cfg["pdf_config"]["themes"])

    def test_theme_validation_rejects_empty_and_duplicate_names(self):
        tab, _cfg, _callback = self._make_tab()

        with patch("ui.widgets.settings.pdf_printer_tab.QInputDialog.getText", return_value=("", True)), patch(
            "ui.widgets.settings.pdf_printer_tab.QMessageBox.warning"
        ) as warning:
            self.assertIsNone(tab._theme_name_from_user("Title", "Label"))
        warning.assert_called_once()

        with patch.object(tab, "_theme_name_from_user", return_value=tab.current_theme_name), patch(
            "ui.widgets.settings.pdf_printer_tab.QMessageBox.warning"
        ) as warning:
            tab.create_theme()
        warning.assert_called_once()

        single_theme = {tab.current_theme_name: cfg for tab_name, cfg in tab.pdf_config["themes"].items() if tab_name == tab.current_theme_name}
        tab.pdf_config["themes"] = single_theme
        with patch("ui.widgets.settings.pdf_printer_tab.QMessageBox.warning") as warning:
            tab.delete_theme()
        warning.assert_called_once()

    def test_applies_theme_to_widgets_and_switches_between_themes(self):
        config = {"pdf_config": PdfHelper.default_pdf_config()}
        tab, cfg, _callback = self._make_tab(config)
        cfg["pdf_config"]["themes"]["Alt"] = PdfHelper.normalize_pdf_config(
            {
                "printer_name": "Office PDF",
                "page_size": "A4",
                "margin_mm": 3,
                "fonts": {"shop_name": 30, "normal": 15},
                "colors": {"text_primary": "#123456", "header_bg": "#abcdef"},
                "codes": {"show_qr": False, "invoice_barcode_mode": "Texte uniquement"},
                "display": {
                    "show_item_code_column": False,
                    "show_item_note": False,
                    "show_versement_items_section": False,
                    "show_versement_payment_rate": False,
                },
                "texts": {
                    "title_facture": "ALT FACTURE",
                    "versement_items_section_title": "ALT ITEMS",
                },
            }
        )
        tab._refresh_theme_combo()

        tab.on_theme_changed("Alt")

        self.assertEqual(tab.current_theme_name, "Alt")
        self.assertEqual(tab.cmb_page_size.currentText(), "A4")
        self.assertEqual(tab.spin_margin.value(), 3)
        self.assertEqual(tab.spin_f_shop.value(), 30)
        self.assertEqual(tab.btn_c_text.property("selected_color"), "#123456")
        self.assertEqual(tab.inp_t_facture.text(), "ALT FACTURE")
        self.assertFalse(tab.chk_col_code.isChecked())
        self.assertFalse(tab.chk_versement_payment_rate.isChecked())

    def test_color_and_logo_actions_update_preview_state(self):
        tab, cfg, _callback = self._make_tab()

        with patch("ui.widgets.settings.pdf_printer_tab.QColorDialog.getColor", return_value=QColor("#112233")):
            tab.pick_color(tab.btn_c_text)
        self.assertEqual(tab.btn_c_text.property("selected_color"), "#112233")

        with tempfile.TemporaryDirectory() as directory:
            image_path = os.path.join(directory, "logo.png")
            image = QImage(8, 8, QImage.Format_RGB32)
            image.fill(QColor("white"))
            self.assertTrue(image.save(image_path))

            with patch(
                "ui.widgets.settings.pdf_printer_tab.QFileDialog.getOpenFileName",
                return_value=(image_path, "Images (*.png)"),
            ):
                tab.browse_logo()
            self.assertEqual(tab.lbl_logo_path.text(), image_path)
            self.assertEqual(cfg["pdf_config"]["logo"]["path"], image_path)

            class AcceptedLogoDialog:
                def __init__(self, *_args, **_kwargs):
                    pass

                def exec(self):
                    return QDialog.Accepted

                def get_final_settings(self):
                    return {"width": 64, "use_bw_filter": True, "threshold": 90, "align": "Au-dessus du nom (CentrÃ©)"}

            with patch("ui.widgets.settings.pdf_printer_tab.PdfLogoSettingsDialog", AcceptedLogoDialog):
                tab.open_logo_dialog()
            self.assertEqual(cfg["pdf_config"]["logo"]["width"], 64)
            self.assertTrue(cfg["pdf_config"]["logo"]["use_bw_filter"])

            tab.generate_preview()
            self.assertIn("data:image/png;base64", CapturingTextDocument.html_values[-1])

        tab.clear_logo()
        self.assertEqual(tab.lbl_logo_path.text(), "Aucun logo")
        self.assertEqual(cfg["pdf_config"]["logo"]["path"], "")

    def test_open_logo_dialog_warns_when_logo_path_is_missing(self):
        tab, _cfg, _callback = self._make_tab()
        tab.lbl_logo_path.setText("missing-logo.png")

        with patch("ui.widgets.settings.pdf_printer_tab.QMessageBox.warning") as warning:
            tab.open_logo_dialog()

        warning.assert_called_once()


class PdfLogoSettingsDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_logo_settings_dialog_applies_bw_filter_and_returns_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = os.path.join(directory, "logo.png")
            image = QImage(2, 1, QImage.Format_RGB32)
            image.setPixelColor(0, 0, QColor(10, 10, 10))
            image.setPixelColor(1, 0, QColor(240, 240, 240))
            self.assertTrue(image.save(image_path))

            dialog = PdfLogoSettingsDialog(
                image_path,
                {"width": 80, "use_bw_filter": True, "threshold": 100, "align": "Au-dessus du nom (CentrÃ©)"},
            )
            self.addCleanup(dialog.close)
            dialog.spin_width.setValue(60)
            dialog.chk_bw.setChecked(True)
            dialog.sld_threshold.setValue(120)
            dialog.cmb_align.setCurrentIndex(2)
            dialog.apply_filters()

            settings = dialog.get_final_settings()

        self.assertEqual(settings["width"], 60)
        self.assertTrue(settings["use_bw_filter"])
        self.assertEqual(settings["threshold"], 120)
        self.assertEqual(settings["align"], dialog.cmb_align.itemText(2))
        self.assertFalse(dialog.preview_label.pixmap().isNull())


if __name__ == "__main__":
    unittest.main()
