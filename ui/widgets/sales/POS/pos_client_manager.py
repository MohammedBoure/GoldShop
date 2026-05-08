from PySide6.QtWidgets import QMessageBox, QDialog
from PySide6.QtCore import QSize
import qtawesome as qta


class POSClientManager:
    """
    Mixin — إدارة العملاء، تحديد العميل الحالي، الدفعات الحرة.
    يعتمد على: self.manager, self.session_info, self.clients_data,
               self.current_client_id, self.btn_select_client,
               self.btn_add_versement
    """

    def load_clients(self, keep_client_id=None, is_reserved_auto=False):
        try:
            self.clients_data = self.manager.customers.get_all_customers_with_balances()
            target_id = keep_client_id
            if not target_id:
                default_client = next(
                    (c for c in self.clients_data
                     if "passager" in c['name'].lower() or "comptoir" in c['name'].lower()),
                    None
                )
                target_id = default_client['id'] if default_client else 1
            self.set_current_client(target_id, is_reserved_auto)
        except Exception as e:
            print(f"Error loading clients: {e}")

    def set_current_client(self, client_id, is_reserved_auto=False):
        self.current_client_id = client_id
        client = next((c for c in self.clients_data if c['id'] == client_id), None)

        if client:
            # 1. حساب الرصيد المتاح
            available_deposits = self.manager.client_payments.get_available_deposits(client_id)
            total_available = sum(float(d['remaining_amount']) for d in available_deposits)

            # 2. إظهار/إخفاء الرصيد في الـ Label الخارجي (خارج الزر)
            if hasattr(self, 'lbl_client_balance'):
                if total_available > 0:
                    self.lbl_client_balance.setText(f"💰 Solde: {total_available:,.2f} DA")
                    self.lbl_client_balance.show()
                else:
                    self.lbl_client_balance.hide()

            # 3. تحديث الزر ليعرض الاسم فقط (بدون الرصيد)
            if is_reserved_auto:
                self.btn_select_client.setText(f" {client['name']} (Réservé)")
                self.btn_select_client.setStyleSheet("""
                    QPushButton {
                        font-size: 18px; font-weight: bold; color: white;
                        background-color: #8e44ad; border: 2px solid #9b59b6;
                        border-radius: 8px; text-align: left; padding-left: 15px;
                    }
                """)
            else:
                self.btn_select_client.setText(f" {client['name']}")
                self.btn_select_client.setStyleSheet("""
                    QPushButton {
                        font-size: 18px; font-weight: bold; color: #2c3e50;
                        background-color: white; border: 2px solid #bdc3c7;
                        border-radius: 8px; text-align: left; padding-left: 15px;
                    }
                    QPushButton:hover { border: 2px solid #3498db; background-color: #f1f8ff; }
                """)

    def get_valid_client_id(self):
        return self.current_client_id

    def open_client_selection_dialog(self):
        from ui.dialogs.client_selection import ClientSelectionDialog
        dlg = ClientSelectionDialog(self.manager, self)
        if dlg.exec():
            self.load_clients(keep_client_id=dlg.selected_client_id)

    def open_advanced_payment_dialog(self):
        try:
            from ui.widgets.sales.advanced_payment_dialog import AdvancedPaymentDialog
        except ImportError:
            # مسار احتياطي في حال اختلف مكان الملف
            from ..advanced_payment_dialog import AdvancedPaymentDialog

        if not self.cart_items:
            QMessageBox.warning(self, "Panier Vide", "Veuillez d'abord ajouter des articles au panier.")
            return

        # منع الدفع المتقدم للعميل العابر (Passager)
        client_id = self.get_valid_client_id()
        if client_id is None or client_id == 1:
            QMessageBox.warning(
                self, "Client Non Valide",
                "Veuillez sélectionner un client spécifique (pas le client passager) pour un versement sur produit."
            )
            return

        # جلب بيانات العميل الحالي
        client_data = next((c for c in self.clients_data if c['id'] == client_id), None)
        if not client_data:
            QMessageBox.warning(self, "Erreur", "Données du client introuvables.")
            return

        # فتح واجهة الدفع المتقدم
        dlg = AdvancedPaymentDialog(client_data, self.cart_items, self.manager, self.session_info, self)
        
        # إذا تمت العملية بنجاح، نحدث بيانات العميل والسلة
        if dlg.exec() == QDialog.Accepted:
            self.load_clients(keep_client_id=client_id)
            # اختياري: يمكنك تفريغ السلة إذا كان الدفع كاملاً للمنتج
            # self.cart_items.clear()
            # self.refresh_cart()

    def add_client_versement(self):
        client_id = self.get_valid_client_id()
        if client_id is None or client_id == 1:
            QMessageBox.warning(
                self, "Attention",
                "Veuillez sélectionner un client spécifique (pas le client passager)."
            )
            return

        from ui.dialogs.customer_detail_dialog.dialogs import TransactionDialog

        try:
            locs = self.manager.treasury.get_all_locations(only_active=True)
        except Exception:
            locs = []
        if not locs:
            locs = [{'id': self.session_info.get('location_id', 2), 'name': 'Caisse', 'type': 'REGISTER'}]

        try:
            currs = self.manager.currencies.get_all_currencies()
        except Exception:
            currs = [{'id': 1, 'code': 'DZD', 'symbol': 'DA', 'exchange_rate': 1.0}]

        dlg = TransactionDialog('DEPOSIT', locs, currs, parent=self)
        if not dlg.exec():
            return

        data = dlg.get_data()
        amount = float(data.get('amount') or 0)
        if amount <= 0:
            QMessageBox.warning(self, "Erreur", "Montant invalide.")
            return

        if data.get('currency_code') != 'DZD':
            success = self.manager.customers.add_transaction(
                client_id, 'DEPOSIT', amount, data['currency_id'], data['notes'],
                self.session_info.get('user_id', 1)
            )
            if success and data['apply_caisse'] and data['location_id']:
                self.manager.cash_box.add_transaction(
                    location_id=data['location_id'],
                    currency_id=data['currency_id'],
                    amount=amount,
                    transaction_type='DEPOSIT',
                    description=f"Amanat Client | {data['notes']}",
                    session_id=self.session_info.get('id'),
                    client_id=client_id
                )
            if success:
                self.set_current_client(client_id)
            return

        metal_rate = float(data.get('metal_rate_at_payment') or 0)
        purchased_weight = float(data.get('purchased_weight') or 0)
        if data.get('track_weight') and (metal_rate <= 0 or purchased_weight <= 0):
            QMessageBox.warning(self, "Erreur", "Prix/g invalide pour le versement par poids.")
            return

        notes = data['notes'] or "Depot d'acompte / Versement"
        if purchased_weight > 0:
            weight_note = f"Poids acquis: {purchased_weight:.3f} g @ {metal_rate:,.2f} DA/g"
            notes = f"{notes} | {weight_note}"

        payment_id = self.manager.client_payments.add_payment(
            client_id=client_id,
            amount=amount,
            payment_type='VERSEMENT_LIBRE',
            user_id=self.session_info['user_id'],
            notes=notes,
            metal_rate_at_payment=metal_rate,
            purchased_weight=purchased_weight
        )
        if payment_id:
            if data['apply_caisse'] and data['location_id']:
                self.manager.cash_box.add_transaction(
                    location_id=data['location_id'],
                    currency_id=1,
                    amount=amount,
                    transaction_type='PAYMENT',
                    description=f"Versement Libre Client | {notes}",
                    session_id=self.session_info['id'],
                    related_payment_id=payment_id,
                    client_id=client_id
                )
            msg = f"Versement de {amount:,.2f} DA enregistre avec succes."
            if purchased_weight > 0:
                msg += f"\nPoids acquis: {purchased_weight:.3f} g"
            QMessageBox.information(self, "Succes", msg)
            self.set_current_client(client_id)
        return

        pad = VirtualNumpad("Montant du Versement (DA)", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted:
            val_str = pad.get_value()
            if not val_str:
                return
            amount = float(val_str)

            if amount > 0:
                payment_id = self.manager.client_payments.add_payment(
                    client_id=client_id,
                    amount=amount,
                    payment_type='VERSEMENT_LIBRE',
                    user_id=self.session_info['user_id'],
                    notes="Dépôt d'acompte / Versement"
                )
                if payment_id:
                    self.manager.cash_box.add_transaction(
                        location_id=self.session_info['location_id'],
                        currency_id=1,
                        amount=amount,
                        transaction_type='PAYMENT',
                        description="Versement Libre Client",
                        session_id=self.session_info['id'],
                        related_payment_id=payment_id
                    )
                    QMessageBox.information(
                        self, "Succès",
                        f"Versement de {amount:,.2f} DA enregistré avec succès.\n"
                        "Vous pouvez imprimer le Bon de Versement."
                    )
                    self.set_current_client(client_id)
