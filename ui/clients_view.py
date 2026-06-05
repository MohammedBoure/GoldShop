from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from db.repositories import ClientsRepository, PaymentsRepository, SalesRepository
from ui.client_form import ClientForm
from ui.widgets import format_money, item, make_title, row_actions, setup_table


class ClientPaymentDialog(QDialog):
    def __init__(self, client: dict, debts: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"إضافة دفعة - {client['name']}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.client = client
        self.debts = debts
        self.checkboxes: list[tuple[QCheckBox, int, float]] = []

        total_debt = sum(float(row.get("remaining") or 0) for row in debts)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0.01, max(total_debt, 0.01))
        self.amount.setDecimals(2)
        self.amount.setValue(total_debt)
        self.amount.setSingleStep(100)
        self.limit_label = QLabel()
        self.notes = QTextEdit()
        self.notes.setFixedHeight(80)
        self.notes.setPlaceholderText("ملاحظات اختيارية")

        self.table = QTableWidget()
        setup_table(self.table, ["", "رقم الفاتورة", "التاريخ", "الإجمالي", "المتبقي"])
        self.table.setRowCount(len(debts))
        for row_index, sale in enumerate(debts):
            check = QCheckBox()
            check.setChecked(True)
            check.stateChanged.connect(self.update_limit)
            self.checkboxes.append((check, int(sale["sale_id"]), float(sale.get("remaining") or 0)))
            self.table.setCellWidget(row_index, 0, check)
            self.table.setItem(row_index, 1, item(sale["sale_id"]))
            self.table.setItem(row_index, 2, item(sale["date"]))
            self.table.setItem(row_index, 3, item(format_money(sale.get("total"))))
            self.table.setItem(row_index, 4, item(format_money(sale.get("remaining"))))

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("اختر المبيعات لتطبيق الدفعة عليها"))
        layout.addWidget(self.table)
        layout.addWidget(self.limit_label)
        layout.addWidget(QLabel("المبلغ المدفوع"))
        layout.addWidget(self.amount)
        layout.addWidget(QLabel("ملاحظات"))
        layout.addWidget(self.notes)
        layout.addWidget(buttons)
        self.resize(760, 520)
        self.update_limit()

    def selected_debts(self) -> list[tuple[int, float]]:
        return [(sale_id, remaining) for check, sale_id, remaining in self.checkboxes if check.isChecked()]

    def update_limit(self) -> None:
        selected = self.selected_debts()
        max_amount = sum(remaining for _sale_id, remaining in selected) if selected else sum(float(row.get("remaining") or 0) for row in self.debts)
        max_amount = max(max_amount, 0.01)
        self.amount.setMaximum(max_amount)
        if self.amount.value() > max_amount:
            self.amount.setValue(max_amount)
        self.limit_label.setText(f"الحد الأقصى للدفعة: {format_money(max_amount)}")

    def accept(self) -> None:
        if self.amount.value() <= 0:
            QMessageBox.warning(self, "تنبيه", "يجب إدخال مبلغ صحيح")
            return
        super().accept()

    def data(self) -> dict:
        selected = self.selected_debts()
        return {
            "client_id": self.client["client_id"],
            "date": date.today().isoformat(),
            "amount": self.amount.value(),
            "notes": self.notes.toPlainText().strip() or None,
            "sale_ids": [sale_id for sale_id, _remaining in selected],
        }


class ClientsView(QWidget):
    def __init__(self):
        super().__init__()
        self.setLayoutDirection(Qt.RightToLeft)
        self.repo = ClientsRepository()
        self.payments = PaymentsRepository()
        self.sales = SalesRepository()
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث عن الزبائن بالاسم أو الهاتف...")
        self.filter = QComboBox()
        self.filter.addItem("كل الزبائن", "all")
        self.filter.addItem("منتظمين", "regular")
        self.filter.addItem("عليهم ديون", "debt")
        add_btn = QPushButton("إضافة عميل")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_client)

        self.table = QTableWidget()
        setup_table(self.table, ["#", "اسم العميل", "رقم الهاتف", "العنوان", "عميل منتظم", "الكريدي", "الإجراءات"])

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
        layout.addWidget(make_title("الزبائن"))
        layout.addWidget(filters)
        layout.addWidget(self.table, 1)
        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        data = self.repo.all(self.search.text().strip(), self.filter.currentData())
        self.table.setRowCount(len(data))
        for row, client in enumerate(data):
            debt = float(client.get("total_remaining") or 0)
            self.table.setItem(row, 0, item(client["client_id"]))
            self.table.setItem(row, 1, item(client["name"]))
            self.table.setItem(row, 2, item(client.get("phone") or "-"))
            self.table.setItem(row, 3, item(client.get("address") or "-"))
            self.table.setItem(row, 4, item("نعم" if client.get("is_regular") else "لا"))
            self.table.setItem(row, 5, item(format_money(debt)))
            edit = QPushButton("تعديل")
            debts = QPushButton("الديون")
            history = QPushButton("السجل")
            pay = QPushButton("دفعة")
            settle = QPushButton("تسوية")
            delete = QPushButton("حذف")
            delete.setObjectName("DangerButton")
            if debt <= 0:
                pay.setEnabled(False)
                settle.setEnabled(False)
            edit.clicked.connect(lambda _=False, cid=client["client_id"]: self.edit_client(cid))
            debts.clicked.connect(lambda _=False, cid=client["client_id"], name=client["name"]: self.show_debts(cid, name))
            history.clicked.connect(lambda _=False, cid=client["client_id"], name=client["name"]: self.show_history(cid, name))
            pay.clicked.connect(lambda _=False, cid=client["client_id"]: self.add_payment(cid))
            settle.clicked.connect(lambda _=False, cid=client["client_id"], name=client["name"]: self.settle_debts(cid, name))
            delete.clicked.connect(lambda _=False, cid=client["client_id"]: self.delete_client(cid))
            self.table.setCellWidget(row, 6, row_actions(edit, debts, history, pay, settle, delete))
        self.table.resizeColumnsToContents()

    def add_client(self) -> None:
        dlg = ClientForm(parent=self)
        if dlg.exec():
            self.repo.add(dlg.data())
            self.refresh()

    def edit_client(self, cid: int) -> None:
        client = self.repo.get(cid)
        if not client:
            QMessageBox.warning(self, "تنبيه", "العميل غير موجود")
            return
        dlg = ClientForm(client, self)
        if dlg.exec():
            self.repo.update(cid, dlg.data())
            self.refresh()

    def delete_client(self, cid: int) -> None:
        if self.repo.purchase_history(cid):
            QMessageBox.warning(self, "فشل الحذف", "لا يمكن حذف هذا العميل لأنه مرتبط بسجلات مبيعات.")
            return
        if QMessageBox.question(self, "تأكيد", "هل أنت متأكد من رغبتك في حذف هذا العميل؟") == QMessageBox.Yes:
            try:
                self.repo.delete(cid)
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "فشل الحذف", str(exc))

    def show_debts(self, cid: int, name: str) -> None:
        debts = self.repo.debts(cid)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"ديون العميل: {name}")
        dlg.setLayoutDirection(Qt.RightToLeft)
        table = QTableWidget()
        setup_table(table, ["رقم الفاتورة", "التاريخ", "الإجمالي", "المدفوع", "المتبقي", "الإجراءات"])
        table.setRowCount(len(debts))
        for row, sale in enumerate(debts):
            table.setItem(row, 0, item(sale["sale_id"]))
            table.setItem(row, 1, item(sale["date"]))
            table.setItem(row, 2, item(format_money(sale.get("total"))))
            table.setItem(row, 3, item(format_money(sale.get("paid"))))
            table.setItem(row, 4, item(format_money(sale.get("remaining"))))
            details = QPushButton("التفاصيل")
            details.clicked.connect(lambda _=False, sid=sale["sale_id"]: self.show_sale_details(sid))
            table.setCellWidget(row, 5, row_actions(details))
        pay_btn = QPushButton("إضافة دفعة")
        pay_btn.setObjectName("PrimaryButton")
        settle_btn = QPushButton("تسوية كل الديون")
        settle_btn.setObjectName("SuccessButton")
        pay_btn.clicked.connect(lambda: (dlg.accept(), self.add_payment(cid)))
        settle_btn.clicked.connect(lambda: (dlg.accept(), self.settle_debts(cid, name)))
        if not debts:
            pay_btn.setEnabled(False)
            settle_btn.setEnabled(False)
        total = sum(float(row.get("remaining") or 0) for row in debts)
        actions = QHBoxLayout()
        actions.addWidget(pay_btn)
        actions.addWidget(settle_btn)
        actions.addStretch(1)
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel(f"الديون المتبقية: {format_money(total)}"))
        layout.addWidget(table)
        layout.addLayout(actions)
        dlg.resize(880, 480)
        dlg.exec()

    def show_history(self, cid: int, name: str) -> None:
        history = self.repo.purchase_history(cid)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"سجل الشراء: {name}")
        dlg.setLayoutDirection(Qt.RightToLeft)
        table = QTableWidget()
        setup_table(table, ["رقم الفاتورة", "التاريخ", "الإجمالي", "المدفوع", "المتبقي", "النوع", "التفاصيل"])
        table.setRowCount(len(history))
        for row, sale in enumerate(history):
            table.setItem(row, 0, item(sale["sale_id"]))
            table.setItem(row, 1, item(sale["date"]))
            table.setItem(row, 2, item(format_money(sale.get("total"))))
            table.setItem(row, 3, item(format_money(sale.get("paid"))))
            table.setItem(row, 4, item(format_money(sale.get("remaining"))))
            table.setItem(row, 5, item("كريدي" if sale.get("is_credit") else "نقدي"))
            details = QPushButton("عرض")
            details.clicked.connect(lambda _=False, sid=sale["sale_id"]: self.show_sale_details(sid))
            table.setCellWidget(row, 6, row_actions(details))
        layout = QVBoxLayout(dlg)
        layout.addWidget(table)
        dlg.resize(900, 500)
        dlg.exec()

    def show_sale_details(self, sale_id: int) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(f"تفاصيل الفاتورة #{sale_id}")
        dlg.setLayoutDirection(Qt.RightToLeft)
        table = QTableWidget()
        setup_table(table, ["المنتج", "الكمية", "سعر الوحدة", "الخصم", "الإجمالي"])
        rows = self.sales.items(sale_id)
        table.setRowCount(len(rows))
        for row, sale_item in enumerate(rows):
            table.setItem(row, 0, item(sale_item.get("product_name")))
            table.setItem(row, 1, item(sale_item.get("quantity")))
            table.setItem(row, 2, item(format_money(sale_item.get("unit_price"))))
            table.setItem(row, 3, item(format_money(sale_item.get("discount_amount"))))
            table.setItem(row, 4, item(format_money(sale_item.get("total_price"))))
        layout = QVBoxLayout(dlg)
        layout.addWidget(table)
        dlg.resize(760, 420)
        dlg.exec()

    def add_payment(self, cid: int) -> None:
        client = self.repo.get(cid)
        debts = self.repo.debts(cid)
        if not client or not debts:
            QMessageBox.information(self, "الديون", "لا توجد ديون حالية لهذا العميل.")
            return
        dlg = ClientPaymentDialog(client, debts, self)
        if dlg.exec():
            self.payments.add(dlg.data())
            self.refresh()

    def settle_debts(self, cid: int, name: str) -> None:
        total = self.repo.total_debt(cid)
        if total <= 0:
            QMessageBox.information(self, "الديون", "لا توجد ديون لتسويتها.")
            return
        message = f"هل أنت متأكد من تسوية جميع ديون {name}؟\nالمبلغ: {format_money(total)}"
        if QMessageBox.question(self, "تسوية الديون", message) == QMessageBox.Yes:
            self.payments.settle_client_debts(cid)
            self.refresh()
