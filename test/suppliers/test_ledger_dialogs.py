import os
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton

from database.system_logger import active_user_id
from ui.widgets.partners.supplier_ledger_dialogs import (
    SupplierAccountsDialog,
    SupplierCreditDialog,
    SupplierReceiptDialog,
)


ACCOUNTS = [
    {
        "supplier_account_id": 10,
        "account_code": "LOCAL",
        "account_name": "Locale",
        "account_type": "LOCAL",
        "reference_metal_type_id": 1,
        "reference_purity": 750,
        "is_active": True,
        "gold_balance_grams": 2,
        "silver_balance_grams": 0,
        "money_balance_dzd": 40,
    },
    {
        "supplier_account_id": 11,
        "account_code": "IMPORT",
        "account_name": "Importation",
        "account_type": "IMPORT",
        "reference_metal_type_id": 1,
        "reference_purity": 750,
        "is_active": True,
        "gold_balance_grams": 3,
        "silver_balance_grams": 0,
        "money_balance_dzd": 60,
    },
]


class SupplierLedgerDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_receipt(self):
        dialog = SupplierReceiptDialog(
            "Rachid Batna",
            ACCOUNTS,
            [{"id": 6, "name": "Coffre"}],
            [{"id": 4, "code": "OR"}],
        )
        self.addCleanup(dialog.close)
        return dialog

    def test_receipt_account_selector_supports_local_and_import(self):
        dialog = self.make_receipt()

        self.assertEqual(dialog.btn_save.property("permission_key"), "supplier_operation_create")
        self.assertEqual(dialog.combo_account.count(), 2)
        self.assertEqual(dialog.combo_account.currentData()["account_code"], "LOCAL")
        dialog.combo_account.setCurrentIndex(1)
        self.assertEqual(dialog.combo_account.currentData()["account_code"], "IMPORT")

    def test_receipt_dialog_exposes_touch_numpads(self):
        dialog = self.make_receipt()

        buttons = [
            button for button in dialog.findChildren(QPushButton)
            if button.objectName() == "btn_supplier_touch_numpad"
            or button.toolTip() in {"Pave numerique", "Pavé numérique"}
        ]

        self.assertGreaterEqual(len(buttons), 4)
        self.assertTrue(all(button.minimumHeight() >= 48 for button in buttons))

    def test_weight_and_labor_preview_uses_account_purity(self):
        values = SupplierReceiptDialog.calculate_values(10, 710, 750, 8)

        self.assertEqual(values["accounted_weight"], Decimal("9.467"))
        self.assertEqual(values["calculated_labor_amount"], Decimal("80.00"))
        self.assertFalse(values["requires_review"])

    def test_entered_montant_difference_warns_and_is_kept_in_payload(self):
        dialog = self.make_receipt()
        dialog.spin_weight.setValue(10)
        dialog.spin_purity.setValue(710)
        dialog.spin_labor.setValue(8)
        dialog.chk_entered_amount.setChecked(True)
        dialog.spin_amount.setValue(90)

        with patch.object(QMessageBox, "warning") as warning:
            dialog.add_line()

        warning.assert_called_once()
        data = dialog.get_data()
        self.assertTrue(data["requires_review"])
        self.assertEqual(data["lines"][0]["money_amount"], Decimal("90.00"))
        self.assertIn("revue requise", dialog.lbl_review.text())

    def test_receipt_validate_shows_summary_before_accepting(self):
        dialog = self.make_receipt()
        dialog.spin_weight.setValue(10)
        dialog.spin_purity.setValue(750)
        dialog.spin_labor.setValue(8)
        dialog.add_line()

        with patch(
            "ui.widgets.partners.supplier_touch_helpers.QMessageBox.question",
            return_value=QMessageBox.Yes,
        ) as question:
            dialog.validate_and_accept()

        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertIn("Poids brut total", question.call_args.args[2])

    def test_account_dialog_saves_local_and_import_via_service(self):
        service = MagicMock()
        service.get_supplier_account_summary.return_value = {
            "accounts": ACCOUNTS,
            "totals": {"gold_balance_grams": 5, "silver_balance_grams": 0, "money_balance_dzd": 100},
        }
        service.save_supplier_account.side_effect = [
            (True, "ok", 10),
            (True, "ok", 11),
        ]
        manager = SimpleNamespace(supplier_operations=service)
        dialog = SupplierAccountsDialog(
            manager,
            2,
            "Rachid",
            [{"id": 1, "name": "Or", "purity_value": 750}],
        )
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.btn_save.property("permission_key"), "supplier_operation_create")

        token = active_user_id.set(9)
        try:
            dialog.inp_code.setText("LOCAL")
            dialog.inp_name.setText("Locale")
            dialog.spin_purity.setValue(750)
            dialog.save_account()
            dialog.clear_editor()
            dialog.inp_code.setText("IMPORT")
            dialog.inp_name.setText("Importation")
            dialog.combo_type.setCurrentIndex(dialog.combo_type.findData("IMPORT"))
            dialog.spin_purity.setValue(750)
            dialog.save_account()
        finally:
            active_user_id.reset(token)

        self.assertEqual(service.save_supplier_account.call_count, 2)
        self.assertEqual(service.save_supplier_account.call_args_list[0].args[1], "LOCAL")
        self.assertEqual(service.save_supplier_account.call_args_list[1].args[1], "IMPORT")

    def test_accounts_table_displays_subtotals_and_supplier_total(self):
        service = MagicMock()
        service.get_supplier_account_summary.return_value = {
            "accounts": ACCOUNTS,
            "totals": {"gold_balance_grams": 5, "silver_balance_grams": 0, "money_balance_dzd": 100},
        }
        dialog = SupplierAccountsDialog(
            SimpleNamespace(supplier_operations=service),
            2,
            "Zelbah Rachid",
            [{"id": 1, "name": "Or", "purity_value": 750}],
        )
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.table.item(0, 0).text(), "LOCAL")
        self.assertEqual(dialog.table.item(1, 0).text(), "IMPORT")
        self.assertEqual(dialog.table.item(2, 0).text(), "TOTAL")
        self.assertEqual(dialog.table.item(2, 6).text(), "5.000")

    def test_disabling_selected_import_account_calls_status_service_without_delete(self):
        service = MagicMock()
        service.get_supplier_account_summary.return_value = {
            "accounts": ACCOUNTS,
            "totals": {"gold_balance_grams": 5, "silver_balance_grams": 0, "money_balance_dzd": 100},
        }
        service.set_supplier_account_active.return_value = (True, "ok")
        dialog = SupplierAccountsDialog(
            SimpleNamespace(supplier_operations=service),
            2,
            "Rachid",
            [{"id": 1, "name": "Or", "purity_value": 750}],
        )
        self.addCleanup(dialog.close)
        dialog.select_account(1, 0)

        token = active_user_id.set(9)
        try:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                dialog.toggle_account()
        finally:
            active_user_id.reset(token)

        service.set_supplier_account_active.assert_called_once_with(2, 11, False, 9)

    def test_supplier_credit_dialog_returns_clean_payload_for_existing_supplier(self):
        manager = SimpleNamespace(
            suppliers=SimpleNamespace(get_suppliers_with_current_balances=MagicMock(return_value=[
                {"id": 2, "name": "Rachid"}
            ])),
            supplier_operations=SimpleNamespace(get_supplier_account_summary=MagicMock(return_value={
                "accounts": ACCOUNTS,
            })),
        )
        dialog = SupplierCreditDialog(manager, selected_supplier={"id": 2, "name": "Rachid"})
        self.addCleanup(dialog.close)

        dialog.combo_account.setCurrentIndex(1)
        dialog.inp_article.setText("Balance initiale")
        dialog.spin_raw_weight.setValue(3)
        dialog.spin_input_purity.setValue(750)
        dialog.spin_labor_price.setValue(8)
        dialog.spin_money_amount.setValue(120)

        payload = dialog.get_payload()

        self.assertEqual(payload["supplier_id"], 2)
        self.assertEqual(payload["supplier_name"], "Rachid")
        self.assertEqual(payload["supplier_account_id"], 10)
        self.assertEqual(payload["account_code"], "LOCAL")
        self.assertEqual(payload["operation_type"], "OPENING_BALANCE")
        self.assertEqual(payload["article_description"], "Balance initiale")
        self.assertEqual(payload["accounted_weight"], 3)
        self.assertEqual(payload["labor_amount"], 24)
        self.assertEqual(dialog._validation_error(payload), "")

    def test_supplier_credit_dialog_calculates_accounted_weight_from_reference_purity(self):
        manager = SimpleNamespace(
            suppliers=SimpleNamespace(get_suppliers_with_current_balances=MagicMock(return_value=[
                {"id": 2, "name": "Rachid"}
            ])),
            supplier_operations=SimpleNamespace(get_supplier_account_summary=MagicMock(return_value={
                "accounts": ACCOUNTS,
            })),
        )
        dialog = SupplierCreditDialog(manager, selected_supplier={"id": 2, "name": "Rachid"})
        self.addCleanup(dialog.close)

        dialog.combo_account.setCurrentIndex(2)
        dialog.spin_raw_weight.setValue(10)
        dialog.spin_input_purity.setValue(875)
        dialog.spin_labor_price.setValue(6)

        payload = dialog.get_payload()

        self.assertEqual(payload["supplier_account_id"], 11)
        self.assertEqual(payload["accounted_weight"], 11.667)
        self.assertEqual(payload["labor_amount"], 60)

    def test_supplier_credit_dialog_rejects_invalid_payload(self):
        manager = SimpleNamespace(
            suppliers=SimpleNamespace(get_suppliers_with_current_balances=MagicMock(return_value=[])),
            supplier_operations=SimpleNamespace(get_supplier_account_summary=MagicMock(return_value={"accounts": []})),
        )
        dialog = SupplierCreditDialog(manager)
        self.addCleanup(dialog.close)

        payload = dialog.get_payload()
        self.assertIn("fournisseur", dialog._validation_error(payload).lower())

        dialog.inp_supplier_name.setText("Nouveau")
        payload = dialog.get_payload()
        self.assertIn("compte", dialog._validation_error(payload).lower())

        dialog.combo_account.setEditText("LOCAL")
        payload = dialog.get_payload()
        self.assertIn("poids", dialog._validation_error(payload).lower())

        dialog.combo_operation_type.setCurrentIndex(dialog.combo_operation_type.findData("LABOR_CHARGE"))
        payload = dialog.get_payload()
        self.assertIn("façon", dialog._validation_error(payload).lower())


if __name__ == "__main__":
    unittest.main()
