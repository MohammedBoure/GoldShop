from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QComboBox, QDateEdit, QDialog, QHBoxLayout, QMessageBox, QPushButton, QTableWidget, QVBoxLayout, QWidget, QLineEdit

from db.repositories import SalesRepository
from services.printing import print_sale_receipt
from ui.sale_form import SaleForm
from ui.widgets import format_money, item, make_title, row_actions, setup_table


class SalesView(QWidget):
    def __init__(self):
        super().__init__()
        self.repo = SalesRepository()
        self.page = 1
        self.page_size = 25
        self.start = QDateEdit()
        self.start.setCalendarPopup(True)
        self.start.setSpecialValueText("??")
        self.start.setDate(QDate.currentDate().addDays(-30))
        self.end = QDateEdit(QDate.currentDate())
        self.end.setCalendarPopup(True)
        self.client_search = QLineEdit()
        self.client_search.setPlaceholderText("??? ???? ??????")
        self.sale_type = QComboBox()
        self.sale_type.addItem("????", "all")
        self.sale_type.addItem("?????", "credit")
        self.sale_type.addItem("????", "paid")
        add_btn = QPushButton("????? ???")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_sale)
        self.table = QTableWidget()
        setup_table(self.table, ["#", "???????", "??????", "????????", "???????", "???????", "?????", "?????????"])
        top = QHBoxLayout()
        for w in [self.start, self.end, self.client_search, self.sale_type, add_btn]:
            top.addWidget(w)
        layout = QVBoxLayout(self)
        layout.addWidget(make_title("????????"))
        layout.addLayout(top)
        layout.addWidget(self.table)
        for w in [self.start, self.end, self.client_search, self.sale_type]:
            try:
                w.dateChanged.connect(self.refresh)
            except Exception:
                w.currentIndexChanged.connect(self.refresh) if hasattr(w, 'currentIndexChanged') else w.textChanged.connect(self.refresh)
        self.client_search.textChanged.connect(self.refresh)
        self.refresh()

    def filters(self):
        return self.start.date().toString("yyyy-MM-dd"), self.end.date().toString("yyyy-MM-dd"), self.client_search.text().strip(), self.sale_type.currentData()

    def refresh(self):
        start, end, client, sale_type = self.filters()
        data, _total = self.repo.filtered(start, end, client, sale_type, self.page, self.page_size)
        self.table.setRowCount(len(data))
        for r, s in enumerate(data):
            self.table.setItem(r, 0, item(s["sale_id"]))
            self.table.setItem(r, 1, item(s["date"]))
            self.table.setItem(r, 2, item(s.get("client_name") or "??? ????"))
            self.table.setItem(r, 3, item(format_money(s["total"])))
            self.table.setItem(r, 4, item(format_money(s["paid"])))
            self.table.setItem(r, 5, item(format_money(s["remaining"])))
            self.table.setItem(r, 6, item("?????" if s.get("is_credit") else "????"))
            details = QPushButton("??????")
            edit = QPushButton("?????")
            print_btn = QPushButton("?????")
            delete = QPushButton("???")
            delete.setObjectName("DangerButton")
            details.clicked.connect(lambda _=False, sid=s["sale_id"]: self.details(sid))
            edit.clicked.connect(lambda _=False, sid=s["sale_id"]: self.edit_sale(sid))
            print_btn.clicked.connect(lambda _=False, sid=s["sale_id"]: self.print_sale(sid))
            delete.clicked.connect(lambda _=False, sid=s["sale_id"]: self.delete_sale(sid))
            self.table.setCellWidget(r, 7, row_actions(details, edit, print_btn, delete))
        self.table.resizeColumnsToContents()

    def add_sale(self):
        if SaleForm(parent=self).exec():
            self.refresh()

    def edit_sale(self, sid: int):
        if SaleForm(sid, self).exec():
            self.refresh()

    def details(self, sid: int):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"?????? ????? #{sid}")
        table = QTableWidget()
        setup_table(table, ["??????", "??????", "?????", "?????", "????????"])
        items = self.repo.items(sid)
        table.setRowCount(len(items))
        for r, it in enumerate(items):
            table.setItem(r, 0, item(it["product_name"]))
            table.setItem(r, 1, item(it["quantity"]))
            table.setItem(r, 2, item(format_money(it["unit_price"])))
            table.setItem(r, 3, item(format_money(it["discount_amount"])))
            table.setItem(r, 4, item(format_money(it["total_price"])))
        layout = QVBoxLayout(dlg)
        layout.addWidget(table)
        dlg.resize(760, 420)
        dlg.exec()

    def print_sale(self, sid: int):
        try:
            print_sale_receipt(self.repo.get(sid), self.repo.items(sid))
            QMessageBox.information(self, "?????", "?? ????? ???????? ???????")
        except Exception as exc:
            QMessageBox.warning(self, "???? ???????", str(exc))

    def delete_sale(self, sid: int):
        if QMessageBox.question(self, "?????", "?? ??? ????? ?? ??? ?????? ???? ????? ???????.") == QMessageBox.Yes:
            self.repo.delete(sid)
            self.refresh()
