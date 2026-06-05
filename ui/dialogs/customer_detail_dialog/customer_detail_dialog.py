# ui/widgets/finance/customer_detail_dialog.py
from PySide6.QtWidgets import QDialog
from PySide6.QtCore import Qt

from ._ui_builder import UIBuilder
from ._data_loader import DataLoader
from ._print_handler import PrintHandler
from ._actions import ActionHandler


class CustomerDetailDialog(QDialog):
    """
    نافذة كاملة بحجم الشاشة — تخطيط أفقي (QSplitter):

    ┌──────────────────────────────────────────────────────────────┐
    │  Header: اسم | هاتف | رصيد | [+ Versement] [- Retrait]      │
    ├───────────────────────────┬──────────────────────────────────┤
    │  🟢 Versements Libres     │  📋 Historique (filtrable)       │
    │  📦 Acomptes Produits     │                                  │
    ├───────────────────────────┴──────────────────────────────────┤
    │                      [✖  Fermer]                             │
    └──────────────────────────────────────────────────────────────┘
    """

    def __init__(self, customer_data, manager, parent=None, can_correct_sales=None):
        super().__init__(parent)
        self.customer = customer_data
        self.manager = manager
        self.selected_customer_id = customer_data['id']
        self.current_available_versements = []
        inherited_permission = getattr(parent, 'can_correct_sales', False)
        self.can_correct_sales = bool(
            inherited_permission if can_correct_sales is None else can_correct_sales
        )

        self.setWindowTitle(f"👤  Détails — {customer_data.get('name', '')}")

        screen_geometry = self.screen().availableGeometry()
        self.resize(screen_geometry.width(), screen_geometry.height())
        self.setWindowState(Qt.WindowMaximized)

        self.setStyleSheet("""
            QDialog { background-color: #f0f2f5; }
            QFrame#card {
                background-color: white;
                border-radius: 10px;
                border: 1px solid #dcdde1;
            }
        """)

        # تهيئة الوحدات المساعدة — كلها تأخذ مرجع لـ self
        self._ui      = UIBuilder(self)
        self._data    = DataLoader(self)
        self._printer = PrintHandler(self)
        self._actions = ActionHandler(self)

        self._ui.build()
        self._data.load_all()

    # ─── تفويض الدوال الشائعة للحفاظ على التوافق مع الكود القديم ───

    def _load_all_data(self):
        self._data.load_all()

    def _load_active_versements(self):
        self._data.load_active_versements()

    def _load_ongoing_acomptes(self):
        self._data.load_ongoing_acomptes()

    def _load_history(self):
        self._data.load_history()

    def _apply_history_filter(self, _index):
        self._data.load_history()

    def _open_transaction(self, action_type):
        self._actions.open_transaction(action_type)

    def _delete_payment(self, payment_data):
        self._actions.delete_payment(payment_data)

    def _print_global_versement(self):
        self._printer.print_global_versement()

    def _print_free_versement(self, versement):
        self._printer.print_free_versement(versement)

    def _print_thermal_global(self):
        self._printer.print_thermal_global()

    def _print_single(self, payment_data, is_thermal=False):
        self._printer.print_single(payment_data, is_thermal)

    def _print_all_ongoing_acomptes(self, is_thermal=False):
        self._printer.print_all_ongoing_acomptes(is_thermal)

    def _show_product_details_dialog(self, sale_id):
        self._actions.show_product_details_dialog(sale_id)

    def _config(self):
        return self._printer.get_config()
