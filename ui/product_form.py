from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QVBoxLayout


class ProductForm(QDialog):
    def __init__(self, product: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("????? ????" if product is None else "????? ????")
        self.name = QLineEdit(product.get("name", "") if product else "")
        self.unit = QLineEdit(product.get("unit", "") if product else "")
        self.price = self._spin(product.get("price_per_unit", 0) if product else 0)
        self.purchase = self._spin(product.get("purchase_price", 0) if product else 0)
        self.stock = self._spin(product.get("stock_quantity", 0) if product else 0, decimals=3)
        self.min_stock = self._spin(product.get("min_stock_level", 0) if product else 0, decimals=3)
        form = QFormLayout()
        form.addRow("??? ??????", self.name)
        form.addRow("??????", self.unit)
        form.addRow("??? ?????", self.price)
        form.addRow("??? ??????", self.purchase)
        form.addRow("???????", self.stock)
        form.addRow("?? ???????", self.min_stock)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _spin(self, value=0, decimals=2):
        spin = QDoubleSpinBox()
        spin.setRange(0, 999999999)
        spin.setDecimals(decimals)
        spin.setValue(float(value or 0))
        return spin

    def data(self) -> dict:
        return {
            "name": self.name.text().strip(),
            "unit": self.unit.text().strip(),
            "price_per_unit": self.price.value(),
            "purchase_price": self.purchase.value(),
            "stock_quantity": self.stock.value(),
            "min_stock_level": self.min_stock.value(),
        }
