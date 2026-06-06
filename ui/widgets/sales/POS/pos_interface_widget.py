"""
ui/widgets/sales/pos_interface_widget.py
=========================================
الكلاس الرئيسي لواجهة نقطة البيع.
"""

from PySide6.QtWidgets import QWidget, QMessageBox, QDialog

from .pos_ui_builder          import POSUIBuilder
from .pos_client_manager      import POSClientManager
from .pos_inventory_loader    import POSInventoryLoader
from .pos_cart_manager        import POSCartManager
from .pos_discount_manager    import POSDiscountManager
from .pos_reserved_item_handler import POSReservedItemHandler
from .pos_checkout_manager    import POSCheckoutManager
from .pos_session_manager     import POSSessionManager


class POSInterfaceWidget(
    POSUIBuilder,
    POSClientManager,
    POSInventoryLoader,
    POSCartManager,
    POSDiscountManager,
    POSReservedItemHandler,
    POSCheckoutManager,
    POSSessionManager,
    QWidget,
):
    def __init__(self, manager, session_info, on_close_session_callback):
        QWidget.__init__(self)

        self.manager          = manager
        self.session_info     = session_info
        self.on_close_session = on_close_session_callback

        self.cart_items = []
        self.calculated_discount_amount = 0.0
        self.discount_percent           = 0.0
        self.final_price_val            = 0.0
        self.current_discount_mode      = "NONE" 

        self.products_cache    = {}
        self.filter_min_weight = None
        self.filter_max_weight = None

        self.clients_data      = []
        self.current_client_id = 1   

        self.init_ui()

    def _has_ui_permission(self, permission_key: str) -> bool:
        permission_key = str(permission_key or "").strip()
        if not permission_key:
            return True
        widget = self
        while widget is not None:
            checker = getattr(widget, "has_permission", None)
            if callable(checker):
                try:
                    return bool(checker(permission_key))
                except Exception:
                    return False
            parent_getter = getattr(widget, "parentWidget", None)
            widget = parent_getter() if callable(parent_getter) else None
        return True

    def _warn_permission_denied(self, message: str = "Action non autorisee."):
        QMessageBox.warning(self, "Permissions", message)

    def open_quick_add_product(self):
        from ui.dialogs.quick_add_product import QuickAddProductDialog

        dlg = QuickAddProductDialog(self.manager, self)
        dlg.session_location_id = self.session_info.get('location_id', 1)

        if dlg.exec() == QDialog.Accepted:
            new_item_id = dlg.added_item_id
            if new_item_id:
                self.load_inventory_cache()
                new_item = self.manager.inventory.get_item_by_id(new_item_id)
                if new_item:
                    self.add_item_to_cart_logic(new_item)
