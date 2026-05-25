# ui/widgets/history/global_history_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, 
    QComboBox, QGroupBox, QTabWidget, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import datetime

from .achievements_tab import AchievementsTab
from .sales_history import SalesHistoryTab
from .session_history import SessionHistoryTab

class GlobalHistoryView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        # Main layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title Header
        header = QFrame()
        header.setStyleSheet("background-color: white; border-bottom: 1px solid #ddd;")
        header.setFixedHeight(50)
        h_lay = QHBoxLayout(header)
        lbl_title = QLabel("Historique & Traçabilité")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50;")
        h_lay.addWidget(lbl_title)
        layout.addWidget(header)

        # Tabs Setup
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #e0e0e0; background: white; }
            QTabBar::tab { background: #f1f2f6; padding: 10px 20px; border-top-left-radius: 5px; border-top-right-radius: 5px; margin-right: 2px; }
            QTabBar::tab:selected { background: white; border-top: 2px solid #2980b9; font-weight: bold; color: #2980b9; }
        """)
        
        # Tab 1: Sessions
        self.tab_sessions = SessionHistoryTab(manager)
        self.tabs.addTab(self.tab_sessions, qta.icon("fa5s.cash-register"), "Sessions & Caisse")
        
        # Tab 2: Sales
        self.tab_sales = SalesHistoryTab(manager)
        self.tabs.addTab(self.tab_sales, qta.icon("fa5s.shopping-cart"), "Historique des Ventes")
        
        # Tab 3: Products
        self.tab_achievements = AchievementsTab(manager)
        self.tabs.addTab(self.tab_achievements, qta.icon("fa5s.star"), "Tableau des Réalisations")

        
        layout.addWidget(self.tabs)
        
        # Connect the signal from Session Tab to the Navigation Method
        self.tab_sessions.go_to_sale_signal.connect(self.navigate_to_sale)
        
    def navigate_to_sale(self, sale_id):
        """Switch to the sales tab and show the specific sale"""
        # Index 1 corresponds to "Historique des Ventes"
        self.tabs.setCurrentIndex(1)
        # Load and select the targeted sale
        self.tab_sales.open_specific_sale(sale_id)

    def search_product_history(self, text):
        self.tabs.setCurrentIndex(2)
        # Add search logic later if needed
