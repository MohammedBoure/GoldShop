from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QListWidget, QPushButton, QVBoxLayout, QWidget

from db.repositories import comprehensive_stats
from ui.widgets import Card, format_money, make_title


class DashboardView(QWidget):
    def __init__(self):
        super().__init__()
        self.cards = {}
        layout = QVBoxLayout(self)
        header = make_title("???? ??????")
        refresh = QPushButton("?????")
        refresh.setObjectName("PrimaryButton")
        refresh.clicked.connect(self.refresh)
        grid = QGridLayout()
        specs = [
            ("sales_total", "?????? ????????"), ("payments_total", "?????????"),
            ("remaining_total", "?????? ????????"), ("sales_count", "??? ????????"),
            ("products_count", "??? ????????"), ("low_stock_count", "????? ?????"),
            ("clients_count", "??? ???????"), ("purchase_capital", "??? ????? ????"),
            ("sell_capital", "??? ????? ???"),
        ]
        for i, (key, title) in enumerate(specs):
            card = Card(title, "0")
            self.cards[key] = card
            grid.addWidget(card, i // 3, i % 3)
        self.top_products = QListWidget()
        self.top_clients = QListWidget()
        grid.addWidget(Card("???? ????????", ""), 3, 0)
        grid.addWidget(self.top_products, 4, 0)
        grid.addWidget(Card("???? ???????", ""), 3, 1)
        grid.addWidget(self.top_clients, 4, 1)
        layout.addWidget(header)
        layout.addWidget(refresh)
        layout.addLayout(grid)
        self.refresh()

    def refresh(self):
        stats = comprehensive_stats()
        for key, card in self.cards.items():
            value = stats.get(key, 0)
            card.set_value(format_money(value) if "total" in key or "capital" in key else str(value))
        self.top_products.clear()
        for p in stats.get("top_products", []):
            self.top_products.addItem(f"{p['name']} - {p['total_sold']}")
        self.top_clients.clear()
        for c in stats.get("top_clients", []):
            self.top_clients.addItem(f"{c['name']} - {format_money(c['total_spent'])}")
