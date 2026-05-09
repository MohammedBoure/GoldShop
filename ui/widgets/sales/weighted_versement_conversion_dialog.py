from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


class WeightedVersementConversionDialog(QDialog):
    """Manual conversion of weighted free versements to product weight."""

    def __init__(self, items, weighted_amount, weighted_weight, source_entries, parent=None):
        super().__init__(parent)
        self.items = items
        self.weighted_amount = float(weighted_amount or 0)
        self.weighted_weight = float(weighted_weight or 0)
        self.source_entries = source_entries or []
        self.rows = []
        self._spins = {}

        self.setWindowTitle("Conversion versement poids")
        self.resize(900, 420)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        avg_purity = self._weighted_source_purity()
        header = QLabel(
            f"Versements utilises: {self.weighted_amount:,.2f} DA | "
            f"{self.weighted_weight:.3f} g"
            + (f" | titre moyen {avg_purity:.0f}" if avg_purity > 0 else "")
        )
        header.setStyleSheet("font-size:15px;font-weight:bold;color:#2c3e50;")
        layout.addWidget(header)

        hint = QLabel(
            "Verifier le poids comptabilise sur chaque produit. "
            "La suggestion tient compte du titre, mais la valeur finale reste manuelle."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size:12px;color:#7f8c8d;")
        layout.addWidget(hint)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Produit",
            "Montant",
            "Titre produit",
            "Poids source",
            "Suggestion",
            "Poids comptabilise",
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 6):
            header_view.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        layout.addWidget(self.table)

        self._populate_rows()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _populate_rows(self):
        eligible = [
            (idx, item)
            for idx, item in enumerate(self.items)
            if item.get('item_type', 'WEIGHT') == 'WEIGHT'
            and float(item.get('allocated_payment') or 0) > 0
            and float(item.get('cart_sold_weight') or 0) > 0
        ]
        total_allocated = sum(float(item.get('allocated_payment') or 0) for _, item in eligible)
        if total_allocated <= 0:
            return

        remaining_amount = self.weighted_amount
        remaining_source_weight = self.weighted_weight
        avg_source_purity = self._weighted_source_purity()

        for row, (idx, item) in enumerate(eligible):
            alloc_pay = float(item.get('allocated_payment') or 0)
            item_weight = float(item.get('cart_sold_weight') or 0)
            item_purity = self._item_purity(item)

            if row == len(eligible) - 1:
                item_weighted_amount = min(alloc_pay, remaining_amount)
                item_source_weight = min(self.weighted_weight, remaining_source_weight)
            else:
                share = alloc_pay / total_allocated
                item_weighted_amount = min(alloc_pay, self.weighted_amount * share, remaining_amount)
                item_source_weight = min(self.weighted_weight * share, remaining_source_weight)

            remaining_amount = max(0.0, remaining_amount - item_weighted_amount)
            remaining_source_weight = max(0.0, remaining_source_weight - item_source_weight)

            suggested = item_source_weight
            if avg_source_purity > 0 and item_purity > 0:
                suggested = item_source_weight * avg_source_purity / item_purity
            suggested = min(item_weight, suggested)

            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(item.get('name') or 'Article')))
            self.table.setItem(row, 1, self._right_item(f"{item_weighted_amount:,.2f} DA"))
            self.table.setItem(row, 2, self._center_item(f"{item_purity:.0f}" if item_purity else "-"))
            self.table.setItem(row, 3, self._center_item(f"{item_source_weight:.3f} g"))
            self.table.setItem(row, 4, self._center_item(f"{suggested:.3f} g"))

            spin = QDoubleSpinBox()
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setDecimals(3)
            spin.setRange(0.0, item_weight)
            spin.setSingleStep(0.001)
            spin.setValue(round(suggested, 3))
            spin.setSuffix(" g")
            spin.setAlignment(Qt.AlignCenter)
            spin.setFixedWidth(150)
            spin.setStyleSheet(
                "font-size:15px;font-weight:bold;color:#2c3e50;"
                "padding:6px;border:1px solid #bdc3c7;border-radius:6px;"
            )
            self.table.setCellWidget(row, 5, spin)
            self._spins[row] = spin
            self.rows.append({
                'item_index': idx,
                'weighted_amount': round(item_weighted_amount, 2),
                'source_weight': round(item_source_weight, 3),
                'product_purity': item_purity,
            })

    @staticmethod
    def _right_item(text):
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return item

    @staticmethod
    def _center_item(text):
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignCenter)
        return item

    @staticmethod
    def _item_purity(item):
        for key in ('metal_purity', 'purity_value', 'metal_type_purity', 'purity'):
            try:
                purity = float(item.get(key) or 0)
            except (TypeError, ValueError):
                purity = 0.0
            if purity > 0:
                return purity
        return 750.0

    def _weighted_source_purity(self):
        weighted = 0.0
        total_weight = 0.0
        for entry in self.source_entries:
            weight = float(entry.get('source_weight') or 0)
            purity = float(entry.get('source_purity') or 0)
            if weight > 0 and purity > 0:
                weighted += weight * purity
                total_weight += weight
        return weighted / total_weight if total_weight > 0 else 0.0

    def get_conversions(self):
        conversions = []
        for row, data in enumerate(self.rows):
            conversions.append({
                **data,
                'product_weight': round(float(self._spins[row].value()), 3),
            })
        return conversions
