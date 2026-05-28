import datetime
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget
from database.system_logger import active_user_id
from ui.touch_design import TOUCH_BUTTON_HEIGHT

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: None
    sys.modules["qtawesome"] = qtawesome

from ui.widgets.services.repairs_dialog import DeliverToClientDialog, EditRepairDialog, ReceiveFromArtisanDialog
from ui.widgets.services.repairs_view import RepairsView
from ui.widgets.services.repair_touch_helpers import (
    build_delivery_summary,
    build_status_transition_summary,
    repair_status_label,
)


def ensure_qapp():
    return QApplication.instance() or QApplication([])


def value_widget(value):
    widget = MagicMock()
    widget.value.return_value = value
    return widget


def checked_widget(value):
    widget = MagicMock()
    widget.isChecked.return_value = value
    return widget


class ReceiveHarness:
    toggle_metal_mode = ReceiveFromArtisanDialog.toggle_metal_mode
    toggle_payment_source = ReceiveFromArtisanDialog.toggle_payment_source
    recalculate_all = ReceiveFromArtisanDialog.recalculate_all
    update_impact_label = ReceiveFromArtisanDialog.update_impact_label
    get_data = ReceiveFromArtisanDialog.get_data

    def __init__(self):
        self.weight_in = 10.0
        self.spin_weight_out = value_widget(9.0)
        self.spin_metal_price = value_widget(12000.0)
        self.spin_labor_cost = value_widget(200.0)
        self.radio_convert_cash = checked_widget(True)
        self.combo_metal_type = MagicMock()
        self.combo_metal_type.currentData.return_value = "OR"
        self.chk_pay_now = checked_widget(False)
        self.combo_source = MagicMock()
        self.combo_source.currentData.return_value = 2
        self.combo_currency = MagicMock()
        self.combo_currency.currentData.return_value = 1
        self.container_price = MagicMock()
        self.lbl_diff = MagicMock()
        self.lbl_metal_value = MagicMock()
        self.lbl_total_due = MagicMock()
        self.lbl_coffre_impact = MagicMock()


class RepairDialogCalculationTests(unittest.TestCase):
    def test_cash_conversion_calculates_credit_and_returned_payload(self):
        dialog = ReceiveHarness()
        dialog.recalculate_all()
        payload = dialog.get_data()
        dialog.lbl_diff.setText.assert_called_once_with("-1.00 g")
        dialog.lbl_metal_value.setText.assert_called_once_with("-12,000.00 DA")
        dialog.lbl_total_due.setText.assert_called_once_with("-11,800.00 DA")
        self.assertEqual(payload["metal_diff"], -1.0)
        self.assertEqual(payload["metal_cash_value"], -12000.0)
        self.assertEqual(payload["total_money_due"], -11800.0)
        self.assertFalse(payload["pay_now"])

    def test_metal_mode_keeps_difference_as_metal_and_sets_default_silver_price(self):
        dialog = ReceiveHarness()
        dialog.radio_convert_cash.isChecked.return_value = True
        dialog.combo_metal_type.currentData.return_value = "ARG"
        dialog.spin_metal_price.value.return_value = 250
        dialog.toggle_metal_mode()
        dialog.container_price.setVisible.assert_called_once_with(True)
        dialog.spin_metal_price.setValue.assert_called_once_with(250)

        dialog.radio_convert_cash.isChecked.return_value = False
        dialog.spin_weight_out.value.return_value = 11
        dialog.recalculate_all()
        payload = dialog.get_data()
        self.assertEqual(payload["metal_diff"], 1)
        self.assertFalse(payload["is_cash_convert"])
        self.assertEqual(payload["metal_cash_value"], 0)
        self.assertIn("Argent", dialog.lbl_metal_value.setText.call_args.args[0])

    def test_delivery_dialog_switches_precision_and_disables_payment_fields(self):
        dialog = SimpleNamespace(
            combo_currency=MagicMock(),
            spin_amount=MagicMock(),
            chk_pay=checked_widget(False),
            combo_source=MagicMock(),
        )
        dialog.combo_currency.currentText.return_value = "OR"
        DeliverToClientDialog.update_suffix(dialog)
        dialog.spin_amount.setSuffix.assert_called_once_with(" g")
        dialog.spin_amount.setDecimals.assert_called_once_with(3)

        DeliverToClientDialog.toggle_payment(dialog)
        dialog.spin_amount.setEnabled.assert_called_once_with(False)
        dialog.combo_currency.setEnabled.assert_called_once_with(False)
        dialog.combo_source.setEnabled.assert_called_once_with(False)

    def test_repair_helpers_format_touch_status_and_summaries(self):
        repair = {
            "id": 17,
            "client_name": "Aya",
            "item_description": "Bague",
            "status": "Received",
            "artisan_name": "Ali",
            "client_price": 500,
        }
        self.assertEqual(repair_status_label("Ready"), "Prêt")
        transition = build_status_transition_summary(
            repair,
            target_status="SentToArtisan",
            action_label="Envoyer la piece",
            artisan_name="Ali",
        )
        self.assertIn("Nouveau statut : Envoyé", transition)
        delivery = build_delivery_summary(
            repair,
            {"pay_now": True, "amount": 300},
            currency_code="DZD",
            location_name="Caisse",
        )
        self.assertIn("Montant attendu : 500.00 DA", delivery)
        self.assertIn("Reste indicatif : 200.00 DA", delivery)

    def test_edit_repair_dialog_has_keyboard_and_numeric_numpads(self):
        ensure_qapp()
        dialog = EditRepairDialog(
            {
                "id": 4,
                "client_name": "Aya",
                "client_phone": "0550",
                "item_description": "Bague",
                "task_type": "Nettoyage",
                "task_description": "Polir",
                "weight_in": 2.5,
                "weight_out": 2.4,
                "labor_cost": 120,
                "client_price": 300,
            }
        )
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.btn_kb.text(), "Clavier")
        numpad_buttons = dialog.findChildren(QPushButton, "btn_repair_touch_numpad")
        self.assertGreaterEqual(len(numpad_buttons), 4)
        self.assertTrue(all(button.minimumHeight() >= TOUCH_BUTTON_HEIGHT for button in numpad_buttons))


class TableStore:
    def __init__(self, current_row=-1):
        self.cells = {}
        self.hidden = {}
        self._current_row = current_row
        self.rows = 0

    def currentRow(self):
        return self._current_row

    def setRowCount(self, count):
        self.rows = count
        if count == 0:
            self.cells = {}

    def insertRow(self, row):
        self.rows = max(self.rows, row + 1)

    def setItem(self, row, column, item):
        self.cells[(row, column)] = item

    def item(self, row, column):
        return self.cells[(row, column)]

    def rowCount(self):
        return self.rows

    def setRowHidden(self, row, hidden):
        self.hidden[row] = hidden


class RepairsViewLogicTests(unittest.TestCase):
    def test_pagination_changes_page_only_inside_valid_bounds(self):
        view = SimpleNamespace(current_page=1, total_pages=2, load_data=MagicMock())
        RepairsView.prev_page(view)
        view.load_data.assert_not_called()
        RepairsView.next_page(view)
        self.assertEqual(view.current_page, 2)
        view.load_data.assert_called_once_with()
        RepairsView.next_page(view)
        self.assertEqual(view.current_page, 2)

    def test_load_data_uses_active_filter_pagination_and_stores_repair_rows(self):
        repair = {
            "id": 7,
            "client_name": "Aya",
            "client_phone": "0550",
            "item_description": "Ring",
            "task_type": "Nettoyage",
            "received_date": datetime.datetime(2026, 5, 25, 10, 0),
            "weight_in": 2.5,
            "status": "Ready",
            "current_location": "IN_STORE",
            "artisan_name": "Ali",
        }
        manager = SimpleNamespace(repairs=MagicMock())
        manager.repairs.get_repairs_count.return_value = 51
        manager.repairs.get_all_repairs.return_value = [repair]
        view = SimpleNamespace(
            table=TableStore(),
            chk_history=checked_widget(False),
            date_from=MagicMock(),
            date_to=MagicMock(),
            manager=manager,
            page_size=50,
            current_page=2,
            total_pages=1,
            lbl_page_info=MagicMock(),
            btn_prev_page=MagicMock(),
            btn_next_page=MagicMock(),
            update_buttons_state=MagicMock(),
            filter_table=MagicMock(),
        )
        view.date_from.date.return_value.toPython.return_value = datetime.date(2026, 5, 1)
        view.date_to.date.return_value.toPython.return_value = datetime.date(2026, 5, 25)

        RepairsView.load_data(view)

        manager.repairs.get_all_repairs.assert_called_once_with(
            status_filter="Active",
            start_date=datetime.date(2026, 5, 1),
            end_date=datetime.date(2026, 5, 25),
            limit=50,
            offset=50,
        )
        self.assertEqual(view.table.item(0, 0).data(Qt.UserRole), repair)
        self.assertEqual(view.table.item(0, 2).text(), "0550")
        self.assertEqual(view.table.item(0, 7).text(), "Prêt")
        self.assertEqual(view.table.item(0, 7).data(Qt.UserRole), "Ready")
        view.btn_prev_page.setEnabled.assert_called_once_with(True)

    def test_add_repair_validates_required_fields_and_refreshes_after_success(self):
        manager = SimpleNamespace(repairs=MagicMock())
        view = SimpleNamespace(
            manager=manager,
            inp_client_name=MagicMock(),
            inp_client_phone=MagicMock(),
            inp_item_desc=MagicMock(),
            combo_task_type=MagicMock(),
            inp_task_desc=MagicMock(),
            spin_weight_in=value_widget(2.2),
            spin_client_price=value_widget(300),
            date_delivery=MagicMock(),
            clear_form=MagicMock(),
            refresh_data=MagicMock(),
        )
        view.inp_client_name.text.return_value = ""
        view.inp_item_desc.text.return_value = "Ring"
        with patch("ui.widgets.services.repairs_view.QMessageBox.warning") as warning:
            RepairsView.add_repair(view)
        warning.assert_called_once()
        manager.repairs.add_repair.assert_not_called()

        view.inp_client_name.text.return_value = "Aya"
        view.inp_client_phone.text.return_value = "123"
        view.inp_task_desc.text.return_value = "clean"
        view.combo_task_type.currentText.return_value = "Nettoyage"
        delivery = datetime.date(2026, 5, 30)
        view.date_delivery.date.return_value.toPython.return_value = delivery
        manager.repairs.add_repair.return_value = 12
        with patch("ui.widgets.services.repairs_view.QMessageBox.information"):
            RepairsView.add_repair(view)
        manager.repairs.add_repair.assert_called_once_with(
            client_name="Aya",
            item_description="Ring",
            client_phone="123",
            task_type="Nettoyage",
            task_description="clean",
            weight_in=2.2,
            client_price=300,
            expected_delivery=delivery,
        )
        view.refresh_data.assert_called_once_with()

    def test_buttons_and_page_filter_follow_selected_status_and_search(self):
        view = SimpleNamespace(
            table=TableStore(current_row=0),
            btn_edit=MagicMock(),
            btn_details=MagicMock(),
            btn_print=MagicMock(),
            btn_send=MagicMock(),
            btn_receive=MagicMock(),
            btn_deliver=MagicMock(),
            search_input=MagicMock(),
        )
        from PySide6.QtWidgets import QTableWidgetItem
        view.table.rows = 2
        item_id = QTableWidgetItem("21")
        item_id.setData(Qt.UserRole, {"client_phone": "0550", "artisan_name": "Ali"})
        view.table.setItem(0, 0, item_id)
        view.table.setItem(0, 1, QTableWidgetItem("Aya"))
        status_sent = QTableWidgetItem("Envoyé")
        status_sent.setData(Qt.UserRole, "SentToArtisan")
        view.table.setItem(0, 7, status_sent)
        view.table.setItem(1, 0, QTableWidgetItem("22"))
        view.table.setItem(1, 1, QTableWidgetItem("Lina"))
        status_ready = QTableWidgetItem("Prêt")
        status_ready.setData(Qt.UserRole, "Ready")
        view.table.setItem(1, 7, status_ready)

        RepairsView.update_buttons_state(view)
        view.btn_receive.setEnabled.assert_called_with(True)
        view.btn_deliver.setEnabled.assert_called_with(False)

        view.search_input.text.return_value = "aya"
        RepairsView.filter_table(view)
        self.assertEqual(view.table.hidden, {0: False, 1: True})

        view.search_input.text.return_value = "0550"
        RepairsView.filter_table(view)
        self.assertEqual(view.table.hidden, {0: False, 1: True})

        view.search_input.text.return_value = "ali"
        RepairsView.filter_table(view)
        self.assertEqual(view.table.hidden, {0: False, 1: True})

    def test_send_to_artisan_requires_transition_confirmation_on_touch_view(self):
        ensure_qapp()
        data = {"id": 8, "client_name": "Aya", "item_description": "Bague", "status": "Received"}
        cell = MagicMock()
        cell.data.return_value = data
        manager = SimpleNamespace(repairs=MagicMock(), suppliers=MagicMock())
        manager.suppliers.get_all_suppliers.return_value = [
            {"id": 3, "name": "Ali", "supplier_type": "ARTISAN"}
        ]
        view = QWidget()
        view.manager = manager
        view.table = MagicMock()
        view.table.currentRow.return_value = 0
        view.table.item.return_value = cell
        view.load_data = MagicMock()

        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_selected_artisan.return_value = 3
        dialog.get_selected_artisan_name.return_value = "Ali"
        with (
            patch("ui.widgets.services.repairs_view.SelectArtisanDialog", return_value=dialog),
            patch("ui.widgets.services.repairs_view.confirm_repair_summary", return_value=False) as confirm,
        ):
            RepairsView.action_send_to_artisan(view)

        confirm.assert_called_once()
        manager.repairs.send_to_artisan.assert_not_called()

    def test_delivery_on_touch_view_confirms_payment_summary(self):
        ensure_qapp()
        data = {"id": 8, "client_name": "Aya", "item_description": "Bague", "client_price": 250}
        cell = MagicMock()
        cell.data.return_value = data
        manager = SimpleNamespace(
            repairs=MagicMock(),
            treasury=MagicMock(),
            currencies=MagicMock(),
            cash_box=MagicMock(),
        )
        manager.repairs.deliver_to_client.return_value = True
        manager.treasury.get_all_locations.return_value = [{"id": 2, "name": "Caisse"}]
        manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]
        view = QWidget()
        view.manager = manager
        view.table = MagicMock()
        view.table.currentRow.return_value = 0
        view.table.item.return_value = cell
        view.load_data = MagicMock()

        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = {
            "pay_now": True,
            "amount": 250,
            "location_id": 2,
            "currency_id": 1,
            "currency_code": "DZD",
            "location_name": "Caisse",
        }
        with (
            patch("ui.widgets.services.repairs_view.DeliverToClientDialog", return_value=dialog),
            patch("ui.widgets.services.repairs_view.confirm_repair_summary", return_value=True) as confirm,
            patch("ui.widgets.services.repairs_view.QMessageBox.information"),
        ):
            RepairsView.action_deliver_to_client(view)

        confirm.assert_called_once()
        manager.repairs.deliver_to_client.assert_called_once_with(8)

    def test_delivering_paid_repair_records_service_cash_entry(self):
        data = {"id": 8, "client_name": "Aya", "client_price": 250}
        cell = MagicMock()
        cell.data.return_value = data
        manager = SimpleNamespace(
            repairs=MagicMock(),
            treasury=MagicMock(),
            currencies=MagicMock(),
            cash_box=MagicMock(),
        )
        manager.repairs.deliver_to_client.return_value = True
        manager.treasury.get_all_locations.return_value = [{"id": 2}]
        manager.currencies.get_all_currencies.return_value = [{"id": 1, "code": "DZD"}]
        view = SimpleNamespace(manager=manager, table=MagicMock(), load_data=MagicMock())
        view.table.currentRow.return_value = 0
        view.table.item.return_value = cell

        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = {"pay_now": True, "amount": 250, "location_id": 2, "currency_id": 1}
        with patch("ui.widgets.services.repairs_view.DeliverToClientDialog", return_value=dialog):
            RepairsView.action_deliver_to_client(view)

        manager.repairs.deliver_to_client.assert_called_once_with(8)
        cash_args = manager.cash_box.add_transaction.call_args.kwargs
        self.assertEqual(cash_args["location_id"], 2)
        self.assertEqual(cash_args["currency_id"], 1)
        self.assertEqual(cash_args["amount"], 250)
        self.assertEqual(cash_args["transaction_type"], "SERVICE")
        self.assertTrue(cash_args["description"].startswith("Paiement "))
        self.assertTrue(cash_args["description"].endswith("#8: Aya"))
        view.load_data.assert_called_once_with()

    def test_print_ticket_path_requires_configured_thermal_printer(self):
        data = {"id": 8, "client_name": "Aya", "item_description": "Bague", "weight_in": 2.5}
        cell = MagicMock()
        cell.data.return_value = data
        view = SimpleNamespace(table=MagicMock())
        view.table.currentRow.return_value = 0
        view.table.item.return_value = cell

        with (
            patch("ui.widgets.services.repairs_view.os.path.exists", return_value=False),
            patch("ui.widgets.services.repairs_view.QMessageBox.warning") as warning,
        ):
            RepairsView.action_print_ticket(view)

        warning.assert_called_once()

    def test_receiving_artisan_creates_debt_and_immediate_payment_settlements(self):
        data = {"id": 9, "artisan_id": 3, "artisan_name": "Ali", "weight_in": 10}
        cell = MagicMock()
        cell.data.return_value = data
        manager = SimpleNamespace(
            repairs=MagicMock(),
            treasury=MagicMock(),
            currencies=MagicMock(),
            suppliers=MagicMock(),
        )
        manager.treasury.get_all_locations.return_value = [{"id": 2}]
        manager.currencies.get_all_currencies.return_value = [
            {"id": 4, "code": "OR"}, {"id": 5, "code": "ARG"}, {"id": 1, "code": "DZD"}
        ]
        manager.repairs.receive_from_artisan.return_value = True
        view = SimpleNamespace(manager=manager, table=MagicMock(), load_data=MagicMock())
        view.table.currentRow.return_value = 0
        view.table.item.return_value = cell

        dialog = MagicMock()
        dialog.exec.return_value = True
        dialog.get_data.return_value = {
            "metal_code": "OR",
            "labor_cost": 100,
            "metal_diff": 0.5,
            "is_cash_convert": False,
            "metal_cash_value": 0,
            "currency_id": 1,
            "pay_now": True,
            "total_money_due": 100,
            "source_id": 2,
            "weight_out": 10.5,
        }
        token = active_user_id.set(12)
        try:
            with (
                patch("ui.widgets.services.repairs_view.ReceiveFromArtisanDialog", return_value=dialog),
                patch("ui.widgets.services.repairs_view.QMessageBox.information"),
            ):
                RepairsView.action_receive_from_artisan(view)
        finally:
            active_user_id.reset(token)

        calls = manager.suppliers.process_multi_mode_settlement.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[1]["items"][1]["mode"], "METAL")
        self.assertTrue(calls[0].args[1]["is_purchase"])
        self.assertTrue(calls[1].args[1]["apply_to_coffre"])
        self.assertEqual(calls[0].kwargs["user_id"], 12)
        self.assertEqual(calls[1].kwargs["user_id"], 12)
        self.assertTrue(calls[0].kwargs["artisan_compatibility"])
        self.assertTrue(calls[1].kwargs["artisan_compatibility"])
        manager.repairs.receive_from_artisan.assert_called_once_with(9, 10.5, 100)


if __name__ == "__main__":
    unittest.main()
