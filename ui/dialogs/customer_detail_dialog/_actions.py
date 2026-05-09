# ui/widgets/finance/_actions.py
from PySide6.QtWidgets import QMessageBox
from .dialogs import TransactionDialog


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

        pid = d.manager.client_payments.add_payment(
            client_id=d.selected_customer_id,
            amount=data['amount'],
            payment_type='VERSEMENT_LIBRE',
            notes=notes,
            metal_rate_at_payment=metal_rate,
            purchased_weight=purchased_weight,
            metal_purity_at_payment=metal_purity
        )
        if pid and data['apply_caisse'] and data['location_id']:
            try:
                d.manager.cash_box.add_transaction(
                    location_id=data['location_id'], currency_id=data['currency_id'],
                    amount=data['amount'], transaction_type='PAYMENT',
                    description=f"Versement Libre | {notes}",
                    related_payment_id=pid,
                    client_id=d.selected_customer_id
                )
            except Exception:
                pass
        return bool(pid)

    def _handle_withdrawal(self, data) -> bool:
        d = self.dlg
        if not data['selected_deposits']:
            QMessageBox.warning(d, "Erreur", "Veuillez sélectionner au moins un versement.")
            return False

        for dep in data['selected_deposits']:
            amt_to_withdraw = float(dep['remaining_amount'])

            if dep['id'] == -999999:
                # سحب من محفظة الأمانات المجمّعة
                try:
                    with d.manager.db.get_db_connection() as conn:
                        cursor = conn.cursor()
                        cursor.execute("""
                            INSERT INTO ClientWalletTransactions
                            (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                            VALUES (%s, 1, 'WITHDRAWAL', %s, %s, %s, NOW())
                        """, (d.selected_customer_id, amt_to_withdraw,
                              f"Retrait manuel: {data['notes']}", 1))
                        conn.commit()
                except Exception as e:
                    print(f"[ActionHandler] Erreur retrait wallet: {e}")
            else:
                d.manager.client_payments.consume_payment(dep['id'], amt_to_withdraw)

        pid = d.manager.client_payments.add_payment(
            client_id=d.selected_customer_id,
            amount=data['amount'],
            payment_type='WALLET_USE',
            notes=f"Restitution Dépôt: {data['notes']}"
        )
        if pid:
            d.manager.client_payments.consume_payment(pid, data['amount'])

        if data['apply_caisse'] and data['location_id']:
            try:
                d.manager.cash_box.add_transaction(
                    location_id=data['location_id'], currency_id=data['currency_id'],
                    amount=data['amount'], transaction_type='WITHDRAWAL',
                    description=f"Restitution Versement | {data['notes']}"
                )
            except Exception:
                pass
        return True

    def _handle_foreign_transaction(self, action_type, data) -> bool:
        d       = self.dlg
        success = d.manager.customers.add_transaction(
            d.selected_customer_id, action_type,
            data['amount'], data['currency_id'], data['notes']
        )
        if success and data['apply_caisse'] and data['location_id']:
            try:
                d.manager.cash_box.add_transaction(
                    location_id=data['location_id'], currency_id=data['currency_id'],
                    amount=data['amount'],
                    transaction_type='DEPOSIT' if action_type == 'DEPOSIT' else 'WITHDRAWAL',
                    description=f"Amanat | {data['notes']}"
                )
            except Exception:
                pass
        return success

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
        amount = float(payment_data.get('amount', 0))
        payment_id = payment_data.get('id')
        
        reply = QMessageBox.question(
            d, 'Confirmation',
            f"Supprimer ce paiement de {amount:,.2f} DA ?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            # Check if the ID is negative (Wallet/Amanat transaction)
            if payment_id < 0:
                actual_id = abs(payment_id)
                # Call the correct cancellation method for free deposits
                ok = d.manager.customers.cancel_versement(actual_id)
            else:
                # It is a standard sale payment (Acompte)
                ok = d.manager.client_payments.delete_payment(payment_id)
                
                # IMPORTANT FIX: You must also remove the cash from MoneyTransactions
                # If the cash box isn't updated, the system will have fake money.
                if ok:
                    try:
                        # Assuming location_id 2 (Register) and currency_id 1 (DZD) as default
                        d.manager.cash_box.add_transaction(
                            location_id=2, 
                            currency_id=1,
                            amount=-amount, 
                            transaction_type='REFUND',
                            description=f"Annulation Acompte (Paiement #{payment_id})"
                        )
                    except Exception as e:
                        print(f"Error updating cashbox after deleting payment: {e}")

            if ok:
                QMessageBox.information(d, "Succès", "Paiement supprimé.")
                d._load_all_data()
            else:
                QMessageBox.warning(d, "Erreur", "Impossible de supprimer ce paiement.")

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
