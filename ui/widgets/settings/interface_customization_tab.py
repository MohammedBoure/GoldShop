"""Professional interface customization panel for themes and discovered UI elements."""

from __future__ import annotations

import copy

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QInputDialog,
)

from permissions_catalog import load_auto_permission_items
from ui.ui_customization import DEFAULT_THEME_NAME, active_theme, ensure_ui_customization


PALETTE_FIELDS = [
    ("primary", "Primaire"),
    ("primary_hover", "Primaire hover"),
    ("accent", "Accent"),
    ("background", "Fond"),
    ("surface", "Surface"),
    ("surface_alt", "Surface secondaire"),
    ("text", "Texte"),
    ("muted", "Texte discret"),
    ("border", "Bordure"),
    ("success", "Succes"),
    ("danger", "Danger"),
    ("sidebar", "Sidebar"),
    ("selection", "Selection"),
]


class InterfaceCustomizationTab(QWidget):
    def __init__(self, config, save_callback):
        super().__init__()
        self.config = config
        self.save_callback = save_callback
        self.ui_config = ensure_ui_customization(self.config)
        self._loading = False
        self._palette_inputs = {}
        self._layout_inputs = {}
        self._records_by_key = {}
        self._selected_key = None
        self._current_theme_name = self.ui_config.get("active_theme", DEFAULT_THEME_NAME)
        self.init_ui()

    def init_ui(self):
        self.setObjectName("InterfaceCustomizationTab")
        self._apply_styles()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Interface, themes et personnalisation")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Themes globaux, densite, boutons, colonnes et elements detectes automatiquement")
        subtitle.setObjectName("mutedLabel")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.btn_apply = self._make_button("Appliquer", "fa5s.play", primary=True)
        self.btn_apply.clicked.connect(self.apply_now)
        self.btn_save = self._make_button("Enregistrer", "fa5s.save", primary=True)
        self.btn_save.clicked.connect(self.save_now)
        header.addWidget(self.btn_apply)
        header.addWidget(self.btn_save)
        main_layout.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_theme_tab(), qta.icon("fa5s.palette"), "Themes")
        self.tabs.addTab(self._build_elements_tab(), qta.icon("fa5s.mouse-pointer"), "Elements")
        main_layout.addWidget(self.tabs, 1)

    def _build_theme_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("panel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(10)

        self.cmb_theme = QComboBox()
        self._refresh_theme_combo()
        self.cmb_theme.currentTextChanged.connect(self.on_theme_changed)
        left_layout.addWidget(QLabel("Theme actif"))
        left_layout.addWidget(self.cmb_theme)

        theme_buttons = QVBoxLayout()
        for text, icon, slot in [
            ("Nouveau theme", "fa5s.plus", self.create_theme),
            ("Dupliquer", "fa5s.copy", self.duplicate_theme),
            ("Renommer", "fa5s.edit", self.rename_theme),
            ("Supprimer", "fa5s.trash", self.delete_theme),
            ("Retablir theme", "fa5s.undo", self.reset_active_theme),
        ]:
            btn = self._make_button(text, icon)
            btn.clicked.connect(slot)
            theme_buttons.addWidget(btn)
        left_layout.addLayout(theme_buttons)
        left_layout.addStretch()
        splitter.addWidget(left)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        right_layout.setSpacing(10)

        palette_box = QGroupBox("Palette")
        palette_form = QFormLayout(palette_box)
        for key, label in PALETTE_FIELDS:
            row = QHBoxLayout()
            edit = QLineEdit()
            edit.setPlaceholderText("#007572")
            swatch = QPushButton()
            swatch.setFixedWidth(42)
            swatch.clicked.connect(lambda checked=False, k=key: self.pick_color(k))
            edit.textChanged.connect(lambda text, k=key: self._sync_swatch(k))
            self._palette_inputs[key] = (edit, swatch)
            row.addWidget(edit, 1)
            row.addWidget(swatch)
            palette_form.addRow(label, row)
        right_layout.addWidget(palette_box)

        layout_box = QGroupBox("Structure et densite")
        layout_form = QFormLayout(layout_box)
        self.cmb_density = QComboBox()
        self.cmb_density.addItems(["compact", "standard", "spacious"])
        layout_form.addRow("Densite", self.cmb_density)
        for key, label, minimum, maximum in [
            ("font_size", "Taille texte", 10, 18),
            ("button_height", "Hauteur boutons", 24, 64),
            ("input_height", "Hauteur champs", 24, 64),
            ("table_row_height", "Hauteur lignes", 22, 72),
            ("radius", "Rayon coins", 0, 16),
            ("spacing", "Espacement", 2, 24),
            ("sidebar_full_width", "Sidebar large", 180, 380),
            ("sidebar_compact_width", "Sidebar compacte", 48, 110),
        ]:
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            self._layout_inputs[key] = spin
            layout_form.addRow(label, spin)
        right_layout.addWidget(layout_box)

        preview = QGroupBox("Apercu")
        preview_layout = QVBoxLayout(preview)
        sample_row = QHBoxLayout()
        sample_primary = QPushButton("Action principale")
        sample_primary.setProperty("primary", True)
        sample_secondary = QPushButton("Action secondaire")
        sample_danger = QPushButton("Supprimer")
        sample_danger.setProperty("danger", True)
        sample_row.addWidget(sample_primary)
        sample_row.addWidget(sample_secondary)
        sample_row.addWidget(sample_danger)
        preview_layout.addLayout(sample_row)
        sample_input = QLineEdit("Champ de saisie")
        preview_layout.addWidget(sample_input)
        right_layout.addWidget(preview)

        right_layout.addStretch()
        right_scroll.setWidget(right)
        splitter.addWidget(right_scroll)
        splitter.setSizes([260, 780])

        self.load_active_theme_to_widgets()
        return page

    def _build_elements_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("panel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(8)

        search_row = QHBoxLayout()
        self.inp_element_search = QLineEdit()
        self.inp_element_search.setPlaceholderText("Rechercher label, cle technique, source...")
        self.inp_element_search.setClearButtonEnabled(True)
        self.inp_element_search.textChanged.connect(self.filter_elements)
        self.cmb_element_type = QComboBox()
        self.cmb_element_type.addItems(["Tous", "button", "action", "data_container", "display_field", "table_column"])
        self.cmb_element_type.currentTextChanged.connect(self.filter_elements)
        search_row.addWidget(self.inp_element_search, 1)
        search_row.addWidget(self.cmb_element_type)
        left_layout.addLayout(search_row)

        btns = QHBoxLayout()
        self.btn_refresh_elements = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh_elements.clicked.connect(self.refresh_elements)
        self.btn_scan_all = self._make_button("Analyser pages", "fa5s.search")
        self.btn_scan_all.clicked.connect(self.scan_all_pages)
        btns.addWidget(self.btn_refresh_elements)
        btns.addWidget(self.btn_scan_all)
        left_layout.addLayout(btns)

        self.tree_elements = QTreeWidget()
        self.tree_elements.setColumnCount(3)
        self.tree_elements.setHeaderLabels(["Element", "Type", "Cle technique"])
        self.tree_elements.setAlternatingRowColors(True)
        self.tree_elements.itemSelectionChanged.connect(self.on_element_selected)
        left_layout.addWidget(self.tree_elements, 1)
        splitter.addWidget(left)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        right_layout.setSpacing(10)

        info_box = QGroupBox("Element selectionne")
        info_form = QFormLayout(info_box)
        self.lbl_element_label = QLabel("-")
        self.lbl_element_type = QLabel("-")
        self.txt_element_key = QTextEdit()
        self.txt_element_key.setReadOnly(True)
        self.txt_element_key.setFixedHeight(58)
        self.txt_element_source = QTextEdit()
        self.txt_element_source.setReadOnly(True)
        self.txt_element_source.setFixedHeight(70)
        info_form.addRow("Libelle", self.lbl_element_label)
        info_form.addRow("Type", self.lbl_element_type)
        info_form.addRow("Cle", self.txt_element_key)
        info_form.addRow("Source", self.txt_element_source)
        right_layout.addWidget(info_box)

        behavior_box = QGroupBox("Comportement")
        behavior_form = QFormLayout(behavior_box)
        self.chk_override_visible = QCheckBox("Visible")
        self.chk_override_visible.setChecked(True)
        self.chk_override_enabled = QCheckBox("Actif")
        self.chk_override_enabled.setChecked(True)
        self.inp_override_text = QLineEdit()
        self.inp_override_text.setPlaceholderText("Texte alternatif du bouton/label/colonne")
        self.inp_override_tooltip = QLineEdit()
        self.inp_override_tooltip.setPlaceholderText("Tooltip alternatif")
        behavior_form.addRow(self.chk_override_visible)
        behavior_form.addRow(self.chk_override_enabled)
        behavior_form.addRow("Texte", self.inp_override_text)
        behavior_form.addRow("Tooltip", self.inp_override_tooltip)
        right_layout.addWidget(behavior_box)

        layout_box = QGroupBox("Dimensions et colonnes")
        layout_form = QFormLayout(layout_box)
        self.spin_override_width = QSpinBox()
        self.spin_override_width.setRange(0, 2000)
        self.spin_override_width.setSpecialValueText("Auto")
        self.spin_override_height = QSpinBox()
        self.spin_override_height.setRange(0, 400)
        self.spin_override_height.setSpecialValueText("Auto")
        self.spin_override_column_width = QSpinBox()
        self.spin_override_column_width.setRange(0, 1200)
        self.spin_override_column_width.setSpecialValueText("Auto")
        layout_form.addRow("Largeur min", self.spin_override_width)
        layout_form.addRow("Hauteur min", self.spin_override_height)
        layout_form.addRow("Largeur colonne", self.spin_override_column_width)
        right_layout.addWidget(layout_box)

        style_box = QGroupBox("Style specifique")
        style_layout = QVBoxLayout(style_box)
        self.txt_override_style = QTextEdit()
        self.txt_override_style.setPlaceholderText("Ex: background-color: #007572; color: white; border-radius: 6px;")
        self.txt_override_style.setFixedHeight(120)
        style_layout.addWidget(self.txt_override_style)
        right_layout.addWidget(style_box)

        action_row = QHBoxLayout()
        self.btn_copy_key = self._make_button("Copier cle", "fa5s.copy")
        self.btn_copy_key.clicked.connect(self.copy_selected_key)
        self.btn_save_override = self._make_button("Enregistrer element", "fa5s.save", primary=True)
        self.btn_save_override.clicked.connect(self.save_selected_override)
        self.btn_reset_override = self._make_button("Reinitialiser", "fa5s.undo")
        self.btn_reset_override.clicked.connect(self.reset_selected_override)
        action_row.addStretch()
        action_row.addWidget(self.btn_copy_key)
        action_row.addWidget(self.btn_reset_override)
        action_row.addWidget(self.btn_save_override)
        right_layout.addLayout(action_row)
        right_layout.addStretch()

        right_scroll.setWidget(right)
        splitter.addWidget(right_scroll)
        splitter.setSizes([620, 560])

        self.refresh_elements()
        self._set_element_editor_enabled(False)
        return page

    def update_config_dict(self):
        self._store_active_theme_from_widgets()
        ensure_ui_customization(self.config)

    def apply_now(self):
        self.update_config_dict()
        main_window = self.window()
        if hasattr(main_window, "apply_ui_customization_config"):
            main_window.apply_ui_customization_config(self.ui_config)
        self.refresh_elements()

    def save_now(self):
        self.update_config_dict()
        self.save_callback()

    def _refresh_theme_combo(self):
        if not hasattr(self, "cmb_theme"):
            return
        self.cmb_theme.blockSignals(True)
        self.cmb_theme.clear()
        self.cmb_theme.addItems(sorted(self.ui_config.setdefault("themes", {}).keys()))
        self._current_theme_name = self.ui_config.get("active_theme", DEFAULT_THEME_NAME)
        self.cmb_theme.setCurrentText(self._current_theme_name)
        self.cmb_theme.blockSignals(False)

    def load_active_theme_to_widgets(self):
        self._loading = True
        theme = active_theme(self.ui_config)
        palette = theme.get("palette", {})
        layout = theme.get("layout", {})
        for key, _ in PALETTE_FIELDS:
            edit, _swatch = self._palette_inputs[key]
            edit.setText(str(palette.get(key, "")))
            self._sync_swatch(key)
        self.cmb_density.setCurrentText(str(layout.get("density", "compact")))
        for key, spin in self._layout_inputs.items():
            spin.setValue(int(layout.get(key, spin.minimum())))
        self._current_theme_name = self.ui_config.get("active_theme", DEFAULT_THEME_NAME)
        self._loading = False

    def _store_active_theme_from_widgets(self, theme_name=None):
        if not hasattr(self, "cmb_theme"):
            return
        name = (theme_name or self._current_theme_name or self.cmb_theme.currentText()).strip() or DEFAULT_THEME_NAME
        themes = self.ui_config.setdefault("themes", {})
        theme = copy.deepcopy(themes.get(name) or active_theme(self.ui_config))
        theme.setdefault("palette", {})
        theme.setdefault("layout", {})
        for key, _ in PALETTE_FIELDS:
            edit, _swatch = self._palette_inputs[key]
            theme["palette"][key] = edit.text().strip()
        theme["layout"]["density"] = self.cmb_density.currentText()
        for key, spin in self._layout_inputs.items():
            theme["layout"][key] = int(spin.value())
        themes[name] = theme
        self.ui_config["active_theme"] = name
        self._current_theme_name = name

    def on_theme_changed(self, name):
        if self._loading or not name:
            return
        self._store_active_theme_from_widgets(self._current_theme_name)
        self.ui_config["active_theme"] = name
        self._current_theme_name = name
        self.load_active_theme_to_widgets()

    def create_theme(self):
        name = self._ask_theme_name("Nouveau theme", "Nom du theme:")
        if not name:
            return
        themes = self.ui_config.setdefault("themes", {})
        if name in themes:
            QMessageBox.warning(self, "Erreur", "Ce theme existe deja.")
            return
        self._store_active_theme_from_widgets()
        themes[name] = copy.deepcopy(active_theme(self.ui_config))
        self.ui_config["active_theme"] = name
        self._refresh_theme_combo()
        self.load_active_theme_to_widgets()

    def duplicate_theme(self):
        current = self.cmb_theme.currentText()
        name = self._ask_theme_name("Dupliquer theme", "Nom de la copie:", f"{current} copie")
        if not name:
            return
        themes = self.ui_config.setdefault("themes", {})
        if name in themes:
            QMessageBox.warning(self, "Erreur", "Ce theme existe deja.")
            return
        self._store_active_theme_from_widgets()
        themes[name] = copy.deepcopy(themes.get(current) or active_theme(self.ui_config))
        self.ui_config["active_theme"] = name
        self._refresh_theme_combo()

    def rename_theme(self):
        old = self.cmb_theme.currentText()
        name = self._ask_theme_name("Renommer theme", "Nouveau nom:", old)
        if not name or name == old:
            return
        themes = self.ui_config.setdefault("themes", {})
        if name in themes:
            QMessageBox.warning(self, "Erreur", "Ce theme existe deja.")
            return
        self._store_active_theme_from_widgets()
        themes[name] = themes.pop(old)
        self.ui_config["active_theme"] = name
        self._refresh_theme_combo()

    def delete_theme(self):
        themes = self.ui_config.setdefault("themes", {})
        current = self.cmb_theme.currentText()
        if len(themes) <= 1:
            QMessageBox.information(self, "Information", "Gardez au moins un theme.")
            return
        if QMessageBox.question(self, "Supprimer", f"Supprimer le theme '{current}' ?") != QMessageBox.Yes:
            return
        themes.pop(current, None)
        self.ui_config["active_theme"] = next(iter(themes.keys()))
        self._refresh_theme_combo()
        self.load_active_theme_to_widgets()

    def reset_active_theme(self):
        from ui.ui_customization import DEFAULT_UI_CUSTOMIZATION

        current = self.cmb_theme.currentText()
        self.ui_config.setdefault("themes", {})[current] = copy.deepcopy(
            DEFAULT_UI_CUSTOMIZATION["themes"][DEFAULT_THEME_NAME]
        )
        self.load_active_theme_to_widgets()

    def pick_color(self, key):
        edit, _swatch = self._palette_inputs[key]
        color = QColorDialog.getColor(QColor(edit.text().strip() or "#ffffff"), self, "Choisir couleur")
        if color.isValid():
            edit.setText(color.name())

    def _sync_swatch(self, key):
        edit, swatch = self._palette_inputs[key]
        color = edit.text().strip() or "#ffffff"
        swatch.setStyleSheet(f"background: {color}; border: 1px solid #9aa6b2; border-radius: 4px;")

    def refresh_elements(self):
        self._records_by_key = {item["key"]: item for item in load_auto_permission_items()}
        self.tree_elements.blockSignals(True)
        self.tree_elements.clear()

        groups = {}
        for record in self._records_by_key.values():
            parent = record.get("parent_label") or record.get("parent_key") or "Interface"
            context = record.get("context_label") or record.get("control_type") or "Elements"
            group_key = (parent, context)
            groups.setdefault(group_key, []).append(record)

        parent_nodes = {}
        for (parent, context), records in sorted(groups.items()):
            parent_node = parent_nodes.get(parent)
            if parent_node is None:
                parent_node = QTreeWidgetItem(self.tree_elements)
                parent_node.setText(0, parent)
                parent_node.setText(1, "section")
                parent_node.setData(0, Qt.UserRole, None)
                parent_nodes[parent] = parent_node
            context_node = QTreeWidgetItem(parent_node)
            context_node.setText(0, context)
            context_node.setText(1, "groupe")
            context_node.setData(0, Qt.UserRole, None)
            for record in sorted(records, key=lambda item: (item.get("label") or "", item.get("key") or "")):
                item = QTreeWidgetItem(context_node)
                key = record["key"]
                item.setText(0, record.get("label") or key)
                item.setText(1, record.get("control_type") or record.get("record_type") or "")
                item.setText(2, key)
                item.setToolTip(0, key)
                item.setToolTip(2, key)
                item.setData(0, Qt.UserRole, key)

        self.tree_elements.expandToDepth(1)
        self.tree_elements.resizeColumnToContents(0)
        self.tree_elements.blockSignals(False)
        self.filter_elements()

    def filter_elements(self):
        query = self.inp_element_search.text().strip().lower() if hasattr(self, "inp_element_search") else ""
        type_filter = self.cmb_element_type.currentText() if hasattr(self, "cmb_element_type") else "Tous"
        for i in range(self.tree_elements.topLevelItemCount()):
            item = self.tree_elements.topLevelItem(i)
            visible = self._filter_element_item(item, query, type_filter)
            item.setHidden(not visible)

    def _filter_element_item(self, item, query, type_filter):
        key = item.data(0, Qt.UserRole)
        child_visible = False
        for i in range(item.childCount()):
            child_match = self._filter_element_item(item.child(i), query, type_filter)
            item.child(i).setHidden(not child_match)
            child_visible = child_visible or child_match
        if key:
            record = self._records_by_key.get(key, {})
            text = " ".join(
                str(record.get(field) or "")
                for field in ("key", "label", "control_type", "record_type", "source", "parent_label")
            ).lower()
            query_match = not query or query in text
            type_match = type_filter == "Tous" or type_filter == str(record.get("control_type") or record.get("record_type"))
            return query_match and type_match
        return child_visible

    def on_element_selected(self):
        items = self.tree_elements.selectedItems()
        key = items[0].data(0, Qt.UserRole) if items else None
        if not key:
            self._selected_key = None
            self._set_element_editor_enabled(False)
            return
        self._selected_key = key
        self._set_element_editor_enabled(True)
        record = self._records_by_key.get(key, {})
        self.lbl_element_label.setText(record.get("label") or key)
        self.lbl_element_type.setText(record.get("control_type") or record.get("record_type") or "")
        self.txt_element_key.setPlainText(key)
        self.txt_element_source.setPlainText(record.get("source") or "")
        self._load_override_to_editor(key)

    def _load_override_to_editor(self, key):
        override = self.ui_config.setdefault("element_overrides", {}).get(key, {})
        self.chk_override_visible.setChecked(bool(override.get("visible", True)))
        self.chk_override_enabled.setChecked(bool(override.get("enabled", True)))
        self.inp_override_text.setText(str(override.get("text") or ""))
        self.inp_override_tooltip.setText(str(override.get("tooltip") or ""))
        self.spin_override_width.setValue(int(override.get("width") or 0))
        self.spin_override_height.setValue(int(override.get("height") or 0))
        self.spin_override_column_width.setValue(int(override.get("column_width") or 0))
        self.txt_override_style.setPlainText(str(override.get("style_sheet") or ""))

    def save_selected_override(self):
        if not self._selected_key:
            return
        override = {
            "visible": self.chk_override_visible.isChecked(),
            "enabled": self.chk_override_enabled.isChecked(),
            "text": self.inp_override_text.text().strip(),
            "tooltip": self.inp_override_tooltip.text().strip(),
            "width": self.spin_override_width.value(),
            "height": self.spin_override_height.value(),
            "column_width": self.spin_override_column_width.value(),
            "style_sheet": self.txt_override_style.toPlainText().strip(),
        }
        cleaned = {key: value for key, value in override.items() if value not in ("", 0)}
        cleaned["visible"] = override["visible"]
        cleaned["enabled"] = override["enabled"]
        self.ui_config.setdefault("element_overrides", {})[self._selected_key] = cleaned
        self.apply_now()

    def reset_selected_override(self):
        if not self._selected_key:
            return
        self.ui_config.setdefault("element_overrides", {}).pop(self._selected_key, None)
        self._load_override_to_editor(self._selected_key)
        self.apply_now()

    def copy_selected_key(self):
        if self._selected_key:
            from PySide6.QtWidgets import QApplication

            QApplication.clipboard().setText(self._selected_key)

    def scan_all_pages(self):
        main_window = self.window()
        prime = getattr(main_window, "_prime_auto_permission_discovery", None)
        if callable(prime):
            prime()
        scan = getattr(getattr(main_window, "auto_permissions", None), "scan", None)
        if callable(scan):
            scan(main_window)
        self.refresh_elements()
        QTimer.singleShot(700, self.refresh_elements)

    def _set_element_editor_enabled(self, enabled):
        widgets = [
            self.chk_override_visible,
            self.chk_override_enabled,
            self.inp_override_text,
            self.inp_override_tooltip,
            self.spin_override_width,
            self.spin_override_height,
            self.spin_override_column_width,
            self.txt_override_style,
            self.btn_copy_key,
            self.btn_save_override,
            self.btn_reset_override,
        ]
        for widget in widgets:
            widget.setEnabled(enabled)

    def _ask_theme_name(self, title, label, default=""):
        name, ok = QInputDialog.getText(self, title, label, text=default)
        if not ok:
            return ""
        name = name.strip()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom du theme est obligatoire.")
        return name

    def _make_button(self, text, icon_name=None, primary=False):
        button = QPushButton(text)
        if icon_name:
            button.setIcon(qta.icon(icon_name, color="#ffffff" if primary else "#34495e"))
        if primary:
            button.setProperty("primary", True)
        return button

    def _apply_styles(self):
        self.setStyleSheet(
            """
            #InterfaceCustomizationTab {
                background: #f5f7f9;
                color: #1f2933;
                font-size: 13px;
            }
            #pageTitle {
                font-size: 20px;
                font-weight: 700;
                color: #17202a;
            }
            #mutedLabel {
                color: #6b7280;
            }
            #panel, QGroupBox {
                background: #ffffff;
                border: 1px solid #d9e1e8;
                border-radius: 6px;
            }
            QGroupBox {
                margin-top: 12px;
                padding: 12px;
                font-weight: 700;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QPushButton {
                min-height: 30px;
                border: 1px solid #c9d3dc;
                border-radius: 4px;
                padding: 5px 10px;
                background: #ffffff;
                font-weight: 600;
            }
            QPushButton[primary="true"] {
                background: #007572;
                color: #ffffff;
                border-color: #00635f;
            }
            QLineEdit, QComboBox, QSpinBox, QTextEdit, QTreeWidget {
                border: 1px solid #cfd8df;
                border-radius: 4px;
                background: #ffffff;
            }
            QLineEdit, QComboBox, QSpinBox {
                min-height: 30px;
                padding: 4px 8px;
            }
            QTreeWidget {
                alternate-background-color: #f8fafc;
                selection-background-color: #dff2f1;
                selection-color: #17202a;
            }
            QHeaderView::section {
                background: #eef3f7;
                padding: 7px;
                font-weight: 700;
            }
            """
        )
