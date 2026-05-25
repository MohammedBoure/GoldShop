import io
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.dialogs import printer_label
from ui.dialogs.printer_label import LabelPrintPreviewDialog, LocalLabelPrinter


def label_config(show_barcode=False):
    return {
        "label": {"width_mm": 40, "height_mm": 20, "gap_mm": 2},
        "print_area": {"x_pos_mm": 1, "y_pos_mm": 1},
        "elements": {
            "static_text": {
                "show": True, "text": "STORE", "font_size": 10,
                "center_x_mm": 20, "y_pos_mm": 1,
            },
            "product_name": {
                "show": True, "font_size": 10,
                "center_x_mm": 20, "y_pos_mm": 4,
            },
            "weight": {
                "show": True, "font_size": 10, "decimals": 3,
                "prefix": "W:", "suffix": "g",
                "center_x_mm": 20, "y_pos_mm": 7,
            },
            "barcode": {
                "show": show_barcode, "center_x_mm": 20, "y_pos_mm": 10,
                "module_width_mm": 0.2, "height_mm": 4,
            },
        },
    }


class LocalLabelPrinterTests(unittest.TestCase):
    def test_get_font_returns_none_for_hidden_text_and_fallback_font_on_error(self):
        self.assertIsNone(LocalLabelPrinter.get_font("arial.ttf", 0))

        fallback = object()
        with (
            patch.object(printer_label.ImageFont, "truetype", side_effect=OSError),
            patch.object(printer_label.ImageFont, "load_default", return_value=fallback),
        ):
            self.assertIs(LocalLabelPrinter.get_font("missing.ttf", 12), fallback)

    def test_create_label_draws_text_and_weight_on_aligned_monochrome_canvas(self):
        image = LocalLabelPrinter.create_jewelry_label(
            label_config(),
            {"name": "Ring", "weight": 2.3456},
        )

        self.assertEqual(image.mode, "1")
        self.assertEqual(image.size, (320, 160))
        self.assertIsNotNone(image.getbbox())

    def test_barcode_element_uses_ean13_renderer_for_numeric_code(self):
        class FakeCode:
            def __init__(self, value, writer=None):
                self.value = value

            def write(self, fp, options=None):
                Image.new("L", (24, 12), 0).save(fp, format="PNG")

        with patch.object(printer_label.barcode, "get_barcode_class", return_value=FakeCode) as get_class:
            image = LocalLabelPrinter.create_jewelry_label(
                label_config(show_barcode=True),
                {"barcode": "123456789012"},
            )

        get_class.assert_called_once_with("ean13")
        self.assertEqual(image.mode, "1")

    def test_tspl_payload_includes_bitmap_body_and_copy_count(self):
        image = Image.new("1", (16, 8), 255)

        payload = LocalLabelPrinter.get_tspl_for_image(label_config(), image, copies=3)

        self.assertIn(b"SIZE 40 mm, 20 mm", payload)
        self.assertIn(b"BITMAP 0,0,2,8,0,", payload)
        self.assertTrue(payload.endswith(b"\r\nPRINT 3\r\n"))

    def test_send_to_printer_rejects_empty_name_without_driver_call(self):
        self.assertEqual(
            LocalLabelPrinter.send_to_printer("", b"data"),
            (False, "Nom d'imprimante vide."),
        )

    def test_send_to_printer_writes_raw_payload_and_closes_handle(self):
        driver = MagicMock()
        driver.OpenPrinter.return_value = "HANDLE"

        with patch.object(printer_label, "win32print", driver):
            success, _message = LocalLabelPrinter.send_to_printer("Label", b"raw")

        self.assertTrue(success)
        driver.WritePrinter.assert_called_once_with("HANDLE", b"raw")
        driver.ClosePrinter.assert_called_once_with("HANDLE")

    def test_send_to_printer_returns_driver_exception_as_failure(self):
        with patch.object(printer_label.win32print, "OpenPrinter", side_effect=OSError("offline")):
            success, message = LocalLabelPrinter.send_to_printer("Label", b"raw")

        self.assertFalse(success)
        self.assertIn("offline", message)


class LabelPreviewLogicTests(unittest.TestCase):
    def test_zoom_and_config_change_trigger_preview_refresh(self):
        dialog = SimpleNamespace(
            zoom_factor=1.0,
            temp_config={"elements": {"price": {"font_size": 10}}},
            update_preview=MagicMock(),
        )

        LabelPrintPreviewDialog.zoom_in(dialog)
        LabelPrintPreviewDialog.zoom_out(dialog)
        LabelPrintPreviewDialog.update_temp_config(dialog, "price", "font_size", 14)

        self.assertEqual(dialog.zoom_factor, 1.0)
        self.assertEqual(dialog.temp_config["elements"]["price"]["font_size"], 14)
        self.assertEqual(dialog.update_preview.call_count, 3)

    def test_editable_preview_fields_update_temporary_print_data(self):
        dialog = SimpleNamespace(
            temp_data={},
            inp_name=MagicMock(),
            inp_category=MagicMock(),
            inp_supplier=MagicMock(),
            inp_metal=MagicMock(),
            inp_barcode=MagicMock(),
            spin_price=MagicMock(),
            spin_weight=MagicMock(),
            update_preview=MagicMock(),
        )
        dialog.inp_name.text.return_value = "Ring"
        dialog.inp_category.text.return_value = "Gold"
        dialog.inp_supplier.text.return_value = "A"
        dialog.inp_metal.text.return_value = "750"
        dialog.inp_barcode.text.return_value = "123"
        dialog.spin_price.value.return_value = 9000
        dialog.spin_weight.value.return_value = 2.5

        LabelPrintPreviewDialog.on_data_changed(dialog)

        self.assertEqual(dialog.temp_data["name"], "Ring")
        self.assertEqual(dialog.temp_data["weight"], 2.5)
        dialog.update_preview.assert_called_once_with()

    def test_get_print_data_returns_edited_values_and_copy_count(self):
        dialog = SimpleNamespace(
            temp_data={"name": "Ring"},
            temp_config={"label": {}},
            spin_copies=MagicMock(),
        )
        dialog.spin_copies.value.return_value = 4

        self.assertEqual(
            LabelPrintPreviewDialog.get_print_data(dialog),
            ({"name": "Ring"}, 4, {"label": {}}),
        )

    def test_print_label_requires_configured_printer(self):
        dialog = SimpleNamespace(original_config={"printer_name": ""})

        with patch("ui.dialogs.printer_label.QMessageBox.warning") as warning:
            LabelPrintPreviewDialog.print_label(dialog)

        warning.assert_called_once()

    def test_print_label_builds_and_sends_tspl_job(self):
        dialog = SimpleNamespace(
            original_config={"printer_name": "TSC"},
            get_print_data=MagicMock(return_value=({"name": "Ring"}, 2, label_config())),
        )
        image = Image.new("1", (16, 8), 255)

        with (
            patch.object(LocalLabelPrinter, "create_jewelry_label", return_value=image),
            patch.object(LocalLabelPrinter, "get_tspl_for_image", return_value=b"job"),
            patch.object(LocalLabelPrinter, "send_to_printer", return_value=(True, "ok")) as send,
        ):
            LabelPrintPreviewDialog.print_label(dialog)

        send.assert_called_once_with("TSC", b"job")

    def test_print_label_reports_failed_print_job(self):
        dialog = SimpleNamespace(
            original_config={"printer_name": "TSC"},
            get_print_data=MagicMock(return_value=({}, 1, label_config())),
        )

        with (
            patch.object(LocalLabelPrinter, "create_jewelry_label", return_value=Image.new("1", (8, 8))),
            patch.object(LocalLabelPrinter, "get_tspl_for_image", return_value=b"job"),
            patch.object(LocalLabelPrinter, "send_to_printer", return_value=(False, "offline")),
            patch("ui.dialogs.printer_label.QMessageBox.critical") as critical,
        ):
            LabelPrintPreviewDialog.print_label(dialog)

        critical.assert_called_once()


if __name__ == "__main__":
    unittest.main()
