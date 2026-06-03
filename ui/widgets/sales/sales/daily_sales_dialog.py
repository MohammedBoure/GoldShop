# ui/widgets/sales/daily_sales_dialog.py

from PySide6.QtWidgets import QDialog, QApplication
from PySide6.QtCore import Qt, QDate, QSize

from ui.tools.virtual_keyboard import VirtualKeyboardDialog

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
        self.setWindowTitle("Historique des Factures & Versements")
        self.setProperty("permission_scope_key", "nav_versement")
        self.setProperty("permission_scope_label", "Versements et dettes")
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        self.vkb = None
        self.setStyleSheet("QDialog { background-color: #ffffff; }")
        
        # بناء الواجهة (من ملف UI)
        self.init_ui()
        # تحميل البيانات (من ملف Actions)
        self.load_sales()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        self.resize(screen_geom.width(), 650)
        self.move(0, 30)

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
