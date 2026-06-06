# ui/widgets/sales/advanced_payment_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QDateTimeEdit, 
    QDoubleSpinBox, QPushButton, QLabel, QFrame, QHBoxLayout, 
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, QMessageBox, QGroupBox, QApplication
)
from PySide6.QtCore import QDateTime, Qt

# Import the virtual keyboard dialog
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.widgets.sales.POS.pos_checkout_manager import POSCheckoutManager
from ui.widgets.sales.POS.pos_reserved_item_handler import POSReservedItemHandler

PERM_VERSEMENT_ADD = "act_versement_add"


class AdvancedPaymentDialog(QDialog):
    """
    Advanced Payment Dialog: Allows recording historical sales and payments with old gold prices
    with support for 3 types of discounts (percentage, value, final price).
    """
    _available_free_balances = POSCheckoutManager._available_free_balances
    _deposit_remaining_amount = staticmethod(POSCheckoutManager._deposit_remaining_amount)
    _deposit_weight_for_amount = staticmethod(POSCheckoutManager._deposit_weight_for_amount)
    _build_wallet_usage_plan = POSCheckoutManager._build_wallet_usage_plan
    _confirm_weighted_wallet_conversion = POSCheckoutManager._confirm_weighted_wallet_conversion
    _apply_weighted_wallet_conversion_result = POSCheckoutManager._apply_weighted_wallet_conversion_result
    _assign_weighted_wallet_sources = POSCheckoutManager._assign_weighted_wallet_sources
    _positive_source_payment_id = staticmethod(POSCheckoutManager._positive_source_payment_id)
    _positive_source_free_versement_id = staticmethod(POSCheckoutManager._positive_source_free_versement_id)
    _converted_wallet_source_amounts = POSCheckoutManager._converted_wallet_source_amounts
    _converted_free_versement_amounts = POSCheckoutManager._converted_free_versement_amounts
    _item_weight_for_payment_amount = staticmethod(POSCheckoutManager._item_weight_for_payment_amount)
    _assign_wallet_sources_to_items = POSCheckoutManager._assign_wallet_sources_to_items
    _item_wallet_amount = staticmethod(POSCheckoutManager._item_wallet_amount)
    _item_wallet_paid_weight = staticmethod(POSCheckoutManager._item_wallet_paid_weight)
    _item_cash_amount = POSCheckoutManager._item_cash_amount
    _record_versement_cash_payments = POSCheckoutManager._record_versement_cash_payments
    _record_versement_wallet_payments = POSCheckoutManager._record_versement_wallet_payments
    _consume_wallet = POSCheckoutManager._consume_wallet
    _item_purity = staticmethod(POSCheckoutManager._item_purity)
    get_old_sale_id = POSReservedItemHandler.get_old_sale_id
    _record_reserved_product_payment = POSReservedItemHandler._record_reserved_product_payment
    _offer_facture_for_completed_versement = POSReservedItemHandler._offer_facture_for_completed_versement
    _apply_versement_to_old_sale = POSReservedItemHandler._apply_versement_to_old_sale

    def __init__(self, client_data, cart_items, manager, session_info, parent=None,
                 allow_cash_payment=True):
        super().__init__(parent)
        self.setWindowTitle(f"Paiement Avancé (Historique) - {client_data.get('name')}")
        self.resize(1050, 800)
        
        self.manager = manager
        self.client_id = client_data['id']
        self.cart_items = cart_items
        self.session_info = session_info
        self.allow_cash_payment = bool(allow_cash_payment)
        
        # Active discount mode to prevent recursion
        self.active_discount_mode = 'VALUE'
        self.vkb = None
        self.available_deposits = self._load_available_free_balances()
        self.wallet_balance = round(sum(
            self._deposit_remaining_amount(dep)
            for dep in self.available_deposits
        ), 2)
        self.wallet_weight_balance = round(sum(
            self._deposit_weight_for_amount(dep, self._deposit_remaining_amount(dep))
            for dep in self.available_deposits
        ), 3)
        self.manual_wallet_plan = None
        self.weighted_wallet_plan = None
        self.weighted_wallet_conversions = []
        self._updating_wallet_spin = False
        
        # Fetch available purities
        self.metal_purities = {}
        try:
            metals = self.manager.metal_types.get_all_metal_types()
            for m in metals:
                self.metal_purities[m['id']] = float(m['purity_value'])
        except: pass
        
        self.init_ui()

    def _load_available_free_balances(self):
        try:
            return list(self._available_free_balances(self.client_id) or [])
        except Exception:
            return []

    @staticmethod
    def _positive_source_payment_id(entry):
        if isinstance(entry, dict):
            entry = entry.get('source_payment_id')
        try:
            source_id = int(entry or 0)
        except (TypeError, ValueError):
            source_id = 0
        return source_id if source_id > 0 else None

    @staticmethod
    def _positive_source_free_versement_id(entry):
        if isinstance(entry, dict):
            entry = entry.get('source_free_versement_id')
        try:
            source_id = int(entry or 0)
        except (TypeError, ValueError):
            source_id = 0
        return source_id if source_id > 0 else None

    def showEvent(self, event):
        """Position the dialog at the top edge of the screen"""
        super().showEvent(event)
        geom = QApplication.primaryScreen().availableGeometry()
        self.move((geom.width() - self.width()) // 2, 0)

    def show_virtual_keyboard(self):
        """Display the virtual keyboard"""
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def _close_keyboard(self):
        """Close the virtual keyboard if it's open"""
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

    def create_numpad_button(self, spinbox, title="Saisie"):
        button = QPushButton("123")
        button.setToolTip("Pavé numérique")
        apply_touch_button_defaults(button)
        button.clicked.connect(lambda: self.open_numpad_for_spinbox(spinbox, title))
        return button

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # ==========================================
        # 1. Base Settings (Gold and Date)
        # ==========================================
        group_base = QGroupBox("1. Date et Cours de l'Or (Brut)")
        group_base.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #bdc3c7; border-radius: 6px; margin-top: 10px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #2c3e50; }")
        lay_base = QHBoxLayout(group_base)
        
        self.date_edit = QDateTimeEdit(QDateTime.currentDateTime())
        self.date_edit.setCalendarPopup(True)
        apply_touch_input_defaults(self.date_edit)
        
        self.combo_ref_metal = QComboBox()
        apply_touch_input_defaults(self.combo_ref_metal)
        for mid, purity in self.metal_purities.items():
            self.combo_ref_metal.addItem(f"Réf ({purity})", purity)
        self.combo_ref_metal.setCurrentText("Réf (750.0)")
        
        self.spin_ref_price = QDoubleSpinBox()
        self.spin_ref_price.setRange(0, 1000000)
        self.spin_ref_price.setSuffix(" DA/g")
        apply_touch_input_defaults(self.spin_ref_price)
        self.spin_ref_price.setStyleSheet("font-weight: bold; color: #2980b9; font-size: 16px;")
        if self.cart_items:
            self.spin_ref_price.setValue(float(self.cart_items[0].get('metal_cost_per_gram', 0)))

        lay_base.addWidget(QLabel("Date:"))
        lay_base.addWidget(self.date_edit)
        lay_base.addStretch()
        lay_base.addWidget(QLabel("Cours de Référence:"))
        lay_base.addWidget(self.combo_ref_metal)
        lay_base.addWidget(self.spin_ref_price)
        lay_base.addWidget(self.create_numpad_button(self.spin_ref_price, "Cours de reference"))
        layout.addWidget(group_base)

        # ==========================================
        # 2. Discounts and Final Price
        # ==========================================
        group_discount = QGroupBox("2. Remises et Prix Final")
        group_discount.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #e67e22; border-radius: 6px; margin-top: 10px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #d35400; }")
        lay_discount = QHBoxLayout(group_discount)

        self.spin_discount_pct = QDoubleSpinBox()
        self.spin_discount_pct.setRange(0, 100)
        self.spin_discount_pct.setSuffix(" %")
        apply_touch_input_defaults(self.spin_discount_pct)
        
        self.spin_discount_value = QDoubleSpinBox()
        self.spin_discount_value.setRange(0, 10000000)
        self.spin_discount_value.setSuffix(" DA")
        apply_touch_input_defaults(self.spin_discount_value)
        self.spin_discount_value.setStyleSheet("color: #c0392b; font-size: 16px;")

        self.spin_final_price = QDoubleSpinBox()
        self.spin_final_price.setRange(0, 100000000)
        self.spin_final_price.setSuffix(" DA")
        apply_touch_input_defaults(self.spin_final_price)
        self.spin_final_price.setStyleSheet("font-size: 18px; font-weight: bold; color: #27ae60; border: 2px solid #2ecc71;")

        lay_discount.addWidget(QLabel("Remise (%):"))
        lay_discount.addWidget(self.spin_discount_pct)
        lay_discount.addWidget(self.create_numpad_button(self.spin_discount_pct, "Remise pourcentage"))
        lay_discount.addWidget(QLabel("Remise (Valeur):"))
        lay_discount.addWidget(self.spin_discount_value)
        lay_discount.addWidget(self.create_numpad_button(self.spin_discount_value, "Remise valeur"))
        lay_discount.addStretch()
        lay_discount.addWidget(QLabel("PRIX FINAL (NET):"))
        lay_discount.addWidget(self.spin_final_price)
        lay_discount.addWidget(self.create_numpad_button(self.spin_final_price, "Prix final"))
        layout.addWidget(group_discount)

        # ==========================================
        # 3. Actual Payment
        # ==========================================
        group_payment = QGroupBox("3. Montant Versé Aujourd'hui")
        group_payment.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #27ae60; border-radius: 6px; margin-top: 10px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #27ae60; }")
        lay_payment = QHBoxLayout(group_payment)
        
        self.spin_total_paid = QDoubleSpinBox()
        self.spin_total_paid.setRange(0, 10000000)
        self.spin_total_paid.setSuffix(" DA")
        apply_touch_input_defaults(self.spin_total_paid)
        self.spin_total_paid.setStyleSheet("font-size: 20px; font-weight: bold; color: white; background-color: #2c3e50; border-radius: 4px;")

        self.spin_wallet = QDoubleSpinBox()
        self.spin_wallet.setRange(0, max(0.0, self.wallet_balance))
        self.spin_wallet.setSuffix(" DA")
        self.spin_wallet.setEnabled(self.wallet_balance > 0.005)
        apply_touch_input_defaults(self.spin_wallet)
        self.spin_wallet.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50; background-color: #ecf0f1; border-radius: 4px;")
        btn_wallet_max = QPushButton("Max")
        btn_wallet_max.setEnabled(self.wallet_balance > 0.005)
        btn_wallet_max.setToolTip("Utiliser le solde libre disponible")
        apply_touch_button_defaults(btn_wallet_max)
        btn_wallet_max.clicked.connect(self.use_max_wallet)
        btn_wallet_detail = QPushButton("Detailler")
        btn_wallet_detail.setEnabled(self.wallet_balance > 0.005)
        btn_wallet_detail.setToolTip("Choisir les sources du versement libre")
        apply_touch_button_defaults(btn_wallet_detail)
        btn_wallet_detail.clicked.connect(self.open_wallet_source_selection)
        wallet_info = QLabel(
            f"Solde libre: {self.wallet_balance:,.2f} DA"
            + (f" | {self.wallet_weight_balance:.3f} g" if self.wallet_weight_balance > 0.0005 else "")
        )
        wallet_info.setStyleSheet("color: #2c3e50; font-weight: bold;")
        self.lbl_wallet_detail = QLabel("")
        self.lbl_wallet_detail.setStyleSheet("color: #596275; font-size: 12px;")

        self.lbl_cash_payment = QLabel("Espèces / caisse :")
        self.btn_cash_numpad = self.create_numpad_button(self.spin_total_paid, "Montant verse")
        lay_payment.addWidget(self.lbl_cash_payment)
        lay_payment.addWidget(self.spin_total_paid, 1)
        lay_payment.addWidget(self.btn_cash_numpad)
        lay_payment.addWidget(QLabel("Versement libre :"))
        lay_payment.addWidget(self.spin_wallet, 1)
        lay_payment.addWidget(btn_wallet_max)
        lay_payment.addWidget(btn_wallet_detail)
        lay_payment.addWidget(wallet_info)
        lay_payment.addWidget(self.lbl_wallet_detail)
        layout.addWidget(group_payment)

        if not self.allow_cash_payment:
            self.spin_total_paid.setValue(0.0)
            self.spin_total_paid.setEnabled(False)
            self.lbl_cash_payment.hide()
            self.spin_total_paid.hide()
            self.btn_cash_numpad.hide()

        # ==========================================
        # 4. Details Table & Summary
        # ==========================================
        self.table = QTableWidget(len(self.cart_items), 8)
        apply_touch_table_defaults(self.table)
        self.table.setHorizontalHeaderLabels([
            "Article", "Poids (g)", "Prix/g Brut", "Prix/g Net", "Total Brut", "Total Net", "Poids Payé", "Versement Alloué"
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(45) # Increased row height for touch
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setStyleSheet("background-color: white; alternate-background-color: #f1f2f6; font-size: 14px;")
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)

        summary_frame = QFrame()
        summary_frame.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; padding: 10px;")
        summary_lay = QHBoxLayout(summary_frame)
        self.lbl_total_brut = QLabel("BRUT TOTAL: 0.00 DA")
        self.lbl_total_net = QLabel("NET TOTAL: 0.00 DA")
        self.lbl_total_w_paid = QLabel("POIDS PAYÉ: 0.000 g")
        for lbl in [self.lbl_total_brut, self.lbl_total_net, self.lbl_total_w_paid]:
            lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
            summary_lay.addWidget(lbl)
        layout.addWidget(summary_frame)

        # ==========================================
        # Action Buttons
        # ==========================================
        btns_lay = QHBoxLayout()
        
        btn_cancel = QPushButton("Annuler")
        apply_touch_button_defaults(btn_cancel)
        btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        btn_cancel.clicked.connect(self.reject)
        
        btn_kb = QPushButton("⌨️ Clavier")
        apply_touch_button_defaults(btn_kb)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        btn_save = QPushButton("✅ Enregistrer la Vente et l'Acompte")
        btn_save.setProperty("permission_key", PERM_VERSEMENT_ADD)
        btn_save.setProperty("permission_label", "Ajouter paiement ou versement")
        apply_touch_button_defaults(btn_save, primary=True)
        btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 16px; border-radius: 6px;")
        btn_save.clicked.connect(self.handle_save)
        
        btns_lay.addWidget(btn_cancel)
        btns_lay.addWidget(btn_kb)
        btns_lay.addWidget(btn_save)
        layout.addLayout(btns_lay)

        # ==========================================
        # Connect Signals
        # ==========================================
        self.spin_ref_price.valueChanged.connect(self.on_ref_price_changed)
        self.combo_ref_metal.currentIndexChanged.connect(self.on_ref_price_changed)
        
        self.spin_discount_pct.valueChanged.connect(self.on_pct_changed)
        self.spin_discount_value.valueChanged.connect(self.on_value_changed)
        self.spin_final_price.valueChanged.connect(self.on_final_changed)
        
        self.spin_total_paid.valueChanged.connect(self.update_table_and_calculations)
        self.spin_wallet.valueChanged.connect(self.on_wallet_changed)

        self.update_table_and_calculations()
        self.update_wallet_detail_label()

    def _has_ui_permission(self, permission_key: str) -> bool:
        permission_key = str(permission_key or "").strip()
        if not permission_key:
            return True
        widget = self
        while widget is not None:
            checker = getattr(widget, "has_permission", None)
            if callable(checker):
                try:
                    return bool(checker(permission_key))
                except Exception:
                    return False
            parent_getter = getattr(widget, "parentWidget", None)
            widget = parent_getter() if callable(parent_getter) else None
        return True

    # --- Discount Handling Functions ---
    def _wallet_used(self):
        spin_wallet = getattr(self, 'spin_wallet', None)
        if not spin_wallet:
            return 0.0
        return float(spin_wallet.value() or 0.0)

    def _cash_paid(self):
        if not getattr(self, 'allow_cash_payment', True):
            return 0.0
        spin_cash = getattr(self, 'spin_total_paid', None)
        if not spin_cash:
            return 0.0
        return float(spin_cash.value() or 0.0)

    @staticmethod
    def _wallet_plan_amount(plan):
        return round(
            sum(float(entry.get('amount') or 0.0) for entry in (plan or {}).get('entries', [])),
            2,
        )

    @staticmethod
    def _wallet_plan_weight(plan):
        return round(
            sum(
                float(entry.get('source_weight') or 0.0)
                for entry in (plan or {}).get('entries', [])
                if entry.get('is_weighted')
            ),
            3,
        )

    def _wallet_usage_plan(self, wallet_used):
        manual_plan = getattr(self, 'manual_wallet_plan', None)
        if manual_plan and abs(self._wallet_plan_amount(manual_plan) - float(wallet_used or 0.0)) <= 0.01:
            return manual_plan
        return self._build_wallet_usage_plan(wallet_used, getattr(self, 'available_deposits', []))

    def update_wallet_detail_label(self):
        label = getattr(self, 'lbl_wallet_detail', None)
        if not label:
            return
        wallet_used = AdvancedPaymentDialog._wallet_used(self)
        if wallet_used <= 0.005:
            label.setText("")
            return
        plan = self._wallet_usage_plan(wallet_used)
        source_count = len(plan.get('entries') or [])
        weight = self._wallet_plan_weight(plan)
        prefix = "Detail" if getattr(self, 'manual_wallet_plan', None) else "Auto"
        label.setText(
            f"{prefix}: {source_count} source(s)"
            + (f" | {weight:.3f} g" if weight > 0.0005 else "")
        )

    def on_wallet_changed(self):
        if not getattr(self, '_updating_wallet_spin', False):
            self.manual_wallet_plan = None
            self.weighted_wallet_plan = None
            self.weighted_wallet_conversions = []
        self.update_wallet_detail_label()
        self.update_table_and_calculations()

    def use_max_wallet(self):
        if not hasattr(self, 'spin_wallet'):
            return
        self.manual_wallet_plan = None
        remaining = max(0.0, float(self.spin_final_price.value() or 0.0) - self._cash_paid())
        self.spin_wallet.setValue(min(float(self.wallet_balance or 0.0), remaining))

    def open_wallet_source_selection(self):
        if not getattr(self, 'available_deposits', None):
            return
        from ui.widgets.sales.wallet_source_selection_dialog import WalletSourceSelectionDialog

        remaining_to_pay = max(
            0.0,
            float(self.spin_final_price.value() or 0.0) - self._cash_paid(),
        )
        current_plan = self._wallet_usage_plan(AdvancedPaymentDialog._wallet_used(self))
        dlg = WalletSourceSelectionDialog(
            self.available_deposits,
            max_amount=min(float(self.wallet_balance or 0.0), remaining_to_pay),
            current_plan=current_plan,
            parent=self,
        )
        if dlg.exec() != QDialog.Accepted:
            return
        self.manual_wallet_plan = dlg.get_plan()
        amount = self._wallet_plan_amount(self.manual_wallet_plan)
        self._updating_wallet_spin = True
        self.spin_wallet.setValue(amount)
        self._updating_wallet_spin = False
        self.update_wallet_detail_label()
        self.update_table_and_calculations()

    def on_ref_price_changed(self):
        # Keep the active discount mode to recalculate when gold price changes
        self.update_table_and_calculations()

    def on_pct_changed(self):
        self.active_discount_mode = 'PCT'
        self.update_table_and_calculations()

    def on_value_changed(self):
        self.active_discount_mode = 'VALUE'
        self.update_table_and_calculations()

    def on_final_changed(self):
        self.active_discount_mode = 'FINAL'
        self.update_table_and_calculations()

    def update_table_and_calculations(self):
        if not hasattr(self, 'table'): return

        ref_purity = self.combo_ref_metal.currentData() or 750.0
        ref_price = self.spin_ref_price.value()
        paid_total = self._cash_paid() + AdvancedPaymentDialog._wallet_used(self)
        
        total_brut_all = 0.0
        num_items = len(self.cart_items)
        
        # 1. Calculate raw price (Brut) for each item based on input gold price
        items_calc = []
        for item in self.cart_items:
            purity = self.metal_purities.get(item.get('metal_type_id'), 750.0)
            metal_cost = (ref_price / ref_purity) * purity
            labor = float(item.get('labor_cost_per_gram', 0))
            margin_raw = float(item.get('profit_margin', 0))
            
            if item.get('margin_type') == 'PERCENTAGE':
                margin = (metal_cost + labor) * (margin_raw / 100.0)
            else:
                margin = margin_raw
                
            unit_price_brut = metal_cost + labor + margin
            weight = float(item.get('cart_sold_weight', 1))
            line_brut = unit_price_brut * weight
            
            total_brut_all += line_brut
            items_calc.append({'unit_brut': unit_price_brut, 'line_brut': line_brut, 'weight': weight})

        # 2. Calculate discount details based on Active Mode
        if self.active_discount_mode == 'PCT':
            pct = self.spin_discount_pct.value()
            remise_val = total_brut_all * (pct / 100.0)
            final_val = total_brut_all - remise_val
        elif self.active_discount_mode == 'VALUE':
            remise_val = self.spin_discount_value.value()
            final_val = total_brut_all - remise_val
            pct = (remise_val / total_brut_all * 100.0) if total_brut_all > 0 else 0.0
        elif self.active_discount_mode == 'FINAL':
            final_val = self.spin_final_price.value()
            remise_val = total_brut_all - final_val
            pct = (remise_val / total_brut_all * 100.0) if total_brut_all > 0 else 0.0

        total_net_all = max(0, final_val)
        remise_val = max(0, remise_val)
        
        # 3. Block signals temporarily to update UI without infinite loops
        self.spin_discount_pct.blockSignals(True)
        self.spin_discount_value.blockSignals(True)
        self.spin_final_price.blockSignals(True)
        
        self.spin_discount_pct.setValue(max(0, min(100, pct)))
        self.spin_discount_value.setValue(remise_val)
        self.spin_final_price.setValue(total_net_all)
        
        self.spin_discount_pct.blockSignals(False)
        self.spin_discount_value.blockSignals(False)
        self.spin_final_price.blockSignals(False)

        # 4. Distribute discount and paid amount among table items
        discount_ratio = (total_net_all / total_brut_all) if total_brut_all > 0 else 1.0
        share_per_item = paid_total / num_items if num_items > 0 else 0
        total_w_paid_all = 0.0

        for row, (item, calc) in enumerate(zip(self.cart_items, items_calc)):
            unit_net = calc['unit_brut'] * discount_ratio
            line_net = calc['line_brut'] * discount_ratio
            
            allocated_payment = min(line_net, max(0.0, share_per_item))

            # Calculate actual paid weight
            purchased_w = allocated_payment / unit_net if unit_net > 0 else 0
            if purchased_w > calc['weight']: purchased_w = calc['weight']
            
            total_w_paid_all += purchased_w
            
            self.table.setItem(row, 0, QTableWidgetItem(item['name']))
            self.table.setItem(row, 1, QTableWidgetItem(f"{calc['weight']:.2f}"))
            self.table.setItem(row, 2, QTableWidgetItem(f"{calc['unit_brut']:,.2f}"))
            
            it_unit_net = QTableWidgetItem(f"{unit_net:,.2f}")
            it_unit_net.setForeground(Qt.darkBlue)
            self.table.setItem(row, 3, it_unit_net)
            
            self.table.setItem(row, 4, QTableWidgetItem(f"{calc['line_brut']:,.2f}"))
            self.table.setItem(row, 5, QTableWidgetItem(f"{line_net:,.2f}"))
            
            it_p_w = QTableWidgetItem(f"{purchased_w:.3f} g")
            it_p_w.setForeground(Qt.darkRed)
            self.table.setItem(row, 6, it_p_w)
            self.table.setItem(row, 7, QTableWidgetItem(f"{allocated_payment:,.2f}"))

            item['calculated_hist_unit_net'] = unit_net
            item['calculated_line_net'] = line_net
            item['cart_line_total'] = calc['line_brut']
            item['item_discount_ratio'] = discount_ratio
            item['allocated_payment'] = allocated_payment
            item['allocated_paid_weight'] = purchased_w
            item['calculated_purchased_weight'] = purchased_w
            item['calculated_item_discount'] = calc['line_brut'] - line_net
            item['wallet_source_applications'] = []
            item['weighted_wallet_amount'] = 0.0
            item['weighted_wallet_product_weight'] = 0.0
            item['weighted_wallet_source_weight'] = 0.0

        self.lbl_total_brut.setText(f"BRUT: {total_brut_all:,.2f} DA")
        self.lbl_total_net.setText(f"NET: {total_net_all:,.2f} DA")
        self.lbl_total_w_paid.setText(f"POIDS PAYÉ: {total_w_paid_all:.3f} g")

    def _line_net_for_item(self, item):
        line_net = float(item.get('calculated_line_net') or 0.0)
        if line_net > 0:
            return round(line_net, 2)
        unit_net = float(item.get('calculated_hist_unit_net') or 0.0)
        weight = float(item.get('cart_sold_weight') or item.get('weight') or 0.0)
        if unit_net > 0 and weight > 0:
            return round(unit_net * weight, 2)
        gross = float(item.get('cart_line_total') or 0.0)
        return round(gross * float(item.get('item_discount_ratio') or 1.0), 2)

    def _item_total_weight(self, item):
        if item.get('item_type', 'WEIGHT') != 'WEIGHT':
            return 0.0
        return float(item.get('cart_sold_weight') or item.get('weight') or item.get('sold_weight') or 0.0)

    def _payments_dict_for_cash(self, cash_paid):
        cash_paid = round(float(cash_paid or 0.0), 2)
        if cash_paid <= 0.005:
            return {}
        return {1: {'amount': cash_paid, 'rate': 1.0, 'code': 'DZD'}}

    def _advanced_versement_item_payload(self, item):
        total_amount = self._line_net_for_item(item)
        total_weight = self._item_total_weight(item)
        item_kind = 'WEIGHT' if total_weight > 0 else 'PRODUCT'
        return {
            'inventory_id': item.get('id') or item.get('inventory_id'),
            'item_kind': item_kind,
            'description': item.get('name') or item.get('product_name') or 'Article',
            'total_amount': total_amount,
            'total_weight': total_weight,
            'paid_weight': 0.0,
            'metal_type_id': item.get('metal_type_id'),
            'metal_purity': self._item_purity(item),
            'metal_rate_reference': (
                round(total_amount / total_weight, 2)
                if total_weight > 0 else float(item.get('calculated_hist_unit_net') or 0.0)
            ),
            'notes': 'Versement produit historique',
        }

    def _create_product_versement_for_available_item(self, item, payments_dict):
        total_amount = self._line_net_for_item(item)
        total_weight = self._item_total_weight(item)
        versement_id = self.manager.client_payments.create_versement(
            client_id=self.client_id,
            versement_type='VERSEMENT_PRODUIT',
            total_amount=total_amount,
            total_weight=total_weight,
            items=[self._advanced_versement_item_payload(item)],
            initial_payment_amount=0.0,
            currency_id=1,
            user_id=self.session_info['user_id'],
            notes='Versement produit historique',
        )
        if not versement_id:
            return None

        if not self._record_versement_wallet_payments(versement_id, [item]):
            return None

        cash_amount = self._item_cash_amount(item)
        if cash_amount > 0.005:
            paid_weight = max(
                0.0,
                float(item.get('allocated_paid_weight') or item.get('calculated_purchased_weight') or 0.0)
                - self._item_wallet_paid_weight(item),
            )
            if not self._record_versement_cash_payments(
                versement_id,
                cash_amount,
                paid_weight,
                payments_dict,
                self.client_id,
                f"Versement produit historique #{versement_id}",
                inventory_id=item.get('id') or item.get('inventory_id'),
            ):
                return None
        return versement_id

    def _lookup_latest_client_payment_id(self, sale_id, inventory_id):
        if not sale_id or not inventory_id:
            return None
        with self.manager.db.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id
                FROM ClientPayments
                WHERE client_id = %s
                  AND sale_id = %s
                  AND inventory_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (self.client_id, sale_id, inventory_id))
            p_row = cursor.fetchone()
            if not p_row:
                return None
            return p_row.get('id') if isinstance(p_row, dict) else p_row[0]

    def _lookup_latest_versement_payment_id(self, versement_id):
        if not versement_id:
            return None
        with self.manager.db.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id
                FROM ClientVersementPayments
                WHERE versement_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (versement_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return row.get('id') if isinstance(row, dict) else row[0]

    def _apply_historic_dates(self, hist_datetime, sale_id=None, payment_id=None,
                              transaction_id=None, versement_id=None,
                              versement_payment_id=None):
        if not getattr(self.manager, 'db', None):
            return
        with self.manager.db.get_db_connection() as conn:
            cursor = conn.cursor()
            if payment_id:
                cursor.execute(
                    "UPDATE ClientPayments SET payment_date=%s WHERE id=%s",
                    (hist_datetime, payment_id),
                )
            if transaction_id:
                cursor.execute(
                    "UPDATE MoneyTransactions SET transaction_date=%s WHERE id=%s",
                    (hist_datetime, transaction_id),
                )
            if sale_id:
                cursor.execute("UPDATE Sales SET sale_date=%s WHERE id=%s", (hist_datetime, sale_id))
            if versement_id and versement_payment_id:
                cursor.execute("""
                    UPDATE ClientVersements
                    SET updated_at=%s
                    WHERE id=%s
                """, (hist_datetime, versement_id))
                cursor.execute("""
                    UPDATE ClientVersementPayments
                    SET payment_date=%s, created_at=%s, updated_at=%s
                    WHERE id=%s
                """, (hist_datetime, hist_datetime, hist_datetime, versement_payment_id))
                cursor.execute("""
                    UPDATE MoneyTransactions
                    SET transaction_date=%s
                    WHERE related_client_versement_payment_id=%s
                """, (hist_datetime, versement_payment_id))
            elif versement_id:
                cursor.execute("""
                    UPDATE ClientVersements
                    SET opened_at=%s, created_at=%s, updated_at=%s
                    WHERE id=%s
                """, (hist_datetime, hist_datetime, hist_datetime, versement_id))
                cursor.execute("""
                    UPDATE ClientVersementPayments
                    SET payment_date=%s, created_at=%s, updated_at=%s
                    WHERE versement_id=%s
                """, (hist_datetime, hist_datetime, hist_datetime, versement_id))
                cursor.execute("""
                    UPDATE MoneyTransactions
                    SET transaction_date=%s
                    WHERE related_client_versement_id=%s
                """, (hist_datetime, versement_id))
            conn.commit()

    def handle_save(self):
        if not AdvancedPaymentDialog._has_ui_permission(self, PERM_VERSEMENT_ADD):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de creer ou completer un versement.")
            return
        update = getattr(self, 'update_table_and_calculations', None)
        if callable(update):
            update()

        cash_paid = self._cash_paid()
        wallet_used = AdvancedPaymentDialog._wallet_used(self)
        paid_total = cash_paid + wallet_used
        if paid_total <= 0:
            QMessageBox.warning(self, "Erreur", "Le montant versé doit être supérieur à 0.")
            return

        hist_datetime = self.date_edit.dateTime().toString("yyyy-MM-dd HH:mm:ss")
        total_net_text = self.lbl_total_net.text() if hasattr(self, 'lbl_total_net') else ""
        paid_weight_text = self.lbl_total_w_paid.text() if hasattr(self, 'lbl_total_w_paid') else ""

        summary = (
            f"Date: {hist_datetime}\n"
            f"Articles: {len(self.cart_items)}\n"
            f"Espèces: {cash_paid:,.2f} DA\n"
            f"Versement libre utilisé: {wallet_used:,.2f} DA\n"
            f"Total payé: {paid_total:,.2f} DA\n"
            f"{total_net_text}\n"
            f"{paid_weight_text}\n\n"
            "Paiement complet: facture. Paiement partiel: versement produit."
        )
        confirm = QMessageBox.question(
            self,
            "Confirmer la vente historique",
            summary + "\n\nVoulez-vous enregistrer cette operation ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm == QMessageBox.No: return

        try:
            num_items = len(self.cart_items)
            if num_items <= 0:
                QMessageBox.warning(self, "Erreur", "Aucun article a enregistrer.")
                return

            wallet_plan = (
                self._wallet_usage_plan(wallet_used)
                if wallet_used > 0.005 else {'weighted_amount': 0.0, 'weighted_weight': 0.0, 'entries': []}
            )
            self.weighted_wallet_plan = wallet_plan
            if wallet_plan.get('weighted_amount', 0.0) > 0:
                if not self._confirm_weighted_wallet_conversion(wallet_plan):
                    return
            if wallet_used > 0.005:
                self._assign_wallet_sources_to_items(self.cart_items, wallet_plan)

            payments_dict = self._payments_dict_for_cash(cash_paid)
            last_sale_id = None

            for item in self.cart_items:
                status = item.get('status')
                sale_id = None
                payment_id = None
                trans_id = None
                success = False
                allocated_payment = round(float(item.get('allocated_payment') or 0.0), 2)
                line_net = self._line_net_for_item(item)
                is_full_item_payment = allocated_payment >= (line_net - 0.05)
                
                # A. Available item: Create new invoice
                if status == 'Available':
                    if is_full_item_payment:
                        sale_item = dict(item)
                        sale_item['selling_price'] = line_net
                        sale_item['weight'] = self._item_total_weight(item)
                        sale_item['allocated_payment'] = line_net

                        success, sale_id = self.manager.sales.create_sale_transaction(
                            client_id=self.client_id,
                            items=[sale_item],
                            discount=item.get('calculated_item_discount', 0),
                            paid_amount=line_net
                        )
                        if success:
                            last_sale_id = sale_id
                            cash_amount = self._item_cash_amount(item)
                            if cash_amount > 0.005:
                                trans_id = self.manager.cash_box.add_transaction(
                                    location_id=self.session_info.get('location_id', 2),
                                    currency_id=1,
                                    amount=cash_amount,
                                    transaction_type='SALE',
                                    description=f"Vente Hist. - {item['barcode']}",
                                    session_id=self.session_info.get('id'),
                                    related_sale_id=sale_id,
                                    client_id=self.client_id,
                                    client_operation_type='FACTURE_VENTE',
                                )
                            self._apply_historic_dates(hist_datetime, sale_id=sale_id, transaction_id=trans_id)
                    else:
                        versement_id = self._create_product_versement_for_available_item(item, payments_dict)
                        success = bool(versement_id)
                        if success:
                            self._apply_historic_dates(hist_datetime, versement_id=versement_id)

                # B. Reserved item: Update old debts
                elif status == 'Partially_Sold':
                    sale_id = item.get('original_sale_id') or (
                        None if item.get('client_versement_id')
                        else self.manager.sale_items.get_latest_sale_id_for_item(item['id'])
                    )
                    if not sale_id and not item.get('client_versement_id'):
                        success = False
                    else:
                        item['_old_sale_id'] = sale_id
                        success = bool(
                            self._apply_versement_to_old_sale(
                                self.client_id,
                                item,
                                allocated_payment,
                                sale_id,
                            )
                        )
                    if success and item.get('client_versement_id'):
                        versement_payment_id = self._lookup_latest_versement_payment_id(
                            item.get('client_versement_id')
                        )
                        self._apply_historic_dates(
                            hist_datetime,
                            versement_id=item.get('client_versement_id'),
                            versement_payment_id=versement_payment_id,
                        )
                    elif success:
                        payment_id = self._lookup_latest_client_payment_id(sale_id, item['id'])
                        cash_amount = self._item_cash_amount(item)
                        if cash_amount > 0.005:
                            trans_id = self.manager.cash_box.add_transaction(
                                location_id=self.session_info.get('location_id', 2),
                                currency_id=1,
                                amount=cash_amount,
                                transaction_type='DEBT_PAYMENT',
                                description=f"Acompte Hist. - {item['barcode']}",
                                session_id=self.session_info.get('id'),
                                related_payment_id=payment_id,
                                related_sale_id=sale_id,
                                client_id=self.client_id,
                                client_operation_type='VERSEMENT_PRODUIT',
                            )
                        self._apply_historic_dates(
                            hist_datetime,
                            sale_id=sale_id,
                            payment_id=payment_id,
                            transaction_id=trans_id,
                        )

                # C. Register cashbox and modify dates
                if not success:
                    raise RuntimeError(f"Echec d'enregistrement du versement pour {item.get('name', 'article')}.")

            if wallet_used > 0.005:
                self._consume_wallet(
                    self.client_id,
                    wallet_used,
                    getattr(self, 'available_deposits', []),
                    last_sale_id,
                    already_consumed_sources=self._converted_wallet_source_amounts(self.cart_items),
                    already_consumed_free_versements=self._converted_free_versement_amounts(self.cart_items),
                )

            QMessageBox.information(self, "Succès", "Vente historique enregistrée avec succès.")
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Échec de la sauvegarde: {str(e)}")
