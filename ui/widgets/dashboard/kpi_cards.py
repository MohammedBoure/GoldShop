# ui/widgets/dashboard/kpi_cards.py

from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QFrame, QGraphicsDropShadowEffect
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

class KPICard(QFrame):
    def __init__(self, title, value, icon_char, color="#007572"):
        super().__init__()
        self.setMinimumHeight(110)
        self.setStyleSheet(f"""
            QFrame {{ background-color: white; border-radius: 12px; border: 1px solid #ecf0f1; }}
            QFrame:hover {{ border: 1px solid {color}; background-color: #fdfdfd; }}
        """)
        
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(10)
        shadow.setColor(QColor(0, 0, 0, 10))
        shadow.setOffset(0, 3)
        self.setGraphicsEffect(shadow)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)
        
        text_side = QVBoxLayout()
        text_side.setSpacing(5)
        
        lbl_title = QLabel(title.upper())
        lbl_title.setStyleSheet("color: #7f8c8d; font-size: 12px; font-weight: bold; border:none;")
        
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 24px; font-weight: 900; border:none;")
        
        text_side.addWidget(lbl_title)
        text_side.addWidget(self.lbl_value)
        text_side.addStretch()
        
        icon_circle = QLabel(icon_char)
        icon_circle.setFixedSize(55, 55)
        icon_circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_circle.setStyleSheet(f"background-color: {color}15; border-radius: 27px; font-size: 26px; color: {color}; border:none;")
        
        layout.addLayout(text_side, 1)
        layout.addWidget(icon_circle)

class KPICardsSection(QWidget):
    def __init__(self):
        super().__init__()
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(15)

    def update_data(self, data_dict):
        # مسح البطاقات القديمة قبل التحديث
        while self.layout.count():
            child = self.layout.takeAt(0)
            if child.widget(): child.widget().deleteLater()
            
        # 1. حساب الوزن الكلي للذهب والفضة (في الواجهة فقط Vitrine، وبدون Casse)
        total_gold_weight = 0.0
        total_silver_weight = 0.0
        
        # جمع أوزان الذهب من الواجهة فقط (مع استثناء Casse)
        for item in data_dict.get('gold_inventory_by_karat', []):
            name = str(item.get('name', '')).lower()
            if 'casse' not in name:  # تجاهل الكسر
                total_gold_weight += float(item.get('weight', 0) or 0)
                
        # جمع أوزان الفضة من الواجهة فقط (مع استثناء Casse)
        for item in data_dict.get('silver_inventory_by_karat', []):
            name = str(item.get('name', '')).lower()
            if 'casse' not in name:  # تجاهل الكسر
                total_silver_weight += float(item.get('weight', 0) or 0)

        self.layout.addWidget(KPICard("POIDS OR (VITRINE)", f"{total_gold_weight:,.2f} g", "🥇", "#f39c12"))
        self.layout.addWidget(KPICard("POIDS ARGENT (VITRINE)", f"{total_silver_weight:,.2f} g", "🥈", "#95a5a6"))

        cash = data_dict.get('total_cash_dzd', 0) or 0
        c_debts = data_dict.get('client_debts', 0) or 0
        s_debts = data_dict.get('supplier_debts', 0) or 0

        self.layout.addWidget(KPICard("LIQUIDITÉ EN CAISSE", f"{cash:,.2f} DA", "💰", "#27ae60"))
        self.layout.addWidget(KPICard("CRÉANCES CLIENTS", f"{c_debts:,.2f} DA", "📉", "#2980b9"))
        self.layout.addWidget(KPICard("DETTES FOURNISSEURS", f"{s_debts:,.2f} DA", "💸", "#c0392b"))
        
        s_debts_gold = data_dict.get('supplier_debts_gold', 0) or 0
        s_debts_silver = data_dict.get('supplier_debts_silver', 0) or 0
        
        if s_debts_gold > 0:
            self.layout.addWidget(KPICard("DETTES FOURN. (OR)", f"{s_debts_gold:,.2f} g", "🟡", "#d35400"))
        
        if s_debts_silver > 0:
            self.layout.addWidget(KPICard("DETTES FOURN. (ARG)", f"{s_debts_silver:,.2f} g", "⚪", "#7f8c8d"))