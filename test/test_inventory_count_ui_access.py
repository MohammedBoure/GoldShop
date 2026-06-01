import unittest
from types import SimpleNamespace

from permissions.catalog import get_static_permission_keys
from ui.ui_customization import DEFAULT_SIDEBAR_GROUPS, DEFAULT_SIDEBAR_ITEMS


class InventoryCountUiAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_sidebar_catalog_exposes_inventory_count_page(self):
        item = next(row for row in DEFAULT_SIDEBAR_ITEMS if row["key"] == "nav_inventory_count")

        self.assertEqual(item["page_id"], 13)
        self.assertIn("nav_inventory_count", DEFAULT_SIDEBAR_GROUPS[0]["items"])

    def test_permission_catalog_exposes_inventory_count_actions(self):
        keys = set(get_static_permission_keys())

        for key in (
            "nav_inventory_count",
            "inventory_count_view",
            "inventory_count_create",
            "inventory_count_count",
            "inventory_count_status",
            "inventory_count_extra",
            "inventory_count_review",
            "inventory_count_close",
            "inventory_count_adjust",
            "inventory_count_delete",
        ):
            self.assertIn(key, keys)

    def test_inventory_count_view_builds_with_manager_services(self):
        from ui.widgets.inventory_count import InventoryCountView

        inventory_counts = SimpleNamespace(
            list_sessions=lambda **_kwargs: [
                {
                    "id": 1,
                    "display_number": "INV-CNT-000001",
                    "status": "COUNTING",
                    "expected_item_count": 2,
                    "counted_item_count": 1,
                    "missing_item_count": 0,
                    "different_item_count": 1,
                    "extra_item_count": 0,
                    "expected_weight": 5,
                    "counted_weight": 4.5,
                    "started_at": "2026-06-01 10:00",
                }
            ],
            get_session=lambda count_id: {
                "id": count_id,
                "display_number": "INV-CNT-000001",
                "status": "COUNTING",
                "expected_item_count": 2,
                "counted_item_count": 1,
                "missing_item_count": 0,
                "different_item_count": 1,
                "extra_item_count": 0,
                "expected_weight": 5,
                "counted_weight": 4.5,
            },
            get_count_items=lambda *_args, **_kwargs: [],
            get_extra_items=lambda *_args, **_kwargs: [],
            get_adjustments=lambda *_args, **_kwargs: [],
        )
        manager = SimpleNamespace(
            inventory_counts=inventory_counts,
            storage_locations=SimpleNamespace(get_all_locations=lambda: []),
        )

        view = InventoryCountView(manager, {"id": 7, "role": "Admin"})
        try:
            self.assertEqual(view.sessions_table.columnCount(), 10)
            self.assertEqual(view.checked_items_table.columnCount(), 16)
            self.assertEqual(view.remaining_items_table.columnCount(), 16)
            self.assertEqual(view.count_lists_tabs.count(), 3)
            self.assertEqual(view.count_lists_tabs.tabText(2), "Statistiques")
            self.assertFalse(hasattr(view, "items_table"))
            self.assertFalse(hasattr(view, "extras_table"))
            self.assertFalse(hasattr(view, "adjustments_table"))
            self.assertFalse(hasattr(view, "item_search"))
            self.assertFalse(hasattr(view, "extra_barcode"))
            self.assertFalse(hasattr(view, "item_status"))
            self.assertFalse(hasattr(view, "btn_create_from_extra"))
            self.assertEqual(view.btn_new.property("permission_key"), "inventory_count_create")
            self.assertEqual(view.btn_scan.property("permission_key"), "inventory_count_count")
            self.assertEqual(view.btn_apply_session_status.property("permission_key"), "inventory_count_status")

            view.refresh_data()
            self.assertEqual(view.sessions_table.rowCount(), 1)
            self.assertIn("INV-CNT-000001", view.detail_title.text())
            self.assertEqual(view.stack.currentIndex(), 0)
            view.open_selected_session()
            self.assertEqual(view.stack.currentIndex(), 1)
        finally:
            view.deleteLater()

    def test_counting_tab_splits_checked_and_remaining_items(self):
        from ui.widgets.inventory_count import InventoryCountView

        session = {
            "id": 1,
            "display_number": "INV-CNT-000001",
            "status": "COUNTING",
            "expected_item_count": 2,
            "counted_item_count": 1,
            "missing_item_count": 0,
            "different_item_count": 0,
            "extra_item_count": 0,
            "expected_weight": 8,
            "counted_weight": 5,
            "started_at": "2026-06-01 10:00",
        }
        checked_item = {
            "id": 44,
            "count_id": 1,
            "inventory_id": 9,
            "snapshot_barcode": "ABC-001",
            "snapshot_name": "Bracelet test",
            "snapshot_item_type": "WEIGHT",
            "expected_remaining_weight": 5,
            "counted_weight": 5,
            "difference_weight": 0,
            "count_status": "FOUND",
            "category_name": "Bracelets",
            "metal_type_name": "Imp 750",
            "metal_purity_value": 750,
            "supplier_name": "Atelier test",
            "labor_cost_per_gram": 250,
            "profit_margin": 15,
            "margin_type": "PERCENTAGE",
            "selling_price": 52500,
        }
        remaining_item = {
            "id": 45,
            "count_id": 1,
            "inventory_id": 10,
            "snapshot_barcode": "ABC-002",
            "snapshot_name": "Bague test",
            "snapshot_item_type": "WEIGHT",
            "expected_remaining_weight": 3,
            "counted_weight": 0,
            "difference_weight": 3,
            "count_status": "NOT_COUNTED",
            "category_name": "Bagues",
            "metal_type_name": "Loc 705",
            "metal_purity_value": 705,
            "supplier_name": "Fournisseur test",
            "labor_cost_per_gram": 200,
            "profit_margin": 1000,
            "margin_type": "FIXED",
            "selling_price": 33000,
        }
        calls = []

        def get_count_items(*_args, **kwargs):
            calls.append(kwargs)
            return [checked_item]

        inventory_counts = SimpleNamespace(
            list_sessions=lambda **_kwargs: [session],
            get_session=lambda _count_id: session,
            get_count_items=get_count_items,
            get_remaining_inventory_items=lambda *_args, **_kwargs: [remaining_item],
            get_extra_items=lambda *_args, **_kwargs: [],
            get_adjustments=lambda *_args, **_kwargs: [],
            get_count_statistics=lambda _count_id: {
                "totals": {"item_count": 1, "total_weight": 5, "total_quantity": 0, "total_value": 52500},
                "by_supplier": [
                    {"label": "Atelier test", "item_count": 1, "total_weight": 5, "total_quantity": 0, "total_value": 52500}
                ],
                "by_metal": [
                    {"label": "Imp 750 (750)", "item_count": 1, "total_weight": 5, "total_quantity": 0, "total_value": 52500}
                ],
                "by_category": [
                    {"label": "Bracelets", "item_count": 1, "total_weight": 5, "total_quantity": 0, "total_value": 52500}
                ],
            },
        )
        manager = SimpleNamespace(
            inventory_counts=inventory_counts,
            storage_locations=SimpleNamespace(get_all_locations=lambda: []),
        )

        view = InventoryCountView(manager, {"id": 7, "role": "Admin"})
        try:
            view.refresh_data()
            view.open_selected_session()

            self.assertTrue(any(call.get("status") == "__CHECKED__" for call in calls))
            self.assertEqual(view.checked_items_table.rowCount(), 1)
            self.assertEqual(view.remaining_items_table.rowCount(), 1)
            self.assertEqual(view.count_lists_tabs.tabText(0), "Produits scannes")
            self.assertEqual(view.count_lists_tabs.tabText(1), "Restants")
            self.assertEqual(view.count_lists_tabs.tabText(2), "Statistiques")
            self.assertIn("Atelier test", view.checked_items_table.item(0, 5).text())
            self.assertIn("Imp 750", view.checked_items_table.item(0, 4).text())
            self.assertIn("15.00 %", view.checked_items_table.item(0, 11).text())
            self.assertIn("Fournisseur test", view.remaining_items_table.item(0, 5).text())
            self.assertIn("1", view.stats_total_items.text())
            self.assertIn("5.000 g", view.stats_total_weight.text())
            self.assertIn("52,500.00 DA", view.stats_total_value.text())
            self.assertEqual(view.stats_supplier_table.rowCount(), 1)
            self.assertIn("Atelier test", view.stats_supplier_table.item(0, 0).text())
            self.assertIn("Imp 750", view.stats_metal_table.item(0, 0).text())
            self.assertIn("Bracelets", view.stats_category_table.item(0, 0).text())
        finally:
            view.deleteLater()

    def test_new_session_creates_empty_session_directly(self):
        from ui.widgets.inventory_count import InventoryCountView

        session = {
            "id": 91,
            "display_number": "INV-CNT-000091",
            "status": "DRAFT",
            "expected_item_count": 0,
            "counted_item_count": 0,
            "missing_item_count": 0,
            "different_item_count": 0,
            "extra_item_count": 0,
            "expected_weight": 0,
            "counted_weight": 0,
            "started_at": "2026-06-01 10:00",
        }
        calls = []

        def create_session(**kwargs):
            calls.append(kwargs)
            return 91

        inventory_counts = SimpleNamespace(
            list_sessions=lambda **_kwargs: [session],
            get_session=lambda _count_id: session,
            create_session=create_session,
            get_count_items=lambda *_args, **_kwargs: [],
            get_remaining_inventory_items=lambda *_args, **_kwargs: [],
            get_extra_items=lambda *_args, **_kwargs: [],
            get_adjustments=lambda *_args, **_kwargs: [],
        )
        manager = SimpleNamespace(
            inventory_counts=inventory_counts,
            storage_locations=SimpleNamespace(get_all_locations=lambda: []),
        )

        view = InventoryCountView(manager, {"id": 7, "role": "Admin"})
        try:
            view.new_session()

            self.assertEqual(calls, [{
                "user_id": 7,
                "notes": "",
                "auto_snapshot": False,
                "allow_parallel": False,
            }])
            self.assertEqual(view.stack.currentIndex(), 1)
            self.assertIn("INV-CNT-000091", view.detail_title.text())
            self.assertEqual(view.checked_items_table.rowCount(), 0)
        finally:
            view.deleteLater()

    def test_session_status_editor_calls_status_service(self):
        from PySide6.QtWidgets import QMessageBox

        from ui.widgets.inventory_count import InventoryCountView

        session = {
            "id": 1,
            "display_number": "INV-CNT-000001",
            "status": "DRAFT",
            "expected_item_count": 1,
            "counted_item_count": 0,
            "missing_item_count": 0,
            "different_item_count": 0,
            "extra_item_count": 0,
            "expected_weight": 5,
            "counted_weight": 0,
            "started_at": "2026-06-01 10:00",
        }
        calls = []

        def set_session_status(count_id, status, user_id=None):
            calls.append((count_id, status, user_id))
            session["status"] = status
            return True

        inventory_counts = SimpleNamespace(
            list_sessions=lambda **_kwargs: [session],
            get_session=lambda _count_id: session,
            get_count_items=lambda *_args, **_kwargs: [],
            get_extra_items=lambda *_args, **_kwargs: [],
            get_adjustments=lambda *_args, **_kwargs: [],
            set_session_status=set_session_status,
        )
        manager = SimpleNamespace(
            inventory_counts=inventory_counts,
            storage_locations=SimpleNamespace(get_all_locations=lambda: []),
        )
        original_question = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *_args, **_kwargs: QMessageBox.Yes)

        view = InventoryCountView(manager, {"id": 7, "role": "Admin"})
        try:
            view.refresh_data()
            index = view.session_target_status.findData("COUNTING")
            view.session_target_status.setCurrentIndex(index)
            view.apply_session_status()

            self.assertEqual(calls, [(1, "COUNTING", 7)])
            self.assertIn("Comptage", view.detail_title.text())
        finally:
            QMessageBox.question = original_question
            view.deleteLater()

    def test_barcode_scan_displays_product_details_and_selects_counted_row(self):
        from ui.widgets.inventory_count import InventoryCountView

        session = {
            "id": 1,
            "display_number": "INV-CNT-000001",
            "status": "COUNTING",
            "expected_item_count": 1,
            "counted_item_count": 1,
            "missing_item_count": 0,
            "different_item_count": 0,
            "extra_item_count": 0,
            "expected_weight": 5,
            "counted_weight": 5,
            "started_at": "2026-06-01 10:00",
        }
        counted_item = {
            "id": 44,
            "count_id": 1,
            "inventory_id": 9,
            "snapshot_barcode": "ABC-001",
            "snapshot_name": "Bracelet test",
            "snapshot_item_type": "WEIGHT",
            "expected_remaining_weight": 5,
            "counted_weight": 5,
            "difference_weight": 0,
            "count_status": "FOUND",
            "location_name": "Vitrine",
            "category_name": "Bracelets",
            "metal_type_name": "Imp 750",
            "metal_purity_value": 750,
            "supplier_name": "Atelier test",
            "labor_cost_per_gram": 250,
            "profit_margin": 15,
            "margin_type": "PERCENTAGE",
            "selling_price": 52500,
        }
        count_calls = []

        def count_barcode(*args, **kwargs):
            count_calls.append((args, kwargs))
            return "COUNTED"

        inventory_counts = SimpleNamespace(
            list_sessions=lambda **_kwargs: [session],
            get_session=lambda _count_id: session,
            get_count_items=lambda *_args, **_kwargs: [counted_item],
            get_extra_items=lambda *_args, **_kwargs: [],
            get_adjustments=lambda *_args, **_kwargs: [],
            count_barcode=count_barcode,
        )
        manager = SimpleNamespace(
            inventory_counts=inventory_counts,
            storage_locations=SimpleNamespace(get_all_locations=lambda: []),
        )

        view = InventoryCountView(manager, {"id": 7, "role": "Admin"})
        try:
            view.refresh_data()
            view.open_selected_session()
            view.barcode_input.setText("ABC-001")
            view._auto_count_barcode()

            self.assertEqual(view.stack.currentIndex(), 1)
            self.assertEqual(len(count_calls), 1)
            self.assertEqual(view.count_lists_tabs.currentIndex(), 0)
            self.assertEqual(view.checked_items_table.currentRow(), 0)
            self.assertIn("ABC-001", view.lbl_scan_status.text())
            self.assertIn("Bracelet test", view.lbl_scan_product.text())
            self.assertIn("Atelier test", view.lbl_scan_supplier.text())
            self.assertIn("Bracelets", view.lbl_scan_category.text())
            self.assertIn("Imp 750", view.lbl_scan_metal.text())
            self.assertIn("15.00 %", view.lbl_scan_pricing.text())
            self.assertIn("5.000 g", view.lbl_scan_expected.text())
            self.assertIn("#9", view.lbl_scan_inventory.text())
        finally:
            view.deleteLater()


if __name__ == "__main__":
    unittest.main()
