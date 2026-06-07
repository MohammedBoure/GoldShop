import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCompleter,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

try:
    import qtawesome  # noqa: F401
except ModuleNotFoundError:
    qtawesome = types.ModuleType("qtawesome")
    qtawesome.icon = lambda *_args, **_kwargs: QIcon()
    sys.modules["qtawesome"] = qtawesome

from ui.touch_design import TOUCH_BUTTON_HEIGHT, TOUCH_TABLE_ROW_HEIGHT
from ui.widgets.sales.POS.pos_ui_builder import (
    PERM_VERSEMENT_ADD,
    POSUIBuilder,
    _pos_theme_colors,
)


POS_CALLBACKS = (
    "refresh_data",
    "open_quick_add_product",
    "perform_audit",
    "open_daily_sales",
    "request_close",
    "open_client_selection_dialog",
    "add_client_versement",
    "open_advanced_payment_dialog",
    "on_barcode_entered",
    "on_text_changed_auto_add",
    "on_completer_activated",
    "open_numpad_for_barcode",
    "open_weight_filter",
    "clear_cart_with_confirmation",
    "quick_checkout_dzd",
    "checkout",
    "open_numpad_for_discount_pct",
    "open_numpad_for_price_per_gram",
    "open_numpad_for_final_price",
    "load_inventory_cache",
)


class POSUIBuilderQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.icon_patch = patch(
            "ui.widgets.sales.POS.pos_ui_builder.qta.icon",
            return_value=QIcon(),
        )
        self.icon_patch.start()
        self.addCleanup(self.icon_patch.stop)
        self.widgets = []

    def tearDown(self):
        for widget in self.widgets:
            widget.close()
            widget.deleteLater()

    def _host(self, *, versement_permission=True):
        host = QWidget()
        self.widgets.append(host)
        host.session_info = {"location_name": "Main Counter"}
        for callback_name in POS_CALLBACKS:
            setattr(host, callback_name, MagicMock(name=callback_name))
        if versement_permission is not None:
            host._has_ui_permission = lambda key: (
                bool(versement_permission) if key == PERM_VERSEMENT_ADD else True
            )
        return host

    def _button_by_object_name(self, host, object_name):
        matches = [button for button in host.findChildren(QPushButton) if button.objectName() == object_name]
        self.assertEqual(len(matches), 1, object_name)
        return matches[0]

    def _button_by_tooltip_prefix(self, host, tooltip_prefix):
        matches = [
            button for button in host.findChildren(QPushButton)
            if button.toolTip().startswith(tooltip_prefix)
        ]
        self.assertEqual(len(matches), 1, tooltip_prefix)
        return matches[0]

    def test_theme_color_helper_returns_palette_backed_values(self):
        host = self._host()

        colors = _pos_theme_colors(host)

        self.assertEqual(
            set(colors),
            {"surface", "surface_alt", "text", "muted", "border", "pressed"},
        )
        self.assertTrue(all(value.startswith("#") for value in colors.values()))

    def test_outline_icon_button_is_touch_sized_accessible_and_connected(self):
        host = self._host()
        slot = MagicMock()

        button = POSUIBuilder._pos_icon_button(
            host,
            "fa5s.sync-alt",
            "Actualiser les donnees",
            "#3498db",
            slot,
            object_name="btn_refresh",
        )
        self.widgets.append(button)

        self.assertEqual(button.objectName(), "btn_refresh")
        self.assertEqual(button.text(), "")
        self.assertEqual(button.toolTip(), "Actualiser les donnees")
        self.assertEqual(button.accessibleName(), "Actualiser les donnees")
        self.assertEqual(button.size().width(), 54)
        self.assertEqual(button.size().height(), 54)
        self.assertGreaterEqual(button.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        self.assertIn("#3498db", button.styleSheet())
        button.click()
        slot.assert_called_once_with()

    def test_filled_icon_button_respects_permission_gate(self):
        allowed_host = self._host(versement_permission=True)
        denied_host = self._host(versement_permission=False)
        allowed_slot = MagicMock()
        denied_slot = MagicMock()

        allowed_button = POSUIBuilder._pos_filled_icon_button(
            allowed_host,
            "fa5s.wallet",
            "Versement libre",
            "#27ae60",
            allowed_slot,
            object_name="btn_allowed",
            permission_key=PERM_VERSEMENT_ADD,
        )
        denied_button = POSUIBuilder._pos_filled_icon_button(
            denied_host,
            "fa5s.wallet",
            "Versement libre",
            "#27ae60",
            denied_slot,
            object_name="btn_denied",
            permission_key=PERM_VERSEMENT_ADD,
        )
        self.widgets.extend([allowed_button, denied_button])

        self.assertTrue(allowed_button.isEnabled())
        self.assertEqual(allowed_button.property("permission_key"), PERM_VERSEMENT_ADD)
        self.assertEqual(allowed_button.property("permission_label"), "Versement libre")
        allowed_button.click()
        allowed_slot.assert_called_once_with()

        self.assertFalse(denied_button.isEnabled())
        self.assertIn("Acces refuse", denied_button.toolTip())
        denied_button.click()
        denied_slot.assert_not_called()

    def test_filled_icon_button_without_permission_key_defaults_to_allowed(self):
        host = self._host(versement_permission=None)
        slot = MagicMock()

        button = POSUIBuilder._pos_filled_icon_button(
            host,
            "fa5s.coins",
            "Paiement multi-devises",
            "#27ae60",
            slot,
        )
        self.widgets.append(button)

        self.assertTrue(button.isEnabled())
        self.assertIsNone(button.property("permission_key"))
        button.click()
        slot.assert_called_once_with()

    def test_init_ui_builds_header_client_search_table_and_payment_sections(self):
        host = self._host()

        with patch("ui.widgets.sales.POS.pos_ui_builder.QTimer.singleShot") as single_shot:
            POSUIBuilder.init_ui(host)

        self.assertIsInstance(host.layout(), QVBoxLayout)
        self.assertEqual(host.layout().contentsMargins().left(), 12)
        self.assertEqual(host.layout().spacing(), 12)
        single_shot.assert_called_once_with(0, host.load_inventory_cache)

        top_bar = host.findChild(QFrame, "pos_top_bar")
        self.assertIsNotNone(top_bar)
        session_chip = host.findChild(QFrame, "pos_session_chip")
        self.assertIsNotNone(session_chip)
        self.assertTrue(any("Main Counter" in label.text() for label in session_chip.findChildren(QLabel)))

        top_buttons = {
            button.objectName(): button
            for button in host.findChildren(QPushButton)
            if button.objectName().startswith("btn_pos_top_")
        }
        self.assertEqual(
            set(top_buttons),
            {
                "btn_pos_top_refresh",
                "btn_pos_top_quick_add",
                "btn_pos_top_audit",
                "btn_pos_top_daily_sales",
                "btn_pos_top_close",
            },
        )
        expected_top_calls = {
            "btn_pos_top_refresh": host.refresh_data,
            "btn_pos_top_quick_add": host.open_quick_add_product,
            "btn_pos_top_audit": host.perform_audit,
            "btn_pos_top_daily_sales": host.open_daily_sales,
            "btn_pos_top_close": host.request_close,
        }
        for object_name, callback in expected_top_calls.items():
            button = top_buttons[object_name]
            self.assertEqual(button.text(), "")
            self.assertEqual(button.size().width(), 54)
            self.assertEqual(button.size().height(), 54)
            self.assertEqual(button.accessibleName(), button.toolTip())
            button.click()
            callback.assert_called_once_with()

        self.assertEqual(host.btn_select_client.text(), "Client Passager")
        self.assertEqual(host.btn_select_client.width(), 300)
        self.assertTrue(host.lbl_client_balance.isHidden())
        host.btn_select_client.click()
        host.open_client_selection_dialog.assert_called_once_with()

        self.assertEqual(host.btn_add_versement.objectName(), "btn_pos_free_versement")
        self.assertEqual(host.btn_add_versement.property("permission_key"), PERM_VERSEMENT_ADD)
        self.assertEqual(host.btn_advanced_payment.objectName(), "btn_pos_product_versement")
        self.assertEqual(host.btn_advanced_payment.property("permission_key"), PERM_VERSEMENT_ADD)
        host.btn_add_versement.click()
        host.btn_advanced_payment.click()
        host.add_client_versement.assert_called_once_with()
        host.open_advanced_payment_dialog.assert_called_once_with()

        self.assertIsInstance(host.inp_barcode, QLineEdit)
        self.assertEqual(host.inp_barcode.placeholderText(), "Scanner ou taper le nom...")
        self.assertIs(host.inp_barcode.completer(), host.product_completer)
        self.assertEqual(host.product_completer.caseSensitivity(), Qt.CaseInsensitive)
        self.assertEqual(host.product_completer.filterMode(), Qt.MatchContains)
        self.assertEqual(host.product_completer.completionMode(), QCompleter.PopupCompletion)
        self.assertGreaterEqual(host.product_completer.popup().minimumWidth(), 500)
        self.assertIsNotNone(host.product_completer.model())
        host.inp_barcode.returnPressed.emit()
        host.on_barcode_entered.assert_called_once_with()
        host.inp_barcode.textChanged.emit("ABC")
        host.on_text_changed_auto_add.assert_called_with("ABC")

        manual_button = self._button_by_tooltip_prefix(host, "Clavier")
        weight_filter_button = self._button_by_tooltip_prefix(host, "Filtrer par poids")
        clear_cart_button = self._button_by_tooltip_prefix(host, "Vider le panier")
        manual_button.click()
        weight_filter_button.click()
        clear_cart_button.click()
        host.open_numpad_for_barcode.assert_called_once_with()
        host.open_weight_filter.assert_called_once_with()
        host.clear_cart_with_confirmation.assert_called_once_with()

        self.assertIsInstance(host.cart_table, QTableWidget)
        self.assertEqual(host.cart_table.columnCount(), 6)
        headers = [host.cart_table.horizontalHeaderItem(index).text() for index in range(6)]
        self.assertEqual(headers[0], "Code")
        self.assertEqual(headers[1], "Article")
        self.assertEqual(headers[2], "Dispo.")
        self.assertEqual(headers[4], "Total")
        self.assertEqual(headers[5], "Act.")
        header = host.cart_table.horizontalHeader()
        self.assertEqual(header.sectionResizeMode(0), QHeaderView.ResizeToContents)
        self.assertEqual(header.sectionResizeMode(1), QHeaderView.Stretch)
        self.assertEqual(header.sectionResizeMode(5), QHeaderView.Fixed)
        self.assertEqual(host.cart_table.columnWidth(5), 70)
        self.assertGreaterEqual(host.cart_table.verticalHeader().defaultSectionSize(), TOUCH_TABLE_ROW_HEIGHT)
        self.assertEqual(host.cart_table.selectionMode(), QTableWidget.NoSelection)
        self.assertEqual(host.cart_table.editTriggers(), QTableWidget.NoEditTriggers)
        self.assertEqual(host.cart_table.verticalScrollMode(), QAbstractItemView.ScrollPerPixel)
        self.assertEqual(host.cart_table.focusPolicy(), Qt.NoFocus)

        self.assertEqual(host.payment_bottom_frame.objectName(), "pos_payment_bar")
        self.assertIsInstance(host.payment_bottom_frame.layout(), QHBoxLayout)
        self.assertEqual(host.payment_bottom_frame.layout().contentsMargins().left(), 6)
        self.assertEqual(host.payment_bottom_frame.layout().contentsMargins().bottom(), 8)
        self.assertIs(host.payment_bottom_frame.layout().itemAt(0).widget(), host.totals_box)
        self.assertIs(host.payment_bottom_frame.layout().itemAt(1).widget(), host.payment_actions_frame)

        self.assertIsInstance(host.totals_box, QGroupBox)
        self.assertEqual(host.totals_box.title(), "Facturation")
        self.assertEqual(host.lbl_total_weight.text(), "0.00 g")
        self.assertEqual(host.lbl_total_raw.text(), "0.00 DA")
        self.assertEqual(host.lbl_avg_price_per_gram.text(), "0.00 DA/g")
        self.assertEqual(host.lbl_discount_amount_display.text(), "(- 0.00 DA)")
        self.assertEqual(host.lbl_net_to_pay.text(), "0.00 DA")
        self.assertEqual(host.lbl_net_to_pay.alignment(), Qt.AlignRight | Qt.AlignVCenter)

        self.assertEqual(host.btn_discount_pct.text(), "Remise: 0.00 %")
        self.assertEqual(host.btn_price_per_gram.text(), "Prix/g: 0.00 DA")
        self.assertEqual(host.btn_discount_value.text(), "Final: 0.00 DA")
        for button in (host.btn_discount_pct, host.btn_price_per_gram, host.btn_discount_value):
            self.assertEqual(button.height(), 48)
            self.assertGreaterEqual(button.minimumHeight(), TOUCH_BUTTON_HEIGHT)
        host.btn_discount_pct.click()
        host.btn_price_per_gram.click()
        host.btn_discount_value.click()
        host.open_numpad_for_discount_pct.assert_called_once_with()
        host.open_numpad_for_price_per_gram.assert_called_once_with()
        host.open_numpad_for_final_price.assert_called_once_with()

        self.assertEqual(host.payment_actions_frame.objectName(), "pos_payment_actions")
        self.assertEqual(host.checkout_buttons_frame.objectName(), "pos_checkout_buttons")
        self.assertEqual(host.checkout_buttons_frame.layout().count(), 2)
        self.assertEqual(host.checkout_buttons_frame.layout().spacing(), 8)
        self.assertEqual(host.checkout_buttons_frame.size().width(), 244)
        self.assertEqual(host.checkout_buttons_frame.size().height(), 76)
        self.assertEqual(host.payment_actions_frame.size().width(), 276)
        self.assertEqual(host.payment_actions_frame.size().height(), 132)

        self.assertEqual(host.btn_direct_checkout.objectName(), "btn_pos_quick_checkout")
        self.assertEqual(host.btn_multi_checkout.objectName(), "btn_pos_multi_checkout")
        for button in (host.btn_direct_checkout, host.btn_multi_checkout):
            self.assertEqual(button.text(), "")
            self.assertEqual(button.size().width(), 118)
            self.assertEqual(button.size().height(), 76)
            self.assertEqual(button.iconSize().width(), 36)
            self.assertEqual(button.sizePolicy().verticalPolicy(), QSizePolicy.Fixed)
            self.assertFalse(button.styleSheet().lower().count("background-color: white"))
        self.assertEqual(host.btn_direct_checkout.toolTip(), "Paiement rapide DZD")
        self.assertEqual(host.btn_multi_checkout.toolTip(), "Paiement multi-devises")
        host.btn_direct_checkout.click()
        host.btn_multi_checkout.click()
        host.quick_checkout_dzd.assert_called_once_with()
        host.checkout.assert_called_once_with()

    def test_init_ui_disables_only_versement_buttons_without_permission(self):
        host = self._host(versement_permission=False)

        with patch("ui.widgets.sales.POS.pos_ui_builder.QTimer.singleShot"):
            POSUIBuilder.init_ui(host)

        self.assertFalse(host.btn_add_versement.isEnabled())
        self.assertFalse(host.btn_advanced_payment.isEnabled())
        self.assertIn("Acces refuse", host.btn_add_versement.toolTip())
        self.assertIn("Acces refuse", host.btn_advanced_payment.toolTip())
        host.btn_add_versement.click()
        host.btn_advanced_payment.click()
        host.add_client_versement.assert_not_called()
        host.open_advanced_payment_dialog.assert_not_called()

        self.assertTrue(host.btn_direct_checkout.isEnabled())
        self.assertTrue(host.btn_multi_checkout.isEnabled())
        self._button_by_object_name(host, "btn_pos_top_refresh").click()
        host.refresh_data.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
