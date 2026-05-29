import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication

from database.system_logger import active_user_id
from ui.widgets.partners.supplier_statement_dialog import (
    SupplierDebtSummaryDialog,
    SupplierStatementDialog,
)


def sample_statement():
    return {
        "supplier": {"name": "Supplier Anonymous"},
        "account": None,
        "start_date": QDate(2026, 1, 1).toPython(),
        "end_date": QDate(2026, 1, 31).toPython(),
        "opening_balance": {"gold_weight": Decimal("1"), "silver_weight": Decimal("0"), "money_dzd": Decimal("5")},
        "closing_balance": {"gold_weight": Decimal("3"), "silver_weight": Decimal("0"), "money_dzd": Decimal("21")},
        "rows": [{
            "operation_date": "2026-01-02",
            "operation_number": "SUP-000001",
            "status": "POSTED",
            "source_kind": "LEGACY_IMPORT",
            "account_code": "LOCAL",
            "operation_type": "GOODS_RECEIPT",
            "description": "receipt",
            "item_description": "item",
            "raw_weight": Decimal("2"),
            "input_purity": Decimal("750"),
            "accounted_weight": Decimal("2"),
            "labor_price_per_gram": Decimal("8"),
            "labor_amount": Decimal("16"),
            "money_amount": Decimal("16"),
            "weight_delta": Decimal("2"),
            "money_delta": Decimal("16"),
            "running_gold_weight": Decimal("3"),
            "running_silver_weight": Decimal("0"),
            "running_money_dzd": Decimal("21"),
            "source_row_reference": "LegacyImportRows:7",
            "legacy_batch_id": 31,
            "requires_review": True,
            "is_imported": True,
            "is_corrected": False,
        }],
    }


class SupplierStatementDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        token = active_user_id.set(9)
        self.addCleanup(active_user_id.reset, token)

    def make_manager(self):
        statements = MagicMock()
        statements.get_supplier_statement.return_value = sample_statement()
        statements.get_supplier_debt_summary.return_value = {
            "rows": [{
                "supplier_name": "Supplier Anonymous", "account_code": "LOCAL",
                "reference_purity": 875, "gold_weight": Decimal("10"),
                "gold_equivalent_750": Decimal("11.667"), "silver_weight": Decimal("1"),
                "money_dzd": Decimal("50"),
            }],
            "totals": {
                "gold_weight": Decimal("10"), "gold_equivalent_750": Decimal("11.667"),
                "silver_weight": Decimal("1"), "money_dzd": Decimal("50"),
            },
        }
        operations = MagicMock()
        operations.get_supplier_account_summary.return_value = {
            "accounts": [{
                "supplier_account_id": 10, "account_code": "LOCAL", "account_name": "Locale"
            }]
        }
        return SimpleNamespace(supplier_statements=statements, supplier_operations=operations)

    def test_statement_dialog_displays_source_review_state_and_filters_account(self):
        manager = self.make_manager()
        dialog = SupplierStatementDialog(manager, 2, "Supplier Anonymous")
        self.addCleanup(dialog.close)
        dialog.combo_account.setCurrentIndex(1)
        dialog.date_from.setDate(QDate(2026, 1, 1))
        dialog.date_to.setDate(QDate(2026, 1, 31))

        dialog.load_statement()
        dialog.select_row(0, 0)

        manager.supplier_statements.get_supplier_statement.assert_called_with(
            2, QDate(2026, 1, 1).toPython(), QDate(2026, 1, 31).toPython(), 10,
            user_id=9,
        )
        self.assertEqual(dialog.table.item(0, 3).text(), "Crédit fournisseur")
        self.assertEqual(dialog.table.item(0, 4).text(), "Crédit fournisseur / À vérifier")
        self.assertIn("Archive #7", dialog.txt_detail.toPlainText())
        self.assertIn("Ouverture", dialog.lbl_opening.text())
        self.assertEqual(dialog.btn_export.property("permission_key"), "supplier_statement_export")
        self.assertGreaterEqual(dialog.table.verticalHeader().defaultSectionSize(), 42)

    def test_statement_dialog_marks_supplier_credit_operations(self):
        manager = self.make_manager()
        statement = sample_statement()
        statement["rows"][0].update({
            "source_kind": "SUPPLIER_CREDIT",
            "operation_type": "OPENING_BALANCE",
            "requires_review": False,
            "is_imported": False,
        })
        manager.supplier_statements.get_supplier_statement.return_value = statement

        dialog = SupplierStatementDialog(manager, 2, "Supplier Anonymous")
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.item(0, 4).text(), "Balance initiale")
        self.assertEqual(dialog.table.item(0, 3).text(), "Balance initiale")

    def test_statement_dialog_exports_current_report(self):
        manager = self.make_manager()
        dialog = SupplierStatementDialog(manager, 2, "Supplier Anonymous")
        self.addCleanup(dialog.close)
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "statement.xlsx")
            with (
                patch(
                    "ui.widgets.partners.supplier_statement_dialog.QFileDialog.getSaveFileName",
                    return_value=(path, "xlsx"),
                ),
                patch("ui.widgets.partners.supplier_statement_dialog.QMessageBox.information"),
            ):
                dialog.export_statement()

        manager.supplier_statements.export_statement_xlsx.assert_called_once_with(
            dialog.statement, path, user_id=9
        )

    def test_debt_summary_dialog_displays_equivalent_750_and_exports(self):
        manager = self.make_manager()
        dialog = SupplierDebtSummaryDialog(manager)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.item(0, 4).text(), "11.667")
        self.assertIn("Equivalent 750", dialog.lbl_totals.text())
        with patch(
            "ui.widgets.partners.supplier_statement_dialog.QFileDialog.getSaveFileName",
            return_value=("summary.xlsx", "xlsx"),
        ), patch("ui.widgets.partners.supplier_statement_dialog.QMessageBox.information"):
            dialog.export_report()
        manager.supplier_statements.export_debt_summary_xlsx.assert_called_once_with(
            dialog.report, "summary.xlsx", user_id=9
        )


if __name__ == "__main__":
    unittest.main()
