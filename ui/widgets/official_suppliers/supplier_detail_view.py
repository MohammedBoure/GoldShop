from __future__ import annotations

from typing import Any, Dict, Optional

import qtawesome as qta
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QLineEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ui.touch_design import apply_touch_input_defaults, apply_touch_table_defaults

from .helpers import (
    fmt_date,
    fmt_money,
    fmt_unit,
    fmt_weight,
    make_action_button,
    operation_label,
    value_label,
)
from .operation_dialog import OfficialOperationDialog


class OfficialSupplierDetailView(QWidget):
    def __init__(self, manager, current_user: Optional[dict] = None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.current_user = current_user or {}
        self.current_supplier: Dict[str, Any] = {}
        self._init_ui()
        self._connect_signals()
        self._render_supplier_details()
        self._update_actions()

    def _service(self):
        return self.manager.official_suppliers

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self._build_identity_panel())
        layout.addLayout(self._build_actions())

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_operations_tab(), qta.icon("fa5s.list"), "Operations")
        self.tabs.addTab(self._build_summary_tab(), qta.icon("fa5s.chart-pie"), "Synthese")
        layout.addWidget(self.tabs, 1)

    def _build_identity_panel(self):
        identity = QFrame()
        identity.setObjectName("officialPanel")
        identity_layout = QGridLayout(identity)
        identity_layout.setContentsMargins(14, 12, 14, 12)
        identity_layout.setHorizontalSpacing(12)
        identity_layout.setVerticalSpacing(8)

        self.lbl_supplier_name = QLabel("Selectionner un fournisseur officiel")
        self.lbl_supplier_name.setObjectName("metricValue")
        self.lbl_supplier_code = value_label("Code: -")
        self.lbl_supplier_phone = value_label("Telephone: -")
        self.lbl_supplier_tax = value_label("NIF: -")
        self.lbl_supplier_link = value_label("Fournisseur interne: -")

        identity_layout.addWidget(self.lbl_supplier_name, 0, 0, 1, 3)
        identity_layout.addWidget(self.lbl_supplier_code, 1, 0)
        identity_layout.addWidget(self.lbl_supplier_phone, 1, 1)
        identity_layout.addWidget(self.lbl_supplier_tax, 1, 2)
        identity_layout.addWidget(self.lbl_supplier_link, 2, 0, 1, 3)
        return identity

    def _build_actions(self):
        actions = QHBoxLayout()
        self.btn_incoming = make_action_button(
            "Entree",
            "fa5s.arrow-down",
            "official_supplier_operation_create",
            primary=True,
        )
        self.btn_outgoing = make_action_button("Sortie", "fa5s.arrow-up", "official_supplier_operation_create")
        self.btn_edit_operation = make_action_button(
            "Modifier operation",
            "fa5s.pen",
            "official_supplier_operation_update",
        )
        self.btn_delete_operation = make_action_button("Supprimer", "fa5s.trash", "official_supplier_operation_delete")
        self.btn_import = make_action_button("Importer Excel", "fa5s.file-excel", "official_supplier_import")
        for button in (
            self.btn_incoming,
            self.btn_outgoing,
            self.btn_edit_operation,
            self.btn_delete_operation,
            self.btn_import,
        ):
            actions.addWidget(button)
        actions.addStretch()
        return actions

    def _build_operations_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)

        filters = QFrame()
        filters.setObjectName("officialPanel")
        filter_layout = QHBoxLayout(filters)
        filter_layout.setContentsMargins(10, 10, 10, 10)
        filter_layout.setSpacing(8)
        self.operation_type_filter = QComboBox()
        self.operation_type_filter.addItem("Toutes", None)
        self.operation_type_filter.addItem("Entrees", "INCOMING")
        self.operation_type_filter.addItem("Sorties", "OUTGOING")
        self.operation_search = QLineEdit()
        self.operation_search.setPlaceholderText("Document ou observation...")
        self.operation_start = QDateEdit(QDate.currentDate().addMonths(-1))
        self.operation_end = QDateEdit(QDate.currentDate())
        for widget in (
            self.operation_type_filter,
            self.operation_search,
            self.operation_start,
            self.operation_end,
        ):
            apply_touch_input_defaults(widget)
        for date_widget in (self.operation_start, self.operation_end):
            date_widget.setCalendarPopup(True)
        filter_layout.addWidget(QLabel("Type"))
        filter_layout.addWidget(self.operation_type_filter)
        filter_layout.addWidget(QLabel("Du"))
        filter_layout.addWidget(self.operation_start)
        filter_layout.addWidget(QLabel("Au"))
        filter_layout.addWidget(self.operation_end)
        filter_layout.addWidget(self.operation_search, 1)
        layout.addWidget(filters)

        self.operations_table = QTableWidget(0, 10)
        self.operations_table.setHorizontalHeaderLabels([
            "ID",
            "Date",
            "Type",
            "Poids",
            "Montant",
            "Prix/g",
            "Metal",
            "Document",
            "Observation",
            "Source",
        ])
        self.operations_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.operations_table.setColumnHidden(0, True)
        self.operations_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.operations_table.horizontalHeader().setSectionResizeMode(8, QHeaderView.Stretch)
        apply_touch_table_defaults(self.operations_table)
        layout.addWidget(self.operations_table, 1)
        return page

    def _build_summary_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._build_metric_panel())
        layout.addLayout(self._build_summary_filters())

        self.summary_table = QTableWidget(0, 8)
        self.summary_table.setHorizontalHeaderLabels([
            "Fournisseur",
            "Annee",
            "Mois",
            "Entrees",
            "Sorties",
            "Diff poids",
            "Montant entree",
            "Montant sortie",
        ])
        self.summary_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.summary_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.summary_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        apply_touch_table_defaults(self.summary_table)
        layout.addWidget(self.summary_table, 1)
        return page

    def _build_metric_panel(self):
        metrics = QFrame()
        metrics.setObjectName("officialPanel")
        metric_layout = QGridLayout(metrics)
        metric_layout.setContentsMargins(12, 12, 12, 12)
        metric_layout.setHorizontalSpacing(14)
        metric_layout.setVerticalSpacing(8)
        self.lbl_total_in = self._metric("Entrees", "0.000 g")
        self.lbl_total_out = self._metric("Sorties", "0.000 g")
        self.lbl_total_net = self._metric("Difference", "0.000 g")
        self.lbl_total_money = self._metric("Montant net", "0.00 DA")
        for index, widget in enumerate((
            self.lbl_total_in,
            self.lbl_total_out,
            self.lbl_total_net,
            self.lbl_total_money,
        )):
            metric_layout.addWidget(widget, 0, index)
        return metrics

    def _build_summary_filters(self):
        filters = QHBoxLayout()
        self.summary_year = QSpinBox()
        self.summary_year.setRange(2000, 2100)
        self.summary_year.setValue(QDate.currentDate().year())
        self.summary_month = QComboBox()
        self.summary_month.addItem("Tous les mois", None)
        for number, label in enumerate(
            [
                "Janvier",
                "Fevrier",
                "Mars",
                "Avril",
                "Mai",
                "Juin",
                "Juillet",
                "Aout",
                "Septembre",
                "Octobre",
                "Novembre",
                "Decembre",
            ],
            start=1,
        ):
            self.summary_month.addItem(label, number)
        self.btn_summary_refresh = make_action_button(
            "Recalculer",
            "fa5s.calculator",
            "official_supplier_summary",
        )
        for widget in (self.summary_year, self.summary_month):
            apply_touch_input_defaults(widget)
        filters.addWidget(QLabel("Annee"))
        filters.addWidget(self.summary_year)
        filters.addWidget(QLabel("Mois"))
        filters.addWidget(self.summary_month)
        filters.addWidget(self.btn_summary_refresh)
        filters.addStretch()
        return filters

    @staticmethod
    def _metric(caption, value):
        frame = QFrame()
        frame.setObjectName("officialPanel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 8, 10, 8)
        label = QLabel(caption)
        label.setObjectName("metricCaption")
        number = QLabel(value)
        number.setObjectName("metricValue")
        frame.value_label = number
        layout.addWidget(label)
        layout.addWidget(number)
        return frame

    def _connect_signals(self):
        self.btn_incoming.clicked.connect(lambda: self.new_operation("INCOMING"))
        self.btn_outgoing.clicked.connect(lambda: self.new_operation("OUTGOING"))
        self.btn_edit_operation.clicked.connect(self.edit_operation)
        self.btn_delete_operation.clicked.connect(self.delete_operation)
        self.btn_import.clicked.connect(self.import_excel)
        self.btn_summary_refresh.clicked.connect(self.refresh_summary)
        self.operations_table.itemSelectionChanged.connect(self._update_actions)
        self.operation_type_filter.currentIndexChanged.connect(lambda _index: self.load_operations())
        self.operation_search.textChanged.connect(lambda _text: self.load_operations())
        self.operation_start.dateChanged.connect(lambda _date: self.load_operations())
        self.operation_end.dateChanged.connect(lambda _date: self.load_operations())

    def set_supplier(self, supplier: Optional[Dict[str, Any]]):
        self.current_supplier = dict(supplier or {})
        self._render_supplier_details()
        self.load_operations()
        self.refresh_summary()
        self._update_actions()

    def _render_supplier_details(self):
        supplier = self.current_supplier or {}
        if not supplier:
            self.lbl_supplier_name.setText("Selectionner un fournisseur officiel")
            self.lbl_supplier_code.setText("Code: -")
            self.lbl_supplier_phone.setText("Telephone: -")
            self.lbl_supplier_tax.setText("NIF: -")
            self.lbl_supplier_link.setText("Fournisseur interne: -")
            return
        self.lbl_supplier_name.setText(str(supplier.get("name") or ""))
        self.lbl_supplier_code.setText(f"Code: {supplier.get('official_code') or '-'}")
        self.lbl_supplier_phone.setText(f"Telephone: {supplier.get('phone') or '-'}")
        self.lbl_supplier_tax.setText(f"NIF: {supplier.get('tax_identifier') or '-'}")
        linked = supplier.get("linked_supplier_name") or (
            f"#{supplier.get('supplier_id')}" if supplier.get("supplier_id") else "-"
        )
        self.lbl_supplier_link.setText(f"Fournisseur interne: {linked}")

    def load_operations(self):
        supplier_id = self.current_supplier.get("id")
        self.operations_table.setRowCount(0)
        if not supplier_id:
            self._update_actions()
            return
        rows = self._service().list_operations(
            official_supplier_id=supplier_id,
            operation_type=self.operation_type_filter.currentData(),
            start_date=self.operation_start.date().toString("yyyy-MM-dd"),
            end_date=self.operation_end.date().toString("yyyy-MM-dd"),
            search_text=self.operation_search.text(),
            limit=500,
            offset=0,
        )
        for operation in rows:
            self._append_operation_row(operation)
        self._update_actions()

    def _append_operation_row(self, operation):
        row = self.operations_table.rowCount()
        self.operations_table.insertRow(row)
        values = [
            operation.get("id"),
            fmt_date(operation.get("operation_date")),
            operation_label(operation.get("operation_type")),
            fmt_weight(operation.get("weight_g")),
            fmt_money(operation.get("amount_da")),
            fmt_unit(operation.get("unit_price_per_gram")),
            operation.get("metal_type_name") or "-",
            operation.get("document_number") or "",
            operation.get("description") or "",
            operation.get("source_kind") or "",
        ]
        bg = QColor("#eafaf1") if operation.get("operation_type") == "INCOMING" else QColor("#fff1f0")
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setData(Qt.UserRole, operation)
            item.setBackground(bg)
            self.operations_table.setItem(row, column, item)

    def refresh_summary(self):
        supplier_id = self.current_supplier.get("id")
        totals = {}
        rows = []
        if supplier_id:
            totals = self._service().get_totals(supplier_id) or {}
            rows = self._service().get_monthly_summary(
                year=self.summary_year.value(),
                month=self.summary_month.currentData(),
                official_supplier_id=supplier_id,
            )
        self.lbl_total_in.value_label.setText(fmt_weight(totals.get("incoming_weight_g")))
        self.lbl_total_out.value_label.setText(fmt_weight(totals.get("outgoing_weight_g")))
        self.lbl_total_net.value_label.setText(fmt_weight(totals.get("net_weight_g")))
        self.lbl_total_money.value_label.setText(fmt_money(totals.get("net_amount_da")))
        self._populate_summary_table(rows)

    def _populate_summary_table(self, rows):
        self.summary_table.setRowCount(0)
        for summary in rows:
            row = self.summary_table.rowCount()
            self.summary_table.insertRow(row)
            values = [
                summary.get("official_supplier_name") or "",
                summary.get("summary_year") or "",
                summary.get("summary_month") or "",
                fmt_weight(summary.get("incoming_weight_g")),
                fmt_weight(summary.get("outgoing_weight_g")),
                fmt_weight(summary.get("net_weight_g")),
                fmt_money(summary.get("incoming_amount_da")),
                fmt_money(summary.get("outgoing_amount_da")),
            ]
            for column, value in enumerate(values):
                self.summary_table.setItem(row, column, QTableWidgetItem(str(value)))

    def selected_operation(self):
        row = self.operations_table.currentRow()
        if row < 0:
            return None
        item = self.operations_table.item(row, 0)
        data = item.data(Qt.UserRole) if item else None
        return data if isinstance(data, dict) else None

    def new_operation(self, operation_type):
        supplier = self.current_supplier
        if not supplier:
            QMessageBox.warning(self, "Fournisseurs officiels", "Veuillez selectionner un fournisseur.")
            return
        dialog = OfficialOperationDialog(
            self.manager,
            supplier,
            operation_type=operation_type,
            current_user=self.current_user,
            parent=self,
        )
        if dialog.exec() == QDialog.Accepted:
            self.load_operations()
            self.refresh_summary()

    def edit_operation(self):
        supplier = self.current_supplier
        operation = self.selected_operation()
        if not supplier or not operation:
            return
        dialog = OfficialOperationDialog(
            self.manager,
            supplier,
            operation=operation,
            current_user=self.current_user,
            parent=self,
        )
        if dialog.exec() == QDialog.Accepted:
            self.load_operations()
            self.refresh_summary()

    def delete_operation(self):
        operation = self.selected_operation()
        if not operation:
            return
        reply = QMessageBox.question(
            self,
            "Fournisseurs officiels",
            "Supprimer cette operation officielle ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        if not self._service().delete_operation(int(operation.get("id"))):
            QMessageBox.critical(self, "Fournisseurs officiels", "Impossible de supprimer l'operation.")
            return
        self.load_operations()
        self.refresh_summary()

    def import_excel(self):
        supplier = self.current_supplier
        if not supplier:
            QMessageBox.warning(self, "Fournisseurs officiels", "Veuillez selectionner un fournisseur.")
            return
        file_path, _filter = QFileDialog.getOpenFileName(
            self,
            "Importer registre officiel",
            "",
            "Excel (*.xls *.xlsx);;Tous les fichiers (*.*)",
        )
        if not file_path:
            return
        try:
            result = self._service().import_ps_workbook(
                file_path,
                official_supplier_id=int(supplier.get("id")),
                user_id=self.current_user.get("id"),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Import Excel", f"Import impossible:\n{exc}")
            return
        QMessageBox.information(
            self,
            "Import Excel",
            f"Lignes importees: {result.get('imported', 0)}\nLignes ignorees: {result.get('skipped', 0)}",
        )
        self.load_operations()
        self.refresh_summary()

    def _update_actions(self):
        has_supplier = bool(self.current_supplier)
        has_operation = bool(self.selected_operation())
        for button in (self.btn_incoming, self.btn_outgoing, self.btn_import):
            button.setEnabled(has_supplier)
        self.btn_edit_operation.setEnabled(has_operation)
        self.btn_delete_operation.setEnabled(has_operation)
