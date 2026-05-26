"""Sidebar, tab ordering and action-zone layout designer operations."""

from __future__ import annotations

import copy
import re

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QInputDialog,
    QMessageBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from permissions_catalog import load_auto_permission_items
from ui.ui_customization import (
    DEFAULT_LAYOUT_STRUCTURE,
    DEFAULT_SIDEBAR_ITEMS,
    DEFAULT_TAB_LAYOUTS,
    layout_structure,
)


class InterfaceCustomizationLayoutMixin:
    """Manage structural layout choices independent of per-element editing."""

    def _build_sidebar_designer_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Menu lateral")
        title.setObjectName("sectionTitle")
        self.lbl_sidebar_layout_summary = QLabel("0 groupe")
        self.lbl_sidebar_layout_summary.setObjectName("mutedLabel")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.lbl_sidebar_layout_summary)
        layout.addLayout(header)

        actions = QHBoxLayout()
        self.btn_sidebar_add_group = self._make_button("Groupe +", "fa5s.plus")
        self.btn_sidebar_add_group.clicked.connect(self.add_sidebar_group)
        self.btn_sidebar_rename_group = self._make_button("Renommer groupe", "fa5s.pen")
        self.btn_sidebar_rename_group.clicked.connect(self.rename_sidebar_group)
        self.btn_sidebar_move_up = self._make_button("Monter", "fa5s.arrow-up")
        self.btn_sidebar_move_up.clicked.connect(lambda: self.move_sidebar_selection(-1))
        self.btn_sidebar_move_down = self._make_button("Descendre", "fa5s.arrow-down")
        self.btn_sidebar_move_down.clicked.connect(lambda: self.move_sidebar_selection(1))
        self.btn_sidebar_move_group = self._make_button("Changer groupe", "fa5s.exchange-alt")
        self.btn_sidebar_move_group.clicked.connect(self.move_sidebar_item_to_group)
        self.btn_sidebar_toggle_hidden = self._make_button("Afficher/Masquer", "fa5s.eye-slash")
        self.btn_sidebar_toggle_hidden.clicked.connect(self.toggle_sidebar_item_hidden)
        self.btn_sidebar_reset = self._make_button("Reset sidebar", "fa5s.undo")
        self.btn_sidebar_reset.clicked.connect(self.reset_sidebar_layout)
        actions.addWidget(self.btn_sidebar_add_group)
        actions.addWidget(self.btn_sidebar_rename_group)
        actions.addWidget(self.btn_sidebar_move_up)
        actions.addWidget(self.btn_sidebar_move_down)
        actions.addWidget(self.btn_sidebar_move_group)
        actions.addWidget(self.btn_sidebar_toggle_hidden)
        actions.addStretch()
        actions.addWidget(self.btn_sidebar_reset)
        layout.addLayout(actions)

        self.tree_sidebar_layout = QTreeWidget()
        self.tree_sidebar_layout.setColumnCount(3)
        self.tree_sidebar_layout.setHeaderLabels(["Sidebar", "Etat", "Cle"])
        self.tree_sidebar_layout.setAlternatingRowColors(True)
        self.tree_sidebar_layout.setUniformRowHeights(True)
        self.tree_sidebar_layout.itemSelectionChanged.connect(self.on_sidebar_layout_selected)
        self.tree_sidebar_layout.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree_sidebar_layout.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree_sidebar_layout.header().setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.tree_sidebar_layout, 1)
        return page

    def _build_tabs_designer_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Tabs par interface")
        title.setObjectName("sectionTitle")
        self.lbl_tabs_layout_summary = QLabel("0 tab")
        self.lbl_tabs_layout_summary.setObjectName("mutedLabel")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.lbl_tabs_layout_summary)
        layout.addLayout(header)

        toolbar = QHBoxLayout()
        self.cmb_tabs_page = QComboBox()
        for page_key, tabs in DEFAULT_TAB_LAYOUTS.items():
            self.cmb_tabs_page.addItem(self._page_label_for_key(page_key), page_key)
        self.cmb_tabs_page.currentIndexChanged.connect(self.refresh_tabs_layout_tree)
        self.btn_tab_move_up = self._make_button("Monter", "fa5s.arrow-up")
        self.btn_tab_move_up.clicked.connect(lambda: self.move_tab_layout_selection(-1))
        self.btn_tab_move_down = self._make_button("Descendre", "fa5s.arrow-down")
        self.btn_tab_move_down.clicked.connect(lambda: self.move_tab_layout_selection(1))
        self.btn_tab_toggle_mode = self._make_button("Normal/Avance", "fa5s.layer-group")
        self.btn_tab_toggle_mode.clicked.connect(self.toggle_tab_advanced_mode)
        self.btn_tab_toggle_hidden = self._make_button("Afficher/Masquer", "fa5s.eye-slash")
        self.btn_tab_toggle_hidden.clicked.connect(self.toggle_tab_hidden)
        self.btn_tabs_reset = self._make_button("Reset tabs", "fa5s.undo")
        self.btn_tabs_reset.clicked.connect(self.reset_tabs_layout)
        toolbar.addWidget(QLabel("Interface"))
        toolbar.addWidget(self.cmb_tabs_page, 1)
        toolbar.addWidget(self.btn_tab_move_up)
        toolbar.addWidget(self.btn_tab_move_down)
        toolbar.addWidget(self.btn_tab_toggle_mode)
        toolbar.addWidget(self.btn_tab_toggle_hidden)
        toolbar.addStretch()
        toolbar.addWidget(self.btn_tabs_reset)
        layout.addLayout(toolbar)

        self.tree_tabs_layout = QTreeWidget()
        self.tree_tabs_layout.setColumnCount(4)
        self.tree_tabs_layout.setHeaderLabels(["Tab", "Mode", "Etat", "Cle"])
        self.tree_tabs_layout.setAlternatingRowColors(True)
        self.tree_tabs_layout.setUniformRowHeights(True)
        self.tree_tabs_layout.itemSelectionChanged.connect(self.on_tabs_layout_selected)
        self.tree_tabs_layout.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree_tabs_layout.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree_tabs_layout.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree_tabs_layout.header().setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.tree_tabs_layout, 1)
        return page

    def _build_button_zones_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Zones d'actions")
        title.setObjectName("sectionTitle")
        self.lbl_button_zones_summary = QLabel("0 action")
        self.lbl_button_zones_summary.setObjectName("mutedLabel")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.lbl_button_zones_summary)
        layout.addLayout(header)

        toolbar = QHBoxLayout()
        self.inp_button_zone_search = QLineEdit()
        self.inp_button_zone_search.setPlaceholderText("Rechercher bouton/action ou cle...")
        self.inp_button_zone_search.setClearButtonEnabled(True)
        self.inp_button_zone_search.textChanged.connect(self.refresh_button_zone_tree)
        self.cmb_button_zone = QComboBox()
        self.cmb_button_zone.addItems(["normal", "primary", "secondary", "tools", "danger"])
        self.btn_button_zone_save = self._make_button("Appliquer zone", "fa5s.save", primary=True)
        self.btn_button_zone_save.clicked.connect(self.save_button_zone)
        self.btn_button_zone_toggle_hidden = self._make_button("Afficher/Masquer", "fa5s.eye-slash")
        self.btn_button_zone_toggle_hidden.clicked.connect(self.toggle_button_zone_hidden)
        self.btn_button_zone_reset = self._make_button("Reset element", "fa5s.undo")
        self.btn_button_zone_reset.clicked.connect(self.reset_button_zone_item)
        toolbar.addWidget(self.inp_button_zone_search, 1)
        toolbar.addWidget(QLabel("Zone"))
        toolbar.addWidget(self.cmb_button_zone)
        toolbar.addWidget(self.btn_button_zone_save)
        toolbar.addWidget(self.btn_button_zone_toggle_hidden)
        toolbar.addWidget(self.btn_button_zone_reset)
        layout.addLayout(toolbar)

        self.tree_button_zones = QTreeWidget()
        self.tree_button_zones.setColumnCount(4)
        self.tree_button_zones.setHeaderLabels(["Bouton / action", "Zone", "Etat", "Cle"])
        self.tree_button_zones.setAlternatingRowColors(True)
        self.tree_button_zones.setUniformRowHeights(True)
        self.tree_button_zones.itemSelectionChanged.connect(self.on_button_zone_selected)
        self.tree_button_zones.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree_button_zones.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree_button_zones.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree_button_zones.header().setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.tree_button_zones, 1)
        return page

    def _layout_config(self):
        return layout_structure(self.ui_config)

    def refresh_layout_designers(self):
        self.refresh_sidebar_layout_tree()
        self.refresh_tabs_layout_tree()
        self.refresh_button_zone_tree()

    def refresh_sidebar_layout_tree(self):
        if not hasattr(self, "tree_sidebar_layout"):
            return
        sidebar = self._layout_config().get("sidebar", {})
        hidden = set(sidebar.get("hidden", []))
        catalog = {item["key"]: item for item in DEFAULT_SIDEBAR_ITEMS}

        self.tree_sidebar_layout.blockSignals(True)
        self.tree_sidebar_layout.clear()
        group_count = 0
        item_count = 0
        for group in sidebar.get("groups", []):
            group_count += 1
            group_item = QTreeWidgetItem(self.tree_sidebar_layout)
            group_item.setText(0, group.get("label", group.get("id", "")))
            group_item.setText(1, "Groupe")
            group_item.setText(2, group.get("id", ""))
            group_item.setData(0, Qt.UserRole, {"type": "group", "group_id": group.get("id")})
            group_item.setIcon(0, qta.icon("fa5s.folder", color="#007572"))
            for key in group.get("items", []):
                item_count += 1
                item_data = catalog.get(key, {"key": key, "label": key, "icon": "fa5s.circle"})
                child = QTreeWidgetItem(group_item)
                child.setText(0, item_data.get("label", key))
                child.setText(1, "Masque" if key in hidden else "Visible")
                child.setText(2, key)
                child.setData(0, Qt.UserRole, {"type": "sidebar_item", "key": key, "group_id": group.get("id")})
                child.setIcon(0, qta.icon(item_data.get("icon", "fa5s.circle"), color="#546e7a"))
                if key in hidden:
                    child.setForeground(0, QBrush(QColor("#9aa6b2")))
                    child.setForeground(1, QBrush(QColor("#b45309")))
        self.tree_sidebar_layout.expandAll()
        self.tree_sidebar_layout.blockSignals(False)
        if hasattr(self, "lbl_sidebar_layout_summary"):
            self.lbl_sidebar_layout_summary.setText(
                f"{group_count} groupe(s) - {item_count} bouton(s) - {len(hidden)} masque(s)"
            )

    def add_sidebar_group(self):
        name, ok = QInputDialog.getText(self, "Sidebar", "Nom du groupe :")
        if not ok or not str(name).strip():
            return
        group_id = self._unique_layout_id(self._slug(str(name)), self._sidebar_group_ids())
        self._layout_config()["sidebar"]["groups"].append({"id": group_id, "label": str(name).strip(), "items": []})
        self._save_layout_designer_change()

    def rename_sidebar_group(self):
        data = self._current_sidebar_tree_data()
        if data.get("type") != "group":
            return
        group = self._sidebar_group_by_id(data.get("group_id"))
        if not group:
            return
        name, ok = QInputDialog.getText(self, "Sidebar", "Nom du groupe :", text=group.get("label", ""))
        if not ok or not str(name).strip():
            return
        group["label"] = str(name).strip()
        self._save_layout_designer_change()

    def move_sidebar_selection(self, direction):
        data = self._current_sidebar_tree_data()
        if not data:
            return
        groups = self._layout_config()["sidebar"]["groups"]
        if data.get("type") == "group":
            self._move_list_item(groups, self._sidebar_group_index(data.get("group_id")), direction)
        elif data.get("type") == "sidebar_item":
            group = self._sidebar_group_by_id(data.get("group_id"))
            if group:
                self._move_list_item(group["items"], group.get("items", []).index(data.get("key")), direction)
        self._save_layout_designer_change()

    def move_sidebar_item_to_group(self):
        data = self._current_sidebar_tree_data()
        if data.get("type") != "sidebar_item":
            return
        groups = self._layout_config()["sidebar"]["groups"]
        choices = [group.get("label", group.get("id", "")) for group in groups]
        if not choices:
            return
        label, ok = QInputDialog.getItem(self, "Sidebar", "Deplacer vers :", choices, 0, False)
        if not ok:
            return
        target = next((group for group in groups if group.get("label") == label), None)
        source = self._sidebar_group_by_id(data.get("group_id"))
        key = data.get("key")
        if not target or not source or key not in source.get("items", []):
            return
        source["items"].remove(key)
        if key not in target["items"]:
            target["items"].append(key)
        self._save_layout_designer_change()

    def toggle_sidebar_item_hidden(self):
        data = self._current_sidebar_tree_data()
        if data.get("type") == "sidebar_item":
            self._toggle_key_in_list(self._layout_config()["sidebar"].setdefault("hidden", []), data.get("key"))
            self._save_layout_designer_change()

    def reset_sidebar_layout(self):
        if QMessageBox.question(self, "Sidebar", "Restaurer la structure standard du sidebar ?") != QMessageBox.Yes:
            return
        self._layout_config()["sidebar"] = copy.deepcopy(DEFAULT_LAYOUT_STRUCTURE["sidebar"])
        self._save_layout_designer_change()

    def refresh_tabs_layout_tree(self):
        if not hasattr(self, "tree_tabs_layout"):
            return
        page_key = self.cmb_tabs_page.currentData() if hasattr(self, "cmb_tabs_page") else ""
        page_layout = self._layout_config().get("tabs", {}).get(page_key, {})
        known_tabs = {item["key"]: item for item in DEFAULT_TAB_LAYOUTS.get(page_key, [])}
        order = [key for key in page_layout.get("order", []) if key in known_tabs]
        advanced = set(page_layout.get("advanced", []))
        hidden = set(page_layout.get("hidden", []))

        self.tree_tabs_layout.blockSignals(True)
        self.tree_tabs_layout.clear()
        for key in order:
            tab = known_tabs[key]
            item = QTreeWidgetItem(self.tree_tabs_layout)
            item.setText(0, tab.get("label", key))
            item.setText(1, "Avance" if key in advanced else "Normal")
            item.setText(2, "Masque" if key in hidden else "Visible")
            item.setText(3, key)
            item.setData(0, Qt.UserRole, key)
            item.setIcon(0, qta.icon("fa5s.folder", color="#546e7a"))
            if key in hidden:
                item.setForeground(0, QBrush(QColor("#9aa6b2")))
                item.setForeground(2, QBrush(QColor("#b45309")))
        self.tree_tabs_layout.blockSignals(False)
        if hasattr(self, "lbl_tabs_layout_summary"):
            self.lbl_tabs_layout_summary.setText(
                f"{len(order)} tab(s) - {len(advanced)} avance - {len(hidden)} masque(s)"
            )

    def move_tab_layout_selection(self, direction):
        key = self._current_tabs_key()
        page_key = self.cmb_tabs_page.currentData()
        if key and page_key:
            order = self._layout_config()["tabs"][page_key]["order"]
            self._move_list_item(order, order.index(key), direction)
            self._save_layout_designer_change()

    def toggle_tab_advanced_mode(self):
        key = self._current_tabs_key()
        page_key = self.cmb_tabs_page.currentData()
        if key and page_key:
            self._toggle_key_in_list(self._layout_config()["tabs"][page_key].setdefault("advanced", []), key)
            self._save_layout_designer_change()

    def toggle_tab_hidden(self):
        key = self._current_tabs_key()
        page_key = self.cmb_tabs_page.currentData()
        if key and page_key:
            self._toggle_key_in_list(self._layout_config()["tabs"][page_key].setdefault("hidden", []), key)
            self._save_layout_designer_change()

    def reset_tabs_layout(self):
        page_key = self.cmb_tabs_page.currentData()
        if page_key:
            self._layout_config()["tabs"][page_key] = copy.deepcopy(DEFAULT_LAYOUT_STRUCTURE["tabs"][page_key])
            self._save_layout_designer_change()

    def on_sidebar_layout_selected(self):
        data = self._current_sidebar_tree_data()
        key = str(data.get("key") or "")
        if key and key in self._records_by_key:
            self._select_structure_key(key)

    def on_tabs_layout_selected(self):
        key = self._current_tabs_key()
        if key and key in self._records_by_key:
            self._select_structure_key(key)

    def refresh_button_zone_tree(self):
        if not hasattr(self, "tree_button_zones"):
            return
        query = self._normalise_structure_search(self.inp_button_zone_search.text())
        layout = self._layout_config()
        zones = layout.get("button_zones", {})
        hidden = set(layout.get("hidden_elements", []))
        records = [
            record for record in load_auto_permission_items()
            if self._record_type(record) in {"button", "action"}
        ]
        self.tree_button_zones.blockSignals(True)
        self.tree_button_zones.clear()
        displayed_count = 0
        for record in sorted(records, key=lambda item: (self._record_parent(item), self._record_label(item))):
            if query and not self._record_matches_structure_query(record, query):
                continue
            displayed_count += 1
            key = record.get("key")
            item = QTreeWidgetItem(self.tree_button_zones)
            item.setText(0, self._record_label(record))
            item.setText(1, zones.get(key, "normal"))
            item.setText(2, "Masque" if key in hidden else "Visible")
            item.setText(3, key)
            item.setData(0, Qt.UserRole, key)
            item.setIcon(0, qta.icon("fa5s.mouse-pointer", color="#546e7a"))
            if key in hidden:
                item.setForeground(0, QBrush(QColor("#9aa6b2")))
                item.setForeground(2, QBrush(QColor("#b45309")))
        self.tree_button_zones.blockSignals(False)
        if hasattr(self, "lbl_button_zones_summary"):
            configured_count = sum(1 for value in zones.values() if value and value != "normal")
            self.lbl_button_zones_summary.setText(
                f"{displayed_count} action(s) - {configured_count} zone(s) - {len(hidden)} masque(s)"
            )

    def on_button_zone_selected(self):
        key = self._current_button_zone_key()
        if not key:
            return
        zone = self._layout_config().get("button_zones", {}).get(key, "normal")
        index = self.cmb_button_zone.findText(zone)
        self.cmb_button_zone.setCurrentIndex(index if index >= 0 else 0)
        if key in self._records_by_key:
            self._select_structure_key(key)

    def save_button_zone(self):
        key = self._current_button_zone_key()
        if not key:
            return
        zones = self._layout_config().setdefault("button_zones", {})
        zone = self.cmb_button_zone.currentText()
        if zone == "normal":
            zones.pop(key, None)
        else:
            zones[key] = zone
        self._save_layout_designer_change()

    def toggle_button_zone_hidden(self):
        key = self._current_button_zone_key()
        if key:
            self._toggle_key_in_list(self._layout_config().setdefault("hidden_elements", []), key)
            self._save_layout_designer_change()

    def reset_button_zone_item(self):
        key = self._current_button_zone_key()
        if not key:
            return
        layout = self._layout_config()
        layout.setdefault("button_zones", {}).pop(key, None)
        if key in layout.setdefault("hidden_elements", []):
            layout["hidden_elements"].remove(key)
        self._save_layout_designer_change()

    def _save_layout_designer_change(self):
        self.apply_now()
        self.refresh_layout_designers()

    def _current_sidebar_tree_data(self):
        item = self.tree_sidebar_layout.currentItem() if hasattr(self, "tree_sidebar_layout") else None
        return item.data(0, Qt.UserRole) if item else {}

    def _current_tabs_key(self):
        item = self.tree_tabs_layout.currentItem() if hasattr(self, "tree_tabs_layout") else None
        return str(item.data(0, Qt.UserRole) or "") if item else ""

    def _current_button_zone_key(self):
        item = self.tree_button_zones.currentItem() if hasattr(self, "tree_button_zones") else None
        return str(item.data(0, Qt.UserRole) or "") if item else ""

    def _sidebar_group_ids(self):
        return [group.get("id") for group in self._layout_config()["sidebar"].get("groups", [])]

    def _sidebar_group_index(self, group_id):
        for index, group in enumerate(self._layout_config()["sidebar"].get("groups", [])):
            if group.get("id") == group_id:
                return index
        return -1

    def _sidebar_group_by_id(self, group_id):
        index = self._sidebar_group_index(group_id)
        groups = self._layout_config()["sidebar"].get("groups", [])
        return groups[index] if 0 <= index < len(groups) else None

    def _move_list_item(self, values, index, direction):
        target = index + direction
        if index < 0 or target < 0 or target >= len(values):
            return False
        values[index], values[target] = values[target], values[index]
        return True

    def _toggle_key_in_list(self, values, key):
        if key in values:
            values.remove(key)
        else:
            values.append(key)

    def _unique_layout_id(self, base, existing):
        base = base or "group"
        candidate = base
        counter = 2
        while candidate in existing:
            candidate = f"{base}_{counter}"
            counter += 1
        return candidate

    def _slug(self, value):
        return re.sub(r"[^a-z0-9_]+", "_", str(value or "").strip().lower()).strip("_") or "group"

    def _page_label_for_key(self, key):
        for item in DEFAULT_SIDEBAR_ITEMS:
            if item.get("key") == key:
                return item.get("label", key)
        return key
