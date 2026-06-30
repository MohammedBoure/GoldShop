import logging

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import Qt

from ui.touch_design import apply_touch_button_defaults

logger = logging.getLogger("JEWELLERY_SYS")
PERM_VERSEMENT_ADD = "act_versement_add"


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

    def _reject_missing_reserved_payment_target(self, item):
        logger.warning(
            "Reserved POS payment rejected without client_versement_id or legacy sale | item=%s",
            item.get('id') or item.get('inventory_id'),
        )
        QMessageBox.warning(
            self,
            "Versement produit introuvable",
            "Ce produit reserve n'a ni versement actif ni facture legacy. "
            "Le paiement n'a pas ete enregistre.",
        )
        return False

    def _has_versement_add_permission(self) -> bool:
        return bool(getattr(self, "_has_ui_permission", lambda _key: True)(PERM_VERSEMENT_ADD))

    def _reject_versement_permission_denied(self) -> bool:
        QMessageBox.warning(
            self,
            "Permissions",
            "Vous n'avez pas la permission de creer ou completer un versement.",
        )
        return False

    @staticmethod
    def _reserved_items_require_versement_permission(items) -> bool:
        for item in items or []:
            if (
                float(item.get('allocated_payment') or 0) > 0
                or float(item.get('item_discount_ratio') or 1.0) < 1.0
            ):
                return True
        return False

    # ================================================================ دفع سريع DZD
    def quick_checkout_dzd(self):
        if not self.cart_items:
            return
        if not self.verify_session_active():
            return
        if getattr(self, "_checkout_in_progress", False):
            logger.warning("Ignored re-entrant POS quick checkout request.")
            return
        self._checkout_in_progress = True
        try:
            return self._quick_checkout_dzd_impl()
        finally:
            self._checkout_in_progress = False

    def _quick_checkout_dzd_impl(self):
        client_id = self.get_valid_client_id()
        if client_id is None:
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return

        total_brut = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = self.calculated_discount_amount
        net = max(0, total_brut - discount_val)
        total_weight = sum(float(item.get('cart_sold_weight') or 0) for item in self.cart_items)

        msg = QMessageBox(self)
        msg.setWindowTitle("Confirmer la facture payee")
        msg.setText(
            f"<div style='font-size: 15px;'>"
            f"Voulez-vous vraiment valider cette vente immédiatement ?<br><br>"
            f"<center><b style='font-size: 26px; color: #27ae60;'>{net:,.2f} DA</b></center><br>"
            f"<b>Articles:</b> {len(self.cart_items)} &nbsp; "
            f"<b>Poids:</b> {total_weight:,.3f} g<br>"
            f"<b>Remise:</b> {discount_val:,.2f} DA<br>"
            f"<span style='color: #7f8c8d; font-size: 13px;'>"
            f"⚠️ Le montant sera considéré comme payé en totalité.</span>"
            f"</div>"
        )
        msg.setIcon(QMessageBox.Question)
        btn_yes = msg.addButton("✅ Oui, Valider", QMessageBox.AcceptRole)
        btn_yes.setCursor(Qt.PointingHandCursor)
        apply_touch_button_defaults(btn_yes, primary=True)
        btn_no = msg.addButton("❌ Non, Annuler", QMessageBox.RejectRole)
        btn_no.setCursor(Qt.PointingHandCursor)
        apply_touch_button_defaults(btn_no)
        msg.exec()

        if msg.clickedButton() == btn_no:
            self.inp_barcode.setFocus()
            return

        discount_ratio = (net / total_brut) if total_brut > 0 else 1.0

        for item in self.cart_items:
            item['allocated_payment'] = float(item.get('cart_line_total', 0)) * discount_ratio
            item['item_status'] = "LIVRÉ"
            item['item_discount_ratio'] = discount_ratio

        new_items, reserved_temp = self._split_new_reserved()
        new_items_extra, reserved_items = self._fix_orphan_reserved_items(reserved_temp)
        new_items.extend(new_items_extra)

        if (
            self._reserved_items_require_versement_permission(reserved_items)
            and not self._has_versement_add_permission()
        ):
            self._reject_versement_permission_denied()
            self.inp_barcode.setFocus()
            return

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

        if success and reserved_items:
            print(f"\n[DEBUG POS] --- DÉBUT TRAITEMENT DES PAIEMENTS RÉSERVÉS ({len(reserved_items)} articles) ---")
            for item in reserved_items:
                alloc_pay = float(item.get('allocated_payment', 0))
                versement_id = item.get('client_versement_id')

                if alloc_pay > 0 or item.get('item_discount_ratio', 1.0) < 1.0:
                    if not self._has_versement_add_permission():
                        success = self._reject_versement_permission_denied()
                        break

                    remaining_balance = None
                    if versement_id:
                        remaining_balance = self.manager.client_payments.get_versement_remaining(versement_id)
                        print(f"[DEBUG POS] Reste à payer pour le versement {versement_id} (depuis BD) = {remaining_balance}")
                        
                        if remaining_balance is not None:
                            # 🟢 التعديل المطلوب: إجبار الدفعة لتكون مساوية للمتبقي بالدينار تماماً
                            # لضمان غلق العربون (Versement) وتحويله لفاتورة مهما كان سعر السلة
                            alloc_pay = remaining_balance
                            item['allocated_payment'] = alloc_pay
                            print(f"[DEBUG POS] Correction forcée de alloc_pay à {alloc_pay} DZD pour clôturer")

                    old_sale_id = item.get('original_sale_id') or (None if versement_id else self.get_old_sale_id(item.get('id') or item.get('inventory_id')))
                    
                    if versement_id:
                        print(f"[DEBUG POS] Paiement direct sur Versement ID: {versement_id}")
                        payment_id = self.manager.client_payments.add_versement_payment(
                            versement_id=versement_id,
                            amount=alloc_pay,
                            paid_weight=item.get('allocated_paid_weight', 0),
                            currency_id=1,
                            user_id=self.session_info['user_id'],
                            inventory_id=item.get('id') or item.get('inventory_id'),
                            notes="Paiement POS sur Versement (Clôture)",
                            cash_transaction=None
                        )
                        success = bool(payment_id) and success
                        
                        if success:
                            new_remaining_balance = self.manager.client_payments.get_versement_remaining(versement_id)
                            print(f"[DEBUG POS] Nouveau reste après paiement: {new_remaining_balance}")
                            
                            if new_remaining_balance is not None and new_remaining_balance <= 0.05:
                                print(f"[DEBUG POS] >>> DÉCLENCHEMENT create_facture_from_versement pour {versement_id} <<<")
                                ok, fact_id = self.manager.sales.create_facture_from_versement(versement_id, user_id=self.session_info['user_id'])
                                if ok:
                                    print(f"[DEBUG POS] SUCCÈS ! Facture {fact_id} créée.")
                                    try:
                                        QMessageBox.information(self, "Facture Finalisée", f"Paiement complet ! Le versement a été transformé en facture finale #{fact_id:05d}")
                                    except: pass
                                else:
                                    print(f"[DEBUG POS] ÉCHEC de la création de facture: {fact_id}")
                            else:
                                print(f"[DEBUG POS] Paiement partiel. Pas de création de facture.")
                                
                    elif old_sale_id:
                        item['_old_sale_id'] = old_sale_id
                        print(f"[DEBUG POS] Exécution de _apply_versement_to_old_sale pour old_sale_id {old_sale_id}...")
                        success = bool(self._apply_versement_to_old_sale(client_id, item, alloc_pay, old_sale_id)) and success
                        if not sale_id:
                            sale_id = old_sale_id
                            
                    else:
                        print(f"[DEBUG POS] ERREUR: Article orphelin sans cible de paiement !")
                        if hasattr(self, '_ensure_versement_for_orphan_item'):
                            success = self._ensure_versement_for_orphan_item(client_id, item, alloc_pay, 0)
                        else:
                            success = False
                            
                        if not success:
                            success = self._reject_missing_reserved_payment_target(item)
                            break

        if success:
            new_cash_total = sum(float(i.get('allocated_payment', 0)) for i in new_items)
            if new_cash_total > 0:
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=1,
                    amount=new_cash_total,
                    transaction_type='SALE',
                    description=f"Vente/Paiement Rapide #{sale_id}",
                    session_id=self.session_info['id'],
                    related_sale_id=int(sale_id) if sale_id else None,
                    client_id=client_id,
                    client_operation_type='FACTURE_VENTE'
                )
            for item in reserved_items:
                reserved_amount = float(item.get('allocated_payment', 0))
                if reserved_amount <= 0:
                    continue
                if item.get('client_versement_id'):
                    continue
                old_sale_id = item.get('_old_sale_id') or self.get_old_sale_id(item['id'])
                if not old_sale_id:
                    continue
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=1,
                    amount=reserved_amount,
                    transaction_type='DEBT_PAYMENT',
                    description=f"Versement produit - Vente #{old_sale_id}",
                    session_id=self.session_info['id'],
                    related_sale_id=int(old_sale_id),
                    client_id=client_id,
                    client_operation_type='VERSEMENT_PRODUIT'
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
        if getattr(self, "_checkout_in_progress", False):
            logger.warning("Ignored re-entrant POS checkout request.")
            return
        self._checkout_in_progress = True
        try:
            return self._checkout_impl()
        finally:
            self._checkout_in_progress = False

    def _checkout_impl(self):
        client_id = self.get_valid_client_id()
        if client_id is None:
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return

        total_brut = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = self.calculated_discount_amount
        net = max(0, total_brut - discount_val)

        avail_deps = self._available_free_balances(client_id)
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
        final_net = max(0, net - extra_discount)

        discount_ratio = (final_net / total_brut) if total_brut > 0 else 1.0
        is_full_payment = total_paid >= (final_net - 0.1)
        dialog_wallet_plan = getattr(dlg, 'weighted_wallet_plan', None)
        wallet_plan = (
            dialog_wallet_plan
            if dialog_wallet_plan and abs(float(wallet_used or 0) - float(getattr(dlg, 'wallet_used', 0) or 0)) <= 0.01
            else self._build_wallet_usage_plan(wallet_used, avail_deps)
        )

        for item in self.cart_items:
            item['item_discount_ratio'] = discount_ratio
            net_item_price = float(item.get('cart_line_total', 0)) * discount_ratio
            is_weight_item = item.get('item_type', 'WEIGHT') == 'WEIGHT'
            item_weight = float(item.get('cart_sold_weight') or 0.0) if is_weight_item else 0.0

            if is_full_payment:
                item['allocated_payment'] = net_item_price
                item['allocated_paid_weight'] = item_weight
                item['item_status'] = "LIVRÉ"
            else:
                alloc_pay = float(item.get('allocated_payment', 0))
                if alloc_pay > net_item_price:
                    alloc_pay = net_item_price
                    item['allocated_payment'] = net_item_price
                item['item_status'] = "LIVRÉ" if alloc_pay >= (net_item_price - 0.05) else "RÉSERVÉ"
                if is_weight_item and 'allocated_paid_weight' not in item:
                    ratio = (alloc_pay / net_item_price) if net_item_price > 0 else 0.0
                    item['allocated_paid_weight'] = round(min(item_weight, item_weight * ratio), 3)

        if wallet_plan['weighted_amount'] > 0:
            dialog_conversions = getattr(dlg, 'weighted_wallet_conversions', None)
            if dialog_conversions:
                self._apply_weighted_wallet_conversion_result(self.cart_items, wallet_plan, dialog_conversions)
            elif not self._confirm_weighted_wallet_conversion(wallet_plan):
                self.inp_barcode.setFocus()
                return
        if wallet_used > 0:
            self._assign_wallet_sources_to_items(self.cart_items, wallet_plan)

        # تقسيم السلة مع معالجة المنتجات اليتيمة
        new_items, reserved_temp = self._split_new_reserved()
        new_items_extra, reserved_items = self._fix_orphan_reserved_items(reserved_temp)
        new_items.extend(new_items_extra)

        if (
            self._reserved_items_require_versement_permission(reserved_items)
            and not self._has_versement_add_permission()
        ):
            self._reject_versement_permission_denied()
            self.inp_barcode.setFocus()
            return

        success = True
        sale_id = None

        if new_items:
            paid_for_new = sum(float(i.get('allocated_payment', 0)) for i in new_items)
            net_for_new = sum(float(i.get('cart_line_total', 0)) * discount_ratio for i in new_items)
            new_sale_is_fully_paid = paid_for_new >= (net_for_new - 0.05)
            if new_sale_is_fully_paid:
                success, sale_id = self.manager.sales.create_sale_transaction(
                    client_id=client_id,
                    items=self._prepare_sale_items(new_items),
                    discount=discount_val + extra_discount,
                    paid_amount=paid_for_new
                )
                if success:
                    self._record_payments_for_new_items(
                        new_items, sale_id, client_id, discount_ratio,
                        sale_is_fully_paid=new_sale_is_fully_paid,
                    )
            else:
                if not self._has_versement_add_permission():
                    self._reject_versement_permission_denied()
                    self.inp_barcode.setFocus()
                    return
                versement_id = self._create_versement_for_new_items(
                    client_id, new_items, discount_ratio, payments_dict,
                )
                success = bool(versement_id)
                sale_id = None
        else:
            new_sale_is_fully_paid = False

        if success and reserved_items:
            print(f"\n[DEBUG POS] --- DÉBUT TRAITEMENT DES PAIEMENTS RÉSERVÉS ({len(reserved_items)} articles) ---")
            for item in reserved_items:
                alloc_pay = float(item.get('allocated_payment', 0))
                versement_id = item.get('client_versement_id')
                
                print(f"[DEBUG POS] Traitement Article ID {item.get('id')}: alloc_pay = {alloc_pay}, versement_id = {versement_id}")

                if alloc_pay > 0 or item.get('item_discount_ratio', 1.0) < 1.0:
                    if not self._has_versement_add_permission():
                        success = self._reject_versement_permission_denied()
                        break

                    remaining_balance = None
                    if versement_id:
                        remaining_balance = self.manager.client_payments.get_versement_remaining(versement_id)
                        print(f"[DEBUG POS] Reste à payer pour le versement {versement_id} (depuis BD) = {remaining_balance}")
                        
                        if remaining_balance is not None and alloc_pay > remaining_balance + 0.01:
                            alloc_pay = remaining_balance
                            item['allocated_payment'] = alloc_pay
                            print(f"[DEBUG POS] Correction de alloc_pay à {alloc_pay}")

                    old_sale_id = item.get('original_sale_id') or (None if versement_id else self.get_old_sale_id(item.get('id') or item.get('inventory_id')))
                    
                    # 🟢 تم تطبيق التصحيح هنا أيضاً ليعمل مع نافذة الدفع متعدد العملات
                    if versement_id:
                        print(f"[DEBUG POS] Paiement direct sur Versement ID: {versement_id}")
                        payment_id = self.manager.client_payments.add_versement_payment(
                            versement_id=versement_id,
                            amount=alloc_pay,
                            paid_weight=item.get('allocated_paid_weight', 0),
                            currency_id=1,
                            user_id=self.session_info['user_id'],
                            inventory_id=item.get('id') or item.get('inventory_id'),
                            notes="Paiement POS sur Versement",
                            cash_transaction=None
                        )
                        success = bool(payment_id) and success
                        
                        if success:
                            new_remaining_balance = self.manager.client_payments.get_versement_remaining(versement_id)
                            print(f"[DEBUG POS] Nouveau reste après paiement: {new_remaining_balance}")
                            
                            if new_remaining_balance is not None and new_remaining_balance <= 0.05:
                                print(f"[DEBUG POS] >>> DÉCLENCHEMENT create_facture_from_versement pour {versement_id} <<<")
                                ok, fact_id = self.manager.sales.create_facture_from_versement(versement_id, user_id=self.session_info['user_id'])
                                if ok:
                                    print(f"[DEBUG POS] SUCCÈS ! Facture {fact_id} créée.")
                                    try:
                                        QMessageBox.information(self, "Facture Finalisée", f"Paiement complet ! Le versement a été transformé en facture finale #{fact_id:05d}")
                                    except: pass
                                else:
                                    print(f"[DEBUG POS] ÉCHEC de la création de facture: {fact_id}")
                            else:
                                print(f"[DEBUG POS] Paiement partiel. Pas de création de facture.")
                                
                    elif old_sale_id:
                        item['_old_sale_id'] = old_sale_id
                        print(f"[DEBUG POS] Exécution de _apply_versement_to_old_sale pour old_sale_id {old_sale_id}...")
                        success = bool(self._apply_versement_to_old_sale(client_id, item, alloc_pay, old_sale_id)) and success
                        if not sale_id:
                            sale_id = old_sale_id
                            
                    else:
                        print(f"[DEBUG POS] ERREUR: Article orphelin sans cible de paiement !")
                        if hasattr(self, '_ensure_versement_for_orphan_item'):
                            success = self._ensure_versement_for_orphan_item(client_id, item, alloc_pay, 0)
                        else:
                            success = False
                            
                        if not success:
                            success = self._reject_missing_reserved_payment_target(item)
                            break

        if success:
            # تسجيل حركات الصندوق
            change_to_return = max(0.0, total_paid - final_net)
            cashbox_buckets = self._cashbox_document_buckets(
                new_items, reserved_items, sale_id, new_sale_is_fully_paid,
            )
            self._record_cashbox_payments(payments_dict, cashbox_buckets, client_id)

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
                wallet_consumption_sources = self._wallet_plan_consumption_sources(wallet_plan, avail_deps)
                wallet_consumption_amount = self._wallet_plan_consumption_amount(wallet_plan)
                self._consume_wallet(
                    client_id,
                    wallet_consumption_amount if wallet_consumption_amount > 0 else wallet_used,
                    wallet_consumption_sources or avail_deps,
                    sale_id,
                    already_consumed_sources=self._converted_wallet_source_amounts(self.cart_items),
                    already_consumed_free_versements=self._converted_free_versement_amounts(self.cart_items),
                )

            self.reset_pos(keep_client_id=client_id)
        else:
            error_text = sale_id if isinstance(sale_id, str) and sale_id else "La vente n'a pas ete enregistree."
            QMessageBox.critical(self, "Paiement non enregistre", str(error_text))

        self.inp_barcode.setFocus()

    def _split_new_reserved(self):
        new_items, reserved_items = [], []
        for item in self.cart_items:
            inv_id = item.get('id') or item.get('inventory_id')
            
            if not item.get('client_versement_id') and inv_id:
                try:
                    with self.manager.db.get_db_connection() as conn:
                        cursor = conn.cursor(dictionary=True, buffered=True) 
                        cursor.execute("""
                            SELECT vi.versement_id 
                            FROM ClientVersementItems vi
                            JOIN ClientVersements v ON vi.versement_id = v.id
                            WHERE vi.inventory_id = %s AND v.status != 'PAID'
                            ORDER BY vi.id DESC LIMIT 1
                        """, (inv_id,))
                        
                        # 🟢 قراءة كل النتائج وإغلاق المؤشر فوراً لمنع أي Unread result
                        rows = cursor.fetchall()
                        res = rows[0] if rows else None
                        cursor.close()
                        
                        if res:
                            item['client_versement_id'] = res['versement_id']
                            print(f"[DEBUG POS] 🔍 VERSEMENT TROUVÉ ! Article {inv_id} lié au versement {res['versement_id']}")
                except Exception as e:
                    print(f"[DEBUG POS] ERREUR DB: {e}")

            status = str(item.get('status') or '').strip().upper()
            if (status in ('PARTIALLY_SOLD', 'RESERVED', 'RÉSERVÉ', 'HELD') 
                or item.get('client_versement_id') 
                or item.get('original_sale_id')):
                reserved_items.append(item)
            else:
                new_items.append(item)
                
        return new_items, reserved_items

    def _available_free_balances(self, client_id):
        deposits = list(self.manager.client_payments.get_available_deposits(client_id) or [])
        getter = getattr(self.manager.client_payments, "get_available_free_versements", None)
        if getter:
            for versement in getter(client_id) or []:
                item = dict(versement)
                available_weight = float(
                    versement.get('available_weight')
                    or self._available_weight_from_amount(
                        versement.get('total_weight'),
                        versement.get('total_amount'),
                        versement.get('remaining_amount'),
                    )
                    or 0
                )
                remaining_amount = float(versement.get('remaining_amount') or 0)
                source_rate = float(versement.get('metal_rate_reference') or 0)
                if source_rate <= 0 and available_weight > 0 and remaining_amount > 0:
                    source_rate = remaining_amount / available_weight
                item['source_free_versement_id'] = versement.get('id')
                item['source_kind'] = 'CLIENT_VERSEMENT'
                item['payment_type'] = versement.get('versement_type') or 'VERSEMENT_LIBRE'
                item['metal_rate_at_payment'] = source_rate
                item['available_weight'] = available_weight
                item['purchased_weight'] = available_weight or float(versement.get('total_weight') or 0)
                item['metal_purity_at_payment'] = float(versement.get('metal_purity') or 0)
                deposits.append(item)
        return deposits

    @staticmethod
    def _available_weight_from_amount(total_weight, total_amount, remaining_amount):
        total_weight = float(total_weight or 0)
        total_amount = float(total_amount or 0)
        remaining_amount = float(remaining_amount or 0)
        if total_weight > 0 and total_amount > 0 and remaining_amount > 0:
            return round(total_weight * (remaining_amount / total_amount), 3)
        return 0.0

    @staticmethod
    def _deposit_remaining_amount(dep):
        remaining = dep.get('remaining_amount')
        if remaining is not None:
            return float(remaining)
        return float(dep.get('amount') or 0) - float(dep.get('used_amount') or 0)

    @staticmethod
    def _deposit_weight_for_amount(dep, amount_to_use):
        if amount_to_use <= 0:
            return 0.0
        available = POSCheckoutManager._deposit_remaining_amount(dep)
        available_weight = float(dep.get('available_weight') or 0)
        if available > 0 and available_weight > 0:
            return available_weight * (min(amount_to_use, available) / available)
        rate = float(dep.get('metal_rate_at_payment') or 0)
        if rate > 0:
            return amount_to_use / rate

        amount = float(dep.get('amount') or 0)
        purchased_weight = float(dep.get('purchased_weight') or 0)
        if purchased_weight > 0 and amount > 0:
            return purchased_weight * (amount_to_use / amount)
        return 0.0

    def _build_wallet_usage_plan(self, wallet_used, avail_deps):
        plan = {'weighted_amount': 0.0, 'weighted_weight': 0.0, 'entries': []}
        remaining = float(wallet_used or 0)
        for dep in avail_deps:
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

    def _confirm_weighted_wallet_conversion(self, wallet_plan):
        from ui.widgets.sales.weighted_versement_conversion_dialog import (
            WeightedVersementConversionDialog,
        )

        weighted_entries = [e for e in wallet_plan.get('entries', []) if e.get('is_weighted')]
        dlg = WeightedVersementConversionDialog(
            self.cart_items,
            wallet_plan['weighted_amount'],
            wallet_plan['weighted_weight'],
            weighted_entries,
            self,
        )
        if not dlg.exec():
            return False
        self._apply_weighted_wallet_conversion_result(
            self.cart_items,
            wallet_plan,
            dlg.get_conversions(),
        )
        return True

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

    def _apply_weighted_wallet_conversion_result(self, items, wallet_plan, conversions):
        for item in items:
            item['wallet_source_applications'] = []
            item['weighted_wallet_amount'] = 0.0
            item['weighted_wallet_source_amount'] = 0.0
            item['weighted_wallet_product_weight'] = 0.0
            item['weighted_wallet_source_weight'] = 0.0

        for conversion in conversions:
            idx = int(conversion['item_index'])
            if idx < 0 or idx >= len(items):
                continue
            item = items[idx]
            item_weight = float(item.get('cart_sold_weight') or 0)
            alloc_pay = float(item.get('allocated_payment') or 0)
            source_amount = min(float(conversion.get('weighted_amount') or 0), alloc_pay)
            manual_product_weight = min(
                item_weight,
                max(0.0, float(conversion.get('product_weight') or 0)),
            )
            net_item_price = (
                float(item.get('cart_line_total') or 0)
                * float(item.get('item_discount_ratio') or 1.0)
            )
            item_rate = (net_item_price / item_weight) if item_weight > 0 else 0.0
            product_amount = (
                min(net_item_price, manual_product_weight * item_rate)
                if item_rate > 0 else source_amount
            )
            cash_amount_for_item = max(0.0, alloc_pay - source_amount)
            cash_weight_for_item = cash_amount_for_item / item_rate if item_rate > 0 else 0.0
            paid_weight = round(min(item_weight, manual_product_weight + cash_weight_for_item), 3)
            effective_allocated = min(net_item_price, product_amount + cash_amount_for_item)

            item['allocated_payment'] = round(effective_allocated, 2)
            item['weighted_wallet_amount'] = round(product_amount, 2)
            item['weighted_wallet_source_amount'] = round(source_amount, 2)
            item['weighted_wallet_product_weight'] = round(manual_product_weight, 3)
            item['weighted_wallet_source_weight'] = round(float(conversion.get('source_weight') or 0), 3)
            item['allocated_paid_weight'] = paid_weight
            item['metal_purity_at_sale'] = self._item_purity(item)
            if paid_weight >= item_weight - 0.005:
                item['item_status'] = "LIVRÉ"

        self._assign_weighted_wallet_sources(items, wallet_plan.get('entries', []))

    def _assign_weighted_wallet_sources(self, items, entries):
        weighted_entries = [
            dict(
                entry,
                source_amount=float(entry.get('source_amount') or entry.get('amount') or 0),
                remaining_source_amount=float(entry.get('source_amount') or entry.get('amount') or 0),
            )
            for entry in entries
            if entry.get('is_weighted') and float(entry.get('source_amount') or entry.get('amount') or 0) > 0
        ]
        source_idx = 0
        for item in items:
            item_product_amount = float(item.get('weighted_wallet_amount') or 0)
            item_source_amount = float(item.get('weighted_wallet_source_amount') or 0)
            item_weight = float(item.get('weighted_wallet_product_weight') or 0)
            if item_product_amount <= 0.001 or item_source_amount <= 0.001 or item_weight <= 0.0005:
                continue

            remaining_item_source_amount = item_source_amount
            item_chunks = []
            while remaining_item_source_amount > 0.001 and source_idx < len(weighted_entries):
                source = weighted_entries[source_idx]
                source_remaining = float(source.get('remaining_source_amount') or 0)
                if source_remaining <= 0.001:
                    source_idx += 1
                    continue

                source_amount_chunk = min(source_remaining, remaining_item_source_amount)
                source['remaining_source_amount'] = source_remaining - source_amount_chunk
                remaining_item_source_amount -= source_amount_chunk

                source_weight = float(source.get('source_weight') or 0)
                source_amount = float(source.get('source_amount') or source.get('amount') or 0)
                source_weight_chunk = (
                    source_weight * (source_amount_chunk / source_amount)
                    if source_amount > 0 else 0.0
                )
                source_purity = float(source.get('source_purity') or 0)
                item_purity = self._item_purity(item)
                suggested_weight = source_weight_chunk
                if source_purity > 0 and item_purity > 0:
                    suggested_weight = source_weight_chunk * source_purity / item_purity
                item_chunks.append((source, source_amount_chunk, source_weight_chunk, suggested_weight))

            total_suggested_weight = sum(max(0.0, chunk[3]) for chunk in item_chunks)
            for source, source_amount_chunk, source_weight_chunk, suggested_weight in item_chunks:
                if total_suggested_weight > 0:
                    applied_weight = item_weight * (max(0.0, suggested_weight) / total_suggested_weight)
                else:
                    applied_weight = item_weight * (source_amount_chunk / item_source_amount)
                product_amount_chunk = (
                    item_product_amount * (applied_weight / item_weight)
                    if item_weight > 0 else 0.0
                )
                item.setdefault('wallet_source_applications', []).append({
                    'source_payment_id': source.get('source_payment_id'),
                    'source_free_versement_id': source.get('source_free_versement_id'),
                    'amount': round(product_amount_chunk, 2),
                    'source_amount': round(source_amount_chunk, 2),
                    'applied_weight': round(applied_weight, 3),
                    'source_weight': round(source_weight_chunk, 3),
                    'source_purity': float(source.get('source_purity') or 0),
                    'source_rate': float(source.get('source_rate') or 0),
                })

    @staticmethod
    def _positive_source_payment_id(entry):
        try:
            source_id = int(entry.get('source_payment_id') or 0)
        except (TypeError, ValueError):
            source_id = 0
        return source_id if source_id > 0 else None

    @staticmethod
    def _positive_source_free_versement_id(entry):
        try:
            source_id = int(entry.get('source_free_versement_id') or 0)
        except (TypeError, ValueError):
            source_id = 0
        return source_id if source_id > 0 else None

    def _converted_wallet_source_amounts(self, items):
        amounts = {}
        for item in items or []:
            for app in item.get('wallet_source_applications') or []:
                if not app.get('converted_to_product_payment'):
                    continue
                source_id = self._positive_source_payment_id(app)
                if not source_id:
                    continue
                amount = float(app.get('source_amount') or app.get('amount') or 0)
                if amount <= 0:
                    continue
                amounts[source_id] = round(amounts.get(source_id, 0.0) + amount, 2)
        return amounts

    def _converted_free_versement_amounts(self, items):
        amounts = {}
        for item in items or []:
            for app in item.get('wallet_source_applications') or []:
                if not app.get('converted_to_product_payment'):
                    continue
                source_id = self._positive_source_free_versement_id(app)
                if not source_id:
                    continue
                amount = float(app.get('source_amount') or app.get('amount') or 0)
                if amount <= 0:
                    continue
                amounts[source_id] = round(amounts.get(source_id, 0.0) + amount, 2)
        return amounts

    @staticmethod
    def _wallet_plan_consumption_amount(wallet_plan):
        return round(
            sum(
                float(entry.get('source_amount') or entry.get('amount') or 0)
                for entry in (wallet_plan or {}).get('entries', [])
            ),
            2,
        )

    @staticmethod
    def _wallet_plan_consumption_sources(wallet_plan, fallback_deps=None):
        entries = (wallet_plan or {}).get('entries', [])
        if not entries:
            return []

        source_meta = {}
        for dep in fallback_deps or []:
            source_free_id = dep.get('source_free_versement_id')
            source_payment_id = dep.get('id')
            key = (
                'free',
                int(source_free_id),
            ) if source_free_id else ('payment', int(source_payment_id or 0))
            source_meta[key] = dep

        sources = []
        for entry in entries:
            amount = float(entry.get('source_amount') or entry.get('amount') or 0)
            if amount <= 0:
                continue
            source_free_id = entry.get('source_free_versement_id')
            source_payment_id = entry.get('source_payment_id')
            if source_free_id:
                dep = dict(source_meta.get(('free', int(source_free_id)), {}))
                dep.update({
                    'id': source_free_id,
                    'source_free_versement_id': source_free_id,
                    'remaining_amount': amount,
                })
                sources.append(dep)
                continue
            dep = dict(source_meta.get(('payment', int(source_payment_id or 0)), {}))
            dep.update({
                'id': source_payment_id,
                'remaining_amount': amount,
            })
            sources.append(dep)
        return sources

    @staticmethod
    def _item_weight_for_payment_amount(item, amount):
        if item.get('item_type', 'WEIGHT') != 'WEIGHT':
            return 0.0
        allocated_amount = float(item.get('allocated_payment') or 0)
        paid_weight = float(item.get('allocated_paid_weight') or 0)
        if allocated_amount > 0 and paid_weight > 0:
            return round(min(paid_weight, paid_weight * (float(amount) / allocated_amount)), 3)

        item_weight = float(item.get('cart_sold_weight') or 0)
        net_item_price = (
            float(item.get('cart_line_total') or 0)
            * float(item.get('item_discount_ratio') or 1.0)
        )
        item_rate = (net_item_price / item_weight) if item_weight > 0 else 0.0
        return round(min(item_weight, float(amount) / item_rate), 3) if item_rate > 0 else 0.0

    def _assign_wallet_sources_to_items(self, items, wallet_plan):
        source_entries = []
        for entry in (wallet_plan or {}).get('entries', []):
            source_id = self._positive_source_payment_id(entry)
            source_free_versement_id = self._positive_source_free_versement_id(entry)
            amount = float(entry.get('amount') or 0)
            if amount <= 0.001 or entry.get('is_weighted'):
                continue
            source_entries.append(dict(
                entry,
                source_payment_id=source_id,
                source_free_versement_id=source_free_versement_id,
                remaining_amount=amount,
            ))

        if not source_entries:
            return

        source_idx = 0
        for item in items:
            allocated_amount = float(item.get('allocated_payment') or 0)
            if allocated_amount <= 0.001:
                continue

            applications = item.setdefault('wallet_source_applications', [])
            existing_amount = sum(float(app.get('amount') or 0) for app in applications)
            item_capacity = max(0.0, allocated_amount - existing_amount)
            while item_capacity > 0.001 and source_idx < len(source_entries):
                source = source_entries[source_idx]
                source_remaining = float(source.get('remaining_amount') or 0)
                if source_remaining <= 0.001:
                    source_idx += 1
                    continue

                amount_chunk = min(item_capacity, source_remaining)
                source['remaining_amount'] = source_remaining - amount_chunk
                item_capacity -= amount_chunk
                applications.append({
                    'source_payment_id': source['source_payment_id'],
                    'source_free_versement_id': source.get('source_free_versement_id'),
                    'amount': round(amount_chunk, 2),
                    'source_amount': round(amount_chunk, 2),
                    'applied_weight': self._item_weight_for_payment_amount(item, amount_chunk),
                    'source_weight': 0.0,
                    'source_purity': float(source.get('source_purity') or 0),
                    'source_rate': float(source.get('source_rate') or 0),
                })

    @staticmethod
    def _item_wallet_amount(item):
        return sum(
            float(app.get('amount') or 0)
            for app in (item.get('wallet_source_applications') or [])
        )

    @staticmethod
    def _item_wallet_paid_weight(item):
        return sum(
            float(app.get('applied_weight') or 0)
            for app in (item.get('wallet_source_applications') or [])
        )

    def _item_cash_amount(self, item):
        return round(
            max(
                0.0,
                float(item.get('allocated_payment') or 0) - self._item_wallet_amount(item),
            ),
            2,
        )

    @staticmethod
    def _single_sale_id(sale_ids):
        clean_ids = {int(sale_id) for sale_id in sale_ids if sale_id}
        return next(iter(clean_ids)) if len(clean_ids) == 1 else None

    def _cashbox_document_buckets(self, new_items, reserved_items, new_sale_id, new_sale_is_fully_paid):
        buckets = []

        new_cash_amount = sum(self._item_cash_amount(item) for item in new_items)
        if new_cash_amount > 0.005 and new_sale_is_fully_paid:
            buckets.append({
                'amount': new_cash_amount,
                'transaction_type': 'SALE',
                'client_operation_type': 'FACTURE_VENTE',
                'related_sale_id': int(new_sale_id) if new_sale_id else None,
                'description': f"Vente/Paiement #{new_sale_id}",
            })

        reserved_items = [item for item in reserved_items if not item.get('client_versement_id')]
        reserved_cash_amount = sum(self._item_cash_amount(item) for item in reserved_items)
        if reserved_cash_amount > 0.005:
            related_sale_id = self._single_sale_id(item.get('_old_sale_id') for item in reserved_items)
            buckets.append({
                'amount': reserved_cash_amount,
                'transaction_type': 'DEBT_PAYMENT',
                'client_operation_type': 'VERSEMENT_PRODUIT',
                'related_sale_id': related_sale_id,
                'description': (
                    f"Versement produit - Vente #{related_sale_id}"
                    if related_sale_id else "Versement produit"
                ),
            })

        return buckets

    def _record_cashbox_payments(self, payments_dict, buckets, client_id):
        active_buckets = [bucket for bucket in buckets if float(bucket.get('amount') or 0) > 0.005]
        total_bucket_amount = sum(float(bucket['amount']) for bucket in active_buckets)
        if total_bucket_amount <= 0:
            return

        for curr_id, payment in payments_dict.items():
            amount_paid = float(payment.get('amount') or 0)
            if amount_paid <= 0:
                continue

            remaining_currency_amount = amount_paid
            for idx, bucket in enumerate(active_buckets):
                if idx == len(active_buckets) - 1:
                    bucket_currency_amount = remaining_currency_amount
                else:
                    bucket_ratio = float(bucket['amount']) / total_bucket_amount
                    bucket_currency_amount = round(amount_paid * bucket_ratio, 3)
                    remaining_currency_amount = round(
                        remaining_currency_amount - bucket_currency_amount,
                        3,
                    )

                if bucket_currency_amount <= 0:
                    continue
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=curr_id,
                    amount=bucket_currency_amount,
                    transaction_type=bucket['transaction_type'],
                    description=bucket['description'],
                    session_id=self.session_info['id'],
                    related_sale_id=bucket.get('related_sale_id'),
                    client_id=client_id,
                    client_operation_type=bucket['client_operation_type'],
                )

    def _versement_item_payload(self, item, discount_ratio):
        is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
        total_amount = float(item.get('cart_line_total') or 0) * discount_ratio
        total_weight = float(item.get('cart_sold_weight') or 0) if is_weight else 0.0
        item_kind = 'WEIGHT' if is_weight else 'PRODUCT'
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
                if total_weight > 0 else float(item.get('metal_cost_per_gram') or 0)
            ),
            'notes': 'Creer un versement',
        }

    def _record_versement_cash_payments(self, versement_id, amount_dzd, paid_weight,
                                        payments_dict, client_id, description,
                                        inventory_id=None):
        amount_dzd = round(float(amount_dzd or 0), 2)
        if amount_dzd <= 0.005:
            return True

        total_physical_dzd = sum(
            float(payment.get('amount') or 0) * float(payment.get('rate') or 1)
            for payment in (payments_dict or {}).values()
        )
        if total_physical_dzd <= 0.005:
            return True

        remaining_base = amount_dzd
        remaining_weight = max(0.0, float(paid_weight or 0))
        active_payments = [
            (currency_id, payment)
            for currency_id, payment in (payments_dict or {}).items()
            if float(payment.get('amount') or 0) > 0
        ]
        for index, (currency_id, payment) in enumerate(active_payments):
            native_amount = float(payment.get('amount') or 0)
            rate = float(payment.get('rate') or 1)
            payment_base = native_amount * rate
            if index == len(active_payments) - 1:
                base_part = remaining_base
                weight_part = remaining_weight
                native_part = round(base_part / rate, 3) if rate > 0 else native_amount
            else:
                ratio = payment_base / total_physical_dzd
                base_part = min(remaining_base, round(amount_dzd * ratio, 2))
                weight_part = min(remaining_weight, round(float(paid_weight or 0) * ratio, 3))
                native_part = min(native_amount, round(base_part / rate, 3) if rate > 0 else native_amount)
                remaining_base = round(remaining_base - base_part, 2)
                remaining_weight = round(max(0.0, remaining_weight - weight_part), 3)

            if base_part <= 0.005:
                continue
            payment_rate = round((base_part / weight_part), 2) if weight_part > 0 else 0.0
            payment_id = self.manager.client_payments.add_versement_payment(
                versement_id,
                base_part,
                paid_weight=weight_part,
                current_gold_rate=payment_rate,
                currency_id=currency_id,
                user_id=self.session_info['user_id'],
                notes=description,
                payment_method=payment.get('code'),
                cash_transaction={
                    'location_id': self.session_info['location_id'],
                    'currency_id': currency_id,
                    'amount': native_part,
                    'transaction_type': 'VERSEMENT_PAYMENT',
                    'description': description,
                    'session_id': self.session_info['id'],
                },
                inventory_id=inventory_id,
            )
            if not payment_id:
                return False
        return True

    def _record_versement_wallet_payments(self, versement_id, items):
        for item in items:
            for app in item.get('wallet_source_applications') or []:
                amount = round(float(app.get('amount') or 0), 2)
                if amount <= 0.005:
                    continue
                source_amount = round(float(app.get('source_amount') or amount), 2)
                source_payment_id = self._positive_source_payment_id(app)
                source_free_versement_id = self._positive_source_free_versement_id(app)
                paid_weight = float(app.get('applied_weight') or 0)
                payment_rate = round((amount / paid_weight), 2) if paid_weight > 0 else 0.0
                payment_id = self.manager.client_payments.add_versement_payment(
                    versement_id,
                    amount,
                    paid_weight=paid_weight,
                    current_gold_rate=payment_rate,
                    currency_id=1,
                    user_id=self.session_info['user_id'],
                    notes=f"Solde libre lie au versement: {item.get('name', 'Article')}",
                    source_free_versement_id=source_free_versement_id,
                    source_client_payment_id=source_payment_id,
                    source_amount_to_use=source_amount,
                    inventory_id=item.get('id') or item.get('inventory_id'),
                )
                if not payment_id:
                    return False
                if source_payment_id:
                    self.manager.client_payments.consume_payment(source_payment_id, source_amount)
                app['converted_to_product_payment'] = True
        return True

    def _create_versement_for_new_items(self, client_id, items, discount_ratio, payments_dict):
        if not self._has_versement_add_permission():
            self._reject_versement_permission_denied()
            return None
        total_amount = round(
            sum(float(item.get('cart_line_total') or 0) * discount_ratio for item in items),
            2,
        )
        total_weight = round(
            sum(
                float(item.get('cart_sold_weight') or 0)
                for item in items
                if item.get('item_type', 'WEIGHT') == 'WEIGHT'
            ),
            3,
        )
        versement_items = [self._versement_item_payload(item, discount_ratio) for item in items]
        versement_id = self.manager.client_payments.create_versement(
            client_id=client_id,
            versement_type='VERSEMENT_PRODUIT',
            total_amount=total_amount,
            total_weight=total_weight,
            items=versement_items,
            initial_payment_amount=0.0,
            currency_id=1,
            user_id=self.session_info['user_id'],
            notes='Creer un versement',
        )
        if not versement_id:
            return None

        if not self._record_versement_wallet_payments(versement_id, items):
            return None

        for item in items:
            cash_amount = self._item_cash_amount(item)
            if cash_amount <= 0.005:
                continue
            paid_weight = 0.0
            if item.get('item_type', 'WEIGHT') == 'WEIGHT':
                paid_weight = max(
                    0.0,
                    float(item.get('allocated_paid_weight') or 0)
                    - self._item_wallet_paid_weight(item),
                )
            if not self._record_versement_cash_payments(
                versement_id,
                cash_amount,
                paid_weight,
                payments_dict,
                client_id,
                f"Creer un versement #{versement_id}",
                inventory_id=item.get('id') or item.get('inventory_id'),
            ):
                return None
        return versement_id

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

    def _record_payments_for_new_items(self, items, sale_id, client_id, discount_ratio,
                                       sale_is_fully_paid=False):
        if sale_is_fully_paid:
            return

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
            p_type  = 'ACOMPTE_PRODUIT'
            note    = f"Acompte sur: {item.get('name')}"
            item_purity = self._item_purity(item)
            applications = item.get('wallet_source_applications') or []
            app_amount = 0.0
            app_weight = 0.0

            for app in applications:
                source_payment_id = self._positive_source_payment_id(app)
                if not source_payment_id:
                    continue
                amount = round(float(app.get('amount') or 0), 2)
                source_amount = round(float(app.get('source_amount') or amount), 2)
                weight = round(float(app.get('applied_weight') or 0), 3) if is_w else 0.0
                if amount <= 0:
                    continue
                if self._record_payment_row(
                    client_id, sale_id, item, amount, weight, p_type, note,
                    item_purity, source_payment_id, source_amount
                ):
                    recorded = True
                    app['converted_to_product_payment'] = True
                    app_amount += amount
                    app_weight += weight

            remaining_amount = round(max(0.0, alloc_pay - app_amount), 2)
            remaining_weight = round(max(0.0, p_w - app_weight), 3) if is_w else 0.0
            if remaining_amount > 0.005:
                if self._record_payment_row(
                    client_id, sale_id, item, remaining_amount, remaining_weight,
                    p_type, note, item_purity, None
                ):
                    recorded = True

        if recorded:
            self.manager.sales.recalculate_sale_status(sale_id)

    def _record_payment_row(self, client_id, sale_id, item, amount, weight,
                            payment_type, note, purity, source_payment_id=None,
                            source_amount_to_use=None):
        payment_rate = round((amount / weight), 2) if weight > 0 else 0.0
        p_id = self.manager.client_payments.add_payment(
            client_id=client_id,
            amount=amount,
            payment_type=payment_type,
            sale_id=sale_id,
            inventory_id=item.get('id'),
            user_id=self.session_info['user_id'],
            notes=note,
            metal_rate_at_payment=payment_rate,
            purchased_weight=weight,
            metal_purity_at_payment=purity,
            source_payment_id=source_payment_id,
            source_amount_to_use=source_amount_to_use,
        )
        if p_id:
            self.manager.client_payments.consume_payment(p_id, amount)
            return True
        return False

    def _consume_wallet(self, client_id, wallet_used, avail_deps, sale_id,
                        already_consumed_sources=None,
                        already_consumed_free_versements=None):
        already_consumed_sources = dict(already_consumed_sources or {})
        already_consumed_free_versements = dict(already_consumed_free_versements or {})
        rem_to_consume = wallet_used
        for dep in avail_deps:
            if rem_to_consume <= 0.001:
                break
            available = self._deposit_remaining_amount(dep)
            if available <= 0:
                continue
            try:
                dep_id = int(dep.get('id') or 0)
            except (TypeError, ValueError):
                dep_id = 0
            try:
                source_free_versement_id = int(dep.get('source_free_versement_id') or 0)
            except (TypeError, ValueError):
                source_free_versement_id = 0

            if source_free_versement_id > 0:
                already_used = min(
                    available,
                    rem_to_consume,
                    float(already_consumed_free_versements.get(source_free_versement_id, 0.0) or 0.0),
                )
                if already_used > 0:
                    rem_to_consume = max(0.0, rem_to_consume - already_used)
                    available = max(0.0, available - already_used)
                    already_consumed_free_versements[source_free_versement_id] = max(
                        0.0,
                        float(already_consumed_free_versements.get(source_free_versement_id, 0.0) or 0.0) - already_used,
                    )
                    if rem_to_consume <= 0.001:
                        break
                    if available <= 0.001:
                        continue

            if dep_id > 0:
                already_used = min(
                    available,
                    rem_to_consume,
                    float(already_consumed_sources.get(dep_id, 0.0) or 0.0),
                )
                if already_used > 0:
                    rem_to_consume = max(0.0, rem_to_consume - already_used)
                    available = max(0.0, available - already_used)
                    already_consumed_sources[dep_id] = max(
                        0.0,
                        float(already_consumed_sources.get(dep_id, 0.0) or 0.0) - already_used,
                    )
                    if rem_to_consume <= 0.001:
                        break
                    if available <= 0.001:
                        continue

            to_use = min(available, rem_to_consume)

            if source_free_versement_id > 0:
                self.manager.client_payments.consume_free_versement(
                    source_free_versement_id,
                    to_use,
                    client_id=client_id,
                )
            elif dep_id == -999999:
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
                self.manager.client_payments.consume_payment(dep_id, to_use)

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


    def _fix_orphan_reserved_items(self, reserved_items):
        fixed_new_items = []
        fixed_reserved_items = []
        for item in reserved_items:
            inv_id = item.get('id') or item.get('inventory_id')
            barcode = item.get('barcode', '') 

            if not item.get('client_versement_id') and inv_id:
                try:
                    with self.manager.db.get_db_connection() as conn:
                        cursor = conn.cursor(buffered=True)
                        cursor.execute("SET SESSION query_cache_type = OFF")
                        cursor.execute("SELECT 1 FROM Inventory WHERE id = %s FOR UPDATE", (inv_id,))
                        cursor.fetchall() 
                        cursor.close() # 🟢 إغلاق إجباري للمؤشر كان مفقوداً هنا!
                        conn.commit()
                except Exception as e:
                    print(f"[DEBUG POS] ERREUR SQL lors de la recherche du versement: {e}")

            has_client_versement = bool(item.get('client_versement_id'))
            old_sale_id = self.get_old_sale_id(inv_id) if not has_client_versement else None

            if not has_client_versement and not old_sale_id:
                item['status'] = 'Available'
                if item.get('item_type') == 'WEIGHT':
                    item['remaining_weight'] = item.get('cart_sold_weight', 0)
                    item['remaining_quantity'] = 1
                else:
                    item['remaining_quantity'] = item.get('cart_sold_qty', 1)
                    item['remaining_weight'] = 0.0
                item.pop('exact_remaining_debt', None)
                item.pop('client_versement_id', None)
                fixed_new_items.append(item)
            else:
                fixed_reserved_items.append(item)
                
        return fixed_new_items, fixed_reserved_items

    def _ensure_versement_for_orphan_item(self, client_id, item, amount_paid, paid_weight):
        """
        إنشاء versement produit جديد لمنتج محجوز بدون versement ولا legacy sale.
        """
        # 🟢 تم تصحيح اسم دالة الصلاحيات هنا
        if not self._has_versement_add_permission():
            return False

        total_amount = float(item.get('cart_line_total') or 0) * float(item.get('item_discount_ratio') or 1.0)
        total_weight = float(item.get('cart_sold_weight') or 0)
        
        # بناء payload للعنصر
        is_weight = item.get('item_type', 'WEIGHT') == 'WEIGHT'
        item_kind = 'WEIGHT' if is_weight else 'PRODUCT'
        payload_item = {
            'inventory_id': item.get('id') or item.get('inventory_id'),
            'item_kind': item_kind,
            'description': item.get('name') or item.get('product_name') or 'Article',
            'total_amount': total_amount,
            'total_weight': total_weight,
            'paid_weight': 0.0,
            'metal_type_id': item.get('metal_type_id'),
            'metal_purity': self._item_purity(item),
            'metal_rate_reference': (
                round(total_amount / total_weight, 2) if total_weight > 0 else float(item.get('metal_cost_per_gram') or 0)
            ),
            'notes': 'Versement cree automatiquement pour orphelin',
        }
        
        versement_id = self.manager.client_payments.create_versement(
            client_id=client_id,
            versement_type='VERSEMENT_PRODUIT',
            total_amount=total_amount,
            total_weight=total_weight,
            items=[payload_item],
            initial_payment_amount=0.0,
            currency_id=1,
            user_id=self.session_info['user_id'],
            notes='Versement cree automatiquement pour orphelin',
        )
        if versement_id:
            item['client_versement_id'] = versement_id
            logger.info(f"Created new product versement {versement_id} for orphan item {item.get('id')}")
            return True
        return False