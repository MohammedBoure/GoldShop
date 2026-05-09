"""Interface customization panel: QSS styling plus functional structure controls."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import Qt, QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QCheckBox,
    QAbstractItemView,
    QComboBox,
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
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from permissions_catalog import load_auto_permission_items
from ui.ui_customization import build_application_stylesheet, ensure_ui_customization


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


class InterfaceCustomizationTab(QWidget):
    def __init__(self, config, save_callback):
        super().__init__()
        self.config = config
        self.save_callback = save_callback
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
        title = QLabel("Interface")
        title.setObjectName("pageTitle")
        subtitle = QLabel("QSS pour le style, structure pour les controles fonctionnels.")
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
        self.tabs.addTab(self._build_qss_tab(), qta.icon("fa5s.code"), "QSS")
        self.tabs.addTab(self._build_qss_reference_tab(), qta.icon("fa5s.book"), "Reference QSS")
        self.tabs.addTab(self._build_structure_tab(), qta.icon("fa5s.sitemap"), "Structure")
        main_layout.addWidget(self.tabs, 1)

        self.load_qss_to_widgets()
        self.refresh_structure()
        self.refresh_qss_reference()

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

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("panel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(8)

        left_title = QLabel("1. Interfaces")
        left_title.setObjectName("sectionTitle")
        left_layout.addWidget(left_title)

        refresh_row = QHBoxLayout()
        self.btn_refresh_structure = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh_structure.clicked.connect(self.refresh_structure)
        refresh_row.addWidget(self.btn_refresh_structure)
        refresh_row.addStretch()
        left_layout.addLayout(refresh_row)

        self.tree_structure_scope = QTreeWidget()
        self.tree_structure_scope.setColumnCount(2)
        self.tree_structure_scope.setHeaderLabels(["Interface / section", "Nb"])
        self.tree_structure_scope.setAlternatingRowColors(True)
        self.tree_structure_scope.itemSelectionChanged.connect(self.on_structure_scope_selected)
        left_layout.addWidget(self.tree_structure_scope, 1)
        splitter.addWidget(left)

        center = QFrame()
        center.setObjectName("panel")
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(12, 12, 12, 12)
        center_layout.setSpacing(8)

        center_title = QLabel("2. Elements")
        center_title.setObjectName("sectionTitle")
        center_layout.addWidget(center_title)

        filter_row = QHBoxLayout()
        self.inp_structure_search = QLineEdit()
        self.inp_structure_search.setPlaceholderText("Rechercher nom, cle, source...")
        self.inp_structure_search.setClearButtonEnabled(True)
        self.inp_structure_search.textChanged.connect(self.filter_structure)
        self.cmb_structure_type = QComboBox()
        self.cmb_structure_type.addItems(["Tous", "button", "action", "data_container", "display_field", "table_column"])
        self.cmb_structure_type.currentTextChanged.connect(self.filter_structure)
        self.chk_structure_modified_only = QCheckBox("Modifies seulement")
        self.chk_structure_modified_only.toggled.connect(self.filter_structure)
        filter_row.addWidget(self.inp_structure_search, 1)
        filter_row.addWidget(self.cmb_structure_type)
        filter_row.addWidget(self.chk_structure_modified_only)
        center_layout.addLayout(filter_row)

        self.lbl_structure_count = QLabel("0 element")
        self.lbl_structure_count.setObjectName("mutedLabel")
        center_layout.addWidget(self.lbl_structure_count)

        self.table_structure = QTableWidget()
        self.table_structure.setColumnCount(4)
        self.table_structure.setHorizontalHeaderLabels(["Element", "Type", "Etat", "Cle technique"])
        self.table_structure.setAlternatingRowColors(True)
        self.table_structure.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_structure.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_structure.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_structure.verticalHeader().setVisible(False)
        self.table_structure.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table_structure.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table_structure.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table_structure.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table_structure.itemSelectionChanged.connect(self.on_structure_table_selected)
        center_layout.addWidget(self.table_structure, 1)
        splitter.addWidget(center)

        right = QFrame()
        right.setObjectName("panel")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(10)

        right_title = QLabel("3. Reglages")
        right_title.setObjectName("sectionTitle")
        right_layout.addWidget(right_title)

        info_box = QGroupBox("Element selectionne")
        info_form = QFormLayout(info_box)
        self.lbl_structure_label = QLabel("-")
        self.lbl_structure_type = QLabel("-")
        self.txt_structure_key = QTextEdit()
        self.txt_structure_key.setReadOnly(True)
        self.txt_structure_key.setFixedHeight(58)
        self.txt_structure_source = QTextEdit()
        self.txt_structure_source.setReadOnly(True)
        self.txt_structure_source.setFixedHeight(72)
        info_form.addRow("Libelle", self.lbl_structure_label)
        info_form.addRow("Type", self.lbl_structure_type)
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
        self.btn_save_structure = self._make_button("Enregistrer structure", "fa5s.save", primary=True)
        self.btn_save_structure.clicked.connect(self.save_structure_override)
        action_row.addStretch()
        action_row.addWidget(self.btn_copy_structure_key)
        action_row.addWidget(self.btn_reset_structure)
        action_row.addWidget(self.btn_save_structure)
        right_layout.addLayout(action_row)
        right_layout.addStretch()
        splitter.addWidget(right)
        splitter.setSizes([280, 620, 380])

        self._set_structure_editor_enabled(False)
        return page

    def update_config_dict(self):
        ensure_ui_customization(self.config)
        self.ui_config = self.config["ui_customization"]
        self.ui_config["custom_qss"] = self.txt_custom_qss.toPlainText()
        self.ui_config["active_qss_profile"] = self._selected_qss_profile_name()

    def apply_now(self):
        self.update_config_dict()
        main_window = self.window()
        if hasattr(main_window, "apply_ui_customization_config"):
            main_window.apply_ui_customization_config(self.ui_config)
        self.refresh_qss_preview()

    def save_now(self):
        self.update_config_dict()
        self.save_callback()
        self.refresh_qss_preview()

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
        if not hasattr(self, "tree_structure_scope"):
            return
        previous_scope = self._structure_scope
        previous_key = self._selected_structure_key
        self._records_by_key = {item["key"]: item for item in load_auto_permission_items() if item.get("key")}
        overrides = self.ui_config.setdefault("element_overrides", {})
        self.lbl_structure_summary.setText(
            f"{len(self._records_by_key)} elements detectes - {len(overrides)} element(s) modifies"
        )

        self.tree_structure_scope.blockSignals(True)
        self.tree_structure_scope.clear()

        groups = {}
        for record in self._records_by_key.values():
            parent = record.get("parent_label") or record.get("parent_key") or "Interface"
            context = record.get("context_label") or record.get("control_type") or "Elements"
            groups.setdefault(parent, {}).setdefault(context, []).append(record)

        available_scopes = set()
        for parent in sorted(groups):
            total = sum(len(records) for records in groups[parent].values())
            parent_scope = (parent, None)
            available_scopes.add(parent_scope)
            parent_item = QTreeWidgetItem(self.tree_structure_scope)
            parent_item.setText(0, parent)
            parent_item.setText(1, str(total))
            parent_item.setData(0, Qt.UserRole, parent_scope)
            for context in sorted(groups[parent]):
                context_scope = (parent, context)
                available_scopes.add(context_scope)
                context_item = QTreeWidgetItem(parent_item)
                context_item.setText(0, context)
                context_item.setText(1, str(len(groups[parent][context])))
                context_item.setData(0, Qt.UserRole, context_scope)

        self.tree_structure_scope.expandToDepth(0)
        self.tree_structure_scope.resizeColumnToContents(0)
        self.tree_structure_scope.blockSignals(False)

        if previous_scope in available_scopes:
            self._select_structure_scope(previous_scope)
        elif self.tree_structure_scope.topLevelItemCount():
            self.tree_structure_scope.setCurrentItem(self.tree_structure_scope.topLevelItem(0))
        else:
            self._structure_scope = (None, None)

        self.filter_structure()
        if previous_key in self._records_by_key:
            self._select_structure_key(previous_key)

    def filter_structure(self):
        query = self.inp_structure_search.text().strip().lower() if hasattr(self, "inp_structure_search") else ""
        type_filter = self.cmb_structure_type.currentText() if hasattr(self, "cmb_structure_type") else "Tous"
        modified_only = self.chk_structure_modified_only.isChecked() if hasattr(self, "chk_structure_modified_only") else False
        records = [
            record
            for record in self._records_by_key.values()
            if self._record_in_structure_scope(record)
            and self._record_matches_structure_filters(record, query, type_filter, modified_only)
        ]
        records.sort(key=lambda item: (self._record_state_rank(item), self._record_label(item).lower(), item.get("key") or ""))

        selected_key = self._selected_structure_key
        self.table_structure.blockSignals(True)
        self.table_structure.setRowCount(len(records))
        for row, record in enumerate(records):
            key = record["key"]
            values = [
                self._record_label(record),
                self._record_type(record),
                self._structure_state_text(key),
                key,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                item.setData(Qt.UserRole, key)
                if column == 2 and value != "Standard":
                    item.setForeground(QColor("#b45309"))
                self.table_structure.setItem(row, column, item)
        self.table_structure.blockSignals(False)

        total_scope = sum(1 for record in self._records_by_key.values() if self._record_in_structure_scope(record))
        self.lbl_structure_count.setText(f"{len(records)} / {total_scope} element(s) affiches")
        if selected_key:
            self._select_structure_key(selected_key)

    def on_structure_scope_selected(self):
        items = self.tree_structure_scope.selectedItems()
        scope = items[0].data(0, Qt.UserRole) if items else (None, None)
        if not scope:
            scope = (None, None)
        self._structure_scope = tuple(scope)
        self.filter_structure()

    def on_structure_table_selected(self):
        items = self.table_structure.selectedItems()
        key = items[0].data(Qt.UserRole) if items else None
        if not key:
            self._selected_structure_key = None
            self._set_structure_editor_enabled(False)
            return
        self._select_structure_key(key)

    def _select_structure_key(self, key):
        if key not in self._records_by_key:
            return
        self._selected_structure_key = key
        record = self._records_by_key.get(key, {})
        self.lbl_structure_label.setText(record.get("label") or key)
        self.lbl_structure_type.setText(record.get("control_type") or record.get("record_type") or "")
        self.txt_structure_key.setPlainText(key)
        self.txt_structure_source.setPlainText(record.get("source") or "")
        self._load_structure_override(key)
        self._set_structure_editor_enabled(True)
        self._select_structure_table_key(key)

    def _load_structure_override(self, key):
        override = self.ui_config.setdefault("element_overrides", {}).get(key, {})
        self.chk_structure_visible.setChecked(bool(override.get("visible", True)))
        self.chk_structure_enabled.setChecked(bool(override.get("enabled", True)))
        self.inp_structure_text.setText(str(override.get("text") or ""))
        self.inp_structure_tooltip.setText(str(override.get("tooltip") or ""))

    def _record_in_structure_scope(self, record):
        parent, context = self._structure_scope
        if parent and self._record_parent(record) != parent:
            return False
        if context and self._record_context(record) != context:
            return False
        return True

    def _record_matches_structure_filters(self, record, query, type_filter, modified_only):
        key = record.get("key") or ""
        if modified_only and key not in self.ui_config.setdefault("element_overrides", {}):
            return False
        record_type = self._record_type(record)
        if type_filter != "Tous" and record_type != type_filter:
            return False
        if not query:
            return True
        blob = " ".join(
            str(record.get(field) or "")
            for field in ("key", "label", "control_type", "record_type", "source", "parent_label", "context_label")
        ).lower()
        return query in blob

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

    def _select_structure_scope(self, scope):
        for top_index in range(self.tree_structure_scope.topLevelItemCount()):
            top = self.tree_structure_scope.topLevelItem(top_index)
            if top.data(0, Qt.UserRole) == scope:
                self.tree_structure_scope.setCurrentItem(top)
                return True
            for child_index in range(top.childCount()):
                child = top.child(child_index)
                if child.data(0, Qt.UserRole) == scope:
                    self.tree_structure_scope.setCurrentItem(child)
                    return True
        return False

    def _select_structure_table_key(self, key):
        for row in range(self.table_structure.rowCount()):
            item = self.table_structure.item(row, 0)
            if item and item.data(Qt.UserRole) == key:
                if self.table_structure.currentRow() != row:
                    self.table_structure.blockSignals(True)
                    self.table_structure.selectRow(row)
                    self.table_structure.blockSignals(False)
                return True
        return False

    def save_structure_override(self):
        if not self._selected_structure_key:
            return
        override = {
            "visible": self.chk_structure_visible.isChecked(),
            "enabled": self.chk_structure_enabled.isChecked(),
            "text": self.inp_structure_text.text().strip(),
            "tooltip": self.inp_structure_tooltip.text().strip(),
        }
        cleaned = {key: value for key, value in override.items() if value not in ("", 0)}
        cleaned["visible"] = override["visible"]
        cleaned["enabled"] = override["enabled"]
        self.ui_config.setdefault("element_overrides", {})[self._selected_structure_key] = cleaned
        self.apply_now()
        self.filter_structure()

    def reset_structure_override(self):
        if not self._selected_structure_key:
            return
        self.ui_config.setdefault("element_overrides", {}).pop(self._selected_structure_key, None)
        self._load_structure_override(self._selected_structure_key)
        self.apply_now()
        self.filter_structure()

    def copy_structure_key(self):
        if not self._selected_structure_key:
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self._selected_structure_key)

    def _set_structure_editor_enabled(self, enabled):
        widgets = [
            self.chk_structure_visible,
            self.chk_structure_enabled,
            self.inp_structure_text,
            self.inp_structure_tooltip,
            self.btn_copy_structure_key,
            self.btn_reset_structure,
            self.btn_save_structure,
        ]
        for widget in widgets:
            widget.setEnabled(enabled)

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
