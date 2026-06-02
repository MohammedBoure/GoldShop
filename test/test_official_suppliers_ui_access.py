import unittest
from types import SimpleNamespace

from permissions.catalog import get_static_permission_keys
from permissions.profiles import get_permission_profile, resolve_profile_permissions
from ui.ui_customization import DEFAULT_SIDEBAR_GROUPS, DEFAULT_SIDEBAR_ITEMS


class OfficialSuppliersUiAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_sidebar_catalog_exposes_official_suppliers_page(self):
        item = next(row for row in DEFAULT_SIDEBAR_ITEMS if row["key"] == "nav_official_suppliers")

        self.assertEqual(item["page_id"], 14)
        self.assertIn("nav_official_suppliers", DEFAULT_SIDEBAR_GROUPS[1]["items"])

    def test_permission_catalog_and_backoffice_profile_include_official_suppliers(self):
        keys = set(get_static_permission_keys())
        for key in (
            "nav_official_suppliers",
            "official_supplier_view",
            "official_supplier_create",
            "official_supplier_update",
            "official_supplier_operation_create",
            "official_supplier_operation_update",
            "official_supplier_operation_delete",
            "official_supplier_summary",
            "official_supplier_import",
        ):
            self.assertIn(key, keys)

        permissions = set(resolve_profile_permissions(get_permission_profile("backoffice_manager")))
        self.assertIn("nav_official_suppliers", permissions)
        self.assertIn("official_supplier_operation_create", permissions)
        self.assertIn("official_supplier_summary", permissions)

    def test_official_suppliers_view_builds_touch_first_controls(self):
        from ui.widgets.official_suppliers import OfficialSuppliersView

        service = SimpleNamespace(
            list_official_suppliers=lambda **_kwargs: [],
            list_operations=lambda **_kwargs: [],
            get_totals=lambda *_args, **_kwargs: {},
            get_monthly_summary=lambda **_kwargs: [],
        )
        manager = SimpleNamespace(
            official_suppliers=service,
            suppliers=SimpleNamespace(get_all_suppliers=lambda: []),
            metal_types=SimpleNamespace(get_all_metal_types=lambda: []),
        )

        view = OfficialSuppliersView(manager, {"id": 7, "role": "Admin"})
        try:
            self.assertEqual(view.suppliers_table.columnCount(), 4)
            self.assertEqual(view.operations_table.columnCount(), 10)
            self.assertEqual(view.summary_table.columnCount(), 8)
            self.assertEqual(view.tabs.count(), 2)
            self.assertEqual(view.btn_new_supplier.property("permission_key"), "official_supplier_create")
            self.assertEqual(view.btn_new_supplier.property("ui_element_type"), "action")
            self.assertEqual(view.btn_incoming.property("permission_key"), "official_supplier_operation_create")
            self.assertEqual(view.btn_import.property("permission_key"), "official_supplier_import")
            self.assertGreaterEqual(view.btn_new_supplier.minimumHeight(), 48)
            self.assertGreaterEqual(view.supplier_search.minimumHeight(), 46)
        finally:
            view.deleteLater()


if __name__ == "__main__":
    unittest.main()
