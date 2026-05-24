"""Interface customization panel: QSS styling plus functional structure controls."""

from __future__ import annotations

import copy
import re
from collections import defaultdict
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import Qt, QRegularExpression
from PySide6.QtGui import QBrush, QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QInputDialog,
    QMessageBox,
    QPushButton,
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
from ui.ui_customization import (
    DEFAULT_LAYOUT_STRUCTURE,
    DEFAULT_SIDEBAR_ITEMS,
    DEFAULT_TAB_LAYOUTS,
    active_theme,
    build_application_stylesheet,
    ensure_ui_customization,
    layout_structure,
)


QSS_PROFILE_NONE_LABEL = "QSS actuel / non enregistre"


class QssSyntaxHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.rules = [
            (QRegularExpression(r"\bQ[A-Za-z0-9_]+\b"), self._fmt("#2563eb", bold=True)),
            (QRegularExpression(r"#[A-Za-z_][A-Za-z0-9_-]*"), self._fmt("#7c3aed")),
            (QRegularExpression(r"\.[A-Za-z_][A-Za-z0-9_-]*"), self._fmt("#0891b2")),
            (QRegularExpression(r":[A-Za-z_-]+"), self._fmt("#d97706")),
            (QRegularExpression(r"\[[^\]]+\]"), self._fmt("#be123c")),
            (QRegularExpression(r"\b[a-zA-Z-]+(?=\s*:)"), self._fmt("#0f766e", bold=True)),
            (QRegularExpression(r"#[0-9a-fA-F]{3,8}\b"), self._fmt("#b91c1c")),
            (QRegularExpression(r"\b\d+(\.\d+)?(px|pt|em|rem|%)?\b"), self._fmt("#9333ea")),
            (QRegularExpression(r'"[^"]*"'), self._fmt("#4d7c0f")),
            (QRegularExpression(r"'[^']*'"), self._fmt("#4d7c0f")),
            (QRegularExpression(r"[{};:]"), self._fmt("#111827", bold=True)),
        ]
        self.comment_format = self._fmt("#64748b", italic=True)

    def highlightBlock(self, text):
        for expression, text_format in self.rules:
            matches = expression.globalMatch(text)
            while matches.hasNext():
                match = matches.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), text_format)

        self.setCurrentBlockState(0)
        start = 0 if self.previousBlockState() == 1 else text.find("/*")
        while start >= 0:
            end = text.find("*/", start + 2)
            if end == -1:
                self.setCurrentBlockState(1)
                length = len(text) - start
            else:
                length = end - start + 2
            self.setFormat(start, length, self.comment_format)
            start = text.find("/*", start + max(length, 2))

    def _fmt(self, color, bold=False, italic=False):
        text_format = QTextCharFormat()
        text_format.setForeground(QColor(color))
        if bold:
            text_format.setFontWeight(QFont.Bold)
        text_format.setFontItalic(italic)
        return text_format


class StructureDesignerDialog(QDialog):
    def __init__(self, config, save_callback, parent=None):
        super().__init__(parent)
        self.setObjectName("structureDesignerDialog")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle("Structure du programme")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.setWindowFlag(Qt.WindowMinimizeButtonHint, True)
        self.setSizeGripEnabled(True)
        self.ui_config = ensure_ui_customization(config)
        self.setStyleSheet(self._dialog_stylesheet(parent))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.editor = InterfaceCustomizationTab(config, save_callback, structure_only=True)
        layout.addWidget(self.editor)
        self._fit_to_available_screen(parent)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)

    def showEvent(self, event):
        self._fit_to_available_screen(self.parentWidget())
        self.setWindowState(self.windowState() | Qt.WindowMaximized)
        super().showEvent(event)

    def _fit_to_available_screen(self, parent=None):
        screen = self._resolve_screen(parent)
        if screen is None:
            return

        geometry = screen.availableGeometry()
        if not geometry.isValid():
            return

        min_width = min(max(900, int(geometry.width() * 0.70)), geometry.width())
        min_height = min(max(620, int(geometry.height() * 0.70)), geometry.height())
        self.setMinimumSize(min_width, min_height)
        self.setGeometry(geometry)

    def _resolve_screen(self, parent=None):
        for widget in (parent, self):
            if widget is None:
                continue
            window = widget.window()
            handle = window.windowHandle() if window is not None else None
            if handle is not None and handle.screen() is not None:
                return handle.screen()
            if window is not None and window.screen() is not None:
                return window.screen()

        app = QApplication.instance()
        return app.primaryScreen() if app is not None else None

    def _dialog_stylesheet(self, parent=None):
        zoom_scale = 1.0
        if parent is not None:
            zoom_scale = getattr(parent.window(), "zoom_scale", 1.0)
        theme = active_theme(self.ui_config)
        palette = theme.get("palette", {})
        background = palette.get("background", "#f5f7f9")
        surface = palette.get("surface", "#ffffff")
        surface_alt = palette.get("surface_alt", "#eef3f7")
        border = palette.get("border", "#d9e1e8")
        text = palette.get("text", "#1f2933")
        muted = palette.get("muted", "#6b7280")
        primary = palette.get("primary", "#007572")
        radius = int(theme.get("layout", {}).get("radius", 5) or 5)
        base_qss = build_application_stylesheet(self.ui_config, zoom_scale)
        safeguard_qss = f"""
        QDialog#structureDesignerDialog,
        QDialog#structureDesignerDialog QWidget#interfaceCustomizationTab {{
            background: {background};
            color: {text};
        }}
        QDialog#structureDesignerDialog QFrame#structureToolbar {{
            background: {surface};
            border: 1px solid {border};
            border-radius: {radius}px;
        }}
        QDialog#structureDesignerDialog QFrame#panel {{
            background: {surface};
            border: 1px solid {border};
            border-radius: {radius}px;
        }}
        QDialog#structureDesignerDialog QLabel#pageTitle {{
            color: {text};
            font-size: 22px;
            font-weight: 800;
        }}
        QDialog#structureDesignerDialog QLabel#sectionTitle {{
            color: {text};
            font-size: 15px;
            font-weight: 700;
        }}
        QDialog#structureDesignerDialog QLabel#mutedLabel {{
            color: {muted};
        }}
        QDialog#structureDesignerDialog QLabel#countPill {{
            background: {surface_alt};
            border: 1px solid {border};
            border-radius: {radius}px;
            color: {text};
            padding: 4px 8px;
            font-weight: 700;
        }}
        QDialog#structureDesignerDialog QSplitter::handle {{
            background: {border};
        }}
        QDialog#structureDesignerDialog QSplitter::handle:hover {{
            background: {primary};
        }}
        """
        return f"{base_qss}\n{safeguard_qss}"


class InterfaceCustomizationTab(QWidget):
    def __init__(self, config, save_callback, structure_only=False):
        super().__init__()
        self.setObjectName("interfaceCustomizationTab")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.config = config
        self.save_callback = save_callback
        self.structure_only = structure_only
        self.ui_config = ensure_ui_customization(self.config)
        self._records_by_key = {}
        self._selected_structure_key = None
        self._structure_scope = (None, None)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Structure" if self.structure_only else "Interface")
        title.setObjectName("pageTitle")
        subtitle_text = (
            "Designer large pour sidebar, tabs et zones de boutons."
            if self.structure_only
            else "QSS pour le style, structure pour les controles fonctionnels."
        )
        subtitle = QLabel(subtitle_text)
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

        if self.structure_only:
            main_layout.addWidget(self._build_structure_tab(), 1)
            self.refresh_structure()
            return

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_qss_tab(), qta.icon("fa5s.code"), "QSS")
        self.tabs.addTab(
            self._lazy_tab(self._build_qss_reference_tab, self.refresh_qss_reference),
            qta.icon("fa5s.book"),
            "Reference QSS",
        )
        self.tabs.addTab(
            self._lazy_tab(self._build_structure_tab, self.refresh_structure),
            qta.icon("fa5s.sitemap"),
            "Structure",
        )
        self.tabs.currentChanged.connect(self._load_lazy_tab_at)
        main_layout.addWidget(self.tabs, 1)

        self.load_qss_to_widgets()

    def _lazy_tab(self, factory, after_load):
        page = QWidget()
        layout = QVBoxLayout(page)
        message = QLabel("Le contenu sera charge lors de l'ouverture de cet onglet.")
        message.setAlignment(Qt.AlignCenter)
        layout.addWidget(message, 1)
        page._lazy_factory = factory
        page._after_lazy_load = after_load
        return page

    def _load_lazy_tab_at(self, index):
        page = self.tabs.widget(index)
        factory = getattr(page, "_lazy_factory", None)
        if not callable(factory):
            return page

        after_load = getattr(page, "_after_lazy_load", None)
        icon = self.tabs.tabIcon(index)
        title = self.tabs.tabText(index)
        built = factory()
        self.tabs.blockSignals(True)
        self.tabs.removeTab(index)
        self.tabs.insertTab(index, built, icon, title)
        self.tabs.setCurrentIndex(index)
        self.tabs.blockSignals(False)
        if callable(after_load):
            after_load()
        return built

    def _build_qss_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        self.inp_qss_search = QLineEdit()
        self.inp_qss_search.setPlaceholderText("Rechercher dans le QSS...")
        self.inp_qss_search.setClearButtonEnabled(True)
        self.btn_find_current = self._make_button("Chercher actif", "fa5s.search")
        self.btn_find_current.clicked.connect(lambda: self.find_qss(self.txt_qss_current))
        self.btn_find_custom = self._make_button("Chercher perso.", "fa5s.search")
        self.btn_find_custom.clicked.connect(lambda: self.find_qss(self.txt_custom_qss))
        self.lbl_qss_status = QLabel("QSS pret")
        self.lbl_qss_status.setObjectName("mutedLabel")
        toolbar.addWidget(self.inp_qss_search, 1)
        toolbar.addWidget(self.btn_find_current)
        toolbar.addWidget(self.btn_find_custom)
        toolbar.addWidget(self.lbl_qss_status)
        layout.addLayout(toolbar)

        profile_bar = QFrame()
        profile_bar.setObjectName("panel")
        profile_layout = QHBoxLayout(profile_bar)
        profile_layout.setContentsMargins(10, 8, 10, 8)
        profile_layout.setSpacing(8)
        profile_title = QLabel("Profils QSS")
        profile_title.setObjectName("sectionTitle")
        self.cmb_qss_profile = QComboBox()
        self.cmb_qss_profile.setMinimumWidth(260)
        self.cmb_qss_profile.currentIndexChanged.connect(self._update_qss_profile_actions)
        self.btn_load_qss_profile = self._make_button("Charger", "fa5s.folder-open")
        self.btn_load_qss_profile.clicked.connect(self.load_selected_qss_profile)
        self.btn_save_qss_profile = self._make_button("Enregistrer profil", "fa5s.save", primary=True)
        self.btn_save_qss_profile.clicked.connect(self.save_current_qss_profile)
        self.btn_save_qss_profile_as = self._make_button("Enregistrer sous", "fa5s.plus")
        self.btn_save_qss_profile_as.clicked.connect(self.save_qss_profile_as)
        self.btn_rename_qss_profile = self._make_button("Renommer", "fa5s.pen")
        self.btn_rename_qss_profile.clicked.connect(self.rename_selected_qss_profile)
        self.btn_delete_qss_profile = self._make_button("Supprimer", "fa5s.trash")
        self.btn_delete_qss_profile.clicked.connect(self.delete_selected_qss_profile)
        profile_layout.addWidget(profile_title)
        profile_layout.addWidget(self.cmb_qss_profile, 1)
        profile_layout.addWidget(self.btn_load_qss_profile)
        profile_layout.addWidget(self.btn_save_qss_profile)
        profile_layout.addWidget(self.btn_save_qss_profile_as)
        profile_layout.addWidget(self.btn_rename_qss_profile)
        profile_layout.addWidget(self.btn_delete_qss_profile)
        layout.addWidget(profile_bar)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        current_panel = QFrame()
        current_panel.setObjectName("panel")
        current_layout = QVBoxLayout(current_panel)
        current_layout.setContentsMargins(12, 12, 12, 12)
        current_layout.setSpacing(8)
        current_layout.addWidget(QLabel("QSS actif du programme"))

        self.txt_qss_current = self._make_code_editor(read_only=True)
        current_layout.addWidget(self.txt_qss_current, 1)

        current_actions = QHBoxLayout()
        self.btn_refresh = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh.clicked.connect(self.refresh_qss_preview)
        self.btn_use_current = self._make_button("Utiliser comme base", "fa5s.copy")
        self.btn_use_current.clicked.connect(self.copy_current_qss_to_custom)
        current_actions.addWidget(self.btn_refresh)
        current_actions.addWidget(self.btn_use_current)
        current_layout.addLayout(current_actions)
        splitter.addWidget(current_panel)

        custom_panel = QFrame()
        custom_panel.setObjectName("panel")
        custom_layout = QVBoxLayout(custom_panel)
        custom_layout.setContentsMargins(12, 12, 12, 12)
        custom_layout.setSpacing(8)
        custom_layout.addWidget(QLabel("QSS personnalise"))

        self.txt_custom_qss = self._make_code_editor(read_only=False)
        self.txt_custom_qss.setPlaceholderText(
            "QPushButton[primary=\"true\"] {\n"
            "    background: #0f766e;\n"
            "    color: white;\n"
            "}"
        )
        self.txt_custom_qss.textChanged.connect(self.update_qss_status)
        custom_layout.addWidget(self.txt_custom_qss, 1)

        custom_actions = QHBoxLayout()
        self.btn_clear = self._make_button("Vider", "fa5s.eraser")
        self.btn_clear.clicked.connect(self.clear_custom_qss)
        self.btn_apply_bottom = self._make_button("Appliquer", "fa5s.play", primary=True)
        self.btn_apply_bottom.clicked.connect(self.apply_now)
        self.btn_save_bottom = self._make_button("Enregistrer", "fa5s.save", primary=True)
        self.btn_save_bottom.clicked.connect(self.save_now)
        custom_actions.addStretch()
        custom_actions.addWidget(self.btn_clear)
        custom_actions.addWidget(self.btn_apply_bottom)
        custom_actions.addWidget(self.btn_save_bottom)
        custom_layout.addLayout(custom_actions)
        splitter.addWidget(custom_panel)
        splitter.setSizes([560, 620])
        return page

    def _build_qss_reference_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        label = QLabel("Reference textuelle des selecteurs et proprietes QSS disponibles")
        label.setObjectName("mutedLabel")
        toolbar.addWidget(label)
        toolbar.addStretch()
        self.btn_refresh_qss_reference = self._make_button("Actualiser reference", "fa5s.sync")
        self.btn_refresh_qss_reference.clicked.connect(self.refresh_qss_reference)
        self.btn_copy_qss_reference = self._make_button("Copier reference", "fa5s.copy")
        self.btn_copy_qss_reference.clicked.connect(self.copy_qss_reference)
        toolbar.addWidget(self.btn_refresh_qss_reference)
        toolbar.addWidget(self.btn_copy_qss_reference)
        layout.addLayout(toolbar)

        self.txt_qss_reference = self._make_code_editor(read_only=True)
        layout.addWidget(self.txt_qss_reference, 1)
        return page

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
        layout = self._layout_config()
        sidebar = layout.get("sidebar", {})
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
            index = self._sidebar_group_index(data.get("group_id"))
            self._move_list_item(groups, index, direction)
        elif data.get("type") == "sidebar_item":
            group = self._sidebar_group_by_id(data.get("group_id"))
            if group:
                index = group.get("items", []).index(data.get("key"))
                self._move_list_item(group["items"], index, direction)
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
        if data.get("type") != "sidebar_item":
            return
        hidden = self._layout_config()["sidebar"].setdefault("hidden", [])
        self._toggle_key_in_list(hidden, data.get("key"))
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
        if not key or not page_key:
            return
        order = self._layout_config()["tabs"][page_key]["order"]
        self._move_list_item(order, order.index(key), direction)
        self._save_layout_designer_change()

    def toggle_tab_advanced_mode(self):
        key = self._current_tabs_key()
        page_key = self.cmb_tabs_page.currentData()
        if not key or not page_key:
            return
        advanced = self._layout_config()["tabs"][page_key].setdefault("advanced", [])
        self._toggle_key_in_list(advanced, key)
        self._save_layout_designer_change()

    def toggle_tab_hidden(self):
        key = self._current_tabs_key()
        page_key = self.cmb_tabs_page.currentData()
        if not key or not page_key:
            return
        hidden = self._layout_config()["tabs"][page_key].setdefault("hidden", [])
        self._toggle_key_in_list(hidden, key)
        self._save_layout_designer_change()

    def reset_tabs_layout(self):
        page_key = self.cmb_tabs_page.currentData()
        if not page_key:
            return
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
        if not key:
            return
        hidden = self._layout_config().setdefault("hidden_elements", [])
        self._toggle_key_in_list(hidden, key)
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

    def open_structure_designer_dialog(self):
        dialog = StructureDesignerDialog(self.config, self.save_callback, self)
        dialog.exec()
        self.ui_config = ensure_ui_customization(self.config)

    def update_config_dict(self):
        ensure_ui_customization(self.config)
        self.ui_config = self.config["ui_customization"]
        if hasattr(self, "txt_custom_qss"):
            self.ui_config["custom_qss"] = self.txt_custom_qss.toPlainText()
        if hasattr(self, "cmb_qss_profile"):
            self.ui_config["active_qss_profile"] = self._selected_qss_profile_name()
        layout_structure(self.ui_config)

    def apply_now(self):
        self.update_config_dict()
        main_window = self._customization_host_window()
        if hasattr(main_window, "apply_ui_customization_config"):
            main_window.apply_ui_customization_config(self.ui_config)
        if hasattr(self, "txt_qss_current"):
            self.refresh_qss_preview()

    def save_now(self):
        self.update_config_dict()
        self.save_callback()
        if hasattr(self, "txt_qss_current"):
            self.refresh_qss_preview()

    def _customization_host_window(self):
        current = self
        while current is not None:
            if hasattr(current, "apply_ui_customization_config"):
                return current
            current = current.parentWidget()
        return self.window()

    def load_qss_to_widgets(self):
        self._refresh_qss_profile_combo(str(self.ui_config.get("active_qss_profile") or ""))
        self.txt_custom_qss.setPlainText(str(self.ui_config.get("custom_qss") or ""))
        self.refresh_qss_preview()
        self.update_qss_status()

    def _qss_profiles(self):
        profiles = self.ui_config.setdefault("qss_profiles", {})
        if not isinstance(profiles, dict):
            profiles = {}
            self.ui_config["qss_profiles"] = profiles
        return profiles

    def _selected_qss_profile_name(self):
        if not hasattr(self, "cmb_qss_profile"):
            return ""
        data = self.cmb_qss_profile.currentData()
        return str(data or "").strip()

    def _refresh_qss_profile_combo(self, selected_name=None):
        if not hasattr(self, "cmb_qss_profile"):
            return

        profiles = self._qss_profiles()
        selected_name = str(selected_name if selected_name is not None else self._selected_qss_profile_name() or "").strip()
        if selected_name and selected_name not in profiles:
            selected_name = ""

        self.cmb_qss_profile.blockSignals(True)
        self.cmb_qss_profile.clear()
        self.cmb_qss_profile.addItem(QSS_PROFILE_NONE_LABEL, "")
        for name in sorted(profiles.keys(), key=str.lower):
            self.cmb_qss_profile.addItem(name, name)
        index = self.cmb_qss_profile.findData(selected_name)
        self.cmb_qss_profile.setCurrentIndex(index if index >= 0 else 0)
        self.cmb_qss_profile.blockSignals(False)
        self._update_qss_profile_actions()

    def _update_qss_profile_actions(self):
        name = self._selected_qss_profile_name()
        has_profile = bool(name)
        if hasattr(self, "btn_load_qss_profile"):
            self.btn_load_qss_profile.setEnabled(has_profile)
            self.btn_rename_qss_profile.setEnabled(has_profile)
            self.btn_delete_qss_profile.setEnabled(has_profile)
            self.btn_save_qss_profile.setText("Enregistrer profil" if has_profile else "Enregistrer sous")
        self.update_qss_status()

    def _store_qss_profile(self, name, qss_text):
        name = " ".join(str(name or "").strip().split())
        if not name:
            return False
        profiles = self._qss_profiles()
        profiles[name] = str(qss_text or "")
        self.ui_config["active_qss_profile"] = name
        self.ui_config["custom_qss"] = profiles[name]
        self._refresh_qss_profile_combo(name)
        return True

    def _ask_qss_profile_name(self, title, default_name=""):
        while True:
            name, ok = QInputDialog.getText(self, title, "Nom du profil QSS :", text=str(default_name or ""))
            if not ok:
                return ""
            name = " ".join(str(name or "").strip().split())
            if name:
                return name
            QMessageBox.warning(self, "Profil QSS", "Le nom du profil est obligatoire.")

    def save_current_qss_profile(self):
        name = self._selected_qss_profile_name()
        if not name:
            self.save_qss_profile_as()
            return
        self._store_qss_profile(name, self.txt_custom_qss.toPlainText())
        self.save_now()

    def save_qss_profile_as(self):
        current_name = self._selected_qss_profile_name()
        name = self._ask_qss_profile_name("Enregistrer un profil QSS", current_name)
        if not name:
            return
        profiles = self._qss_profiles()
        if name in profiles:
            answer = QMessageBox.question(self, "Profil QSS", f"Remplacer le profil '{name}' ?")
            if answer != QMessageBox.Yes:
                return
        self._store_qss_profile(name, self.txt_custom_qss.toPlainText())
        self.save_now()

    def load_selected_qss_profile(self):
        name = self._selected_qss_profile_name()
        if not name:
            return
        profiles = self._qss_profiles()
        if name not in profiles:
            self._refresh_qss_profile_combo("")
            return
        self.txt_custom_qss.setPlainText(str(profiles.get(name) or ""))
        self.ui_config["active_qss_profile"] = name
        self.apply_now()

    def rename_selected_qss_profile(self):
        old_name = self._selected_qss_profile_name()
        if not old_name:
            return
        new_name = self._ask_qss_profile_name("Renommer le profil QSS", old_name)
        if not new_name or new_name == old_name:
            return
        profiles = self._qss_profiles()
        if new_name in profiles:
            answer = QMessageBox.question(self, "Profil QSS", f"Remplacer le profil '{new_name}' ?")
            if answer != QMessageBox.Yes:
                return
        profiles[new_name] = profiles.pop(old_name, "")
        self.ui_config["active_qss_profile"] = new_name
        self._refresh_qss_profile_combo(new_name)
        self.save_now()

    def delete_selected_qss_profile(self):
        name = self._selected_qss_profile_name()
        if not name:
            return
        answer = QMessageBox.question(self, "Profil QSS", f"Supprimer le profil '{name}' ?")
        if answer != QMessageBox.Yes:
            return
        self._qss_profiles().pop(name, None)
        self.ui_config["active_qss_profile"] = ""
        self._refresh_qss_profile_combo("")
        self.save_now()

    def refresh_qss_preview(self):
        base_qss = self._read_base_qss()
        generated_qss = build_application_stylesheet(self.ui_config, 1.0, include_custom=False)
        custom_qss = self.txt_custom_qss.toPlainText()
        parts = [
            "/* ui/styles.qss */",
            base_qss.strip(),
            "/* Theme QSS genere par le programme */",
            generated_qss.strip(),
        ]
        if custom_qss.strip():
            parts.extend(["/* QSS personnalise actif */", custom_qss.strip()])
        self.txt_qss_current.setPlainText("\n\n".join(part for part in parts if part))
        self.update_qss_status()

    def refresh_qss_reference(self):
        if not hasattr(self, "txt_qss_reference"):
            return
        self.txt_qss_reference.setPlainText(self._build_qss_reference_text())

    def copy_qss_reference(self):
        if not hasattr(self, "txt_qss_reference"):
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.txt_qss_reference.toPlainText())

    def _build_qss_reference_text(self):
        base_qss = self._read_base_qss()
        generated_qss = build_application_stylesheet(self.ui_config, 1.0, include_custom=False)
        custom_qss = self.txt_custom_qss.toPlainText() if hasattr(self, "txt_custom_qss") else ""
        selectors = self._extract_qss_selectors("\n".join([base_qss, generated_qss, custom_qss]))
        source_targets = self._collect_source_qss_targets()
        registry_targets = self._collect_registry_qss_targets()

        lines = [
            "/* Reference QSS GoldShop",
            "   Ce texte liste les selecteurs et proprietes que l'utilisateur peut copier dans le QSS personnalise.",
            "   Le style visuel doit rester ici; la structure fonctionnelle reste dans l'onglet Structure.",
            "*/",
            "",
            "/* 1) Exemples rapides */",
            'QPushButton[primary="true"] { background: #0f766e; color: white; }',
            'QPushButton[class="nav_button"]:checked { background: #e8f7f4; }',
            "QWidget#sidebar_container { background: #ffffff; }",
            'QLabel[ui_element_type="display_field"] { font-weight: 700; }',
            '/* Exemple element precis: *[permission_key="COLLER_CLE_ICI"] { color: #b42318; } */',
            "",
            "/* 2) Selecteurs deja presents dans ui/styles.qss + theme genere */",
        ]
        lines.extend(f"{selector} {{ ... }}" for selector in selectors)

        lines.extend(["", "/* 3) objectName disponibles (#objectName) trouves dans le code */"])
        if source_targets["object_names"]:
            for name, paths in sorted(source_targets["object_names"].items()):
                lines.append(f"#{name} {{ ... }}    /* {', '.join(sorted(paths)[:3])} */")
        else:
            lines.append("/* Aucun objectName trouve. */")

        lines.extend(["", "/* 4) Proprietes dynamiques utilisables avec [propriete=\"valeur\"] */"])
        for prop, values in sorted(source_targets["properties"].items()):
            for value in sorted(values):
                if value == "<dynamic>":
                    lines.append(f'*[{prop}="..."] {{ ... }}')
                else:
                    lines.append(f'*[{prop}="{value}"] {{ ... }}')

        lines.extend(["", "/* 5) Types Qt utiles pour cibler largement */"])
        for qt_class in registry_targets["classes"]:
            lines.append(f"{qt_class} {{ ... }}")

        lines.extend(["", "/* 6) Types d'elements auto-detectes */"])
        for element_type in registry_targets["element_types"]:
            lines.append(f'*[ui_element_type="{element_type}"] {{ ... }}')

        lines.extend(["", "/* 7) Elements precis auto-detectes via permission_key / ui_element_key */"])
        if registry_targets["selectors"]:
            lines.extend(registry_targets["selectors"])
        else:
            lines.append("/* Aucun element auto-detecte. Ouvrez les pages puis actualisez cette reference. */")

        lines.extend(["", "/* 8) Notes pratiques */"])
        lines.append("/* Les colonnes de table ne sont pas des widgets QSS individuels: utilisez QHeaderView::section ou QTableWidget. */")
        lines.append("/* Si un selecteur ne reagit pas, ouvrez d'abord la page concernee pour que ses widgets existent. */")
        lines.append("/* Les valeurs permission_key sont longues mais tres precises; copiez-les depuis cette reference ou l'onglet Structure. */")
        return "\n".join(lines)

    def _extract_qss_selectors(self, qss_text):
        clean = re.sub(r"/\*.*?\*/", "", qss_text or "", flags=re.S)
        selectors = set()
        for match in re.finditer(r"([^{}]+)\{", clean):
            block = " ".join(match.group(1).split())
            if not block or block.startswith("@"):
                continue
            for selector in block.split(","):
                selector = selector.strip()
                if selector and not selector.startswith("@"):
                    selectors.add(selector)
        return sorted(selectors)

    def _collect_source_qss_targets(self):
        object_names = defaultdict(set)
        properties = defaultdict(set)
        for path in Path("ui").rglob("*.py"):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel_path = str(path).replace("\\", "/")
            for match in re.finditer(r"\.setObjectName\(\s*['\"]([^'\"]+)['\"]\s*\)", text):
                object_names[match.group(1)].add(rel_path)
            for match in re.finditer(r"\.setProperty\(\s*['\"]([^'\"]+)['\"]\s*,\s*([^)]+)\)", text):
                prop = match.group(1)
                value = self._literal_property_value(match.group(2))
                if self._is_qss_relevant_property(prop):
                    properties[prop].add(value)

        for prop, values in self._known_runtime_qss_properties().items():
            properties[prop].update(values)
        return {"object_names": object_names, "properties": properties}

    def _literal_property_value(self, raw_value):
        value = (raw_value or "").strip().rstrip(",")
        quoted = re.match(r"^['\"]([^'\"]+)['\"]", value)
        if quoted:
            return quoted.group(1)
        if value in ("True", "False"):
            return value.lower()
        return "<dynamic>"

    def _is_qss_relevant_property(self, prop):
        if prop.startswith("_"):
            return False
        ignored = {
            "row",
            "curr_id",
            "expected",
            "permission_scope_key",
            "permission_scope_label",
            "auto_permission_original_tooltip",
        }
        return prop not in ignored

    def _known_runtime_qss_properties(self):
        return {
            "primary": {"true"},
            "danger": {"true"},
            "class": {"nav_button", "btn_primary", "btn_danger", "desc"},
            "ui_element_type": {"button", "action", "data_container", "display_field", "table_column"},
            "is_vkb": {"true"},
        }

    def _collect_registry_qss_targets(self):
        classes = set()
        element_types = set()
        selectors = []
        records = load_auto_permission_items()
        for record in records:
            key = record.get("key")
            if not key:
                continue
            element_type = str(record.get("control_type") or record.get("record_type") or "")
            if element_type:
                element_types.add(element_type)
            widget_class = self._record_widget_class(record)
            if widget_class:
                classes.add(widget_class)

            if element_type == "table_column":
                continue

            label = str(record.get("label") or "").replace("*/", "")
            parent = str(record.get("parent_label") or record.get("parent_key") or "").replace("*/", "")
            selector = f'{widget_class or "*"}[permission_key="{key}"]'
            selectors.append(f"{selector} {{ ... }}    /* {label} | {parent} */")
            selectors.append(f'*[ui_element_key="{key}"] {{ ... }}')

            object_name = str(record.get("object_name") or "").strip()
            if object_name:
                selectors.append(f"{widget_class or '*'}#{object_name} {{ ... }}")

        return {
            "classes": sorted(classes),
            "element_types": sorted(element_types),
            "selectors": sorted(dict.fromkeys(selectors)),
        }

    def _record_widget_class(self, record):
        source = str(record.get("source") or "")
        match = re.search(r"\b(Q[A-Za-z0-9_]+)\b", source)
        if match:
            return match.group(1)

        record_type = str(record.get("control_type") or record.get("record_type") or "").lower()
        if "button" in record_type or "action" in record_type:
            return "QPushButton"
        if "display" in record_type or "label" in record_type:
            return "QLabel"
        if "container" in record_type:
            return "QGroupBox"
        if "table" in record_type or "column" in record_type:
            return "QTableWidget"
        return "QWidget"

    def copy_current_qss_to_custom(self):
        self.txt_custom_qss.setPlainText(self.txt_qss_current.toPlainText())
        self.ui_config["active_qss_profile"] = ""
        self._refresh_qss_profile_combo("")
        self.update_qss_status()

    def clear_custom_qss(self):
        if not self.txt_custom_qss.toPlainText().strip():
            return
        if QMessageBox.question(self, "QSS", "Vider le QSS personnalise ?") != QMessageBox.Yes:
            return
        self.txt_custom_qss.clear()
        self.ui_config["active_qss_profile"] = ""
        self._refresh_qss_profile_combo("")
        self.apply_now()

    def find_qss(self, editor):
        query = self.inp_qss_search.text().strip()
        if not query:
            return
        if not editor.find(query):
            cursor = editor.textCursor()
            cursor.movePosition(cursor.Start)
            editor.setTextCursor(cursor)
            editor.find(query)

    def update_qss_status(self):
        if not hasattr(self, "lbl_qss_status"):
            return
        text = self.txt_custom_qss.toPlainText() if hasattr(self, "txt_custom_qss") else ""
        opened = text.count("{")
        closed = text.count("}")
        rules = min(opened, closed)
        profile_name = self._selected_qss_profile_name()
        if profile_name:
            saved_qss = self._qss_profiles().get(profile_name, "")
            suffix = f" - Profil: {profile_name}{' *' if saved_qss != text else ''}"
        else:
            suffix = " - Sans profil"
        if opened != closed:
            self.lbl_qss_status.setText(f"Attention: accolades {opened}/{closed}{suffix}")
            self.lbl_qss_status.setStyleSheet("color: #b42318; font-weight: 700;")
        else:
            self.lbl_qss_status.setText(f"OK - {rules} regle(s){suffix}")
            self.lbl_qss_status.setStyleSheet("color: #1f8f61; font-weight: 700;")

    def refresh_structure(self):
        if not hasattr(self, "tree_structure"):
            return
        previous_key = self._selected_structure_key
        auto_records = {item["key"]: item for item in load_auto_permission_items() if item.get("key")}
        self._records_by_key = {}
        overrides = self.ui_config.setdefault("element_overrides", {})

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
            child = item.child(child_index)
            if self._filter_structure_item(child, query, type_filter, modified_only):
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
        state = self._structure_state_text(record.get("key") or "")
        return 1 if state == "Standard" else 0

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
        if not self._selected_structure_key:
            return
        self._set_structure_override(self._selected_structure_key, self._current_structure_override())
        self.apply_now()
        self.filter_structure()

    def reset_structure_override(self):
        if not self._selected_structure_key:
            return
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
        if not self._selected_structure_key:
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self._selected_structure_key)

    def copy_structure_key_from_item(self, item, column=0):
        key = str(item.data(0, Qt.UserRole) or "") if item is not None else ""
        if not key:
            return
        QApplication.clipboard().setText(key)

    def _set_structure_editor_enabled(self, enabled):
        widgets = [
            self.chk_structure_visible,
            self.chk_structure_enabled,
            self.inp_structure_text,
            self.inp_structure_tooltip,
            self.btn_copy_structure_key,
            self.btn_reset_structure,
            self.btn_reset_structure_branch,
            self.btn_apply_structure_branch,
            self.btn_save_structure,
        ]
        for widget in widgets:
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
        import unicodedata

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

    def _read_base_qss(self):
        path = Path("ui") / "styles.qss"
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def _make_code_editor(self, read_only=False):
        editor = QTextEdit()
        editor.setAcceptRichText(False)
        editor.setReadOnly(read_only)
        editor.setLineWrapMode(QTextEdit.NoWrap)
        editor.setFont(QFont("Consolas", 10))
        editor.setTabStopDistance(editor.fontMetrics().horizontalAdvance(" ") * 4)
        editor.setStyleSheet(
            "QTextEdit { background: #fbfdff; color: #111827; border: 1px solid #cfd8df; }"
        )
        editor._qss_highlighter = QssSyntaxHighlighter(editor.document())
        return editor

    def _make_button(self, text, icon_name=None, primary=False):
        button = QPushButton(text)
        if icon_name:
            button.setIcon(qta.icon(icon_name, color="#ffffff" if primary else "#34495e"))
        if primary:
            button.setProperty("primary", True)
        return button
