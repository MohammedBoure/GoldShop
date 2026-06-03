from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ui.deferred_loading import defer_initial_load
from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults, apply_touch_table_defaults
from ui.widgets.finance.finance_touch_helpers import wrap_finance_numpad


class MetalPiecesView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.locations = []
        self.weight_currencies = []
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        filter_bar = QFrame()
        filter_bar.setStyleSheet("background-color: #f8f9fa; border: 1px solid #dcdde1; border-radius: 6px;")
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setContentsMargins(10, 6, 10, 6)

        filter_layout.addWidget(QLabel("Emplacement:"))
        self.combo_filter_loc = QComboBox()
        apply_touch_input_defaults(self.combo_filter_loc)
        self.combo_filter_loc.currentIndexChanged.connect(self.refresh_data)
        filter_layout.addWidget(self.combo_filter_loc)

        filter_layout.addWidget(QLabel("Metal:"))
        self.combo_filter_currency = QComboBox()
        apply_touch_input_defaults(self.combo_filter_currency)
        self.combo_filter_currency.currentIndexChanged.connect(self.refresh_data)
        filter_layout.addWidget(self.combo_filter_currency)

        filter_layout.addWidget(QLabel("Etat:"))
        self.combo_status = QComboBox()
        self.combo_status.addItem("Disponibles", "AVAILABLE")
        self.combo_status.addItem("Consommees", "CONSUMED")
        self.combo_status.addItem("Toutes", None)
        apply_touch_input_defaults(self.combo_status)
        self.combo_status.currentIndexChanged.connect(self.refresh_data)
        filter_layout.addWidget(self.combo_status)

        filter_layout.addStretch()
        btn_refresh = QPushButton("Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.clicked.connect(self.refresh_data)
        apply_touch_button_defaults(btn_refresh)
        filter_layout.addWidget(btn_refresh)
        layout.addWidget(filter_bar)

        summary_layout = QHBoxLayout()
        self.lbl_ledger_total = self._summary_label("Solde journal", "---")
        self.lbl_piece_total = self._summary_label("Poids des pieces", "---")
        self.lbl_direct_total = self._summary_label("Poids direct", "---")
        summary_layout.addWidget(self.lbl_ledger_total)
        summary_layout.addWidget(self.lbl_piece_total)
        summary_layout.addWidget(self.lbl_direct_total)
        layout.addLayout(summary_layout)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_table_panel())
        splitter.addWidget(self._build_operations_panel())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        defer_initial_load(self, self.load_reference_data)

    def _summary_label(self, title, value):
        label = QLabel(f"{title}\n{value}")
        label.setAlignment(Qt.AlignCenter)
        label.setMinimumHeight(58)
        label.setStyleSheet(
            "QLabel { background-color: white; border: 1px solid #e1e5ea; "
            "border-radius: 6px; font-size: 13px; font-weight: bold; color: #2c3e50; }"
        )
        return label

    def _build_table_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 8, 0)

        self.table = QTableWidget()
        self.table.setColumnCount(11)
        self.table.setHorizontalHeaderLabels([
            "ID", "Etat", "Emplacement", "Devise", "Brut", "Perte",
            "Net", "Titre", "Confirme", "Date", "Note",
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        apply_touch_table_defaults(self.table)
        layout.addWidget(self.table)
        return panel

    def _build_operations_panel(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        panel = QWidget()
        scroll.setWidget(panel)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(10)

        target_box = QGroupBox("Cible operation")
        target_form = QFormLayout(target_box)
        self.combo_op_loc = QComboBox()
        self.combo_op_currency = QComboBox()
        apply_touch_input_defaults(self.combo_op_loc)
        apply_touch_input_defaults(self.combo_op_currency)
        target_form.addRow("Emplacement:", self.combo_op_loc)
        target_form.addRow("Devise g:", self.combo_op_currency)
        layout.addWidget(target_box)

        self.tabs_operations = QTabWidget()
        self.tabs_operations.addTab(self._build_raw_entry_tab(), "Entree brute")
        self.tabs_operations.addTab(self._build_assay_tab(), "Titrage")
        self.tabs_operations.addTab(self._build_piece_actions_tab(), "Pieces")
        layout.addWidget(self.tabs_operations)

        return scroll

    def _build_raw_entry_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        direct_form = QFormLayout()
        self.spin_entry_direct = self._weight_spin()
        direct_form.addRow("Poids:", wrap_finance_numpad(self, self.spin_entry_direct, "Poids entree"))
        layout.addLayout(direct_form)

        self.txt_entry_note = QTextEdit()
        self.txt_entry_note.setMaximumHeight(60)
        self.txt_entry_note.setPlaceholderText("Note entree brute...")
        apply_touch_input_defaults(self.txt_entry_note)
        layout.addWidget(self.txt_entry_note)

        btn_entry = QPushButton("Enregistrer poids brut")
        btn_entry.setIcon(qta.icon("fa5s.plus", color="white"))
        btn_entry.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold;")
        btn_entry.clicked.connect(self.record_entry)
        apply_touch_button_defaults(btn_entry, primary=True)
        layout.addWidget(btn_entry)
        layout.addStretch()
        return tab

    def _build_assay_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        form = QFormLayout()
        self.combo_assay_result_currency = QComboBox()
        apply_touch_input_defaults(self.combo_assay_result_currency)
        form.addRow("Devise resultat:", self.combo_assay_result_currency)

        self.spin_assay_gross = self._weight_spin()
        self.spin_assay_loss = self._weight_spin()
        self.spin_assay_gross.valueChanged.connect(self._sync_assay_net)
        self.spin_assay_loss.valueChanged.connect(self._sync_assay_net)
        self.spin_assay_purity = QDoubleSpinBox()
        self.spin_assay_purity.setRange(0, 1000)
        self.spin_assay_purity.setDecimals(1)
        self.spin_assay_purity.setSuffix(" /1000")
        self.spin_assay_purity.setValue(750.0)
        apply_touch_input_defaults(self.spin_assay_purity)
        self.lbl_assay_net = QLabel("0.000 g")
        self.lbl_assay_net.setAlignment(Qt.AlignCenter)
        self.lbl_assay_net.setStyleSheet(
            "background-color: #eef7f2; border: 1px solid #b9e2c7; "
            "border-radius: 5px; padding: 8px; font-weight: bold; color: #1e8449;"
        )

        form.addRow("Poids brut:", wrap_finance_numpad(self, self.spin_assay_gross, "Poids brut titrage"))
        form.addRow("Perte fonte:", wrap_finance_numpad(self, self.spin_assay_loss, "Perte fonte"))
        form.addRow("Poids restant:", self.lbl_assay_net)
        form.addRow("Titre:", wrap_finance_numpad(self, self.spin_assay_purity, "Titre apres titrage"))
        layout.addLayout(form)

        self.txt_assay_note = QTextEdit()
        self.txt_assay_note.setMaximumHeight(60)
        self.txt_assay_note.setPlaceholderText("Note titrage...")
        apply_touch_input_defaults(self.txt_assay_note)
        layout.addWidget(self.txt_assay_note)

        btn_assay = QPushButton("Enregistrer titrage")
        btn_assay.setIcon(qta.icon("fa5s.fire", color="white"))
        btn_assay.setStyleSheet("background-color: #d35400; color: white; font-weight: bold;")
        btn_assay.clicked.connect(self.record_assay)
        apply_touch_button_defaults(btn_assay, primary=True)
        layout.addWidget(btn_assay)
        layout.addStretch()
        return tab

    def _build_piece_actions_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        out_box = QGroupBox("Sortie")
        out_layout = QVBoxLayout(out_box)
        btn_out_selected = QPushButton("Sortir pieces selectionnees")
        btn_out_selected.setIcon(qta.icon("fa5s.tasks", color="white"))
        btn_out_selected.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold;")
        btn_out_selected.clicked.connect(self.withdraw_selected_pieces)
        apply_touch_button_defaults(btn_out_selected, danger=True)
        out_layout.addWidget(btn_out_selected)

        self.spin_out_direct = self._weight_spin()
        out_form = QFormLayout()
        out_form.addRow("Poids direct:", wrap_finance_numpad(self, self.spin_out_direct, "Poids sortie"))
        out_layout.addLayout(out_form)
        self.txt_out_note = QTextEdit()
        self.txt_out_note.setMaximumHeight(60)
        self.txt_out_note.setPlaceholderText("Note sortie...")
        apply_touch_input_defaults(self.txt_out_note)
        out_layout.addWidget(self.txt_out_note)

        btn_out_direct = QPushButton("Sortir poids direct")
        btn_out_direct.setIcon(qta.icon("fa5s.minus", color="white"))
        btn_out_direct.setStyleSheet("background-color: #8e44ad; color: white; font-weight: bold;")
        btn_out_direct.clicked.connect(self.withdraw_direct_weight)
        apply_touch_button_defaults(btn_out_direct, danger=True)
        out_layout.addWidget(btn_out_direct)
        layout.addWidget(out_box)

        transfer_box = QGroupBox("Transfert pieces")
        transfer_layout = QVBoxLayout(transfer_box)
        transfer_form = QFormLayout()
        self.combo_transfer_to = QComboBox()
        apply_touch_input_defaults(self.combo_transfer_to)
        transfer_form.addRow("Destination:", self.combo_transfer_to)
        transfer_layout.addLayout(transfer_form)

        self.txt_transfer_note = QTextEdit()
        self.txt_transfer_note.setMaximumHeight(60)
        self.txt_transfer_note.setPlaceholderText("Note transfert...")
        apply_touch_input_defaults(self.txt_transfer_note)
        transfer_layout.addWidget(self.txt_transfer_note)

        btn_transfer_selected = QPushButton("Transferer pieces selectionnees")
        btn_transfer_selected.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer_selected.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold;")
        btn_transfer_selected.clicked.connect(self.transfer_selected_pieces)
        apply_touch_button_defaults(btn_transfer_selected, primary=True)
        transfer_layout.addWidget(btn_transfer_selected)
        layout.addWidget(transfer_box)

        layout.addStretch()
        return tab

    def _weight_spin(self):
        spin = QDoubleSpinBox()
        spin.setRange(0, 9999999)
        spin.setDecimals(3)
        spin.setSuffix(" g")
        spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
        apply_touch_input_defaults(spin)
        return spin

    def _is_weight_currency(self, currency):
        code = str(currency.get("code") or "").strip().upper()
        symbol = str(currency.get("symbol") or "").strip().lower()
        return symbol == "g" or code in {"OR", "ARG", "OC"}

    def load_reference_data(self):
        self.locations = self.manager.treasury.get_all_locations(only_active=True)
        self.weight_currencies = [
            currency for currency in self.manager.currencies.get_all_currencies()
            if self._is_weight_currency(currency)
        ]

        self._fill_location_combo(self.combo_filter_loc, include_all=True)
        self._fill_location_combo(self.combo_op_loc, include_all=False)
        self._fill_location_combo(self.combo_transfer_to, include_all=False)
        self._fill_currency_combo(self.combo_filter_currency, include_all=True)
        self._fill_currency_combo(self.combo_op_currency, include_all=False)
        self._fill_currency_combo(self.combo_assay_result_currency, include_all=False)
        self.refresh_data()

    def _fill_location_combo(self, combo, include_all):
        combo.blockSignals(True)
        combo.clear()
        if include_all:
            combo.addItem("Tous", None)
        for location in self.locations:
            combo.addItem(location.get("name", f"Loc {location.get('id')}"), location.get("id"))
        combo.blockSignals(False)

    def _fill_currency_combo(self, combo, include_all):
        combo.blockSignals(True)
        combo.clear()
        if include_all:
            combo.addItem("Toutes", None)
        for currency in self.weight_currencies:
            combo.addItem(currency.get("code", "-"), currency)
        combo.blockSignals(False)

    def refresh_data(self):
        if not hasattr(self, "table"):
            return
        location_id = self.combo_filter_loc.currentData()
        currency = self.combo_filter_currency.currentData()
        currency_id = currency.get("id") if isinstance(currency, dict) else None
        status = self.combo_status.currentData()

        if hasattr(self.manager.treasury_metals, "get_metals"):
            rows = self.manager.treasury_metals.get_metals(location_id, currency_id, status)
        else:
            rows = self.manager.treasury_metals.get_available_metals(location_id, currency_id)
        self._populate_table(rows)
        self._refresh_summary(location_id, currency_id, rows)

    load_data = refresh_data

    def _populate_table(self, rows):
        self.table.setRowCount(0)
        for row_data in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            id_item = QTableWidgetItem(str(row_data.get("id", "")))
            id_item.setData(Qt.UserRole, row_data)
            self.table.setItem(row, 0, id_item)

            status = str(row_data.get("status") or "")
            status_item = QTableWidgetItem(status)
            status_item.setForeground(QColor("#27ae60") if status == "AVAILABLE" else QColor("#c0392b"))
            self.table.setItem(row, 1, status_item)
            self.table.setItem(row, 2, QTableWidgetItem(str(row_data.get("location_name", ""))))
            self.table.setItem(row, 3, QTableWidgetItem(str(row_data.get("currency_code", ""))))
            self.table.setItem(row, 4, self._number_item(row_data.get("gross_weight")))
            self.table.setItem(row, 5, self._number_item(row_data.get("loss_weight")))
            self.table.setItem(row, 6, self._number_item(row_data.get("net_weight")))
            self.table.setItem(row, 7, self._number_item(row_data.get("purity"), decimals=1, suffix=" /1000"))
            confirmed = "Oui" if bool(row_data.get("is_assayed")) else "Non"
            self.table.setItem(row, 8, QTableWidgetItem(confirmed))
            self.table.setItem(row, 9, QTableWidgetItem(str(row_data.get("added_at", ""))[:16]))
            note = str(row_data.get("description") or "")
            note_item = QTableWidgetItem(note)
            note_item.setToolTip(note)
            self.table.setItem(row, 10, note_item)
        self.table.resizeColumnsToContents()

    def _number_item(self, value, decimals=3, suffix=" g"):
        number = float(value or 0)
        item = QTableWidgetItem(f"{number:,.{decimals}f}{suffix}")
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if decimals == 3:
            item.setFont(QFont("Arial", 10, QFont.Bold))
        return item

    def _refresh_summary(self, location_id, currency_id, visible_rows):
        available_piece_weight = sum(
            float(row.get("net_weight") or 0)
            for row in visible_rows
            if str(row.get("status") or "") == "AVAILABLE"
        )
        self.lbl_piece_total.setText(f"Poids des pieces\n{available_piece_weight:,.3f} g")

        if not location_id or not currency_id:
            self.lbl_ledger_total.setText("Solde journal\n---")
            self.lbl_direct_total.setText("Poids direct\n---")
            return

        ledger_balance = self.manager.cash_box.get_balance(location_id=location_id, currency_id=currency_id)
        direct_balance = float(ledger_balance or 0) - available_piece_weight
        self.lbl_ledger_total.setText(f"Solde journal\n{float(ledger_balance or 0):,.3f} g")
        self.lbl_direct_total.setText(f"Poids direct\n{direct_balance:,.3f} g")

    def _sync_assay_net(self):
        if not hasattr(self, "lbl_assay_net"):
            return
        gross = float(self.spin_assay_gross.value() or 0)
        loss = float(self.spin_assay_loss.value() or 0)
        net = max(0.0, gross - loss)
        self.lbl_assay_net.setText(f"{net:,.3f} g")

    def _operation_location_currency(self):
        location_id = self.combo_op_loc.currentData()
        currency = self.combo_op_currency.currentData()
        currency_id = currency.get("id") if isinstance(currency, dict) else None
        if not location_id or not currency_id:
            QMessageBox.warning(self, "Erreur", "Choisissez un emplacement et une devise en grammes.")
            return None, None, None
        return location_id, currency_id, currency

    def record_entry(self):
        location_id, currency_id, _currency = self._operation_location_currency()
        if not location_id:
            return
        note = self.txt_entry_note.toPlainText().strip()

        weight = float(self.spin_entry_direct.value() or 0)
        if weight <= 0:
            QMessageBox.warning(self, "Erreur", "Le poids doit etre superieur a zero.")
            return
        desc = f"Entree poids brut direct {weight:.3f}g"
        if note:
            desc = f"{desc} | {note}"
        trans_id = self.manager.cash_box.add_transaction(
            location_id=location_id,
            currency_id=currency_id,
            amount=weight,
            transaction_type="DEPOSIT",
            description=desc,
        )
        if not trans_id:
            QMessageBox.warning(self, "Erreur", "La transaction de caisse n'a pas ete enregistree.")
            return
        self.spin_entry_direct.setValue(0)
        self.refresh_data()

    def record_assay(self):
        location_id, source_currency_id, _source_currency = self._operation_location_currency()
        if not location_id:
            return
        result_currency = self.combo_assay_result_currency.currentData()
        result_currency_id = result_currency.get("id") if isinstance(result_currency, dict) else None
        if not result_currency_id:
            QMessageBox.warning(self, "Erreur", "Choisissez la devise du resultat.")
            return

        gross = float(self.spin_assay_gross.value() or 0)
        loss = float(self.spin_assay_loss.value() or 0)
        purity = float(self.spin_assay_purity.value() or 0)
        if gross <= 0 or loss < 0 or loss >= gross:
            QMessageBox.warning(self, "Erreur", "Verifiez le poids brut et la perte.")
            return
        if purity <= 0:
            QMessageBox.warning(self, "Erreur", "Le titre apres titrage est obligatoire.")
            return

        note = self.txt_assay_note.toPlainText().strip()
        ok, message, _metal_id = self.manager.treasury.assay_direct_metal_with_ledger(
            location_id=location_id,
            source_currency_id=source_currency_id,
            result_currency_id=result_currency_id,
            gross_weight=gross,
            loss_weight=loss,
            purity=purity,
            description=note,
        )
        if not ok:
            QMessageBox.warning(self, "Erreur", message)
            return
        self.spin_assay_gross.setValue(0)
        self.spin_assay_loss.setValue(0)
        self.refresh_data()

    def withdraw_selected_pieces(self):
        location_id, currency_id, _currency = self._operation_location_currency()
        if not location_id:
            return
        pieces = self._selected_piece_rows()
        if not pieces:
            QMessageBox.warning(self, "Erreur", "Selectionnez au moins une piece disponible.")
            return
        invalid = [
            piece for piece in pieces
            if piece.get("location_id") != location_id
            or piece.get("currency_id") != currency_id
            or str(piece.get("status") or "") != "AVAILABLE"
        ]
        if invalid:
            QMessageBox.warning(self, "Erreur", "La selection doit correspondre a l'emplacement, la devise et l'etat disponible.")
            return
        note = self.txt_out_note.toPlainText().strip()
        ids = [piece.get("id") for piece in pieces]
        ok, message = self.manager.treasury.withdraw_treasury_metals_with_ledger(
            location_id=location_id,
            currency_id=currency_id,
            metal_ids=ids,
            description=note,
        )
        if not ok:
            QMessageBox.warning(self, "Erreur", message)
            return
        self.refresh_data()

    def transfer_selected_pieces(self):
        source_id, currency_id, currency = self._operation_location_currency()
        if not source_id:
            return
        destination_id = self.combo_transfer_to.currentData()
        if not destination_id:
            QMessageBox.warning(self, "Erreur", "Choisissez une destination.")
            return
        if destination_id == source_id:
            QMessageBox.warning(self, "Erreur", "La source et la destination doivent etre differentes.")
            return
        pieces = self._selected_piece_rows()
        if not pieces:
            QMessageBox.warning(self, "Erreur", "Selectionnez au moins une piece disponible.")
            return
        invalid = [
            piece for piece in pieces
            if piece.get("location_id") != source_id
            or piece.get("currency_id") != currency_id
            or str(piece.get("status") or "") != "AVAILABLE"
        ]
        if invalid:
            QMessageBox.warning(self, "Erreur", "La selection doit correspondre a la source, la devise et l'etat disponible.")
            return

        ids = [piece.get("id") for piece in pieces]
        total_weight = sum(float(piece.get("net_weight") or 0) for piece in pieces)
        note = self.txt_transfer_note.toPlainText().strip()
        final_list = [{
            "from_id": source_id,
            "to_id": destination_id,
            "currency_id": currency_id,
            "amount": total_weight,
            "currency_code": currency.get("code"),
            "movement_kind": "PIECES",
            "metal_ids": ids,
        }]
        ok, message = self.manager.treasury.process_batch_transfer(final_list, 1, note)
        if not ok:
            QMessageBox.warning(self, "Erreur", message)
            return
        self.refresh_data()

    def withdraw_direct_weight(self):
        location_id, currency_id, _currency = self._operation_location_currency()
        if not location_id:
            return
        weight = float(self.spin_out_direct.value() or 0)
        if weight <= 0:
            QMessageBox.warning(self, "Erreur", "Le poids doit etre superieur a zero.")
            return
        note = self.txt_out_note.toPlainText().strip()
        desc = f"Sortie poids direct {weight:.3f}g"
        if note:
            desc = f"{desc} | {note}"
        trans_id = self.manager.cash_box.add_transaction(
            location_id=location_id,
            currency_id=currency_id,
            amount=-abs(weight),
            transaction_type="WITHDRAWAL",
            description=desc,
        )
        if not trans_id:
            QMessageBox.warning(self, "Erreur", "La transaction de caisse n'a pas ete enregistree.")
            return
        self.spin_out_direct.setValue(0)
        self.refresh_data()

    def _selected_piece_rows(self):
        selected_rows = sorted({index.row() for index in self.table.selectedIndexes()})
        pieces = []
        for row in selected_rows:
            item = self.table.item(row, 0)
            if item:
                pieces.append(item.data(Qt.UserRole))
        return [piece for piece in pieces if piece]
