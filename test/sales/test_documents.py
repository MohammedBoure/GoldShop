import os
import json
import tempfile
import unittest
import datetime
from unittest.mock import Mock, mock_open, patch

from database.versement_operations import ensure_versement_operation
from test.support import ScriptedCursor
from ui.tools import invoice_generator
from ui.tools import print_functions


class _FakeFontMetrics:
    def __init__(self, font):
        try:
            size = int(font.pixelSize())
        except Exception:
            size = 12
        self._size = size if size > 0 else 12

    def horizontalAdvance(self, text):
        return max(1, len(str(text))) * max(4, self._size // 2)

    def height(self):
        return self._size + 4

    def ascent(self):
        return self._size


class _RecordingPainter:
    def __init__(self):
        self.texts = []
        self.images = []
        self.lines = []
        self.font = None
        self.begun = False
        self.ended = False
        self.scales = []

    def begin(self, _printer):
        self.begun = True
        return True

    def end(self):
        self.ended = True

    def scale(self, x_scale, y_scale):
        self.scales.append((x_scale, y_scale))

    def setFont(self, font):
        self.font = font

    def fontMetrics(self):
        return _FakeFontMetrics(self.font)

    def setPen(self, _pen):
        pass

    def drawText(self, *args):
        if args:
            self.texts.append(str(args[-1]))

    def drawImage(self, *args):
        self.images.append(args)

    def drawLine(self, *args):
        self.lines.append(args)


class _FakePageRect:
    def width(self):
        return 600


class _FakePrinter:
    def __init__(self):
        self.name = None

    def setPrinterName(self, name):
        self.name = name

    def isValid(self):
        return True

    def pageRect(self, _unit):
        return _FakePageRect()


class _FakeQPrinterFactory:
    PrinterResolution = 1
    DevicePixel = 2

    def __init__(self, printer):
        self.printer = printer

    def __call__(self, _resolution):
        return self.printer


class InvoicePdfIdentityTests(unittest.TestCase):
    def _capture_html(self, render, pdf_config_update=None):
        with tempfile.TemporaryDirectory() as invoice_dir:
            global_cfg = {
                "invoice_path": invoice_dir,
                "shop_name": "Gold Shop",
                "currency": "DA",
            }
            pdf_cfg = invoice_generator.PdfHelper.default_pdf_config()
            if pdf_config_update:
                for key, value in pdf_config_update.items():
                    if isinstance(value, dict) and isinstance(pdf_cfg.get(key), dict):
                        pdf_cfg[key].update(value)
                    else:
                        pdf_cfg[key] = value
            printer = Mock()
            printer.pageLayout.return_value.paintRectPixels.return_value.size.return_value = Mock()
            document = Mock()

            with patch.object(
                invoice_generator.PdfHelper,
                "load_pdf_config",
                return_value=(global_cfg, pdf_cfg),
            ), patch.object(
                invoice_generator.PdfHelper,
                "get_logo_html",
                return_value="",
            ), patch.object(
                invoice_generator.PdfHelper,
                "build_qr_html",
                return_value="",
            ), patch.object(
                invoice_generator.PdfHelper,
                "build_document_code_html",
                side_effect=lambda _cfg, number, _size: f"[DOC:{number}]",
            ), patch.object(
                invoice_generator,
                "QPrinter",
                return_value=printer,
            ), patch.object(
                invoice_generator,
                "QTextDocument",
                return_value=document,
            ), patch.object(
                invoice_generator.QDesktopServices,
                "openUrl",
            ):
                result = render(invoice_dir)

            return (
                document.setHtml.call_args.args[0],
                printer.setOutputFileName.call_args.args[0],
                result,
            )

    def test_partial_sale_is_printed_as_facture_not_versement(self):
        html, output_path, result = self._capture_html(
            lambda _directory: invoice_generator.generate_invoice_pdf(
                sale_id=7,
                client_name="Aya",
                items=[],
                total_brut=100,
                discount=0,
                net=100,
                paid=20,
                remainder=80,
                payments_history=[
                    {
                        "payment_date": "2026-05-24",
                        "amount": 20,
                        "operation_number": "VRS-000004",
                    }
                ],
            )
        )

        self.assertIn("FACTURE", html)
        self.assertNotIn("BON DE VERSEMENT", html)
        self.assertIn("[DOC:7]", html)
        self.assertNotIn("Versement N", html)
        self.assertTrue(os.path.basename(output_path).endswith("_Facture_N00007.pdf"))
        self.assertEqual(result, output_path)

    def test_fully_paid_facture_ignores_versement_history_numbers(self):
        html, output_path, _result = self._capture_html(
            lambda _directory: invoice_generator.generate_invoice_pdf(
                sale_id=7,
                client_name="Aya",
                items=[],
                total_brut=100,
                discount=0,
                net=100,
                paid=100,
                remainder=0,
                payments_history=[
                    {
                        "payment_date": "2026-05-24",
                        "amount": 100,
                        "operation_number": "VRS-000099",
                    }
                ],
            )
        )

        self.assertIn("FACTURE", html)
        self.assertIn("[DOC:7]", html)
        self.assertNotIn("VRS-000099", html)
        self.assertNotIn("BON DE VERSEMENT", html)
        self.assertTrue(os.path.basename(output_path).endswith("_Facture_N00007.pdf"))

    def test_facture_pdf_prefers_official_facture_number_over_sale_id(self):
        html, output_path, _result = self._capture_html(
            lambda _directory: invoice_generator.generate_invoice_pdf(
                sale_id=321,
                facture_number="F-000006",
                client_name="Aya",
                items=[],
                total_brut=100,
                discount=0,
                net=100,
                paid=100,
                remainder=0,
                payments_history=[
                    {
                        "payment_date": "2026-06-03",
                        "amount": 100,
                        "operation_number": "VRS-000099",
                    }
                ],
            )
        )

        self.assertIn("FACTURE", html)
        self.assertIn("[DOC:F-000006]", html)
        self.assertNotIn("[DOC:321]", html)
        self.assertNotIn("[DOC:VRS-000099]", html)
        self.assertTrue(os.path.basename(output_path).endswith("_Facture_F-000006.pdf"))

    def test_facture_pdf_preserves_legacy_facture_number_for_actual_facture(self):
        html, output_path, _result = self._capture_html(
            lambda _directory: invoice_generator.generate_invoice_pdf(
                sale_id=999,
                facture_number="00321",
                client_name="Aya",
                items=[],
                total_brut=100,
                discount=0,
                net=100,
                paid=100,
                remainder=0,
                payments_history=[],
            )
        )

        self.assertIn("FACTURE", html)
        self.assertIn("[DOC:00321]", html)
        self.assertNotIn("[DOC:999]", html)
        self.assertTrue(os.path.basename(output_path).endswith("_Facture_00321.pdf"))

    def test_facture_pdf_date_uses_printed_at_not_sale_creation_date(self):
        html, output_path, _result = self._capture_html(
            lambda _directory: invoice_generator.generate_invoice_pdf(
                sale_id=321,
                facture_number="F-000006",
                client_name="Aya",
                items=[],
                total_brut=100,
                discount=0,
                net=100,
                paid=100,
                remainder=0,
                payments_history=[],
                printed_at=datetime.datetime(2026, 6, 3, 15, 45, 12),
            )
        )

        self.assertIn("Date: 2026-06-03 15:45", html)
        self.assertNotIn("2026-05-24 09:00", html)
        self.assertIn("2026-06-03_15-45-12_Facture_F-000006.pdf", output_path)

    def test_facture_pdf_direct_print_uses_configured_printer_without_opening_file(self):
        with tempfile.TemporaryDirectory() as invoice_dir:
            global_cfg = {
                "invoice_path": invoice_dir,
                "shop_name": "Gold Shop",
                "currency": "DA",
            }
            pdf_cfg = invoice_generator.PdfHelper.default_pdf_config()
            pdf_printer = Mock()
            pdf_printer.pageLayout.return_value.paintRectPixels.return_value.size.return_value = Mock()
            direct_printer = Mock()
            direct_printer.pageLayout.return_value.paintRectPixels.return_value.size.return_value = Mock()
            pdf_doc = Mock()
            direct_doc = Mock()

            with patch.object(
                invoice_generator.PdfHelper,
                "load_pdf_config",
                return_value=(global_cfg, pdf_cfg),
            ), patch.object(
                invoice_generator.PdfHelper,
                "get_logo_html",
                return_value="",
            ), patch.object(
                invoice_generator.PdfHelper,
                "build_qr_html",
                return_value="",
            ), patch.object(
                invoice_generator.PdfHelper,
                "build_document_code_html",
                side_effect=lambda _cfg, number, _size: f"[DOC:{number}]",
            ), patch.object(
                invoice_generator,
                "QPrinter",
                side_effect=[pdf_printer, direct_printer],
            ) as printer_cls, patch.object(
                invoice_generator,
                "QTextDocument",
                side_effect=[pdf_doc, direct_doc],
            ), patch.object(
                invoice_generator.QDesktopServices,
                "openUrl",
            ) as open_url:
                printer_cls.NativeFormat = "NativeFormat"
                result = invoice_generator.generate_invoice_pdf(
                    sale_id=7,
                    facture_number="F-000006",
                    client_name="Aya",
                    items=[],
                    total_brut=100,
                    discount=0,
                    net=100,
                    paid=100,
                    remainder=0,
                    payments_history=[],
                    direct_printer_name="Office PDF",
                    open_pdf=False,
                )

            self.assertEqual(result, pdf_printer.setOutputFileName.call_args.args[0])
            direct_printer.setPrinterName.assert_called_once_with("Office PDF")
            direct_printer.setOutputFormat.assert_called_once_with("NativeFormat")
            pdf_doc.print_.assert_called_once_with(pdf_printer)
            direct_doc.print_.assert_called_once_with(direct_printer)
            open_url.assert_not_called()

    def test_facture_pdf_direct_print_rejects_invalid_physical_printer(self):
        pdf_cfg = invoice_generator.PdfHelper.default_pdf_config()
        printer = Mock()
        printer.isValid.return_value = False
        with patch.object(invoice_generator, "QPrinter", return_value=printer) as printer_cls, patch.object(
            invoice_generator,
            "QTextDocument",
        ) as document:
            printer_cls.NativeFormat = "NativeFormat"
            with self.assertRaisesRegex(ValueError, "Office PDF"):
                invoice_generator._render_html_document(
                    "<html><body>Facture</body></html>",
                    pdf_cfg,
                    printer_name="Office PDF",
                )

        printer.setPrinterName.assert_called_once_with("Office PDF")
        printer.setOutputFormat.assert_called_once_with("NativeFormat")
        document.assert_not_called()

    def test_pdf_header_uses_configured_theme_colors(self):
        html, _output_path, _result = self._capture_html(
            lambda _directory: invoice_generator.generate_invoice_pdf(
                sale_id=7,
                client_name="Aya",
                items=[],
                total_brut=100,
                discount=0,
                net=100,
                paid=100,
                remainder=0,
                payments_history=[],
            ),
            {"colors": {"header_text": "#123456", "header_bg": "#fedcba"}},
        )

        self.assertIn("background-color: #fedcba", html)
        self.assertIn("color:#123456", html)

    def test_product_versement_uses_its_number_without_inventing_facture_reference(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 7,
            "items": [],
            "total_price": 100,
            "total_weight": 0,
            "versements": [
                {
                    "payment_date": "2026-05-24",
                    "amount": 20,
                    "weight": 0,
                    "operation_number": "VRS-000004",
                }
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("BON DE VERSEMENT SUR PRODUIT", html)
        self.assertIn("[DOC:VRS-000004]", html)
        self.assertEqual(html.count("VRS-000004"), 1)
        self.assertNotIn("[DOC:7]", html)
        self.assertNotIn("Versement N", html)
        self.assertNotIn("Facture N&deg;", html)

    def test_product_versement_prefers_facture_number_reference(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 321,
            "facture_number": "F-000006",
            "items": [],
            "total_price": 100,
            "total_weight": 0,
            "versements": [
                {
                    "operation_number": "V-000016",
                    "amount": 20,
                    "payment_date": "2026-06-03 01:22:00",
                }
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("[DOC:V-000016]", html)
        self.assertIn("Facture N&deg;: F-000006", html)
        self.assertNotIn("Facture N&deg;: 00321", html)

    def test_product_versement_never_uses_versement_number_as_facture_reference(self):
        data = {
            "customer_name": "Aya",
            "sale_id": "V-000016",
            "items": [],
            "total_price": 100,
            "total_weight": 0,
            "versements": [
                {
                    "operation_number": "V-000016",
                    "amount": 20,
                    "payment_date": "2026-06-03 01:22:00",
                }
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("[DOC:V-000016]", html)
        self.assertNotIn("Facture N&deg;: V-000016", html)
        self.assertNotIn("Facture N&deg;:", html)

    def test_product_versement_ignores_legacy_numeric_facture_reference(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 7,
            "facture_number": "00007",
            "items": [],
            "total_price": 100,
            "total_weight": 0,
            "versements": [
                {
                    "operation_number": "V-000016",
                    "amount": 20,
                    "payment_date": "2026-06-03 01:22:00",
                }
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("[DOC:V-000016]", html)
        self.assertNotIn("Facture N&deg;: 00007", html)
        self.assertNotIn("Facture N&deg;:", html)

    def test_product_versement_uses_only_system_operation_number(self):
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                {
                    "customer_name": "Aya",
                    "sale_id": 7,
                    "items": [],
                    "total_price": 100,
                    "total_weight": 0,
                    "versements": [
                        {
                            "payment_date": "2026-05-24",
                            "amount": 20,
                            "weight": 0,
                            "operation_number": "VRS-000004",
                        }
                    ],
                },
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("[DOC:VRS-000004]", html)
        self.assertEqual(html.count("VRS-000004"), 1)
        self.assertNotIn("Facture N&deg;", html)

    def test_product_versement_uses_declared_remaining_totals(self):
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                {
                    "customer_name": "Aya",
                    "sale_id": 7,
                    "items": [],
                    "total_price": 20000,
                    "total_paid": 5000,
                    "remaining_amount": 15000,
                    "total_weight": 2.0,
                    "exact_paid_weight": 0.5,
                    "remaining_weight": 1.5,
                    "total_quantity": 3,
                    "remaining_quantity": 1,
                    "versements": [
                        {
                            "payment_date": "2026-05-24",
                            "amount": 4000,
                            "weight": 0.4,
                            "operation_number": "VRS-000004",
                        }
                    ],
                },
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("Montant facture", html)
        self.assertIn("20,000.00 DA", html)
        self.assertIn("Total Payé", html)
        self.assertIn("5,000.00 DA", html)
        self.assertNotIn("Reste DA", html)
        self.assertNotIn("15,000.00 DA", html)
        self.assertIn("Quantite totale", html)
        self.assertIn("Reste quantite", html)
        self.assertIn("1.50 g", html)

    def test_product_versement_pdf_shows_distinct_per_item_remaining_weights(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 7,
            "items": [
                {
                    "name": "Produit A",
                    "cart_sold_weight": 5.0,
                    "cart_line_total": 50000,
                    "item_paid_amount": 20000,
                    "item_paid_weight": 2.0,
                    "item_remaining_amount": 30000,
                    "item_remaining_weight": 3.0,
                    "status": "OPEN",
                },
                {
                    "name": "Produit B",
                    "cart_sold_weight": 3.0,
                    "cart_line_total": 30000,
                    "item_paid_amount": 30000,
                    "item_paid_weight": 3.0,
                    "item_remaining_amount": 0,
                    "item_remaining_weight": 0.0,
                    "status": "DELIVERED",
                },
            ],
            "total_price": 80000,
            "total_paid": 50000,
            "remaining_amount": 30000,
            "total_weight": 8.0,
            "exact_paid_weight": 5.0,
            "remaining_weight": 3.0,
            "versements": [
                {
                    "payment_date": "2026-06-06 10:00",
                    "amount": 30000,
                    "weight": 3.0,
                    "operation_number": "V-000041",
                },
                {
                    "payment_date": "2026-06-06 12:00",
                    "amount": 20000,
                    "weight": 2.0,
                    "operation_number": "V-000041",
                },
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("Détail des produits réservés", html)
        a_row = html[html.index("Produit A"):html.index("</tr>", html.index("Produit A"))]
        b_row = html[html.index("Produit B"):html.index("</tr>", html.index("Produit B"))]
        self.assertIn("50,000.00 DA", a_row)
        self.assertIn("20,000.00 DA", a_row)
        self.assertIn("30,000.00 DA", a_row)
        self.assertIn("3.000 g", a_row)
        self.assertNotIn("0.000 g", a_row)
        self.assertIn("30,000.00 DA", b_row)
        self.assertIn("0.000 g", b_row)

    def test_product_versement_pdf_can_hide_item_section_and_use_custom_labels(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 7,
            "items": [
                {
                    "name": "Produit masque",
                    "cart_sold_weight": 5.0,
                    "cart_line_total": 50000,
                    "item_paid_amount": 20000,
                    "item_paid_weight": 2.0,
                    "item_remaining_amount": 30000,
                    "item_remaining_weight": 3.0,
                },
            ],
            "total_price": 50000,
            "total_paid": 20000,
            "remaining_amount": 30000,
            "total_weight": 5.0,
            "exact_paid_weight": 2.0,
            "remaining_weight": 3.0,
            "versements": [
                {
                    "payment_date": "2026-06-06 10:00",
                    "product_name": "Paiement visible",
                    "amount": 20000,
                    "paid_weight": 2.0,
                    "metal_rate_reference": 10000,
                    "operation_number": "V-000041",
                },
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            ),
            {
                "display": {"show_versement_items_section": False},
                "texts": {
                    "versement_items_section_title": "MES ARTICLES",
                    "versement_payments_section_title": "MES PAIEMENTS",
                    "versement_label_payment_rate": "COURS CLIENT",
                    "versement_summary_total_paid": "TOTAL CLIENT",
                },
            },
        )

        self.assertNotIn("MES ARTICLES", html)
        self.assertNotIn("Produit masque", html)
        self.assertIn("MES PAIEMENTS", html)
        self.assertIn("Paiement visible", html)
        self.assertIn("COURS CLIENT", html)
        self.assertIn("TOTAL CLIENT", html)

    def test_product_versement_pdf_lists_each_payment_date_weight_and_rate(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 7,
            "items": [],
            "total_price": 50000,
            "total_paid": 32000,
            "remaining_amount": 18000,
            "total_weight": 5.0,
            "exact_paid_weight": 3.0,
            "remaining_weight": 2.0,
            "versements": [
                {
                    "id": 77,
                    "payment_date": "2026-06-06 10:00",
                    "amount": 20000,
                    "paid_weight": 2.0,
                    "metal_rate_reference": 10000,
                    "operation_number": "V-000041",
                },
                {
                    "id": 78,
                    "payment_date": "2026-06-07 11:30",
                    "amount": 12000,
                    "paid_weight": 1.0,
                    "metal_rate_reference": 12000,
                    "operation_number": "V-000041",
                },
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            )
        )

        self.assertIn("Prix/g paiement", html)
        self.assertIn("2026-06-06 10:00", html)
        self.assertIn("+ 2.000 g", html)
        self.assertIn("10,000.00 DA/g", html)
        self.assertIn("2026-06-07 11:30", html)
        self.assertIn("+ 1.000 g", html)
        self.assertIn("12,000.00 DA/g", html)

    def test_product_versement_pdf_can_hide_payment_rate_column(self):
        data = {
            "customer_name": "Aya",
            "sale_id": 7,
            "items": [],
            "total_price": 50000,
            "total_paid": 20000,
            "remaining_amount": 30000,
            "total_weight": 5.0,
            "exact_paid_weight": 2.0,
            "remaining_weight": 3.0,
            "versements": [
                {
                    "payment_date": "2026-06-06 10:00",
                    "amount": 20000,
                    "paid_weight": 2.0,
                    "metal_rate_reference": 10000,
                    "operation_number": "V-000041",
                },
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_product_versement_receipt(
                data,
                os.path.join(directory, "receipt.pdf"),
            ),
            {"display": {"show_versement_payment_rate": False}},
        )

        self.assertNotIn("Prix/g paiement", html)
        self.assertNotIn("10,000.00 DA/g", html)
        self.assertIn("20,000.00 DA", html)
        self.assertIn("+ 2.000 g", html)

    def test_free_versement_pdf_uses_free_operation_number(self):
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_global_versement_receipt(
                {
                    "customer_name": "Aya",
                    "versements": [
                        {
                            "id": 11,
                            "payment_date": "2026-05-24",
                            "amount": 50,
                            "remaining_amount": 50,
                            "used_amount": 0,
                            "operation_number": "VRS-000001",
                        }
                    ],
                },
                os.path.join(directory, "free.pdf"),
            )
        )

        self.assertIn("BON DE VERSEMENT LIBRE", html)
        self.assertIn("[DOC:VRS-000001]", html)
        self.assertIn("Disponible: 50.00 DA", html)
        self.assertEqual(html.count("VRS-000001"), 1)
        self.assertNotIn("Solde libre restant", html)
        self.assertNotIn("SOLDE LIBRE DISPONIBLE", html)
        self.assertNotIn("Versement N", html)
        self.assertNotIn("Facture N&deg;", html)

    def test_free_versement_pdf_accepts_daily_activity_row_shape(self):
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_global_versement_receipt(
                {
                    "customer_name": "Aya",
                    "versements": [
                        {
                            "id": 11,
                            "activity_date": "2026-05-24 10:00:00",
                            "paid_amount": 7000,
                            "total_amount": 7000,
                            "operation_number": "VL-000012",
                            "document_type": "VERSEMENT_LIBRE",
                            "payment_type": "VERSEMENT_LIBRE",
                        }
                    ],
                },
                os.path.join(directory, "free.pdf"),
            )
        )

        self.assertIn("BON DE VERSEMENT LIBRE", html)
        self.assertIn("[DOC:VL-000012]", html)
        self.assertIn("7,000.00 DA", html)
        self.assertIn("Disponible: 7,000.00 DA", html)
        self.assertIn("2026-05-24 10:00:00", html)
        self.assertNotIn("Solde libre restant", html)

    def test_free_versement_pdf_uses_top_level_document_number(self):
        data = {
            "customer_name": "Aya",
            "versements": [
                {
                    "id": 11,
                    "activity_date": "2026-06-05 09:30:00",
                    "paid_amount": 7000,
                    "used_amount": 2000,
                    "available_amount": 5000,
                    "document_number": "V-000011",
                    "document_type": "VERSEMENT",
                    "versement_type": "VERSEMENT_LIBRE",
                }
            ],
        }
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_global_versement_receipt(
                data,
                os.path.join(directory, "free.pdf"),
            )
        )

        self.assertIn("[DOC:V-000011]", html)
        self.assertEqual(html.count("V-000011"), 1)
        self.assertNotIn("[DOC:11]", html)
        self.assertIn("7,000.00 DA", html)
        self.assertIn("(-2,000.00 utilis", html)
        self.assertIn("Disponible: 5,000.00 DA", html)
        self.assertIn("Versement_Libre_V-000011.pdf", invoice_generator.build_free_versement_filename(data))

    def test_free_versement_pdf_formats_legacy_numeric_id_as_vrs_document_number(self):
        html, _output_path, _result = self._capture_html(
            lambda directory: invoice_generator.ReceiptGenerator.generate_global_versement_receipt(
                {
                    "customer_name": "Aya",
                    "versements": [
                        {
                            "id": 11,
                            "payment_date": "2026-05-24",
                            "amount": 50,
                            "remaining_amount": 50,
                            "used_amount": 0,
                        }
                    ],
                },
                os.path.join(directory, "free.pdf"),
            )
        )

        self.assertIn("[DOC:VRS-000011]", html)
        self.assertNotIn("[DOC:11]", html)

    def test_ordinary_versement_generators_reject_credit_client_documents(self):
        credit_data = {
            "customer_name": "Aya",
            "document_type": "CREDIT_CLIENT",
            "versements": [
                {
                    "payment_date": "2026-05-24",
                    "amount": 50,
                    "remaining_amount": 50,
                    "used_amount": 0,
                    "document_type": "CREDIT_CLIENT",
                    "payment_type": "LEGACY_CLIENT_CREDIT",
                }
            ],
        }

        with self.assertRaises(ValueError):
            invoice_generator.ReceiptGenerator.generate_global_versement_receipt(credit_data, "x.pdf")
        with self.assertRaises(ValueError):
            invoice_generator.ReceiptGenerator.generate_product_versement_receipt(credit_data, "x.pdf")

    def test_receipt_rows_only_show_other_versement_document_numbers(self):
        self.assertEqual(
            invoice_generator._payment_operation_prefix(
                {"operation_number": "VRS-000004"},
                12,
                "VRS-000004",
            ),
            "",
        )
        self.assertIn(
            "VRS-000005",
            invoice_generator._payment_operation_prefix(
                {"operation_number": "VRS-000005"},
                12,
                "VRS-000004",
            ),
        )
        prefix = invoice_generator._payment_operation_prefix(
            {"operation_number": "VRS-000005"},
            12,
            "VRS-000004",
        )
        self.assertIn("VRS-000005", prefix)


class PdfHelperTests(unittest.TestCase):
    def test_normalize_config_merges_defaults_and_repairs_legacy_alignment(self):
        config = invoice_generator.PdfHelper.normalize_pdf_config({
            "page_size": "A4",
            "logo": {"align": "Ã€ droite du nom"},
            "display": {"show_history": False},
        })
        self.assertEqual(config["page_size"], "A4")
        self.assertEqual(config["logo"]["align"], "À droite du nom")
        self.assertFalse(config["display"]["show_history"])
        self.assertIn("normal", config["fonts"])
        self.assertTrue(config["display"]["show_versement_items_section"])
        self.assertTrue(config["display"]["show_versement_payment_rate"])
        self.assertEqual(config["texts"]["versement_payments_section_title"], "Versements sur produit")

    def test_document_text_code_pads_numeric_facture_identifier(self):
        config = invoice_generator.PdfHelper.default_pdf_config()
        config["codes"]["invoice_barcode_mode"] = "Texte"
        with patch.object(invoice_generator.PdfHelper, "get_base64_barcode", return_value=""):
            html = invoice_generator.PdfHelper.build_document_code_html(config, 7, 12)
        self.assertIn("N° 00007", html)
        self.assertEqual(invoice_generator.PdfHelper.build_document_code_html(config, "", 12), "")

    def test_document_barcode_only_mode_does_not_duplicate_visible_number(self):
        config = invoice_generator.PdfHelper.default_pdf_config()
        config["codes"]["invoice_barcode_mode"] = "Code-Barres uniquement"
        with patch.object(invoice_generator.PdfHelper, "get_base64_barcode", return_value="data:image/png;base64,X"):
            html = invoice_generator.PdfHelper.build_document_code_html(config, "VRS-000010", 12)
        self.assertIn("<img", html)
        self.assertNotIn("VRS-000010", html)


class VersementDocumentNumberTests(unittest.TestCase):
    def test_each_free_versement_receives_its_own_number(self):
        first = ScriptedCursor(lastrowid=1)
        second = ScriptedCursor(lastrowid=2)

        self.assertEqual(ensure_versement_operation(first, 3, payment_type="VERSEMENT_LIBRE"), 1)
        self.assertEqual(ensure_versement_operation(second, 3, payment_type="VERSEMENT_LIBRE"), 2)
        self.assertEqual(first.executed[1][1], ("VRS-000001", 1))
        self.assertEqual(second.executed[1][1], ("VRS-000002", 2))

    def test_product_receipt_filename_keeps_real_facture_reference_only(self):
        filename = invoice_generator.build_product_versement_filename(
            {
                "sale_id": 25,
                "versements": [{"operation_number": "VRS-000003"}],
            },
            "2026-05-24_19-00-00",
        )
        self.assertEqual(
            filename,
            "2026-05-24_19-00-00_Versement_Produit_VRS-000003.pdf",
        )
        self.assertEqual(
            invoice_generator.build_product_versement_filename(
                {
                    "sale_id": 25,
                    "facture_number": "F-000025",
                    "versements": [{"operation_number": "VRS-000003"}],
                },
                "2026-05-24_19-00-00",
            ),
            "2026-05-24_19-00-00_Versement_Produit_VRS-000003_Facture_F-000025.pdf",
        )
        self.assertEqual(
            invoice_generator.build_product_versement_filename(
                {"versements": [{"operation_number": "VRS-000003"}]}
            ),
            "Versement_Produit_VRS-000003.pdf",
        )

    def test_free_and_credit_filenames_use_dedicated_prefixes(self):
        self.assertEqual(
            invoice_generator.build_free_versement_filename(
                {"versements": [{"operation_number": "VRS-000005"}]},
                "2026-05-24_19-00-00",
            ),
            "2026-05-24_19-00-00_Versement_Libre_VRS-000005.pdf",
        )
        self.assertEqual(
            invoice_generator.build_credit_client_filename(
                {"receipt_number": "CC-000008"},
                "2026-05-24_19-00-00",
            ),
            "2026-05-24_19-00-00_Credit_Client_CC-000008.pdf",
        )

    def test_thermal_versement_primary_number_does_not_invent_facture_reference(self):
        numbers = print_functions._thermal_document_numbers(
            {
                "sale_id": 25,
                "versements": [{"operation_number": "VRS-000003"}],
            },
            "Versement",
        )
        self.assertEqual(numbers, ("VRS-000003", "", "VRS-000003"))
        self.assertEqual(
            print_functions._thermal_document_numbers({"sale_id": 25}, "Facture")[0],
            "00025",
        )

    def test_thermal_versement_prefers_official_facture_reference(self):
        numbers = print_functions._thermal_document_numbers(
            {
                "sale_id": 321,
                "facture_number": "F-000006",
                "versements": [{"operation_number": "V-000016"}],
            },
            "Versement",
        )

        self.assertEqual(numbers, ("V-000016", "F-000006", "V-000016"))
        self.assertEqual(
            print_functions._thermal_document_numbers(
                {
                    "sale_id": 321,
                    "facture_number": "00321",
                    "versements": [{"operation_number": "V-000016"}],
                },
                "Versement",
            ),
            ("V-000016", "", "V-000016"),
        )

    def test_thermal_facture_numbers_ignore_any_versement_reference(self):
        numbers = print_functions._thermal_document_numbers(
            {
                "sale_id": 25,
                "operation_number": "VRS-000099",
                "versements": [{"operation_number": "VRS-000099"}],
            },
            "Facture",
        )

        self.assertEqual(numbers, ("00025", "", ""))

    def test_thermal_facture_prefers_official_facture_number(self):
        numbers = print_functions._thermal_document_numbers(
            {
                "sale_id": 321,
                "facture_number": "F-000006",
            },
            "Facture",
        )

        self.assertEqual(numbers, ("F-000006", "", ""))

    def test_thermal_core_numbers_match_a4_document_helpers(self):
        product_data = {
            "sale_id": 321,
            "facture_number": "F-000006",
            "versements": [{"operation_number": "V-000016"}],
        }
        self.assertEqual(invoice_generator._versement_operation_number(product_data), "V-000016")
        self.assertEqual(invoice_generator._facture_reference_number(product_data), "F-000006")
        self.assertEqual(
            print_functions._thermal_document_numbers(product_data, "Versement"),
            ("V-000016", "F-000006", "V-000016"),
        )

        facture_data = {"sale_id": 321, "facture_number": "F-000006"}
        self.assertEqual(invoice_generator._facture_document_number(facture_data["facture_number"]), "F-000006")
        self.assertEqual(
            print_functions._thermal_document_numbers(facture_data, "Facture"),
            ("F-000006", "", ""),
        )

    def test_thermal_facture_preserves_legacy_facture_number_for_actual_facture(self):
        numbers = print_functions._thermal_document_numbers(
            {
                "sale_id": 999,
                "facture_number": "00321",
            },
            "Facture",
        )

        self.assertEqual(numbers, ("00321", "", ""))

    def test_thermal_versement_kind_and_validation_follow_document_policy(self):
        self.assertEqual(
            print_functions._thermal_versement_kind(
                {"sale_id": 25, "versements": [{"operation_number": "VRS-000003"}]}
            ),
            "VERSEMENT_PRODUIT",
        )
        self.assertEqual(
            print_functions._thermal_versement_kind(
                {"versements": [{"sale_id": 25, "operation_number": "VRS-000003"}]}
            ),
            "VERSEMENT_PRODUIT",
        )
        self.assertEqual(
            print_functions._thermal_document_numbers(
                {"versements": [{"sale_id": 25, "operation_number": "VRS-000003"}]},
                "Versement",
            ),
            ("VRS-000003", "", "VRS-000003"),
        )
        self.assertEqual(
            print_functions._thermal_versement_kind(
                {"versements": [{"operation_number": "VRS-000004", "document_type": "VERSEMENT_LIBRE"}]}
            ),
            "VERSEMENT_LIBRE",
        )
        self.assertEqual(
            print_functions._thermal_document_numbers(
                {
                    "versements": [
                        {
                            "document_number": "V-000011",
                            "document_type": "VERSEMENT",
                            "versement_type": "VERSEMENT_LIBRE",
                        }
                    ]
                },
                "Versement",
            ),
            ("V-000011", "", "V-000011"),
        )
        with self.assertRaises(ValueError):
            print_functions._validate_thermal_versement_payload(
                {
                    "document_type": "CREDIT_CLIENT",
                    "versements": [{"payment_type": "LEGACY_CLIENT_CREDIT"}],
                }
            )
        with self.assertRaises(ValueError):
            print_functions._validate_thermal_versement_payload({"sale_id": 25})

    def test_thermal_print_routes_credit_to_dedicated_template(self):
        with patch.object(print_functions, "_execute_qpainter_print", return_value=1) as execute:
            self.assertEqual(
                print_functions.print_thermal_bon_versement(
                    {"sale_id": 25, "versements": [{"operation_number": "VRS-000003"}]}
                ),
                1,
            )
            execute.assert_called_once_with(
                {"sale_id": 25, "versements": [{"operation_number": "VRS-000003"}]},
                "Versement",
                printer_name=None,
            )

        with self.assertRaises(ValueError):
            print_functions.print_thermal_bon_versement(
                {"document_type": "CREDIT_CLIENT", "versements": [{"payment_type": "LEGACY_CLIENT_CREDIT"}]}
            )

        with patch.object(print_functions, "_execute_qpainter_print", return_value=1) as execute:
            self.assertEqual(print_functions.print_thermal_credit_client({"receipt_number": "CC-000008"}), 1)
            execute.assert_called_once_with({"receipt_number": "CC-000008"}, "CreditClient", printer_name=None)

    def test_thermal_print_accepts_explicit_physical_printer_name(self):
        with patch.object(print_functions, "_execute_qpainter_print", return_value=1) as execute:
            self.assertEqual(
                print_functions.print_thermal_bon_versement(
                    {"sale_id": 25, "versements": [{"operation_number": "VRS-000003"}]},
                    printer_name="Thermal",
                ),
                1,
            )
            execute.assert_called_once_with(
                {"sale_id": 25, "versements": [{"operation_number": "VRS-000003"}]},
                "Versement",
                printer_name="Thermal",
            )

    def test_thermal_print_rejects_invalid_physical_printer(self):
        printer = Mock()
        printer.isValid.return_value = False
        with patch.object(print_functions, "get_thermal_config", return_value={"printer_name": "Thermal"}), patch.object(
            print_functions,
            "QPrinter",
            return_value=printer,
        ), patch.object(print_functions, "QPainter") as painter:
            with self.assertRaisesRegex(ValueError, "Thermal"):
                print_functions._execute_qpainter_print({}, "Facture", printer_name="Thermal")

        printer.setPrinterName.assert_called_once_with("Thermal")
        painter.assert_not_called()

    def test_versement_number_helpers_fall_back_to_nested_history_and_sale_number(self):
        self.assertEqual(
            invoice_generator._versement_operation_number(
                {"payments_history": [{"operation_number": "VRS-000009"}]}
            ),
            "VRS-000009",
        )
        self.assertEqual(invoice_generator._formatted_sale_number("9"), "00009")
        self.assertEqual(invoice_generator._formatted_sale_number("LEGACY"), "LEGACY")
        self.assertEqual(print_functions._thermal_display_number("9"), "00009")

    def test_thermal_facture_date_prefers_printed_at(self):
        self.assertEqual(
            print_functions._thermal_document_datetime(
                {
                    "date": datetime.datetime(2026, 5, 24, 9, 0),
                    "printed_at": datetime.datetime(2026, 6, 3, 15, 45, 12),
                },
                "Facture",
            ),
            "2026-06-03 15:45",
        )

    def test_thermal_versement_helpers_accept_pdf_payload_shapes(self):
        product_summary = print_functions._thermal_product_summary_lines(
            {
                "total_price": 20000,
                "total_weight": 2.0,
                "total_paid": 5000,
                "remaining_amount": 15000,
                "exact_paid_weight": 0.5,
                "remaining_weight": 1.5,
            },
            "DA",
        )
        self.assertIn(("Montant facture :", "20,000.00 DA"), product_summary)
        self.assertIn(("Total paye :", "5,000.00 DA"), product_summary)
        self.assertNotIn(("Reste DA :", "15,000.00 DA"), product_summary)
        self.assertIn(("Poids acquis :", "0.50 Gr"), product_summary)
        self.assertIn(("Reste poids :", "1.50 Gr"), product_summary)

        product_rows = print_functions._thermal_product_item_rows(
            {
                "items": [
                    {
                        "name": "Produit A",
                        "cart_sold_weight": 5,
                        "cart_line_total": 50000,
                        "item_paid_weight": 2,
                        "item_paid_amount": 20000,
                        "item_remaining_weight": 3,
                        "item_remaining_amount": 30000,
                    },
                    {
                        "name": "Produit B",
                        "cart_sold_weight": 3,
                        "cart_line_total": 30000,
                        "item_paid_weight": 3,
                        "item_paid_amount": 30000,
                        "item_remaining_weight": 0,
                        "item_remaining_amount": 0,
                    },
                ]
            },
            "DA",
        )
        self.assertEqual(product_rows[0][3], "3.00 Gr\n30,000.00 DA")
        self.assertEqual(product_rows[1][3], "0.00 Gr\n0.00 DA")

        free_summary = print_functions._thermal_free_summary_lines(
            {
                "versements": [
                    {
                        "paid_amount": 7000,
                        "used_amount": 2000,
                        "remaining_amount": 5000,
                        "activity_date": "2026-05-24 10:00:00",
                    }
                ]
            },
            "DA",
        )
        self.assertIn(("Montant libre :", "7,000.00 DA"), free_summary)
        self.assertIn(("Disponible :", "5,000.00 DA"), free_summary)
        self.assertNotIn(("Solde libre :", "5,000.00 DA"), free_summary)
        self.assertEqual(
            print_functions._thermal_payment_datetime(
                {"activity_date": "2026-05-24 10:00:00"}
            ),
            "2026-05-24 10:00:00",
        )

    def test_thermal_versement_payment_rate_uses_payment_record(self):
        self.assertEqual(
            print_functions._thermal_payment_rate(
                {"amount": 20000, "paid_weight": 2.0, "metal_rate_reference": 10000}
            ),
            10000,
        )
        self.assertEqual(
            print_functions._thermal_payment_rate(
                {"amount": 12000, "paid_weight": 1.0}
            ),
            12000,
        )

    def test_thermal_free_receipt_falls_back_to_receipt_id_when_no_vrs_exists(self):
        self.assertEqual(
            print_functions._thermal_document_numbers({"id": 12}, "Versement"),
            ("00012", "", ""),
        )


class ThermalReceiptRenderingTests(unittest.TestCase):
    def _base_config(self, **overrides):
        config = {
            "center_x": 288,
            "margin": 20,
            "font_title": 28,
            "font_normal": 20,
            "store_name": "Gold Shop",
            "activity": "Bijouterie",
            "address": "Alger",
            "phone": "021",
            "mobile": "0550",
            "footer_text": "Merci",
            "page_width": 576,
            "barcode_height": 42,
            "show_barcode": True,
            "show_item_barcode": False,
            "show_weight": True,
            "show_history": True,
        }
        config.update(overrides)
        return config

    def _render_thermal(self, data, doc_type, **config_overrides):
        painter = _RecordingPainter()
        barcode_values = []

        def fake_barcode(value, _width, _height, with_text=False):
            barcode_values.append(str(value))
            return object()

        with patch.object(print_functions, "generate_barcode_image", side_effect=fake_barcode), patch.object(
            print_functions,
            "generate_qr_image",
            return_value=object(),
        ):
            height = print_functions._draw_thermal_receipt(
                painter,
                576,
                data,
                self._base_config(**config_overrides),
                doc_type,
            )

        return painter, "\n".join(painter.texts), barcode_values, height

    def test_thermal_facture_renders_official_number_and_payment_history(self):
        painter, text, barcode_values, height = self._render_thermal(
            {
                "sale_id": 321,
                "facture_number": "F-000006",
                "client_name": "Sami",
                "currency": "DA",
                "items": [
                    {
                        "barcode": "ART-001",
                        "name": "Bague 18K",
                        "cart_sold_weight": 4.5,
                        "cart_line_total": 90000,
                        "custom_note": "Reservee puis facturee",
                    }
                ],
                "total_brut": 90000,
                "discount": 5000,
                "net": 85000,
                "total_weight": 4.5,
                "paid_weight_equiv": 4.5,
                "remainder_weight": 0,
                "payments_history": [{"payment_date": "2026-06-07 10:00", "amount": 50000}],
                "printed_at": datetime.datetime(2026, 6, 7, 11, 30),
                "amount_in_words": "quatre-vingt cinq mille dinars",
            },
            "Facture",
        )

        self.assertEqual(barcode_values[0], "F-000006")
        self.assertIn("F-000006", text)
        self.assertIn("FACTURE", text)
        self.assertIn("Client : Sami", text)
        self.assertIn("Bague 18K", text)
        self.assertIn("Historique des versements sur produit", text)
        self.assertIn("2026-06-07", text)
        self.assertGreater(height, 0)
        self.assertTrue(painter.images)

    def test_thermal_product_versement_renders_vrs_barcode_and_multi_product_rows(self):
        painter, text, barcode_values, _height = self._render_thermal(
            {
                "sale_id": 321,
                "facture_number": "F-000006",
                "client_name": "Aya",
                "currency": "DA",
                "total_price": 80000,
                "total_weight": 8,
                "total_paid": 30000,
                "exact_paid_weight": 3,
                "remaining_weight": 5,
                "items": [
                    {
                        "name": "Produit A",
                        "cart_sold_weight": 5,
                        "cart_line_total": 50000,
                        "item_paid_weight": 2,
                        "item_paid_amount": 20000,
                        "item_remaining_weight": 3,
                        "item_remaining_amount": 30000,
                    },
                    {
                        "name": "Produit B",
                        "cart_sold_weight": 3,
                        "cart_line_total": 30000,
                        "item_paid_weight": 1,
                        "item_paid_amount": 10000,
                        "item_remaining_weight": 2,
                        "item_remaining_amount": 20000,
                    },
                ],
                "versements": [
                    {
                        "operation_number": "VRS-000007",
                        "payment_date": "2026-06-07 10:00",
                        "amount": 20000,
                        "paid_weight": 2,
                        "metal_rate_reference": 10000,
                    },
                    {
                        "operation_number": "VRS-000007",
                        "payment_date": "2026-06-07 10:10",
                        "amount": 10000,
                        "paid_weight": 1,
                        "metal_rate_reference": 10000,
                    },
                ],
            },
            "Versement",
        )

        self.assertEqual(barcode_values[0], "VRS-000007")
        self.assertIn("BON DE VERSEMENT PRODUIT", text)
        self.assertIn("F-000006", text)
        self.assertIn("VRS-000007", text)
        self.assertIn("Details produits", text)
        self.assertIn("Produit A", text)
        self.assertIn("Produit B", text)
        self.assertIn("3.00 Gr", text)
        self.assertIn("2.00 Gr", text)
        self.assertIn("80,000.00 DA", text)
        self.assertIn("10,000", text)
        self.assertGreaterEqual(len(painter.lines), 1)

    def test_thermal_free_credit_and_rapid_receipts_render_distinct_templates(self):
        _painter, free_text, free_barcodes, _height = self._render_thermal(
            {
                "client_name": "Nadia",
                "currency": "DA",
                "versements": [
                    {
                        "operation_number": "VRS-000011",
                        "document_type": "VERSEMENT_LIBRE",
                        "payment_date": "2026-06-07 09:00",
                        "amount": 7000,
                        "used_amount": 2000,
                        "remaining_amount": 5000,
                    }
                ],
            },
            "Versement",
        )
        self.assertEqual(free_barcodes[0], "VRS-000011")
        self.assertIn("BON DE VERSEMENT LIBRE", free_text)
        self.assertIn("Disponible :", free_text)
        self.assertIn("5,000.00 DA", free_text)

        _painter, credit_text, credit_barcodes, _height = self._render_thermal(
            {
                "receipt_number": "CC-000008",
                "client_name": "Nadia",
                "currency": "DA",
                "payments": [
                    {
                        "payment_date": "2026-06-07",
                        "amount": 3000,
                        "remaining_amount": 12000,
                        "note": "reglement",
                    }
                ],
            },
            "CreditClient",
        )
        self.assertEqual(credit_barcodes[0], "CC-000008")
        self.assertIn("REGLEMENT CREDIT CLIENT", credit_text)
        self.assertIn("Reglement credit client", credit_text)

        _painter, rapid_text, _rapid_barcodes, _height = self._render_thermal(
            {
                "operationType": "Achat casse",
                "itemName": "OR casse",
                "weight": 2.75,
            },
            "Rapide",
            show_barcode=False,
        )
        self.assertIn("Achat casse", rapid_text)
        self.assertIn("OR casse", rapid_text)
        self.assertIn("*** Paiement Comptant ***", rapid_text)

    def test_thermal_config_theme_and_public_print_execution_are_covered(self):
        config_payload = json.dumps(
            {
                "thermal_config": {
                    "printer_name": "Legacy",
                    "store_name": "Default",
                    "active_theme": "ticket",
                    "themes": {
                        "ticket": {
                            "printer_name": "Thermal-80",
                            "store_name": "Theme Shop",
                        }
                    },
                }
            }
        )
        with patch.object(print_functions.os.path, "exists", return_value=True), patch(
            "builtins.open",
            mock_open(read_data=config_payload),
        ):
            config = print_functions.get_thermal_config()

        self.assertEqual(config["printer_name"], "Thermal-80")
        self.assertEqual(config["store_name"], "Theme Shop")
        self.assertIn("themes", config)
        self.assertEqual(print_functions._thermal_safe_float("not-a-number", default=7), 7.0)
        self.assertTrue(print_functions._thermal_qr_is_disabled("DESACTIVE"))

        printer = _FakePrinter()
        painter = _RecordingPainter()
        with patch.object(print_functions, "get_thermal_config", return_value=self._base_config(printer_name="Thermal-80")), patch.object(
            print_functions,
            "QPrinter",
            _FakeQPrinterFactory(printer),
        ), patch.object(
            print_functions,
            "QPainter",
            return_value=painter,
        ), patch.object(
            print_functions,
            "generate_barcode_image",
            return_value=object(),
        ):
            result = print_functions.print_thermal_facture(
                {
                    "sale_id": 9,
                    "facture_number": "F-000009",
                    "client_name": "Client",
                    "items": [],
                    "net": 0,
                }
            )

        self.assertEqual(result, 1)
        self.assertEqual(printer.name, "Thermal-80")
        self.assertTrue(painter.begun)
        self.assertTrue(painter.ended)
        self.assertTrue(painter.scales)

        self.assertEqual(print_functions.print_thermal_facture({}, calculate_only=True), 0)
        self.assertEqual(print_functions.print_thermal_bon_versement({"id": 1}, calculate_only=True), 0)
        self.assertEqual(print_functions.print_thermal_credit_client({}, calculate_only=True), 0)
        self.assertEqual(print_functions.print_jewelry_transaction({}, calculate_only=True), 0)
        with patch.object(print_functions, "_execute_qpainter_print", return_value=1) as execute:
            self.assertEqual(print_functions.print_jewelry_transaction({"operationType": "Test"}), 1)
            execute.assert_called_once_with({"operationType": "Test"}, "Rapide")


if __name__ == "__main__":
    unittest.main()
