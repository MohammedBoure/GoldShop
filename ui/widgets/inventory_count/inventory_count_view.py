from __future__ import annotations

from typing import Any, Dict, Optional

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.deferred_loading import defer_initial_load
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.inventory.touch_product_entry import wrap_with_numpad


SESSION_STATUSES = [
    ("Tous", None),
    ("Brouillon", "DRAFT"),
    ("Comptage", "COUNTING"),
    ("Revue", "REVIEW"),
    ("Cloture", "CLOSED"),
    ("Annule", "CANCELLED"),
]

SESSION_TARGET_STATUSES = [
    ("Brouillon", "DRAFT"),
    ("Comptage", "COUNTING"),
    ("Revue", "REVIEW"),
    ("Cloture", "CLOSED"),
    ("Annule", "CANCELLED"),
]

ITEM_STATUSES = [
    ("Tous", None),
    ("Deja controles", "__CHECKED__"),
    ("Non compte", "NOT_COUNTED"),
    ("Trouve", "FOUND"),
    ("Manquant", "MISSING"),
    ("Different", "DIFFERENT"),
    ("Ignore", "IGNORED"),
]

EXTRA_STATUSES = [
    ("Tous", None),
    ("Nouveau", "NEW"),
    ("Lie au stock", "LINKED"),
    ("Ignore", "IGNORED"),
]

ITEM_TYPE_LABELS = {"WEIGHT": "Poids", "PIECE": "Piece"}
SESSION_STATUS_LABELS = {
    "DRAFT": "Brouillon",
    "COUNTING": "Comptage",
    "REVIEW": "Revue",
    "CLOSED": "Cloture",
    "CANCELLED": "Annule",
}
ITEM_STATUS_LABELS = {
    "NOT_COUNTED": "Non compte",
    "FOUND": "Trouve",
    "MISSING": "Manquant",
    "DIFFERENT": "Different",
    "IGNORED": "Ignore",
}
CHECKED_ITEM_STATUSES = {"FOUND", "MISSING", "DIFFERENT", "IGNORED"}


def _as_float(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _fmt_weight(value) -> str:
    return f"{_as_float(value):,.3f} g"


def _fmt_qty(value) -> str:
    return f"{_as_int(value)} pcs"


def _fmt_money(value) -> str:
    return f"{_as_float(value):,.2f} DA"


def _fmt_margin(value, margin_type=None) -> str:
    if str(margin_type or "").upper() == "PERCENTAGE":
        return f"{_as_float(value):,.2f} %"
    return _fmt_money(value)


def _item_measure(row: Dict[str, Any], prefix: str) -> str:
    item_type = str(row.get(f"{prefix}_item_type") or row.get("snapshot_item_type") or "WEIGHT").upper()
    if item_type == "PIECE":
        return _fmt_qty(row.get(f"{prefix}_quantity") or row.get("expected_remaining_quantity"))
    return _fmt_weight(row.get(f"{prefix}_weight") or row.get("expected_remaining_weight"))


def _metal_label(row: Dict[str, Any]) -> str:
    name = str(row.get("metal_type_name") or "").strip()
    purity = row.get("metal_purity_value")
    if name and purity not in (None, ""):
        return f"{name} ({_as_float(purity):.1f})"
    return name or str(row.get("snapshot_metal_type_id") or row.get("metal_type_id") or "-")


class NewInventoryCountDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouvel inventaire physique")
        self.setMinimumSize(560, 360)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Nouvelle session de comptage")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        info = QLabel(
            "La session va prendre une photo du stock attendu. "
            "Chaque article du stock ne pourra etre compte qu'une seule fois dans cette session."
        )
        info.setWordWrap(True)
        info.setObjectName("mutedLabel")
        layout.addWidget(info)

        self.auto_snapshot = QCheckBox("Creer automatiquement la liste complete du stock")
        self.auto_snapshot.setChecked(True)
        self.allow_parallel = QCheckBox("Autoriser plusieurs inventaires ouverts")
        self.allow_parallel.setChecked(False)
        self.notes = QTextEdit()
        self.notes.setPlaceholderText("Notes internes...")
        apply_touch_input_defaults(self.notes)

        layout.addWidget(self.auto_snapshot)
        layout.addWidget(self.allow_parallel)
        layout.addWidget(QLabel("Notes:"))
        layout.addWidget(self.notes, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Creer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        for button in buttons.buttons():
            apply_touch_button_defaults(button, primary=button == buttons.button(QDialogButtonBox.Save))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def payload(self) -> Dict[str, Any]:
        return {
            "notes": self.notes.toPlainText().strip(),
            "auto_snapshot": self.auto_snapshot.isChecked(),
            "allow_parallel": self.allow_parallel.isChecked(),
        }


class InventoryAdjustmentDialog(QDialog):
    def __init__(self, manager, parent=None, item: Optional[dict] = None, extra: Optional[dict] = None):
        super().__init__(parent)
        self.manager = manager
        self.item = dict(item or {})
        self.extra = dict(extra or {})
        self.setWindowTitle("Correction inventaire")
        self.setMinimumSize(620, 440)
        self._init_ui()
        self._load_locations()
        self._prefill()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("sectionTitle")
        layout.addWidget(self.summary)

        form_box = QFrame()
        form_box.setObjectName("panel")
        form = QFormLayout(form_box)
        form.setContentsMargins(12, 12, 12, 12)
        form.setSpacing(10)

        self.action = QComboBox()
        if self.extra:
            self.action.addItem("Creer produit stock depuis cet element", "CREATE_INVENTORY")
            self.action.addItem("Ignorer cet element", "IGNORE")
        else:
            self.action.addItem("Marquer comme perdu", "MARK_LOST")
            self.action.addItem("Corriger le poids reel", "UPDATE_WEIGHT")
            self.action.addItem("Corriger la quantite reelle", "UPDATE_QUANTITY")
            self.action.addItem("Changer emplacement", "UPDATE_LOCATION")
            self.action.addItem("Ignorer dans ce comptage", "IGNORE")

        self.weight = self._double_spin(" g", maximum=999999)
        self.quantity = QSpinBox()
        self.quantity.setRange(0, 999999)
        self.location = QComboBox()
        self.location.addItem("Aucun changement", None)
        self.notes = QTextEdit()
        self.notes.setPlaceholderText("Motif ou note de correction...")
        self.notes.setMaximumHeight(100)

        for widget in (self.action, self.weight, self.quantity, self.location, self.notes):
            apply_touch_input_defaults(widget)

        form.addRow("Action:", self.action)
        form.addRow("Poids:", wrap_with_numpad(self, self.weight, "Poids corrige", allow_decimal=True))
        form.addRow("Quantite:", wrap_with_numpad(self, self.quantity, "Quantite corrigee", allow_decimal=False))
        form.addRow("Emplacement:", self.location)
        form.addRow("Notes:", self.notes)
        layout.addWidget(form_box)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Appliquer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        for button in buttons.buttons():
            apply_touch_button_defaults(button, primary=button == buttons.button(QDialogButtonBox.Save))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _double_spin(suffix="", decimals=3, maximum=999999):
        spin = QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(0, maximum)
        spin.setSuffix(suffix)
        spin.setSingleStep(0.1)
        return spin

    def _load_locations(self):
        service = getattr(self.manager, "storage_locations", None)
        if service is None:
            return
        try:
            rows = service.get_all_locations() if hasattr(service, "get_all_locations") else []
        except Exception:
            rows = []
        for row in rows or []:
            self.location.addItem(str(row.get("name") or row.get("id")), row.get("id"))

    def _prefill(self):
        source = self.extra or self.item
        name = source.get("observed_name") or source.get("snapshot_name") or ""
        barcode = source.get("observed_barcode") or source.get("snapshot_barcode") or ""
        self.summary.setText(f"{barcode or '-'} | {name or '-'}")
        self.weight.setValue(_as_float(
            source.get("observed_weight")
            or source.get("counted_weight")
            or source.get("expected_remaining_weight")
        ))
        self.quantity.setValue(_as_int(
            source.get("observed_quantity")
            or source.get("counted_quantity")
            or source.get("expected_remaining_quantity")
            or 1
        ))
        location_id = source.get("location_id") or source.get("snapshot_location_id")
        if location_id:
            for index in range(self.location.count()):
                if self.location.itemData(index) == location_id:
                    self.location.setCurrentIndex(index)
                    break

    def action_type(self) -> str:
        return str(self.action.currentData() or "IGNORE")

    def payload(self) -> Dict[str, Any]:
        return {
            "weight": self.weight.value(),
            "remaining_weight": self.weight.value(),
            "quantity": self.quantity.value(),
            "remaining_quantity": self.quantity.value(),
            "location_id": self.location.currentData(),
            "name": self.extra.get("observed_name"),
            "barcode": self.extra.get("observed_barcode"),
            "item_type": self.extra.get("observed_item_type") or self.item.get("snapshot_item_type") or "WEIGHT",
            "category_id": self.extra.get("category_id") or self.item.get("snapshot_category_id"),
            "metal_type_id": self.extra.get("metal_type_id") or self.item.get("snapshot_metal_type_id"),
        }

    def notes_text(self) -> str:
        return self.notes.toPlainText().strip()


class InventoryCountView(QWidget):
    def __init__(self, manager, current_user: Optional[dict] = None):
        super().__init__()
        self.manager = manager
        self.current_user = current_user or {}
        self.current_session: Dict[str, Any] = {}
        self._barcode_processing = False
        self._item_page_size = 150
        self._checked_offset = 0
        self._remaining_offset = 0
        self._checked_has_more = True
        self._remaining_has_more = True
        self._items_loading = False
        self._barcode_scan_timer = QTimer(self)
        self._barcode_scan_timer.setSingleShot(True)
        self._barcode_scan_timer.setInterval(450)
        self._barcode_scan_timer.timeout.connect(self._auto_count_barcode)
        self._init_ui()
        defer_initial_load(self, self.refresh_data)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.stack.addWidget(self._build_overview_page())
        self.stack.addWidget(self._build_counting_page())

        self._connect_signals()
        self._clear_scan_result()
        self._update_actions()

    def _build_overview_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("Inventaire physique")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch()

        self.btn_new = self._button("Nouvelle session", "fa5s.plus-circle", "inventory_count_create", primary=True)
        self.btn_refresh = self._button("Actualiser", "fa5s.sync-alt", "inventory_count_view")
        self.btn_open_session = self._button("Entrer session", "fa5s.sign-in-alt", "inventory_count_view", primary=True)
        header.addWidget(self.btn_new)
        header.addWidget(self.btn_refresh)
        header.addWidget(self.btn_open_session)
        layout.addLayout(header)

        layout.addWidget(self._build_sessions_panel(), 1)
        return page

    def _build_counting_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        header = QHBoxLayout()
        self.btn_back_sessions = self._button("Sessions", "fa5s.arrow-left", "inventory_count_view")
        self.detail_title = QLabel("Session de comptage")
        self.detail_title.setObjectName("pageTitle")
        header.addWidget(self.btn_back_sessions)
        header.addWidget(self.detail_title)
        header.addStretch()
        layout.addLayout(header)

        layout.addWidget(self._build_detail_panel(), 1)
        return page

    def _build_summary_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        summary_layout = QGridLayout(panel)
        summary_layout.setContentsMargins(10, 10, 10, 10)
        summary_layout.setHorizontalSpacing(12)
        summary_layout.setVerticalSpacing(8)
        self.lbl_session = self._metric_label("Session: -")
        self.lbl_expected = self._metric_label("Attendus: 0")
        self.lbl_counted = self._metric_label("Comptes: 0")
        self.lbl_missing = self._metric_label("Manquants: 0")
        self.lbl_diff = self._metric_label("Differences: 0")
        self.lbl_extra = self._metric_label("En trop: 0")
        self.lbl_weight = self._metric_label("Poids: 0.000 g")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        for label in (
            self.lbl_session,
            self.lbl_expected,
            self.lbl_counted,
            self.lbl_missing,
            self.lbl_diff,
            self.lbl_extra,
            self.lbl_weight,
        ):
            label.setProperty("ui_element_type", "display_field")
        summary_layout.addWidget(self.lbl_session, 0, 0, 1, 2)
        summary_layout.addWidget(self.lbl_expected, 0, 2)
        summary_layout.addWidget(self.lbl_counted, 0, 3)
        summary_layout.addWidget(self.lbl_missing, 0, 4)
        summary_layout.addWidget(self.lbl_diff, 1, 0)
        summary_layout.addWidget(self.lbl_extra, 1, 1)
        summary_layout.addWidget(self.lbl_weight, 1, 2, 1, 2)
        summary_layout.addWidget(self.progress, 1, 4)
        return panel

    @staticmethod
    def _metric_label(text):
        label = QLabel(text)
        label.setMinimumHeight(34)
        return label

    @staticmethod
    def _scan_label(text):
        label = QLabel(text)
        label.setMinimumHeight(34)
        label.setWordWrap(True)
        return label

    def _build_sessions_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(8)

        filters = QFrame()
        filters.setObjectName("panel")
        filter_layout = QVBoxLayout(filters)
        filter_layout.setContentsMargins(10, 10, 10, 10)
        filter_layout.setSpacing(8)
        self.session_status = QComboBox()
        for label, value in SESSION_STATUSES:
            self.session_status.addItem(label, value)
        self.session_search = QLineEdit()
        self.session_search.setPlaceholderText("Numero ou notes...")
        self.session_target_status = QComboBox()
        for label, value in SESSION_TARGET_STATUSES:
            self.session_target_status.addItem(label, value)
        self.btn_apply_session_status = self._button(
            "Appliquer l'etat",
            "fa5s.exchange-alt",
            "inventory_count_status",
            primary=True,
        )
        for widget in (self.session_status, self.session_search, self.session_target_status):
            apply_touch_input_defaults(widget)
        filter_layout.addWidget(QLabel("Sessions"))
        filter_layout.addWidget(QLabel("Filtrer par etat"))
        filter_layout.addWidget(self.session_status)
        filter_layout.addWidget(self.session_search)
        filter_layout.addWidget(QLabel("Nouvel etat"))
        filter_layout.addWidget(self.session_target_status)
        filter_layout.addWidget(self.btn_apply_session_status)
        layout.addWidget(filters)

        self.sessions_table = QTableWidget(0, 10)
        self.sessions_table.setHorizontalHeaderLabels([
            "ID",
            "Numero",
            "Etat",
            "Debut",
            "Attendus",
            "Comptes",
            "Manquants",
            "Differents",
            "En trop",
            "Poids",
        ])
        self.sessions_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.sessions_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.sessions_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.sessions_table.setColumnHidden(0, True)
        apply_touch_table_defaults(self.sessions_table)
        layout.addWidget(self.sessions_table, 1)
        return panel

    def _build_detail_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        layout.addWidget(self._build_count_tab(), 1)
        return panel

    def _build_count_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)

        barcode_panel = QFrame()
        barcode_panel.setObjectName("panel")
        barcode_layout = QHBoxLayout(barcode_panel)
        barcode_layout.setContentsMargins(10, 10, 10, 10)
        barcode_layout.setSpacing(8)
        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Scanner ou saisir un code-barres...")
        self.btn_scan = self._button("Compter", "fa5s.barcode", "inventory_count_count", primary=True)
        apply_touch_input_defaults(self.barcode_input)
        barcode_layout.addWidget(QLabel("Code:"))
        barcode_layout.addWidget(self.barcode_input, 1)
        barcode_layout.addWidget(self.btn_scan)
        layout.addWidget(barcode_panel)

        self.scan_panel = QFrame()
        self.scan_panel.setObjectName("scan_result_panel")
        scan_layout = QGridLayout(self.scan_panel)
        scan_layout.setContentsMargins(10, 10, 10, 10)
        scan_layout.setHorizontalSpacing(12)
        scan_layout.setVerticalSpacing(8)
        self.lbl_scan_status = self._scan_label("Derniere lecture: -")
        self.lbl_scan_product = self._scan_label("Produit: -")
        self.lbl_scan_supplier = self._scan_label("Fournisseur: -")
        self.lbl_scan_category = self._scan_label("Categorie: -")
        self.lbl_scan_metal = self._scan_label("Titre: -")
        self.lbl_scan_pricing = self._scan_label("Prix: -")
        self.lbl_scan_expected = self._scan_label("Attendu: -")
        self.lbl_scan_counted = self._scan_label("Compte: -")
        self.lbl_scan_difference = self._scan_label("Ecart: -")
        self.lbl_scan_inventory = self._scan_label("Stock: -")
        for label in (
            self.lbl_scan_status,
            self.lbl_scan_product,
            self.lbl_scan_supplier,
            self.lbl_scan_category,
            self.lbl_scan_metal,
            self.lbl_scan_pricing,
            self.lbl_scan_expected,
            self.lbl_scan_counted,
            self.lbl_scan_difference,
            self.lbl_scan_inventory,
        ):
            label.setProperty("ui_element_type", "display_field")
        scan_layout.addWidget(self.lbl_scan_status, 0, 0, 1, 2)
        scan_layout.addWidget(self.lbl_scan_product, 0, 2, 1, 4)
        scan_layout.addWidget(self.lbl_scan_supplier, 1, 0, 1, 2)
        scan_layout.addWidget(self.lbl_scan_category, 1, 2)
        scan_layout.addWidget(self.lbl_scan_metal, 1, 3)
        scan_layout.addWidget(self.lbl_scan_pricing, 1, 4, 1, 2)
        scan_layout.addWidget(self.lbl_scan_expected, 2, 0)
        scan_layout.addWidget(self.lbl_scan_counted, 2, 1)
        scan_layout.addWidget(self.lbl_scan_difference, 2, 2)
        scan_layout.addWidget(self.lbl_scan_inventory, 2, 3, 1, 3)
        layout.addWidget(self.scan_panel)

        self.count_lists_tabs = QTabWidget()
        self.count_lists_tabs.setDocumentMode(True)
        self.checked_items_table = self._create_count_items_table()
        self.remaining_items_table = self._create_count_items_table()
        self.statistics_page = self._build_statistics_tab()
        self.count_lists_tabs.addTab(self.checked_items_table, qta.icon("fa5s.check-circle"), "Produits scannes")
        self.count_lists_tabs.addTab(self.remaining_items_table, qta.icon("fa5s.hourglass-half"), "Restants")
        self.count_lists_tabs.addTab(self.statistics_page, qta.icon("fa5s.chart-pie"), "Statistiques")
        layout.addWidget(self.count_lists_tabs, 1)
        return page

    def _build_statistics_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)

        summary = QFrame()
        summary.setObjectName("panel")
        summary_layout = QGridLayout(summary)
        summary_layout.setContentsMargins(10, 10, 10, 10)
        summary_layout.setHorizontalSpacing(12)
        summary_layout.setVerticalSpacing(8)
        self.stats_total_items = self._metric_label("Articles scannes: 0")
        self.stats_total_weight = self._metric_label("Poids scanne: 0.000 g")
        self.stats_total_quantity = self._metric_label("Pieces scannees: 0 pcs")
        self.stats_total_value = self._metric_label("Valeur vente: 0.00 DA")
        for label in (
            self.stats_total_items,
            self.stats_total_weight,
            self.stats_total_quantity,
            self.stats_total_value,
        ):
            label.setProperty("ui_element_type", "display_field")
        summary_layout.addWidget(self.stats_total_items, 0, 0)
        summary_layout.addWidget(self.stats_total_weight, 0, 1)
        summary_layout.addWidget(self.stats_total_quantity, 0, 2)
        summary_layout.addWidget(self.stats_total_value, 0, 3)
        layout.addWidget(summary)

        self.statistics_tabs = QTabWidget()
        self.statistics_tabs.setDocumentMode(True)
        self.stats_supplier_table = self._create_statistics_table("Fournisseur")
        self.stats_metal_table = self._create_statistics_table("Titre")
        self.stats_category_table = self._create_statistics_table("Categorie")
        self.statistics_tabs.addTab(self.stats_supplier_table, qta.icon("fa5s.user-tie"), "Par fournisseur")
        self.statistics_tabs.addTab(self.stats_metal_table, qta.icon("fa5s.certificate"), "Par titre")
        self.statistics_tabs.addTab(self.stats_category_table, qta.icon("fa5s.tags"), "Par categorie")
        layout.addWidget(self.statistics_tabs, 1)
        return page

    def _create_count_items_table(self):
        table = QTableWidget(0, 16)
        table.setHorizontalHeaderLabels([
            "ID",
            "Barcode",
            "Article",
            "Categorie",
            "Titre",
            "Fournisseur",
            "Type",
            "Attendu",
            "Compte",
            "Ecart",
            "Facon",
            "Benefice",
            "Prix vente",
            "Emplacement",
            "Stock",
            "Etat",
        ])
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        table.setColumnHidden(0, True)
        apply_touch_table_defaults(table)
        return table

    def _create_statistics_table(self, first_column: str):
        table = QTableWidget(0, 5)
        table.setHorizontalHeaderLabels([
            first_column,
            "Articles",
            "Poids",
            "Pieces",
            "Valeur vente",
        ])
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        apply_touch_table_defaults(table)
        return table

    def _build_difference_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        self.difference_table = QTableWidget(0, 10)
        self.difference_table.setHorizontalHeaderLabels([
            "ID",
            "Barcode",
            "Article",
            "Type",
            "Attendu",
            "Compte",
            "Ecart",
            "Etat",
            "Emplacement",
            "Stock",
        ])
        self.difference_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.difference_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.difference_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.difference_table.setColumnHidden(0, True)
        apply_touch_table_defaults(self.difference_table)
        layout.addWidget(self.difference_table, 1)

        row = QHBoxLayout()
        self.btn_mark_lost = self._button("Marquer perdu", "fa5s.times-circle", "inventory_count_adjust", danger=True)
        self.btn_adjust_item = self._button("Corriger selection", "fa5s.tools", "inventory_count_adjust", primary=True)
        row.addStretch()
        row.addWidget(self.btn_mark_lost)
        row.addWidget(self.btn_adjust_item)
        layout.addLayout(row)
        return page

    def _build_extra_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)

        form_panel = QFrame()
        form_panel.setObjectName("panel")
        form = QGridLayout(form_panel)
        form.setContentsMargins(10, 10, 10, 10)
        form.setSpacing(8)
        self.extra_status = QComboBox()
        for label, value in EXTRA_STATUSES:
            self.extra_status.addItem(label, value)
        self.extra_name = QLineEdit()
        self.extra_type = QComboBox()
        self.extra_type.addItem("Poids", "WEIGHT")
        self.extra_type.addItem("Piece", "PIECE")
        self.extra_weight = self._double_spin(" g", maximum=999999)
        self.extra_quantity = QSpinBox()
        self.extra_quantity.setRange(1, 999999)
        self.extra_quantity.setValue(1)
        self.btn_add_extra = self._button("Ajouter element", "fa5s.plus", "inventory_count_extra", primary=True)
        for widget in (
            self.extra_status,
            self.extra_name,
            self.extra_type,
            self.extra_weight,
            self.extra_quantity,
        ):
            apply_touch_input_defaults(widget)
        form.addWidget(QLabel("Filtre:"), 0, 0)
        form.addWidget(self.extra_status, 0, 1)
        form.addWidget(QLabel("Nom:"), 0, 2)
        form.addWidget(self.extra_name, 0, 3, 1, 3)
        form.addWidget(QLabel("Type:"), 1, 0)
        form.addWidget(self.extra_type, 1, 1)
        form.addWidget(QLabel("Poids:"), 1, 2)
        form.addWidget(wrap_with_numpad(self, self.extra_weight, "Poids element", allow_decimal=True), 1, 3)
        form.addWidget(QLabel("Quantite:"), 1, 4)
        form.addWidget(wrap_with_numpad(self, self.extra_quantity, "Quantite element", allow_decimal=False), 1, 5)
        form.addWidget(self.btn_add_extra, 1, 6)
        layout.addWidget(form_panel)

        self.extras_table = QTableWidget(0, 9)
        self.extras_table.setHorizontalHeaderLabels([
            "ID",
            "Barcode",
            "Article",
            "Type",
            "Poids",
            "Qte",
            "Etat",
            "Lien stock",
            "Notes",
        ])
        self.extras_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.extras_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.extras_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.extras_table.setColumnHidden(0, True)
        apply_touch_table_defaults(self.extras_table)
        layout.addWidget(self.extras_table, 1)

        row = QHBoxLayout()
        self.btn_create_from_extra = self._button("Creer stock", "fa5s.box-open", "inventory_count_adjust", primary=True)
        self.btn_adjust_extra = self._button("Corriger element", "fa5s.tools", "inventory_count_adjust")
        self.btn_ignore_extra = self._button("Ignorer element", "fa5s.ban", "inventory_count_adjust", danger=True)
        row.addStretch()
        row.addWidget(self.btn_create_from_extra)
        row.addWidget(self.btn_adjust_extra)
        row.addWidget(self.btn_ignore_extra)
        layout.addLayout(row)
        return page

    def _build_adjustment_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        self.adjustments_table = QTableWidget(0, 8)
        self.adjustments_table.setHorizontalHeaderLabels([
            "ID",
            "Date",
            "Action",
            "Article",
            "Item",
            "Extra",
            "Utilisateur",
            "Notes",
        ])
        self.adjustments_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.adjustments_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.adjustments_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        self.adjustments_table.setColumnHidden(0, True)
        apply_touch_table_defaults(self.adjustments_table)
        layout.addWidget(self.adjustments_table, 1)
        return page

    @staticmethod
    def _double_spin(suffix="", decimals=3, maximum=999999):
        spin = QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(0, maximum)
        spin.setSuffix(suffix)
        spin.setSingleStep(0.1)
        return spin

    def _button(self, text, icon, permission_key, primary=False, danger=False):
        button = QPushButton(text)
        button.setIcon(qta.icon(icon, color="#0f8f83"))
        button.setProperty("permission_key", permission_key)
        button.setProperty("permission_label", text)
        button.setProperty("ui_element_type", "action")
        apply_touch_button_defaults(button, primary=primary, danger=danger)
        return button

    def _bind_dialog(self, dialog, permission_key, label):
        binder = getattr(self.window(), "_bind_scoped_dialog", None)
        if callable(binder):
            return binder(dialog, permission_key, label)
        dialog.setProperty("permission_scope_key", permission_key)
        dialog.setProperty("permission_scope_label", label)
        return dialog

    def _connect_signals(self):
        self.btn_new.clicked.connect(self.new_session)
        self.btn_refresh.clicked.connect(self.refresh_data)
        self.btn_open_session.clicked.connect(self.open_selected_session)
        self.btn_apply_session_status.clicked.connect(self.apply_session_status)
        self.btn_back_sessions.clicked.connect(self.back_to_sessions)
        self.session_status.currentIndexChanged.connect(self.refresh_data)
        self.session_search.returnPressed.connect(self.refresh_data)
        self.sessions_table.itemSelectionChanged.connect(self._on_session_selected)
        self.btn_scan.clicked.connect(self.count_barcode)
        self.barcode_input.returnPressed.connect(self.count_barcode)
        self.barcode_input.textChanged.connect(self._on_barcode_text_changed)
        self.checked_items_table.itemSelectionChanged.connect(self._on_count_item_selected)
        self.remaining_items_table.itemSelectionChanged.connect(self._on_count_item_selected)
        self.checked_items_table.verticalScrollBar().valueChanged.connect(
            lambda value: self._maybe_load_more_items("checked", value)
        )
        self.remaining_items_table.verticalScrollBar().valueChanged.connect(
            lambda value: self._maybe_load_more_items("remaining", value)
        )
        self.count_lists_tabs.currentChanged.connect(self._update_actions)

    def _service(self):
        return getattr(self.manager, "inventory_counts", None)

    def _user_id(self):
        return self.current_user.get("id")

    def refresh_data(self):
        service = self._service()
        if service is None:
            QMessageBox.warning(self, "Inventaire physique", "Service inventaire physique indisponible.")
            return
        selected_id = self.current_session_id()
        try:
            rows = service.list_sessions(
                status=self.session_status.currentData(),
                search_text=self.session_search.text().strip(),
                limit=300,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Inventaire physique", str(exc))
            rows = []

        self.sessions_table.setRowCount(0)
        target_row = 0
        for row_data in rows:
            row = self._append_session(row_data)
            if selected_id and int(row_data.get("id") or 0) == int(selected_id):
                target_row = row
        if self.sessions_table.rowCount() > 0:
            self.sessions_table.selectRow(target_row)
        else:
            self.current_session = {}
            self._clear_details()
        self._update_actions()

    def load_data(self):
        self.refresh_data()

    def refresh_all_data(self):
        self.refresh_data()

    def _append_session(self, session: Dict[str, Any]) -> int:
        row = self.sessions_table.rowCount()
        self.sessions_table.insertRow(row)
        expected = _as_int(session.get("expected_item_count"))
        counted = _as_int(session.get("counted_item_count"))
        values = [
            session.get("id"),
            session.get("display_number") or session.get("count_number") or "",
            SESSION_STATUS_LABELS.get(str(session.get("status") or ""), str(session.get("status") or "")),
            str(session.get("started_at") or "")[:16],
            expected,
            counted,
            _as_int(session.get("missing_item_count")),
            _as_int(session.get("different_item_count")),
            _as_int(session.get("extra_item_count")),
            f"{_fmt_weight(session.get('counted_weight'))} / {_fmt_weight(session.get('expected_weight'))}",
        ]
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value or ""))
            if column == 0:
                item.setData(Qt.UserRole, session)
            if column >= 4:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.sessions_table.setItem(row, column, item)
        return row

    def current_session_id(self):
        if self.current_session:
            return self.current_session.get("id")
        row = self.sessions_table.currentRow()
        if row < 0:
            return None
        item = self.sessions_table.item(row, 0)
        data = item.data(Qt.UserRole) if item else None
        return data.get("id") if isinstance(data, dict) else None

    def _on_session_selected(self):
        session = self._selected_session()
        if not session:
            self.current_session = {}
            if self.stack.currentIndex() == 1:
                self._clear_details()
            self._update_actions()
            return
        self.current_session = dict(session)
        self._sync_session_status_editor()
        if self.stack.currentIndex() == 1:
            self._load_session_details(int(session["id"]))
        else:
            self._update_summary()
            self._update_actions()

    def _sync_session_status_editor(self):
        status = str((self.current_session or {}).get("status") or "").upper()
        index = self.session_target_status.findData(status)
        if index >= 0:
            self.session_target_status.setCurrentIndex(index)

    def open_selected_session(self):
        session = self._selected_session() or self.current_session
        if not session:
            QMessageBox.warning(self, "Inventaire physique", "Veuillez selectionner une session.")
            return
        self.current_session = dict(session)
        self.stack.setCurrentIndex(1)
        self._load_session_details(int(session["id"]))
        self.barcode_input.clear()
        self.barcode_input.setFocus()

    def back_to_sessions(self):
        self._barcode_scan_timer.stop()
        self.stack.setCurrentIndex(0)
        self.refresh_data()

    def _on_barcode_text_changed(self, text):
        if self._barcode_processing or self.stack.currentIndex() != 1:
            self._barcode_scan_timer.stop()
            return
        if str(text or "").strip():
            self._barcode_scan_timer.start()
        else:
            self._barcode_scan_timer.stop()

    def _auto_count_barcode(self):
        if self._barcode_processing or self.stack.currentIndex() != 1:
            return
        if self.barcode_input.text().strip():
            self.count_barcode()

    def _selected_session(self):
        row = self.sessions_table.currentRow()
        if row < 0:
            return None
        item = self.sessions_table.item(row, 0)
        data = item.data(Qt.UserRole) if item else None
        return data if isinstance(data, dict) else None

    def _load_session_details(self, count_id: int):
        service = self._service()
        if service is None:
            return
        try:
            session = service.get_session(count_id) or self.current_session
        except Exception:
            session = self.current_session
        self.current_session = dict(session or {})
        self._sync_session_status_editor()
        self._update_summary()
        self.refresh_items()
        self.refresh_statistics()
        self._update_actions()

    def _update_summary(self):
        session = self.current_session or {}
        number = session.get("display_number") or session.get("count_number") or session.get("id") or "-"
        status = SESSION_STATUS_LABELS.get(str(session.get("status") or ""), str(session.get("status") or "-"))
        if hasattr(self, "detail_title"):
            self.detail_title.setText(f"Session: {number} | {status}")
        if not hasattr(self, "lbl_session"):
            return
        expected = _as_int(session.get("expected_item_count"))
        counted = _as_int(session.get("counted_item_count"))
        missing = _as_int(session.get("missing_item_count"))
        different = _as_int(session.get("different_item_count"))
        extra = _as_int(session.get("extra_item_count"))
        expected_weight = _as_float(session.get("expected_weight"))
        counted_weight = _as_float(session.get("counted_weight"))
        percent = int((counted / expected) * 100) if expected else 0
        self.lbl_session.setText(f"Session: {number} | {status}")
        self.lbl_expected.setText(f"Attendus: {expected}")
        self.lbl_counted.setText(f"Comptes: {counted}")
        self.lbl_missing.setText(f"Manquants: {missing}")
        self.lbl_diff.setText(f"Differences: {different}")
        self.lbl_extra.setText(f"En trop: {extra}")
        self.lbl_weight.setText(f"Poids: {_fmt_weight(counted_weight)} / {_fmt_weight(expected_weight)}")
        self.progress.setValue(percent)

    def _clear_details(self):
        self._update_summary()
        self._clear_scan_result()
        for table_name in ("checked_items_table", "remaining_items_table"):
            table = getattr(self, table_name, None)
            if table is not None:
                table.setRowCount(0)
        self._clear_statistics()

    def _clear_scan_result(self):
        if not hasattr(self, "lbl_scan_status"):
            return
        self._set_scan_state("neutral")
        self.lbl_scan_status.setText("Derniere lecture: -")
        self.lbl_scan_product.setText("Produit: -")
        self.lbl_scan_supplier.setText("Fournisseur: -")
        self.lbl_scan_category.setText("Categorie: -")
        self.lbl_scan_metal.setText("Titre: -")
        self.lbl_scan_pricing.setText("Prix: -")
        self.lbl_scan_expected.setText("Attendu: -")
        self.lbl_scan_counted.setText("Compte: -")
        self.lbl_scan_difference.setText("Ecart: -")
        self.lbl_scan_inventory.setText("Stock: -")

    def _set_scan_state(self, state: str):
        palette = {
            "ok": ("#dff7e8", "#1f8f61", "#14532d"),
            "warning": ("#fff4d6", "#d88a21", "#7a4a00"),
            "error": ("#fde8e4", "#b42318", "#7f1d1d"),
            "neutral": ("#eef3f7", "#d9e1e8", "#1f2933"),
        }
        background, border, text = palette.get(state, palette["neutral"])
        self.scan_panel.setStyleSheet(
            f"""
            QFrame#scan_result_panel {{
                background: {background};
                border: 2px solid {border};
                border-radius: 6px;
            }}
            QFrame#scan_result_panel QLabel {{
                color: {text};
                font-weight: 800;
            }}
            """
        )

    def refresh_items(self):
        session_id = self.current_session_id()
        if not session_id:
            self.checked_items_table.setRowCount(0)
            self.remaining_items_table.setRowCount(0)
            return
        self._items_loading = True
        try:
            self.checked_items_table.setRowCount(0)
            self.remaining_items_table.setRowCount(0)
            self._checked_offset = 0
            self._remaining_offset = 0
            self._checked_has_more = True
            self._remaining_has_more = True
        finally:
            self._items_loading = False
        self._load_checked_items_page()
        self._load_remaining_items_page()
        self._update_actions()

    def refresh_statistics(self):
        session_id = self.current_session_id()
        service = self._service()
        if not session_id or service is None or not hasattr(service, "get_count_statistics"):
            self._clear_statistics()
            return
        try:
            stats = service.get_count_statistics(session_id) or {}
        except Exception as exc:
            QMessageBox.critical(self, "Inventaire physique", str(exc))
            stats = {}
        totals = stats.get("totals") or {}
        self.stats_total_items.setText(f"Articles scannes: {_as_int(totals.get('item_count'))}")
        self.stats_total_weight.setText(f"Poids scanne: {_fmt_weight(totals.get('total_weight'))}")
        self.stats_total_quantity.setText(f"Pieces scannees: {_fmt_qty(totals.get('total_quantity'))}")
        self.stats_total_value.setText(f"Valeur vente: {_fmt_money(totals.get('total_value'))}")
        self._fill_statistics_table(self.stats_supplier_table, stats.get("by_supplier") or [])
        self._fill_statistics_table(self.stats_metal_table, stats.get("by_metal") or [])
        self._fill_statistics_table(self.stats_category_table, stats.get("by_category") or [])

    def _clear_statistics(self):
        if not hasattr(self, "stats_total_items"):
            return
        self.stats_total_items.setText("Articles scannes: 0")
        self.stats_total_weight.setText("Poids scanne: 0.000 g")
        self.stats_total_quantity.setText("Pieces scannees: 0 pcs")
        self.stats_total_value.setText("Valeur vente: 0.00 DA")
        for table_name in ("stats_supplier_table", "stats_metal_table", "stats_category_table"):
            table = getattr(self, table_name, None)
            if table is not None:
                table.setRowCount(0)

    def _fill_statistics_table(self, table: QTableWidget, rows) -> None:
        table.setRowCount(0)
        for row_data in rows or []:
            row = table.rowCount()
            table.insertRow(row)
            values = [
                row_data.get("label") or "-",
                _as_int(row_data.get("item_count")),
                _fmt_weight(row_data.get("total_weight")),
                _fmt_qty(row_data.get("total_quantity")),
                _fmt_money(row_data.get("total_value")),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column > 0:
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                table.setItem(row, column, cell)

    def _maybe_load_more_items(self, table_kind: str, value: int):
        if self._items_loading:
            return
        table = self.checked_items_table if table_kind == "checked" else self.remaining_items_table
        scrollbar = table.verticalScrollBar()
        if value < scrollbar.maximum() - 3:
            return
        if table_kind == "checked":
            self._load_checked_items_page()
        else:
            self._load_remaining_items_page()

    def _load_checked_items_page(self):
        session_id = self.current_session_id()
        if not session_id or not self._checked_has_more or self._items_loading:
            return
        service = self._service()
        self._items_loading = True
        try:
            rows = service.get_count_items(
                session_id,
                status="__CHECKED__",
                search_text="",
                limit=self._item_page_size,
                offset=self._checked_offset,
            )
            for row_data in rows or []:
                if self._is_checked_item_status(row_data.get("count_status")):
                    self._append_count_item(self.checked_items_table, row_data)
            if self._checked_offset == 0:
                extras = service.get_extra_items(session_id, status=None, limit=self._item_page_size)
                for extra in extras or []:
                    if str(extra.get("status") or "").upper() != "IGNORED":
                        self._append_extra_item(self.checked_items_table, extra)
            self._checked_offset += len(rows or [])
            self._checked_has_more = len(rows or []) >= self._item_page_size
        except Exception as exc:
            self._checked_has_more = False
            QMessageBox.critical(self, "Inventaire physique", str(exc))
        finally:
            self._items_loading = False

    def _load_remaining_items_page(self):
        session_id = self.current_session_id()
        if not session_id or not self._remaining_has_more or self._items_loading:
            return
        service = self._service()
        self._items_loading = True
        try:
            if hasattr(service, "get_remaining_inventory_items"):
                rows = service.get_remaining_inventory_items(
                    session_id,
                    search_text="",
                    limit=self._item_page_size,
                    offset=self._remaining_offset,
                )
            else:
                rows = service.get_count_items(
                    session_id,
                    status="NOT_COUNTED",
                    search_text="",
                    limit=self._item_page_size,
                    offset=self._remaining_offset,
            )
            for row_data in rows or []:
                self._append_count_item(self.remaining_items_table, row_data)
            self._remaining_offset += len(rows or [])
            self._remaining_has_more = len(rows or []) >= self._item_page_size
        except Exception as exc:
            self._remaining_has_more = False
            QMessageBox.critical(self, "Inventaire physique", str(exc))
        finally:
            self._items_loading = False

    @staticmethod
    def _is_checked_item_status(status: str) -> bool:
        return str(status or "").upper() in CHECKED_ITEM_STATUSES

    def _item_matches_filter(self, item_data: Dict[str, Any], filter_value) -> bool:
        if not filter_value:
            return True
        status = str(item_data.get("count_status") or "").upper()
        if filter_value == "__CHECKED__":
            return self._is_checked_item_status(status)
        return status == str(filter_value or "").upper()

    def _append_count_item(self, table: QTableWidget, item_data: Dict[str, Any]) -> int:
        row = table.rowCount()
        table.insertRow(row)
        item_type = str(item_data.get("snapshot_item_type") or "WEIGHT").upper()
        expected = _fmt_qty(item_data.get("expected_remaining_quantity")) if item_type == "PIECE" else _fmt_weight(item_data.get("expected_remaining_weight"))
        counted = ""
        if item_data.get("count_status") != "NOT_COUNTED":
            counted = _fmt_qty(item_data.get("counted_quantity")) if item_type == "PIECE" else _fmt_weight(item_data.get("counted_weight"))
        difference = _fmt_qty(item_data.get("difference_quantity")) if item_type == "PIECE" else _fmt_weight(item_data.get("difference_weight"))
        values = [
            item_data.get("id"),
            item_data.get("snapshot_barcode") or "",
            item_data.get("snapshot_name") or "",
            item_data.get("category_name") or item_data.get("snapshot_category_id") or "",
            _metal_label(item_data),
            item_data.get("supplier_name") or item_data.get("supplier_id") or "",
            ITEM_TYPE_LABELS.get(item_type, item_type),
            expected,
            counted,
            difference,
            _fmt_money(item_data.get("labor_cost_per_gram")),
            _fmt_margin(item_data.get("profit_margin"), item_data.get("margin_type")),
            _fmt_money(item_data.get("selling_price")),
            item_data.get("location_name") or item_data.get("snapshot_location_id") or "",
            item_data.get("inventory_id") or "",
            ITEM_STATUS_LABELS.get(str(item_data.get("count_status") or ""), str(item_data.get("count_status") or "")),
        ]
        row_color = self._row_color_for_item(item_data)
        for column, value in enumerate(values):
            cell = QTableWidgetItem(str(value or ""))
            if row_color is not None:
                cell.setBackground(row_color)
            if column == 0:
                cell.setData(Qt.UserRole, item_data)
            if column in {7, 8, 9, 10, 11, 12}:
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(row, column, cell)
        return row

    def _append_extra_item(self, table: QTableWidget, extra: Dict[str, Any]) -> int:
        row = table.rowCount()
        table.insertRow(row)
        item_type = str(extra.get("observed_item_type") or "WEIGHT").upper()
        counted = _fmt_qty(extra.get("observed_quantity")) if item_type == "PIECE" else _fmt_weight(extra.get("observed_weight"))
        values = [
            f"extra-{extra.get('id')}",
            extra.get("observed_barcode") or "",
            extra.get("observed_name") or "Element en trop",
            extra.get("category_name") or extra.get("category_id") or "",
            _metal_label(extra),
            "",
            ITEM_TYPE_LABELS.get(item_type, item_type),
            "-",
            counted,
            f"+ {counted}",
            "-",
            "-",
            "-",
            extra.get("location_name") or extra.get("location_id") or "",
            extra.get("linked_inventory_id") or "",
            "Element en trop",
        ]
        row_color = QColor("#fde8e4")
        for column, value in enumerate(values):
            cell = QTableWidgetItem(str(value or ""))
            cell.setBackground(row_color)
            if column == 0:
                cell.setData(Qt.UserRole, {"extra": extra})
            if column in {7, 8, 9, 10, 11, 12}:
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(row, column, cell)
        return row

    @staticmethod
    def _row_color_for_item(item_data: Dict[str, Any]):
        status = str(item_data.get("count_status") or "").upper()
        if status == "FOUND":
            return QColor("#dff7e8")
        if status == "DIFFERENT":
            return QColor("#fff4d6")
        if status == "MISSING":
            return QColor("#fde8e4")
        if status == "IGNORED":
            return QColor("#eef3f7")
        return None

    def refresh_extras(self):
        session_id = self.current_session_id()
        if not session_id:
            self.extras_table.setRowCount(0)
            return
        service = self._service()
        try:
            rows = service.get_extra_items(session_id, status=self.extra_status.currentData(), limit=1000)
        except Exception as exc:
            QMessageBox.critical(self, "Inventaire physique", str(exc))
            rows = []
        self.extras_table.setRowCount(0)
        for row_data in rows:
            self._append_extra(row_data)
        self._update_actions()

    def _append_extra(self, extra: Dict[str, Any]) -> int:
        row = self.extras_table.rowCount()
        self.extras_table.insertRow(row)
        values = [
            extra.get("id"),
            extra.get("observed_barcode") or "",
            extra.get("observed_name") or "",
            ITEM_TYPE_LABELS.get(str(extra.get("observed_item_type") or "WEIGHT"), str(extra.get("observed_item_type") or "")),
            _fmt_weight(extra.get("observed_weight")),
            _fmt_qty(extra.get("observed_quantity")),
            str(extra.get("status") or ""),
            extra.get("linked_inventory_id") or "",
            extra.get("notes") or "",
        ]
        row_color = QColor("#fde8e4") if str(extra.get("status") or "").upper() == "NEW" else QColor("#eef3f7")
        for column, value in enumerate(values):
            cell = QTableWidgetItem(str(value or ""))
            cell.setBackground(row_color)
            if column == 0:
                cell.setData(Qt.UserRole, extra)
            if column in {4, 5}:
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.extras_table.setItem(row, column, cell)
        return row

    def _fetch_scan_record(self, session_id: int, barcode: str, result: str):
        service = self._service()
        barcode = str(barcode or "").strip()
        if not barcode or service is None:
            return None, None
        try:
            rows = service.get_count_items(session_id, status=None, search_text=barcode, limit=20)
        except Exception:
            rows = []
        for row in rows or []:
            if str(row.get("snapshot_barcode") or "").strip() == barcode:
                return row, None
        if result == "EXTRA":
            try:
                extras = service.get_extra_items(session_id, status=None, search_text=barcode, limit=20)
            except Exception:
                extras = []
            for row in extras or []:
                if str(row.get("observed_barcode") or "").strip() == barcode:
                    return None, row
        return None, None

    def _show_scan_result(self, result: str, barcode: str, item=None, extra=None):
        if item:
            item_type = str(item.get("snapshot_item_type") or "WEIGHT").upper()
            expected = _fmt_qty(item.get("expected_remaining_quantity")) if item_type == "PIECE" else _fmt_weight(item.get("expected_remaining_weight"))
            counted = _fmt_qty(item.get("counted_quantity")) if item_type == "PIECE" else _fmt_weight(item.get("counted_weight"))
            difference = _fmt_qty(item.get("difference_quantity")) if item_type == "PIECE" else _fmt_weight(item.get("difference_weight"))
            product = item.get("snapshot_name") or "-"
            status = ITEM_STATUS_LABELS.get(str(item.get("count_status") or ""), item.get("count_status") or "")
            category = item.get("category_name") or item.get("snapshot_category_id") or "-"
            supplier = item.get("supplier_name") or item.get("supplier_id") or "-"
            metal = _metal_label(item)
            pricing = (
                f"Facon: {_fmt_money(item.get('labor_cost_per_gram'))} | "
                f"Benefice: {_fmt_margin(item.get('profit_margin'), item.get('margin_type'))} | "
                f"Vente: {_fmt_money(item.get('selling_price'))}"
            )
            inventory = item.get("inventory_id") or "-"
            location = item.get("location_name") or item.get("snapshot_location_id") or "-"
            raw_status = str(item.get("count_status") or "").upper()
            self._set_scan_state("ok" if raw_status == "FOUND" else "warning")
            self.lbl_scan_status.setText(f"Derniere lecture: {barcode} | {status}")
            self.lbl_scan_product.setText(f"Produit: {product}")
            self.lbl_scan_supplier.setText(f"Fournisseur: {supplier}")
            self.lbl_scan_category.setText(f"Categorie: {category}")
            self.lbl_scan_metal.setText(f"Titre: {metal}")
            self.lbl_scan_pricing.setText(pricing)
            self.lbl_scan_expected.setText(f"Attendu: {expected}")
            self.lbl_scan_counted.setText(f"Compte: {counted}")
            self.lbl_scan_difference.setText(f"Ecart: {difference}")
            self.lbl_scan_inventory.setText(f"Stock: #{inventory} | Emplacement: {location}")
            return

        if extra:
            self._set_scan_state("error")
            item_type = str(extra.get("observed_item_type") or "WEIGHT").upper()
            measure = _fmt_qty(extra.get("observed_quantity")) if item_type == "PIECE" else _fmt_weight(extra.get("observed_weight"))
            product = extra.get("observed_name") or "-"
            linked = extra.get("linked_inventory_id") or "-"
            status = str(extra.get("status") or "NEW")
            self.lbl_scan_status.setText(f"Derniere lecture: {barcode} | Element en trop")
            self.lbl_scan_product.setText(f"Produit: {product}")
            self.lbl_scan_supplier.setText("Fournisseur: -")
            self.lbl_scan_category.setText(f"Categorie: {extra.get('category_name') or extra.get('category_id') or '-'}")
            self.lbl_scan_metal.setText(f"Titre: {_metal_label(extra)}")
            self.lbl_scan_pricing.setText("Prix: -")
            self.lbl_scan_expected.setText("Attendu: non present dans la session")
            self.lbl_scan_counted.setText(f"Compte: {measure}")
            self.lbl_scan_difference.setText(f"Ecart: + {measure}")
            self.lbl_scan_inventory.setText(f"Stock lie: #{linked} | Etat: {status}")
            return

        self._set_scan_state("error")
        self.lbl_scan_status.setText(f"Derniere lecture: {barcode} | {result or 'Non traite'}")
        self.lbl_scan_product.setText("Produit: introuvable")
        self.lbl_scan_supplier.setText("Fournisseur: -")
        self.lbl_scan_category.setText("Categorie: -")
        self.lbl_scan_metal.setText("Titre: -")
        self.lbl_scan_pricing.setText("Prix: -")
        self.lbl_scan_expected.setText("Attendu: -")
        self.lbl_scan_counted.setText("Compte: -")
        self.lbl_scan_difference.setText("Ecart: -")
        self.lbl_scan_inventory.setText("Stock: -")

    def _select_barcode_row(self, barcode: str, result: str):
        self.count_lists_tabs.setCurrentIndex(0)
        if result == "EXTRA":
            return self._select_table_row_by_barcode(self.checked_items_table, barcode, 1)
        selected = self._select_table_row_by_barcode(self.checked_items_table, barcode, 1)
        if not selected:
            selected = self._select_table_row_by_barcode(self.remaining_items_table, barcode, 1)
        return selected

    @staticmethod
    def _select_table_row_by_barcode(table: QTableWidget, barcode: str, column: int) -> bool:
        barcode = str(barcode or "").strip()
        if not barcode:
            return False
        for row in range(table.rowCount()):
            cell = table.item(row, column)
            if cell and cell.text().strip() == barcode:
                table.selectRow(row)
                table.scrollToItem(cell)
                return True
        return False

    def refresh_adjustments(self):
        session_id = self.current_session_id()
        if not session_id:
            self.adjustments_table.setRowCount(0)
            return
        service = self._service()
        try:
            rows = service.get_adjustments(session_id)
        except Exception:
            rows = []
        self.adjustments_table.setRowCount(0)
        for adjustment in rows:
            row = self.adjustments_table.rowCount()
            self.adjustments_table.insertRow(row)
            values = [
                adjustment.get("id"),
                str(adjustment.get("created_at") or adjustment.get("applied_at") or "")[:16],
                adjustment.get("action_type") or "",
                adjustment.get("inventory_name") or adjustment.get("inventory_id") or "",
                adjustment.get("count_item_id") or "",
                adjustment.get("extra_item_id") or "",
                adjustment.get("applied_by_username") or adjustment.get("applied_by_user_id") or "",
                adjustment.get("notes") or "",
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value or ""))
                if column == 0:
                    cell.setData(Qt.UserRole, adjustment)
                self.adjustments_table.setItem(row, column, cell)

    def _selected_count_item(self, table: Optional[QTableWidget] = None):
        table = table or self.checked_items_table
        row = table.currentRow()
        if row < 0:
            return None
        cell = table.item(row, 0)
        data = cell.data(Qt.UserRole) if cell else None
        return data if isinstance(data, dict) else None

    def _active_count_table(self):
        if hasattr(self, "count_lists_tabs"):
            table = self.count_lists_tabs.currentWidget()
            if isinstance(table, QTableWidget):
                return table
        return self.checked_items_table

    def _active_count_item(self):
        for table in (
            self._active_count_table(),
            self.checked_items_table,
            self.remaining_items_table,
        ):
            item = self._selected_count_item(table)
            if item:
                return item
        return None

    def _selected_extra(self):
        row = self.extras_table.currentRow()
        if row < 0:
            return None
        cell = self.extras_table.item(row, 0)
        data = cell.data(Qt.UserRole) if cell else None
        return data if isinstance(data, dict) else None

    def _on_count_item_selected(self):
        sender = self.sender()
        table = sender if isinstance(sender, QTableWidget) else self._active_count_table()
        item = self._selected_count_item(table)
        self._update_actions()

    def _on_difference_item_selected(self):
        item = self._selected_count_item(self.difference_table)
        self._fill_count_controls(item)
        self._update_actions()

    def _fill_count_controls(self, item: Optional[Dict[str, Any]]):
        if not item:
            return
        item_type = str(item.get("snapshot_item_type") or "WEIGHT").upper()
        if item_type == "PIECE":
            self.counted_quantity.setValue(_as_int(item.get("counted_quantity") or item.get("expected_remaining_quantity")))
            self.counted_weight.setValue(0)
        else:
            self.counted_weight.setValue(_as_float(item.get("counted_weight") or item.get("expected_remaining_weight")))
            self.counted_quantity.setValue(0)

    def new_session(self):
        service = self._service()
        count_id = service.create_session(
            user_id=self._user_id(),
            notes="",
            auto_snapshot=False,
            allow_parallel=False,
        )
        if not count_id:
            QMessageBox.warning(
                self,
                "Inventaire physique",
                "Impossible de creer la session. Une session ouverte existe peut-etre deja.",
            )
            return
        session = service.get_session(count_id) if hasattr(service, "get_session") else {"id": count_id}
        self.current_session = dict(session or {"id": count_id})
        self.refresh_data()
        self.open_selected_session()

    def apply_session_status(self):
        session_id = self.current_session_id()
        if not session_id:
            QMessageBox.warning(self, "Inventaire physique", "Veuillez selectionner une session.")
            return
        target_status = self.session_target_status.currentData()
        if not target_status:
            return
        current_status = str((self.current_session or {}).get("status") or "").upper()
        if current_status == target_status:
            return
        target_label = self.session_target_status.currentText()
        reply = QMessageBox.question(
            self,
            "Inventaire physique",
            f"Changer l'etat de la session vers {target_label} ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        ok = self._service().set_session_status(session_id, target_status, user_id=self._user_id())
        if not ok:
            QMessageBox.critical(self, "Inventaire physique", "Impossible de changer l'etat de la session.")
            return
        self.refresh_data()
        if self.stack.currentIndex() == 1:
            self._load_session_details(session_id)

    def start_session(self):
        self._call_session_action("start_session", "Demarrer cette session ?")

    def send_to_review(self):
        self._call_session_action("send_to_review", "Envoyer en revue et marquer les non comptes comme manquants ?")

    def close_session(self):
        self._call_session_action("close_session", "Cloturer l'inventaire ? Les elements non comptes seront marques manquants.", user_id=True)

    def cancel_session(self):
        self._call_session_action("cancel_session", "Annuler cette session ?", user_id=True)

    def delete_draft_session(self):
        self._call_session_action("delete_draft_session", "Supprimer ce brouillon ?", confirm_only_draft=True)

    def _call_session_action(self, method_name, question, user_id=False, confirm_only_draft=False):
        session_id = self.current_session_id()
        if not session_id:
            return
        if confirm_only_draft and str(self.current_session.get("status") or "") != "DRAFT":
            QMessageBox.warning(self, "Inventaire physique", "Seuls les brouillons peuvent etre supprimes.")
            return
        reply = QMessageBox.question(self, "Inventaire physique", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        service = self._service()
        method = getattr(service, method_name)
        ok = method(session_id, self._user_id()) if user_id else method(session_id)
        if not ok:
            QMessageBox.critical(self, "Inventaire physique", "Operation impossible.")
            return
        if method_name in {"close_session", "cancel_session", "delete_draft_session"}:
            self.stack.setCurrentIndex(0)
            if method_name == "delete_draft_session":
                self.current_session = {}
        self.refresh_data()
        if self.stack.currentIndex() == 1:
            self._load_session_details(session_id)
            self.barcode_input.setFocus()

    def count_barcode(self, *_args):
        if self._barcode_processing:
            return
        self._barcode_scan_timer.stop()
        session_id = self.current_session_id()
        barcode = self.barcode_input.text().strip()
        if not session_id or not barcode:
            return
        self._barcode_processing = True
        try:
            result = self._service().count_barcode(session_id, barcode, user_id=self._user_id())
            if not result:
                self._show_scan_result("Erreur lecture", barcode)
                self.barcode_input.clear()
                self.barcode_input.setFocus()
                return
            item, extra = self._fetch_scan_record(session_id, barcode, result)
            self.barcode_input.clear()
            self._load_session_details(session_id)
            self._show_scan_result(result, barcode, item=item, extra=extra)
            self._select_barcode_row(barcode, result)
            self.barcode_input.setFocus()
        finally:
            self._barcode_processing = False

    def count_selected_item(self):
        item = self._active_count_item()
        if not item:
            return
        item_type = str(item.get("snapshot_item_type") or "WEIGHT").upper()
        ok = self._service().count_item(
            int(item["id"]),
            counted_weight=self.counted_weight.value() if item_type == "WEIGHT" else None,
            counted_quantity=self.counted_quantity.value() if item_type == "PIECE" else None,
            user_id=self._user_id(),
        )
        if not ok:
            QMessageBox.critical(self, "Inventaire physique", "Impossible de compter l'article.")
            return
        self._load_session_details(self.current_session_id())

    def mark_selected_missing(self):
        item = self._active_count_item()
        if item and self._service().mark_item_missing(int(item["id"]), user_id=self._user_id()):
            self._load_session_details(self.current_session_id())

    def ignore_selected_item(self):
        item = self._active_count_item()
        if item and self._service().ignore_count_item(int(item["id"]), user_id=self._user_id()):
            self._load_session_details(self.current_session_id())

    def reset_selected_item(self):
        item = self._active_count_item()
        if item and self._service().reset_count_item(int(item["id"])):
            self._load_session_details(self.current_session_id())

    def add_extra_item(self):
        session_id = self.current_session_id()
        if not session_id:
            return
        extra_id = self._service().add_extra_item(
            session_id,
            observed_barcode=None,
            observed_name=self.extra_name.text().strip() or None,
            observed_item_type=self.extra_type.currentData(),
            observed_weight=self.extra_weight.value(),
            observed_quantity=self.extra_quantity.value(),
            user_id=self._user_id(),
        )
        if not extra_id:
            QMessageBox.critical(self, "Inventaire physique", "Impossible d'ajouter l'element en trop.")
            return
        self.extra_name.clear()
        self.extra_weight.setValue(0)
        self.extra_quantity.setValue(1)
        self._load_session_details(session_id)

    def create_stock_from_extra(self):
        extra = self._selected_extra()
        session_id = self.current_session_id()
        if not extra or not session_id:
            return
        reply = QMessageBox.question(
            self,
            "Inventaire physique",
            "Creer un article stock a partir de cet element physique ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        adjustment_id = self._service().apply_adjustment(
            session_id,
            "CREATE_INVENTORY",
            extra_item_id=int(extra["id"]),
            payload={
                "name": extra.get("observed_name"),
                "barcode": extra.get("observed_barcode"),
                "item_type": extra.get("observed_item_type"),
                "weight": extra.get("observed_weight"),
                "quantity": extra.get("observed_quantity"),
                "category_id": extra.get("category_id"),
                "metal_type_id": extra.get("metal_type_id"),
                "location_id": extra.get("location_id"),
            },
            user_id=self._user_id(),
        )
        if not adjustment_id:
            QMessageBox.critical(self, "Inventaire physique", "Impossible de creer le stock.")
            return
        self._load_session_details(session_id)

    def ignore_selected_extra(self):
        extra = self._selected_extra()
        if extra and self._service().ignore_extra_item(int(extra["id"])):
            self._load_session_details(self.current_session_id())

    def mark_selected_lost(self):
        item = self._active_count_item()
        session_id = self.current_session_id()
        if not item or not session_id:
            return
        reply = QMessageBox.question(
            self,
            "Inventaire physique",
            "Marquer cet article comme perdu dans le stock ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        adjustment_id = self._service().apply_adjustment(
            session_id,
            "MARK_LOST",
            count_item_id=int(item["id"]),
            user_id=self._user_id(),
        )
        if not adjustment_id:
            QMessageBox.critical(self, "Inventaire physique", "Correction impossible.")
            return
        self._load_session_details(session_id)

    def adjust_selected_item(self):
        item = self._active_count_item()
        if item:
            self._open_adjustment_dialog(item=item)

    def adjust_selected_extra(self):
        extra = self._selected_extra()
        if extra:
            self._open_adjustment_dialog(extra=extra)

    def _open_adjustment_dialog(self, item=None, extra=None):
        session_id = self.current_session_id()
        if not session_id:
            return
        dialog = self._bind_dialog(
            InventoryAdjustmentDialog(self.manager, self, item=item, extra=extra),
            "inventory_count_adjust",
            "Correction inventaire",
        )
        if dialog.exec() != QDialog.Accepted:
            return
        adjustment_id = self._service().apply_adjustment(
            session_id,
            dialog.action_type(),
            count_item_id=int(item["id"]) if item else None,
            extra_item_id=int(extra["id"]) if extra else None,
            payload=dialog.payload(),
            user_id=self._user_id(),
            notes=dialog.notes_text(),
        )
        if not adjustment_id:
            QMessageBox.critical(self, "Inventaire physique", "Correction impossible.")
            return
        self._load_session_details(session_id)

    def _update_actions(self):
        has_session = bool(self.current_session_id())
        status = str((self.current_session or {}).get("status") or "").upper()
        open_for_count = has_session and status in {"DRAFT", "COUNTING", "REVIEW"}

        self.btn_open_session.setEnabled(has_session)
        self.btn_apply_session_status.setEnabled(has_session)
        self.btn_scan.setEnabled(open_for_count)
