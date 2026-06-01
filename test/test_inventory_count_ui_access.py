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
            self.assertEqual(view.sessions_table.columnCount(), 6)
            self.assertEqual(view.items_table.columnCount(), 10)
            self.assertEqual(view.extras_table.columnCount(), 9)
            self.assertEqual(view.adjustments_table.columnCount(), 8)
            self.assertEqual(view.btn_new.property("permission_key"), "inventory_count_create")
            self.assertEqual(view.btn_scan.property("permission_key"), "inventory_count_count")
            self.assertEqual(view.btn_create_from_extra.property("permission_key"), "inventory_count_adjust")

            view.refresh_data()
            self.assertEqual(view.sessions_table.rowCount(), 1)
            self.assertIn("INV-CNT-000001", view.lbl_session.text())
        finally:
            view.deleteLater()


if __name__ == "__main__":
    unittest.main()
