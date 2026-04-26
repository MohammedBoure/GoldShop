# ui/widgets/sales/__init__.py
"""
حزمة نوافذ المبيعات — تصدّر الكلاسات العامة للاستخدام من بقية التطبيق.

الاستخدام:
    from ui.widgets.sales import DailySalesDialog, SaleDetailsDialog
    from ui.widgets.sales import AddNoteDialog, InvoiceItemsDialog
"""

from .sale_details_dialog import SaleDetailsDialog
from .daily_sales_dialog import DailySalesDialog
from .invoice_dialogs import AddNoteDialog, InvoiceItemsDialog

__all__ = [
    "SaleDetailsDialog",
    "DailySalesDialog",
    "AddNoteDialog",
    "InvoiceItemsDialog",
]
