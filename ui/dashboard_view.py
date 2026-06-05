from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from db.repositories import dashboard_stats
from ui.widgets import Card, format_money, format_qty, make_title


class ChartCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.figure = Figure(figsize=(5, 3), dpi=100)
        self.figure.patch.set_alpha(0)
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        layout.addWidget(title_label)
        layout.addWidget(self.canvas, 1)

    def axis(self):
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.set_facecolor("none")
        return ax

    def redraw(self) -> None:
        self.figure.tight_layout(pad=1.2)
        self.canvas.draw_idle()


class ListCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.list_widget = QListWidget()
        self.list_widget.setObjectName("DashboardList")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        layout.addWidget(title_label)
        layout.addWidget(self.list_widget)

    def fill(self, lines: list[str]) -> None:
        self.list_widget.clear()
        if not lines:
            self.list_widget.addItem("لا توجد بيانات")
            return
        for line in lines:
            self.list_widget.addItem(line)


class DashboardView(QWidget):
    ranges = {
        "today": "اليوم",
        "week": "آخر أسبوع",
        "month": "آخر شهر",
        "year": "آخر سنة",
        "all": "كل البيانات",
        "custom": "تاريخ مخصص",
    }

    def __init__(self):
        super().__init__()
        self.setLayoutDirection(Qt.RightToLeft)
        self.current_range = "all"
        self.cards: dict[str, Card] = {}
        self.range_buttons: dict[str, QPushButton] = {}

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(24, 20, 24, 24)
        page_layout.setSpacing(16)

        header = QHBoxLayout()
        header.addWidget(make_title("لوحة الإحصائيات"))
        header.addStretch(1)
        refresh = QPushButton("تحديث")
        refresh.setObjectName("PrimaryButton")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        page_layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(16)
        scroll.setWidget(content)
        page_layout.addWidget(scroll, 1)

        content_layout.addWidget(self._build_filter_card())
        content_layout.addLayout(self._build_cards())
        content_layout.addLayout(self._build_charts())
        content_layout.addLayout(self._build_lists())
        content_layout.addStretch(1)

        self._set_range("all")

    def _build_filter_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        buttons_row = QHBoxLayout()
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        for key, title in self.ranges.items():
            button = QPushButton(title)
            button.setCheckable(True)
            button.setObjectName("FilterButton")
            button.clicked.connect(lambda _=False, value=key: self._set_range(value))
            self.button_group.addButton(button)
            self.range_buttons[key] = button
            buttons_row.addWidget(button)
        buttons_row.addStretch(1)
        layout.addLayout(buttons_row)

        dates_row = QHBoxLayout()
        dates_row.addWidget(QLabel("من تاريخ"))
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDisplayFormat("yyyy-MM-dd")
        self.start_date.dateChanged.connect(self._custom_date_changed)
        dates_row.addWidget(self.start_date)
        dates_row.addWidget(QLabel("إلى تاريخ"))
        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDisplayFormat("yyyy-MM-dd")
        self.end_date.dateChanged.connect(self._custom_date_changed)
        dates_row.addWidget(self.end_date)
        apply_button = QPushButton("عرض الإحصائيات")
        apply_button.setObjectName("PrimaryButton")
        apply_button.clicked.connect(self._apply_custom_range)
        dates_row.addWidget(apply_button)
        dates_row.addStretch(1)
        layout.addLayout(dates_row)
        return frame

    def _build_cards(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(14)
        specs = [
            ("sales_count", "إجمالي المبيعات", False),
            ("revenue_total", "الإيرادات", True),
            ("remaining_total", "الديون المتبقية", True),
            ("payments_total", "الدفعات", True),
            ("products_count", "عدد المنتجات", False),
            ("low_stock_count", "منخفضة المخزون", False),
            ("clients_count", "عدد الزبائن", False),
            ("purchase_capital", "رأس المال بسعر الشراء", True),
            ("sell_capital", "رأس المال بسعر البيع", True),
        ]
        for index, (key, title, _is_money) in enumerate(specs):
            card = Card(title, "0")
            self.cards[key] = card
            grid.addWidget(card, index // 3, index % 3)
        return grid

    def _build_charts(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(14)
        self.financial_chart = ChartCard("المبيعات / الدفعات / الديون")
        self.products_chart = ChartCard("أفضل المنتجات")
        self.trend_chart = ChartCard("اتجاه الإيراد اليومي")
        grid.addWidget(self.financial_chart, 0, 0)
        grid.addWidget(self.products_chart, 0, 1)
        grid.addWidget(self.trend_chart, 1, 0, 1, 2)
        return grid

    def _build_lists(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(14)
        self.top_products_list = ListCard("المنتجات الأكثر مبيعاً")
        self.unsold_products_list = ListCard("المنتجات غير المباعة")
        self.top_clients_list = ListCard("الزبائن الأعلى إنفاقاً")
        self.debt_clients_list = ListCard("الزبائن عليهم ديون")
        grid.addWidget(self.top_products_list, 0, 0)
        grid.addWidget(self.unsold_products_list, 0, 1)
        grid.addWidget(self.top_clients_list, 1, 0)
        grid.addWidget(self.debt_clients_list, 1, 1)
        return grid

    def _set_range(self, range_key: str) -> None:
        self.current_range = range_key
        if range_key in self.range_buttons:
            self.range_buttons[range_key].setChecked(True)
        today = date.today()
        start: date | None = None
        end: date | None = today
        if range_key == "today":
            start = today
        elif range_key == "week":
            start = today - timedelta(days=7)
        elif range_key == "month":
            start = today - timedelta(days=30)
        elif range_key == "year":
            start = today - timedelta(days=365)
        elif range_key == "all":
            start = None
            end = None
        elif range_key == "custom":
            self.refresh()
            return

        self._set_date_edit(self.start_date, start or today)
        self._set_date_edit(self.end_date, end or today)
        self.refresh()

    def _set_date_edit(self, widget: QDateEdit, value: date) -> None:
        widget.blockSignals(True)
        widget.setDate(QDate(value.year, value.month, value.day))
        widget.blockSignals(False)

    def _custom_date_changed(self) -> None:
        if self.current_range != "custom":
            self.current_range = "custom"
            self.range_buttons["custom"].setChecked(True)

    def _apply_custom_range(self) -> None:
        self.current_range = "custom"
        self.range_buttons["custom"].setChecked(True)
        self.refresh()

    def _dates(self) -> tuple[str, str]:
        if self.current_range == "all":
            return "", ""
        return self.start_date.date().toString("yyyy-MM-dd"), self.end_date.date().toString("yyyy-MM-dd")

    def refresh(self) -> None:
        start, end = self._dates()
        stats = dashboard_stats(start, end)
        money_keys = {"revenue_total", "remaining_total", "payments_total", "purchase_capital", "sell_capital"}
        for key, card in self.cards.items():
            value = stats.get(key, 0)
            card.set_value(format_money(value) if key in money_keys else str(int(float(value or 0))))
        self._fill_lists(stats)
        self._draw_charts(stats)

    def _fill_lists(self, stats: dict[str, Any]) -> None:
        self.top_products_list.fill([
            f"{row['name']} - {format_qty(row.get('total_quantity'))} {row.get('unit') or ''} - {format_money(row.get('total_revenue'))} دج"
            for row in stats.get("top_products", [])
        ])
        self.unsold_products_list.fill([
            f"{row['name']} - المخزون {format_qty(row.get('stock_quantity'))} {row.get('unit') or ''}"
            for row in stats.get("unsold_products", [])
        ])
        self.top_clients_list.fill([
            f"{row['name']} - {format_money(row.get('total_spent'))} دج"
            for row in stats.get("top_clients", [])
        ])
        self.debt_clients_list.fill([
            f"{row['name']} - {format_money(row.get('total_remaining'))} دج"
            for row in stats.get("clients_with_debt", [])
        ])

    def _draw_charts(self, stats: dict[str, Any]) -> None:
        self._draw_financial_chart(stats)
        self._draw_products_chart(stats)
        self._draw_trend_chart(stats)

    def _style_axis(self, ax) -> None:
        ax.tick_params(axis="x", labelsize=8, colors="#64748b")
        ax.tick_params(axis="y", labelsize=8, colors="#64748b")
        ax.grid(axis="y", color="#e5e7eb", linewidth=0.8)
        for spine in ax.spines.values():
            spine.set_visible(False)

    def _draw_financial_chart(self, stats: dict[str, Any]) -> None:
        ax = self.financial_chart.axis()
        labels = ["الإيرادات", "الدفعات", "الديون"]
        values = [stats.get("revenue_total", 0), stats.get("payments_total", 0), stats.get("remaining_total", 0)]
        ax.bar(labels, values, color=["#2563eb", "#16a34a", "#dc2626"])
        ax.set_ylabel("دج", color="#64748b")
        self._style_axis(ax)
        self.financial_chart.redraw()

    def _draw_products_chart(self, stats: dict[str, Any]) -> None:
        ax = self.products_chart.axis()
        products = stats.get("top_products", [])[:6]
        labels = [row.get("name", "") for row in products]
        values = [float(row.get("total_quantity") or 0) for row in products]
        if values:
            ax.barh(labels[::-1], values[::-1], color="#4f46e5")
        else:
            ax.text(0.5, 0.5, "لا توجد بيانات", ha="center", va="center", transform=ax.transAxes, color="#64748b")
        ax.set_xlabel("الكمية", color="#64748b")
        self._style_axis(ax)
        self.products_chart.redraw()

    def _draw_trend_chart(self, stats: dict[str, Any]) -> None:
        ax = self.trend_chart.axis()
        trend = stats.get("revenue_trend", [])
        labels = [str(row.get("date")) for row in trend]
        values = [float(row.get("daily_revenue") or 0) for row in trend]
        if values:
            x_values = list(range(len(values)))
            ax.plot(x_values, values, color="#2563eb", linewidth=2.2, marker="o", markersize=3)
            ax.fill_between(x_values, values, color="#2563eb", alpha=0.12)
            step = max(1, len(labels) // 8)
            ax.set_xticks(x_values[::step])
            ax.set_xticklabels(labels[::step], rotation=25, ha="right")
        else:
            ax.text(0.5, 0.5, "لا توجد بيانات", ha="center", va="center", transform=ax.transAxes, color="#64748b")
        ax.set_ylabel("دج", color="#64748b")
        self._style_axis(ax)
        self.trend_chart.redraw()
