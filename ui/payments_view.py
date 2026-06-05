from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDateEdit, QHBoxLayout, QMessageBox, QPushButton, QTableWidget, QVBoxLayout, QWidget

from db.repositories import PaymentsRepository
from ui.payment_form import PaymentForm
from ui.widgets import format_money, item, make_title, row_actions, setup_table


class PaymentsView(QWidget):
    def __init__(self):
        super().__init__()
        self.repo = PaymentsRepository()
        self.start = QDateEdit(QDate.currentDate().addDays(-30))
        self.end = QDateEdit(QDate.currentDate())
        for w in [self.start, self.end]:
            w.setCalendarPopup(True)
        add_btn = QPushButton("????? ????")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_payment)
        self.table = QTableWidget()
        setup_table(self.table, ["#", "??????", "???????", "??????", "???????", "?????????"])
        top = QHBoxLayout()
        top.addWidget(self.start)
        top.addWidget(self.end)
        top.addWidget(add_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(make_title("?????????"))
        layout.addLayout(top)
        layout.addWidget(self.table)
        self.start.dateChanged.connect(self.refresh)
        self.end.dateChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        data = self.repo.all(self.start.date().toString("yyyy-MM-dd"), self.end.date().toString("yyyy-MM-dd"))
        self.table.setRowCount(len(data))
        for r, p in enumerate(data):
            self.table.setItem(r, 0, item(p["payment_id"]))
            self.table.setItem(r, 1, item(p["client_name"]))
            self.table.setItem(r, 2, item(p["date"]))
            self.table.setItem(r, 3, item(format_money(p["amount"])))
            self.table.setItem(r, 4, item(p.get("notes") or "-"))
            edit = QPushButton("?????")
            delete = QPushButton("???")
            delete.setObjectName("DangerButton")
            edit.clicked.connect(lambda _=False, pid=p["payment_id"]: self.edit_payment(pid))
            delete.clicked.connect(lambda _=False, pid=p["payment_id"]: self.delete_payment(pid))
            self.table.setCellWidget(r, 5, row_actions(edit, delete))
        self.table.resizeColumnsToContents()

    def add_payment(self):
        if PaymentForm(parent=self).exec():
            self.repo.add(self.sender().parent().data() if False else PaymentForm)

    def edit_payment(self, pid: int):
        dlg = PaymentForm(self.repo.get(pid), self)
        if dlg.exec():
            self.repo.update(pid, dlg.data())
            self.refresh()

    def delete_payment(self, pid: int):
        if QMessageBox.question(self, "?????", "?? ??? ????? ?? ??? ???????") == QMessageBox.Yes:
            self.repo.delete(pid)
            self.refresh()

    def add_payment(self):
        dlg = PaymentForm(parent=self)
        if dlg.exec():
            self.repo.add(dlg.data())
            self.refresh()
