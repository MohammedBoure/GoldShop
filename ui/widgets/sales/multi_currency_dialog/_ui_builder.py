# ui/widgets/sales/_ui_builder.py
"""
مسؤول عن بناء عناصر الواجهة الخاصة بـ MultiCurrencyPaymentDialog.
كل دالة تُنشئ QWidget/QFrame وتُعيده، ولا تحمل أي حالة تطبيق.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QHeaderView,
    QPushButton, QLabel, QFrame, QAbstractSpinBox, QDoubleSpinBox,
    QSizePolicy,
)
from PySide6.QtCore import Qt

from ui.touch_design import apply_touch_button_defaults, apply_touch_input_defaults


class PaymentUiBuilder:
    """
    مصنع عناصر الواجهة — يُستدعى من `MultiCurrencyPaymentDialog.init_ui()`.
    يستقبل مرجعاً للنافذة الأصل لربط الإشارات (signals).
    """

    def __init__(self, dialog):
        self.dialog = dialog  # مرجع لـ MultiCurrencyPaymentDialog

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------

    def build_header_frame(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setFixedHeight(86)
        frame.setStyleSheet("background-color: #243447;")

        h_layout = QHBoxLayout(frame)
        h_layout.setContentsMargins(24, 8, 24, 8)

        lbl_title = QLabel("TOTAL À PAYER")
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold;")

        right_vbox = QVBoxLayout()
        right_vbox.setSpacing(5)

        d.lbl_target = QLabel(
            f"{d.net_to_pay_base:,.2f} <span style='font-size:20px; color:#bdc3c7;'>DZD</span>"
        )
        d.lbl_target.setStyleSheet(
            "color: white; font-size: 36px; font-weight: 900; border: none;"
        )
        d.lbl_target.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        d.lbl_target.setTextFormat(Qt.RichText)

        d.lbl_weight_info = QLabel("")
        d.lbl_weight_info.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        right_vbox.addWidget(d.lbl_target)
        right_vbox.addWidget(d.lbl_weight_info)

        h_layout.addWidget(lbl_title, alignment=Qt.AlignTop)
        h_layout.addStretch()
        h_layout.addLayout(right_vbox)
        return frame

    def build_summary_strip(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setFixedHeight(72)
        frame.setStyleSheet(
            "QFrame { background-color: #f6f8fa; border-bottom: 1px solid #dfe4ea; }"
            "QLabel { border: none; background: transparent; }"
        )

        layout = QHBoxLayout(frame)
        layout.setContentsMargins(20, 8, 20, 8)
        layout.setSpacing(14)

        def add_metric(title, attr_name, color="#2c3e50"):
            box = QWidget()
            vbox = QVBoxLayout(box)
            vbox.setContentsMargins(0, 0, 0, 0)
            vbox.setSpacing(3)

            title_lbl = QLabel(title)
            title_lbl.setStyleSheet("color: #7f8c8d; font-size: 11px; font-weight: bold;")
            value_lbl = QLabel("0.00 DA")
            value_lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            value_lbl.setStyleSheet(f"color: {color}; font-size: 17px; font-weight: 900;")

            setattr(d, attr_name, value_lbl)
            vbox.addWidget(title_lbl)
            vbox.addWidget(value_lbl)
            layout.addWidget(box, 1)

        add_metric("A PAYER", "lbl_summary_due")
        add_metric("CAISSE", "lbl_summary_cash", "#2980b9")
        add_metric("SOLDE CLIENT", "lbl_summary_wallet", "#27ae60")
        add_metric("RESTE / RENDU", "lbl_summary_remaining", "#c0392b")
        add_metric("SOLDE POIDS", "lbl_summary_weight", "#8e44ad")

        return frame

    def build_decision_panel(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setFixedHeight(82)
        frame.setStyleSheet(
            "QFrame { background-color: #ffffff; border-bottom: 1px solid #dfe4ea; }"
            "QLabel { border: none; background: transparent; }"
        )

        layout = QHBoxLayout(frame)
        layout.setContentsMargins(20, 8, 20, 8)
        layout.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(4)
        lbl_result = QLabel("RESULTAT")
        lbl_result.setStyleSheet("color: #7f8c8d; font-size: 11px; font-weight: bold;")
        d.lbl_decision_title = QLabel("Calcul...")
        d.lbl_decision_title.setStyleSheet(
            "color: #2c3e50; font-size: 21px; font-weight: 900;"
        )
        d.lbl_decision_detail = QLabel("")
        d.lbl_decision_detail.setStyleSheet("color: #596275; font-size: 13px;")
        d.lbl_decision_detail.setWordWrap(True)
        left.addWidget(lbl_result)
        left.addWidget(d.lbl_decision_title)
        left.addWidget(d.lbl_decision_detail)

        right = QVBoxLayout()
        right.setSpacing(4)
        lbl_sources = QLabel("SOURCES")
        lbl_sources.setStyleSheet("color: #7f8c8d; font-size: 11px; font-weight: bold;")
        d.lbl_payment_sources = QLabel("Caisse: 0.00 DA")
        d.lbl_payment_sources.setStyleSheet(
            "color: #243447; font-size: 15px; font-weight: bold;"
        )
        d.lbl_payment_sources.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        d.lbl_payment_sources.setWordWrap(True)
        d.lbl_payment_result = QLabel("")
        d.lbl_payment_result.setStyleSheet("color: #596275; font-size: 12px;")
        d.lbl_payment_result.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        d.lbl_payment_result.setWordWrap(True)
        right.addWidget(lbl_sources)
        right.addWidget(d.lbl_payment_sources)
        right.addWidget(d.lbl_payment_result)

        layout.addLayout(left, 3)
        layout.addStretch(1)
        layout.addLayout(right, 4)
        return frame

    def _numpad_button(self, spinbox, title):
        d = self.dialog
        button = QPushButton("123")
        button.setToolTip("Pave numerique")
        button.setFixedWidth(54)
        apply_touch_button_defaults(button)
        button.clicked.connect(
            lambda _checked=False, sb=spinbox, t=title: d.open_numpad_for_spinbox(sb, t)
        )
        return button

    # ------------------------------------------------------------------
    # Currencies table
    # ------------------------------------------------------------------

    def build_currencies_table(self) -> QTableWidget:
        d = self.dialog
        table = QTableWidget(len(d.currencies), 5)
        table.setHorizontalHeaderLabels(["DEVISE", "TAUX", "MONTANT ENCAISSE", "", "CONTRE-VALEUR"])
        table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        table.setMinimumHeight(220)

        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        table.setColumnWidth(2, 230)

        table.verticalHeader().setDefaultSectionSize(58)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        table.setFocusPolicy(Qt.NoFocus)

        for i, curr in enumerate(d.currencies):
            # --- Devise label ---
            lbl_code = QLabel(curr['code'])
            lbl_code.setAlignment(Qt.AlignCenter)
            lbl_code.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
            table.setCellWidget(i, 0, lbl_code)

            # --- Rate spinbox ---
            spin_rate = QDoubleSpinBox()
            spin_rate.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_rate.setRange(0.0001, 1_000_000)
            spin_rate.setDecimals(2)
            spin_rate.setValue(float(curr.get('exchange_rate') or 1.0))
            spin_rate.setAlignment(Qt.AlignCenter)
            spin_rate.setFixedWidth(80)
            spin_rate.setMinimumHeight(42)
            apply_touch_input_defaults(spin_rate)

            is_base = curr.get('is_base') or curr['code'] == 'DZD'
            if is_base:
                spin_rate.setEnabled(False)
                spin_rate.setStyleSheet(
                    "color: #bdc3c7; background: transparent; border: none;"
                )
            else:
                spin_rate.setStyleSheet(
                    "color: #7f8c8d; background: transparent; border: 1px solid #eee;"
                )

            spin_rate.valueChanged.connect(d.calculate_current_state)

            rate_cont = QWidget()
            rl = QHBoxLayout(rate_cont)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            rl.setAlignment(Qt.AlignCenter)
            rl.addWidget(spin_rate)
            if not is_base:
                rl.addWidget(self._numpad_button(spin_rate, f"Taux {curr['code']}"))
            table.setCellWidget(i, 1, rate_cont)

            # --- Amount spinbox ---
            spin_amount = QDoubleSpinBox()
            spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_amount.setRange(0, 999_999_999)
            spin_amount.setDecimals(3)
            spin_amount.setAlignment(Qt.AlignCenter)
            spin_amount.setMinimumHeight(46)
            apply_touch_input_defaults(spin_amount)
            spin_amount.setStyleSheet("""
                QDoubleSpinBox {
                    font-size: 18px; font-weight: bold; color: #2c3e50;
                    border: 2px solid #e0e0e0; border-radius: 10px; padding: 5px;
                }
                QDoubleSpinBox:focus { border: 2px solid #3498db; }
            """)

            if is_base:
                spin_amount.setValue(d.net_to_pay_base)

            spin_amount.valueChanged.connect(d.calculate_current_state)
            table.setCellWidget(i, 2, spin_amount)

            # --- Solder button ---
            btn_solder = QPushButton("Solder")
            btn_solder.setToolTip("Solder avec cette devise")
            btn_solder.setCursor(Qt.PointingHandCursor)
            btn_solder.setFixedSize(76, 40)
            btn_solder.setStyleSheet("""
                QPushButton {
                    background-color: #f1f2f6; color: #3498db;
                    border-radius: 8px; font-weight: bold; font-size: 13px;
                }
                QPushButton:hover { background-color: #3498db; color: white; }
            """)
            btn_solder.clicked.connect(lambda checked=False, row=i: d.solder_row(row))

            btn_cont = QWidget()
            bl = QHBoxLayout(btn_cont)
            bl.setAlignment(Qt.AlignCenter)
            bl.setSpacing(6)
            bl.addWidget(self._numpad_button(spin_amount, f"Montant {curr['code']}"))
            bl.addWidget(btn_solder)
            table.setCellWidget(i, 3, btn_cont)

            # --- Equivalent label ---
            lbl_equiv = QLabel("0.00")
            lbl_equiv.setAlignment(Qt.AlignCenter)
            lbl_equiv.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold;")
            table.setCellWidget(i, 4, lbl_equiv)

        return table

    # ------------------------------------------------------------------
    # Wallet section (optional)
    # ------------------------------------------------------------------

    def build_wallet_section(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setStyleSheet(
            "background-color: #eafaf1; border: 1px solid #2ecc71;"
            "border-radius: 8px; margin-top: 10px;"
        )
        w_lay = QHBoxLayout(frame)
        w_lay.setContentsMargins(15, 10, 15, 10)

        lbl_icon = QLabel("💰")
        lbl_icon.setStyleSheet("font-size: 24px; border: none; background: transparent;")

        weight_text = (
            f"<br><span style='font-size:13px;color:#2980b9;'>"
            f"Poids disponible: <b>{d.wallet_weight_balance:.3f} g</b></span>"
            if getattr(d, 'wallet_weight_balance', 0.0) > 0.0005 else ""
        )
        lbl_text = QLabel(
            f"Solde libre client disponible: <b>{d.wallet_balance:,.2f} DA</b>{weight_text}"
            "<br><span style='font-size:12px;color:#596275;'>"
            "Le montant utilise sortira du solde libre et sera lie aux produits."
            "</span>"
        )
        lbl_text.setStyleSheet(
            "color: #27ae60; font-size: 16px; border: none; background: transparent;"
        )

        d.spin_wallet = QDoubleSpinBox()
        d.spin_wallet.setButtonSymbols(QAbstractSpinBox.NoButtons)
        d.spin_wallet.setRange(0, min(d.wallet_balance, d.net_to_pay_base))
        d.spin_wallet.setDecimals(2)
        d.spin_wallet.setAlignment(Qt.AlignCenter)
        d.spin_wallet.setFixedWidth(172)
        apply_touch_input_defaults(d.spin_wallet)
        d.spin_wallet.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #27ae60;"
            "border: 2px solid #2ecc71; border-radius: 6px; padding: 5px; background-color: white;"
        )
        d.spin_wallet.valueChanged.connect(d.on_wallet_changed)

        btn_max = QPushButton("Utiliser Max")
        btn_max.setCursor(Qt.PointingHandCursor)
        btn_max.setFixedWidth(120)
        btn_max.setStyleSheet(
            "background-color: #27ae60; color: white; font-weight: bold; border-radius: 6px; padding: 8px;"
        )
        btn_max.clicked.connect(d.use_max_wallet)

        btn_detail = QPushButton("Detailler")
        btn_detail.setCursor(Qt.PointingHandCursor)
        btn_detail.setFixedWidth(110)
        btn_detail.setStyleSheet(
            "background-color: #ffffff; color: #1e8449; font-weight: bold;"
            "border: 1px solid #27ae60; border-radius: 6px; padding: 8px;"
        )
        btn_detail.clicked.connect(d.open_wallet_source_selection)

        lbl_deduire = QLabel("A utiliser:")
        lbl_deduire.setStyleSheet(
            "color: #2c3e50; font-weight: bold; font-size: 14px; border: none; background: transparent;"
        )

        w_lay.addWidget(lbl_icon)
        w_lay.addWidget(lbl_text)
        w_lay.addStretch()
        w_lay.addWidget(lbl_deduire)
        w_lay.addWidget(d.spin_wallet)
        w_lay.addWidget(self._numpad_button(d.spin_wallet, "Versement libre"))
        w_lay.addWidget(btn_max)
        w_lay.addWidget(btn_detail)
        return frame

    def build_wallet_section_v2(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setStyleSheet(
            "background-color: #f2fbf6; border: 1px solid #2ecc71;"
            "border-radius: 8px; margin-top: 4px;"
        )
        w_lay = QVBoxLayout(frame)
        w_lay.setContentsMargins(14, 9, 14, 9)
        w_lay.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        lbl_title = QLabel("Solde libre client")
        lbl_title.setStyleSheet(
            "color: #1e8449; font-size: 16px; font-weight: bold;"
            "border: none; background: transparent;"
        )

        weight_text = (
            f" | poids disponible: {d.wallet_weight_balance:.3f} g"
            if getattr(d, 'wallet_weight_balance', 0.0) > 0.0005 else ""
        )
        lbl_text = QLabel(f"Disponible: <b>{d.wallet_balance:,.2f} DA</b>{weight_text}")
        lbl_text.setStyleSheet(
            "color: #27ae60; font-size: 14px; border: none; background: transparent;"
        )

        d.spin_wallet = QDoubleSpinBox()
        d.spin_wallet.setButtonSymbols(QAbstractSpinBox.NoButtons)
        d.spin_wallet.setRange(0, min(d.wallet_balance, d.net_to_pay_base))
        d.spin_wallet.setDecimals(2)
        d.spin_wallet.setAlignment(Qt.AlignCenter)
        d.spin_wallet.setFixedWidth(178)
        d.spin_wallet.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        apply_touch_input_defaults(d.spin_wallet)
        d.spin_wallet.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #27ae60;"
            "border: 2px solid #2ecc71; border-radius: 6px; padding: 5px; background-color: white;"
        )
        d.spin_wallet.valueChanged.connect(d.on_wallet_changed)

        btn_max = QPushButton("Utiliser max")
        btn_max.setCursor(Qt.PointingHandCursor)
        btn_max.setFixedWidth(120)
        btn_max.setStyleSheet(
            "background-color: #27ae60; color: white; font-weight: bold; border-radius: 6px; padding: 8px;"
        )
        btn_max.clicked.connect(d.use_max_wallet)

        btn_detail = QPushButton("Detailler")
        btn_detail.setCursor(Qt.PointingHandCursor)
        btn_detail.setFixedWidth(110)
        btn_detail.setStyleSheet(
            "background-color: #ffffff; color: #1e8449; font-weight: bold;"
            "border: 1px solid #27ae60; border-radius: 6px; padding: 8px;"
        )
        btn_detail.clicked.connect(d.open_wallet_source_selection)

        lbl_deduire = QLabel("A utiliser:")
        lbl_deduire.setStyleSheet(
            "color: #2c3e50; font-weight: bold; font-size: 14px; border: none; background: transparent;"
        )

        top_row.addWidget(lbl_title)
        top_row.addWidget(lbl_text)
        top_row.addStretch()
        top_row.addWidget(lbl_deduire)
        top_row.addWidget(d.spin_wallet)
        top_row.addWidget(self._numpad_button(d.spin_wallet, "Versement libre"))
        top_row.addWidget(btn_max)
        top_row.addWidget(btn_detail)
        w_lay.addLayout(top_row)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)
        d.lbl_wallet_conversion_status = QLabel("")
        d.lbl_wallet_conversion_status.setStyleSheet(
            "color: #596275; font-size: 12px; border: none; background: transparent;"
        )

        d.btn_prepare_weight_conversion = QPushButton("Ajuster poids lie")
        d.btn_prepare_weight_conversion.setCursor(Qt.PointingHandCursor)
        d.btn_prepare_weight_conversion.setFixedWidth(160)
        d.btn_prepare_weight_conversion.setStyleSheet(
            "background-color: #8e44ad; color: white; font-weight: bold;"
            "border-radius: 6px; padding: 7px;"
        )
        d.btn_prepare_weight_conversion.clicked.connect(d.prepare_weight_conversion_from_ui)
        d.btn_prepare_weight_conversion.hide()

        bottom_row.addWidget(d.lbl_wallet_conversion_status)
        bottom_row.addStretch()
        bottom_row.addWidget(d.btn_prepare_weight_conversion)
        w_lay.addLayout(bottom_row)
        return frame

    # ------------------------------------------------------------------
    # Bottom action bar
    # ------------------------------------------------------------------

    def build_bottom_bar(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setStyleSheet("background-color: #f8f9fa; border-top: 1px solid #eee;")
        frame.setFixedHeight(84)

        bl = QHBoxLayout(frame)
        bl.setContentsMargins(18, 14, 18, 14)
        bl.setSpacing(10)

        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedSize(104, 50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet(
            "background-color: white; border: 1px solid #dcdde1; color: #7f8c8d;"
            "border-radius: 8px; font-weight: bold; font-size: 14px;"
        )
        btn_cancel.clicked.connect(d.reject)

        btn_kb = QPushButton("Clavier")
        btn_kb.setFixedSize(104, 50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet(
            "background-color: #34495e; color: white; border-radius: 8px;"
            "font-weight: bold; font-size: 16px;"
        )
        btn_kb.clicked.connect(d.show_virtual_keyboard)

        d.btn_force_paid = QPushButton("Liquider sans Dette")
        d.btn_force_paid.setFixedHeight(54)
        d.btn_force_paid.setMinimumWidth(220)
        d.btn_force_paid.setCursor(Qt.PointingHandCursor)
        d.btn_force_paid.setStyleSheet(
            "background-color: #8e44ad; color: white; border-radius: 8px;"
            "font-size: 14px; font-weight: bold;"
        )
        d.btn_force_paid.clicked.connect(d.handle_force_paid)
        d.btn_force_paid.hide()

        d.btn_main_action = QPushButton("Calcul...")
        d.btn_main_action.setFixedHeight(54)
        d.btn_main_action.setMinimumWidth(280)
        d.btn_main_action.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        d.btn_main_action.setCursor(Qt.PointingHandCursor)
        d.btn_main_action.clicked.connect(d.handle_finish)
        d.btn_main_action.setEnabled(False)

        bl.addWidget(btn_cancel)
        bl.addWidget(btn_kb)
        bl.addStretch()
        bl.addWidget(d.btn_force_paid)
        bl.addWidget(d.btn_main_action)
        return frame
