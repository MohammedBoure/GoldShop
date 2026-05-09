"""QSS-only interface customization panel."""

from __future__ import annotations

from pathlib import Path

import qtawesome as qta
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from ui.ui_customization import build_application_stylesheet, ensure_ui_customization


class InterfaceCustomizationTab(QWidget):
    def __init__(self, config, save_callback):
        super().__init__()
        self.config = config
        self.save_callback = save_callback
        self.ui_config = ensure_ui_customization(self.config)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Interface QSS")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Le style visuel du programme est gere par QSS uniquement.")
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

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter, 1)

        current_panel = QFrame()
        current_panel.setObjectName("panel")
        current_layout = QVBoxLayout(current_panel)
        current_layout.setContentsMargins(12, 12, 12, 12)
        current_layout.setSpacing(8)
        current_layout.addWidget(QLabel("QSS actif du programme"))

        self.txt_qss_current = QTextEdit()
        self.txt_qss_current.setLineWrapMode(QTextEdit.NoWrap)
        current_layout.addWidget(self.txt_qss_current, 1)

        current_actions = QHBoxLayout()
        self.btn_refresh = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh.clicked.connect(self.refresh_qss_preview)
        self.btn_use_current = self._make_button("Utiliser comme QSS perso.", "fa5s.copy")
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

        self.txt_custom_qss = QTextEdit()
        self.txt_custom_qss.setLineWrapMode(QTextEdit.NoWrap)
        self.txt_custom_qss.setPlaceholderText(
            "QPushButton[primary=\"true\"] {\n"
            "    background: #0f766e;\n"
            "    color: white;\n"
            "}"
        )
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

        self.load_qss_to_widgets()

    def update_config_dict(self):
        ensure_ui_customization(self.config)
        self.ui_config = self.config["ui_customization"]
        self.ui_config["custom_qss"] = self.txt_custom_qss.toPlainText()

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
        self.txt_custom_qss.setPlainText(str(self.ui_config.get("custom_qss") or ""))
        self.refresh_qss_preview()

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

    def copy_current_qss_to_custom(self):
        self.txt_custom_qss.setPlainText(self.txt_qss_current.toPlainText())

    def clear_custom_qss(self):
        if not self.txt_custom_qss.toPlainText().strip():
            return
        if QMessageBox.question(self, "QSS", "Vider le QSS personnalise ?") != QMessageBox.Yes:
            return
        self.txt_custom_qss.clear()
        self.apply_now()

    def _read_base_qss(self):
        path = Path("ui") / "styles.qss"
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def _make_button(self, text, icon_name=None, primary=False):
        button = QPushButton(text)
        if icon_name:
            button.setIcon(qta.icon(icon_name, color="#ffffff" if primary else "#34495e"))
        if primary:
            button.setProperty("primary", True)
        return button
