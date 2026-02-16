# ui/widgets/dashboard/kpi_cards.py

from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QFrame, QGraphicsDropShadowEffect
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

class KPICard(QFrame):
    def __init__(self, title, value, icon_char, color="#007572", sub_value=None):
        super().__init__()
        self.setMinimumHeight(120)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: white; 
                border-radius: 15px; 
                border: 1px solid #f0f0f0;
            }}
            QFrame:hover {{ 
                border: 1px solid {color}; 
                background-color: #fafafa;
            }}
        """)
        
        # إضافة ظل خفيف للبطاقة
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 15))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)
        
        # النصوص
        text_side = QVBoxLayout()
        text_side.setSpacing(5)
        
        lbl_title = QLabel(title.upper())
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 12px; font-weight: 700; letter-spacing: 0.5px; border:none; background: transparent;")
        
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 26px; font-weight: 900; border:none; background: transparent;")
        
        text_side.addWidget(lbl_title)
        text_side.addWidget(self.lbl_value)
        
        if sub_value:
            self.lbl_sub = QLabel(sub_value)
            self.lbl_sub.setStyleSheet(f"color: {color}; font-size: 13px; font-weight: 600; opacity: 0.8; border:none; background: transparent;")
            text_side.addWidget(self.lbl_sub)
        
        text_side.addStretch()
        
        # الأيقونة (دائرة ملونة)
        icon_circle = QLabel(icon_char)
        icon_circle.setFixedSize(50, 50)
        icon_circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_circle.setStyleSheet(f"""
            background-color: {color}20; 
            border-radius: 25px; 
            font-size: 24px; 
            color: {color}; 
            border:none;
        """)
        
        layout.addLayout(text_side, 1)
        layout.addWidget(icon_circle)

class KPICardsSection(QWidget):
    def __init__(self):
        super().__init__()
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(20)

    def update_data(self, data_dict, total_consumed_qty=0, total_consumed_value=0):
        # تنظيف البطاقات القديمة
        while self.layout.count():
            child = self.layout.takeAt(0)
            if child.widget(): child.widget().deleteLater()
        
        # 1. المبيعات (Ventes)
        sales_val = data_dict.get('total_consumed_value', 0) # استخدام المفاتيح المتاحة
        sales_str = "{:,.2f} DA".format(sales_val).replace(',', ' ')
        
        # 2. المعاملات (Transactions)
        trans_count = data_dict.get('total_consumed_units', 0)
        trans_str = str(trans_count)
        
        # 3. المخزون (Stock)
        stock_count = data_dict.get('total_waste_units', 0) # عدد القطع
        stock_str = str(stock_count)
        
        # 4. الذهب (Or)
        gold_weight = data_dict.get('total_waste_value', 0) # الوزن
        gold_str = "{:,.2f} g".format(gold_weight)

        # إنشاء البطاقات بالألوان الجديدة
        self.layout.addWidget(KPICard("VENTES AUJOURD'HUI", sales_str, "💵", "#27ae60")) # أخضر
        self.layout.addWidget(KPICard("TRANSACTIONS", trans_str, "🧾", "#2980b9")) # أزرق
        self.layout.addWidget(KPICard("PIÈCES EN STOCK", stock_str, "📦", "#f39c12")) # برتقالي
        self.layout.addWidget(KPICard("POIDS TOTAL OR", gold_str, "⚖️", "#8e44ad")) # بنفسجي