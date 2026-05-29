"""QSS editor, profiles and selector reference for interface customization."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from PySide6.QtCore import Qt, QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QInputDialog,
    QMessageBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from permissions_catalog import load_auto_permission_items
from ui.ui_customization import build_application_stylesheet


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


class InterfaceCustomizationQssMixin:
    """Build and operate the stylesheet-oriented part of the settings page."""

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
        return str(self.cmb_qss_profile.currentData() or "").strip()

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
        if hasattr(self, "txt_qss_reference"):
            self.txt_qss_reference.setPlainText(self._build_qss_reference_text())

    def copy_qss_reference(self):
        if hasattr(self, "txt_qss_reference"):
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
            "   Toutes les regles ci-dessous sont valides et peuvent servir de base professionnelle.",
            "*/",
            "",
            "/* 1) Base professionnelle rapide */",
            self._format_reference_rule('QPushButton[primary="true"]', "Bouton principal"),
            self._format_reference_rule('QPushButton[class="nav_button"]:checked', "Navigation active"),
            self._format_reference_rule("QWidget#sidebar_container", "Surface laterale"),
            self._format_reference_rule('QLabel[ui_element_type="display_field"]', "Valeur ou indicateur"),
            self._format_reference_rule('*[permission_key="COLLER_CLE_ICI"]', "Element precis a cibler"),
            "",
            "/* 2) Selecteurs deja presents dans ui/styles.qss + theme genere */",
        ]
        lines.extend(self._format_reference_rule(selector) for selector in selectors)
        lines.extend(["", "/* 3) objectName disponibles (#objectName) trouves dans le code */"])
        if source_targets["object_names"]:
            for name, paths in sorted(source_targets["object_names"].items()):
                lines.append(self._format_reference_rule(f"#{name}", ", ".join(sorted(paths)[:3])))
        else:
            lines.append("/* Aucun objectName trouve. */")
        lines.extend(["", "/* 4) Proprietes dynamiques utilisables avec [propriete=\"valeur\"] */"])
        for prop, values in sorted(source_targets["properties"].items()):
            for value in sorted(values):
                if value == "<dynamic>":
                    lines.append(self._format_reference_rule(f'*[{prop}="VALEUR"]', "Remplacer VALEUR"))
                else:
                    lines.append(self._format_reference_rule(f'*[{prop}="{value}"]'))
        lines.extend(["", "/* 5) Types Qt utiles pour cibler largement */"])
        for qt_class in registry_targets["classes"]:
            lines.append(self._format_reference_rule(qt_class))
        lines.extend(["", "/* 6) Types d'elements auto-detectes */"])
        for element_type in registry_targets["element_types"]:
            lines.append(self._format_reference_rule(f'*[ui_element_type="{element_type}"]'))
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

    def _format_reference_rule(self, selector, comment=""):
        selector = " ".join(str(selector or "").strip().split())
        if not selector:
            return ""
        declarations = self._reference_declarations_for_selector(selector)
        comment = str(comment or "").replace("*/", "").strip()
        lines = [f"{selector} {{"]
        if comment:
            lines.append(f"    /* {comment} */")
        lines.extend(f"    {line}" for line in declarations)
        lines.append("}")
        return "\n".join(lines)

    def _reference_declarations_for_selector(self, selector):
        key = selector.casefold()
        if "::down-arrow" in key:
            return [
                "image: none;",
                "width: 0px;",
                "height: 0px;",
                "border-left: 5px solid transparent;",
                "border-right: 5px solid transparent;",
                "border-top: 6px solid #64748b;",
            ]
        if "::drop-down" in key or "::up-button" in key or "::down-button" in key:
            return [
                "background-color: #eef3f7;",
                "border: none;",
                "border-left: 1px solid #d9e1e8;",
                "width: 26px;",
            ]
        if "qscrollbar::handle" in key:
            return [
                "background-color: #94a3b8;",
                "border-radius: 5px;",
                "min-height: 26px;",
                "min-width: 26px;",
            ]
        if "qscrollbar::add-line" in key or "qscrollbar::sub-line" in key:
            return ["height: 0px;", "width: 0px;"]
        if "qscrollbar" in key:
            return [
                "background-color: #eef3f7;",
                "border: none;",
                "border-radius: 5px;",
                "width: 10px;",
                "height: 10px;",
            ]
        if "::indicator:checked" in key:
            return [
                "background-color: #0f766e;",
                "border: 1px solid #0f766e;",
            ]
        if "::indicator" in key:
            return [
                "background-color: #ffffff;",
                "border: 1px solid #cbd5df;",
                "border-radius: 4px;",
                "height: 16px;",
                "width: 16px;",
            ]
        if "qslider::groove" in key:
            return [
                "background-color: #d9e1e8;",
                "border-radius: 3px;",
                "height: 6px;",
            ]
        if "qslider::handle" in key:
            return [
                "background-color: #0f766e;",
                "border: 2px solid #ffffff;",
                "border-radius: 8px;",
                "margin: -5px 0px;",
                "width: 16px;",
            ]
        if "qprogressbar::chunk" in key:
            return ["background-color: #0f766e;", "border-radius: 5px;"]
        if "qmenu::separator" in key:
            return ["background-color: #d9e1e8;", "height: 1px;", "margin: 5px 8px;"]
        if "::item:selected" in key or ":checked" in key or ":selected" in key:
            return [
                "background-color: #dff2f1;",
                "color: #0f3f3b;",
                "border-color: #0f766e;",
            ]
        if ":hover" in key:
            return [
                "background-color: #f8fafc;",
                "border-color: #0f766e;",
                "color: #1f2933;",
            ]
        if ":focus" in key:
            return [
                "background-color: #ffffff;",
                "border: 2px solid #0f766e;",
                "color: #1f2933;",
            ]
        if ":disabled" in key:
            return [
                "background-color: #eef3f7;",
                "border-color: #d9e1e8;",
                "color: #94a3b8;",
            ]
        if "danger" in key or "reverse" in key or "delete" in key or "supprimer" in key:
            return [
                "background-color: #fff5f3;",
                "border: 1px solid #e66f61;",
                "border-radius: 6px;",
                "color: #b42318;",
                "font-weight: 800;",
                "padding: 6px 14px;",
            ]
        if "primary" in key or "publish" in key or "payment_post" in key or "operation_create" in key:
            return [
                "background-color: #0f766e;",
                "border: 1px solid #0b5f59;",
                "border-radius: 6px;",
                "color: #ffffff;",
                "font-weight: 800;",
                "padding: 6px 14px;",
            ]
        if "nav_button" in key or "navigation" in key:
            return [
                "background-color: transparent;",
                "border: none;",
                "border-left: 4px solid transparent;",
                "border-radius: 0px;",
                "color: #526170;",
                "font-weight: 750;",
                "padding: 9px 14px;",
                "text-align: left;",
            ]
        if "qpushbutton" in key or "ui_action_zone" in key or "permission_key" in key:
            return [
                "background-color: #ffffff;",
                "border: 1px solid #cbd5df;",
                "border-radius: 6px;",
                "color: #1f2933;",
                "font-weight: 700;",
                "padding: 6px 14px;",
            ]
        if "qlineedit" in key or "qcombobox" in key or "qspinbox" in key or "qdateedit" in key or "qtimeedit" in key or "qtextedit" in key:
            return [
                "background-color: #ffffff;",
                "border: 1px solid #cbd5df;",
                "border-radius: 6px;",
                "color: #1f2933;",
                "min-height: 30px;",
                "padding: 6px 8px;",
                "selection-background-color: #dff2f1;",
                "selection-color: #0f3f3b;",
            ]
        if "qtable" in key or "qtreewidget" in key or "qlistwidget" in key or "qabstractitemview" in key:
            return [
                "background-color: #ffffff;",
                "alternate-background-color: #f8fafc;",
                "border: 1px solid #d9e1e8;",
                "border-radius: 7px;",
                "color: #1f2933;",
                "gridline-color: #eef2f6;",
                "selection-background-color: #dff2f1;",
                "selection-color: #0f3f3b;",
            ]
        if "qheaderview" in key or "qtablecornerbutton" in key:
            return [
                "background-color: #eef3f7;",
                "border: none;",
                "border-bottom: 2px solid #0f766e;",
                "color: #334155;",
                "font-weight: 800;",
                "padding: 8px 6px;",
            ]
        if "qlabel" in key or "display_field" in key or "countpill" in key or "pagetitle" in key or "sectiontitle" in key:
            return [
                "background-color: transparent;",
                "color: #1f2933;",
                "font-weight: 800;",
                "padding: 2px 4px;",
            ]
        if "qgroupbox" in key or "qframe" in key or "data_container" in key or "sidebar_container" in key or "panel" in key or "card" in key:
            return [
                "background-color: #ffffff;",
                "border: 1px solid #d9e1e8;",
                "border-radius: 8px;",
                "color: #1f2933;",
                "padding: 8px;",
            ]
        if "qmenu" in key:
            return [
                "background-color: #ffffff;",
                "border: 1px solid #cbd5df;",
                "border-radius: 7px;",
                "color: #1f2933;",
                "padding: 5px;",
            ]
        if "qtooltip" in key:
            return [
                "background-color: #1f2933;",
                "border: 1px solid #334155;",
                "border-radius: 5px;",
                "color: #ffffff;",
                "padding: 6px 8px;",
            ]
        return [
            "background-color: #f5f7f9;",
            "color: #1f2933;",
            "border-color: #d9e1e8;",
        ]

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
        return prop not in {
            "row",
            "curr_id",
            "expected",
            "permission_scope_key",
            "permission_scope_label",
            "auto_permission_original_tooltip",
        }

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
        for record in load_auto_permission_items():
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
            selectors.append(self._format_reference_rule(selector, f"{label} | {parent}"))
            selectors.append(self._format_reference_rule(f'*[ui_element_key="{key}"]', f"{label} | {parent}"))
            object_name = str(record.get("object_name") or "").strip()
            if object_name:
                selectors.append(self._format_reference_rule(f"{widget_class or '*'}#{object_name}", f"{label} | {parent}"))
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
