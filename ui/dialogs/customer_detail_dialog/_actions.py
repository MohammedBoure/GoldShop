# ui/widgets/finance/_actions.py
from PySide6.QtWidgets import QMessageBox
from .dialogs import LegacyPaymentRefundDialog, TransactionDialog


def _code(value):
    return str(value or "").strip().upper()


def _is_top_level_versement(payment_data):
    return (
        _code(payment_data.get("source_kind")) == "CLIENT_VERSEMENT"
        or _code(payment_data.get("document_type")) == "VERSEMENT"
        or bool(payment_data.get("client_versement_id"))
    )


class ActionHandler:
    """مسؤول عن العمليات التفاعلية: إضافة/سحب/حذف/عرض التفاصيل."""

    def __init__(self, dlg):
        self.dlg = dlg

    # ──────────────────────────────────────────────
    #  Transaction (إيداع / سحب)
    # ──────────────────────────────────────────────

    def open_transaction(self, action_type: str):
        d = self.dlg

        locs, currs = [], []
        try:
            if hasattr(d.manager, 'treasury'):
                locs = d.manager.treasury.get_all_locations(only_active=True)
            if hasattr(d.manager, 'currencies'):
                currs = d.manager.currencies.get_all_currencies()
        except Exception:
            pass

        avail = d.current_available_versements if action_type == 'WITHDRAWAL' else []
        dlg   = TransactionDialog(action_type, locs, currs, available_deposits=avail, parent=d)
        if not dlg.exec():
            return

        data = dlg.get_data()
        if data['amount'] <= 0:
            return QMessageBox.warning(d, "Erreur", "Montant invalide ou aucune sélection.")

        is_dzd  = data['currency_code'] == 'DZD'
        success = False

        if is_dzd and action_type == 'DEPOSIT':
            success = self._handle_deposit(data)

        elif is_dzd and action_type == 'WITHDRAWAL':
            success = self._handle_withdrawal(data)

        else:
            success = self._handle_foreign_transaction(action_type, data)

        if success:
            d._load_all_data()
            if action_type == 'DEPOSIT' and is_dzd:
                self._prompt_print_after_deposit()

    # ── sous-actions ──

    def _handle_deposit(self, data) -> bool:
        d = self.dlg
        metal_rate = float(data.get('metal_rate_at_payment') or 0)
        metal_purity = float(data.get('metal_purity_at_payment') or 0)
        purchased_weight = float(data.get('purchased_weight') or 0)
        if data.get('track_weight') and (metal_rate <= 0 or metal_purity <= 0 or purchased_weight <= 0):
            QMessageBox.warning(d, "Erreur", "Prix/g ou titre invalide pour le versement par poids.")
            return False

        notes = data['notes']
        if purchased_weight > 0:
            weight_note = (
                f"Poids acquis: {purchased_weight:.3f} g "
                f"@ {metal_rate:,.2f} DA/g [{metal_purity:.0f}‰]"
            )
            notes = f"{notes} | {weight_note}" if notes else weight_note

        cash_transaction = None
        if data['apply_caisse']:
            cash_transaction = {
                'location_id': data.get('location_id'),
                'currency_id': data['currency_id'],
                'transaction_type': 'PAYMENT',
                'description': f"Versement Libre | {notes}",
            }

        pid = d.manager.client_payments.add_free_deposit(
            client_id=d.selected_customer_id,
            amount=data['amount'],
            notes=notes,
            metal_rate_at_payment=metal_rate,
            purchased_weight=purchased_weight,
            metal_purity_at_payment=metal_purity,
            cash_transaction=cash_transaction,
        )
        if not pid:
            QMessageBox.warning(d, "Erreur", "Impossible d'enregistrer le versement et son mouvement de caisse.")
            return False
        return True

    def _handle_withdrawal(self, data) -> bool:
        d = self.dlg
        if not data['selected_deposits']:
            QMessageBox.warning(d, "Erreur", "Veuillez sélectionner au moins un versement.")
            return False

        cash_transaction = None
        if data['apply_caisse']:
            cash_transaction = {
                'location_id': data.get('location_id'),
                'currency_id': data['currency_id'],
                'description': f"Restitution Versement | {data['notes']}",
            }

        pid = d.manager.client_payments.withdraw_deposits(
            client_id=d.selected_customer_id,
            selected_deposits=data['selected_deposits'],
            amount=data['amount'],
            user_id=1,
            notes=data['notes'],
            cash_transaction=cash_transaction,
        )
        if not pid:
            QMessageBox.warning(d, "Erreur", "Impossible d'enregistrer le retrait et son mouvement de caisse.")
            return False
        return True

    def _handle_foreign_transaction(self, action_type, data) -> bool:
        d = self.dlg
        cash_transaction = None
        if data['apply_caisse']:
            cash_transaction = {
                'location_id': data.get('location_id'),
                'description': f"Amanat | {data['notes']}",
            }
        success = d.manager.customers.add_amanat_transaction(
            d.selected_customer_id,
            action_type,
            data['amount'],
            data['currency_id'],
            data['notes'],
            cash_transaction=cash_transaction,
        )
        if not success:
            QMessageBox.warning(d, "Erreur", "Impossible d'enregistrer l'opération et son mouvement de caisse.")
            return False
        return True

    def _prompt_print_after_deposit(self):
        d   = self.dlg
        msg = QMessageBox(d)
        msg.setWindowTitle("Impression")
        msg.setText("Versement enregistré. Imprimer le reçu ?")
        btn_a4     = msg.addButton("📄 A4/A5",  QMessageBox.ActionRole)
        btn_ticket = msg.addButton("🧾 Ticket", QMessageBox.ActionRole)
        msg.addButton("❌ Non", QMessageBox.RejectRole)
        msg.exec()
        if msg.clickedButton() == btn_a4:
            d._print_global_versement()
        elif msg.clickedButton() == btn_ticket:
            d._print_thermal_global()

    # ──────────────────────────────────────────────
    #  Suppression
    # ──────────────────────────────────────────────
    def delete_payment(self, payment_data: dict):
        d = self.dlg
        amount = float(
            payment_data.get('amount')
            or payment_data.get('paid_amount')
            or payment_data.get('total_amount')
            or 0
        )
        payment_id = payment_data.get('id')
        is_client_versement = _is_top_level_versement(payment_data)
        
        reply = QMessageBox.question(
            d, 'Confirmation',
            f"Supprimer ce {'versement' if is_client_versement else 'paiement'} de {amount:,.2f} DA ?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if is_client_versement:
                versement_id = (
                    payment_data.get("client_versement_id")
                    or payment_data.get("source_id")
                    or payment_id
                )
                ok = d.manager.client_payments.delete_versement(versement_id)
            # Check if the ID is negative (Wallet/Amanat transaction)
            elif payment_id < 0:
                actual_id = abs(payment_id)
                # Call the correct cancellation method for free deposits
                ok = d.manager.customers.cancel_versement(actual_id)
            else:
                # It is a standard sale payment (Acompte)
                ok = d.manager.client_payments.delete_payment(payment_id)
                if (
                    not ok
                    and payment_data.get('sale_id')
                    and getattr(d, 'can_correct_sales', False)
                ):
                    ok = self._regularize_legacy_sale_payment(payment_data)

            if ok:
                QMessageBox.information(d, "Succès", "Paiement supprimé.")
                d._load_all_data()
            else:
                QMessageBox.warning(d, "Erreur", "Impossible de supprimer ce paiement.")

    def _regularize_legacy_sale_payment(self, payment_data: dict) -> bool:
        d = self.dlg
        try:
            locations = d.manager.treasury.get_all_locations(only_active=True)
        except Exception:
            locations = []
        if not locations:
            return False

        dialog = LegacyPaymentRefundDialog(payment_data, locations, d)
        if not dialog.exec():
            return False
        data = dialog.get_data()
        if not data.get('reason') or not data.get('location_id'):
            return False
        return d.manager.client_payments.delete_payment(
            payment_data['id'],
            manual_refund=data,
        )

    # ──────────────────────────────────────────────
    #  Détails Produit (Code-barres)
    # ──────────────────────────────────────────────

    def show_product_details_dialog(self, sale_id: int):
        d = self.dlg
        try:
            sd = d.manager.sales.get_sale_details(sale_id)
            if not sd:
                return QMessageBox.information(d, "Info", "Détails de la facture introuvables.")

            items = sd.get('items', [])
            if not items:
                return QMessageBox.information(d, "Info", "Aucun produit trouvé dans cette opération.")

            details_text  = f"Facture #{sale_id:05d}\n"
            details_text += "=" * 45 + "\n\n"

            for i in items:
                name    = i.get('item_name') or i.get('name') or 'Article inconnu'
                barcode = i.get('barcode', 'Non défini')
                weight  = float(i.get('sold_weight') or 0)
                price   = float(i.get('sold_price') or 0)
                note    = i.get('custom_note', '')

                details_text += f"🏷️ Produit : {name}\n"
                details_text += f"⏸️ Code-barres : {barcode}\n"
                details_text += f"⚖️ Poids : {weight:.3f} g\n"
                details_text += f"💰 Prix : {price:,.2f} DA\n"
                if note:
                    details_text += f"📝 Note : {note}\n"
                details_text += "-" * 45 + "\n"

            msg = QMessageBox(d)
            msg.setWindowTitle(f"Détails — Vente #{sale_id:05d}")
            msg.setIcon(QMessageBox.Information)
            msg.setText(
                f"<b>{len(items)} Produit(s) trouvé(s) pour cette opération :</b>\n\n"
                "Appuyez sur 'Show Details' pour voir les codes-barres."
            )
            msg.setDetailedText(details_text)
            msg.setStyleSheet("""
                QMessageBox { background-color: white; }
                QLabel { font-size:13px; color:#2c3e50; min-width:300px; }
                QTextEdit {
                    font-family: Consolas, monospace; font-size:13px;
                    min-width:400px; min-height:200px;
                }
            """)
            msg.exec()

        except Exception as e:
            QMessageBox.warning(d, "Erreur", f"Erreur lors de la récupération des détails : {e}")

    # 🟢 الدالة الجديدة الخاصة بإلغاء العربون المربوط بالمنتج
    def cancel_sale_acompte(self, sale_id: int):
        d = self.dlg
        reply = QMessageBox.question(
            d, "Annuler l'Acompte",
            f"Voulez-vous vraiment annuler la réservation #{sale_id:05d} ?\n"
            "Le produit retournera en stock et l'argent sera transféré vers les Versements Libres.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            # نستدعي دالة إلغاء البيع التي برمجناها لترد الأموال للمحفظة كـ Versement Libre
            if d.manager.sales.delete_sale(sale_id):
                QMessageBox.information(d, "Succès", "L'acompte a été annulé avec succès.")
                d._load_all_data() # تحديث الواجهة لإظهار الرصيد الحر الجديد
            else:
                QMessageBox.warning(d, "Erreur", "Impossible d'annuler cet acompte.")
