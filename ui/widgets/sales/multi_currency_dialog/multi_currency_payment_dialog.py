# ui/widgets/sales/multi_currency_payment_dialog.py

from PySide6.QtWidgets import (
    QVBoxLayout, QWidget, QDialog, QDoubleSpinBox, QApplication, QMessageBox
)
from PySide6.QtCore import Qt
from typing import Dict, List, Tuple

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ._payment_calculator import PaymentCalculator, PaymentState
from ._ui_builder import PaymentUiBuilder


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
        self.setWindowTitle("Règlement de la Vente")
        self.resize(980, 720)

        # --- State ---
        self.net_to_pay_base   = round(float(net_to_pay_base), 2)
        self.discount_base     = discount_base
        self.manager           = manager
        self.currencies        = currencies
        self.client_id         = client_id
        self.cart_items        = cart_items or []
        self.available_deposits = available_deposits or []
        self.wallet_balance    = sum(float(d['remaining_amount']) for d in self.available_deposits)
        self.wallet_weight_balance = self._wallet_weight_balance(self.available_deposits)
        self.wallet_used       = 0.0
        self.payments          = {}
        self.total_paid_dzd    = 0.0
        self.is_forced_paid    = False
        self.vkb               = None
        self.weighted_wallet_plan = None
        self.weighted_wallet_conversions = []
        self._conversion_state_key = None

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

        self.init_ui()

    @staticmethod
    def _wallet_weight_balance(deposits) -> float:
        total_weight = 0.0
        for dep in deposits or []:
            amount = float(dep.get('amount') or 0)
            remaining = float(dep.get('remaining_amount') or 0)
            rate = float(dep.get('metal_rate_at_payment') or 0)
            purchased_weight = float(dep.get('purchased_weight') or 0)
            if rate > 0:
                total_weight += remaining / rate
            elif purchased_weight > 0 and amount > 0:
                total_weight += purchased_weight * (remaining / amount)
        return round(total_weight, 3)

    # ------------------------------------------------------------------
    # Window events
    # ------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        geom = QApplication.primaryScreen().availableGeometry()
        self.move((geom.width() - self.width()) // 2, 0)

    def show_virtual_keyboard(self):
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

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._ui.build_header_frame())
        layout.addWidget(self._ui.build_summary_strip())

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)

        self.table = self._ui.build_currencies_table()
        content_layout.addWidget(self.table)

        if self.wallet_balance > 0:
            content_layout.addWidget(self._ui.build_wallet_section_v2())

        layout.addWidget(content)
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
    def _deposit_remaining_amount(dep) -> float:
        remaining = dep.get('remaining_amount')
        if remaining is not None:
            return float(remaining)
        return float(dep.get('amount') or 0) - float(dep.get('used_amount') or 0)

    @staticmethod
    def _deposit_weight_for_amount(dep, amount_to_use: float) -> float:
        if amount_to_use <= 0:
            return 0.0
        rate = float(dep.get('metal_rate_at_payment') or 0)
        if rate > 0:
            return amount_to_use / rate

        amount = float(dep.get('amount') or 0)
        purchased_weight = float(dep.get('purchased_weight') or 0)
        if amount > 0 and purchased_weight > 0:
            return purchased_weight * (amount_to_use / amount)
        return 0.0

    def _build_wallet_usage_plan(self, wallet_used: float) -> Dict:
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
            entry = {
                'source_payment_id': dep.get('id'),
                'amount': round(amount_to_use, 2),
                'source_weight': round(weight_to_use, 3),
                'source_rate': float(dep.get('metal_rate_at_payment') or 0),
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
        self.spin_wallet.setValue(min(self.wallet_balance, self.net_to_pay_base))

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
        self._update_wallet_conversion_status()

        # Action button
        self._update_action_button(state)

        return state.total_collected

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
                    f"Solde libre utilise: {self.wallet_used:,.2f} DA. "
                    "Ce montant sortira du solde libre et sera lie aux produits."
                )
                self.lbl_wallet_conversion_status.setStyleSheet(
                    "color: #1e8449; font-size: 12px; font-weight: bold;"
                    "border: none; background: transparent;"
                )
            else:
                self.lbl_wallet_conversion_status.setText("Aucun solde libre utilise.")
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
                f"Solde libre par poids prevu apres repartition: "
                f"{plan['weighted_amount']:,.2f} DA / {plan['weighted_weight']:.3f} g source. "
                "Il sera lie aux produits choisis."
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
                f"Solde libre prepare: {plan['weighted_amount']:,.2f} DA -> "
                f"{total_product_weight:.3f} g produit. Il sera lie a la facture."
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
            f"Solde libre par poids a preparer: {plan['weighted_amount']:,.2f} DA / "
            f"{plan['weighted_weight']:.3f} g source. Il sera lie aux produits."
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
            self.lbl_weight_info.setText("✅ Payé en totalité")
            self.lbl_weight_info.setStyleSheet("color: #2ecc71; font-size: 14px; font-weight: bold;")
        elif not state.is_fully_paid:
            self.lbl_weight_info.setText(f"⚠️ Dette (Reste à payer) : {state.remaining_grams:.3f} g")
            self.lbl_weight_info.setStyleSheet("color: #e74c3c; font-size: 14px; font-weight: bold;")
        else:
            self.lbl_weight_info.setText("")

    def _update_action_button(self, state: PaymentState):
        if not hasattr(self, 'btn_main_action'):
            return

        if not state.is_fully_paid:
            # Partial payment — debt remains
            if self.total_weight > 0:
                self.btn_main_action.setText(
                    f"Creer un versement ({state.remaining_grams:.3f} g reste)"
                )
            else:
                self.btn_main_action.setText("Creer un versement")
            self.btn_main_action.setStyleSheet(
                "background-color: #f39c12; color: white; border-radius: 8px;"
                "font-size: 15px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            self.btn_force_paid.setText(
                f"Liquider sans Dette\n(+{state.remaining:,.0f} DA Remise)"
            )
            self.btn_force_paid.show()

        elif state.has_change:
            # Overpaid — change to return
            self.btn_main_action.setText(
                f"Confirmer la facture payee - Rendu {state.change_amount:,.2f} DA"
            )
            self.btn_main_action.setStyleSheet(
                "background-color: #2980b9; color: white; border-radius: 8px;"
                "font-size: 16px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            self.btn_force_paid.hide()

        else:
            # Exact payment
            self.btn_main_action.setText("Confirmer la facture payee")
            self.btn_main_action.setStyleSheet(
                "background-color: #27ae60; color: white; border-radius: 8px;"
                "font-size: 18px; font-weight: bold;"
            )
            self.btn_main_action.setEnabled(True)
            self.btn_force_paid.hide()

    def _prepare_cart_allocations(self, total_value: float, extra_discount: float, remaining: float) -> bool:
        if self.is_forced_paid or remaining <= self.calculator.tolerance:
            for item in self.cart_items:
                price = float(item.get('cart_line_total', 0))
                is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
                item['allocated_payment'] = price
                item['item_status'] = "LIVRÉ"
                item['allocated_paid_weight'] = (
                    float(item.get('cart_sold_weight', 0)) if is_weight else 0.0
                )
                item['remaining_weight'] = 0.0
            return True

        total_brut = self.net_to_pay_base + self.discount_base
        discount_ratio = (self.net_to_pay_base / total_brut) if total_brut > 0 else 1.0

        for item in self.cart_items:
            if 'original_cart_line_total' not in item:
                item['original_cart_line_total'] = float(item.get('cart_line_total', 0))
            item['cart_line_total'] = float(item['original_cart_line_total']) * discount_ratio

        try:
            from ..payment_distribution_dialog import PaymentDistributionDialog
        except ImportError:
            from ui.widgets.sales.payment_distribution_dialog import PaymentDistributionDialog

        if not PaymentDistributionDialog.requires_distribution(self.cart_items, total_value):
            for item in self.cart_items:
                item['cart_line_total'] = item['original_cart_line_total']
            MultiCurrencyPaymentDialog._prepare_zero_payment_allocations(self)
            return total_value > 0.05

        dist = PaymentDistributionDialog(self.cart_items, total_value, self)
        if dist.exec() != QDialog.Accepted:
            for item in self.cart_items:
                item['cart_line_total'] = item['original_cart_line_total']
            return False

        for item in self.cart_items:
            item['cart_line_total'] = item['original_cart_line_total']
        return True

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
        lines = [
            f"Montant facture: {self.net_to_pay_base:,.2f} DA",
            f"Caisse: {self.total_paid_dzd:,.2f} DA",
        ]
        if self.wallet_used > 0:
            lines.append(f"Solde libre utilise: {self.wallet_used:,.2f} DA")
            lines.append("Ce montant sortira du solde libre et sera lie aux produits.")
        else:
            lines.append("Solde libre utilise: 0.00 DA")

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
        elif remaining < -self.calculator.tolerance:
            lines.append(f"Rendu monnaie: {abs(remaining):,.2f} DA")

        title = "Creer un versement" if is_partial else "Confirmation facture payee"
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

        extra_discount = self.calculator.extra_discount_for_force_paid(
            self.total_paid_dzd, self.wallet_used
        ) if self.is_forced_paid else 0.0

        total_value = self.total_paid_dzd + self.wallet_used
        remaining = self.net_to_pay_base - (total_value + extra_discount)

        if self.is_forced_paid or remaining <= self.calculator.tolerance:
            for item in self.cart_items:
                price    = float(item.get('cart_line_total', 0))
                is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
                item['allocated_payment']  = price
                item['item_status']        = "LIVRÉ"
                item['allocated_paid_weight'] = float(item.get('cart_sold_weight', 0)) if is_weight else 0.0
                item['remaining_weight']   = 0.0
        else:
            # ---------------------------------------------------------
            # 🟢 التعديل الجديد: تطبيق التخفيض مؤقتاً لواجهة التوزيع
            # ---------------------------------------------------------
            total_brut = self.net_to_pay_base + self.discount_base
            discount_ratio = (self.net_to_pay_base / total_brut) if total_brut > 0 else 1.0

            # 1. نحفظ السعر الأصلي ونطبق السعر الصافي
            for item in self.cart_items:
                if 'original_cart_line_total' not in item:
                    item['original_cart_line_total'] = float(item.get('cart_line_total', 0))
                item['cart_line_total'] = float(item['original_cart_line_total']) * discount_ratio

            try:
                from ..payment_distribution_dialog import PaymentDistributionDialog
            except ImportError:
                from ui.widgets.sales.payment_distribution_dialog import PaymentDistributionDialog

            needs_distribution = PaymentDistributionDialog.requires_distribution(self.cart_items, total_value)
            if not needs_distribution:
                for item in self.cart_items:
                    item['cart_line_total'] = item['original_cart_line_total']
                self._prepare_zero_payment_allocations()

            # 2. نفتح واجهة التوزيع (الآن ستقرأ الأسعار المخفضة بشكل صحيح)
            dist = PaymentDistributionDialog(self.cart_items, total_value, self) if needs_distribution else None
            
            if dist is not None and dist.exec() != QDialog.Accepted:
                # 3. إذا ألغى المستخدم التوزيع، نسترجع الأسعار الأصلية
                for item in self.cart_items:
                    item['cart_line_total'] = item['original_cart_line_total']
                return
            
            # 4. إذا تمت الموافقة، نسترجع الأسعار الأصلية أيضاً
            # لمنع حدوث "تخفيض مزدوج" لاحقاً في pos_checkout_manager
            for item in self.cart_items:
                item['cart_line_total'] = item['original_cart_line_total']
            # ---------------------------------------------------------

        if not self._ensure_weighted_wallet_conversion():
            return

        self.calculate_current_state()
        if not self._confirm_final_payment(extra_discount):
            return

        # Save updated exchange rates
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
