"""Functional element tree and override editor for interface customization."""

from __future__ import annotations

import unicodedata

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSplitter,
    QTabWidget,
    QHeaderView,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from permissions_catalog import get_permission_tree, load_auto_permission_items


class InterfaceCustomizationStructureMixin:
    """Build and manage the discovered-element structure editor."""

    def _build_structure_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.lbl_structure_summary = QLabel("Aucun element charge.")
        self.lbl_structure_summary.setObjectName("mutedLabel")
        layout.addWidget(self.lbl_structure_summary)

        if not self.structure_only:
            self.lbl_structure_summary.setText("Designer structure disponible en vue large.")
            panel = QFrame()
            panel.setObjectName("panel")
            panel_layout = QVBoxLayout(panel)
            panel_layout.setContentsMargins(18, 18, 18, 18)
            panel_layout.setSpacing(12)

            title = QLabel("Designer structure")
            title.setObjectName("sectionTitle")
            self.lbl_structure_launcher_summary = QLabel("Sidebar, tabs et zones de boutons")
            self.lbl_structure_launcher_summary.setObjectName("mutedLabel")
            self.btn_open_structure_designer = self._make_button("Ouvrir en grand", "fa5s.external-link-alt", primary=True)
            self.btn_open_structure_designer.clicked.connect(self.open_structure_designer_dialog)
            panel_layout.addWidget(title)
            panel_layout.addWidget(self.lbl_structure_launcher_summary)
            panel_layout.addWidget(self.btn_open_structure_designer)
            panel_layout.addStretch()
            layout.addWidget(panel, 1)
            return page

        toolbar_panel = QFrame()
        toolbar_panel.setObjectName("structureToolbar")
        toolbar = QHBoxLayout(toolbar_panel)
        toolbar.setContentsMargins(10, 8, 10, 8)
        toolbar.setSpacing(8)
        self.btn_refresh_structure = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh_structure.clicked.connect(self.refresh_structure)
        self.inp_structure_search = QLineEdit()
        self.inp_structure_search.setPlaceholderText("Rechercher nom, cle technique, source...")
        self.inp_structure_search.setClearButtonEnabled(True)
        self.inp_structure_search.textChanged.connect(self.filter_structure)
        self.cmb_structure_type = QComboBox()
        self.cmb_structure_type.addItems([
            "Tous",
            "navigation",
            "tab",
            "button",
            "action",
            "data_container",
            "display_field",
            "table_column",
            "group",
        ])
        self.cmb_structure_type.currentTextChanged.connect(self.filter_structure)
        self.chk_structure_modified_only = QCheckBox("Modifies seulement")
        self.chk_structure_modified_only.toggled.connect(self.filter_structure)
        self.btn_expand_structure = self._make_button("Tout ouvrir", "fa5s.expand")
        self.btn_expand_structure.clicked.connect(lambda: self.tree_structure.expandAll())
        self.btn_collapse_structure = self._make_button("Refermer", "fa5s.compress")
        self.btn_collapse_structure.clicked.connect(lambda: self.tree_structure.collapseAll())
        toolbar.addWidget(self.btn_refresh_structure)
        toolbar.addWidget(self.inp_structure_search, 1)
        toolbar.addWidget(self.cmb_structure_type)
        toolbar.addWidget(self.chk_structure_modified_only)
        toolbar.addWidget(self.btn_expand_structure)
        toolbar.addWidget(self.btn_collapse_structure)
        layout.addWidget(toolbar_panel)

        workspace_splitter = QSplitter(Qt.Horizontal)
        workspace_splitter.setChildrenCollapsible(False)
        layout.addWidget(workspace_splitter, 1)

        left = QFrame()
        left.setObjectName("panel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(8)
        left_header = QHBoxLayout()
        left_title = QLabel("Catalogue complet")
        left_title.setObjectName("sectionTitle")
        self.lbl_structure_count_pill = QLabel("0 element")
        self.lbl_structure_count_pill.setObjectName("countPill")
        left_header.addWidget(left_title)
        left_header.addStretch()
        left_header.addWidget(self.lbl_structure_count_pill)
        left_layout.addLayout(left_header)

        self.tree_structure = QTreeWidget()
        self.tree_structure.setColumnCount(3)
        self.tree_structure.setHeaderLabels(["Element", "Etat", "Cle technique"])
        self.tree_structure.setAlternatingRowColors(True)
        self.tree_structure.setUniformRowHeights(True)
        self.tree_structure.setRootIsDecorated(True)
        self.tree_structure.setMinimumWidth(420)
        self.tree_structure.itemSelectionChanged.connect(self.on_structure_tree_selected)
        self.tree_structure.itemDoubleClicked.connect(self.copy_structure_key_from_item)
        self.tree_structure.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree_structure.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree_structure.header().setSectionResizeMode(2, QHeaderView.Stretch)
        left_layout.addWidget(self.tree_structure, 1)
        workspace_splitter.addWidget(left)

        right_splitter = QSplitter(Qt.Vertical)
        right_splitter.setChildrenCollapsible(False)
        workspace_splitter.addWidget(right_splitter)

        planner = QFrame()
        planner.setObjectName("panel")
        planner_layout = QVBoxLayout(planner)
        planner_layout.setContentsMargins(12, 12, 12, 12)
        planner_layout.setSpacing(8)
        planner_header = QHBoxLayout()
        planner_title = QLabel("Plan de l'interface")
        planner_title.setObjectName("sectionTitle")
        self.lbl_structure_plan_summary = QLabel("Sidebar, tabs, zones")
        self.lbl_structure_plan_summary.setObjectName("mutedLabel")
        planner_header.addWidget(planner_title)
        planner_header.addStretch()
        planner_header.addWidget(self.lbl_structure_plan_summary)
        planner_layout.addLayout(planner_header)

        self.structure_designer_tabs = QTabWidget()
        self.structure_designer_tabs.addTab(self._build_sidebar_designer_tab(), qta.icon("fa5s.th-large"), "Sidebar")
        self.structure_designer_tabs.addTab(self._build_tabs_designer_tab(), qta.icon("fa5s.folder"), "Tabs")
        self.structure_designer_tabs.addTab(self._build_button_zones_tab(), qta.icon("fa5s.mouse-pointer"), "Zones boutons")
        planner_layout.addWidget(self.structure_designer_tabs, 1)
        right_splitter.addWidget(planner)

        right = QFrame()
        right.setObjectName("panel")
        right.setMinimumWidth(520)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(10)
        right_header = QHBoxLayout()
        right_title = QLabel("Element selectionne")
        right_title.setObjectName("sectionTitle")
        self.lbl_structure_scope_hint = QLabel("Selection synchronisee")
        self.lbl_structure_scope_hint.setObjectName("mutedLabel")
        right_header.addWidget(right_title)
        right_header.addStretch()
        right_header.addWidget(self.lbl_structure_scope_hint)
        right_layout.addLayout(right_header)

        info_box = QGroupBox("Identite technique")
        info_form = QFormLayout(info_box)
        self.lbl_structure_label = QLabel("-")
        self.lbl_structure_type = QLabel("-")
        self.txt_structure_key = QTextEdit()
        self.txt_structure_key.setReadOnly(True)
        self.txt_structure_key.setFixedHeight(48)
        self.lbl_structure_context = QLabel("-")
        self.txt_structure_source = QTextEdit()
        self.txt_structure_source.setReadOnly(True)
        self.txt_structure_source.setFixedHeight(62)
        info_form.addRow("Libelle", self.lbl_structure_label)
        info_form.addRow("Type", self.lbl_structure_type)
        info_form.addRow("Contexte", self.lbl_structure_context)
        info_form.addRow("Cle", self.txt_structure_key)
        info_form.addRow("Source", self.txt_structure_source)
        right_layout.addWidget(info_box)

        edit_box = QGroupBox("Structure fonctionnelle")
        edit_form = QFormLayout(edit_box)
        self.chk_structure_visible = QCheckBox("Visible")
        self.chk_structure_visible.setChecked(True)
        self.chk_structure_enabled = QCheckBox("Actif")
        self.chk_structure_enabled.setChecked(True)
        self.inp_structure_text = QLineEdit()
        self.inp_structure_text.setPlaceholderText("Texte alternatif")
        self.inp_structure_tooltip = QLineEdit()
        self.inp_structure_tooltip.setPlaceholderText("Tooltip alternatif")
        edit_form.addRow(self.chk_structure_visible)
        edit_form.addRow(self.chk_structure_enabled)
        edit_form.addRow("Texte", self.inp_structure_text)
        edit_form.addRow("Tooltip", self.inp_structure_tooltip)
        right_layout.addWidget(edit_box)

        action_row = QHBoxLayout()
        self.btn_copy_structure_key = self._make_button("Copier cle", "fa5s.copy")
        self.btn_copy_structure_key.clicked.connect(self.copy_structure_key)
        self.btn_reset_structure = self._make_button("Reinitialiser", "fa5s.undo")
        self.btn_reset_structure.clicked.connect(self.reset_structure_override)
        self.btn_reset_structure_branch = self._make_button("Reinitialiser branche", "fa5s.undo-alt")
        self.btn_reset_structure_branch.clicked.connect(self.reset_structure_branch)
        self.btn_apply_structure_branch = self._make_button("Appliquer branche", "fa5s.sitemap")
        self.btn_apply_structure_branch.clicked.connect(self.apply_structure_state_to_branch)
        self.btn_save_structure = self._make_button("Enregistrer structure", "fa5s.save", primary=True)
        self.btn_save_structure.clicked.connect(self.save_structure_override)
        action_row.addStretch()
        action_row.addWidget(self.btn_copy_structure_key)
        action_row.addWidget(self.btn_reset_structure)
        action_row.addWidget(self.btn_reset_structure_branch)
        action_row.addWidget(self.btn_apply_structure_branch)
        action_row.addWidget(self.btn_save_structure)
        right_layout.addLayout(action_row)
        right_layout.addStretch()
        right_splitter.addWidget(right)
        right_splitter.setSizes([520, 310])
        workspace_splitter.setSizes([520, 900])

        self._set_structure_editor_enabled(False)
        return page

    def refresh_structure(self):
        if not hasattr(self, "tree_structure"):
            return
        previous_key = self._selected_structure_key
        auto_records = {item["key"]: item for item in load_auto_permission_items() if item.get("key")}
        self._records_by_key = {}

        self.tree_structure.blockSignals(True)
        self.tree_structure.clear()
        for node in get_permission_tree(include_auto=True):
            self._add_structure_node(self.tree_structure, node, auto_records, None, depth=0)
        self.tree_structure.blockSignals(False)

        self.tree_structure.expandToDepth(1)
        self.filter_structure()
        if previous_key in self._records_by_key:
            self._select_structure_key(previous_key)
        elif self.tree_structure.topLevelItemCount():
            self.tree_structure.setCurrentItem(self.tree_structure.topLevelItem(0))
        else:
            self._selected_structure_key = None
            self._set_structure_editor_enabled(False)
        self.refresh_layout_designers()

    def _add_structure_node(self, parent, node, auto_records, parent_record, depth=0):
        record = self._structure_record_from_node(node, auto_records, parent_record, depth)
        item = QTreeWidgetItem(parent)
        key = record.get("key") or ""
        label = record.get("label") or key or node.get("id") or "Element"
        record_type = self._record_type(record)
        state = self._structure_state_text(key)
        item.setText(0, label)
        item.setText(1, state if key else "")
        item.setText(2, key)
        item.setData(0, Qt.UserRole, key)
        item.setData(0, Qt.UserRole + 1, record)
        item.setToolTip(0, self._structure_item_tooltip(record))
        item.setToolTip(2, key)

        icon_name = node.get("icon") or self._fallback_structure_icon(record)
        if icon_name:
            color = "#007572" if depth == 0 else self._structure_icon_color(record_type)
            item.setIcon(0, qta.icon(icon_name, color=color))
        if depth == 0:
            item.setFont(0, QFont("", -1, QFont.Bold))
            item.setBackground(0, QBrush(QColor("#eef3f7")))
        if record.get("auto"):
            item.setForeground(0, QBrush(QColor("#275f8f")))
        if key and state != "Standard":
            item.setForeground(1, QBrush(QColor("#b45309")))
        else:
            item.setForeground(1, QBrush(QColor("#7b8794")))
        item.setForeground(2, QBrush(QColor("#6b7280")))

        if key:
            self._records_by_key[key] = record
        for child_node in node.get("children") or []:
            self._add_structure_node(item, child_node, auto_records, record, depth + 1)
        return item

    def _structure_record_from_node(self, node, auto_records, parent_record=None, depth=0):
        key = str(node.get("key") or "")
        record = dict(auto_records.get(key) or {})
        label = node.get("label") or record.get("label") or key or node.get("id") or "Element"
        parent_key = record.get("parent_key") or (parent_record or {}).get("key") or ""
        parent_label = record.get("parent_label") or (parent_record or {}).get("label") or ""
        catalog_type = self._catalog_control_type(key, node, depth)
        control_type = record.get("control_type") or catalog_type
        if key and not key.startswith("auto.") and catalog_type in {"navigation", "tab", "action", "group"}:
            control_type = catalog_type
        record_type = record.get("record_type") or control_type
        record.update({
            "key": key,
            "label": label,
            "parent_key": parent_key,
            "parent_label": parent_label,
            "context_label": record.get("context_label") or parent_label,
            "record_type": record_type,
            "control_type": control_type,
            "source": record.get("source") or ("Catalogue permissions" if key else "Groupe de structure"),
            "customizable": bool(key),
            "auto": bool(node.get("auto") or key in auto_records or key.startswith("auto.")),
        })
        return record

    def _catalog_control_type(self, key, node, depth):
        if not key:
            return "group"
        if key.startswith("nav_"):
            return "navigation"
        if key.startswith("tab_"):
            return "tab"
        if key.startswith(("act_", "tool_")):
            return "action"
        if node.get("children"):
            return "group"
        return "action"

    def filter_structure(self):
        if not hasattr(self, "tree_structure"):
            return
        query = self._normalise_structure_search(self.inp_structure_search.text()) if hasattr(self, "inp_structure_search") else ""
        type_filter = self.cmb_structure_type.currentText() if hasattr(self, "cmb_structure_type") else "Tous"
        modified_only = self.chk_structure_modified_only.isChecked() if hasattr(self, "chk_structure_modified_only") else False
        visible_count = 0
        for index in range(self.tree_structure.topLevelItemCount()):
            item = self.tree_structure.topLevelItem(index)
            if self._filter_structure_item(item, query, type_filter, modified_only):
                visible_count += self._count_visible_structure_keys(item)

        total = len(self._records_by_key)
        modified = len(self.ui_config.setdefault("element_overrides", {}))
        auto_count = sum(1 for record in self._records_by_key.values() if record.get("auto"))
        self.lbl_structure_summary.setText(
            f"{visible_count}/{total} element(s) affiches - {auto_count} auto - {modified} modifie(s)"
        )
        if hasattr(self, "lbl_structure_count_pill"):
            self.lbl_structure_count_pill.setText(f"{visible_count}/{total}")
        if hasattr(self, "lbl_structure_plan_summary"):
            layout = self._layout_config()
            sidebar_hidden = len(layout.get("sidebar", {}).get("hidden", []))
            tab_hidden = sum(len(page.get("hidden", [])) for page in layout.get("tabs", {}).values())
            zones = len(layout.get("button_zones", {}))
            self.lbl_structure_plan_summary.setText(
                f"{sidebar_hidden} nav masque(s) - {tab_hidden} tab masque(s) - {zones} zone(s)"
            )

    def _filter_structure_item(self, item, query, type_filter, modified_only):
        key = str(item.data(0, Qt.UserRole) or "")
        record = item.data(0, Qt.UserRole + 1) or {}
        child_visible = False
        for child_index in range(item.childCount()):
            if self._filter_structure_item(item.child(child_index), query, type_filter, modified_only):
                child_visible = True

        is_modified = bool(key and key in self.ui_config.setdefault("element_overrides", {}))
        type_match = type_filter == "Tous" or self._record_type(record) == type_filter
        modified_match = not modified_only or is_modified
        query_match = not query or self._record_matches_structure_query(record, query)
        self_visible = bool(key and type_match and modified_match and query_match)
        group_visible = not key and (not query and type_filter == "Tous" and not modified_only)
        visible = self_visible or child_visible or group_visible
        item.setHidden(not visible)
        item.setText(1, self._structure_state_text(key) if key else "")
        if key and self._structure_state_text(key) != "Standard":
            item.setForeground(1, QBrush(QColor("#b45309")))
        else:
            item.setForeground(1, QBrush(QColor("#7b8794")))
        if visible and (query or modified_only or type_filter != "Tous"):
            item.setExpanded(True)
        return visible

    def _count_visible_structure_keys(self, item):
        if item.isHidden():
            return 0
        count = 1 if item.data(0, Qt.UserRole) else 0
        for child_index in range(item.childCount()):
            count += self._count_visible_structure_keys(item.child(child_index))
        return count

    def on_structure_tree_selected(self):
        items = self.tree_structure.selectedItems()
        key = str(items[0].data(0, Qt.UserRole) or "") if items else ""
        if not key:
            self._selected_structure_key = None
            self.lbl_structure_label.setText(items[0].text(0) if items else "-")
            self.lbl_structure_type.setText("group")
            self.lbl_structure_context.setText("-")
            self.txt_structure_key.clear()
            self.txt_structure_source.clear()
            self._set_structure_editor_enabled(False)
            return
        self._select_structure_key(key)

    def _select_structure_key(self, key):
        if key not in self._records_by_key:
            return
        self._selected_structure_key = key
        record = self._records_by_key.get(key, {})
        self.lbl_structure_label.setText(record.get("label") or key)
        self.lbl_structure_type.setText(self._record_type(record))
        self.lbl_structure_context.setText(self._record_context(record))
        self.txt_structure_key.setPlainText(key)
        self.txt_structure_source.setPlainText(record.get("source") or "")
        self._load_structure_override(key)
        self._set_structure_editor_enabled(True)
        self._select_structure_tree_key(key)

    def _load_structure_override(self, key):
        override = self.ui_config.setdefault("element_overrides", {}).get(key, {})
        self.chk_structure_visible.setChecked(bool(override.get("visible", True)))
        self.chk_structure_enabled.setChecked(bool(override.get("enabled", True)))
        self.inp_structure_text.setText(str(override.get("text") or ""))
        self.inp_structure_tooltip.setText(str(override.get("tooltip") or ""))

    def _record_matches_structure_query(self, record, query):
        blob = " ".join(
            str(record.get(field) or "")
            for field in (
                "key",
                "label",
                "control_type",
                "record_type",
                "source",
                "parent_key",
                "parent_label",
                "context_label",
                "object_name",
                "attribute_name",
            )
        )
        return self._structure_search_contains(blob, query)

    def _record_state_rank(self, record):
        return 1 if self._structure_state_text(record.get("key") or "") == "Standard" else 0

    def _structure_state_text(self, key):
        override = self.ui_config.setdefault("element_overrides", {}).get(key, {})
        if not override:
            return "Standard"
        states = []
        if override.get("visible") is False:
            states.append("Masque")
        if override.get("enabled") is False:
            states.append("Desactive")
        if str(override.get("text") or "").strip():
            states.append("Texte")
        if str(override.get("tooltip") or "").strip():
            states.append("Tooltip")
        return ", ".join(states) if states else "Modifie"

    def _record_parent(self, record):
        return record.get("parent_label") or record.get("parent_key") or "Interface"

    def _record_context(self, record):
        return record.get("context_label") or record.get("control_type") or "Elements"

    def _record_type(self, record):
        return str(record.get("control_type") or record.get("record_type") or "")

    def _record_label(self, record):
        return str(record.get("label") or record.get("key") or "Element")

    def _select_structure_tree_key(self, key):
        for top_index in range(self.tree_structure.topLevelItemCount()):
            if self._select_structure_tree_key_in_item(self.tree_structure.topLevelItem(top_index), key):
                return True
        return False

    def _select_structure_tree_key_in_item(self, item, key):
        if item.data(0, Qt.UserRole) == key:
            if self.tree_structure.currentItem() is not item:
                self.tree_structure.blockSignals(True)
                self.tree_structure.setCurrentItem(item)
                self.tree_structure.blockSignals(False)
            parent = item.parent()
            while parent:
                parent.setExpanded(True)
                parent = parent.parent()
            return True
        for child_index in range(item.childCount()):
            if self._select_structure_tree_key_in_item(item.child(child_index), key):
                return True
        return False

    def save_structure_override(self):
        if self._selected_structure_key:
            self._set_structure_override(self._selected_structure_key, self._current_structure_override())
            self.apply_now()
            self.filter_structure()

    def reset_structure_override(self):
        if self._selected_structure_key:
            self.ui_config.setdefault("element_overrides", {}).pop(self._selected_structure_key, None)
            self._load_structure_override(self._selected_structure_key)
            self.apply_now()
            self.filter_structure()

    def reset_structure_branch(self):
        keys = self._selected_structure_branch_keys()
        if not keys:
            return
        answer = QMessageBox.question(self, "Structure", f"Reinitialiser {len(keys)} element(s) de cette branche ?")
        if answer != QMessageBox.Yes:
            return
        overrides = self.ui_config.setdefault("element_overrides", {})
        for key in keys:
            overrides.pop(key, None)
        if self._selected_structure_key:
            self._load_structure_override(self._selected_structure_key)
        self.apply_now()
        self.filter_structure()

    def apply_structure_state_to_branch(self):
        keys = self._selected_structure_branch_keys()
        if not keys:
            return
        answer = QMessageBox.question(
            self,
            "Structure",
            f"Appliquer visible/actif a {len(keys)} element(s) de cette branche ?",
        )
        if answer != QMessageBox.Yes:
            return
        overrides = self.ui_config.setdefault("element_overrides", {})
        for key in keys:
            current = dict(overrides.get(key) or {})
            if self.chk_structure_visible.isChecked():
                current.pop("visible", None)
            else:
                current["visible"] = False
            if self.chk_structure_enabled.isChecked():
                current.pop("enabled", None)
            else:
                current["enabled"] = False
            if current:
                overrides[key] = current
            else:
                overrides.pop(key, None)
        self.apply_now()
        self.filter_structure()

    def copy_structure_key(self):
        if self._selected_structure_key:
            QApplication.clipboard().setText(self._selected_structure_key)

    def copy_structure_key_from_item(self, item, column=0):
        key = str(item.data(0, Qt.UserRole) or "") if item is not None else ""
        if key:
            QApplication.clipboard().setText(key)

    def _set_structure_editor_enabled(self, enabled):
        for widget in [
            self.chk_structure_visible,
            self.chk_structure_enabled,
            self.inp_structure_text,
            self.inp_structure_tooltip,
            self.btn_copy_structure_key,
            self.btn_reset_structure,
            self.btn_reset_structure_branch,
            self.btn_apply_structure_branch,
            self.btn_save_structure,
        ]:
            widget.setEnabled(enabled)

    def _current_structure_override(self):
        override = {}
        if not self.chk_structure_visible.isChecked():
            override["visible"] = False
        if not self.chk_structure_enabled.isChecked():
            override["enabled"] = False
        text = self.inp_structure_text.text().strip()
        tooltip = self.inp_structure_tooltip.text().strip()
        if text:
            override["text"] = text
        if tooltip:
            override["tooltip"] = tooltip
        return override

    def _set_structure_override(self, key, override):
        overrides = self.ui_config.setdefault("element_overrides", {})
        if override:
            overrides[key] = override
        else:
            overrides.pop(key, None)

    def _selected_structure_branch_keys(self):
        item = self.tree_structure.currentItem() if hasattr(self, "tree_structure") else None
        if item is None:
            return []
        keys = []
        self._collect_structure_item_keys(item, keys)
        return keys

    def _collect_structure_item_keys(self, item, keys):
        key = str(item.data(0, Qt.UserRole) or "")
        if key:
            keys.append(key)
        for child_index in range(item.childCount()):
            self._collect_structure_item_keys(item.child(child_index), keys)

    def _normalise_structure_search(self, text):
        raw = str(text or "").strip().lower()
        for prefix in ("cle technique:", "cle:", "key:", "permission_key:"):
            if raw.startswith(prefix):
                return raw[len(prefix):].strip()
        return raw

    def _structure_search_contains(self, value, query):
        value = str(value or "").lower()
        query = str(query or "").lower()
        if query in value:
            return True
        folded_value = self._fold_structure_text(value)
        folded_query = self._fold_structure_text(query)
        return bool(folded_query and folded_query in folded_value)

    def _fold_structure_text(self, value):
        normalized = unicodedata.normalize("NFKD", str(value or ""))
        return "".join(char for char in normalized if not unicodedata.combining(char)).lower()

    def _structure_item_tooltip(self, record):
        key = record.get("key") or ""
        lines = [
            str(record.get("label") or key or "Element"),
            f"Type: {self._record_type(record)}",
        ]
        if record.get("context_label"):
            lines.append(f"Contexte: {record.get('context_label')}")
        if key:
            lines.append(f"Cle technique: {key}")
        return "\n".join(lines)

    def _fallback_structure_icon(self, record):
        record_type = self._record_type(record)
        if record_type == "navigation":
            return "fa5s.th-large"
        if record_type == "tab":
            return "fa5s.folder"
        if record_type == "data_container":
            return "fa5s.layer-group"
        if record_type == "table_column":
            return "fa5s.columns"
        if record_type == "display_field":
            return "fa5s.info-circle"
        if record_type in {"button", "action"}:
            return "fa5s.mouse-pointer"
        return "fa5s.sitemap"

    def _structure_icon_color(self, record_type):
        if record_type in {"navigation", "tab"}:
            return "#007572"
        if record_type in {"button", "action"}:
            return "#475569"
        if record_type in {"data_container", "table_column", "display_field"}:
            return "#275f8f"
        return "#6b7280"
