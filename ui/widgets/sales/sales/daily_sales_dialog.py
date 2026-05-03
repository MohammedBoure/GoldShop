# ui/widgets/sales/daily_sales_dialog.py

from PySide6.QtWidgets import QDialog
from PySide6.QtCore import Qt, QDate, QSize

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.responsive_dialog import apply_responsive_dialog

# استدعاء ملفات الـ Mixins الجديدة
from .daily_sales_ui import DailySalesUI
from .daily_sales_actions import DailySalesActions


class DailySalesDialog(QDialog, DailySalesUI, DailySalesActions):
    """
    النافذة الرئيسية لسجل المبيعات.
    تعتمد على DailySalesUI لرسم الواجهة، وعلى DailySalesActions للمنطق المالي.
    """

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Historique des Ventes & Versements")
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        self.vkb = None
        self.setStyleSheet("QDialog { background-color: #ffffff; }")
        
        # بناء الواجهة (من ملف UI)
        self.init_ui()
        # تحميل البيانات (من ملف Actions)
        self.load_sales()
        apply_responsive_dialog(self, min_width=1100, min_height=700)

    def accept(self):
        self._close_keyboard()
        super().accept()

    def reject(self):
        self._close_keyboard()
        super().reject()

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def _close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()
