from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QAbstractItemView,
    QApplication,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ui.touch_design import (
    apply_touch_input_defaults,
    apply_touch_table_defaults,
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
        self.setMinimumSize(940, 460)
        self._resize_for_screen()
        self._build_ui()

    def _resize_for_screen(self):
        screen = QApplication.primaryScreen()
        if not screen:
            self.resize(1120, 540)
            return
        available = screen.availableGeometry()
        width = min(max(1120, int(available.width() * 0.86)), max(940, available.width() - 40))
        height = min(max(540, int(available.height() * 0.66)), max(460, available.height() - 80))
        self.resize(width, height)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setStyleSheet("""
            QDialog {
                background-color: #ffffff;
            }
            QTableWidget {
                background-color: white;
                alternate-background-color: #f8fafc;
                border: 1px solid #dfe4ea;
                border-radius: 8px;
                gridline-color: #edf1f5;
                color: #1f2d3d;
                font-size: 13px;
            }
            QHeaderView::section {
                background-color: #f6f8fa;
                color: #596275;
                border: none;
                border-bottom: 1px solid #dfe4ea;
                padding: 9px 10px;
                font-size: 12px;
                font-weight: bold;
            }
            QDoubleSpinBox {
                background-color: #ffffff;
                border: 2px solid #8e44ad;
                border-radius: 7px;
                color: #243447;
                font-size: 15px;
                font-weight: bold;
                padding: 7px;
            }
            QDoubleSpinBox:focus {
                border-color: #6c3483;
                background-color: #fbf7fd;
            }
        """)

        avg_purity = self._weighted_source_purity()
        header_frame = QFrame()
        header_frame.setFixedHeight(104)
        header_frame.setStyleSheet(
            "background-color: #243447; border: none;"
        )
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(24, 14, 24, 14)
        header_layout.setSpacing(18)

        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel("Conversion versement poids")
        title.setStyleSheet(
            "color: white; font-size: 20px; font-weight: 900;"
            "border: none; background: transparent;"
        )
        subtitle = QLabel("Poids comptabilise sur le produit")
        subtitle.setStyleSheet(
            "color: #c8d6e5; font-size: 12px;"
            "border: none; background: transparent;"
        )
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        summary = QLabel(
            f"{self.weighted_amount:,.2f} DA  |  {self.weighted_weight:.3f} g"
            + (f"  |  titre moyen {avg_purity:.0f}" if avg_purity > 0 else "")
        )
        summary.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        summary.setStyleSheet(
            "color: white; font-size: 18px; font-weight: 900;"
            "border: none; background: transparent;"
        )
        header_layout.addLayout(title_box)
        header_layout.addStretch()
        header_layout.addWidget(summary)
        layout.addWidget(header_frame)

        content = QFrame()
        content.setStyleSheet("background-color: white; border: none;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(18, 18, 18, 12)
        content_layout.setSpacing(12)

        hint = QLabel("Suggestion calculee selon le titre source et le titre produit.")
        hint.setWordWrap(True)
        hint.setStyleSheet(
            "font-size:12px;color:#596275;padding:8px 10px;"
            "background-color:#f6f8fa;border:1px solid #dfe4ea;border-radius:7px;"
        )
        content_layout.addWidget(hint)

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
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(58)
        apply_touch_table_defaults(self.table)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.verticalHeader().setDefaultSectionSize(62)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 5):
            header_view.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(5, QHeaderView.Stretch)
        content_layout.addWidget(self.table)

        self._populate_rows()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.setStyleSheet("""
            QDialogButtonBox {
                border: none;
                background: transparent;
            }
            QPushButton {
                min-width: 92px;
                min-height: 38px;
                border-radius: 7px;
                font-size: 13px;
                font-weight: bold;
                padding: 0 14px;
            }
            QPushButton:hover {
                border-color: #8e44ad;
            }
        """)
        ok_button = buttons.button(QDialogButtonBox.Ok)
        cancel_button = buttons.button(QDialogButtonBox.Cancel)
        if ok_button:
            ok_button.setText("Valider")
            ok_button.setStyleSheet(
                "background-color: #27ae60; color: white; border: 1px solid #27ae60;"
            )
        if cancel_button:
            cancel_button.setText("Annuler")
            cancel_button.setStyleSheet(
                "background-color: white; color: #596275; border: 1px solid #d0d7de;"
            )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        content_layout.addWidget(buttons, alignment=Qt.AlignRight)
        layout.addWidget(content)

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
            spin.setMinimumWidth(150)
            try:
                apply_touch_input_defaults(spin)
            except (AttributeError, TypeError):
                pass
            numpad_factory = getattr(self, "_numpad_button", None)
            fill_factory = getattr(self, "_row_fill_button", None)
            action_cell = getattr(self, "_spin_action_cell", None)
            if callable(action_cell) and callable(numpad_factory) and callable(fill_factory):
                self.table.setCellWidget(
                    row,
                    5,
                    action_cell(
                        spin,
                        numpad_factory(spin, f"Poids comptabilise {item.get('name') or 'Article'}"),
                        fill_factory(row),
                    ),
                )
            else:
                self.table.setCellWidget(row, 5, spin)
            self._spins[row] = spin
            self.rows.append({
                'item_index': idx,
                'weighted_amount': round(item_weighted_amount, 2),
                'source_weight': round(item_source_weight, 3),
                'product_purity': item_purity,
                'max_product_weight': round(item_weight, 3),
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

    def _open_numpad(self, spinbox, title):
        from ui.tools.virtual_numpad import VirtualNumpad

        pad = VirtualNumpad(
            title,
            mode="direct",
            target_widget=spinbox,
            allow_decimal=True,
            parent=self,
        )
        pad.exec()

    def _spin_action_cell(self, spinbox, numpad_button, fill_button):
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(4, 3, 4, 3)
        layout.setSpacing(5)
        layout.addWidget(spinbox, 1)
        layout.addWidget(numpad_button)
        layout.addWidget(fill_button)
        return container

    @staticmethod
    def _style_compact_button(button):
        button.setFixedHeight(44)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet("""
            QPushButton {
                min-height: 44px;
                max-height: 44px;
                padding: 0;
                border-radius: 6px;
                border: 1px solid #cbd5df;
                background-color: #ffffff;
                color: #243447;
                font-size: 13px;
                font-weight: 800;
            }
            QPushButton:pressed { background-color: #e8eef5; }
        """)

    def _numpad_button(self, spinbox, title):
        button = QPushButton("123")
        button.setToolTip("Pave numerique")
        button.setFixedWidth(52)
        self._style_compact_button(button)
        button.clicked.connect(lambda _checked=False, sb=spinbox, t=title: self._open_numpad(sb, t))
        return button

    def _row_fill_button(self, row):
        button = QPushButton("Tout")
        button.setToolTip("Utiliser tout le poids disponible de cette ligne")
        button.setFixedWidth(58)
        self._style_compact_button(button)
        button.clicked.connect(lambda _checked=False, r=row: self.fill_row_maximum(r))
        return button

    def fill_row_maximum(self, row):
        if row < 0 or row >= len(self.rows):
            return
        max_weight = float(self.rows[row].get("max_product_weight") or 0.0)
        spin = self._spins.get(row)
        if spin:
            spin.setValue(max_weight)
