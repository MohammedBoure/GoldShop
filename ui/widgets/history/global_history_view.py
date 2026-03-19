# ui/widgets/history/global_history_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, 
    QComboBox, QGroupBox, QTabWidget, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import datetime

from .products_history import ProductHistoryTab
from .sales_history import SalesHistoryTab
from .session_history import SessionHistoryTab

# ============================================================
# Main Class: الحاوية الرئيسية
# ============================================================
class GlobalHistoryView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        # Layout principal
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title
        header = QFrame()
        header.setStyleSheet("background-color: white; border-bottom: 1px solid #ddd;")
        header.setFixedHeight(50)
        h_lay = QHBoxLayout(header)
        lbl_title = QLabel("Historique & Traçabilité")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50;")
        h_lay.addWidget(lbl_title)
        layout.addWidget(header)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #e0e0e0; background: white; }
            QTabBar::tab { background: #f1f2f6; padding: 10px 20px; border-top-left-radius: 5px; border-top-right-radius: 5px; margin-right: 2px; }
            QTabBar::tab:selected { background: white; border-top: 2px solid #2980b9; font-weight: bold; color: #2980b9; }
        """)
        
        # Tab 1: Sessions
        self.tab_sessions = SessionHistoryTab(manager)
        self.tabs.addTab(self.tab_sessions, qta.icon("fa5s.cash-register"), "Sessions & Caisse")
        
        # Tab 2: [NEW] Ventes
        self.tab_sales = SalesHistoryTab(manager)
        self.tabs.addTab(self.tab_sales, qta.icon("fa5s.shopping-cart"), "Historique des Ventes")
        
        # Tab 3: Produits
        self.tab_products = ProductHistoryTab(manager)
        self.tabs.addTab(self.tab_products, qta.icon("fa5s.box-open"), "Historique Produits")
        
        layout.addWidget(self.tabs)
        
    def search_product_history(self, text):
        """يمكن استدعاؤها من النافذة الرئيسية عند البحث"""
        self.tabs.setCurrentIndex(2)
        # يمكن إضافة منطق البحث هنا لاحقاً