from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QTableWidget, QVBoxLayout, QWidget

from db.repositories import ProductsRepository
from ui.product_form import ProductForm
from ui.widgets import format_money, format_qty, item, make_title, row_actions, setup_table


class ProductsView(QWidget):
    def __init__(self):
        super().__init__()
        self.setLayoutDirection(Qt.RightToLeft)
        self.repo = ProductsRepository()
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث عن المنتجات...")
        self.filter = QComboBox()
        self.filter.addItem("جميع المنتجات", "all")
        self.filter.addItem("مخزون منخفض", "low")
        self.filter.addItem("مخزون طبيعي", "normal")
        add_btn = QPushButton("إضافة منتج")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_product)

        self.table = QTableWidget()
        setup_table(self.table, ["#", "الاسم", "الوحدة", "المخزون", "سعر الشراء", "سعر البيع", "الحالة", "الإجراءات"])

        filters = QFrame()
        filters.setObjectName("Card")
        top = QHBoxLayout(filters)
        top.setContentsMargins(16, 14, 16, 14)
        top.addWidget(self.search, 2)
        top.addWidget(self.filter, 1)
        top.addWidget(add_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)
        layout.addWidget(make_title("المنتجات"))
        layout.addWidget(filters)
        layout.addWidget(self.table, 1)
        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        data = self.repo.all(self.search.text().strip(), self.filter.currentData())
        self.table.setRowCount(len(data))
        for r, p in enumerate(data):
            is_low = float(p.get("stock_quantity") or 0) <= float(p.get("min_stock_level") or 0)
            status = "مخزون منخفض" if is_low else "متوفر"
            self.table.setItem(r, 0, item(p["product_id"]))
            self.table.setItem(r, 1, item(p["name"]))
            self.table.setItem(r, 2, item(p["unit"]))
            self.table.setItem(r, 3, item(format_qty(p["stock_quantity"])))
            self.table.setItem(r, 4, item(format_money(p["purchase_price"])))
            self.table.setItem(r, 5, item(format_money(p["price_per_unit"])))
            self.table.setItem(r, 6, item(status))
            edit = QPushButton("تعديل")
            delete = QPushButton("حذف")
            delete.setObjectName("DangerButton")
            edit.clicked.connect(lambda _=False, pid=p["product_id"]: self.edit_product(pid))
            delete.clicked.connect(lambda _=False, pid=p["product_id"]: self.delete_product(pid))
            self.table.setCellWidget(r, 7, row_actions(edit, delete))
        self.table.resizeColumnsToContents()

    def add_product(self) -> None:
        dlg = ProductForm(parent=self)
        if dlg.exec():
            self.repo.add(dlg.data())
            self.refresh()

    def edit_product(self, pid: int) -> None:
        product = self.repo.get(pid)
        if not product:
            QMessageBox.warning(self, "تنبيه", "المنتج غير موجود")
            return
        dlg = ProductForm(product, self)
        if dlg.exec():
            self.repo.update(pid, dlg.data())
            self.refresh()

    def delete_product(self, pid: int) -> None:
        if QMessageBox.question(self, "تأكيد", "هل أنت متأكد من رغبتك في حذف هذا المنتج؟") == QMessageBox.Yes:
            try:
                self.repo.delete(pid)
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "فشل الحذف", "فشل حذف المنتج. قد يكون مرتبطاً بسجلات مبيعات.\n" + str(exc))
