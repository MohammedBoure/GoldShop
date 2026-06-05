from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QTableWidget, QVBoxLayout, QWidget

from db.repositories import ProductsRepository
from ui.product_form import ProductForm
from ui.widgets import format_money, format_qty, item, make_title, row_actions, setup_table


class ProductsView(QWidget):
    def __init__(self):
        super().__init__()
        self.repo = ProductsRepository()
        self.search = QLineEdit()
        self.search.setPlaceholderText("??? ?? ????...")
        self.filter = QComboBox()
        self.filter.addItem("?? ????????", "all")
        self.filter.addItem("????? ?????", "low")
        add_btn = QPushButton("????? ????")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_product)
        self.table = QTableWidget()
        setup_table(self.table, ["#", "??????", "??????", "??? ?????", "??? ??????", "???????", "????", "?????????"])
        top = QHBoxLayout()
        top.addWidget(self.search)
        top.addWidget(self.filter)
        top.addWidget(add_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(make_title("????????"))
        layout.addLayout(top)
        layout.addWidget(self.table)
        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        data = self.repo.all(self.search.text().strip(), self.filter.currentData())
        self.table.setRowCount(len(data))
        for r, p in enumerate(data):
            self.table.setItem(r, 0, item(p["product_id"]))
            self.table.setItem(r, 1, item(p["name"]))
            self.table.setItem(r, 2, item(p["unit"]))
            self.table.setItem(r, 3, item(format_money(p["price_per_unit"])))
            self.table.setItem(r, 4, item(format_money(p["purchase_price"])))
            self.table.setItem(r, 5, item(format_qty(p["stock_quantity"])))
            self.table.setItem(r, 6, item(format_qty(p["min_stock_level"])))
            edit = QPushButton("?????")
            delete = QPushButton("???")
            delete.setObjectName("DangerButton")
            edit.clicked.connect(lambda _=False, pid=p["product_id"]: self.edit_product(pid))
            delete.clicked.connect(lambda _=False, pid=p["product_id"]: self.delete_product(pid))
            self.table.setCellWidget(r, 7, row_actions(edit, delete))
        self.table.resizeColumnsToContents()

    def add_product(self):
        dlg = ProductForm(parent=self)
        if dlg.exec():
            data = dlg.data()
            if not data["name"] or not data["unit"]:
                QMessageBox.warning(self, "?????", "???? ??? ??? ?????? ???????")
                return
            self.repo.add(data)
            self.refresh()

    def edit_product(self, pid: int):
        product = self.repo.get(pid)
        dlg = ProductForm(product, self)
        if dlg.exec():
            self.repo.update(pid, dlg.data())
            self.refresh()

    def delete_product(self, pid: int):
        if QMessageBox.question(self, "?????", "?? ??? ????? ?? ??? ???????") == QMessageBox.Yes:
            try:
                self.repo.delete(pid)
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "???? ?????", str(exc))
