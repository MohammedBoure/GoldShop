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

class AdvancedPaymentDialog(QDialog):
    """
    Advanced Payment Dialog: Allows recording historical sales and payments with old gold prices
    with support for 3 types of discounts (percentage, value, final price).
    """
    def __init__(self, client_data, cart_items, manager, session_info, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Paiement Avancé (Historique) - {client_data.get('name')}")
        self.resize(1050, 800)
        
        self.manager = manager
        self.client_id = client_data['id']
        self.cart_items = cart_items
        self.session_info = session_info
        
        # Active discount mode to prevent recursion
        self.active_discount_mode = 'VALUE'
        self.vkb = None
        
        # Fetch available purities
        self.metal_purities = {}
        try:
            metals = self.manager.metal_types.get_all_metal_types()
            for m in metals:
                self.metal_purities[m['id']] = float(m['purity_value'])
        except: pass
        
        self.init_ui()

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
        
        lay_payment.addWidget(QLabel("Ce que le client verse pour cette opération :"))
        lay_payment.addWidget(self.spin_total_paid, 1)
        lay_payment.addWidget(self.create_numpad_button(self.spin_total_paid, "Montant verse"))
        layout.addWidget(group_payment)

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

        self.update_table_and_calculations()

    # --- Discount Handling Functions ---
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
        paid_total = self.spin_total_paid.value()
        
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
            
            # Calculate actual paid weight
            purchased_w = share_per_item / unit_net if unit_net > 0 else 0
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
            self.table.setItem(row, 7, QTableWidgetItem(f"{share_per_item:,.2f}"))

            item['calculated_hist_unit_net'] = unit_net
            item['calculated_purchased_weight'] = purchased_w
            item['calculated_item_discount'] = calc['line_brut'] - line_net

        self.lbl_total_brut.setText(f"BRUT: {total_brut_all:,.2f} DA")
        self.lbl_total_net.setText(f"NET: {total_net_all:,.2f} DA")
        self.lbl_total_w_paid.setText(f"POIDS PAYÉ: {total_w_paid_all:.3f} g")

    def handle_save(self):
        paid_total = self.spin_total_paid.value()
        if paid_total <= 0:
            QMessageBox.warning(self, "Erreur", "Le montant versé doit être supérieur à 0.")
            return

        hist_datetime = self.date_edit.dateTime().toString("yyyy-MM-dd HH:mm:ss")
        total_net_text = self.lbl_total_net.text() if hasattr(self, 'lbl_total_net') else ""
        paid_weight_text = self.lbl_total_w_paid.text() if hasattr(self, 'lbl_total_w_paid') else ""

        summary = (
            f"Date: {hist_datetime}\n"
            f"Articles: {len(self.cart_items)}\n"
            f"Montant verse: {paid_total:,.2f} DA\n"
            f"{total_net_text}\n"
            f"{paid_weight_text}\n\n"
            "Cette operation enregistre la vente et un acompte seulement si le paiement est partiel."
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

            share_amount = paid_total / num_items

            for item in self.cart_items:
                status = item.get('status')
                sale_id = None
                payment_id = None
                success = False
                
                # A. Available item: Create new invoice
                if status == 'Available':
                    sale_item = dict(item)
                    sale_item['selling_price'] = item['calculated_hist_unit_net'] * item['cart_sold_weight']
                    sale_item['weight'] = item['cart_sold_weight']
                    sale_item['allocated_payment'] = share_amount
                    
                    success, sale_id = self.manager.sales.create_sale_transaction(
                        client_id=self.client_id,
                        items=[sale_item],
                        discount=item.get('calculated_item_discount', 0),
                        paid_amount=share_amount
                    )
                    
                    if success:
                        line_net = float(item['calculated_hist_unit_net']) * float(item['cart_sold_weight'])
                        if share_amount < (line_net - 0.05):
                            payment_id = self.manager.client_payments.add_payment(
                                client_id=self.client_id,
                                amount=share_amount,
                                payment_type='ACOMPTE_PRODUIT',
                                sale_id=sale_id,
                                inventory_id=item['id'],
                                user_id=self.session_info['user_id'],
                                notes=f"Acompte historique: {item['name']}",
                                metal_rate_at_payment=item.get('calculated_hist_unit_net', 0),
                                purchased_weight=item.get('calculated_purchased_weight', 0)
                            )
                            if payment_id:
                                success = self.manager.client_payments.consume_payment(payment_id, share_amount)
                            if not payment_id or not success:
                                success = False

                # B. Reserved item: Update old debts
                elif status == 'Partially_Sold':
                    sale_id = self.manager.sale_items.get_latest_sale_id_for_item(item['id'])
                    success = self.manager.sales.process_reserved_item_payment(
                        client_id=self.client_id,
                        inventory_id=item['id'],
                        old_sale_id=sale_id,
                        amount_paid=share_amount,
                        applied_discount=item.get('calculated_item_discount', 0),
                        paid_weight=item.get('calculated_purchased_weight', 0),
                        metal_rate=item.get('calculated_hist_unit_net', 0),
                        user_id=self.session_info['user_id'],
                        item_name=item['name']
                    )
                    if success:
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
                            """, (self.client_id, sale_id, item['id']))
                            p_row = cursor.fetchone()
                            if p_row:
                                payment_id = p_row[0]

                # C. Register cashbox and modify dates
                if not success:
                    raise RuntimeError(f"Echec d'enregistrement du versement pour {item.get('name', 'article')}.")

                if success:
                    cash_description_prefix = "Acompte Hist." if payment_id else "Vente Hist."
                    trans_id = self.manager.cash_box.add_transaction(
                        location_id=self.session_info.get('location_id', 2),
                        currency_id=1,
                        amount=share_amount,
                        transaction_type='SALE',
                        description=f"{cash_description_prefix} - {item['barcode']}",
                        session_id=self.session_info.get('id'),
                        related_payment_id=payment_id,
                        related_sale_id=sale_id,
                        client_id=self.client_id
                    )
                    
                    with self.manager.db.get_db_connection() as conn:
                        cursor = conn.cursor()
                        if payment_id: cursor.execute("UPDATE ClientPayments SET payment_date=%s WHERE id=%s", (hist_datetime, payment_id))
                        if trans_id: cursor.execute("UPDATE MoneyTransactions SET transaction_date=%s WHERE id=%s", (hist_datetime, trans_id))
                        if sale_id:
                            cursor.execute("UPDATE Sales SET sale_date=%s WHERE id=%s", (hist_datetime, sale_id))
                            cursor.execute(
                                "UPDATE ClientWalletTransactions SET transaction_date=%s WHERE description LIKE %s",
                                (hist_datetime, f"ACOMPTE_VENTE|%Vente #{sale_id}%")
                            )
                        conn.commit()

            QMessageBox.information(self, "Succès", "Vente historique enregistrée avec succès.")
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Échec de la sauvegarde: {str(e)}")
