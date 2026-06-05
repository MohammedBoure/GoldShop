from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QMessageBox, QVBoxLayout


class ProductForm(QDialog):
    def __init__(self, product: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("إضافة منتج" if product is None else "تعديل منتج")
        self.setLayoutDirection(Qt.RightToLeft)
        self.name = QLineEdit(product.get("name", "") if product else "")
        self.name.setPlaceholderText("اسم المنتج")
        self.unit = QLineEdit(product.get("unit", "") if product else "")
        self.unit.setPlaceholderText("مثال: قطعة، متر، كغ")
        self.price = self._spin(product.get("price_per_unit", 0) if product else 0)
        self.purchase = self._spin(product.get("purchase_price", 0) if product else 0)
        self.stock = self._spin(product.get("stock_quantity", 0) if product else 0, decimals=3)
        self.min_stock = self._spin(product.get("min_stock_level", 0) if product else 0, decimals=3)

        form = QFormLayout()
        form.addRow("اسم المنتج", self.name)
        form.addRow("الوحدة", self.unit)
        form.addRow("سعر البيع", self.price)
        form.addRow("سعر الشراء", self.purchase)
        form.addRow("المخزون", self.stock)
        form.addRow("الحد الأدنى للمخزون", self.min_stock)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.resize(430, 260)

    def _spin(self, value=0, decimals=2):
        spin = QDoubleSpinBox()
        spin.setRange(0, 999999999)
        spin.setDecimals(decimals)
        spin.setValue(float(value or 0))
        spin.setSingleStep(1)
        return spin

    def accept(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(self, "تنبيه", "يجب إدخال اسم المنتج")
            return
        if not self.unit.text().strip():
            QMessageBox.warning(self, "تنبيه", "يجب إدخال وحدة المنتج")
            return
        if self.price.value() <= 0:
            QMessageBox.warning(self, "تنبيه", "سعر البيع يجب أن يكون أكبر من صفر")
            return
        super().accept()

    def data(self) -> dict:
        return {
            "name": self.name.text().strip(),
            "unit": self.unit.text().strip(),
            "price_per_unit": self.price.value(),
            "purchase_price": self.purchase.value(),
            "stock_quantity": self.stock.value(),
            "min_stock_level": self.min_stock.value(),
        }
