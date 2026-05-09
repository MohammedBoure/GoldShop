"""Professional interface customization panel for themes and discovered UI elements."""

from __future__ import annotations

import copy
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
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
from ui.ui_customization import (
    DEFAULT_THEME_NAME,
    active_theme,
    build_application_stylesheet,
    ensure_ui_customization,
)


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
        self._structure_current_group = None
        self._structure_group_map = {}
        self._structure_items_by_key = {}
        self._structure_selected_key = None
        self._structure_syncing_selection = False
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
        self.tabs.addTab(self._build_structure_tab(), qta.icon("fa5s.sitemap"), "Structure")
        self.tabs.addTab(self._build_elements_tab(), qta.icon("fa5s.mouse-pointer"), "Elements")
        self.tabs.addTab(self._build_qss_tab(), qta.icon("fa5s.code"), "QSS")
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

    def _build_structure_tab(self):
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

        left_title = QLabel("Interfaces detectees")
        left_title.setObjectName("sectionTitle")
        left_layout.addWidget(left_title)

        self.inp_structure_search = QLineEdit()
        self.inp_structure_search.setPlaceholderText("Rechercher interface, section, cle...")
        self.inp_structure_search.setClearButtonEnabled(True)
        self.inp_structure_search.textChanged.connect(self.filter_structure_pages)
        left_layout.addWidget(self.inp_structure_search)

        action_row = QHBoxLayout()
        self.btn_refresh_structure = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh_structure.clicked.connect(self.refresh_structure)
        self.btn_scan_structure = self._make_button("Analyser pages", "fa5s.search")
        self.btn_scan_structure.clicked.connect(self.scan_all_pages)
        action_row.addWidget(self.btn_refresh_structure)
        action_row.addWidget(self.btn_scan_structure)
        left_layout.addLayout(action_row)

        self.tree_structure_pages = QTreeWidget()
        self.tree_structure_pages.setColumnCount(2)
        self.tree_structure_pages.setHeaderLabels(["Interface / section", "Elements"])
        self.tree_structure_pages.setAlternatingRowColors(True)
        self.tree_structure_pages.itemSelectionChanged.connect(self.on_structure_group_selected)
        left_layout.addWidget(self.tree_structure_pages, 1)
        splitter.addWidget(left)

        center = QFrame()
        center.setObjectName("panel")
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(12, 12, 12, 12)
        center_layout.setSpacing(8)

        view_header = QHBoxLayout()
        title_box = QVBoxLayout()
        self.lbl_structure_title = QLabel("Plan visuel")
        self.lbl_structure_title.setObjectName("sectionTitle")
        self.lbl_structure_hint = QLabel("Selectionnez une interface puis un element pour le modifier directement.")
        self.lbl_structure_hint.setObjectName("mutedLabel")
        title_box.addWidget(self.lbl_structure_title)
        title_box.addWidget(self.lbl_structure_hint)
        view_header.addLayout(title_box)
        view_header.addStretch()
        for text, color in [
            ("Boutons", "#d9ecff"),
            ("Donnees", "#dcfce7"),
            ("Tables", "#ffedd5"),
            ("Texte", "#ede9fe"),
        ]:
            chip = QLabel(text)
            chip.setObjectName("legendChip")
            chip.setStyleSheet(
                f"background: {color}; border: 1px solid #cbd5e1; border-radius: 10px; padding: 3px 8px;"
            )
            view_header.addWidget(chip)
        center_layout.addLayout(view_header)

        self.structure_scene = QGraphicsScene(self)
        self.structure_scene.selectionChanged.connect(self.on_structure_scene_selection_changed)
        self.view_structure = QGraphicsView(self.structure_scene)
        self.view_structure.setRenderHint(QPainter.Antialiasing)
        self.view_structure.setDragMode(QGraphicsView.ScrollHandDrag)
        self.view_structure.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.view_structure.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.view_structure.setObjectName("structureCanvas")
        center_layout.addWidget(self.view_structure, 1)
        splitter.addWidget(center)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        right_layout.setSpacing(10)

        info_box = QGroupBox("Element du plan")
        info_form = QFormLayout(info_box)
        self.lbl_structure_element_label = QLabel("-")
        self.lbl_structure_element_type = QLabel("-")
        self.txt_structure_key = QTextEdit()
        self.txt_structure_key.setReadOnly(True)
        self.txt_structure_key.setFixedHeight(58)
        self.txt_structure_source = QTextEdit()
        self.txt_structure_source.setReadOnly(True)
        self.txt_structure_source.setFixedHeight(70)
        info_form.addRow("Libelle", self.lbl_structure_element_label)
        info_form.addRow("Type", self.lbl_structure_element_type)
        info_form.addRow("Cle", self.txt_structure_key)
        info_form.addRow("Source", self.txt_structure_source)
        right_layout.addWidget(info_box)

        behavior_box = QGroupBox("Modification rapide")
        behavior_form = QFormLayout(behavior_box)
        self.chk_structure_visible = QCheckBox("Visible")
        self.chk_structure_visible.setChecked(True)
        self.chk_structure_enabled = QCheckBox("Actif")
        self.chk_structure_enabled.setChecked(True)
        self.inp_structure_text = QLineEdit()
        self.inp_structure_text.setPlaceholderText("Texte alternatif")
        self.inp_structure_tooltip = QLineEdit()
        self.inp_structure_tooltip.setPlaceholderText("Tooltip alternatif")
        behavior_form.addRow(self.chk_structure_visible)
        behavior_form.addRow(self.chk_structure_enabled)
        behavior_form.addRow("Texte", self.inp_structure_text)
        behavior_form.addRow("Tooltip", self.inp_structure_tooltip)
        right_layout.addWidget(behavior_box)

        layout_box = QGroupBox("Dimensions")
        layout_form = QFormLayout(layout_box)
        self.spin_structure_width = QSpinBox()
        self.spin_structure_width.setRange(0, 2000)
        self.spin_structure_width.setSpecialValueText("Auto")
        self.spin_structure_height = QSpinBox()
        self.spin_structure_height.setRange(0, 400)
        self.spin_structure_height.setSpecialValueText("Auto")
        self.spin_structure_column_width = QSpinBox()
        self.spin_structure_column_width.setRange(0, 1200)
        self.spin_structure_column_width.setSpecialValueText("Auto")
        layout_form.addRow("Largeur min", self.spin_structure_width)
        layout_form.addRow("Hauteur min", self.spin_structure_height)
        layout_form.addRow("Largeur colonne", self.spin_structure_column_width)
        right_layout.addWidget(layout_box)

        style_box = QGroupBox("Style specifique")
        style_layout = QVBoxLayout(style_box)
        self.txt_structure_style = QTextEdit()
        self.txt_structure_style.setPlaceholderText("Ex: background-color: #007572; color: white;")
        self.txt_structure_style.setFixedHeight(110)
        style_layout.addWidget(self.txt_structure_style)
        right_layout.addWidget(style_box)

        edit_row = QHBoxLayout()
        self.btn_structure_copy_key = self._make_button("Copier cle", "fa5s.copy")
        self.btn_structure_copy_key.clicked.connect(self.copy_structure_key)
        self.btn_structure_open_list = self._make_button("Voir liste", "fa5s.list")
        self.btn_structure_open_list.clicked.connect(self.open_structure_key_in_elements)
        edit_row.addWidget(self.btn_structure_copy_key)
        edit_row.addWidget(self.btn_structure_open_list)
        right_layout.addLayout(edit_row)

        save_row = QHBoxLayout()
        self.btn_structure_reset = self._make_button("Reinitialiser", "fa5s.undo")
        self.btn_structure_reset.clicked.connect(self.reset_structure_override)
        self.btn_structure_save = self._make_button("Enregistrer", "fa5s.save", primary=True)
        self.btn_structure_save.clicked.connect(self.save_structure_override)
        save_row.addStretch()
        save_row.addWidget(self.btn_structure_reset)
        save_row.addWidget(self.btn_structure_save)
        right_layout.addLayout(save_row)
        right_layout.addStretch()

        right_scroll.setWidget(right)
        splitter.addWidget(right_scroll)
        splitter.setSizes([260, 720, 340])

        self.refresh_structure()
        self._set_structure_editor_enabled(False)
        return page

    def _build_qss_tab(self):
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

        title = QLabel("QSS programme")
        title.setObjectName("sectionTitle")
        left_layout.addWidget(title)

        self.txt_qss_current = QTextEdit()
        self.txt_qss_current.setLineWrapMode(QTextEdit.NoWrap)
        left_layout.addWidget(self.txt_qss_current, 1)

        current_actions = QHBoxLayout()
        self.btn_qss_refresh = self._make_button("Actualiser", "fa5s.sync")
        self.btn_qss_refresh.clicked.connect(self.refresh_qss_preview)
        self.btn_qss_copy_current = self._make_button("Utiliser comme perso.", "fa5s.copy")
        self.btn_qss_copy_current.clicked.connect(self.copy_current_qss_to_custom)
        current_actions.addWidget(self.btn_qss_refresh)
        current_actions.addWidget(self.btn_qss_copy_current)
        left_layout.addLayout(current_actions)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("panel")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(8)

        custom_title = QLabel("QSS personnalise")
        custom_title.setObjectName("sectionTitle")
        right_layout.addWidget(custom_title)

        self.txt_custom_qss = QTextEdit()
        self.txt_custom_qss.setLineWrapMode(QTextEdit.NoWrap)
        self.txt_custom_qss.setPlaceholderText(
            "QPushButton[primary=\"true\"] {\n    background: #0f766e;\n    color: white;\n}"
        )
        right_layout.addWidget(self.txt_custom_qss, 1)

        qss_actions = QHBoxLayout()
        self.btn_qss_clear = self._make_button("Vider", "fa5s.eraser")
        self.btn_qss_clear.clicked.connect(self.clear_custom_qss)
        self.btn_qss_apply = self._make_button("Appliquer QSS", "fa5s.play", primary=True)
        self.btn_qss_apply.clicked.connect(self.apply_now)
        self.btn_qss_save = self._make_button("Enregistrer", "fa5s.save", primary=True)
        self.btn_qss_save.clicked.connect(self.save_now)
        qss_actions.addStretch()
        qss_actions.addWidget(self.btn_qss_clear)
        qss_actions.addWidget(self.btn_qss_apply)
        qss_actions.addWidget(self.btn_qss_save)
        right_layout.addLayout(qss_actions)
        splitter.addWidget(right)

        splitter.setSizes([540, 620])
        self.load_qss_to_widgets()
        return page

    def update_config_dict(self):
        self._store_active_theme_from_widgets()
        ensure_ui_customization(self.config)
        if hasattr(self, "txt_custom_qss"):
            self.ui_config["custom_qss"] = self.txt_custom_qss.toPlainText()

    def apply_now(self):
        self.update_config_dict()
        main_window = self.window()
        if hasattr(main_window, "apply_ui_customization_config"):
            main_window.apply_ui_customization_config(self.ui_config)
        self.refresh_elements()
        if hasattr(self, "tree_structure_pages"):
            self.refresh_structure()
        if hasattr(self, "txt_qss_current"):
            self.refresh_qss_preview()

    def save_now(self):
        self.update_config_dict()
        self.save_callback()
        if hasattr(self, "txt_qss_current"):
            self.refresh_qss_preview()

    def load_qss_to_widgets(self):
        if hasattr(self, "txt_custom_qss"):
            self.txt_custom_qss.setPlainText(str(self.ui_config.get("custom_qss") or ""))
        self.refresh_qss_preview()

    def refresh_qss_preview(self):
        if not hasattr(self, "txt_qss_current"):
            return
        self._store_active_theme_from_widgets()
        base_qss = self._read_base_qss()
        generated_qss = build_application_stylesheet(self.ui_config, 1.0, include_custom=False)
        custom_qss = self.txt_custom_qss.toPlainText() if hasattr(self, "txt_custom_qss") else ""
        parts = [
            "/* ui/styles.qss */",
            base_qss.strip(),
            "/* Theme QSS genere */",
            generated_qss.strip(),
        ]
        if custom_qss.strip():
            parts.extend(["/* QSS personnalise actif */", custom_qss.strip()])
        self.txt_qss_current.setPlainText("\n\n".join(part for part in parts if part))

    def copy_current_qss_to_custom(self):
        if hasattr(self, "txt_custom_qss") and hasattr(self, "txt_qss_current"):
            self.txt_custom_qss.setPlainText(self.txt_qss_current.toPlainText())

    def clear_custom_qss(self):
        if hasattr(self, "txt_custom_qss"):
            self.txt_custom_qss.clear()
            self.apply_now()

    def _read_base_qss(self):
        path = Path("ui") / "styles.qss"
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""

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
        self._reload_records()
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

    def _reload_records(self):
        self._records_by_key = {
            item["key"]: item for item in load_auto_permission_items() if item.get("key")
        }
        return self._records_by_key

    def refresh_structure(self):
        if not hasattr(self, "tree_structure_pages"):
            return
        previous_group = self._structure_current_group
        previous_key = self._structure_selected_key
        self._reload_records()
        self._structure_group_map = {}
        self.tree_structure_pages.blockSignals(True)
        self.tree_structure_pages.clear()

        grouped = {}
        for record in self._records_by_key.values():
            parent = self._record_parent_label(record)
            context = self._record_context_label(record)
            grouped.setdefault(parent, {}).setdefault(context, []).append(record)

        for parent in sorted(grouped):
            contexts = grouped[parent]
            total = sum(len(records) for records in contexts.values())
            parent_id = self._register_structure_group(parent, None)
            parent_item = QTreeWidgetItem(self.tree_structure_pages)
            parent_item.setText(0, parent)
            parent_item.setText(1, str(total))
            parent_item.setData(0, Qt.UserRole, parent_id)
            for context in sorted(contexts):
                records = contexts[context]
                context_id = self._register_structure_group(parent, context)
                child = QTreeWidgetItem(parent_item)
                child.setText(0, context)
                child.setText(1, str(len(records)))
                child.setData(0, Qt.UserRole, context_id)

        self.tree_structure_pages.expandToDepth(1)
        self.tree_structure_pages.resizeColumnToContents(0)
        self.tree_structure_pages.blockSignals(False)
        self.filter_structure_pages()

        if previous_group in self._structure_group_map:
            self._select_structure_group(previous_group)
        elif self.tree_structure_pages.topLevelItemCount():
            self.tree_structure_pages.setCurrentItem(self.tree_structure_pages.topLevelItem(0))
        else:
            self._draw_empty_structure("Aucun element detecte. Lancez Analyser pages.")

        if previous_key in self._records_by_key:
            self._select_structure_key(previous_key)

    def filter_structure_pages(self):
        if not hasattr(self, "tree_structure_pages"):
            return
        query = self.inp_structure_search.text().strip().lower() if hasattr(self, "inp_structure_search") else ""
        for i in range(self.tree_structure_pages.topLevelItemCount()):
            parent_item = self.tree_structure_pages.topLevelItem(i)
            parent_match = self._structure_group_matches(parent_item.data(0, Qt.UserRole), query)
            child_visible = False
            for child_index in range(parent_item.childCount()):
                child = parent_item.child(child_index)
                match = self._structure_group_matches(child.data(0, Qt.UserRole), query)
                child.setHidden(not match)
                child_visible = child_visible or match
            parent_item.setHidden(not (parent_match or child_visible))

    def on_structure_group_selected(self):
        items = self.tree_structure_pages.selectedItems()
        group_id = items[0].data(0, Qt.UserRole) if items else None
        if not group_id:
            return
        self._structure_current_group = group_id
        self._draw_structure_group(group_id)

    def on_structure_scene_selection_changed(self):
        if self._structure_syncing_selection:
            return
        for item in self.structure_scene.selectedItems():
            group_id = item.data(1)
            if group_id:
                self._select_structure_group(group_id)
                return
            key = item.data(0)
            if key:
                self._select_structure_key(key, update_scene=False)
                return

    def _draw_structure_group(self, group_id):
        parent, context = self._structure_group_map.get(group_id, ("Interface", None))
        page_records = self._records_for_structure_group(self._structure_group_id(parent, None), fallback_parent=parent)
        records = self._records_for_structure_group(group_id)
        self.structure_scene.clear()
        self._structure_items_by_key = {}
        self._set_structure_editor_enabled(False)

        if not page_records:
            self._draw_empty_structure("Aucun element dans cette section.")
            return

        title = parent if context is None else f"{parent} / {context}"
        self.lbl_structure_title.setText(title)
        self.lbl_structure_hint.setText(f"{len(records)} elements dans la vue. Sidebar, tabs et contenu restent accessibles.")

        page_width = 1180
        sidebar_w = 238
        main_x = sidebar_w + 16
        main_w = page_width - main_x - 18
        top = 16
        overrides = self.ui_config.setdefault("element_overrides", {})

        sidebar = QGraphicsRectItem(0, 0, sidebar_w, 720)
        sidebar.setBrush(QBrush(QColor("#ffffff")))
        sidebar.setPen(QPen(QColor("#d9e1e8"), 1))
        sidebar.setZValue(-10)
        self.structure_scene.addItem(sidebar)
        self._add_scene_text("GoldShop", 18, 18, "#0f766e", bold=True)
        self._add_scene_text("Navigation", 18, 42, "#64748b")

        nav_y = 76
        for parent_label, count in self._structure_parent_counts():
            nav_group_id = self._structure_group_id(parent_label, None)
            selected = parent_label == parent
            item_h = 34
            nav_item = QGraphicsRectItem(12, nav_y, sidebar_w - 24, item_h)
            nav_item.setBrush(QBrush(QColor("#e8f7f4" if selected else "#ffffff")))
            nav_item.setPen(QPen(QColor("#0f8f83" if selected else "#edf1f5"), 1.1))
            nav_item.setData(1, nav_group_id)
            nav_item.setToolTip(nav_group_id)
            nav_item.setFlag(QGraphicsItem.ItemIsSelectable, True)
            self.structure_scene.addItem(nav_item)
            self._add_scene_text(self._short_text(parent_label, 24), 10, 8, "#0f172a", bold=selected, parent=nav_item)
            self._add_scene_text(str(count), sidebar_w - 62, 8, "#64748b", parent=nav_item)
            nav_y += item_h + 6

        header = QGraphicsRectItem(main_x, top, main_w, 64)
        header.setBrush(QBrush(QColor("#ffffff")))
        header.setPen(QPen(QColor("#d9e1e8"), 1))
        self.structure_scene.addItem(header)
        self._add_scene_text(parent, main_x + 18, top + 14, "#0f172a", bold=True)
        self._add_scene_text("Representation proche de la fenetre: navigation, tabs, contenu, actions et donnees", main_x + 18, top + 40, "#64748b")

        contexts = {}
        for record in page_records:
            contexts.setdefault(self._record_context_label(record), []).append(record)

        tab_y = top + 78
        tab_x = main_x
        tab_row_y = tab_y
        tab_h = 34
        tab_gap = 5
        complete_group_id = self._structure_group_id(parent, None)
        tab_x, tab_row_y = self._draw_structure_tab_pill(
            "Vue complete", complete_group_id, context is None, tab_x, tab_row_y, tab_h, tab_gap, main_x, main_w
        )
        for section_name in sorted(contexts):
            section_group_id = self._structure_group_id(parent, section_name)
            tab_x, tab_row_y = self._draw_structure_tab_pill(
                section_name,
                section_group_id,
                context == section_name,
                tab_x,
                tab_row_y,
                tab_h,
                tab_gap,
                main_x,
                main_w,
            )

        y = tab_row_y + tab_h + 16
        content = QGraphicsRectItem(main_x, y, main_w, 420)
        content.setBrush(QBrush(QColor("#ffffff")))
        content.setPen(QPen(QColor("#d9e1e8"), 1))
        content.setZValue(-8)
        self.structure_scene.addItem(content)

        visible_contexts = [context] if context is not None else sorted(contexts)
        for section_name in visible_contexts:
            section_records = contexts.get(section_name, [])
            y = self._draw_structure_context_section(section_name, section_records, main_x + 14, y + 14, main_w - 28, overrides)

        scene_h = max(y + 28, nav_y + 16, 720)
        content.setRect(main_x, tab_row_y + tab_h + 16, main_w, scene_h - (tab_row_y + tab_h + 34))
        app_bg = QGraphicsRectItem(0, 0, page_width, scene_h)
        app_bg.setBrush(QBrush(QColor("#f3f5f8")))
        app_bg.setPen(QPen(QColor("#cbd5e1"), 1))
        app_bg.setZValue(-30)
        self.structure_scene.addItem(app_bg)
        sidebar.setRect(0, 0, sidebar_w, scene_h)
        self.structure_scene.setSceneRect(0, 0, page_width, scene_h)
        QTimer.singleShot(0, self._fit_structure_view)

    def _draw_structure_tab_pill(self, label, group_id, selected, x, y, height, gap, main_x, main_w):
        width = min(190, max(112, 54 + len(str(label)) * 7))
        if x + width > main_x + main_w:
            x = main_x
            y += height + gap
        tab = QGraphicsRectItem(x, y, width, height)
        tab.setBrush(QBrush(QColor("#ffffff" if selected else "#eef3f7")))
        tab.setPen(QPen(QColor("#0f8f83" if selected else "#d9e1e8"), 1.2))
        tab.setData(1, group_id)
        tab.setToolTip(group_id)
        tab.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.structure_scene.addItem(tab)
        self._add_scene_text(self._short_text(label, 22), 10, 8, "#0f172a" if selected else "#475569", bold=selected, parent=tab)
        return x + width + gap, y

    def _draw_structure_context_section(self, section_name, records, x, y, width, overrides):
        section_records = sorted(
            records,
            key=lambda item: (self._record_type(item), self._record_label(item).lower(), item.get("key") or ""),
        )
        card_w = 206
        card_h = 74
        gap = 10
        columns = max(1, int((width + gap) // (card_w + gap)))
        rows = (len(section_records) + columns - 1) // columns if section_records else 1
        section_h = 42 + rows * (card_h + gap) + 12
        band = QGraphicsRectItem(x, y, width, section_h)
        band.setBrush(QBrush(QColor("#f8fafc")))
        band.setPen(QPen(QColor("#dbe4ee"), 1))
        self.structure_scene.addItem(band)
        self._add_scene_text(section_name, x + 12, y + 12, "#1f2937", bold=True)
        self._add_scene_text(f"{len(section_records)} elements", x + width - 112, y + 12, "#64748b")

        if not section_records:
            self._add_scene_text("Aucun element detecte", x + 16, y + 52, "#64748b")
            return y + section_h + 12

        for index, record in enumerate(section_records):
            key = record.get("key")
            row = index // columns
            col = index % columns
            card_x = x + 12 + col * (card_w + gap)
            card_y = y + 42 + row * (card_h + gap)
            self._draw_structure_record(record, overrides.get(key, {}), card_x, card_y, card_w, card_h)
        return y + section_h + 12

    def _draw_structure_record(self, record, override, x, y, width, height):
        key = record.get("key")
        record_type = self._record_type(record)
        fill, border = self._structure_colors(record_type)
        rect = QGraphicsRectItem(x, y, width, height)
        rect.setBrush(QBrush(QColor(fill)))
        pen = QPen(QColor(border), 1.4)
        if override.get("visible") is False:
            pen.setColor(QColor("#dc2626"))
            pen.setStyle(Qt.DashLine)
            rect.setOpacity(0.48)
        elif override.get("enabled") is False:
            pen.setColor(QColor("#64748b"))
            pen.setStyle(Qt.DashLine)
            rect.setOpacity(0.72)
        rect.setPen(pen)
        rect.setData(0, key)
        rect.setToolTip(key)
        rect.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.structure_scene.addItem(rect)
        self._structure_items_by_key[key] = rect

        badge = self._short_text(record_type or "element", 18)
        label = self._short_text(self._record_label(record), 28)
        key_text = self._short_text(key or "", 32)
        self._add_scene_text(badge, 10, 7, "#334155", parent=rect)
        self._add_scene_text(label, 10, 28, "#0f172a", bold=True, parent=rect)
        self._add_scene_text(key_text, 10, 51, "#64748b", parent=rect)

    def _draw_empty_structure(self, message):
        self.structure_scene.clear()
        self._structure_items_by_key = {}
        self.lbl_structure_title.setText("Plan visuel")
        self.lbl_structure_hint.setText(message)
        self._add_scene_text(message, 28, 28, "#64748b")
        self.structure_scene.setSceneRect(0, 0, 720, 240)
        QTimer.singleShot(0, self._fit_structure_view)

    def _add_scene_text(self, text, x, y, color, bold=False, parent=None):
        item = QGraphicsSimpleTextItem(text, parent)
        font = item.font()
        font.setPointSize(9)
        font.setBold(bold)
        item.setFont(font)
        item.setBrush(QBrush(QColor(color)))
        item.setPos(x, y)
        item.setAcceptedMouseButtons(Qt.NoButton)
        if parent is None:
            self.structure_scene.addItem(item)
        return item

    def _fit_structure_view(self):
        if not hasattr(self, "view_structure"):
            return
        rect = self.structure_scene.sceneRect()
        self.view_structure.resetTransform()
        viewport_width = max(1, self.view_structure.viewport().width() - 18)
        if rect.isValid() and rect.width() > viewport_width:
            scale = max(0.65, min(1.0, viewport_width / rect.width()))
            self.view_structure.scale(scale, scale)
        self.view_structure.centerOn(rect.left() + rect.width() / 2, rect.top() + 220)

    def _select_structure_group(self, group_id):
        for i in range(self.tree_structure_pages.topLevelItemCount()):
            top = self.tree_structure_pages.topLevelItem(i)
            if top.data(0, Qt.UserRole) == group_id:
                self.tree_structure_pages.setCurrentItem(top)
                return True
            for child_index in range(top.childCount()):
                child = top.child(child_index)
                if child.data(0, Qt.UserRole) == group_id:
                    self.tree_structure_pages.setCurrentItem(child)
                    return True
        return False

    def _select_structure_key(self, key, update_scene=True):
        record = self._records_by_key.get(key)
        if not record:
            return
        self._structure_selected_key = key
        self._set_structure_editor_enabled(True)
        self.lbl_structure_element_label.setText(self._record_label(record))
        self.lbl_structure_element_type.setText(self._record_type(record))
        self.txt_structure_key.setPlainText(key)
        self.txt_structure_source.setPlainText(record.get("source") or "")
        self._load_structure_override_to_editor(key)
        if update_scene and key in self._structure_items_by_key:
            self._structure_syncing_selection = True
            for item_key, item in self._structure_items_by_key.items():
                item.setSelected(item_key == key)
            self._structure_syncing_selection = False

    def _load_structure_override_to_editor(self, key):
        override = self.ui_config.setdefault("element_overrides", {}).get(key, {})
        self.chk_structure_visible.setChecked(bool(override.get("visible", True)))
        self.chk_structure_enabled.setChecked(bool(override.get("enabled", True)))
        self.inp_structure_text.setText(str(override.get("text") or ""))
        self.inp_structure_tooltip.setText(str(override.get("tooltip") or ""))
        self.spin_structure_width.setValue(int(override.get("width") or 0))
        self.spin_structure_height.setValue(int(override.get("height") or 0))
        self.spin_structure_column_width.setValue(int(override.get("column_width") or 0))
        self.txt_structure_style.setPlainText(str(override.get("style_sheet") or ""))

    def save_structure_override(self):
        if not self._structure_selected_key:
            return
        override = {
            "visible": self.chk_structure_visible.isChecked(),
            "enabled": self.chk_structure_enabled.isChecked(),
            "text": self.inp_structure_text.text().strip(),
            "tooltip": self.inp_structure_tooltip.text().strip(),
            "width": self.spin_structure_width.value(),
            "height": self.spin_structure_height.value(),
            "column_width": self.spin_structure_column_width.value(),
            "style_sheet": self.txt_structure_style.toPlainText().strip(),
        }
        cleaned = {key: value for key, value in override.items() if value not in ("", 0)}
        cleaned["visible"] = override["visible"]
        cleaned["enabled"] = override["enabled"]
        self.ui_config.setdefault("element_overrides", {})[self._structure_selected_key] = cleaned
        self.apply_now()

    def reset_structure_override(self):
        if not self._structure_selected_key:
            return
        self.ui_config.setdefault("element_overrides", {}).pop(self._structure_selected_key, None)
        self._load_structure_override_to_editor(self._structure_selected_key)
        self.apply_now()

    def copy_structure_key(self):
        if self._structure_selected_key:
            from PySide6.QtWidgets import QApplication

            QApplication.clipboard().setText(self._structure_selected_key)

    def open_structure_key_in_elements(self):
        if not self._structure_selected_key:
            return
        self.tabs.setCurrentIndex(2)
        item = self._find_tree_item_by_key(self.tree_elements, self._structure_selected_key)
        if item:
            self.tree_elements.setCurrentItem(item)
            self.tree_elements.scrollToItem(item)

    def _find_tree_item_by_key(self, tree, key):
        for i in range(tree.topLevelItemCount()):
            found = self._find_child_item_by_key(tree.topLevelItem(i), key)
            if found:
                return found
        return None

    def _find_child_item_by_key(self, item, key):
        if item.data(0, Qt.UserRole) == key:
            return item
        for index in range(item.childCount()):
            found = self._find_child_item_by_key(item.child(index), key)
            if found:
                return found
        return None

    def _set_structure_editor_enabled(self, enabled):
        widgets = [
            self.chk_structure_visible,
            self.chk_structure_enabled,
            self.inp_structure_text,
            self.inp_structure_tooltip,
            self.spin_structure_width,
            self.spin_structure_height,
            self.spin_structure_column_width,
            self.txt_structure_style,
            self.btn_structure_copy_key,
            self.btn_structure_open_list,
            self.btn_structure_save,
            self.btn_structure_reset,
        ]
        for widget in widgets:
            widget.setEnabled(enabled)

    def _register_structure_group(self, parent, context):
        group_id = self._structure_group_id(parent, context)
        self._structure_group_map[group_id] = (parent, context)
        return group_id

    def _structure_group_id(self, parent, context):
        return f"{parent}\x1f{context if context is not None else '*'}"

    def _records_for_structure_group(self, group_id, fallback_parent=None):
        parent, context = self._structure_group_map.get(group_id, (fallback_parent or "", None))
        records = []
        for record in self._records_by_key.values():
            if self._record_parent_label(record) != parent:
                continue
            if context is not None and self._record_context_label(record) != context:
                continue
            records.append(record)
        return records

    def _structure_parent_counts(self):
        counts = {}
        for record in self._records_by_key.values():
            parent = self._record_parent_label(record)
            counts[parent] = counts.get(parent, 0) + 1
        return sorted(counts.items(), key=lambda item: item[0].lower())

    def _structure_group_matches(self, group_id, query):
        if not query:
            return True
        parent, context = self._structure_group_map.get(group_id, ("", ""))
        records = self._records_for_structure_group(group_id)
        blob = " ".join(
            [parent or "", context or ""]
            + [
                " ".join(
                    str(record.get(field) or "")
                    for field in ("key", "label", "control_type", "record_type", "source", "parent_label")
                )
                for record in records
            ]
        ).lower()
        return query in blob

    def _record_parent_label(self, record):
        return record.get("parent_label") or record.get("parent_key") or "Interface"

    def _record_context_label(self, record):
        return record.get("context_label") or record.get("control_type") or "Elements"

    def _record_type(self, record):
        return str(record.get("control_type") or record.get("record_type") or "")

    def _record_label(self, record):
        return str(record.get("label") or record.get("key") or "Element")

    def _structure_colors(self, record_type):
        value = (record_type or "").lower()
        if "button" in value or "action" in value:
            return "#d9ecff", "#60a5fa"
        if "table" in value or "column" in value:
            return "#ffedd5", "#fb923c"
        if "data" in value or "container" in value:
            return "#dcfce7", "#22c55e"
        if "label" in value or "field" in value or "text" in value:
            return "#ede9fe", "#a78bfa"
        return "#f1f5f9", "#94a3b8"

    def _short_text(self, text, limit):
        value = str(text or "")
        if len(value) <= limit:
            return value
        return value[: max(0, limit - 3)] + "..."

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
