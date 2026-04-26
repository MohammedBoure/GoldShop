# ui/widgets/inventory/__init__.py
"""
حزمة واجهة المخزون.

الاستخدام:
    from ui.widgets.inventory import InventoryListTab, InventoryFormTab
"""

from .inventory_list_tab import InventoryListTab
from .inventory_form_tab import InventoryFormTab
from ._helpers import SortableTableWidgetItem, ProductNameSelectionDialog

__all__ = [
    "InventoryListTab",
    "InventoryFormTab",
    "SortableTableWidgetItem",
    "ProductNameSelectionDialog",
]
