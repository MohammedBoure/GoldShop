import logging
from PySide6.QtWidgets import QMessageBox

logger = logging.getLogger("JEWELLERY_SYS")
PERM_VERSEMENT_ADD = "act_versement_add"
PERM_VERSEMENT_CREATE_FACTURE = "act_versement_create_facture"

class POSReservedItemHandler:
    """
    Mixin — معالجة المنتجات المحجوزة مسبقاً (Partially_Sold):
    تعتمد بالكامل على Backend Managers لضمان أمان المعاملات المالية والمحاسبية.
    يعتمد على: self.manager, self.session_info
    """

    def get_old_sale_id(self, inventory_id: int):
        """تجلب رقم الفاتورة القديمة المرتبطة بمنتج محجوز."""
        sale_id = self.manager.sale_items.get_latest_sale_id_for_item(inventory_id)
        if sale_id:
            logger.debug("Resolved legacy sale for reserved item %s: sale=%s", inventory_id, sale_id)
        else:
            logger.debug("No legacy sale found for reserved item %s", inventory_id)
        return sale_id

    @staticmethod
    def _positive_source_payment_id(source_payment_id):
        try:
            source_id = int(source_payment_id or 0)
        except (TypeError, ValueError):
            source_id = 0
        return source_id if source_id > 0 else None

    def _has_versement_permission(self, permission_key):
        return bool(getattr(self, "_has_ui_permission", lambda _key: True)(permission_key))

    def _warn_versement_permission_denied(self, message):
        QMessageBox.warning(self, "Permissions", message)

    def _record_reserved_product_payment(self, client_id, inventory_id, old_sale_id,
                                     amount_paid, applied_discount, paid_weight,
                                     metal_rate, item, source_payment_id=None,
                                     source_free_versement_id=None,
                                     source_amount_to_use=None):
        """
        Enregistre un paiement sur un produit déjà partiellement payé (Partially_Sold).
        - Si le produit est lié à un versement actif (client_versement_id), on ajoute une ligne
        dans ClientVersementPayments.
        - Sinon, on utilise l'ancienne méthode via SalesManager.process_reserved_item_payment.
        """
        amount_paid = float(amount_paid or 0)
        if amount_paid <= 0.005:
            return True

        if not self._has_versement_permission(PERM_VERSEMENT_ADD):
            self._warn_versement_permission_denied(
                "Vous n'avez pas la permission de completer un versement produit."
            )
            return False

        client_versement_id = item.get('client_versement_id')
        if client_versement_id:
            # 🟢 تصحيح المبلغ إذا تجاوز المتبقي من الـ Versement
            remaining = self.manager.client_payments.get_versement_remaining(client_versement_id)
            if remaining is not None:
                if amount_paid > remaining + 0.01:   # تسامح بسيط
                    amount_paid = remaining
                    if amount_paid <= 0.005:
                        return False

            location_id = self.session_info.get('location_id')
            cash_transaction = None
            if not source_payment_id and not source_free_versement_id and location_id:
                cash_transaction = {
                    'location_id': location_id,
                    'currency_id': 1,
                    'amount': amount_paid,
                    'transaction_type': 'VERSEMENT_PAYMENT',
                    'description': f"Ajouter un paiement au versement #{client_versement_id}",
                    'session_id': self.session_info.get('id'),
                }

            payment_id = self.manager.client_payments.add_versement_payment(
                int(client_versement_id),
                amount_paid,
                paid_weight=max(0.0, float(paid_weight or 0)),
                current_gold_rate=max(0.0, float(metal_rate or 0)),
                currency_id=1,
                user_id=self.session_info['user_id'],
                notes=f"Ajouter un paiement au versement: {item.get('name', 'Article')}",
                source_client_payment_id=self._positive_source_payment_id(source_payment_id),
                source_free_versement_id=self._positive_source_payment_id(source_free_versement_id),
                source_amount_to_use=source_amount_to_use,
                cash_transaction=cash_transaction,
                inventory_id=inventory_id,
            )
            if payment_id and (source_payment_id or source_free_versement_id):
                source_payment_id = self._positive_source_payment_id(source_payment_id)
                source_amount = float(source_amount_to_use or amount_paid)
                if source_payment_id:
                    self.manager.client_payments.consume_payment(source_payment_id, source_amount)
                item.setdefault('_converted_source_payments', []).append({
                    'source_payment_id': source_payment_id,
                    'source_free_versement_id': self._positive_source_payment_id(source_free_versement_id),
                    'amount': amount_paid,
                    'source_amount': source_amount,
                })
            return bool(payment_id)

        # Cas où il n'y a pas de client_versement_id (ancienne facture legacy)
        if not old_sale_id:
            logger.warning(
                "Reserved product payment rejected without client_versement_id or legacy sale | "
                "client=%s inventory=%s amount=%s",
                client_id,
                inventory_id,
                amount_paid,
            )
            QMessageBox.warning(
                self,
                "Versement produit introuvable",
                "Ce produit reserve n'a ni versement actif ni facture legacy. "
                "Le paiement n'a pas ete enregistre.",
            )
            return False

        return self.manager.sales.process_reserved_item_payment(
            client_id=client_id,
            inventory_id=inventory_id,
            old_sale_id=old_sale_id,
            amount_paid=amount_paid,
            applied_discount=max(0.0, float(applied_discount or 0)),
            paid_weight=max(0.0, float(paid_weight or 0)),
            metal_rate=max(0.0, float(metal_rate or 0)),
            user_id=self.session_info['user_id'],
            item_name=item.get('name', 'Article'),
            source_payment_id=self._positive_source_payment_id(source_payment_id),
            metal_purity_at_payment=float(item.get('metal_purity_at_sale') or 0),
            source_amount_to_use=source_amount_to_use,
        )

    def _offer_facture_for_completed_versement(self, versement_id):
        if not versement_id:
            return None
        get_details = getattr(self.manager.sales, "get_versement_details", None)
        create_facture = getattr(self.manager.sales, "create_facture_from_versement", None)
        if not get_details or not create_facture:
            return None
        details = get_details(int(versement_id)) or {}
        if str(details.get('status') or details.get('versement_status') or '').upper() != 'PAID':
            return None
        if str(details.get('versement_type') or '').upper() != 'VERSEMENT_PRODUIT':
            return None
        if details.get('linked_sale_id') or details.get('sale_id'):
            return details.get('linked_sale_id') or details.get('sale_id')
        if not POSReservedItemHandler._has_versement_permission(self, PERM_VERSEMENT_CREATE_FACTURE):
            logger.warning(
                "Completed product versement facture creation blocked by permissions | versement_id=%s",
                versement_id,
            )
            POSReservedItemHandler._warn_versement_permission_denied(
                self,
                "Vous n'avez pas la permission de creer une facture depuis ce versement complet.",
            )
            return None
        logger.info("Completed product versement detected; creating facture | versement_id=%s", versement_id)
        ok, result = create_facture(int(versement_id), user_id=self.session_info.get('user_id'))
        if not ok:
            logger.warning(
                "Completed product versement facture creation failed | versement_id=%s reason=%s",
                versement_id,
                result,
            )
            QMessageBox.warning(self, "Facture", str(result))
            return None
        logger.info(
            "Completed product versement facture created | versement_id=%s sale_id=%s",
            versement_id,
            result,
        )
        QMessageBox.information(
            self,
            "Facture",
            f"Facture creee automatiquement pour le versement #{int(versement_id)}.",
        )
        return result

    def _apply_versement_to_old_sale(self, client_id, item, amount_paid, old_sale_id):
        """
        Applique un paiement sur un produit partiellement payé (Partially_Sold).
        Corrige le montant si nécessaire et finalise le versement après succès.
        """
        try:
            amount_paid = float(amount_paid or 0)
            if amount_paid <= 0.005:
                logging.info(
                    "Skipped reserved item payment without actual amount "
                    f"(sale={old_sale_id}, item={item.get('id')})."
                )
                return True

            # Calcul du prix restant réel de l'article après remise
            item_total = float(item.get('cart_line_total') or 0)
            discount_ratio = float(item.get('item_discount_ratio') or 1.0)
            net_item_price = item_total * discount_ratio
            allocated_already = float(item.get('allocated_payment') or 0)
            remaining_price = max(0.0, net_item_price - allocated_already)

            # Correction du montant s'il dépasse légèrement le dû (arrondis)
            if amount_paid > remaining_price + 0.01:
                logger.warning(
                    f"Payment amount {amount_paid} exceeds remaining price {remaining_price}. Adjusting."
                )
                amount_paid = remaining_price
                if amount_paid <= 0.005:
                    return True

            inventory_id = item['id']
            logger.debug(
                "Applying reserved item payment | sale=%s item=%s amount=%s",
                old_sale_id,
                inventory_id,
                amount_paid,
            )

            # Calcul du poids payé et du taux effectif
            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            item_weight = float(item.get('cart_sold_weight', 1)) if is_weight else 1
            metal_rate = (net_item_price / item_weight) if item_weight > 0 else 0

            if is_weight and item.get('allocated_paid_weight') is not None:
                paid_weight = round(
                    min(item_weight, max(0.0, float(item.get('allocated_paid_weight') or 0.0))),
                    3
                )
            else:
                paid_weight = round(
                    (amount_paid / metal_rate), 3
                ) if (metal_rate > 0 and is_weight) else 0.0
            effective_rate = round((amount_paid / paid_weight), 2) if paid_weight > 0 else metal_rate

            # Gestion des sources de portefeuille (wallet)
            applications = [
                app for app in (item.get('wallet_source_applications') or [])
                if float(app.get('amount') or 0) > 0.005
            ]
            if applications:
                total_app_amount = 0.0
                total_app_weight = 0.0
                all_success = True
                for app in applications:
                    remaining_to_apply = max(0.0, amount_paid - total_app_amount)
                    raw_app_amount = float(app.get('amount') or 0)
                    raw_source_amount = float(app.get('source_amount') or raw_app_amount)
                    app_amount = min(raw_app_amount, remaining_to_apply)
                    app_source_amount = raw_source_amount
                    app_weight = float(app.get('applied_weight') or 0)
                    if raw_app_amount > 0 and app_amount < raw_app_amount:
                        ratio = app_amount / raw_app_amount
                        app_weight = app_weight * ratio
                        app_source_amount = raw_source_amount * ratio
                    if app_amount <= 0:
                        continue
                    app_discount = 0.0
                    app_rate = round((app_amount / app_weight), 2) if app_weight > 0 else effective_rate
                    ok = self._record_reserved_product_payment(
                        client_id, inventory_id, old_sale_id,
                        app_amount, app_discount, app_weight, app_rate, item,
                        source_payment_id=app.get('source_payment_id'),
                        source_free_versement_id=app.get('source_free_versement_id'),
                        source_amount_to_use=app_source_amount,
                    )
                    all_success = all_success and ok
                    if ok:
                        app['converted_to_product_payment'] = True
                    total_app_amount = round(total_app_amount + app_amount, 2)
                    total_app_weight = round(total_app_weight + app_weight, 3)

                remaining_amount = max(0.0, amount_paid - total_app_amount)
                remaining_weight = max(0.0, paid_weight - total_app_weight)
                if remaining_amount > 0.005:
                    rem_discount = 0.0
                    rem_rate = round((remaining_amount / remaining_weight), 2) if remaining_weight > 0 else effective_rate
                    ok = self._record_reserved_product_payment(
                        client_id, inventory_id, old_sale_id,
                        remaining_amount, rem_discount, remaining_weight,
                        rem_rate, item,
                    )
                    all_success = all_success and ok

                if all_success:
                    self._finalize_versement_if_completed(item.get('client_versement_id'))
                    logger.debug("Reserved item payment applied successfully | item=%s", inventory_id)
                else:
                    logger.warning("Reserved item payment failed in database | item=%s", inventory_id)
                return all_success

            # Cas sans applications de portefeuille
            applied_discount = 0.0
            success = self._record_reserved_product_payment(
                client_id, inventory_id, old_sale_id,
                amount_paid, applied_discount, paid_weight, effective_rate, item,
            )

            if success:
                self._finalize_versement_if_completed(item.get('client_versement_id'))
                logger.debug("Reserved item payment applied successfully | item=%s", inventory_id)
            else:
                logger.warning("Reserved item payment failed in database | item=%s", inventory_id)
            return success

        except Exception as e:
            logger.exception("Erreur _apply_versement_to_old_sale: %s", e)
            return False
        
    def _finalize_versement_if_completed(self, versement_id):
        """
        Vérifie si le versement est complètement payé et le ferme avec facture.
        Force la mise à jour du statut et de la facture si nécessaire.
        """
        if not versement_id:
            return
        try:
            # 1. Récupérer le montant restant
            remaining = self.manager.client_payments.get_versement_remaining(versement_id)
            if remaining is None:
                return
            # 2. Si le solde restant est nul ou presque (tolérance 0.05 DA)
            if remaining <= 0.05:
                with self.manager.db.get_db_connection() as conn:
                    cursor = conn.cursor()
                    # 2.1 Forcer le statut du versement à PAID et mettre à jour completed_at
                    cursor.execute("""
                        UPDATE ClientVersements
                        SET status = 'PAID',
                            completed_at = COALESCE(completed_at, NOW()),
                            updated_at = NOW()
                        WHERE id = %s AND status != 'PAID'
                    """, (versement_id,))
                    # 2.2 Si le versement a des items (produits), marquer chaque item comme DELIVERED
                    cursor.execute("""
                        UPDATE ClientVersementItems
                        SET status = 'DELIVERED',
                            updated_at = NOW()
                        WHERE versement_id = %s
                        AND status != 'DELIVERED'
                        AND (remaining_weight <= 0.005 OR total_weight <= 0)
                    """, (versement_id,))
                    conn.commit()
                # 3. Créer la facture si le versement est de type VERSEMENT_PRODUIT
                self._offer_facture_for_completed_versement(versement_id)
        except Exception as e:
            logger.error(f"Error finalizing versement {versement_id}: {e}")