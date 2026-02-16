# ui/widgets/dashboard/charts_section.py

import logging
from datetime import date, datetime, timedelta
from PySide6.QtWidgets import QWidget, QVBoxLayout, QToolTip, QFrame, QGraphicsDropShadowEffect
from PySide6.QtCharts import (QChart, QChartView, QSplineSeries, QDateTimeAxis, 
                              QValueAxis, QAreaSeries, QLegend)
from PySide6.QtCore import Qt, QDateTime, QTime, QPointF, QMargins
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient, QGradient, QCursor

class ChartsSection(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # حاوية للشارت مع ظل
        container = QFrame()
        container.setStyleSheet("background-color: white; border-radius: 15px; border: 1px solid #f0f0f0;")
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 10))
        shadow.setOffset(0, 5)
        container.setGraphicsEffect(shadow)
        
        cont_layout = QVBoxLayout(container)
        cont_layout.setContentsMargins(10, 10, 10, 10)

        # 1. إعداد الشارت
        self.chart = QChart()
        self.chart.setTitle("📈 Analyse Financière : Ventes vs Dépenses (30 Jours)")
        self.chart.setTitleFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        self.chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
        self.chart.setBackgroundVisible(False)
        self.chart.setMargins(QMargins(10, 10, 10, 10))

        # 2. وسيلة الإيضاح (Legend)
        self.chart.legend().setVisible(True)
        self.chart.legend().setAlignment(Qt.AlignmentFlag.AlignTop)
        self.chart.legend().setFont(QFont("Segoe UI", 10))
        self.chart.legend().setMarkerShape(QLegend.MarkerShape.MarkerShapeCircle)

        # 3. العرض
        self.view = QChartView(self.chart)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setMouseTracking(True) # مهم للتفاعل
        self.view.setStyleSheet("background: transparent;")
        
        cont_layout.addWidget(self.view)
        layout.addWidget(container)

    def _parse_date(self, date_val):
        if isinstance(date_val, datetime): return date_val.date()
        if isinstance(date_val, date): return date_val
        if isinstance(date_val, str):
            try: return datetime.strptime(date_val, "%Y-%m-%d").date()
            except: pass
        return None

    def _align_and_fill_data(self, sales_data, expense_data):
        from collections import defaultdict
        
        # تجميع البيانات
        sales_map = defaultdict(float)
        for x in sales_data:
            d = self._parse_date(x.get('date'))
            val = float(x.get('daily_value', 0) or 0)
            if d: sales_map[d] += val

        exp_map = defaultdict(float)
        for x in expense_data:
            d = self._parse_date(x.get('date'))
            val = float(x.get('daily_cost', 0) or 0)
            if d: exp_map[d] += val

        # توحيد التواريخ
        all_dates = sorted(list(set(list(sales_map.keys()) + list(exp_map.keys()))))
        if not all_dates:
            # بيانات افتراضية فارغة لتجنب الانهيار
            today = date.today()
            return [], [], 0.0, today, today

        # ملء الفجوات (الأيام التي ليس فيها مبيعات تكون 0)
        min_date = all_dates[0]
        max_date = all_dates[-1]
        
        points_sales = []
        points_exp = []
        max_val_found = 0.0
        
        current_date = min_date
        while current_date <= max_date:
            ms_ts = QDateTime(current_date, QTime(0, 0)).toMSecsSinceEpoch()
            
            val_s = sales_map.get(current_date, 0.0)
            val_e = exp_map.get(current_date, 0.0)
            
            if val_s > max_val_found: max_val_found = val_s
            if val_e > max_val_found: max_val_found = val_e
            
            points_sales.append(QPointF(ms_ts, val_s))
            points_exp.append(QPointF(ms_ts, val_e))
            
            current_date += timedelta(days=1)
            
        return points_sales, points_exp, max_val_found, min_date, max_date

    def show_tooltip(self, point, state):
        if state:
            date_val = QDateTime.fromMSecsSinceEpoch(int(point.x())).toString("dd/MM/yyyy")
            amount_val = point.y()
            tooltip_text = f"<div style='background-color:#333; color:white; padding:5px; border-radius:4px;'><b>📅 {date_val}</b><br>💰 {amount_val:,.0f} DA</div>"
            QToolTip.showText(QCursor.pos(), tooltip_text, self.view)
        else:
            QToolTip.hideText()

    def update_charts(self, sales_data, expense_data):
        try:
            self.chart.removeAllSeries()
            for ax in self.chart.axes(): self.chart.removeAxis(ax)

            pts_sales, pts_exp, max_val, start_date, end_date = self._align_and_fill_data(sales_data, expense_data)

            if not pts_sales and not pts_exp: return

            # --- السلسلة 1: المبيعات (منحنى ناعم) ---
            series_sales = QSplineSeries()
            series_sales.setName("Ventes (Revenus)")
            pen_sales = QPen(QColor("#27ae60"), 3)
            pen_sales.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            series_sales.setPen(pen_sales)
            series_sales.setPointsVisible(True)
            series_sales.setPointLabelsVisible(False)
            series_sales.hovered.connect(self.show_tooltip) # تفاعل

            for p in pts_sales: series_sales.append(p)

            # تلوين المنطقة تحت المنحنى
            area_sales = QAreaSeries(series_sales)
            grad_sales = QLinearGradient(0, 0, 0, 1)
            grad_sales.setCoordinateMode(QGradient.CoordinateMode.ObjectBoundingMode)
            grad_sales.setColorAt(0.0, QColor(39, 174, 96, 150)) # أخضر شفاف
            grad_sales.setColorAt(1.0, QColor(39, 174, 96, 10))
            area_sales.setBrush(grad_sales)
            area_sales.setPen(QPen(Qt.PenStyle.NoPen))

            # --- السلسلة 2: المصاريف (منحنى ناعم) ---
            series_exp = QSplineSeries()
            series_exp.setName("Achats & Dépenses")
            pen_exp = QPen(QColor("#e74c3c"), 3)
            series_exp.setPen(pen_exp)
            series_exp.setPointsVisible(True)
            series_exp.hovered.connect(self.show_tooltip) # تفاعل

            for p in pts_exp: series_exp.append(p)

            area_exp = QAreaSeries(series_exp)
            grad_exp = QLinearGradient(0, 0, 0, 1)
            grad_exp.setCoordinateMode(QGradient.CoordinateMode.ObjectBoundingMode)
            grad_exp.setColorAt(0.0, QColor(231, 76, 60, 150)) # أحمر شفاف
            grad_exp.setColorAt(1.0, QColor(231, 76, 60, 10))
            area_exp.setBrush(grad_exp)
            area_exp.setPen(QPen(Qt.PenStyle.NoPen))

            # إضافة السلاسل (المنطقة أولاً لتكون في الخلفية)
            self.chart.addSeries(area_sales)
            self.chart.addSeries(area_exp)
            self.chart.addSeries(series_sales)
            self.chart.addSeries(series_exp)

            # إخفاء التكرار في المفتاح
            for marker in self.chart.legend().markers(area_sales): marker.setVisible(False)
            for marker in self.chart.legend().markers(area_exp): marker.setVisible(False)

            # --- المحاور ---
            # محور X (التاريخ)
            axis_x = QDateTimeAxis()
            axis_x.setTickCount(min(len(pts_sales), 6))
            axis_x.setFormat("dd MMM")
            axis_x.setRange(QDateTime(start_date, QTime(0,0)), QDateTime(end_date, QTime(0,0)))
            axis_x.setLabelsFont(QFont("Segoe UI", 9))
            self.chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)

            # محور Y (القيمة)
            axis_y = QValueAxis()
            axis_y.setRange(0, max_val * 1.2) # زيادة 20% للأعلى
            axis_y.setLabelFormat("%.0f DA")
            axis_y.setLabelsFont(QFont("Segoe UI", 9))
            self.chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)

            # ربط السلاسل بالمحاور
            for s in [series_sales, area_sales, series_exp, area_exp]:
                s.attachAxis(axis_x)
                s.attachAxis(axis_y)

        except Exception as e:
            logging.error(f"Error updating charts: {e}")