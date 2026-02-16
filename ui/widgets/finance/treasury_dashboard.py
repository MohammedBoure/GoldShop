from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, 
    QScrollArea, QGridLayout, QPushButton, QSizePolicy, QSpacerItem
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
from .transfer_dialog import TransferDialog

# ============================================================
# 1. كلاس البطاقة المحسن (Compact & Professional)
# ============================================================
class TreasuryCard(QFrame):
    def __init__(self, location_data):
        super().__init__()
        # تصميم البطاقة ليكون مرناً ولكن بحد أدنى للعرض
        self.setMinimumWidth(280)
        self.setMaximumWidth(400)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        # تحديد الألوان والأيقونات بناءً على النوع
        is_safe = location_data['type'] == 'SAFE'
        
        # ألوان هادئة واحترافية
        # الخزنة: أزرق ليلي (Rassurant) | الصندوق: تركواز/أخضر (Actif)
        bg_color = "white"
        border_color = "#e0e0e0"
        accent_color = "#2c3e50" if is_safe else "#16a085"
        icon_name = "fa5s.shield-alt" if is_safe else "fa5s.cash-register"
        type_label = "COFFRE FORT" if is_safe else "POINT DE VENTE"
        
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {bg_color};
                border: 1px solid {border_color};
                border-radius: 8px;
            }}
            QFrame:hover {{
                border: 1px solid {accent_color};
                background-color: #fcfcfc;
            }}
        """)
        
        # إضافة ظل خفيف جداً
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(8); shadow.setOffset(0, 2); shadow.setColor(QColor(0,0,0,15))
        self.setGraphicsEffect(shadow)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # --- A. الشريط العلوي (Header) ---
        header = QFrame()
        header.setStyleSheet(f"""
            background-color: {accent_color};
            border-top-left-radius: 8px; border-top-right-radius: 8px;
            border-bottom-left-radius: 0px; border-bottom-right-radius: 0px;
            border: none;
        """)
        header.setFixedHeight(45)
        
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(15, 0, 15, 0)
        
        # الأيقونة
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon(icon_name, color="white").pixmap(18, 18))
        lbl_icon.setStyleSheet("background: transparent; border: none;")
        
        # الاسم
        lbl_name = QLabel(location_data['name'])
        lbl_name.setStyleSheet("font-size: 14px; font-weight: bold; color: white; background: transparent; border: none;")
        
        # النوع (نص صغير)
        lbl_type = QLabel(type_label)
        lbl_type.setStyleSheet("font-size: 9px; color: #ecf0f1; background: rgba(0,0,0,0.2); padding: 2px 4px; border-radius: 3px; border: none;")
        
        h_layout.addWidget(lbl_icon)
        h_layout.addWidget(lbl_name)
        h_layout.addStretch()
        h_layout.addWidget(lbl_type)
        
        layout.addWidget(header)
        
        # --- B. المحتوى (الأرصدة) ---
        content = QWidget()
        content.setStyleSheet("background: transparent; border: none;")
        c_layout = QVBoxLayout(content)
        c_layout.setContentsMargins(15, 10, 15, 15)
        c_layout.setSpacing(6)
        
        # عرض الأرصدة (فقط العملات التي بها رصيد أو العملات الرئيسية)
        has_balance = False
        
        # ترتيب العملات: الدينار أولاً دائماً
        balances = sorted(location_data['balances'], key=lambda x: x['code'] != 'DZD')
        
        for bal in balances:
            # تخطي العملات الصفرية إذا لم تكن أساسية لتقليل الزحمة
            if bal['amount'] == 0 and bal['code'] != 'DZD':
                continue
            
            has_balance = True
            row = QHBoxLayout()
            
            # العملة
            curr_font = "bold" if bal['code'] == 'DZD' else "normal"
            curr_color = "#2c3e50" if bal['code'] == 'DZD' else "#7f8c8d"
            
            lbl_code = QLabel(bal['code'])
            lbl_code.setStyleSheet(f"color: {curr_color}; font-weight: {curr_font}; font-size: 12px; border: none;")
            
            # المبلغ
            amt_val = bal['amount']
            amt_str = f"{amt_val:,.2f}"
            
            amt_color = "#27ae60" # أخضر افتراضي
            if amt_val < 0: amt_color = "#c0392b" # أحمر
            elif amt_val == 0: amt_color = "#bdc3c7" # رمادي
            
            lbl_amt = QLabel(amt_str)
            lbl_amt.setAlignment(Qt.AlignRight)
            lbl_amt.setStyleSheet(f"color: {amt_color}; font-weight: bold; font-size: 13px; border: none;")
            
            row.addWidget(lbl_code)
            row.addStretch()
            row.addWidget(lbl_amt)
            
            c_layout.addLayout(row)
            
            # فاصل خفيف
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background-color: #f5f6fa; border: none;")
            c_layout.addWidget(line)

        if not has_balance:
            lbl_empty = QLabel("Aucun solde")
            lbl_empty.setAlignment(Qt.AlignCenter)
            lbl_empty.setStyleSheet("color: #bdc3c7; font-size: 11px; font-style: italic; margin-top: 10px; border: none;")
            c_layout.addWidget(lbl_empty)

        layout.addWidget(content)
        layout.addStretch() # دفع المحتوى للأعلى

# ============================================================
# 2. لوحة القيادة (Dashboard) المقسمة والمنظمة
# ============================================================
class TreasuryDashboard(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # --- A. الشريط العلوي (Header Bar) ---
        top_bar = QFrame()
        top_bar.setFixedHeight(70)
        top_bar.setStyleSheet("background-color: white; border-bottom: 1px solid #dcdde1;")
        
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(20, 10, 20, 10)
        
        # العناوين
        titles = QVBoxLayout()
        lbl_main = QLabel("Trésorerie Globale")
        lbl_main.setStyleSheet("font-size: 20px; font-weight: 800; color: #2c3e50;")
        lbl_sub = QLabel("Vue d'ensemble des soldes par emplacement")
        lbl_sub.setStyleSheet("font-size: 12px; color: #7f8c8d;")
        titles.addWidget(lbl_main)
        titles.addWidget(lbl_sub)
        
        tb_layout.addLayout(titles)
        tb_layout.addStretch()
        
        # الأزرار (Transfert & Actualiser)
        btn_transfer = QPushButton("Nouveau Transfert")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setCursor(Qt.PointingHandCursor)
        btn_transfer.setStyleSheet("""
            QPushButton {
                background-color: #3498db; color: white; border-radius: 6px; 
                padding: 8px 15px; font-weight: bold; font-size: 13px; border: none;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_transfer.clicked.connect(self.open_transfer_dialog)
        
        btn_refresh = QPushButton()
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#7f8c8d"))
        btn_refresh.setToolTip("Actualiser")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setFixedSize(35, 35)
        btn_refresh.setStyleSheet("""
            QPushButton {
                background-color: #f1f2f6; border-radius: 17px; border: 1px solid #dcdde1;
            }
            QPushButton:hover { background-color: #dfe4ea; }
        """)
        btn_refresh.clicked.connect(self.load_data)
        
        tb_layout.addWidget(btn_transfer)
        tb_layout.addSpacing(10)
        tb_layout.addWidget(btn_refresh)
        
        layout.addWidget(top_bar)
        
        # --- B. منطقة المحتوى (Scroll Area) ---
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: #f8f9fa; border: none;")
        
        self.content_widget = QWidget()
        self.main_content_layout = QVBoxLayout(self.content_widget)
        self.main_content_layout.setContentsMargins(20, 20, 20, 20)
        self.main_content_layout.setSpacing(25)
        
        # سيتم إضافة الأقسام هنا ديناميكياً
        
        scroll.setWidget(self.content_widget)
        layout.addWidget(scroll)
        
        self.load_data()

    def load_data(self):
        # 1. تنظيف المحتوى القديم
        # ملاحظة: حذف الودجت من layout يتطلب حلقة خاصة
        while self.main_content_layout.count():
            item = self.main_content_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            elif item.layout(): 
                # حذف العناصر داخل Layouts الفرعية إذا لزم الأمر
                while item.layout().count():
                    sub_item = item.layout().takeAt(0)
                    if sub_item.widget(): sub_item.widget().deleteLater()
        
        # 2. جلب البيانات
        try:
            locations_data = self.manager.treasury.get_all_balances()
            
            # فصل الخزنات عن الصناديق
            safes = [l for l in locations_data if l['type'] == 'SAFE']
            registers = [l for l in locations_data if l['type'] == 'REGISTER']
            
            # --- رسم قسم الخزنات (Coffres) ---
            if safes:
                self.add_section_header("Coffres Forts & Réserves", "fa5s.shield-alt", "#2c3e50")
                self.add_cards_grid(safes)
                
            # فاصل إذا وجد النوعان
            if safes and registers:
                spacer = QFrame()
                spacer.setFixedHeight(20)
                self.main_content_layout.addWidget(spacer)

            # --- رسم قسم الصناديق (Caisses) ---
            if registers:
                self.add_section_header("Points de Vente (Caisses)", "fa5s.cash-register", "#16a085")
                self.add_cards_grid(registers)
                
            self.main_content_layout.addStretch() # دفع الكل للأعلى

        except Exception as e:
            print(f"Error loading dashboard: {e}")

    def add_section_header(self, title, icon, color):
        """يضيف عنواناً فاصلاً للقسم"""
        container = QWidget()
        h_lay = QHBoxLayout(container)
        h_lay.setContentsMargins(5, 0, 0, 5)
        h_lay.setSpacing(10)
        
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon(icon, color=color).pixmap(24, 24))
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {color};")
        
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("color: #dcdde1;")
        
        h_lay.addWidget(lbl_icon)
        h_lay.addWidget(lbl_title)
        h_lay.addWidget(line)
        
        self.main_content_layout.addWidget(container)

    def add_cards_grid(self, locations):
        """يضيف شبكة من البطاقات تتكيف مع العرض"""
        # نستخدم FlowLayout يدوي عبر GridLayout لضمان الترتيب
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setContentsMargins(0, 10, 0, 10)
        grid.setSpacing(15)
        grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        
        # عدد الأعمدة الثابت (يمكن جعله ديناميكياً إذا أردت تعقيداً أكثر)
        # هنا سنضع 4 بطاقات كحد أقصى في الصف ليناسب الشاشات العريضة
        max_cols = 4 
        
        row, col = 0, 0
        for loc in locations:
            card = TreasuryCard(loc)
            grid.addWidget(card, row, col)
            
            col += 1
            if col >= max_cols:
                col = 0
                row += 1
        
        self.main_content_layout.addWidget(grid_widget)

    def open_transfer_dialog(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            self.load_data()