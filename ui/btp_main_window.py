from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import APP_NAME, load_settings, save_settings
from ui.clients_view import ClientsView
from ui.dashboard_view import DashboardView
from ui.payments_view import PaymentsView
from ui.products_view import ProductsView
from ui.sales_view import SalesView
from ui.settings_view import SettingsView
from ui.theme import stylesheet


@dataclass(frozen=True)
class PageSpec:
    title: str
    icon: str
    page: QWidget


class MainWindow(QMainWindow):
    expanded_width = 248
    collapsed_width = 76

    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.sidebar_collapsed = bool(self.settings.get("sidebarCollapsed", False))
        self.nav_buttons: list[QPushButton] = []
        self.nav_specs: list[tuple[str, str]] = []
        self.stack = QStackedWidget()
        self.stack.setObjectName("ContentStack")

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1120, 720)
        self.setLayoutDirection(Qt.RightToLeft)

        self.pages = [
            PageSpec("لوحة التحكم", "▦", DashboardView()),
            PageSpec("المنتجات", "▣", ProductsView()),
            PageSpec("الزبائن", "◉", ClientsView()),
            PageSpec("المبيعات", "▤", SalesView()),
            PageSpec("المدفوعات", "◈", PaymentsView()),
            PageSpec("الإعدادات", "⚙", SettingsView(self.apply_theme)),
        ]

        root = QWidget()
        root.setObjectName("AppRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.sidebar.setFixedWidth(self.collapsed_width if self.sidebar_collapsed else self.expanded_width)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(12, 16, 12, 16)
        sidebar_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.brand = QLabel("مدير الأعمال")
        self.brand.setObjectName("SidebarTitle")
        self.collapse_btn = QPushButton("☰")
        self.collapse_btn.setObjectName("IconButton")
        self.collapse_btn.setFixedSize(42, 38)
        self.collapse_btn.setToolTip("طي/فتح القائمة")
        self.collapse_btn.clicked.connect(self.toggle_sidebar)
        header.addWidget(self.collapse_btn)
        header.addWidget(self.brand, 1)
        sidebar_layout.addLayout(header)

        self.section_label = QLabel("القائمة الرئيسية")
        self.section_label.setObjectName("SidebarSection")
        sidebar_layout.addWidget(self.section_label)

        for index, spec in enumerate(self.pages):
            button = QPushButton()
            button.setObjectName("NavButton")
            button.setProperty("active", index == 0)
            button.clicked.connect(lambda _=False, i=index: self.show_page(i))
            self.nav_buttons.append(button)
            self.nav_specs.append((spec.icon, spec.title))
            sidebar_layout.addWidget(button)
            self.stack.addWidget(spec.page)

        sidebar_layout.addStretch(1)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("NavButton")
        self.theme_btn.setToolTip("تبديل الثيم")
        self.theme_btn.clicked.connect(self.toggle_theme)
        sidebar_layout.addWidget(self.theme_btn)

        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.apply_theme(self.settings.get("theme", "light"))
        self._sync_sidebar_labels(animated=False)
        self.show_page(0)

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setProperty("active", i == index)
            self._refresh_style(button)

    def toggle_sidebar(self) -> None:
        self.sidebar_collapsed = not self.sidebar_collapsed
        self.settings["sidebarCollapsed"] = self.sidebar_collapsed
        save_settings(self.settings)
        self._sync_sidebar_labels(animated=True)

    def _sync_sidebar_labels(self, animated: bool) -> None:
        target_width = self.collapsed_width if self.sidebar_collapsed else self.expanded_width
        if animated:
            self.animation = QPropertyAnimation(self.sidebar, b"minimumWidth", self)
            self.animation.setStartValue(self.sidebar.width())
            self.animation.setEndValue(target_width)
            self.animation.setDuration(160)
            self.animation.setEasingCurve(QEasingCurve.OutCubic)
            self.animation.valueChanged.connect(lambda value: self.sidebar.setMaximumWidth(int(value)))
            self.animation.finished.connect(lambda: self.sidebar.setFixedWidth(target_width))
            self.animation.start()
        else:
            self.sidebar.setFixedWidth(target_width)

        self.brand.setVisible(not self.sidebar_collapsed)
        self.section_label.setVisible(not self.sidebar_collapsed)
        self.collapse_btn.setText("‹" if not self.sidebar_collapsed else "›")
        for button, (icon, title) in zip(self.nav_buttons, self.nav_specs):
            button.setText(icon if self.sidebar_collapsed else f"{icon}  {title}")
            button.setToolTip(title)
        theme_icon = "☾" if self.settings.get("theme") == "light" else "☀"
        self.theme_btn.setText(theme_icon if self.sidebar_collapsed else f"{theme_icon}  تبديل الثيم")
        self.theme_btn.setToolTip("تبديل الثيم")

    def apply_theme(self, theme: str) -> None:
        self.settings["theme"] = theme
        save_settings(self.settings)
        self.setStyleSheet(stylesheet(theme))
        if hasattr(self, "theme_btn"):
            self._sync_sidebar_labels(animated=False)

    def toggle_theme(self) -> None:
        self.apply_theme("dark" if self.settings.get("theme") == "light" else "light")

    def _refresh_style(self, widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
