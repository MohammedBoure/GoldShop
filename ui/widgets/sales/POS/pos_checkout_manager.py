from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import Qt


class POSCheckoutManager:
    """
    Mixin — منطق إتمام البيع:
    الدفع السريع بالدينار والدفع متعدد العملات.
    يعتمد على: self.cart_items, self.calculated_discount_amount,
               self.manager, self.session_info, self.get_valid_client_id(),
               self.verify_session_active(), self._prepare_sale_items(),
               self.get_old_sale_id(), self._apply_versement_to_old_sale(),
               self.reset_pos()
    """

    def _prepare_sale_items(self, items_list):
        sale_items_data = []
        for item in items_list:
            sale_item = dict(item)
            sale_item['selling_price'] = item['cart_line_total']
            sale_item['weight']        = item.get('cart_sold_weight', 0)
            sale_item['quantity']      = item.get('cart_sold_qty', 0)
            sale_items_data.append(sale_item)
        return sale_items_data

    # ================================================================ دفع سريع DZD
    def quick_checkout_dzd(self):
        if not self.cart_items:
            return
        if not self.verify_session_active():
            return

        client_id = self.get_valid_client_id()
        if client_id is None:
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return

        total_brut   = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = self.calculated_discount_amount
        net          = max(0, total_brut - discount_val)

        msg = QMessageBox(self)
        msg.setWindowTitle("Confirmation de Paiement Rapide")
        msg.setText(
            f"<div style='font-size: 15px;'>"
            f"Voulez-vous vraiment valider cette vente immédiatement ?<br><br>"
            f"<center><b style='font-size: 26px; color: #27ae60;'>{net:,.2f} DA</b></center><br>"
            f"<span style='color: #7f8c8d; font-size: 13px;'>"
            f"⚠️ Le montant sera considéré comme payé en totalité.</span>"
            f"</div>"
        )
        msg.setIcon(QMessageBox.Question)
        btn_yes = msg.addButton("✅ Oui, Valider", QMessageBox.AcceptRole)
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_no  = msg.addButton("❌ Non, Annuler", QMessageBox.RejectRole)
        btn_no.setCursor(Qt.PointingHandCursor)
        msg.exec()

        if msg.clickedButton() == btn_no:
            self.inp_barcode.setFocus()
            return

        discount_ratio = (net / total_brut) if total_brut > 0 else 1.0

        for item in self.cart_items:
            item['allocated_payment']    = float(item.get('cart_line_total', 0)) * discount_ratio
            item['item_status']          = "LIVRÉ"
            item['item_discount_ratio']  = discount_ratio

        new_items, reserved_items = self._split_new_reserved()

        success = True
        sale_id = None

        if new_items:
            paid_for_new = sum(float(i.get('allocated_payment', 0)) for i in new_items)
            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=client_id,
                items=self._prepare_sale_items(new_items),
                discount=discount_val,
                paid_amount=paid_for_new
            )
            if success:
                self._record_payments_for_new_items(
                    new_items, sale_id, client_id, discount_ratio
                )

        if success and reserved_items:
            for item in reserved_items:
                alloc_pay = float(item.get('allocated_payment', 0))
                if alloc_pay > 0 or item.get('item_discount_ratio', 1.0) < 1.0:
                    old_sale_id = self.get_old_sale_id(item['id'])
                    if old_sale_id:
                        self._apply_versement_to_old_sale(client_id, item, alloc_pay, old_sale_id)
                        if not sale_id:
                            sale_id = old_sale_id

        if success:
            if net > 0:
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=1,
                    amount=net,
                    transaction_type='SALE',
                    description=f"Vente/Paiement Rapide #{sale_id}",
                    session_id=self.session_info['id'],
                    related_sale_id=int(sale_id) if sale_id else None
                )
            self.reset_pos(keep_client_id=client_id)
        else:
            if not sale_id and not reserved_items:
                QMessageBox.critical(self, "Erreur Système", "La vente a échoué !")

        self.inp_barcode.setFocus()

    # ============================================================= دفع متعدد العملات
    def checkout(self):
        if not self.cart_items:
            return
        if not self.verify_session_active():
            return

        client_id = self.get_valid_client_id()
        if client_id is None:
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return

        total_brut   = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = self.calculated_discount_amount
        net          = max(0, total_brut - discount_val)

        avail_deps = self.manager.client_payments.get_available_deposits(client_id)
        currencies = self.manager.currencies.get_all_currencies()

        from ..multi_currency_dialog import MultiCurrencyPaymentDialog
        dlg = MultiCurrencyPaymentDialog(
            net_to_pay_base=net,
            discount_base=discount_val,
            currencies=currencies,
            manager=self.manager,
            client_id=client_id,
            cart_items=self.cart_items,
            available_deposits=avail_deps,
            parent=self
        )

        if not dlg.exec():
            self.inp_barcode.setFocus()
            return

        payments_dict, physical_paid_dzd, extra_discount, wallet_used = dlg.get_result()
        if not self.verify_session_active():
            return

        total_paid = physical_paid_dzd + wallet_used
        final_net  = max(0, net - extra_discount)

        discount_ratio   = (final_net / total_brut) if total_brut > 0 else 1.0
        is_full_payment  = total_paid >= (final_net - 0.1)
        wallet_plan = self._build_wallet_usage_plan(wallet_used, avail_deps)

        for item in self.cart_items:
            item['item_discount_ratio'] = discount_ratio
            net_item_price = float(item.get('cart_line_total', 0)) * discount_ratio
            is_weight_item = item.get('item_type', 'WEIGHT') == 'WEIGHT'
            item_weight = float(item.get('cart_sold_weight') or 0.0) if is_weight_item else 0.0

            if is_full_payment:
                item['allocated_payment'] = net_item_price
                item['allocated_paid_weight'] = item_weight
                item['item_status']       = "LIVRÉ"
            else:
                alloc_pay = float(item.get('allocated_payment', 0))
                if alloc_pay > net_item_price:
                    alloc_pay = net_item_price
                    item['allocated_payment'] = net_item_price
                item['item_status'] = "LIVRÉ" if alloc_pay >= (net_item_price - 0.05) else "RÉSERVÉ"

                if is_weight_item and 'allocated_paid_weight' not in item:
                    ratio = (alloc_pay / net_item_price) if net_item_price > 0 else 0.0
                    item['allocated_paid_weight'] = round(min(item_weight, item_weight * ratio), 3)

        self._apply_weighted_wallet_to_items(
            self.cart_items,
            wallet_plan['weighted_amount'],
            wallet_plan['weighted_weight'],
        )

        new_items, reserved_items = self._split_new_reserved()

        success = True
        sale_id = None

        if new_items:
            paid_for_new = sum(float(i.get('allocated_payment', 0)) for i in new_items)
            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=client_id,
                items=self._prepare_sale_items(new_items),
                discount=discount_val + extra_discount,
                paid_amount=paid_for_new
            )
            if success:
                self._record_payments_for_new_items(
                    new_items, sale_id, client_id, discount_ratio
                )

        if success and reserved_items:
            for item in reserved_items:
                alloc_pay = float(item.get('allocated_payment', 0))
                if alloc_pay > 0 or item.get('item_discount_ratio', 1.0) < 1.0:
                    old_sale_id = self.get_old_sale_id(item['id'])
                    if old_sale_id:
                        self._apply_versement_to_old_sale(client_id, item, alloc_pay, old_sale_id)
                        if not sale_id:
                            sale_id = old_sale_id

        if success:
            change_to_return = max(0.0, total_paid - final_net)

            for curr_id, p in payments_dict.items():
                amount_paid = float(p['amount'])
                if amount_paid <= 0:
                    continue
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=curr_id,
                    amount=amount_paid,
                    transaction_type='SALE',
                    description=f"Vente/Paiement #{sale_id}",
                    session_id=self.session_info['id'],
                    related_sale_id=int(sale_id) if sale_id else None
                )

            if change_to_return > 0:
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=1,
                    amount=change_to_return,
                    transaction_type='WITHDRAWAL',
                    description=f"Rendu (Monnaie) rendu au client - Vente #{sale_id}",
                    session_id=self.session_info['id'],
                    related_sale_id=int(sale_id) if sale_id else None
                )

            if wallet_used > 0:
                self._consume_wallet(client_id, wallet_used, avail_deps, sale_id)

            self.reset_pos(keep_client_id=client_id)

        self.inp_barcode.setFocus()

    # ================================================================ helpers
    def _split_new_reserved(self):
        new_items, reserved_items = [], []
        for item in self.cart_items:
            (reserved_items if item.get('status') == 'Partially_Sold' else new_items).append(item)
        return new_items, reserved_items

    @staticmethod
    def _deposit_remaining_amount(dep):
        return float(dep.get('remaining_amount', float(dep['amount']) - float(dep.get('used_amount', 0))))

    @staticmethod
    def _deposit_weight_for_amount(dep, amount_to_use):
        if amount_to_use <= 0:
            return 0.0
        rate = float(dep.get('metal_rate_at_payment') or 0)
        if rate > 0:
            return amount_to_use / rate

        amount = float(dep.get('amount') or 0)
        purchased_weight = float(dep.get('purchased_weight') or 0)
        if purchased_weight > 0 and amount > 0:
            return purchased_weight * (amount_to_use / amount)
        return 0.0

    def _build_wallet_usage_plan(self, wallet_used, avail_deps):
        plan = {'weighted_amount': 0.0, 'weighted_weight': 0.0}
        remaining = float(wallet_used or 0)
        for dep in avail_deps:
            if remaining <= 0.001:
                break
            available = self._deposit_remaining_amount(dep)
            if available <= 0:
                continue

            amount_to_use = min(available, remaining)
            weight_to_use = self._deposit_weight_for_amount(dep, amount_to_use)
            if weight_to_use > 0:
                plan['weighted_amount'] += amount_to_use
                plan['weighted_weight'] += weight_to_use
            remaining -= amount_to_use

        plan['weighted_amount'] = round(plan['weighted_amount'], 2)
        plan['weighted_weight'] = round(plan['weighted_weight'], 3)
        return plan

    def _apply_weighted_wallet_to_items(self, items, weighted_amount, weighted_weight):
        weighted_amount = float(weighted_amount or 0)
        weighted_weight = float(weighted_weight or 0)
        if weighted_amount <= 0.001 or weighted_weight <= 0.0005:
            return

        eligible = [
            item for item in items
            if item.get('item_type', 'WEIGHT') == 'WEIGHT'
            and float(item.get('allocated_payment') or 0) > 0
            and float(item.get('cart_sold_weight') or 0) > 0
        ]
        total_allocated = sum(float(item.get('allocated_payment') or 0) for item in eligible)
        if total_allocated <= 0:
            return

        remaining_amount = weighted_amount
        remaining_weight = weighted_weight
        for idx, item in enumerate(eligible):
            alloc_pay = float(item.get('allocated_payment') or 0)
            item_weight = float(item.get('cart_sold_weight') or 0)
            net_item_price = (
                float(item.get('cart_line_total') or 0)
                * float(item.get('item_discount_ratio') or 1.0)
            )
            item_rate = (net_item_price / item_weight) if item_weight > 0 else 0.0

            if idx == len(eligible) - 1:
                wallet_amount_for_item = min(alloc_pay, remaining_amount)
                wallet_weight_for_item = min(remaining_weight, item_weight)
            else:
                share = alloc_pay / total_allocated
                wallet_amount_for_item = min(alloc_pay, weighted_amount * share, remaining_amount)
                wallet_weight_for_item = min(weighted_weight * share, remaining_weight)

            remaining_amount = max(0.0, remaining_amount - wallet_amount_for_item)
            remaining_weight = max(0.0, remaining_weight - wallet_weight_for_item)

            cash_amount_for_item = max(0.0, alloc_pay - wallet_amount_for_item)
            cash_weight_for_item = (
                cash_amount_for_item / item_rate if item_rate > 0 else 0.0
            )
            paid_weight = round(min(item_weight, wallet_weight_for_item + cash_weight_for_item), 3)
            item['allocated_paid_weight'] = paid_weight
            item['weighted_wallet_amount'] = round(wallet_amount_for_item, 2)
            item['weighted_wallet_weight'] = round(wallet_weight_for_item, 3)
            if paid_weight >= item_weight - 0.005:
                item['item_status'] = "LIVRÉ"

    def _record_payments_for_new_items(self, items, sale_id, client_id, discount_ratio):
        recorded = False
        for item in items:
            alloc_pay = float(item.get('allocated_payment', 0))
            if alloc_pay <= 0:
                continue
            is_w  = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            i_w   = float(item.get('cart_sold_weight', 1)) if is_w else 1
            i_t   = float(item.get('cart_line_total', 0)) * discount_ratio
            i_r   = (i_t / i_w) if i_w > 0 else 0
            if is_w and item.get('allocated_paid_weight') is not None:
                p_w = round(min(i_w, max(0.0, float(item.get('allocated_paid_weight') or 0))), 3)
            else:
                p_w = round((alloc_pay / i_r), 3) if (i_r > 0 and is_w) else 0.0
            payment_rate = round((alloc_pay / p_w), 2) if p_w > 0 else i_r
            is_paid_full = (not is_w) or p_w >= (i_w - 0.005) or alloc_pay >= (i_t - 0.05)

            p_type  = ('PAIEMENT_FACTURE' if is_paid_full
                       else 'ACOMPTE_PRODUIT')
            note    = (f"Paiement Complet: {item.get('name')}"
                       if is_paid_full
                       else f"Acompte sur: {item.get('name')}")

            p_id = self.manager.client_payments.add_payment(
                client_id=client_id,
                amount=alloc_pay,
                payment_type=p_type,
                sale_id=sale_id,
                inventory_id=item.get('id'),
                user_id=self.session_info['user_id'],
                notes=note,
                metal_rate_at_payment=payment_rate,
                purchased_weight=p_w
            )
            if p_id:
                self.manager.client_payments.consume_payment(p_id, alloc_pay)
                recorded = True

        if recorded:
            self.manager.sales.recalculate_sale_status(sale_id)

    def _consume_wallet(self, client_id, wallet_used, avail_deps, sale_id):
        rem_to_consume = wallet_used
        for dep in avail_deps:
            if rem_to_consume <= 0.001:
                break
            available = self._deposit_remaining_amount(dep)
            if available <= 0:
                continue
            to_use = min(available, rem_to_consume)

            if dep['id'] == -999999:
                try:
                    with self.manager.db.get_db_connection() as conn:
                        cursor = conn.cursor()
                        cursor.execute("""
                            INSERT INTO ClientWalletTransactions
                                (client_id, currency_id, transaction_type, amount,
                                 description, user_id, transaction_date)
                            VALUES (%s, 1, 'WITHDRAWAL', %s, %s, %s, NOW())
                        """, (client_id, to_use,
                              f"Paiement par Solde - Vente #{sale_id}",
                              self.session_info['user_id']))
                        conn.commit()
                except Exception as e:
                    print(f"Erreur retrait portefeuille: {e}")
            else:
                self.manager.client_payments.consume_payment(dep['id'], to_use)

            rem_to_consume -= to_use

    def reset_pos(self, keep_client_id=None):
        self.cart_items                  = []
        self.discount_percent            = 0.0
        self.final_price_val             = 0.0
        self.calculated_discount_amount  = 0.0
        self.current_discount_mode       = "NONE"
        self.refresh_cart()
        self.load_clients(keep_client_id=keep_client_id)
        self.inp_barcode.setFocus()
