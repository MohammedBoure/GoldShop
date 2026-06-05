from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget, QVBoxLayout
)

from db.repositories import ClientsRepository, ProductsRepository, SalesRepository
from ui.widgets import format_money, item, setup_table


class SaleForm(QDialog):
    def __init__(self, sale_id: int | None = None, parent=None):
        super().__init__(parent)
        self.sale_id = sale_id
        self.clients = ClientsRepository()
        self.products = ProductsRepository()
        self.sales = SalesRepository()
        self.items_data: list[dict] = []
        self.products_by_id = {}
        self.setWindowTitle("????? ??? ???" if sale_id is None else "????? ??? ???")
        self.resize(980, 680)

        self.client = QComboBox()
        self.client.addItem("???? ???? (??? ????)", None)
        for row in self.clients.combo():
            self.client.addItem(row["name"], row["client_id"])
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.sale_type = QComboBox()
        self.sale_type.addItem("????", 0)
        self.sale_type.addItem("?????", 1)
        self.product = QComboBox()
        self.load_products()
        self.qty = self._spin(1, 3)
        self.unit_price = self._spin(0, 2)
        self.item_discount = self._spin(0, 2)
        self.sale_discount = self._spin(0, 2)
        self.delivery = self._spin(0, 2)
        self.labor = self._spin(0, 2)
        self.paid = self._spin(0, 2)
        self.subtotal_label = QLabel("0.00")
        self.total_discount_label = QLabel("0.00")
        self.total_label = QLabel("0.00")
        self.remaining_label = QLabel("0.00")

        self.table = QTableWidget()
        setup_table(self.table, ["??????", "??????", "?????", "?????", "????????", ""])
        add_item = QPushButton("????? ????????")
        add_item.setObjectName("PrimaryButton")
        add_item.clicked.connect(self.add_item)
        self.product.currentIndexChanged.connect(self.sync_product_price)
        for widget in [self.sale_discount, self.delivery, self.labor, self.paid]:
            widget.valueChanged.connect(self.update_summary)
        self.sale_type.currentIndexChanged.connect(self.update_summary)

        header = QFormLayout()
        header.addRow("??????", self.client)
        header.addRow("???????", self.date)
        header.addRow("??? ?????", self.sale_type)
        product_line = QHBoxLayout()
        product_line.addWidget(self.product)
        product_line.addWidget(QLabel("????"))
        product_line.addWidget(self.qty)
        product_line.addWidget(QLabel("???"))
        product_line.addWidget(self.unit_price)
        product_line.addWidget(QLabel("???"))
        product_line.addWidget(self.item_discount)
        product_line.addWidget(add_item)
        totals = QFormLayout()
        totals.addRow("??? ?????", self.sale_discount)
        totals.addRow("????? ???????", self.delivery)
        totals.addRow("????? ??????", self.labor)
        totals.addRow("???????", self.paid)
        totals.addRow("??????? ??????", self.subtotal_label)
        totals.addRow("?????? ?????", self.total_discount_label)
        totals.addRow("????????", self.total_label)
        totals.addRow("???????", self.remaining_label)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addLayout(product_line)
        layout.addWidget(self.table)
        layout.addLayout(totals)
        layout.addWidget(buttons)
        self.sync_product_price()
        if sale_id:
            self.load_sale(sale_id)

    def _spin(self, value=0, decimals=2):
        spin = QDoubleSpinBox()
        spin.setRange(0, 999999999)
        spin.setDecimals(decimals)
        spin.setValue(float(value or 0))
        return spin

    def load_products(self):
        for row in self.products.all():
            self.products_by_id[row["product_id"]] = row
            self.product.addItem(f"{row['name']} ({row['stock_quantity']} {row['unit']})", row["product_id"])

    def sync_product_price(self):
        p = self.products_by_id.get(self.product.currentData())
        if p:
            self.unit_price.setValue(float(p["price_per_unit"] or 0))

    def add_item(self):
        product_id = self.product.currentData()
        p = self.products_by_id.get(product_id)
        if not p:
            return
        qty = self.qty.value()
        unit_price = self.unit_price.value()
        discount = self.item_discount.value()
        if qty <= 0 or unit_price < 0:
            QMessageBox.warning(self, "?????", "???? ????? ???? ???? ??????")
            return
        if qty > float(p["stock_quantity"]):
            QMessageBox.warning(self, "?????", "?????? ???????? ?????? ??????? ??????")
            return
        total = qty * unit_price - discount
        if total < 0:
            QMessageBox.warning(self, "?????", "????? ?? ???? ?? ???? ???? ?? ?????? ??????")
            return
        for existing in self.items_data:
            if existing["product_id"] == product_id:
                existing["quantity"] += qty
                existing["discount_amount"] += discount
                existing["total_price"] += total
                self.render_items()
                return
        self.items_data.append({
            "product_id": product_id,
            "product_name": p["name"],
            "quantity": qty,
            "unit_price": unit_price,
            "discount_amount": discount,
            "total_price": total,
        })
        self.render_items()

    def render_items(self):
        self.table.setRowCount(len(self.items_data))
        for r, it in enumerate(self.items_data):
            self.table.setItem(r, 0, item(it["product_name"]))
            self.table.setItem(r, 1, item(it["quantity"]))
            self.table.setItem(r, 2, item(format_money(it["unit_price"])))
            self.table.setItem(r, 3, item(format_money(it["discount_amount"])))
            self.table.setItem(r, 4, item(format_money(it["total_price"])))
            delete = QPushButton("???")
            delete.setObjectName("DangerButton")
            delete.clicked.connect(lambda _=False, row=r: self.remove_item(row))
            self.table.setCellWidget(r, 5, delete)
        self.update_summary()

    def remove_item(self, row: int):
        if 0 <= row < len(self.items_data):
            self.items_data.pop(row)
            self.render_items()

    def update_summary(self):
        subtotal = sum(float(i["quantity"]) * float(i["unit_price"]) for i in self.items_data)
        item_discount = sum(float(i["discount_amount"]) for i in self.items_data)
        sale_discount = self.sale_discount.value()
        total_discount = item_discount + sale_discount
        total = subtotal - total_discount + self.delivery.value() + self.labor.value()
        if self.sale_type.currentData() == 0:
            self.paid.setValue(total if self.paid.value() == 0 or abs(self.paid.value() - total) > 0.01 else self.paid.value())
        remaining = total - self.paid.value()
        self.subtotal_label.setText(format_money(subtotal))
        self.total_discount_label.setText(format_money(total_discount))
        self.total_label.setText(format_money(total))
        self.remaining_label.setText(format_money(max(remaining, 0)))

    def sale_payload(self) -> dict:
        subtotal = sum(float(i["quantity"]) * float(i["unit_price"]) for i in self.items_data)
        item_discount = sum(float(i["discount_amount"]) for i in self.items_data)
        total = subtotal - item_discount - self.sale_discount.value() + self.delivery.value() + self.labor.value()
        paid = self.paid.value()
        remaining = max(total - paid, 0)
        return {
            "client_id": self.client.currentData(),
            "date": self.date.date().toString("yyyy-MM-dd"),
            "subtotal": subtotal,
            "sale_discount_amount": self.sale_discount.value(),
            "delivery_price": self.delivery.value(),
            "labor_cost": self.labor.value(),
            "total": total,
            "paid": paid,
            "remaining": remaining,
            "is_credit": bool(self.sale_type.currentData()),
        }

    def save(self):
        if not self.items_data:
            QMessageBox.warning(self, "?????", "???? ????? ???? ???? ??? ?????")
            return
        payload = self.sale_payload()
        if not payload["is_credit"] and abs(payload["paid"] - payload["total"]) > 0.01:
            QMessageBox.warning(self, "?????", "????? ?????? ????? ??? ?????? ????????")
            return
        try:
            if self.sale_id:
                self.sales.update_sale(self.sale_id, payload, self.items_data)
            else:
                self.sale_id = self.sales.add_sale(payload, self.items_data)
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "???", str(exc))

    def load_sale(self, sale_id: int):
        sale = self.sales.get(sale_id)
        if not sale:
            return
        ix = self.client.findData(sale.get("client_id"))
        if ix >= 0:
            self.client.setCurrentIndex(ix)
        self.date.setDate(QDate.fromString(str(sale["date"]), "yyyy-MM-dd"))
        self.sale_type.setCurrentIndex(1 if sale.get("is_credit") else 0)
        self.sale_discount.setValue(float(sale.get("sale_discount_amount") or 0))
        self.delivery.setValue(float(sale.get("delivery_price") or 0))
        self.labor.setValue(float(sale.get("labor_cost") or 0))
        self.paid.setValue(float(sale.get("paid") or 0))
        self.items_data = []
        for it in self.sales.items(sale_id):
            self.items_data.append({
                "product_id": it["product_id"], "product_name": it["product_name"],
                "quantity": float(it["quantity"]), "unit_price": float(it["unit_price"]),
                "discount_amount": float(it["discount_amount"]), "total_price": float(it["total_price"]),
            })
        self.render_items()
