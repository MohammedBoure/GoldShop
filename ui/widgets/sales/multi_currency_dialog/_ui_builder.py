# ui/widgets/sales/_ui_builder.py
"""
مسؤول عن بناء عناصر الواجهة الخاصة بـ MultiCurrencyPaymentDialog.
كل دالة تُنشئ QWidget/QFrame وتُعيده، ولا تحمل أي حالة تطبيق.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QHeaderView,
    QPushButton, QLabel, QFrame, QAbstractSpinBox, QDoubleSpinBox
)
from PySide6.QtCore import Qt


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
        frame.setFixedHeight(120)
        frame.setStyleSheet("background-color: #2c3e50;")

        h_layout = QHBoxLayout(frame)
        h_layout.setContentsMargins(30, 10, 30, 10)

        lbl_title = QLabel("TOTAL À PAYER")
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold;")

        right_vbox = QVBoxLayout()
        right_vbox.setSpacing(5)

        d.lbl_target = QLabel(
            f"{d.net_to_pay_base:,.2f} <span style='font-size:20px; color:#bdc3c7;'>DZD</span>"
        )
        d.lbl_target.setStyleSheet(
            "color: white; font-size: 42px; font-weight: 900; border: none;"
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

    # ------------------------------------------------------------------
    # Currencies table
    # ------------------------------------------------------------------

    def build_currencies_table(self) -> QTableWidget:
        d = self.dialog
        table = QTableWidget(len(d.currencies), 5)
        table.setHorizontalHeaderLabels(["DEVISE", "TAUX", "MONTANT REÇU", "", "CONTRE-VALEUR"])

        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)

        table.verticalHeader().setDefaultSectionSize(65)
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
            rl.setAlignment(Qt.AlignCenter)
            rl.addWidget(spin_rate)
            table.setCellWidget(i, 1, rate_cont)

            # --- Amount spinbox ---
            spin_amount = QDoubleSpinBox()
            spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_amount.setRange(0, 999_999_999)
            spin_amount.setDecimals(3)
            spin_amount.setAlignment(Qt.AlignCenter)
            spin_amount.setStyleSheet("""
                QDoubleSpinBox {
                    font-size: 20px; font-weight: bold; color: #2c3e50;
                    border: 2px solid #e0e0e0; border-radius: 10px; padding: 5px;
                }
                QDoubleSpinBox:focus { border: 2px solid #3498db; }
            """)

            if is_base:
                spin_amount.setValue(d.net_to_pay_base)

            spin_amount.valueChanged.connect(d.calculate_current_state)
            table.setCellWidget(i, 2, spin_amount)

            # --- Solder button ---
            btn_solder = QPushButton("◀")
            btn_solder.setToolTip("Solder avec cette devise")
            btn_solder.setCursor(Qt.PointingHandCursor)
            btn_solder.setFixedSize(40, 40)
            btn_solder.setStyleSheet("""
                QPushButton {
                    background-color: #f1f2f6; color: #3498db;
                    border-radius: 20px; font-weight: bold; font-size: 16px;
                }
                QPushButton:hover { background-color: #3498db; color: white; }
            """)
            btn_solder.clicked.connect(lambda checked=False, row=i: d.solder_row(row))

            btn_cont = QWidget()
            bl = QHBoxLayout(btn_cont)
            bl.setAlignment(Qt.AlignCenter)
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
            f"Solde Client Disponible: <b>{d.wallet_balance:,.2f} DA</b>{weight_text}"
        )
        lbl_text.setStyleSheet(
            "color: #27ae60; font-size: 16px; border: none; background: transparent;"
        )

        d.spin_wallet = QDoubleSpinBox()
        d.spin_wallet.setButtonSymbols(QAbstractSpinBox.NoButtons)
        d.spin_wallet.setRange(0, min(d.wallet_balance, d.net_to_pay_base))
        d.spin_wallet.setDecimals(2)
        d.spin_wallet.setAlignment(Qt.AlignCenter)
        d.spin_wallet.setFixedWidth(150)
        d.spin_wallet.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #27ae60;"
            "border: 2px solid #2ecc71; border-radius: 6px; padding: 5px; background-color: white;"
        )
        d.spin_wallet.valueChanged.connect(d.calculate_current_state)

        btn_max = QPushButton("Utiliser Max")
        btn_max.setCursor(Qt.PointingHandCursor)
        btn_max.setFixedWidth(120)
        btn_max.setStyleSheet(
            "background-color: #27ae60; color: white; font-weight: bold; border-radius: 6px; padding: 8px;"
        )
        btn_max.clicked.connect(d.use_max_wallet)

        lbl_deduire = QLabel("À déduire du Solde :")
        lbl_deduire.setStyleSheet(
            "color: #2c3e50; font-weight: bold; font-size: 14px; border: none; background: transparent;"
        )

        w_lay.addWidget(lbl_icon)
        w_lay.addWidget(lbl_text)
        w_lay.addStretch()
        w_lay.addWidget(lbl_deduire)
        w_lay.addWidget(d.spin_wallet)
        w_lay.addWidget(btn_max)
        return frame

    # ------------------------------------------------------------------
    # Bottom action bar
    # ------------------------------------------------------------------

    def build_bottom_bar(self) -> QFrame:
        d = self.dialog
        frame = QFrame()
        frame.setStyleSheet("background-color: #f8f9fa; border-top: 1px solid #eee;")
        frame.setFixedHeight(100)

        bl = QHBoxLayout(frame)
        bl.setContentsMargins(30, 20, 30, 20)

        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedSize(120, 50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet(
            "background-color: white; border: 1px solid #dcdde1; color: #7f8c8d;"
            "border-radius: 8px; font-weight: bold; font-size: 14px;"
        )
        btn_cancel.clicked.connect(d.reject)

        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedSize(120, 50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet(
            "background-color: #34495e; color: white; border-radius: 8px;"
            "font-weight: bold; font-size: 16px;"
        )
        btn_kb.clicked.connect(d.show_virtual_keyboard)

        d.btn_force_paid = QPushButton("Liquider sans Dette")
        d.btn_force_paid.setFixedHeight(55)
        d.btn_force_paid.setCursor(Qt.PointingHandCursor)
        d.btn_force_paid.setStyleSheet(
            "background-color: #8e44ad; color: white; border-radius: 8px;"
            "font-size: 14px; font-weight: bold;"
        )
        d.btn_force_paid.clicked.connect(d.handle_force_paid)
        d.btn_force_paid.hide()

        d.btn_main_action = QPushButton("Calcul...")
        d.btn_main_action.setFixedHeight(55)
        d.btn_main_action.setCursor(Qt.PointingHandCursor)
        d.btn_main_action.clicked.connect(d.handle_finish)
        d.btn_main_action.setEnabled(False)

        bl.addWidget(btn_cancel)
        bl.addWidget(btn_kb)
        bl.addStretch()
        bl.addWidget(d.btn_force_paid)
        bl.addWidget(d.btn_main_action)
        return frame
