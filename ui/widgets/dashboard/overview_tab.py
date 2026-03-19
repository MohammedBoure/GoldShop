# ui/widgets/dashboard/overview_tab.py

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QGroupBox
from PySide6.QtCore import Qt
from .kpi_cards import KPICardsSection
from .charts_section import ChartsSection

class MetalBreakdownSection(QGroupBox):
    def __init__(self, title, is_vitrine=True):
        super().__init__(title)
        self.setStyleSheet("QGroupBox { font-weight: bold; font-size: 14px; color: #2c3e50; border: 1px solid #dcdde1; border-radius: 8px; margin-top: 10px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }")
        
        self.is_vitrine = is_vitrine
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(15, 25, 15, 15)
        self.layout.setSpacing(15)

    def update_data(self, items):
        while self.layout.count():
            child = self.layout.takeAt(0)
            if child.widget(): child.widget().deleteLater()

        if not items:
            lbl = QLabel("Aucune donnée" if self.is_vitrine else "Coffre vide")
            lbl.setStyleSheet("color: #95a5a6; font-style: italic;")
            lbl.setAlignment(Qt.AlignCenter)
            self.layout.addWidget(lbl)
            return

        for item in items:
            frame = QFrame()
            frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 8px; border: 1px solid #ecf0f1; }")
            flay = QVBoxLayout(frame)
            flay.setContentsMargins(10, 10, 10, 10)
            flay.setSpacing(5)
            
            lname = QLabel(str(item['name']))
            lname.setStyleSheet("font-weight: bold; color: #34495e; font-size: 13px; border: none;")
            lname.setAlignment(Qt.AlignCenter)
            
            lval = QLabel(f"{float(item['weight']):.2f} g")
            lval.setStyleSheet("font-weight: 900; color: #d35400; font-size: 16px; border: none;")
            lval.setAlignment(Qt.AlignCenter)
            
            flay.addWidget(lname)
            flay.addWidget(lval)
            self.layout.addWidget(frame)
        self.layout.addStretch()

class OverviewTab(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)

        # 1. كروت الإحصائيات العلوية
        self.kpi_section = KPICardsSection()
        layout.addWidget(self.kpi_section)

        # 2. قسم الذهب في الواجهة والخزنة
        middle_layout = QHBoxLayout()
        middle_layout.setSpacing(20)

        self.vitrine_section = MetalBreakdownSection("💎 Répartition Or & Argent (Vitrine)")
        middle_layout.addWidget(self.vitrine_section, stretch=1)

        self.coffre_section = MetalBreakdownSection("🏦 Répartition Or & Argent (Coffre-fort)", is_vitrine=False)
        middle_layout.addWidget(self.coffre_section, stretch=1)

        layout.addLayout(middle_layout)

        # 3. المخطط البياني (ممتد بالكامل بدون قسم التنبيهات الجانبي)
        self.charts_section = ChartsSection()
        layout.addWidget(self.charts_section, stretch=1)

    def update_content(self, metrics, sales_trend, purchases_trend, alerts_data):
        if self.kpi_section:
            self.kpi_section.update_data(metrics)
            
        if hasattr(self, 'vitrine_section'):
            vitrine_gold = metrics.get('gold_inventory_by_karat', [])
            vitrine_silver = metrics.get('silver_inventory_by_karat', [])
            self.vitrine_section.update_data(vitrine_gold + vitrine_silver)
            
        if hasattr(self, 'coffre_section'):
            coffre_gold = metrics.get('coffre_gold_by_location', [])
            coffre_silver = metrics.get('coffre_silver_by_location', [])
            self.coffre_section.update_data(coffre_gold + coffre_silver)

        if hasattr(self, 'charts_section'):
            # تمرير البيانات للمخطط الجديد
            self.charts_section.update_data(sales_trend)