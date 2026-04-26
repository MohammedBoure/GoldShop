# ui/widgets/sales/daily_sales_actions.py

import os
import json
from PySide6.QtWidgets import (
    QMessageBox, QTableWidgetItem, QWidget, QHBoxLayout, QPushButton, QDialog
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFont, QColor, QDesktopServices
import qtawesome as qta

from ui.tools.invoice_generator import generate_invoice_pdf, ReceiptGenerator
from .sale_details_dialog import SaleDetailsDialog
from .invoice_dialogs import InvoiceItemsDialog
from .payment_history_dialog import PaymentHistoryDialog


class DailySalesActions:
    """
    Mixin — مسؤول عن تحميل البيانات، الحسابات المالية، الطباعة، وحذف المبيعات.
    """
    def load_sales(self):
        # 1. إيقاف تحديث الواجهة (الرسم) مؤقتاً لتسريع إضافة البيانات ومنع التشنج
        self.table.setUpdatesEnabled(False)
        
        try:
            self.table.setRowCount(0)

            start_date = self.date_from.date().toString("yyyy-MM-dd")
            end_date = self.date_to.date().toString("yyyy-MM-dd")
            client_filter = self.search_client.text().strip().lower()

            sales = self.manager.sales.get_all_sales(start_date=start_date, end_date=end_date)

            current_row = 0 
            MAX_ROWS = 100  # حاجز الأمان: رسم 100 سطر كحد أقصى لمنع تشنج الأزرار

            for sale in sales:
                client_name = sale.get('client_name') or 'Passager'
                
                # تطبيق فلتر النص
                if client_filter and client_filter not in client_name.lower():
                    continue

                # التوقف فوراً إذا تجاوزنا حاجز الأمان
                if current_row >= MAX_ROWS:
                    break

                self.table.insertRow(current_row)
                self.table.setRowHeight(current_row, 80)
                self._fill_row(current_row, sale, client_name)
                
                current_row += 1

        finally:
            # 2. إعادة تفعيل الرسم بعد الانتهاء (في كتلة finally لضمان التشغيل حتى لو حدث خطأ)
            self.table.setUpdatesEnabled(True)

    def _fill_row(self, row_idx: int, sale: dict, client_name: str):
        sale_id = sale['id']

        it_id = QTableWidgetItem(f"#{sale_id:05d}")
        it_id.setData(Qt.UserRole, sale_id)
        it_id.setTextAlignment(Qt.AlignCenter)
        it_id.setForeground(QColor("#7f8c8d"))
        it_id.setFont(QFont("", 11, QFont.Bold))

        if hasattr(sale['sale_date'], 'strftime'):
            date_str = sale['sale_date'].strftime('%Y-%m-%d')
            time_str = sale['sale_date'].strftime('%H:%M')
        else:
            parts = str(sale['sale_date']).split()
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
        paid = float(sale.get('paid_amount') or 0)
        reste_weight = float(sale.get('remaining_weight') or 0.0)

        if reste_weight <= 0.005 and paid > 0:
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

        safe_client = client_name.replace('/', '_').replace('\\', '_')
        os.makedirs(f"./factures/{safe_client}", exist_ok=True)
        out_path = os.path.abspath(f"./factures/{safe_client}/Acompte_Produit_N{sale_id:05d}.pdf")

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