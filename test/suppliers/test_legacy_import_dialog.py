import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from database.system_logger import active_user_id
from ui.widgets.partners.supplier_import_dialog import SupplierLegacyImportDialog


class SupplierLegacyImportDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_dialog(self):
        service = MagicMock()
        service.stage_workbook_path.return_value = (True, "staged", 31)
        service.get_batch_preview.return_value = (
            {"id": 31, "status": "NEEDS_REVIEW", "error_rows": 1},
            [{
                "id": 7,
                "sheet_name": "Supplier Anonymous",
                "sheet_classification": "SUPPLIER_CANDIDATE",
                "section_hint": "LOCAL",
                "row_number": 3,
                "normalized_values_json": '{"operation_date": "2026-01-02", "raw_weight": "2.000"}',
                "raw_values_json": '{"notes": "review"}',
                "validation_status": "NEEDS_REVIEW",
                "validation_message": "Mapping required.",
            }],
        )
        service.update_row_mapping.return_value = (True, "mapping saved")
        publish = MagicMock()
        publish.get_reconciliation_report.return_value = (
            True, "report", {"accepted_row_count": 1, "tolerance_violations": []}
        )
        publish.publish_batch.return_value = (
            True, "published", {"accepted_row_count": 1, "tolerance_violations": []}
        )
        operations = MagicMock()
        operations.get_supplier_account_summary.return_value = {
            "accounts": [{
                "supplier_account_id": 18,
                "account_code": "LOCAL",
                "reference_metal_type_id": 1,
                "reference_purity": 750,
                "is_active": True,
            }]
        }
        manager = SimpleNamespace(
            legacy_supplier_imports=service,
            legacy_supplier_publish=publish,
            supplier_statements=MagicMock(),
            suppliers=SimpleNamespace(get_all_suppliers=lambda: [{"id": 4, "name": "Supplier"}]),
            supplier_operations=operations,
            metal_types=SimpleNamespace(
                get_all_metal_types=lambda: [{"id": 1, "name": "Gold", "purity_value": 750}]
            ),
        )
        dialog = SupplierLegacyImportDialog(manager)
        self.addCleanup(dialog.close)
        return dialog, service

    def test_staging_preview_displays_rows_without_publish_action(self):
        dialog, service = self.make_dialog()
        dialog.inp_path.setText("anonymous.xls")
        self.assertEqual(dialog.btn_stage.property("permission_key"), "supplier_import_stage")
        self.assertEqual(dialog.btn_publish.property("permission_key"), "supplier_import_publish")
        self.assertEqual(
            dialog.chk_override.property("permission_key"), "supplier_reconciliation_override"
        )
        operation_types = {
            dialog.combo_type.itemData(index) for index in range(dialog.combo_type.count())
        }
        self.assertTrue(
            {"CASH_PAYMENT", "METAL_PAYMENT", "METAL_FIXING_PAYMENT", "RETURN_TO_SUPPLIER"}
            <= operation_types
        )

        token = active_user_id.set(9)
        try:
            with (
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.information"),
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.critical") as critical,
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.warning") as warning,
            ):
                dialog.stage_selected_file()
        finally:
            active_user_id.reset(token)

        critical.assert_not_called()
        warning.assert_not_called()
        service.stage_workbook_path.assert_called_once_with("anonymous.xls", 9)
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 1).text(), "LOCAL")
        self.assertEqual(dialog.table.item(0, 4).text(), "2.000")
        self.assertIn("Revue requise", dialog.table.item(0, 8).text())
        self.assertTrue(hasattr(dialog, "btn_publish"))
        dialog.manager.legacy_supplier_publish.publish_batch.assert_not_called()

    def test_import_mapping_exposes_touch_controls(self):
        dialog, _service = self.make_dialog()

        numpad_buttons = [
            button for button in dialog.findChildren(QPushButton)
            if button.toolTip() == "Pavé numérique"
        ]
        keyboard_buttons = [
            button for button in dialog.findChildren(QPushButton)
            if button.text() == "Clavier"
        ]

        self.assertGreaterEqual(len(numpad_buttons), 1)
        self.assertGreaterEqual(len(keyboard_buttons), 1)
        self.assertTrue(all(button.minimumHeight() >= 48 for button in numpad_buttons))

    def test_wizard_stage_guides_file_analysis_and_preview(self):
        dialog, _service = self.make_dialog()
        self.assertEqual(dialog.current_stage, 0)

        with patch(
            "ui.widgets.partners.supplier_import_dialog.QFileDialog.getOpenFileName",
            return_value=("anonymous.xls", "xls"),
        ):
            dialog.choose_file()
        self.assertEqual(dialog.current_stage, 1)
        self.assertIn("Analyser", dialog.lbl_step.text())

        token = active_user_id.set(9)
        try:
            with patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.information"):
                dialog.stage_selected_file()
        finally:
            active_user_id.reset(token)

        self.assertEqual(dialog.current_stage, 2)
        self.assertIn("NEEDS_REVIEW=1", dialog.lbl_step_help.text())
        dialog.next_stage()
        self.assertEqual(dialog.current_stage, 3)
        self.assertFalse(dialog.mapping_panel.isHidden())

    def test_mapping_can_be_saved_for_entire_section_via_staging_service(self):
        dialog, service = self.make_dialog()
        dialog.batch_id = 31

        token = active_user_id.set(9)
        try:
            dialog.load_preview()
            dialog.select_row(0, 0)
            dialog.combo_supplier.setCurrentIndex(1)
            dialog.combo_account.setCurrentIndex(1)
            dialog.chk_section.setChecked(True)
            with (
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.information"),
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.critical") as critical,
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.warning") as warning,
            ):
                dialog.save_mapping()
        finally:
            active_user_id.reset(token)

        critical.assert_not_called()
        warning.assert_not_called()
        kwargs = service.update_row_mapping.call_args.kwargs
        self.assertEqual(kwargs["supplier_id"], 4)
        self.assertEqual(kwargs["supplier_account_id"], 18)
        self.assertEqual(kwargs["proposed_reference_metal_type_id"], 1)
        self.assertEqual(kwargs["proposed_reference_purity"], 750)
        self.assertTrue(kwargs["apply_to_section"])
        self.assertFalse(kwargs["accept_calculation_warning"])

    def test_needs_mapping_sheet_is_explicitly_rebuilt_before_rows_are_reviewed(self):
        dialog, service = self.make_dialog()
        dialog.inp_path.setText("anonymous.xls")
        dialog.batch_id = 31
        dialog.selected_row = {
            "id": 8,
            "sheet_name": "Ballo",
            "sheet_classification": "NEEDS_MAPPING",
            "row_number": 0,
        }

        token = active_user_id.set(9)
        try:
            with (
                patch(
                    "ui.widgets.partners.supplier_import_dialog.QMessageBox.question",
                    return_value=QMessageBox.Yes,
                ),
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.information"),
            ):
                dialog.include_selected_sheet()
        finally:
            active_user_id.reset(token)

        service.stage_workbook_path.assert_called_once_with(
            "anonymous.xls",
            9,
            confirm_duplicate=True,
            manually_included_sheets=["Ballo"],
        )

    def test_reconciliation_and_publish_require_explicit_publish_action(self):
        dialog, _service = self.make_dialog()
        dialog.batch_id = 31

        token = active_user_id.set(9)
        try:
            dialog.preview_reconciliation()
            with (
                patch(
                    "ui.widgets.partners.supplier_import_dialog.QMessageBox.question",
                    return_value=QMessageBox.Yes,
                ),
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.information"),
            ):
                dialog.publish_batch()
        finally:
            active_user_id.reset(token)

        dialog.manager.legacy_supplier_publish.get_reconciliation_report.assert_called_once_with(
            31, 9, "HISTORICAL_ROWS", None
        )
        dialog.manager.legacy_supplier_publish.publish_batch.assert_called_once_with(
            31, 9, "HISTORICAL_ROWS", cutoff_date=None, override_reason=""
        )

    def test_publish_is_blocked_while_preview_has_unresolved_rows(self):
        dialog, _service = self.make_dialog()
        dialog.batch_id = 31

        token = active_user_id.set(9)
        try:
            dialog.load_preview()
            with patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.warning") as warning:
                dialog.publish_batch()
        finally:
            active_user_id.reset(token)

        warning.assert_called_once()
        self.assertIn("Publication bloquee", warning.call_args.args[1])
        dialog.manager.legacy_supplier_publish.publish_batch.assert_not_called()

    def test_override_publish_requires_written_reason_before_confirmation(self):
        dialog, _service = self.make_dialog()
        dialog.batch_id = 31
        dialog.chk_override.setChecked(True)

        token = active_user_id.set(9)
        try:
            with (
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.warning") as warning,
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.question") as question,
            ):
                dialog.publish_batch()
        finally:
            active_user_id.reset(token)

        warning.assert_called_once()
        self.assertIn("Motif override", warning.call_args.args[1])
        question.assert_not_called()
        dialog.manager.legacy_supplier_publish.publish_batch.assert_not_called()

    def test_reconciliation_report_can_be_exported_after_preview(self):
        dialog, _service = self.make_dialog()
        dialog.batch_id = 31
        token = active_user_id.set(9)
        try:
            dialog.preview_reconciliation()
        finally:
            active_user_id.reset(token)

        token = active_user_id.set(9)
        try:
            with (
                patch(
                    "ui.widgets.partners.supplier_import_dialog.QFileDialog.getSaveFileName",
                    return_value=("report.xlsx", "xlsx"),
                ),
                patch("ui.widgets.partners.supplier_import_dialog.QMessageBox.information"),
            ):
                dialog.export_reconciliation_report()
        finally:
            active_user_id.reset(token)

        dialog.manager.supplier_statements.export_reconciliation_xlsx.assert_called_once_with(
            dialog.reconciliation_report, "report.xlsx", user_id=9
        )


if __name__ == "__main__":
    unittest.main()
