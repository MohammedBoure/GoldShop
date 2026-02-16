# ui/widgets/dashboard/dashboard_view.py

import logging
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, 
                               QScrollArea, QPushButton)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
import qtawesome as qta

# استيراد الأقسام
from .overview_tab import OverviewTab 
# تم إزالة استيراد AlertsSection لأنك لم تعد بحاجة إليه

class DashboardView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        # التأكد من وجود مدير الإحصائيات
        if not hasattr(self.manager, 'stats'):
            from database.statistics_manager import StatisticsManager
            self.manager.stats = StatisticsManager(self.manager.db)

        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. ScrollArea (اختياري الآن، لكن مفيد للشاشات الصغيرة)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: #f4f7fa; border: none;")
        
        content_widget = QWidget()
        self.content_layout = QVBoxLayout(content_widget)
        self.content_layout.setContentsMargins(20, 20, 20, 20)
        self.content_layout.setSpacing(20)

        # --- Header ---
        header_layout = QHBoxLayout()
        lbl_title = QLabel("Tableau de Bord")
        lbl_title.setStyleSheet("font-size: 24px; font-weight: 800; color: #2c3e50;")
        
        btn_refresh = QPushButton("Actualiser")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        btn_refresh.setStyleSheet("""
            QPushButton { 
                background-color: #007572; 
                color: white; 
                border-radius: 6px; 
                padding: 8px 16px; 
                font-weight: bold; 
                border: none;
            }
            QPushButton:hover { background-color: #005f5c; }
        """)
        btn_refresh.clicked.connect(self.refresh_dashboard)
        
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(btn_refresh)
        self.content_layout.addLayout(header_layout)

        # 2. قسم النظرة العامة (KPI Cards + Charts)
        # سيأخذ هذا القسم كل المساحة المتاحة الآن
        self.overview_tab = OverviewTab()
        self.content_layout.addWidget(self.overview_tab)

        # تم حذف قسم التنبيهات (Alerts) بناءً على طلبك

        # إنهاء التخطيط
        # إضافة Stretch في الأسفل لضمان عدم تمدد العناصر بشكل غريب إذا كانت الشاشة كبيرة جداً
        # ولكن بما أن OverviewTab يحتوي على Chart بـ stretch=1، سيتمدد هو ليملأ الفراغ
        
        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)

        # التحميل الأول
        self.refresh_dashboard()

    def refresh_dashboard(self):
        """تحديث جميع البيانات"""
        try:
            # 1. جلب KPIs
            kpis = self.manager.stats.get_dashboard_kpis()
            
            # تحديث البطاقات (KPI Cards)
            self.overview_tab.kpi_section.update_data({
                'total_consumed_value': kpis['sales_today'],     # المبيعات
                'total_consumed_units': kpis['transactions_today'], # عدد العمليات
                'total_waste_units': kpis['stock_count'],        # عدد القطع في المخزون
                'total_waste_value': kpis['gold_weight']         # وزن الذهب
            })

            # 2. جلب وتحديث الرسوم البيانية (Charts)
            # نطلب بيانات لآخر 30 يوم
            sales_trend = self.manager.stats.get_sales_trend(30)
            purchases_trend = self.manager.stats.get_purchases_trend(30)
            
            self.overview_tab.charts_section.update_charts(sales_trend, purchases_trend)

        except Exception as e:
            logging.error(f"Dashboard Refresh Error: {e}", exc_info=True)