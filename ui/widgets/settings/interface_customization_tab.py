"""Interface customization panel coordinating style and structure editors."""

from __future__ import annotations

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ui.ui_customization import (
    active_theme,
    build_application_stylesheet,
    ensure_ui_customization,
    layout_structure,
)
from .interface_customization_layout import InterfaceCustomizationLayoutMixin
from .interface_customization_qss import (
    QSS_PROFILE_NONE_LABEL,
    InterfaceCustomizationQssMixin,
    QssSyntaxHighlighter,
)
from .interface_customization_structure import InterfaceCustomizationStructureMixin


__all__ = [
    "InterfaceCustomizationTab",
    "QSS_PROFILE_NONE_LABEL",
    "QssSyntaxHighlighter",
    "StructureDesignerDialog",
]


class StructureDesignerDialog(QDialog):
    """Large workspace hosting the structure-only customization editor."""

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


class InterfaceCustomizationTab(
    InterfaceCustomizationQssMixin,
    InterfaceCustomizationStructureMixin,
    InterfaceCustomizationLayoutMixin,
    QWidget,
):
    """Coordinate interface style and functional structure customization."""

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

    def _make_button(self, text, icon_name=None, primary=False):
        button = QPushButton(text)
        if icon_name:
            button.setIcon(qta.icon(icon_name, color="#ffffff" if primary else "#34495e"))
        if primary:
            button.setProperty("primary", True)
        return button
