# ui/widgets/sales/daily_sales_ui.py

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QTableWidget, QHeaderView, 
    QPushButton, QLabel, QCheckBox, QComboBox, QDateTimeEdit, QLineEdit,
    QGroupBox, QFrame, QScroller, QScrollerProperties, QDialog,
    QDialogButtonBox, QFormLayout, QMessageBox
)
from PySide6.QtWidgets import QAbstractItemView 
from PySide6.QtCore import Qt, QDate, QDateTime, QTime, QSize
import qtawesome as qta


class SalesPeriodDialog(QDialog):
    """Select the exact date/time interval used by the activity list."""

    def __init__(self, start_datetime, end_datetime, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sélectionner la période")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.start_edit = QDateTimeEdit(start_datetime)
        self.end_edit = QDateTimeEdit(end_datetime)

        for editor in (self.start_edit, self.end_edit):
            editor.setCalendarPopup(True)
            editor.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
            editor.setFixedHeight(42)

        form.addRow("Du :", self.start_edit)
        form.addRow("Au :", self.end_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Appliquer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_range(self):
        return self.start_edit.dateTime(), self.end_edit.dateTime()


class DailySalesUI:
    """
    Mixin — مسؤول حصراً عن بناء واجهة المبيعات اليومية وتصميمها وتمرير اللمس.
    """
    def init_ui(self):
        self.page_size = 50
        self.current_page = 0
        self.has_next_sales_page = True
        self.is_loading_sales = False
        self.period_start = QDateTime(QDate.currentDate().addDays(-7), QTime(0, 0, 0))
        self.period_end = QDateTime(QDate.currentDate(), QTime(23, 59, 59))

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        layout.addWidget(self._build_filters_box())
        
        table_container = QHBoxLayout()
        table_container.addWidget(self._build_table()) 
        table_container.addLayout(self._build_scroll_buttons()) 
        layout.addLayout(table_container)
        
        layout.addWidget(self._build_bottom_bar())

        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)

    def _build_filters_box(self) -> QGroupBox:
        filters_box = QGroupBox("Filtres Factures & Versements")
        filters_box.setStyleSheet("""
            QGroupBox { 
                font-size: 14px; font-weight: bold; color: #2c3e50;
                border: 1px solid #eee; border-radius: 8px;
                margin-top: 15px; background-color: #f8f9fa;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; color: #7f8c8d; }
        """)

        date_input_style = """
            QPushButton {
                font-size: 14px; padding: 8px; border-radius: 8px;
                border: 1px solid #e0e0e0; background-color: #ffffff; color: #2c3e50;
            }
            QPushButton:hover { border: 1px solid #3498db; background-color: #f5fbff; }
        """
        text_input_style = """
            QLineEdit {
                font-size: 14px; padding: 8px; border-radius: 8px;
                border: 1px solid #e0e0e0; background-color: #ffffff; color: #2c3e50;
            }
            QLineEdit:focus { border: 2px solid #3498db; }
            QComboBox {
                font-size: 14px; padding: 8px; border-radius: 8px;
                border: 1px solid #e0e0e0; background-color: #ffffff; color: #2c3e50;
            }
        """

        fl = QHBoxLayout(filters_box)
        fl.setContentsMargins(15, 25, 15, 15)
        fl.setSpacing(15)

        def lbl(text):
            l = QLabel(text)
            l.setStyleSheet("color: #7f8c8d; font-weight: bold;")
            return l

        # 1. فلتر الفترة: فتح نافذة واحدة لا يطلق تحميلين متتاليين.
        fl.addWidget(lbl("Période :"))
        self.btn_period = QPushButton()
        self.btn_period.setIcon(qta.icon("fa5s.calendar-alt", color="#3498db"))
        self.btn_period.setCursor(Qt.PointingHandCursor)
        self.btn_period.setMinimumWidth(350)
        self.btn_period.setStyleSheet(date_input_style)
        self.btn_period.clicked.connect(self.open_period_dialog)
        self._update_period_button_text()
        fl.addWidget(self.btn_period)

        fl.addWidget(lbl("Document :"))
        self.combo_document_filter = QComboBox()
        self.combo_document_filter.setStyleSheet(text_input_style)
        self.combo_document_filter.addItem("Tous sauf crédit", "ALL")
        self.combo_document_filter.addItem("Factures", "FACTURE")
        self.combo_document_filter.addItem("Versements produit", "VERSEMENT_PRODUIT")
        self.combo_document_filter.addItem("Versements libres", "VERSEMENT_LIBRE")
        self.combo_document_filter.addItem("Crédit client", "CREDIT_CLIENT")
        self.combo_document_filter.currentIndexChanged.connect(lambda: self.load_sales(reset=True))
        fl.addWidget(self.combo_document_filter)

        # 2. حقل البحث (الزبون) - تم ربطه بزر Enter فقط
        fl.addWidget(lbl("Client :"))
        self.search_client = QLineEdit()
        self.search_client.setPlaceholderText("Nom du client...")
        self.search_client.setStyleSheet(text_input_style)
        self.search_client.returnPressed.connect(lambda: self.load_sales(reset=True))
        fl.addWidget(self.search_client)

        # 3. زر البحث اليدوي
        btn_search = QPushButton(" Chercher")
        btn_search.setIcon(qta.icon("fa5s.search", color="white"))
        btn_search.setCursor(Qt.PointingHandCursor)
        btn_search.setStyleSheet("""
            QPushButton { background-color: #3498db; color: white; font-weight: bold; border-radius: 8px; padding: 8px 20px; font-size: 14px; }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_search.clicked.connect(lambda: self.load_sales(reset=True))
        fl.addWidget(btn_search)

        # 4. خيار التخفيضات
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
            "Paiement", "Reste (Poids)", "Actions"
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
        if hasattr(self, "_maybe_load_more_sales"):
            self.table.verticalScrollBar().valueChanged.connect(self._maybe_load_more_sales)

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

        self.lbl_results = QLabel()
        self.lbl_results.setStyleSheet("color:#7f8c8d; font-size:13px; font-weight:bold;")
        bl.addWidget(self.lbl_results)

        page_button_style = """
            QPushButton { background-color: #3498db; color: white; border-radius: 8px; padding: 0 18px; font-weight: bold; }
            QPushButton:hover { background-color: #2980b9; }
            QPushButton:disabled { background-color: #bdc3c7; }
        """
        self.btn_previous_page = QPushButton("Réduire")
        self.btn_previous_page.setFixedHeight(42)
        self.btn_previous_page.setCursor(Qt.PointingHandCursor)
        self.btn_previous_page.setStyleSheet(page_button_style)
        self.btn_previous_page.clicked.connect(self.load_previous_sales_page)
        bl.addWidget(self.btn_previous_page)

        self.btn_next_page = QPushButton("Charger plus")
        self.btn_next_page.setFixedHeight(42)
        self.btn_next_page.setCursor(Qt.PointingHandCursor)
        self.btn_next_page.setStyleSheet(page_button_style)
        self.btn_next_page.clicked.connect(self.load_next_sales_page)
        bl.addWidget(self.btn_next_page)
        return frame

    def _update_period_button_text(self):
        start_text = self.period_start.toString("yyyy-MM-dd HH:mm")
        end_text = self.period_end.toString("yyyy-MM-dd HH:mm")
        self.btn_period.setText(f"  Du {start_text}  au  {end_text}")

    def open_period_dialog(self):
        dialog = SalesPeriodDialog(self.period_start, self.period_end, self)
        if dialog.exec() != QDialog.Accepted:
            return

        start_datetime, end_datetime = dialog.selected_range()
        if start_datetime > end_datetime:
            QMessageBox.warning(self, "Période invalide", "La date de début doit précéder la date de fin.")
            return

        self.period_start = start_datetime
        self.period_end = end_datetime
        self._update_period_button_text()
        self.load_sales(reset=True)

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
