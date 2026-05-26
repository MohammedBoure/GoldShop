import datetime
import math
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from test.support import FakeConnection, FakeDB, ScriptedCursor
from database.system_logger import active_user_id
from ui.widgets.services import artisans_tab as artisans_module
from ui.widgets.services.artisans_tab import ArtisanPaymentDialog, ArtisansTab


def manager_fixture(db=None):
    return SimpleNamespace(
        db=db or FakeDB(FakeConnection(ScriptedCursor())),
        suppliers=MagicMock(),
        supplier_operations=MagicMock(),
        treasury=MagicMock(),
        currencies=MagicMock(),
    )


class QtArtisanTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch.object(artisans_module.qta, "icon", return_value=QIcon())
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)

    def keep_widget(self, widget):
        self.addCleanup(widget.close)
        return widget

    def create_view(self, manager=None):
        manager = manager or manager_fixture()
        with patch.object(artisans_module, "defer_initial_load"):
            view = self.keep_widget(ArtisansTab(manager))
        return manager, view

    def select_artisan(self, view, manager, data=None):
        data = data or {
            "id": 3,
            "name": "Ali",
            "phone": "0550000000",
            "specialization": "Polissage",
            "supplier_type": "ARTISAN",
        }
        manager.suppliers.get_all_suppliers.return_value = [data]
        manager.suppliers.get_supplier_current_balances.return_value = [
            {"type": "CURRENCY", "name": "DZD", "balance": 100},
            {"type": "METAL", "name": "OR", "balance": 2},
            {"type": "METAL", "name": "ARG", "balance": 1},
        ]
        manager.suppliers.get_supplier_history.return_value = []
        view.load_artisans_list()
        view.table_artisans.setCurrentCell(0, 0)
        view.on_artisan_click()
        return data


class ArtisanPaymentDialogTests(QtArtisanTestCase):
    def make_dialog(self, locations=None):
        return self.keep_widget(
            ArtisanPaymentDialog(
                "Ali",
                "Or: 2.00g",
                locations if locations is not None else [{"id": 2, "name": "Caisse", "type": "REGISTER"}],
                [{"id": 1, "code": "DZD"}, {"id": 4, "code": "OR"}, {"id": 5, "code": "ARG"}],
            )
        )

    def test_dialog_returns_currency_source_note_and_metal_precision(self):
        dialog = self.make_dialog()
        dialog.combo_currency.setCurrentIndex(dialog.combo_currency.findData(5))
        dialog.spin_amount.setValue(1.275)
        dialog.inp_note.setText("silver payment")

        data = dialog.get_data()

        self.assertEqual(data["currency_code"], "ARG")
        self.assertEqual(data["currency_id"], 5)
        self.assertEqual(data["source_id"], 2)
        self.assertAlmostEqual(data["amount"], 1.275)
        self.assertEqual(dialog.spin_amount.suffix(), " g")
        self.assertEqual(dialog.spin_amount.decimals(), 3)

    def test_dialog_rejects_nonpositive_value_and_missing_cash_source(self):
        for value in (0, -1):
            with self.subTest(value=value):
                dialog = self.make_dialog()
                dialog.spin_amount.setValue(value)
                with patch.object(QMessageBox, "warning") as warning:
                    dialog.accept()
                warning.assert_called_once()
                self.assertEqual(dialog.result(), QDialog.Rejected)

        dialog = self.make_dialog(locations=[])
        dialog.spin_amount.setValue(25)
        with patch.object(QMessageBox, "warning") as warning:
            dialog.accept()
        warning.assert_called_once()
        self.assertEqual(dialog.result(), QDialog.Rejected)

    def test_dialog_accepts_valid_cash_value(self):
        dialog = self.make_dialog()
        dialog.spin_amount.setValue(125)

        with patch.object(QMessageBox, "warning") as warning:
            dialog.accept()

        warning.assert_not_called()
        self.assertEqual(dialog.result(), QDialog.Accepted)


class ArtisansTableAndCrudTests(QtArtisanTestCase):
    def test_list_paginates_searches_and_selects_only_artisan_rows(self):
        manager, view = self.create_view()
        view.page_size = 10
        records = [
            {
                "id": index,
                "name": f"Atelier {index:02d}",
                "phone": f"0550{index:04d}",
                "specialization": "Bague",
                "supplier_type": "ARTISAN",
            }
            for index in range(55)
        ]
        records.append({"id": 90, "name": "Grossiste", "supplier_type": "SUPPLIER"})
        manager.suppliers.get_all_suppliers.return_value = records
        manager.suppliers.get_supplier_current_balances.return_value = []
        manager.suppliers.get_supplier_history.return_value = []

        view.load_artisans_list()

        self.assertEqual(view.table_artisans.rowCount(), 10)
        self.assertEqual(view.total_pages, 6)
        self.assertEqual(manager.suppliers.get_supplier_current_balances.call_count, 10)
        view.next_page()
        self.assertEqual(view.current_page, 2)
        self.assertEqual(manager.suppliers.get_supplier_current_balances.call_count, 20)

        view.search_input.setText("Atelier 54")
        self.assertEqual(view.table_artisans.rowCount(), 1)
        self.assertEqual(view.table_artisans.item(0, 0).text(), "Atelier 54")
        view.table_artisans.setCurrentCell(0, 0)
        view.on_artisan_click()
        self.assertEqual(view.selected_artisan_id, 54)
        self.assertTrue(view.btn_pay.isEnabled())
        manager.suppliers.get_supplier_history.assert_called_once()

    def test_history_filters_dates_and_displays_silver_and_cash_payments(self):
        manager, view = self.create_view()
        view.date_from.setDate(QDate(2026, 5, 1))
        view.date_to.setDate(QDate(2026, 5, 25))
        manager.suppliers.get_supplier_history.return_value = [
            {
                "transaction_date": datetime.datetime(2026, 5, 2, 9, 30),
                "type": "PAYMENT_METAL",
                "weight_delta": -1.5,
                "money_delta": 0,
                "asset_name": "ARG",
                "resolved_metal_type_id": 6,
                "description": "silver",
            },
            {
                "transaction_date": "2026-05-03",
                "type": "PAYMENT_CASH",
                "weight_delta": 0,
                "money_delta": -75,
                "asset_name": "DZD",
                "description": "cash",
            },
        ]

        view.load_artisan_history(7)

        manager.suppliers.get_supplier_history.assert_called_once_with(
            7, datetime.date(2026, 5, 1), datetime.date(2026, 5, 25)
        )
        self.assertIn("-1.50 g", view.table_history.item(0, 2).text())
        self.assertIn("Argent", view.table_history.item(0, 2).text())
        self.assertEqual(view.table_history.item(1, 3).text(), "-75.00 DA")

    def test_creating_artisan_marks_type_and_specialization_then_refreshes(self):
        cursor = ScriptedCursor()
        manager, view = self.create_view(manager_fixture(FakeDB(FakeConnection(cursor))))
        manager.suppliers.add_supplier.return_value = 12
        view.load_artisans_list = MagicMock()
        view.inp_name.setText("Atelier Test")
        view.inp_phone.setText("0550 11 22 33")
        view.inp_spec.setText("Gravure")

        with patch.object(QMessageBox, "information") as information:
            view.save_artisan()

        manager.suppliers.add_supplier.assert_called_once_with("Atelier Test", "0550 11 22 33", "", 1, 0, 0, 0)
        self.assertEqual(cursor.executed[0][1], ("Gravure", 12))
        view.load_artisans_list.assert_called_once_with()
        information.assert_called_once()

    def test_blank_name_and_invalid_phone_are_rejected_before_database_write(self):
        manager, view = self.create_view()

        with patch.object(QMessageBox, "warning") as warning:
            view.inp_name.setText(" ")
            view.save_artisan()
            view.inp_name.setText("Ali")
            view.inp_phone.setText("phone invalid")
            view.save_artisan()

        self.assertEqual(warning.call_count, 2)
        manager.suppliers.add_supplier.assert_not_called()
        manager.suppliers.update_supplier.assert_not_called()
        self.assertEqual(manager.db.connection_calls, 0)

    def test_editing_selected_artisan_preserves_opening_balances(self):
        cursor = ScriptedCursor()
        manager, view = self.create_view(manager_fixture(FakeDB(FakeConnection(cursor))))
        data = {
            "id": 8,
            "name": "Ali",
            "phone": "0550",
            "specialization": "Fonte",
            "supplier_type": "ARTISAN",
            "base_metal_type_id": 2,
            "initial_balance_gold": 1.5,
            "initial_balance_money": 100,
            "initial_balance_silver": 0.75,
        }
        self.select_artisan(view, manager, data)
        view.start_edit_artisan()
        view.inp_name.setText("Ali Corrige")
        view.inp_phone.setText("0551")
        view.inp_spec.setText("Sertissage")
        manager.suppliers.update_supplier.return_value = True
        view.load_artisans_list = MagicMock()

        with patch.object(QMessageBox, "information"):
            view.save_artisan()

        manager.suppliers.update_supplier.assert_called_once_with(
            8, "Ali Corrige", "0551", "", 2, 1.5, 100.0, 0.75
        )
        self.assertEqual(cursor.executed[0][1], ("Sertissage", 8))
        view.load_artisans_list.assert_called_once_with()

    def test_delete_requires_confirmation_and_reports_linked_transactions(self):
        manager, view = self.create_view()
        self.select_artisan(view, manager)
        view.load_artisans_list = MagicMock()

        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            view.delete_artisan()
        manager.suppliers.delete_supplier.assert_not_called()

        manager.suppliers.delete_supplier.return_value = False
        with (
            patch.object(QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(QMessageBox, "warning") as warning,
        ):
            view.delete_artisan()
        warning.assert_called_once()
        view.load_artisans_list.assert_not_called()

        manager.suppliers.delete_supplier.return_value = True
        with (
            patch.object(QMessageBox, "question", return_value=QMessageBox.Yes),
            patch.object(QMessageBox, "information") as information,
        ):
            view.delete_artisan()
        view.load_artisans_list.assert_called_once_with()
        information.assert_called_once()
        self.assertIsNone(view.selected_artisan_id)


class ArtisanPaymentActionTests(QtArtisanTestCase):
    def setUp(self):
        super().setUp()
        token = active_user_id.set(11)
        self.addCleanup(active_user_id.reset, token)
        self.manager, self.view = self.create_view()
        self.select_artisan(self.view, self.manager)
        self.manager.treasury.get_all_locations.return_value = [{"id": 2, "name": "Caisse", "type": "REGISTER"}]
        self.manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]
        self.view.load_artisans_list = MagicMock()
        self.view.load_artisan_history = MagicMock()

    def run_dialog_payment(self, data):
        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = data
        return patch.object(artisans_module, "ArtisanPaymentDialog", return_value=dialog)

    def test_cash_payment_sends_negative_treasury_settlement_inputs_and_refreshes(self):
        self.manager.supplier_operations.process_atomic_settlement.return_value = (True, "ok")
        data = {
            "amount": 125,
            "source_id": 2,
            "currency_id": 1,
            "currency_code": "DZD",
            "note": "reglement caisse",
        }

        token = active_user_id.set(19)
        try:
            with self.run_dialog_payment(data), patch.object(QMessageBox, "information"):
                self.view.action_pay_artisan()
        finally:
            active_user_id.reset(token)

        call = self.manager.supplier_operations.process_atomic_settlement.call_args
        settlement = call.args[1]
        self.assertEqual(call.args[0], 3)
        self.assertEqual(call.args[2], 19)
        self.assertTrue(call.kwargs["artisan_compatibility"])
        self.assertEqual(settlement["items"][0], {
            "mode": "MONEY",
            "source_id": 1,
            "source_name": "DZD",
            "value": 125.0,
            "paid_value": 125.0,
            "note": "reglement caisse",
        })
        self.assertEqual(settlement["coffre_id"], 2)
        self.assertTrue(settlement["apply_to_coffre"])
        self.assertFalse(settlement["is_purchase"])
        self.view.load_artisans_list.assert_called_once_with()
        self.view.load_artisan_history.assert_called_once_with(3)

    def test_gold_and_silver_payments_are_sent_as_metal_weights(self):
        self.manager.supplier_operations.process_atomic_settlement.return_value = (True, "ok")
        for currency_id, code in ((4, "OR"), (5, "ARG")):
            with self.subTest(code=code):
                self.manager.supplier_operations.process_atomic_settlement.reset_mock()
                data = {
                    "amount": 2.75,
                    "source_id": 2,
                    "currency_id": currency_id,
                    "currency_code": code,
                    "note": code,
                }
                with self.run_dialog_payment(data), patch.object(QMessageBox, "information"):
                    self.view.action_pay_artisan()
                item = self.manager.supplier_operations.process_atomic_settlement.call_args.args[1]["items"][0]
                self.assertEqual(item["mode"], "METAL")
                self.assertEqual(item["source_name"], code)
                self.assertEqual(item["value"], 2.75)

    def test_mocked_invalid_payment_does_not_reach_manager(self):
        for value in (0, -2, math.nan):
            with self.subTest(value=value):
                self.manager.supplier_operations.process_atomic_settlement.reset_mock()
                data = {
                    "amount": value,
                    "source_id": 2,
                    "currency_id": 1,
                    "currency_code": "DZD",
                    "note": "",
                }
                with self.run_dialog_payment(data), patch.object(QMessageBox, "warning"):
                    self.view.action_pay_artisan()
                self.manager.supplier_operations.process_atomic_settlement.assert_not_called()

    def test_failed_settlement_warns_without_success_or_refresh(self):
        self.manager.supplier_operations.process_atomic_settlement.return_value = (False, "cash failed")
        data = {
            "amount": 50,
            "source_id": 2,
            "currency_id": 1,
            "currency_code": "DZD",
            "note": "",
        }

        with (
            self.run_dialog_payment(data),
            patch.object(QMessageBox, "warning") as warning,
            patch.object(QMessageBox, "information") as information,
        ):
            self.view.action_pay_artisan()

        warning.assert_called_once()
        information.assert_not_called()
        self.view.load_artisans_list.assert_not_called()
        self.view.load_artisan_history.assert_not_called()


if __name__ == "__main__":
    unittest.main()
