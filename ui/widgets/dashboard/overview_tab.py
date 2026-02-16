# ui/widgets/dashboard/overview_tab.py

from PySide6.QtWidgets import QWidget, QVBoxLayout, QFrame
from .kpi_cards import KPICardsSection
from .charts_section import ChartsSection

class OverviewTab(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(25)

        # 1. قسم البطاقات (KPIs)
        self.kpi_section = KPICardsSection()
        self.kpi_section.setFixedHeight(140) 
        layout.addWidget(self.kpi_section)

        # 2. قسم المبيان (Charts)
        self.charts_section = ChartsSection()
        # الرقم 1 يعني أن المبيان سيأخذ كل المساحة المتبقية
        layout.addWidget(self.charts_section, 1)