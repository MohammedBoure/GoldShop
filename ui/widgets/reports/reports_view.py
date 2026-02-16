# ui/widgets/reports/reports_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, 
    QPushButton, QFrame, QGridLayout, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QColor
import qtawesome as qta
import datetime

class StatBox(QFrame):
    def __init__(self, title, value, color, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: white;
                border-radius: 8px;
                border-left: 5px solid {color};
                border: 1px solid #ddd;
            }}
        """)
        layout = QVBoxLayout(self)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #7f8c8d; font-size: 12px; font-weight: bold; border: none;")
        
        self.lbl_value = QLabel(value)
        self.lbl_value.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: bold; border: none;")
        
        layout.addWidget(lbl_title)
        layout.addWidget(self.lbl_value)

class ReportsView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(20, 20, 20, 20)

        # 1. شريط التحكم (الشهر والسنة)
        control_layout = QHBoxLayout()
        
        self.combo_month = QComboBox()
        self.combo_month.addItems([datetime.date(2000, m, 1).strftime('%B') for m in range(1, 13)])
        self.combo_month.setCurrentIndex(datetime.date.today().month - 1)
        
        self.combo_year = QComboBox()
        current_year = datetime.date.today().year
        self.combo_year.addItems([str(y) for y in range(current_year - 5, current_year + 5)])
        self.combo_year.setCurrentText(str(current_year))
        
        btn_calc = QPushButton("Générer Rapport (HLM)")
        btn_calc.setIcon(qta.icon("fa5s.calculator", color="white"))
        btn_calc.setStyleSheet("background-color: #2c3e50; color: white; font-weight: bold; padding: 8px;")
        btn_calc.clicked.connect(self.generate_report)
        
        control_layout.addWidget(QLabel("Mois:"))
        control_layout.addWidget(self.combo_month)
        control_layout.addWidget(QLabel("Année:"))
        control_layout.addWidget(self.combo_year)
        control_layout.addWidget(btn_calc)
        control_layout.addStretch()
        
        layout.addLayout(control_layout)

        # 2. بطاقات النتائج (KPIs)
        kpi_layout = QGridLayout()
        
        self.box_sales = StatBox("Chiffre d'Affaires (Ventes)", "0.00 DA", "#27ae60")
        self.box_cogs = StatBox("Coût Achat (Marchandise)", "0.00 DA", "#e67e22")
        self.box_margin = StatBox("Marge Brute (Fid)", "0.00 DA", "#2980b9")
        self.box_expenses = StatBox("Total Dépenses (Charges)", "0.00 DA", "#c0392b")
        
        self.box_net = StatBox("RÉSULTAT NET (Fid HLM)", "0.00 DA", "#8e44ad")
        self.box_net.setFixedHeight(100) # تمييز الصافي
        
        kpi_layout.addWidget(self.box_sales, 0, 0)
        kpi_layout.addWidget(self.box_cogs, 0, 1)
        kpi_layout.addWidget(self.box_margin, 0, 2)
        kpi_layout.addWidget(self.box_expenses, 0, 3)
        kpi_layout.addWidget(self.box_net, 1, 0, 1, 4) # عرض كامل
        
        layout.addLayout(kpi_layout)

        # 3. جدول تفاصيل المصاريف
        lbl_details = QLabel("Détails des Dépenses")
        lbl_details.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px;")
        layout.addWidget(lbl_details)
        
        self.table_exp = QTableWidget()
        self.table_exp.setColumnCount(2)
        self.table_exp.setHorizontalHeaderLabels(["Catégorie", "Montant (DA)"])
        self.table_exp.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table_exp)

        # التحميل الأولي
        self.generate_report()

    def generate_report(self):
        month = self.combo_month.currentIndex() + 1
        year = int(self.combo_year.currentText())
        
        # جلب البيانات من المدير
        report = self.manager.reports.get_monthly_report(month, year)
        
        # تحديث البطاقات
        self.box_sales.lbl_value.setText(f"{report['sales_total']:,.2f} DA")
        self.box_cogs.lbl_value.setText(f"{report['cogs_total']:,.2f} DA")
        self.box_margin.lbl_value.setText(f"{report['gross_profit']:,.2f} DA")
        self.box_expenses.lbl_value.setText(f"{report['expenses_total']:,.2f} DA")
        
        net = report['net_profit']
        self.box_net.lbl_value.setText(f"{net:,.2f} DA")
        
        # تلوين الصافي (أخضر ربح / أحمر خسارة)
        color = "#27ae60" if net >= 0 else "#c0392b"
        self.box_net.setStyleSheet(f"background-color: white; border-radius: 8px; border-left: 10px solid {color}; border: 1px solid #ddd;")
        self.box_net.lbl_value.setStyleSheet(f"color: {color}; font-size: 24px; font-weight: 800; border: none;")

        # تحديث جدول المصاريف
        self.table_exp.setRowCount(0)
        for cat, amt in report['expenses_by_cat'].items():
            row = self.table_exp.rowCount()
            self.table_exp.insertRow(row)
            self.table_exp.setItem(row, 0, QTableWidgetItem(cat))
            self.table_exp.setItem(row, 1, QTableWidgetItem(f"{amt:,.2f}"))