from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from config import APP_NAME, load_settings, save_settings
from ui.clients_view import ClientsView
from ui.dashboard_view import DashboardView
from ui.payments_view import PaymentsView
from ui.products_view import ProductsView
from ui.sales_view import SalesView
from ui.settings_view import SettingsView
from ui.theme import stylesheet


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.setWindowTitle(APP_NAME)
        self.setLayoutDirection(Qt.RightToLeft)
        self.stack = QStackedWidget()
        self.nav_buttons: list[QPushButton] = []
        self.pages = [
            ("???? ??????", DashboardView()),
            ("????????", ProductsView()),
            ("???????", ClientsView()),
            ("????????", SalesView()),
            ("?????????", PaymentsView()),
            ("?????????", SettingsView(self.apply_theme)),
        ]
        root = QWidget()
        main = QHBoxLayout(root)
        main.setContentsMargins(0, 0, 0, 0)
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(230)
        side_layout = QVBoxLayout(sidebar)
        title = QLabel("???? ???????")
        title.setObjectName("PageTitle")
        side_layout.addWidget(title)
        for index, (name, page) in enumerate(self.pages):
            btn = QPushButton(name)
            btn.setObjectName("NavButton")
            btn.setProperty("active", index == 0)
            btn.clicked.connect(lambda _=False, i=index: self.show_page(i))
            self.nav_buttons.append(btn)
            side_layout.addWidget(btn)
            self.stack.addWidget(page)
        side_layout.addStretch(1)
        theme_btn = QPushButton("????? ?????")
        theme_btn.clicked.connect(self.toggle_theme)
        side_layout.addWidget(theme_btn)
        main.addWidget(sidebar)
        main.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.apply_theme(self.settings.get("theme", "light"))

    def show_page(self, index: int):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def apply_theme(self, theme: str):
        self.settings["theme"] = theme
        save_settings(self.settings)
        self.setStyleSheet(stylesheet(theme))

    def toggle_theme(self):
        self.apply_theme("dark" if self.settings.get("theme") == "light" else "light")
