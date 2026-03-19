# ui/widgets/dashboard/dashboard_view.py

import logging
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                               QScrollArea, QPushButton)
from PySide6.QtCore import Qt, QTimer
import qtawesome as qta
from .overview_tab import OverviewTab 

class DashboardView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        if not hasattr(self.manager, 'stats'):
            from database.statistics_manager import StatisticsManager
            self.manager.stats = StatisticsManager(self.manager.db)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: #f4f7fa; border: none;")
        
        content_widget = QWidget()
        self.content_layout = QVBoxLayout(content_widget)
        self.content_layout.setContentsMargins(20, 20, 20, 20)
        self.content_layout.setSpacing(20)

        header_layout = QHBoxLayout()
        lbl_title = QLabel("Tableau de Bord")
        lbl_title.setStyleSheet("font-size: 24px; font-weight: 800; color: #2c3e50;")
        
        btn_refresh = QPushButton("Actualiser")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        btn_refresh.setStyleSheet("""
            QPushButton { 
                background-color: #007572; color: white; border-radius: 6px; 
                padding: 8px 16px; font-weight: bold; border: none;
            }
            QPushButton:hover { background-color: #005f5c; }
        """)
        btn_refresh.clicked.connect(self.refresh_dashboard)
        
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(btn_refresh)
        self.content_layout.addLayout(header_layout)

        self.overview_tab = OverviewTab()
        self.content_layout.addWidget(self.overview_tab)
        
        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)

        QTimer.singleShot(100, self.refresh_dashboard)

    def refresh_dashboard(self):
        try:
            # 🟢 جلب إحصائيات الذهب والمال الجديدة
            metrics = self.manager.stats.get_dashboard_metrics()
            sales_trend = self.manager.stats.get_sales_trend(30)
            purchases_trend = self.manager.stats.get_purchases_trend(30)
            alerts_data = self.manager.stats.get_active_alerts()

            self.overview_tab.update_content(metrics, sales_trend, purchases_trend, alerts_data)

        except Exception as e:
            logging.error(f"Dashboard Refresh Error: {e}", exc_info=True)