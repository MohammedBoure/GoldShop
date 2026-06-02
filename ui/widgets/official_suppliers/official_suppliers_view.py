from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, Optional

import qtawesome as qta
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.deferred_loading import defer_initial_load
from ui.dialogs.supplier_selection import SupplierSelectionDialog
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.partners.supplier_touch_helpers import wrap_supplier_numpad


def _as_float(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _fmt_weight(value) -> str:
    return f"{_as_float(value):,.3f} g"


def _fmt_money(value) -> str:
    return f"{_as_float(value):,.2f} DA"


def _fmt_unit(value) -> str:
    return f"{_as_float(value):,.2f} DA/g"


def _fmt_date(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    return text[:10] if len(text) >= 10 else text


def _operation_label(value) -> str:
    return "Entree" if str(value or "").upper() == "INCOMING" else "Sortie"


class OfficialSupplierEditorDialog(QDialog):
    def __init__(self, manager, supplier: Optional[Dict[str, Any]] = None, current_user: Optional[dict] = None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.service = manager.official_suppliers
        self.supplier = dict(supplier or {})
        self.current_user = current_user or {}
        self.result_id = self.supplier.get("id")
        self.linked_supplier_id = self.supplier.get("supplier_id")
        self.setWindowTitle("Fournisseur officiel")
        self.setMinimumSize(720, 560)
        self._resize_for_touch_screen()
        self._init_ui()
        self._populate()

    def _resize_for_touch_screen(self):
        screen = QApplication.primaryScreen()
        if not screen:
            self.resize(760, 600)
            return
        available = screen.availableGeometry()
        self.resize(
            min(max(760, int(available.width() * 0.62)), available.width() - 40),
            min(max(600, int(available.height() * 0.72)), available.height() - 60),
        )

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Fiche fournisseur officiel")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        self.name_edit = QLineEdit()
        self.code_edit = QLineEdit()
        self.phone_edit = QLineEdit()
        self.tax_edit = QLineEdit()
        self.register_edit = QLineEdit()
        self.address_edit = QTextEdit()
        self.address_edit.setMaximumHeight(90)
        self.notes_edit = QTextEdit()
        self.notes_edit.setMaximumHeight(90)
        self.active_check = QCheckBox("Actif")
        self.active_check.setChecked(True)

        for widget in (
            self.name_edit,
            self.code_edit,
            self.phone_edit,
            self.tax_edit,
            self.register_edit,
            self.address_edit,
            self.notes_edit,
        ):
            apply_touch_input_defaults(widget)

        supplier_row = QHBoxLayout()
        self.linked_supplier_display = QLineEdit()
        self.linked_supplier_display.setReadOnly(True)
        self.linked_supplier_display.setPlaceholderText("Aucun fournisseur interne lie")
        apply_touch_input_defaults(self.linked_supplier_display)
        self.btn_select_supplier = QPushButton("Lier")
        self.btn_select_supplier.setIcon(qta.icon("fa5s.truck", color="#0f8f83"))
        apply_touch_button_defaults(self.btn_select_supplier)
        self.btn_select_supplier.clicked.connect(self._select_supplier)
        self.btn_clear_supplier = QPushButton("Retirer")
        self.btn_clear_supplier.setIcon(qta.icon("fa5s.unlink", color="#7b8794"))
        apply_touch_button_defaults(self.btn_clear_supplier)
        self.btn_clear_supplier.clicked.connect(self._clear_supplier)
        supplier_row.addWidget(self.linked_supplier_display, 1)
        supplier_row.addWidget(self.btn_select_supplier)
        supplier_row.addWidget(self.btn_clear_supplier)
        supplier_widget = QWidget()
        supplier_widget.setLayout(supplier_row)

        form.addRow("Nom officiel:", self.name_edit)
        form.addRow("Code officiel:", self.code_edit)
        form.addRow("Fournisseur interne:", supplier_widget)
        form.addRow("Telephone:", self.phone_edit)
        form.addRow("NIF / Taxe:", self.tax_edit)
        form.addRow("Registre:", self.register_edit)
        form.addRow("Adresse:", self.address_edit)
        form.addRow("Notes:", self.notes_edit)
        form.addRow("", self.active_check)
        layout.addLayout(form, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        save_button = buttons.button(QDialogButtonBox.Save)
        cancel_button = buttons.button(QDialogButtonBox.Cancel)
        save_button.setText("Enregistrer")
        cancel_button.setText("Annuler")
        apply_touch_button_defaults(save_button, primary=True)
        apply_touch_button_defaults(cancel_button)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _populate(self):
        supplier = self.supplier
        self.name_edit.setText(str(supplier.get("name") or ""))
        self.code_edit.setText(str(supplier.get("official_code") or ""))
        self.phone_edit.setText(str(supplier.get("phone") or ""))
        self.tax_edit.setText(str(supplier.get("tax_identifier") or ""))
        self.register_edit.setText(str(supplier.get("register_number") or ""))
        self.address_edit.setPlainText(str(supplier.get("address") or ""))
        self.notes_edit.setPlainText(str(supplier.get("notes") or ""))
        self.active_check.setChecked(bool(supplier.get("is_active", True)))
        self._refresh_linked_supplier_label()

    def _select_supplier(self):
        dialog = SupplierSelectionDialog(self.manager, self)
        if dialog.exec() != QDialog.Accepted:
            return
        supplier_id = dialog.get_selected_supplier_id()
        if supplier_id:
            self.linked_supplier_id = int(supplier_id)
            self._refresh_linked_supplier_label()

    def _clear_supplier(self):
        self.linked_supplier_id = None
        self._refresh_linked_supplier_label()

    def _refresh_linked_supplier_label(self):
        if not self.linked_supplier_id:
            self.linked_supplier_display.clear()
            return
        label = f"Fournisseur #{self.linked_supplier_id}"
        try:
            for supplier in self.manager.suppliers.get_all_suppliers():
                if int(supplier.get("id") or 0) == int(self.linked_supplier_id):
                    label = supplier.get("name") or label
                    break
        except Exception:
            pass
        self.linked_supplier_display.setText(label)

    def _payload(self):
        return {
            "name": self.name_edit.text().strip(),
            "supplier_id": self.linked_supplier_id,
            "official_code": self.code_edit.text().strip() or None,
            "phone": self.phone_edit.text().strip() or None,
            "tax_identifier": self.tax_edit.text().strip() or None,
            "register_number": self.register_edit.text().strip() or None,
            "address": self.address_edit.toPlainText().strip() or None,
            "notes": self.notes_edit.toPlainText().strip() or None,
            "is_active": self.active_check.isChecked(),
            "user_id": self.current_user.get("id"),
        }

    def _save(self):
        payload = self._payload()
        if not payload["name"]:
            QMessageBox.warning(self, "Fournisseur officiel", "Veuillez saisir le nom officiel.")
            return
        if self.result_id:
            payload.pop("user_id", None)
            ok = self.service.update_official_supplier(int(self.result_id), **payload)
            if not ok:
                QMessageBox.critical(self, "Fournisseur officiel", "Impossible de modifier le fournisseur.")
                return
        else:
            self.result_id = self.service.create_official_supplier(**payload)
            if not self.result_id:
                QMessageBox.critical(self, "Fournisseur officiel", "Impossible de creer le fournisseur.")
                return
        self.accept()


class OfficialOperationDialog(QDialog):
    def __init__(
        self,
        manager,
        official_supplier: Dict[str, Any],
        operation: Optional[Dict[str, Any]] = None,
        operation_type: Optional[str] = None,
        current_user: Optional[dict] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.manager = manager
        self.service = manager.official_suppliers
        self.official_supplier = dict(official_supplier or {})
        self.operation = dict(operation or {})
        self.current_user = current_user or {}
        self.fixed_operation_type = operation_type
        self.result_id = self.operation.get("id")
        self.setWindowTitle("Operation officielle")
        self.setMinimumSize(780, 600)
        self._resize_for_touch_screen()
        self._init_ui()
        self._load_metals()
        self._populate()

    def _resize_for_touch_screen(self):
        screen = QApplication.primaryScreen()
        if not screen:
            self.resize(820, 640)
            return
        available = screen.availableGeometry()
        self.resize(
            min(max(820, int(available.width() * 0.66)), available.width() - 40),
            min(max(640, int(available.height() * 0.76)), available.height() - 60),
        )

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel(f"Operation officielle - {self.official_supplier.get('name') or ''}")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        self.type_combo = QComboBox()
        self.type_combo.addItem("Entree officielle", "INCOMING")
        self.type_combo.addItem("Sortie officielle", "OUTGOING")
        if self.fixed_operation_type:
            self.type_combo.setEnabled(False)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.metal_combo = QComboBox()
        self.weight_spin = self._double_spin(" g", decimals=3)
        self.amount_spin = self._double_spin(" DA", decimals=2, maximum=999999999999)
        self.document_edit = QLineEdit()
        self.description_edit = QLineEdit()
        self.source_combo = QComboBox()
        self.source_combo.addItem("Manuel", "MANUAL")
        self.source_combo.addItem("Import Excel", "IMPORT")
        self.source_combo.addItem("Vente", "SALE")
        self.source_combo.addItem("Ajustement", "ADJUSTMENT")
        self.notes_edit = QTextEdit()
        self.notes_edit.setMaximumHeight(100)

        for widget in (
            self.type_combo,
            self.date_edit,
            self.metal_combo,
            self.weight_spin,
            self.amount_spin,
            self.document_edit,
            self.description_edit,
            self.source_combo,
            self.notes_edit,
        ):
            apply_touch_input_defaults(widget)

        form.addRow("Type:", self.type_combo)
        form.addRow("Date:", self.date_edit)
        form.addRow("Titre / metal:", self.metal_combo)
        form.addRow("Poids:", wrap_supplier_numpad(self, self.weight_spin, "Poids officiel"))
        form.addRow("Montant:", wrap_supplier_numpad(self, self.amount_spin, "Montant officiel"))
        form.addRow("Document:", self.document_edit)
        form.addRow("Observation:", self.description_edit)
        form.addRow("Source:", self.source_combo)
        form.addRow("Notes:", self.notes_edit)
        layout.addLayout(form, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        save_button = buttons.button(QDialogButtonBox.Save)
        cancel_button = buttons.button(QDialogButtonBox.Cancel)
        save_button.setText("Enregistrer")
        cancel_button.setText("Annuler")
        apply_touch_button_defaults(save_button, primary=True)
        apply_touch_button_defaults(cancel_button)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _double_spin(suffix="", decimals=2, maximum=9999999):
        spin = QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(0, maximum)
        spin.setSingleStep(0.1 if decimals else 1)
        spin.setSuffix(suffix)
        return spin

    def _load_metals(self):
        self.metal_combo.clear()
        self.metal_combo.addItem("Non precise", None)
        try:
            for metal in self.manager.metal_types.get_all_metal_types():
                label = f"{metal.get('name')} - {metal.get('purity_value')}/1000"
                self.metal_combo.addItem(label, metal.get("id"))
        except Exception:
            pass

    def _populate(self):
        operation = self.operation
        op_type = self.fixed_operation_type or operation.get("operation_type") or "INCOMING"
        self._set_combo_value(self.type_combo, op_type)
        date_text = _fmt_date(operation.get("operation_date"))
        if date_text:
            qdate = QDate.fromString(date_text, "yyyy-MM-dd")
            if qdate.isValid():
                self.date_edit.setDate(qdate)
        self._set_combo_value(self.metal_combo, operation.get("metal_type_id"))
        self.weight_spin.setValue(_as_float(operation.get("weight_g")))
        self.amount_spin.setValue(_as_float(operation.get("amount_da")))
        self.document_edit.setText(str(operation.get("document_number") or ""))
        self.description_edit.setText(str(operation.get("description") or ""))
        self._set_combo_value(self.source_combo, operation.get("source_kind") or "MANUAL")
        self.notes_edit.setPlainText(str(operation.get("notes") or ""))

    @staticmethod
    def _set_combo_value(combo: QComboBox, value):
        for index in range(combo.count()):
            if combo.itemData(index) == value:
                combo.setCurrentIndex(index)
                return
            if str(combo.itemData(index)) == str(value):
                combo.setCurrentIndex(index)
                return

    def _save(self):
        if self.weight_spin.value() <= 0 and self.amount_spin.value() <= 0:
            QMessageBox.warning(self, "Operation officielle", "Veuillez saisir un poids ou un montant.")
            return
        payload = {
            "official_supplier_id": int(self.official_supplier.get("id") or 0),
            "operation_type": self.type_combo.currentData(),
            "weight_g": self.weight_spin.value(),
            "amount_da": self.amount_spin.value(),
            "operation_date": self.date_edit.date().toString("yyyy-MM-dd"),
            "metal_type_id": self.metal_combo.currentData(),
            "document_number": self.document_edit.text().strip() or None,
            "description": self.description_edit.text().strip() or None,
            "notes": self.notes_edit.toPlainText().strip() or None,
            "source_kind": self.source_combo.currentData(),
            "user_id": self.current_user.get("id"),
        }
        if self.result_id:
            payload.pop("user_id", None)
            ok = self.service.update_operation(int(self.result_id), **payload)
            if not ok:
                QMessageBox.critical(self, "Operation officielle", "Impossible de modifier l'operation.")
                return
        else:
            self.result_id = self.service.record_operation(**payload)
            if not self.result_id:
                QMessageBox.critical(self, "Operation officielle", "Impossible de creer l'operation.")
                return
        self.accept()


class OfficialSuppliersView(QWidget):
    def __init__(self, manager, current_user: Optional[dict] = None):
        super().__init__()
        self.manager = manager
        self.current_user = current_user or {}
        self.current_supplier: Dict[str, Any] = {}
        self._init_ui()
        defer_initial_load(self, self.refresh_data)

    def _service(self):
        return self.manager.official_suppliers

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        self.setStyleSheet(
            """
            QFrame#officialPanel {
                background: #ffffff;
                border: 1px solid #d6dee6;
                border-radius: 8px;
            }
            QLabel#metricValue {
                font-size: 20px;
                font-weight: 800;
                color: #24313f;
            }
            QLabel#metricCaption {
                color: #607080;
                font-size: 12px;
                font-weight: 700;
            }
            """
        )

        header = QHBoxLayout()
        title = QLabel("Fournisseurs officiels")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch()
        self.btn_refresh = self._button("Actualiser", "fa5s.sync-alt", "official_supplier_view")
        self.btn_new_supplier = self._button("Nouveau fournisseur", "fa5s.plus-circle", "official_supplier_create", primary=True)
        self.btn_edit_supplier = self._button("Modifier", "fa5s.edit", "official_supplier_update")
        header.addWidget(self.btn_refresh)
        header.addWidget(self.btn_new_supplier)
        header.addWidget(self.btn_edit_supplier)
        layout.addLayout(header)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self._build_supplier_panel())
        self.splitter.addWidget(self._build_detail_panel())
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([390, 920])
        layout.addWidget(self.splitter, 1)

        self._connect_signals()
        self._update_actions()

    def _build_supplier_panel(self):
        panel = QFrame()
        panel.setObjectName("officialPanel")
        panel.setMinimumWidth(330)
        panel.setMaximumWidth(460)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.supplier_search = QLineEdit()
        self.supplier_search.setPlaceholderText("Rechercher fournisseur, code, NIF...")
        self.supplier_status = QComboBox()
        self.supplier_status.addItem("Actifs", True)
        self.supplier_status.addItem("Tous", False)
        for widget in (self.supplier_search, self.supplier_status):
            apply_touch_input_defaults(widget)
        layout.addWidget(self.supplier_search)
        layout.addWidget(self.supplier_status)

        self.suppliers_table = QTableWidget(0, 4)
        self.suppliers_table.setHorizontalHeaderLabels(["ID", "Nom", "Code", "Etat"])
        self.suppliers_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.suppliers_table.setColumnHidden(0, True)
        self.suppliers_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.suppliers_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.suppliers_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        apply_touch_table_defaults(self.suppliers_table)
        layout.addWidget(self.suppliers_table, 1)
        return panel

    def _build_detail_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        identity = QFrame()
        identity.setObjectName("officialPanel")
        identity_layout = QGridLayout(identity)
        identity_layout.setContentsMargins(14, 12, 14, 12)
        identity_layout.setHorizontalSpacing(12)
        identity_layout.setVerticalSpacing(8)
        self.lbl_supplier_name = QLabel("Selectionner un fournisseur officiel")
        self.lbl_supplier_name.setObjectName("metricValue")
        self.lbl_supplier_code = QLabel("Code: -")
        self.lbl_supplier_phone = QLabel("Telephone: -")
        self.lbl_supplier_tax = QLabel("NIF: -")
        self.lbl_supplier_link = QLabel("Fournisseur interne: -")
        for label in (
            self.lbl_supplier_code,
            self.lbl_supplier_phone,
            self.lbl_supplier_tax,
            self.lbl_supplier_link,
        ):
            label.setWordWrap(True)
        identity_layout.addWidget(self.lbl_supplier_name, 0, 0, 1, 3)
        identity_layout.addWidget(self.lbl_supplier_code, 1, 0)
        identity_layout.addWidget(self.lbl_supplier_phone, 1, 1)
        identity_layout.addWidget(self.lbl_supplier_tax, 1, 2)
        identity_layout.addWidget(self.lbl_supplier_link, 2, 0, 1, 3)
        layout.addWidget(identity)

        actions = QHBoxLayout()
        self.btn_incoming = self._button("Entree", "fa5s.arrow-down", "official_supplier_operation_create", primary=True)
        self.btn_outgoing = self._button("Sortie", "fa5s.arrow-up", "official_supplier_operation_create")
        self.btn_edit_operation = self._button("Modifier operation", "fa5s.pen", "official_supplier_operation_update")
        self.btn_delete_operation = self._button("Supprimer", "fa5s.trash", "official_supplier_operation_delete")
        self.btn_import = self._button("Importer Excel", "fa5s.file-excel", "official_supplier_import")
        for button in (
            self.btn_incoming,
            self.btn_outgoing,
            self.btn_edit_operation,
            self.btn_delete_operation,
            self.btn_import,
        ):
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_operations_tab(), qta.icon("fa5s.list"), "Operations")
        self.tabs.addTab(self._build_summary_tab(), qta.icon("fa5s.chart-pie"), "Synthese")
        layout.addWidget(self.tabs, 1)
        return panel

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
        layout.addWidget(metrics)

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
        self.btn_summary_refresh = self._button("Recalculer", "fa5s.calculator", "official_supplier_summary")
        for widget in (self.summary_year, self.summary_month):
            apply_touch_input_defaults(widget)
        filters.addWidget(QLabel("Annee"))
        filters.addWidget(self.summary_year)
        filters.addWidget(QLabel("Mois"))
        filters.addWidget(self.summary_month)
        filters.addWidget(self.btn_summary_refresh)
        filters.addStretch()
        layout.addLayout(filters)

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

    @staticmethod
    def _metric(caption, value):
        frame = QFrame()
        frame.setObjectName("officialPanel")
        frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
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

    def _button(self, text, icon_name, permission_key, primary=False):
        button = QPushButton(text)
        button.setIcon(qta.icon(icon_name, color="#0f8f83" if not primary else "white"))
        button.setProperty("permission_key", permission_key)
        button.setProperty("permission_label", text)
        button.setProperty("ui_element_type", "action")
        apply_touch_button_defaults(button, primary=primary)
        return button

    def _connect_signals(self):
        self.btn_refresh.clicked.connect(self.refresh_data)
        self.btn_new_supplier.clicked.connect(self.new_supplier)
        self.btn_edit_supplier.clicked.connect(self.edit_supplier)
        self.btn_incoming.clicked.connect(lambda: self.new_operation("INCOMING"))
        self.btn_outgoing.clicked.connect(lambda: self.new_operation("OUTGOING"))
        self.btn_edit_operation.clicked.connect(self.edit_operation)
        self.btn_delete_operation.clicked.connect(self.delete_operation)
        self.btn_import.clicked.connect(self.import_excel)
        self.btn_summary_refresh.clicked.connect(self.refresh_summary)
        self.supplier_search.textChanged.connect(lambda _text: self.load_suppliers())
        self.supplier_status.currentIndexChanged.connect(lambda _index: self.load_suppliers())
        self.suppliers_table.itemSelectionChanged.connect(self._on_supplier_selected)
        self.operations_table.itemSelectionChanged.connect(self._update_actions)
        self.operation_type_filter.currentIndexChanged.connect(lambda _index: self.load_operations())
        self.operation_search.textChanged.connect(lambda _text: self.load_operations())
        self.operation_start.dateChanged.connect(lambda _date: self.load_operations())
        self.operation_end.dateChanged.connect(lambda _date: self.load_operations())

    def refresh_data(self):
        current_id = int(self.current_supplier.get("id") or 0)
        self.load_suppliers(select_id=current_id)
        self.refresh_summary()

    def load_suppliers(self, select_id: Optional[int] = None):
        service = self._service()
        rows = service.list_official_suppliers(
            search_text=self.supplier_search.text(),
            active_only=bool(self.supplier_status.currentData()),
            limit=500,
            offset=0,
        )
        self.suppliers_table.setRowCount(0)
        for supplier in rows:
            row = self.suppliers_table.rowCount()
            self.suppliers_table.insertRow(row)
            status = "Actif" if supplier.get("is_active", True) else "Inactif"
            values = [
                supplier.get("id"),
                supplier.get("name") or "",
                supplier.get("official_code") or "",
                status,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, supplier)
                self.suppliers_table.setItem(row, column, item)
                if not supplier.get("is_active", True):
                    item.setBackground(QColor("#f1f5f9"))
            if select_id and int(supplier.get("id") or 0) == int(select_id):
                self.suppliers_table.selectRow(row)
        if self.suppliers_table.rowCount() and not self.current_supplier:
            self.suppliers_table.selectRow(0)
        if not rows:
            self.current_supplier = {}
            self._render_supplier_details()
            self.load_operations()
        self._update_actions()

    def _on_supplier_selected(self):
        supplier = self._selected_supplier()
        self.current_supplier = dict(supplier or {})
        self._render_supplier_details()
        self.load_operations()
        self.refresh_summary()
        self._update_actions()

    def _selected_supplier(self):
        row = self.suppliers_table.currentRow()
        if row < 0:
            return None
        item = self.suppliers_table.item(row, 0)
        data = item.data(Qt.UserRole) if item else None
        return data if isinstance(data, dict) else None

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
            row = self.operations_table.rowCount()
            self.operations_table.insertRow(row)
            values = [
                operation.get("id"),
                _fmt_date(operation.get("operation_date")),
                _operation_label(operation.get("operation_type")),
                _fmt_weight(operation.get("weight_g")),
                _fmt_money(operation.get("amount_da")),
                _fmt_unit(operation.get("unit_price_per_gram")),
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
        self._update_actions()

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
        self.lbl_total_in.value_label.setText(_fmt_weight(totals.get("incoming_weight_g")))
        self.lbl_total_out.value_label.setText(_fmt_weight(totals.get("outgoing_weight_g")))
        self.lbl_total_net.value_label.setText(_fmt_weight(totals.get("net_weight_g")))
        self.lbl_total_money.value_label.setText(_fmt_money(totals.get("net_amount_da")))
        self.summary_table.setRowCount(0)
        for summary in rows:
            row = self.summary_table.rowCount()
            self.summary_table.insertRow(row)
            values = [
                summary.get("official_supplier_name") or "",
                summary.get("summary_year") or "",
                summary.get("summary_month") or "",
                _fmt_weight(summary.get("incoming_weight_g")),
                _fmt_weight(summary.get("outgoing_weight_g")),
                _fmt_weight(summary.get("net_weight_g")),
                _fmt_money(summary.get("incoming_amount_da")),
                _fmt_money(summary.get("outgoing_amount_da")),
            ]
            for column, value in enumerate(values):
                self.summary_table.setItem(row, column, QTableWidgetItem(str(value)))

    def _selected_operation(self):
        row = self.operations_table.currentRow()
        if row < 0:
            return None
        item = self.operations_table.item(row, 0)
        data = item.data(Qt.UserRole) if item else None
        return data if isinstance(data, dict) else None

    def new_supplier(self):
        dialog = OfficialSupplierEditorDialog(self.manager, current_user=self.current_user, parent=self)
        if dialog.exec() == QDialog.Accepted:
            self.current_supplier = {}
            self.load_suppliers(select_id=dialog.result_id)

    def edit_supplier(self):
        supplier = self.current_supplier
        if not supplier:
            return
        dialog = OfficialSupplierEditorDialog(self.manager, supplier=supplier, current_user=self.current_user, parent=self)
        if dialog.exec() == QDialog.Accepted:
            self.load_suppliers(select_id=supplier.get("id"))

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
        operation = self._selected_operation()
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
        operation = self._selected_operation()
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
        has_operation = bool(self._selected_operation())
        for button in (
            self.btn_edit_supplier,
            self.btn_incoming,
            self.btn_outgoing,
            self.btn_import,
        ):
            button.setEnabled(has_supplier)
        self.btn_edit_operation.setEnabled(has_operation)
        self.btn_delete_operation.setEnabled(has_operation)
