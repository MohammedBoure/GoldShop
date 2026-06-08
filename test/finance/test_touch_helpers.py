import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from ui.touch_design import TOUCH_BUTTON_HEIGHT
from ui.widgets.finance import finance_touch_helpers as helpers


class FinanceTouchHelpersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.parent = QWidget()
        self.addCleanup(self.parent.close)

    def test_open_finance_numpad_uses_parent_window_and_decimal_setting(self):
        target = QDoubleSpinBox(self.parent)

        with patch.object(helpers, "VirtualNumpad") as numpad_type:
            helpers.open_finance_numpad(self.parent, target, "Montant", allow_decimal=False)

        numpad_type.assert_called_once_with(
            title="Montant",
            mode="direct",
            target_widget=target,
            allow_decimal=False,
            parent=self.parent.window(),
        )
        numpad_type.return_value.exec.assert_called_once_with()

    def test_numpad_button_and_wrapper_wire_touch_button_to_target(self):
        target = QDoubleSpinBox(self.parent)

        with patch.object(helpers, "open_finance_numpad") as open_numpad:
            button = helpers.make_finance_numpad_button(
                self.parent,
                target,
                "Poids",
                allow_decimal=False,
            )
            button.click()

        self.assertEqual(button.objectName(), "btn_finance_touch_numpad")
        self.assertIn("num", button.toolTip().lower())
        self.assertGreaterEqual(button.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        open_numpad.assert_called_once_with(
            self.parent,
            target,
            "Poids",
            allow_decimal=False,
        )

        wrapped = helpers.wrap_finance_numpad(self.parent, target, "Poids")
        self.addCleanup(wrapped.close)
        self.assertIs(wrapped.layout().itemAt(0).widget(), target)
        self.assertEqual(wrapped.layout().itemAt(1).widget().objectName(), "btn_finance_touch_numpad")

    def test_build_expense_summary_handles_cash_and_missing_fields(self):
        dialog = SimpleNamespace(
            spin_amount=SimpleNamespace(value=lambda: 12500),
            combo_location=SimpleNamespace(currentText=lambda: "Caisse 01"),
            combo_currency=SimpleNamespace(currentText=lambda: "DZD"),
            combo_category=SimpleNamespace(currentText=lambda: "Transport"),
            inp_beneficiary=SimpleNamespace(text=lambda: "Livreur"),
            txt_desc=SimpleNamespace(toPlainText=lambda: "Course"),
            chk_deduct_cash=SimpleNamespace(isChecked=lambda: True),
            is_metal=False,
        )

        summary = helpers.build_expense_summary(dialog)

        self.assertIn("Source : Caisse 01", summary)
        self.assertIn("Montant / poids : 12,500.00 DA", summary)
        self.assertIn("Deduction immediate : Oui", summary)

        minimal = SimpleNamespace(
            spin_amount=SimpleNamespace(value=lambda: 0),
            chk_deduct_cash=SimpleNamespace(isChecked=lambda: False),
        )
        minimal_summary = helpers.build_expense_summary(minimal)
        self.assertIn("Source : -", minimal_summary)
        self.assertIn("Beneficiaire : -", minimal_summary)
        self.assertIn("Deduction immediate : Non", minimal_summary)

    def test_build_expense_summary_uses_grams_for_metal(self):
        dialog = SimpleNamespace(
            spin_amount=SimpleNamespace(value=lambda: 4.25),
            combo_location=SimpleNamespace(currentText=lambda: "Atelier"),
            combo_currency=SimpleNamespace(currentText=lambda: "OR"),
            combo_category=SimpleNamespace(currentText=lambda: "Fonte"),
            inp_beneficiary=SimpleNamespace(text=lambda: ""),
            txt_desc=SimpleNamespace(toPlainText=lambda: ""),
            chk_deduct_cash=SimpleNamespace(isChecked=lambda: False),
            is_metal=True,
        )

        summary = helpers.build_expense_summary(dialog)

        self.assertIn("Montant / poids : 4.250 g", summary)
        self.assertIn("Beneficiaire : -", summary)
        self.assertIn("Raison : -", summary)

    def test_build_transfer_summary_marks_piece_direct_and_empty_movements(self):
        dialog = SimpleNamespace(
            combo_from=SimpleNamespace(currentText=lambda: "Caisse"),
            combo_to=SimpleNamespace(currentText=lambda: "Coffre"),
            inp_note=SimpleNamespace(text=lambda: "secure"),
            transfers_queue=[
                {"amount": 2.5, "currency_code": "OR - Gold", "metal_ids": [8, 9]},
                {"amount": 1.25, "currency_code": "OC - Casse", "metal_ids": []},
                {"amount": 1000, "currency_code": "DZD", "metal_ids": []},
            ],
        )

        summary = helpers.build_transfer_summary(dialog)

        self.assertIn("- 2.500 OR - Gold (pieces: 2)", summary)
        self.assertIn("- 1.250 OC - Casse (direct)", summary)
        self.assertIn("- 1,000.000 DZD", summary)
        self.assertIn("Raison : secure", summary)

        dialog.transfers_queue = []
        dialog.inp_note = SimpleNamespace(text=lambda: "")
        empty_summary = helpers.build_transfer_summary(dialog)
        self.assertIn("- Aucun montant", empty_summary)
        self.assertIn("Raison : -", empty_summary)

    def test_build_cashbox_transaction_summary_handles_in_out_and_selected_metal_weight(self):
        out_dialog = SimpleNamespace(
            t_type="OUT",
            is_metal=True,
            selected_metal_weight=5.75,
            selected_client_id=33,
            combo_loc=SimpleNamespace(currentText=lambda: "Coffre"),
            combo_currency=SimpleNamespace(currentText=lambda: "OR"),
            txt_desc=SimpleNamespace(toPlainText=lambda: "Piece sortie"),
            spin_amount=SimpleNamespace(value=lambda: 9.0),
            chk_assayed=SimpleNamespace(isChecked=lambda: True),
        )

        out_summary = helpers.build_cashbox_transaction_summary(out_dialog)

        self.assertIn("Operation : Sortie caisse/coffre", out_summary)
        self.assertIn("Destination : Sortie externe", out_summary)
        self.assertIn("Montant / poids : 5.750 g", out_summary)
        self.assertIn("Client lie : 33", out_summary)

        in_dialog = SimpleNamespace(
            t_type="IN",
            is_metal=False,
            combo_loc=SimpleNamespace(currentText=lambda: ""),
            combo_currency=SimpleNamespace(currentText=lambda: "DZD"),
            txt_desc=SimpleNamespace(toPlainText=lambda: ""),
            spin_amount=SimpleNamespace(value=lambda: 2500),
            chk_assayed=SimpleNamespace(isChecked=lambda: False),
        )
        in_summary = helpers.build_cashbox_transaction_summary(in_dialog)
        self.assertIn("Operation : Entree caisse/coffre", in_summary)
        self.assertIn("Source : -", in_summary)
        self.assertIn("Montant / poids : 2,500.00 DA", in_summary)
        self.assertIn("Client lie : -", in_summary)

    def test_build_close_session_summary_lists_rows_and_note(self):
        table = QTableWidget(2, 3)
        self.addCleanup(table.close)
        table.setItem(0, 0, QTableWidgetItem("DZD"))
        table.setItem(1, 0, QTableWidgetItem("OR"))
        first_spin = QDoubleSpinBox()
        first_spin.setRange(-1_000_000, 1_000_000)
        first_spin.setValue(120)
        first_spin.setProperty("expected", 100)
        second_spin = QDoubleSpinBox()
        second_spin.setRange(-1_000_000, 1_000_000)
        second_spin.setValue(4.5)
        second_spin.setProperty("expected", 5)
        table.setCellWidget(0, 2, first_spin)
        table.setCellWidget(1, 2, second_spin)
        dialog = SimpleNamespace(
            table=table,
            txt_notes=SimpleNamespace(text=lambda: "Fin de journee"),
        )

        summary = helpers.build_close_session_summary(dialog)

        self.assertIn("- DZD: theorique 100.00 / compte 120.00 / ecart +20.00", summary)
        self.assertIn("- OR: theorique 5.00 / compte 4.50 / ecart -0.50", summary)
        self.assertIn("Note : Fin de journee", summary)

        dialog.txt_notes = SimpleNamespace(text=lambda: "")
        self.assertIn("Note : -", helpers.build_close_session_summary(dialog))

    def test_confirm_finance_summary_returns_true_only_for_yes(self):
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes) as question:
            self.assertTrue(helpers.confirm_finance_summary(self.parent, "Titre", "Resume"))

        question.assert_called_once_with(
            self.parent,
            "Titre",
            "Resume",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.assertFalse(helpers.confirm_finance_summary(self.parent, "Titre", "Resume"))


if __name__ == "__main__":
    unittest.main()
