# ui/widgets/sales/daily_sales_ui.py

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QTableWidget, QHeaderView, 
    QPushButton, QLabel, QCheckBox, QDateEdit, QLineEdit, 
    QGroupBox, QFrame, QScroller, QScrollerProperties
)
from PySide6.QtWidgets import QAbstractItemView 
# قم بتعديل هذا السطر في أعلى الملف
from PySide6.QtCore import Qt, QDate, QSize, QTimer
import qtawesome as qta


class DailySalesUI:
    """
    Mixin — مسؤول حصراً عن بناء واجهة المبيعات اليومية وتصميمها وتمرير اللمس.
    """
    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        layout.addWidget(self._build_filters_box())
        
        table_container = QHBoxLayout()
        table_container.addWidget(self._build_table()) 
        table_container.addLayout(self._build_scroll_buttons()) 
        layout.addLayout(table_container)
        
        layout.addWidget(self._build_bottom_bar())

        self.date_from.dateChanged.connect(self.load_sales)
        self.date_to.dateChanged.connect(self.load_sales)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)

    def _build_filters_box(self) -> QGroupBox:
        filters_box = QGroupBox("Filtres Ventes & Versements")
        filters_box.setStyleSheet("""
            QGroupBox { 
                font-size: 14px; font-weight: bold; color: #2c3e50;
                border: 1px solid #eee; border-radius: 8px;
                margin-top: 15px; background-color: #f8f9fa;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; color: #7f8c8d; }
        """)

        date_input_style = """
            QDateEdit {
                font-size: 14px; padding: 8px; border-radius: 8px;
                border: 1px solid #e0e0e0; background-color: #ffffff; color: #2c3e50;
            }
            QDateEdit:focus { border: 2px solid #3498db; }
            QDateEdit::drop-down { border: none; width: 20px; }
        """
        text_input_style = """
            QLineEdit {
                font-size: 14px; padding: 8px; border-radius: 8px;
                border: 1px solid #e0e0e0; background-color: #ffffff; color: #2c3e50;
            }
            QLineEdit:focus { border: 2px solid #3498db; }
        """

        fl = QHBoxLayout(filters_box)
        fl.setContentsMargins(15, 25, 15, 15)
        fl.setSpacing(15)

        def lbl(text):
            l = QLabel(text)
            l.setStyleSheet("color: #7f8c8d; font-weight: bold;")
            return l

        # 1. فلتر التاريخ (من) - تم تعيينه لآخر 7 أيام لتقليل الضغط
        fl.addWidget(lbl("Du :"))
        self.date_from = QDateEdit(QDate.currentDate().addDays(-7))
        self.date_from.setCalendarPopup(True)
        self.date_from.setStyleSheet(date_input_style)
        fl.addWidget(self.date_from)

        # 2. فلتر التاريخ (إلى) - تاريخ اليوم
        fl.addWidget(lbl("Au :"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setStyleSheet(date_input_style)
        fl.addWidget(self.date_to)

        # 3. حقل البحث (الزبون) - تم ربطه بزر Enter فقط
        fl.addWidget(lbl("Client :"))
        self.search_client = QLineEdit()
        self.search_client.setPlaceholderText("Nom du client...")
        self.search_client.setStyleSheet(text_input_style)
        self.search_client.returnPressed.connect(self.load_sales) # تفعيل البحث عند الضغط على Enter
        fl.addWidget(self.search_client)

        # 4. زر البحث اليدوي
        btn_search = QPushButton(" Chercher")
        btn_search.setIcon(qta.icon("fa5s.search", color="white"))
        btn_search.setCursor(Qt.PointingHandCursor)
        btn_search.setStyleSheet("""
            QPushButton { background-color: #3498db; color: white; font-weight: bold; border-radius: 8px; padding: 8px 20px; font-size: 14px; }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_search.clicked.connect(self.load_sales)
        fl.addWidget(btn_search)

        # 5. خيار التخفيضات
        self.chk_show_discount = QCheckBox(" Remise sur Facture")
        self.chk_show_discount.setChecked(True)
        self.chk_show_discount.setCursor(Qt.PointingHandCursor)
        self.chk_show_discount.setStyleSheet("font-size: 14px; font-weight: bold; color: #2980b9;")
        fl.addWidget(self.chk_show_discount)

        return filters_box
    def _build_table(self) -> QTableWidget:
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels([
            "N° / Type", "Date", "Heure", "Client",
            "Total Brut", "Remise", "Net à Payer",
            "Versement", "Reste (Poids)", "Actions"
        ])

        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignCenter)
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(9, QHeaderView.Fixed)
        self.table.setColumnWidth(9, 245)

        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setStyleSheet("""
            QTableWidget { border: none; background-color: white; selection-background-color: #f0f0f0; font-size: 14px; color: #2c3e50; }
            QTableWidget::item { border-bottom: 1px solid #f8f9fa; padding: 5px; }
            QHeaderView::section { background-color: white; color: #7f8c8d; border: none; border-bottom: 2px solid #eee; font-weight: bold; padding: 12px 5px; }
        """)

        # 🟢 تحسينات التمرير باللمس (Smooth Touch Scrolling)
        # 1. التمرير بالبكسل بدلاً من التمرير صفاً بصف لضمان سلاسة الحركة
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        # 2. تفعيل إيماءات اللمس الحقيقية والماوس معاً (للتوافق مع الشاشات والماوس)
        QScroller.grabGesture(self.table.viewport(), QScroller.TouchGesture)
        QScroller.grabGesture(self.table.viewport(), QScroller.LeftMouseButtonGesture)

        # 3. ضبط خصائص المحرك الحركي (Kinetic Scrolling)
        scroller = QScroller.scroller(self.table.viewport())
        props = scroller.scrollerProperties()
        
        props.setScrollMetric(QScrollerProperties.ScrollMetric.VerticalOvershootPolicy, QScrollerProperties.OvershootPolicy.OvershootAlwaysOff)
        props.setScrollMetric(QScrollerProperties.ScrollMetric.HorizontalOvershootPolicy, QScrollerProperties.OvershootPolicy.OvershootAlwaysOff)
        
        # يمكنك تعديل حساسية السحب هنا إذا لزم الأمر
        props.setScrollMetric(QScrollerProperties.DragStartDistance, 0.001)
        
        scroller.setScrollerProperties(props)

        return self.table

    def _build_bottom_bar(self) -> QFrame:
        frame = QFrame()
        frame.setStyleSheet("background-color: #f8f9fa; border-top: 1px solid #eee; border-radius: 8px;")
        frame.setFixedHeight(70)

        bl = QHBoxLayout(frame)
        bl.setContentsMargins(20, 10, 20, 10)
        bl.setSpacing(15)

        btn_close = QPushButton("Fermer")
        btn_close.setFixedSize(120, 45)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton { background-color: white; border: 1px solid #dcdde1; color: #7f8c8d; border-radius: 8px; font-weight: bold; font-size: 14px; }
            QPushButton:hover { background-color: #f1f2f6; }
        """)
        btn_close.clicked.connect(self.reject)

        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedSize(120, 45)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("""
            QPushButton { background-color: #34495e; color: white; border-radius: 8px; font-weight: bold; font-size: 15px; }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        bl.addWidget(btn_close)
        bl.addWidget(btn_kb)
        bl.addStretch()
        return frame

    def _build_scroll_buttons(self) -> QVBoxLayout:
        scroll_layout = QVBoxLayout()
        scroll_layout.setSpacing(10)
        
        btn_style = """
            QPushButton { background-color: #34495e; color: white; border-radius: 10px; }
            QPushButton:hover { background-color: #2c3e50; }
            QPushButton:pressed { background-color: #f39c12; }
        """
        
        self.btn_scroll_up = QPushButton()
        self.btn_scroll_up.setIcon(qta.icon("fa5s.chevron-up", color="white"))
        # التعديل هنا 👇
        self.btn_scroll_up.setIconSize(QSize(30, 30)) 
        self.btn_scroll_up.setFixedSize(60, 100)
        self.btn_scroll_up.setStyleSheet(btn_style)
        self.btn_scroll_up.clicked.connect(lambda: self.safe_scroll("up"))
        
        self.btn_scroll_down = QPushButton()
        self.btn_scroll_down.setIcon(qta.icon("fa5s.chevron-down", color="white"))
        # والتعديل هنا أيضاً 👇
        self.btn_scroll_down.setIconSize(QSize(30, 30)) 
        self.btn_scroll_down.setFixedSize(60, 100)
        self.btn_scroll_down.setStyleSheet(btn_style)
        self.btn_scroll_down.clicked.connect(lambda: self.safe_scroll("down"))
        
        scroll_layout.addStretch()
        scroll_layout.addWidget(self.btn_scroll_up)
        scroll_layout.addWidget(self.btn_scroll_down)
        scroll_layout.addStretch()
        
        return scroll_layout

    def safe_scroll(self, direction: str):
        if not hasattr(self, 'table') or not self.table:
            return
            
        scrollbar = self.table.verticalScrollBar()
        step = self.table.viewport().height() // 2  
        current_val = scrollbar.value()
        
        if direction == "up":
            new_val = max(scrollbar.minimum(), current_val - step)
        elif direction == "down":
            new_val = min(scrollbar.maximum(), current_val + step)
        else:
            return
            
        scrollbar.setValue(new_val)
