import logging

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
            print(f"[DEBUG] get_old_sale_id → sale: {sale_id} / item: {inventory_id}")
        else:
            print(f"[DEBUG-ERROR] Aucune vente trouvée pour l'article {inventory_id}!")
        return sale_id

    def _apply_versement_to_old_sale(self, client_id, item, amount_paid, old_sale_id):
        """
        تجهيز البيانات الحسابية وتمريرها للمدير المالي (SalesManager) 
        لتطبيق الدفعة في معاملة قاعدة بيانات آمنة (Atomic Transaction).
        """
        try:
            inventory_id = item['id']
            print(f"\n[DEBUG-POS] === DEBUT _apply_versement_to_old_sale ===")
            print(f"[DEBUG-POS] Sale: {old_sale_id} | Item: {inventory_id} | Payé: {amount_paid}")

            # الحسابات الرياضية
            is_w         = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            item_weight  = float(item.get('cart_sold_weight', 1)) if is_w else 1
            item_total   = float(item.get('cart_line_total', 0))
            metal_rate   = (item_total / item_weight) if item_weight > 0 else 0

            discount_ratio = float(item.get('item_discount_ratio', 1.0))
            gross_amount   = (amount_paid / discount_ratio) if discount_ratio > 0 else item_total
            applied_discount = gross_amount - amount_paid

            if is_w and item.get('allocated_paid_weight') is not None:
                paid_weight = round(
                    min(item_weight, max(0.0, float(item.get('allocated_paid_weight') or 0.0))),
                    3
                )
            else:
                paid_weight = round(
                    (gross_amount / metal_rate), 3
                ) if (metal_rate > 0 and is_w) else 0.0
            effective_rate = round((amount_paid / paid_weight), 2) if paid_weight > 0 else metal_rate

            print(f"[DEBUG-POS] Metal rate: {metal_rate} | Poids calculé: {paid_weight}")

            # تمرير المعاملة للمدير المالي لضمان الـ ACID
            success = self.manager.sales.process_reserved_item_payment(
                client_id=client_id,
                inventory_id=inventory_id,
                old_sale_id=old_sale_id,
                amount_paid=amount_paid,
                applied_discount=applied_discount,
                paid_weight=paid_weight,
                metal_rate=effective_rate,
                user_id=self.session_info['user_id'],
                item_name=item.get('name', 'Article')
            )

            if success:
                print(f"[DEBUG-POS] === FIN _apply_versement_to_old_sale SUCCÈS ===\n")
            else:
                print(f"[DEBUG-POS-ERROR] Echec de la transaction en base de données.")

        except Exception as e:
            logging.error(f"Erreur _apply_versement_to_old_sale: {e}")
            print(f"[DEBUG-POS-ERROR] Erreur: {e}")
