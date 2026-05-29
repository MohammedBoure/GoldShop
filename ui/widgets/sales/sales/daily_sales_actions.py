# ui/widgets/sales/daily_sales_actions.py

import os
import json
import logging
from PySide6.QtWidgets import (
    QMessageBox, QTableWidgetItem, QWidget, QHBoxLayout, QPushButton, QDialog,
    QInputDialog, QLineEdit
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFont, QColor, QDesktopServices
import qtawesome as qta

from ui.tools.invoice_generator import (
    PdfHelper,
    ReceiptGenerator,
    build_product_versement_filename,
    generate_invoice_pdf,
)
from .sale_details_dialog import SaleDetailsDialog
from .invoice_dialogs import InvoiceItemsDialog
from .payment_history_dialog import PaymentHistoryDialog


logger = logging.getLogger("JEWELLERY_SYS")


class DailySalesActions:
    """
    Mixin — مسؤول عن تحميل البيانات، الحسابات المالية، الطباعة، وحذف المبيعات.
    """
    def load_sales(self, reset=True):
        if getattr(self, "is_loading_sales", False):
            return
        if reset:
            self.current_page = 0

        self.is_loading_sales = True
        self.btn_previous_page.setEnabled(False)
        self.btn_next_page.setEnabled(False)
        self.lbl_results.setText("Chargement...")
        self.table.setUpdatesEnabled(False)

        try:
            start_datetime = self.period_start.toString("yyyy-MM-dd HH:mm:ss")
            end_datetime = self.period_end.toString("yyyy-MM-dd HH:mm:ss")
            client_filter = self.search_client.text().strip()
            page_size = int(getattr(self, "page_size", 50))
            offset = self.current_page * page_size
            sales = self._fetch_sales_activity(
                start_datetime=start_datetime,
                end_datetime=end_datetime,
                client_filter=client_filter,
                limit=page_size + 1,
                offset=offset,
            )
            page = sales[:page_size]
            self.has_next_sales_page = len(sales) > page_size
            self.table.setRowCount(len(page))

            for index, sale in enumerate(page):
                client_name = sale.get('client_name') or 'Passager'
                self.table.setRowHeight(index, 80)
                self._fill_row(index, sale, client_name)

            self.lbl_results.setText(
                f"Page {self.current_page + 1} - {len(page)} opération(s) affichée(s)"
            )
            self.table.scrollToTop()

        finally:
            self.table.setUpdatesEnabled(True)
            self.is_loading_sales = False
            self.btn_previous_page.setEnabled(self.current_page > 0)
            self.btn_next_page.setEnabled(self.has_next_sales_page)

    def load_next_sales_page(self):
        if not self.has_next_sales_page:
            return
        self.current_page += 1
        self.load_sales(reset=False)

    def load_previous_sales_page(self):
        if self.current_page <= 0:
            return
        self.current_page -= 1
        self.load_sales(reset=False)

    def _fill_row(self, row_idx: int, sale: dict, client_name: str):
        sale_id = sale['id']
        is_payment_activity = bool(sale.get('is_payment_activity'))

        id_text = f"#{sale_id:05d}\nVersement" if is_payment_activity else f"#{sale_id:05d}"
        it_id = QTableWidgetItem(id_text)
        it_id.setData(Qt.UserRole, sale_id)
        it_id.setTextAlignment(Qt.AlignCenter)
        it_id.setForeground(QColor("#d35400") if is_payment_activity else QColor("#7f8c8d"))
        it_id.setFont(QFont("", 11, QFont.Bold))

        shown_date = sale.get('display_sale_date') or sale['sale_date']
        if hasattr(shown_date, 'strftime'):
            date_str = shown_date.strftime('%Y-%m-%d')
            time_str = shown_date.strftime('%H:%M')
        else:
            parts = str(shown_date).split()
            date_str = parts[0]
            time_str = parts[1][:5] if len(parts) > 1 else ""

        it_date = QTableWidgetItem(date_str)
        it_date.setTextAlignment(Qt.AlignCenter)

        it_time = QTableWidgetItem(time_str)
        it_time.setTextAlignment(Qt.AlignCenter)
        it_time.setForeground(QColor("#95a5a6"))

        it_client = QTableWidgetItem(client_name)
        it_client.setTextAlignment(Qt.AlignCenter)
        it_client.setFont(QFont("", 11, QFont.Bold))

        total_brut = float(sale.get('total_amount') or 0)
        total_net = float(sale.get('final_amount') or 0)
        paid = float(sale.get('display_paid_amount') if sale.get('display_paid_amount') is not None else sale.get('paid_amount') or 0)
        reste_weight = float(sale.get('remaining_weight') or 0.0)

        if not is_payment_activity and reste_weight <= 0.005 and paid > 0:
            if paid < total_net - 0.05:
                total_net = paid  

        discount = max(0.0, total_brut - total_net)

        it_brut = QTableWidgetItem(f"{total_brut:,.0f} DA" if total_brut > 0 else "0 DA")
        it_brut.setTextAlignment(Qt.AlignCenter)
        it_brut.setFont(QFont("", 11))
        if discount > 0.01:
            font = QFont("", 11)
            font.setStrikeOut(True)
            it_brut.setFont(font)
            it_brut.setForeground(QColor("#95a5a6"))

        if discount > 0.01:
            it_remise = QTableWidgetItem(f"-{discount:,.0f} DA")
            it_remise.setForeground(QColor("#e74c3c"))
            it_remise.setFont(QFont("", 11, QFont.Bold))
        else:
            it_remise = QTableWidgetItem("-")
            it_remise.setForeground(QColor("#bdc3c7"))
        it_remise.setTextAlignment(Qt.AlignCenter)

        it_net = QTableWidgetItem(f"{total_net:,.2f} DA")
        it_net.setTextAlignment(Qt.AlignCenter)
        it_net.setFont(QFont("", 12, QFont.Bold))
        it_net.setForeground(QColor("#2c3e50"))

        if paid == 0:
            txt_paid, color_paid = "0.00 DA", QColor("#95a5a6")
        elif is_payment_activity:
            txt_paid = f"Versement:\n{paid:,.2f} DA"
            color_paid = QColor("#27ae60") if reste_weight <= 0.005 else QColor("#d35400")
        elif reste_weight <= 0.005:
            if paid > total_net + 0.05:
                change = paid - total_net
                txt_paid = f"Reçu: {paid:,.0f} DA\nRendu: -{change:,.0f} DA"
                color_paid = QColor("#27ae60")
            else:
                txt_paid = f"Totalité: {paid:,.2f} DA"
                color_paid = QColor("#27ae60")
        else:
            txt_paid, color_paid = f"Vers: {paid:,.2f} DA", QColor("#d35400")

        it_paid = QTableWidgetItem(txt_paid)
        it_paid.setTextAlignment(Qt.AlignCenter)
        it_paid.setForeground(color_paid)
        it_paid.setFont(QFont("", 10, QFont.Bold)) 
        
        it_reste = QTableWidgetItem(f"{reste_weight:.3f} g")
        it_reste.setTextAlignment(Qt.AlignCenter)
        it_reste.setForeground(QColor("#e74c3c") if reste_weight > 0.005 else QColor("#bdc3c7"))
        it_reste.setFont(QFont("", 12, QFont.Bold))

        columns = [it_id, it_date, it_time, it_client, it_brut, it_remise, it_net, it_paid, it_reste]
        for col, item in enumerate(columns):
            self.table.setItem(row_idx, col, item)

        self.table.setCellWidget(row_idx, 9, self._build_action_buttons(sale))

    def _fetch_sales_activity(self, start_datetime: str, end_datetime: str,
                              client_filter: str = "", limit: int = 50,
                              offset: int = 0) -> list:
        limit = max(1, min(int(limit), 501))
        offset = max(0, int(offset))
        db = getattr(getattr(self.manager, 'sales', None), 'db', None) or getattr(self.manager, 'db', None)
        if db is None:
            rows = self.manager.sales.get_all_sales(
                start_date=start_datetime[:10],
                end_date=end_datetime[:10],
            )
            rows = self._normal_sale_activity_rows(rows)
            if client_filter:
                needle = client_filter.lower()
                rows = [row for row in rows if needle in str(row.get('client_name') or 'Passager').lower()]
            return rows[offset:offset + limit]

        client_clause = ""
        client_params = ()
        if client_filter:
            client_clause = " AND COALESCE(c.name, 'Passager') LIKE %s"
            client_params = (f"%{client_filter}%",)

        query = f"""
            SELECT
                s.*,
                c.name AS client_name,
                CASE WHEN s.sale_date >= %s AND s.sale_date <= %s THEN 1 ELSE 0 END AS original_sale_in_range,
                CASE
                    WHEN s.sale_date >= %s AND s.sale_date <= %s THEN s.sale_date
                    ELSE COALESCE(cp.period_last_payment_date, mt.period_last_transaction_date, s.sale_date)
                END AS activity_date,
                COALESCE(cp.period_paid_amount, 0) AS period_paid_amount,
                COALESCE(cp.period_paid_weight, 0) AS period_paid_weight,
                COALESCE(mt.period_cash_amount, 0) AS period_cash_amount
            FROM Sales s
            LEFT JOIN Clients c ON s.client_id = c.id
            LEFT JOIN (
                SELECT
                    sale_id,
                    MAX(payment_date) AS period_last_payment_date,
                    SUM(amount) AS period_paid_amount,
                    SUM(purchased_weight) AS period_paid_weight
                FROM ClientPayments
                WHERE sale_id IS NOT NULL
                  AND payment_date >= %s AND payment_date <= %s
                GROUP BY sale_id
            ) cp ON cp.sale_id = s.id
            LEFT JOIN (
                SELECT
                    related_sale_id AS sale_id,
                    MAX(transaction_date) AS period_last_transaction_date,
                    SUM(CASE WHEN currency_id = 1 THEN amount ELSE 0 END) AS period_cash_amount
                FROM MoneyTransactions
                WHERE related_sale_id IS NOT NULL
                  AND amount > 0
                  AND transaction_type IN ('SALE', 'VERSEMENT_CLIENT')
                  AND transaction_date >= %s AND transaction_date <= %s
                GROUP BY related_sale_id
            ) mt ON mt.sale_id = s.id
            WHERE (
                (s.sale_date >= %s AND s.sale_date <= %s)
                OR cp.sale_id IS NOT NULL
                OR mt.sale_id IS NOT NULL
            )
            AND COALESCE(s.source_type, 'NORMAL') = 'NORMAL'
            {client_clause}
            ORDER BY activity_date DESC, s.id DESC
            LIMIT %s OFFSET %s
        """
        params = (
            start_datetime, end_datetime,
            start_datetime, end_datetime,
            start_datetime, end_datetime,
            start_datetime, end_datetime,
            start_datetime, end_datetime,
        ) + client_params + (limit, offset)

        try:
            with db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, params)
                sales = cursor.fetchall()
        except Exception as exc:
            logger.exception("Erreur chargement ventes/versements du jour: %s", exc)
            rows = self.manager.sales.get_all_sales(
                start_date=start_datetime[:10],
                end_date=end_datetime[:10],
            )
            rows = self._normal_sale_activity_rows(rows)
            if client_filter:
                needle = client_filter.lower()
                rows = [row for row in rows if needle in str(row.get('client_name') or 'Passager').lower()]
            return rows[offset:offset + limit]

        for sale in sales:
            original_in_range = bool(sale.get('original_sale_in_range'))
            period_paid = float(sale.get('period_paid_amount') or 0)
            period_cash = float(sale.get('period_cash_amount') or 0)
            display_amount = period_paid if period_paid > 0.001 else period_cash

            sale['is_payment_activity'] = not original_in_range and display_amount > 0.001
            sale['display_sale_date'] = sale.get('activity_date') or sale.get('sale_date')
            sale['display_paid_amount'] = display_amount if sale['is_payment_activity'] else sale.get('paid_amount')

        return sales

    @staticmethod
    def _normal_sale_activity_rows(rows):
        excluded_sources = {"LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE"}
        return [
            row for row in rows
            if str(row.get('source_type') or 'NORMAL').upper() not in excluded_sources
        ]

    def _build_action_buttons(self, sale: dict) -> QWidget:
        sale_id = sale['id']

        btn_widget = QWidget()
        bl = QHBoxLayout(btn_widget)
        bl.setContentsMargins(5, 5, 5, 5)
        bl.setSpacing(8)

        def make_btn(icon_name, color, tooltip, callback):
            btn = QPushButton()
            btn.setIcon(qta.icon(icon_name, color="white"))
            btn.setFixedSize(38, 38)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(f"background-color: {color}; border-radius: 8px;")
            btn.setToolTip(tooltip)
            btn.clicked.connect(callback)
            return btn

        bl.addWidget(make_btn("fa5s.file-pdf", "#3498db", "Imprimer Facture (A4/A5)", lambda: self.print_sale(sale_id, False)))
        bl.addWidget(make_btn("fa5s.receipt", "#2c3e50", "Imprimer Facture (Thermique)", lambda: self.print_sale(sale_id, True)))
        bl.addWidget(make_btn("fa5s.list-ul", "#f39c12", "Détails des Versements", lambda: self.show_payment_history(sale_id)))
        bl.addWidget(make_btn("fa5s.file-invoice-dollar", "#8e44ad", "Imprimer Reçu d'Acompte", lambda: self.print_versement_receipt(sale_id)))
        bl.addWidget(make_btn("fa5s.undo", "#e74c3c", "Annuler la vente", lambda: self.retour_sale(sale_id)))
        
        return btn_widget

    def _on_row_double_clicked(self, row: int, col: int):
        if col == 9: return
        item = self.table.item(row, 0)
        if item:
            sale_id = item.data(Qt.UserRole)
            if sale_id:
                self._show_sale_details(sale_id)

    def _show_sale_details(self, sale_id: int):
        details = self.manager.sales.get_sale_details(sale_id)
        if details:
            SaleDetailsDialog(self.manager, details, self).exec()

    def show_payment_history(self, sale_id: int):
        PaymentHistoryDialog(sale_id, self.manager, parent=self).exec()

    @staticmethod
    def _versement_rows_for_receipt(data: dict):
        return data.get('versements') or data.get('payments_history') or []

    @classmethod
    def _primary_versement_operation_context(cls, data: dict):
        operation_id = data.get('versement_operation_id')
        manual_number = str(data.get('manual_receipt_number') or '').strip()
        for payment in cls._versement_rows_for_receipt(data):
            if not operation_id:
                operation_id = payment.get('versement_operation_id')
            if not manual_number:
                manual_number = str(payment.get('manual_receipt_number') or '').strip()
            if operation_id and manual_number:
                break
        try:
            operation_id = int(operation_id or 0)
        except (TypeError, ValueError):
            operation_id = 0
        return operation_id, manual_number

    @classmethod
    def _apply_manual_receipt_number_to_data(cls, data: dict, operation_id: int, manual_number: str) -> None:
        data['manual_receipt_number'] = manual_number
        for payment in cls._versement_rows_for_receipt(data):
            try:
                payment_operation_id = int(payment.get('versement_operation_id') or 0)
            except (TypeError, ValueError):
                payment_operation_id = 0
            if payment_operation_id == operation_id:
                payment['manual_receipt_number'] = manual_number

    def _prompt_manual_receipt_number_for_pdf(self, data: dict) -> bool:
        operation_id, current_number = self._primary_versement_operation_context(data)
        if not operation_id:
            return True

        text, ok = QInputDialog.getText(
            self,
            "Numéro du versement",
            "Numéro à afficher à côté du VRS (facultatif).\nLaissez vide pour ne rien afficher :",
            QLineEdit.Normal,
            current_number,
        )
        if not ok:
            return False

        manual_number = str(text or "").replace("\r", " ").replace("\n", " ").strip()[:80].strip()
        client_payments = getattr(getattr(self, "manager", None), "client_payments", None)
        if not client_payments or not hasattr(client_payments, "update_versement_manual_receipt_number"):
            QMessageBox.warning(self, "Versement", "Impossible de sauvegarder le numéro du versement.")
            return False
        if not client_payments.update_versement_manual_receipt_number(operation_id, manual_number):
            QMessageBox.warning(self, "Versement", "Le numéro du versement n'a pas pu être sauvegardé.")
            return False

        self._apply_manual_receipt_number_to_data(data, operation_id, manual_number)
        return True

    def print_sale(self, sale_id: int, is_thermal: bool = False):
        details = self.manager.sales.get_sale_details(sale_id)
        if not details: return

        dialog = InvoiceItemsDialog(details, self.manager, self)
        if dialog.exec() != QDialog.Accepted: return

        modified_items = dialog.get_modified_items()
        show_history = dialog.should_show_history()

        # 🔴 التصحيح الجذري هنا: سحب البيانات والمجاميع مباشرة بدلاً من إعادة الحساب المعرض للخطأ
        global_brut = float(details.get('total_amount', details.get('total_brut', 0)))
        global_net = float(details.get('final_amount', details.get('net_to_pay', global_brut)))
        paid = float(details.get('paid_amount', details.get('paid', 0)))
        client_name = details.get('client_name') or 'Passager'
        
        items = []
        total_weight = 0.0
        total_paid_weight = 0.0

        for row in modified_items:
            # ضمان قراءة السعر والوزن مهما كانت التسمية في قاعدة البيانات
            weight = float(row.get('sold_weight') or row.get('weight') or 0)
            paid_w = float(row.get('item_paid_weight') or row.get('paid_weight') or 0)
            qty = float(row.get('sold_qty') or row.get('quantity') or 1)
            
            is_weight = (weight > 0 or row.get('item_type') == 'WEIGHT')
            line_total = float(row.get('cart_line_total') or row.get('total') or row.get('sold_price') or row.get('price') or 0)
            alloc_payment = float(row.get('allocated_payment') or line_total)

            if is_weight:
                total_weight += weight
                total_paid_weight += paid_w
            
            items.append({
                'name': row.get('item_name') or row.get('name') or 'Article',
                'barcode': row.get('barcode', ''),
                'item_type': 'WEIGHT' if is_weight else 'PIECE',
                'cart_sold_weight': weight,
                'cart_sold_qty': qty,
                'cart_line_total': line_total,
                'allocated_payment': alloc_payment,
                'item_paid_weight': paid_w,
                'custom_note': row.get('custom_note', ''),
            })

        show_disc = self.chk_show_discount.isChecked()
        remainder = max(0.0, global_net - paid)

        if not is_thermal:
            generate_invoice_pdf(
                sale_id, client_name, items,
                total_brut=global_brut, discount=global_brut - global_net, net=global_net,
                paid=paid, remainder=remainder, show_discount=show_disc and (global_brut > global_net),
                payments_history=details.get('payments_history', []) if show_history else [],
                exact_paid_weight=total_paid_weight,
            )
        else:
            from ui.tools.print_functions import print_thermal_facture
            
            amount_in_words = str(details.get('amount_in_words', ''))
            if not amount_in_words:
                amount_in_words = "..........................................................."
                
            thermal_data = {
                'sale_id': sale_id,
                'date': details.get('sale_date', ''),
                'client_name': client_name,
                'items': items,
                'total_brut': global_brut,
                'discount': max(0.0, global_brut - global_net),
                'net': global_net,
                'paid': paid,
                'remainder': remainder,
                'total_weight': total_weight,
                'paid_weight_equiv': total_paid_weight,
                'remainder_weight': max(0.0, total_weight - total_paid_weight),
                'payments_history': details.get('payments_history', []) if show_history else [],
                'show_discount': show_disc and (global_brut > global_net),
                'currency': 'DA',
                'amount_in_words': amount_in_words
            }

            try:
                print_thermal_facture(thermal_data)
            except Exception as e:
                QMessageBox.critical(self, "Erreur d'impression", str(e))

    def print_versement_receipt(self, sale_id: int):
        details = self.manager.sales.get_sale_details(sale_id)
        if not details: return

        total_paid_weight = sum(float(item.get('item_paid_weight') or 0) for item in details.get('items', []))
        real_total_weight = sum(float(item.get('sold_weight') or item.get('weight') or 0) for item in details.get('items', []))

        items_for_pdf = []
        for item in details.get('items', []):
            new_item = dict(item)
            new_item['cart_sold_weight'] = float(item.get('sold_weight') or 0)
            items_for_pdf.append(new_item)

        client_name = details.get('client_name') or 'Passager'
        data = {
            'customer_name': client_name, 'sale_id': sale_id, 'items': items_for_pdf,
            'total_price': float(details.get('final_amount') or 0), 'total_weight': real_total_weight,
            'versements': details.get('payments_history', []), 'exact_paid_weight': total_paid_weight
        }
        if not self._prompt_manual_receipt_number_for_pdf(data):
            return

        global_cfg, _ = PdfHelper.load_pdf_config()
        invoice_dir = global_cfg.get("invoice_path", "./factures")
        safe_client = client_name.replace('/', '_').replace('\\', '_')
        client_dir = os.path.join(invoice_dir, safe_client)
        os.makedirs(client_dir, exist_ok=True)
        out_path = os.path.abspath(
            os.path.join(client_dir, build_product_versement_filename(data))
        )

        try:
            pdf_path = ReceiptGenerator.generate_product_versement_receipt(data, out_path)
            if pdf_path and os.path.exists(pdf_path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la génération du reçu :\n{e}")

    def retour_sale(self, sale_id: int):
        reply = QMessageBox.question(
            self, "Annuler Vente",
            f"Voulez-vous vraiment annuler la vente #{sale_id:05d} et remettre TOUS les articles en stock ?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            if self.manager.sales.delete_sale(sale_id):
                QMessageBox.information(self, "Succès", "La vente a été annulée avec succès.")
                self.load_sales()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible d'annuler la vente.")
