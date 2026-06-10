# ui/widgets/sales/multi_currency_payment_dialog.py

from PySide6.QtWidgets import (
    QVBoxLayout, QWidget, QDialog, QDoubleSpinBox, QApplication, QMessageBox,
    QScrollArea,
)
from PySide6.QtCore import Qt, QRect
from typing import Dict, List, Tuple

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ._payment_calculator import PaymentCalculator, PaymentState
from ._ui_builder import PaymentUiBuilder
from database.system_logger import active_user_id

class MultiCurrencyPaymentDialog(QDialog):
    """
    نافذة تسوية الدفع بعملات متعددة.

    المسؤوليات المُفوَّضة:
    - _payment_calculator.py  ←  كل الحسابات
    - _ui_builder.py          ←  بناء عناصر الواجهة
    هذه الكلاس = رابط بينهما فقط.
    """

    def __init__(
        self,
        net_to_pay_base,
        discount_base,
        currencies,
        manager,
        client_id=1,
        cart_items=None,
        available_deposits=None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Reglement de la vente")
        self.resize(1080, 620)

        # --- State ---
        self.net_to_pay_base   = round(float(net_to_pay_base), 2)
        self.discount_base     = discount_base
        self.manager           = manager
        self.currencies        = currencies
        self.client_id         = client_id
        self.cart_items        = cart_items or []
        self.has_partially_sold = any(item.get('status') == 'Partially_Sold' for item in self.cart_items)
        self.available_deposits = available_deposits or []
        self.wallet_balance    = sum(float(d['remaining_amount']) for d in self.available_deposits)
        self.wallet_weight_balance = self._wallet_weight_balance(self.available_deposits)
        self.wallet_used       = 0.0
        self.payments          = {}
        self.total_paid_dzd    = 0.0
        self.is_forced_paid    = False
        self.vkb               = None
        self.manual_wallet_plan = None
        self.weighted_wallet_plan = None
        self.weighted_wallet_conversions = []
        self._conversion_state_key = None
        self._updating_wallet_spin = False

        self.total_weight = sum(
            float(item.get('cart_sold_weight') or 0.0) for item in self.cart_items
        )

        # --- Helpers ---
        self.calculator = PaymentCalculator(
            net_to_pay=self.net_to_pay_base,
            total_weight=self.total_weight,
            tolerance=10.0,
        )
        self._ui = PaymentUiBuilder(self)

        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QTableWidget {
                border: none; background-color: white;
                selection-background-color: #f0f0f0;
            }
            QHeaderView::section {
                background-color: white; color: #7f8c8d; border: none;
                border-bottom: 2px solid #eee; font-weight: bold; padding: 10px;
            }
            QDoubleSpinBox {
                border: 1px solid #e0e0e0; border-radius: 8px;
                padding: 5px; background-color: #f9f9f9;
            }
            QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: white; }
        """)

        self._apply_responsive_geometry()
        self.init_ui()

    @staticmethod
    def _keyboard_reserved_height(screen_height: int) -> int:
        if screen_height <= 640:
            return min(220, max(160, int(screen_height * 0.32)))
        return min(300, max(220, int(screen_height * 0.34)))

    @classmethod
    def _target_dialog_geometry(cls, available_geometry: QRect) -> QRect:
        margin_x = 12
        top_margin = 8
        screen_width = max(1, available_geometry.width())
        screen_height = max(1, available_geometry.height())

        available_width = max(1, screen_width - (margin_x * 2))
        if screen_width < 900:
            width = available_width
        else:
            preferred_width = max(860, int(screen_width * 0.78))
            width = min(available_width, 1040, preferred_width)
        width = max(420, width) if screen_width >= 444 else available_width

        keyboard_space = cls._keyboard_reserved_height(screen_height)
        height = screen_height - keyboard_space - top_margin
        height = max(360, height) if screen_height >= 560 else max(260, height)
        height = min(height, screen_height - top_margin)

        x = available_geometry.x() + max(margin_x, (screen_width - width) // 2)
        y = available_geometry.y() + top_margin
        return QRect(x, y, width, height)

    def _apply_responsive_geometry(self):
        screen = QApplication.primaryScreen()
        if not screen:
            return
        target = self._target_dialog_geometry(screen.availableGeometry())
        self.setMinimumSize(min(680, target.width()), min(420, target.height()))
        self.setGeometry(target)

    @staticmethod
    def _wallet_weight_balance(deposits) -> float:
        total_weight = 0.0
        for dep in deposits or []:
            amount = float(dep.get('amount') or 0)
            remaining = float(dep.get('remaining_amount') or 0)
            available_weight = float(dep.get('available_weight') or 0)
            rate = float(dep.get('metal_rate_at_payment') or 0)
            purchased_weight = float(dep.get('purchased_weight') or 0)
            if available_weight > 0:
                total_weight += available_weight
            elif rate > 0:
                total_weight += remaining / rate
            elif purchased_weight > 0 and amount > 0:
                total_weight += purchased_weight * (remaining / amount)
        return round(total_weight, 3)

    # ------------------------------------------------------------------
    # Window events
    # ------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_responsive_geometry()

    def show_virtual_keyboard(self):
        self._apply_responsive_geometry()
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def _close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self._close_keyboard()
        super().accept()

    def reject(self):
        self._close_keyboard()
        super().reject()

    def open_numpad_for_spinbox(self, spinbox, title="Saisie"):
        from ui.tools.virtual_numpad import VirtualNumpad

        pad = VirtualNumpad(
            title,
            mode="direct",
            target_widget=spinbox,
            allow_decimal=True,
            parent=self,
        )
        return pad.exec()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._ui.build_header_frame())
        layout.addWidget(self._ui.build_summary_strip())
        layout.addWidget(self._ui.build_decision_panel())

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 14, 16, 14)
        content_layout.setSpacing(12)

        self.table = self._ui.build_currencies_table()
        content_layout.addWidget(self.table, stretch=1)

        if self.wallet_balance > 0:
            content_layout.addWidget(self._ui.build_wallet_section_v2())

        self.content_scroll = QScrollArea()
        self.content_scroll.setObjectName("multi_currency_content_scroll")
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setFrameShape(QScrollArea.NoFrame)
        self.content_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content_scroll.setWidget(content)
        self.content_scroll.setStyleSheet("""
            QScrollArea#multi_currency_content_scroll {
                background: #ffffff;
                border: none;
            }
            QScrollArea#multi_currency_content_scroll > QWidget > QWidget {
                background: #ffffff;
            }
        """)

        layout.addWidget(self.content_scroll, stretch=1)
        layout.addWidget(self._ui.build_bottom_bar())

        # Reset DZD spinbox if wallet exists
        if self.wallet_balance > 0:
            for i, curr in enumerate(self.currencies):
                if curr.get('is_base') or curr['code'] == 'DZD':
                    self.table.cellWidget(i, 2).setValue(0)
            self.spin_wallet.setValue(0)

        self.calculate_current_state()

    # ------------------------------------------------------------------
    # Helpers to read table values
    # ------------------------------------------------------------------

    def _get_rate_spinbox(self, row: int) -> QDoubleSpinBox:
        container = self.table.cellWidget(row, 1)
        return container.findChild(QDoubleSpinBox)

    def _read_currency_rows(self) -> List[Dict]:
        rows = []
        for i, curr in enumerate(self.currencies):
            rate_spin = self._get_rate_spinbox(i)
            rows.append({
                'currency_id': curr['id'],
                'code':        curr['code'],
                'amount':      self.table.cellWidget(i, 2).value(),
                'rate':        rate_spin.value() if rate_spin else 1.0,
            })
        return rows

    def _current_wallet_used(self) -> float:
        return self.spin_wallet.value() if hasattr(self, 'spin_wallet') else 0.0

    @staticmethod
    def _wallet_plan_amount(plan: Dict) -> float:
        return round(
            sum(float(entry.get('amount') or 0.0) for entry in (plan or {}).get('entries', [])),
            2,
        )

    @staticmethod
    def _deposit_remaining_amount(dep) -> float:
        remaining = dep.get('remaining_amount')
        if remaining is not None:
            return float(remaining)
        return float(dep.get('amount') or 0) - float(dep.get('used_amount') or 0)

    @staticmethod
    def _deposit_weight_for_amount(dep, amount_to_use: float) -> float:
        if amount_to_use <= 0:
            return 0.0
        available = MultiCurrencyPaymentDialog._deposit_remaining_amount(dep)
        available_weight = float(dep.get('available_weight') or 0)
        if available > 0 and available_weight > 0:
            return available_weight * (min(amount_to_use, available) / available)
        rate = float(dep.get('metal_rate_at_payment') or 0)
        if rate > 0:
            return amount_to_use / rate

        amount = float(dep.get('amount') or 0)
        purchased_weight = float(dep.get('purchased_weight') or 0)
        if amount > 0 and purchased_weight > 0:
            return purchased_weight * (amount_to_use / amount)
        return 0.0

    def _build_wallet_usage_plan(self, wallet_used: float) -> Dict:
        manual_plan = getattr(self, 'manual_wallet_plan', None)
        if manual_plan and abs(self._wallet_plan_amount(manual_plan) - float(wallet_used or 0.0)) <= 0.01:
            return manual_plan

        plan = {'weighted_amount': 0.0, 'weighted_weight': 0.0, 'entries': []}
        remaining = float(wallet_used or 0)
        for dep in self.available_deposits:
            if remaining <= 0.001:
                break

            available = self._deposit_remaining_amount(dep)
            if available <= 0:
                continue

            amount_to_use = min(available, remaining)
            weight_to_use = self._deposit_weight_for_amount(dep, amount_to_use)
            source_free_versement_id = dep.get('source_free_versement_id')
            source_rate = float(dep.get('metal_rate_at_payment') or 0)
            if source_rate <= 0 and amount_to_use > 0 and weight_to_use > 0:
                source_rate = amount_to_use / weight_to_use
            entry = {
                'source_payment_id': None if source_free_versement_id else dep.get('id'),
                'source_free_versement_id': source_free_versement_id,
                'amount': round(amount_to_use, 2),
                'source_amount': round(amount_to_use, 2),
                'source_weight': round(weight_to_use, 3),
                'source_rate': source_rate,
                'source_purity': float(dep.get('metal_purity_at_payment') or 0),
                'is_weighted': weight_to_use > 0,
            }
            plan['entries'].append(entry)
            if weight_to_use > 0:
                plan['weighted_amount'] += amount_to_use
                plan['weighted_weight'] += weight_to_use
            remaining -= amount_to_use

        plan['weighted_amount'] = round(plan['weighted_amount'], 2)
        plan['weighted_weight'] = round(plan['weighted_weight'], 3)
        return plan

    def _current_conversion_key(self) -> tuple:
        item_state = tuple(
            (
                item.get('id') or item.get('inventory_id'),
                round(float(item.get('allocated_payment') or 0), 2),
                round(float(item.get('cart_sold_weight') or 0), 3),
                round(float(item.get('metal_purity') or item.get('purity_value') or 0), 2),
            )
            for item in self.cart_items
        )
        return (
            round(float(self.wallet_used or 0), 2),
            round(float(self.total_paid_dzd or 0), 2),
            item_state,
        )

    # ------------------------------------------------------------------
    # User actions
    # ------------------------------------------------------------------

    def use_max_wallet(self):
        self.manual_wallet_plan = None
        self.spin_wallet.setValue(min(self.wallet_balance, self.net_to_pay_base))

    def on_wallet_changed(self):
        if not getattr(self, '_updating_wallet_spin', False):
            self.manual_wallet_plan = None
            self.weighted_wallet_plan = None
            self.weighted_wallet_conversions = []
            self._conversion_state_key = None
        self.calculate_current_state()

    def open_wallet_source_selection(self):
        if not self.available_deposits:
            return
        from ui.widgets.sales.wallet_source_selection_dialog import WalletSourceSelectionDialog

        max_amount = min(self.wallet_balance, self.net_to_pay_base)
        current_plan = self._build_wallet_usage_plan(self._current_wallet_used())
        dlg = WalletSourceSelectionDialog(
            self.available_deposits,
            max_amount=max_amount,
            current_plan=current_plan,
            parent=self,
        )
        if dlg.exec() != QDialog.Accepted:
            return
        self.manual_wallet_plan = dlg.get_plan()
        self._updating_wallet_spin = True
        self.spin_wallet.setValue(self._wallet_plan_amount(self.manual_wallet_plan))
        self._updating_wallet_spin = False
        self.calculate_current_state()

    def solder_row(self, row_index: int):
        rows = self._read_currency_rows()
        val = self.calculator.solder(row_index, rows, self._current_wallet_used())
        self.table.cellWidget(row_index, 2).setValue(val)
        self.calculate_current_state()

    def prepare_weight_conversion_from_ui(self):
        self.is_forced_paid = False
        self.calculate_current_state()

        extra_discount = self.calculator.extra_discount_for_force_paid(
            self.total_paid_dzd, self.wallet_used
        ) if self.is_forced_paid else 0.0
        total_value = self.total_paid_dzd + self.wallet_used
        remaining = self.net_to_pay_base - (total_value + extra_discount)

        if not self._prepare_cart_allocations(total_value, extra_discount, remaining):
            return
        self._ensure_weighted_wallet_conversion(force=True)
        self.calculate_current_state()

    # ------------------------------------------------------------------
    # Core: calculate + update UI
    # ------------------------------------------------------------------

    def calculate_current_state(self) -> float:
        rows  = self._read_currency_rows()
        w_used = self._current_wallet_used()
        state = self.calculator.compute(rows, w_used)

        # Cache for get_result()
        self.wallet_used    = state.wallet_used
        self.total_paid_dzd = state.total_paid_dzd
        self.payments       = state.payments
        self._last_state_is_full = state.is_fully_paid

        # Update equivalent labels
        for i, row in enumerate(rows):
            equiv = row['amount'] * row['rate']
            lbl = self.table.cellWidget(i, 4)
            if row['amount'] > 0:
                lbl.setText(f"{equiv:,.2f}")
                lbl.setStyleSheet("color: #2c3e50; font-weight: bold; font-size: 15px;")
            else:
                lbl.setText("0.00")
                lbl.setStyleSheet("color: #bdc3c7; font-size: 14px;")

        # Weight info label
        self._update_weight_label(state)
        self._update_summary_strip(state)
        if hasattr(self, '_update_decision_panel'):
            self._update_decision_panel(state)
        self._update_wallet_conversion_status()

        # Action button
        self._update_action_button(state)

        return state.total_collected

    def _document_preview(self, state: PaymentState, extra_discount: float = 0.0) -> Dict[str, str]:
        remaining = self.net_to_pay_base - (
            float(state.total_paid_dzd or 0)
            + float(state.wallet_used or 0)
            + float(extra_discount or 0)
        )
        remaining_grams = 0.0
        if self.total_weight > 0 and getattr(self.calculator, "gold_rate", 0) > 0:
            remaining_grams = max(0.0, remaining / self.calculator.gold_rate)

        if remaining > self.calculator.tolerance:
            if self.total_weight > 0:
                detail = (
                    f"Reste a suivre: {remaining:,.2f} DA / {remaining_grams:.3f} g."
                )
                action = f"Creer un versement produit ({remaining_grams:.3f} g reste)"
            else:
                detail = f"Reste a suivre: {remaining:,.2f} DA."
                action = "Creer un versement produit"
            return {
                "title": "Versement produit",
                "detail": detail,
                "action": action,
                "color": "#d35400",
                "kind": "VERSEMENT",
            }

        if remaining < -self.calculator.tolerance:
            change = abs(remaining)
            return {
                "title": "Facture payee + rendu",
                "detail": f"Rendu a remettre: {change:,.2f} DA.",
                "action": f"Confirmer la facture payee - rendu {change:,.2f} DA",
                "color": "#2980b9",
                "kind": "FACTURE",
            }

        return {
            "title": "Facture payee",
            "detail": "Paiement complet.",
            "action": "Confirmer la facture payee",
            "color": "#27ae60",
            "kind": "FACTURE",
        }

    def _update_decision_panel(self, state: PaymentState):
        if not hasattr(self, "lbl_decision_title"):
            return

        preview = MultiCurrencyPaymentDialog._document_preview(self, state)
        self.lbl_decision_title.setText(preview["title"])
        self.lbl_decision_title.setStyleSheet(
            f"color: {preview['color']}; font-size: 23px; font-weight: 900;"
        )
        self.lbl_decision_detail.setText(preview["detail"])

        sources = []
        if state.total_paid_dzd > 0.005:
            sources.append(f"Caisse: {state.total_paid_dzd:,.2f} DA")
        if state.wallet_used > 0.005:
            sources.append(f"Versement libre: {state.wallet_used:,.2f} DA")
        if state.has_change:
            sources.append(f"Rendu: {state.change_amount:,.2f} DA")
        if not sources:
            sources.append("Aucun encaissement")
        self.lbl_payment_sources.setText(" | ".join(sources))

        plan = self._build_wallet_usage_plan(state.wallet_used)
        if plan["weighted_amount"] > 0:
            self.lbl_payment_result.setText(
                f"Poids lie depuis versement libre: "
                f"{plan['weighted_amount']:,.2f} DA / {plan['weighted_weight']:.3f} g source."
            )
        elif state.wallet_used > 0.005:
            self.lbl_payment_result.setText("Sortie du solde libre client.")
        else:
            self.lbl_payment_result.setText("")

    def _update_summary_strip(self, state: PaymentState):
        if hasattr(self, 'lbl_summary_due'):
            self.lbl_summary_due.setText(f"{self.net_to_pay_base:,.2f} DA")
            self.lbl_summary_cash.setText(f"{state.total_paid_dzd:,.2f} DA")
            self.lbl_summary_wallet.setText(f"{state.wallet_used:,.2f} DA")

            if state.has_change:
                self.lbl_summary_remaining.setText(f"+{state.change_amount:,.2f} DA")
                self.lbl_summary_remaining.setStyleSheet(
                    "color: #2980b9; font-size: 18px; font-weight: 900;"
                )
            elif state.remaining > 0:
                self.lbl_summary_remaining.setText(f"{state.remaining:,.2f} DA")
                self.lbl_summary_remaining.setStyleSheet(
                    "color: #c0392b; font-size: 18px; font-weight: 900;"
                )
            else:
                self.lbl_summary_remaining.setText("0.00 DA")
                self.lbl_summary_remaining.setStyleSheet(
                    "color: #27ae60; font-size: 18px; font-weight: 900;"
                )

            plan = self._build_wallet_usage_plan(state.wallet_used)
            if plan['weighted_amount'] > 0:
                self.lbl_summary_weight.setText(
                    f"{plan['weighted_amount']:,.2f} DA / {plan['weighted_weight']:.3f} g"
                )
            else:
                self.lbl_summary_weight.setText("0.000 g")

    def _update_wallet_conversion_status(self):
        if not hasattr(self, 'lbl_wallet_conversion_status'):
            return

        plan = self._build_wallet_usage_plan(self.wallet_used)
        if plan['weighted_amount'] <= 0:
            if self.wallet_used > 0:
                self.lbl_wallet_conversion_status.setText(
                    f"Versement libre utilise: {self.wallet_used:,.2f} DA."
                )
                self.lbl_wallet_conversion_status.setStyleSheet(
                    "color: #1e8449; font-size: 12px; font-weight: bold;"
                    "border: none; background: transparent;"
                )
            else:
                self.lbl_wallet_conversion_status.setText("Aucun versement libre utilise.")
                self.lbl_wallet_conversion_status.setStyleSheet(
                    "color: #596275; font-size: 12px; border: none; background: transparent;"
                )
            self.btn_prepare_weight_conversion.hide()
            self.weighted_wallet_conversions = []
            self.weighted_wallet_plan = None
            self._conversion_state_key = None
            return

        if not getattr(self, '_last_state_is_full', False):
            self.btn_prepare_weight_conversion.hide()
            self.lbl_wallet_conversion_status.setText(
                f"Poids libre prevu apres repartition: "
                f"{plan['weighted_amount']:,.2f} DA / {plan['weighted_weight']:.3f} g source. "
                "Il sera lie aux produits choisis au moment de valider."
            )
            self.lbl_wallet_conversion_status.setStyleSheet(
                "color: #8e44ad; font-size: 12px; font-weight: bold;"
                "border: none; background: transparent;"
            )
            return

        self.btn_prepare_weight_conversion.show()
        current_key = self._current_conversion_key()
        if self.weighted_wallet_conversions and self._conversion_state_key == current_key:
            total_product_weight = sum(
                float(conv.get('product_weight') or 0)
                for conv in self.weighted_wallet_conversions
            )
            self.lbl_wallet_conversion_status.setText(
                f"Poids lie prepare: {plan['weighted_amount']:,.2f} DA -> "
                f"{total_product_weight:.3f} g produit."
            )
            self.lbl_wallet_conversion_status.setStyleSheet(
                "color: #1e8449; font-size: 12px; font-weight: bold;"
                "border: none; background: transparent;"
            )
            return

        self.weighted_wallet_conversions = []
        self.weighted_wallet_plan = None
        self._conversion_state_key = None
        self.lbl_wallet_conversion_status.setText(
            f"Poids libre a lier: {plan['weighted_amount']:,.2f} DA / "
            f"{plan['weighted_weight']:.3f} g source."
        )
        self.lbl_wallet_conversion_status.setStyleSheet(
            "color: #8e44ad; font-size: 12px; font-weight: bold;"
            "border: none; background: transparent;"
        )

    def _update_weight_label(self, state: PaymentState):
        if self.total_weight <= 0:
            self.lbl_weight_info.setText("")
            return
        if state.is_fully_paid and not state.has_change:
            self.lbl_weight_info.setText("Facture payee en totalite")
            self.lbl_weight_info.setStyleSheet("color: #2ecc71; font-size: 14px; font-weight: bold;")
        elif not state.is_fully_paid:
            self.lbl_weight_info.setText(f"Reste poids: {state.remaining_grams:.3f} g")
            self.lbl_weight_info.setStyleSheet("color: #e74c3c; font-size: 14px; font-weight: bold;")
        else:
            self.lbl_weight_info.setText("")

    def _update_action_button(self, state: PaymentState):
        if not hasattr(self, 'btn_main_action'):
            return

        preview = MultiCurrencyPaymentDialog._document_preview(self, state)

        # حالة خاصة: السلة تحتوي فقط على منتجات مدفوعة جزئياً وتم دفع كامل المبلغ
        if self.has_partially_sold and state.is_fully_paid and not state.has_change:
            self.btn_main_action.setText("✅ Créer la facture finale du versement")
            self.btn_main_action.setStyleSheet(
                "background-color: #8e44ad; color: white; border-radius: 8px;"
                "font-size: 16px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            self.btn_force_paid.hide()
            self._create_facture_mode = True
            return
        else:
            self._create_facture_mode = False

        if not state.is_fully_paid:
            self.btn_main_action.setText(preview["action"])
            self.btn_main_action.setStyleSheet(
                "background-color: #f39c12; color: white; border-radius: 8px;"
                "font-size: 15px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            if self.has_partially_sold:
                self.btn_force_paid.hide()
            else:
                self.btn_force_paid.setText(f"Transformer le reste en remise\n(+{state.remaining:,.0f} DA)")
                self.btn_force_paid.show()

        elif state.has_change:
            self.btn_main_action.setText(preview["action"])
            self.btn_main_action.setStyleSheet(
                "background-color: #2980b9; color: white; border-radius: 8px;"
                "font-size: 16px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            self.btn_force_paid.hide()

        else:
            self.btn_main_action.setText(preview["action"])
            self.btn_main_action.setStyleSheet(
                "background-color: #27ae60; color: white; border-radius: 8px;"
                "font-size: 18px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            self.btn_force_paid.hide()

    def _prepare_cart_allocations(self, total_value: float, extra_discount: float, remaining: float) -> bool:
        total_brut = self.net_to_pay_base + self.discount_base
        final_net = max(0.0, self.net_to_pay_base - float(extra_discount or 0))
        discount_ratio = (final_net / total_brut) if total_brut > 0 else 1.0

        if self.is_forced_paid or remaining <= self.calculator.tolerance:
            for item in self.cart_items:
                price = float(item.get('cart_line_total', 0)) * discount_ratio
                is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
                item['allocated_payment'] = price
                item['item_status'] = "LIVRÉ"
                item['allocated_paid_weight'] = (
                    float(item.get('cart_sold_weight', 0)) if is_weight else 0.0
                )
                item['remaining_weight'] = 0.0
            return True

        for item in self.cart_items:
            if 'original_cart_line_total' not in item:
                item['original_cart_line_total'] = float(item.get('cart_line_total', 0))
            item['cart_line_total'] = float(item['original_cart_line_total']) * discount_ratio

        try:
            from ..payment_distribution_dialog import PaymentDistributionDialog
        except ImportError:
            from ui.widgets.sales.payment_distribution_dialog import PaymentDistributionDialog

        if not PaymentDistributionDialog.requires_distribution(self.cart_items, total_value):
            if total_value > 0.05:
                self._apply_direct_cart_allocation(total_value)
            else:
                self._prepare_zero_payment_allocations()
            for item in self.cart_items:
                item['cart_line_total'] = item['original_cart_line_total']
            return True

        dist = PaymentDistributionDialog(self.cart_items, total_value, self)
        if dist.exec() != QDialog.Accepted:
            for item in self.cart_items:
                item['cart_line_total'] = item['original_cart_line_total']
            return False

        for item in self.cart_items:
            item['cart_line_total'] = item['original_cart_line_total']
        return True

    def _apply_direct_cart_allocation(self, total_value: float):
        remaining_value = max(0.0, float(total_value or 0))
        for item in self.cart_items:
            price = float(item.get('cart_line_total') or 0)
            payment_amount = min(price, remaining_value)
            remaining_value = max(0.0, remaining_value - payment_amount)

            item['allocated_payment'] = payment_amount
            is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
            if is_weight:
                weight = float(item.get('cart_sold_weight') or 0.0)
                item_rate = (price / weight) if weight > 0 else 0.0
                paid_weight = (payment_amount / item_rate) if item_rate > 0 else 0.0
                item['allocated_paid_weight'] = round(min(weight, paid_weight), 3)
                item['remaining_weight'] = round(max(0.0, weight - item['allocated_paid_weight']), 3)
            else:
                item['allocated_paid_weight'] = 0.0
                item['remaining_weight'] = 0.0

            item['item_status'] = "LIVRÉ" if (price - payment_amount) <= 0.05 else "RÉSERVÉ"

    def _prepare_zero_payment_allocations(self):
        for item in self.cart_items:
            is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
            item['allocated_payment'] = 0.0
            item['allocated_paid_weight'] = 0.0
            item['remaining_weight'] = float(item.get('cart_sold_weight') or 0.0) if is_weight else 0.0
            item['item_status'] = "R\u00c9SERV\u00c9"

    def _ensure_weighted_wallet_conversion(self, force: bool = False) -> bool:
        plan = self._build_wallet_usage_plan(self.wallet_used)
        self.weighted_wallet_plan = plan

        if plan['weighted_amount'] <= 0:
            self.weighted_wallet_conversions = []
            self._conversion_state_key = None
            return True

        eligible_items = [
            item for item in self.cart_items
            if item.get('item_type', 'WEIGHT') == 'WEIGHT'
            and float(item.get('allocated_payment') or 0) > 0
            and float(item.get('cart_sold_weight') or 0) > 0
        ]
        if not eligible_items:
            QMessageBox.warning(
                self,
                "Conversion poids",
                "Le solde choisi contient un poids, mais aucun produit au poids n'est affecte.",
            )
            return False

        current_key = self._current_conversion_key()
        if (
            self.weighted_wallet_conversions
            and self._conversion_state_key == current_key
            and not force
        ):
            return True

        from ui.widgets.sales.weighted_versement_conversion_dialog import (
            WeightedVersementConversionDialog,
        )

        weighted_entries = [e for e in plan.get('entries', []) if e.get('is_weighted')]
        dlg = WeightedVersementConversionDialog(
            self.cart_items,
            plan['weighted_amount'],
            plan['weighted_weight'],
            weighted_entries,
            self,
        )
        if dlg.exec() != QDialog.Accepted:
            return False

        self.weighted_wallet_conversions = dlg.get_conversions()
        self._conversion_state_key = current_key
        return True

    def _confirm_final_payment(self, extra_discount: float) -> bool:
        total_value = self.total_paid_dzd + self.wallet_used
        remaining = self.net_to_pay_base - (total_value + extra_discount)
        is_partial = remaining > self.calculator.tolerance
        state = PaymentState(
            total_paid_dzd=self.total_paid_dzd,
            wallet_used=self.wallet_used,
            remaining=remaining,
            is_fully_paid=not is_partial,
            has_change=remaining < -self.calculator.tolerance,
            change_amount=abs(remaining) if remaining < -self.calculator.tolerance else 0.0,
        )
        preview = MultiCurrencyPaymentDialog._document_preview(self, state, extra_discount=extra_discount)
        lines = [
            f"Document: {preview['title']}",
            preview["detail"],
            f"Montant facture: {self.net_to_pay_base:,.2f} DA",
            f"Caisse: {self.total_paid_dzd:,.2f} DA",
        ]
        if self.wallet_used > 0:
            lines.append(f"Versement libre utilise: {self.wallet_used:,.2f} DA")
            lines.append("Ce montant sortira du solde libre et sera lie aux produits.")

        if extra_discount > 0:
            lines.append(f"Remise supplementaire: {extra_discount:,.2f} DA")

        if self.weighted_wallet_conversions:
            product_weight = sum(
                float(conv.get('product_weight') or 0)
                for conv in self.weighted_wallet_conversions
            )
            weighted_amount = float((self.weighted_wallet_plan or {}).get('weighted_amount') or 0)
            source_weight = float((self.weighted_wallet_plan or {}).get('weighted_weight') or 0)
            lines.append(
                f"Solde libre par poids: {weighted_amount:,.2f} DA / "
                f"{source_weight:.3f} g source -> {product_weight:.3f} g produit"
            )

        if is_partial:
            lines.insert(0, "Cette validation creera un versement.")
            lines.append(f"Reste en dette: {remaining:,.2f} DA")

        title = (
            f"Validation - Creer un {preview['title'].lower()}"
            if is_partial else f"Validation - {preview['title']}"
        )
        question = (
            "Creer un versement ?"
            if is_partial else "Confirmer la facture payee ?"
        )
        reply = QMessageBox.question(
            self,
            title,
            "\n".join(lines) + f"\n\n{question}",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.No:
            self.is_forced_paid = False
            return False
        return True

    def handle_finish(self):
        self.calculate_current_state()

        if getattr(self, '_create_facture_mode', False):
            # التأكد من أن العناصر جاهزة مع التوزيع الصحيح للوزن
            # إعادة حساب الحالة الحالية
            self.calculate_current_state()
            
            # تحضير توزيع الدفعة الأخيرة (حتى لو كانت كاملة)
            # نحتاج إلى استدعاء _prepare_cart_allocations مرة أخرى
            # ولكن يجب أن يتم ذلك بدون إنشاء Versement جديد
            
            # استخراج المبلغ الإجمالي المدفوع (الدفعة الأخيرة فقط؟ لا، الكل)
            total_paid = self.total_paid_dzd + self.wallet_used
            # لا توجد خصومات إضافية هنا
            extra_discount = 0.0
            remaining = self.net_to_pay_base - total_paid
            
            # توزيع الدفعة الأخيرة على بنود السلة
            if not self._prepare_cart_allocations(total_paid, extra_discount, remaining):
                return
            if not self._ensure_weighted_wallet_conversion():
                return
            
            # الآن cart_items تحوي allocated_paid_weight الصحيحة
            versement_ids = set()
            for item in self.cart_items:
                if item.get('status') != 'Partially_Sold':
                    QMessageBox.warning(self, "Erreur", "Tous les articles doivent être des versements produit.")
                    return
                vid = item.get('client_versement_id')
                if not vid:
                    QMessageBox.warning(self, "Erreur", "Article sans versement associé.")
                    return
                versement_ids.add(vid)
            if len(versement_ids) != 1:
                QMessageBox.warning(self, "Erreur", "Plusieurs versements différents dans le panier.")
                return

            versement_id = next(iter(versement_ids))
            
            # استدعاء الدالة مع تمرير cart_items
            success, sale_id = self.manager.sales.create_facture_from_versement(
                versement_id,
                user_id=active_user_id.get(),
                cart_items=self.cart_items   # <-- إضافة هذا المعامل
            )
            if success:
                QMessageBox.information(self, "Succès", f"Facture créée avec succès. N° {sale_id}")
                self.accept()
            else:
                QMessageBox.critical(self, "Erreur", f"Impossible de créer la facture: {sale_id}")
            return

        # باقي الكود الأصلي للدفع العادي
        extra_discount = self.calculator.extra_discount_for_force_paid(
            self.total_paid_dzd, self.wallet_used
        ) if self.is_forced_paid else 0.0

        total_value = self.total_paid_dzd + self.wallet_used
        remaining = self.net_to_pay_base - (total_value + extra_discount)

        if not self._prepare_cart_allocations(total_value, extra_discount, remaining):
            return

        if not self._ensure_weighted_wallet_conversion():
            return

        self.calculate_current_state()
        if not self._confirm_final_payment(extra_discount):
            return

        # حفظ أسعار الصرف المحدثة
        try:
            for i, curr in enumerate(self.currencies):
                rate_spin = self._get_rate_spinbox(i)
                if not rate_spin:
                    continue
                new_rate = rate_spin.value()
                old_rate = float(curr.get('exchange_rate', 1.0))
                if abs(new_rate - old_rate) > 0.001:
                    self.manager.currencies.update_exchange_rate(curr['id'], new_rate)
        except Exception as e:
            print(f"Erreur lors de la sauvegarde du taux: {e}")

        self.accept()
    def handle_force_paid(self):
        self.is_forced_paid = True
        self.handle_finish()

    # ------------------------------------------------------------------
    # Public result accessor
    # ------------------------------------------------------------------

    def get_result(self) -> Tuple[Dict, float, float, float]:
        """Retourne (payments, total_paid_dzd, extra_discount, wallet_used)."""
        self.calculate_current_state()
        extra_discount = self.calculator.extra_discount_for_force_paid(
            self.total_paid_dzd, self.wallet_used
        ) if self.is_forced_paid else 0.0
        return self.payments, self.total_paid_dzd, extra_discount, self.wallet_used
