from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget, QVBoxLayout, QWidget, QLineEdit

from db.repositories import ClientsRepository, PaymentsRepository
from ui.client_form import ClientForm
from ui.payment_form import PaymentForm
from ui.widgets import format_money, item, make_title, row_actions, setup_table


class ClientsView(QWidget):
    def __init__(self):
        super().__init__()
        self.repo = ClientsRepository()
        self.payments = PaymentsRepository()
        self.search = QLineEdit()
        self.search.setPlaceholderText("??? ?? ???? ?? ????...")
        self.filter = QComboBox()
        self.filter.addItem("?? ???????", "all")
        self.filter.addItem("???????", "regular")
        self.filter.addItem("????? ????", "debt")
        add_btn = QPushButton("????? ????")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_client)
        self.table = QTableWidget()
        setup_table(self.table, ["#", "??????", "??????", "???????", "?????", "?????", "?????????"])
        top = QHBoxLayout()
        top.addWidget(self.search)
        top.addWidget(self.filter)
        top.addWidget(add_btn)
        layout = QVBoxLayout(self)
        layout.addWidget(make_title("???????"))
        layout.addLayout(top)
        layout.addWidget(self.table)
        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        data = self.repo.all(self.search.text().strip(), self.filter.currentData())
        self.table.setRowCount(len(data))
        for r, c in enumerate(data):
            self.table.setItem(r, 0, item(c["client_id"]))
            self.table.setItem(r, 1, item(c["name"]))
            self.table.setItem(r, 2, item(c.get("phone") or "-"))
            self.table.setItem(r, 3, item(c.get("address") or "-"))
            self.table.setItem(r, 4, item("???" if c.get("is_regular") else "??"))
            self.table.setItem(r, 5, item(format_money(c.get("total_remaining", 0))))
            edit = QPushButton("?????")
            debts = QPushButton("????")
            pay = QPushButton("????")
            delete = QPushButton("???")
            delete.setObjectName("DangerButton")
            edit.clicked.connect(lambda _=False, cid=c["client_id"]: self.edit_client(cid))
            debts.clicked.connect(lambda _=False, cid=c["client_id"], name=c["name"]: self.show_debts(cid, name))
            pay.clicked.connect(lambda _=False, cid=c["client_id"]: self.add_payment(cid))
            delete.clicked.connect(lambda _=False, cid=c["client_id"]: self.delete_client(cid))
            self.table.setCellWidget(r, 6, row_actions(edit, debts, pay, delete))
        self.table.resizeColumnsToContents()

    def add_client(self):
        dlg = ClientForm(parent=self)
        if dlg.exec():
            data = dlg.data()
            if not data["name"]:
                QMessageBox.warning(self, "?????", "???? ????? ??? ??????")
                return
            self.repo.add(data)
            self.refresh()

    def edit_client(self, cid: int):
        dlg = ClientForm(self.repo.get(cid), self)
        if dlg.exec():
            self.repo.update(cid, dlg.data())
            self.refresh()

    def delete_client(self, cid: int):
        if QMessageBox.question(self, "?????", "?? ??? ????? ?? ??? ???????") == QMessageBox.Yes:
            try:
                self.repo.delete(cid)
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "???? ?????", str(exc))

    def show_debts(self, cid: int, name: str):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"???? {name}")
        table = QTableWidget()
        setup_table(table, ["????????", "???????", "????????", "???????", "???????"])
        debts = self.repo.debts(cid)
        table.setRowCount(len(debts))
        for r, s in enumerate(debts):
            table.setItem(r, 0, item(s["sale_id"]))
            table.setItem(r, 1, item(s["date"]))
            table.setItem(r, 2, item(format_money(s["total"])))
            table.setItem(r, 3, item(format_money(s["paid"])))
            table.setItem(r, 4, item(format_money(s["remaining"])))
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel(f"?????? ???????? ????????: {len(debts)}"))
        layout.addWidget(table)
        dlg.resize(760, 420)
        dlg.exec()

    def add_payment(self, cid: int):
        dlg = PaymentForm({"client_id": cid}, self)
        if dlg.exec():
            self.payments.add(dlg.data())
            self.refresh()
