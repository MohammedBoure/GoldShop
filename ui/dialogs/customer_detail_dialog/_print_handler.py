# ui/widgets/finance/_print_handler.py
import os
import re
import json
import datetime

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from utils import calculate_and_print

from ui.tools.print_functions import print_thermal_facture, print_thermal_bon_versement
from ui.tools.invoice_generator import (
    PdfHelper,
    ReceiptGenerator,
    build_free_versement_filename,
    build_product_versement_filename,
    generate_invoice_pdf,
)
from .dialogs import PrintChoiceDialog, InvoiceItemsDialog


class PrintHandler:
    """مسؤول عن كل عمليات الطباعة (PDF + حرارية)."""

    def __init__(self, dlg):
        self.dlg = dlg

    # ──────────────────────────────────────────────
    #  Config
    # ──────────────────────────────────────────────

    def get_config(self) -> dict:
        cfg = {}
        if os.path.exists("config.json"):
            try:
                with open("config.json", 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
            except Exception:
                pass
        return cfg

    @staticmethod
    def _thermal_config(cfg):
        thermal_cfg = (cfg or {}).get("thermal_config", {})
        return thermal_cfg if isinstance(thermal_cfg, dict) else {}

    @staticmethod
    def _pdf_config(cfg):
        pdf_cfg = (cfg or {}).get("pdf_config", {})
        return PdfHelper.normalize_pdf_config(pdf_cfg if isinstance(pdf_cfg, dict) else {})

    def _configured_pdf_printer_name(self, cfg=None):
        return str(self._pdf_config(cfg or self.get_config()).get("printer_name") or "").strip()

    def _configured_thermal_printer_name(self, cfg=None):
        return str(self._thermal_config(cfg or self.get_config()).get("printer_name") or "").strip()

    @staticmethod
    def _open_generated_pdf(path, direct_printer_name=""):
        if path and not str(direct_printer_name or "").strip():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ──────────────────────────────────────────────
    #  Global Versement (الشريط الأخضر كاملاً)
    # ──────────────────────────────────────────────

    def print_global_versement(self):
        d = self.dlg
        if not d.current_available_versements:
            return QMessageBox.warning(d, "Attention", "Aucun versement actif à imprimer.")

        cfg       = self.get_config()
        cust_name = d.customer['name']
        try:
            data_pkg = {
                'customer_name': cust_name,
                'phone': d.customer.get('phone', ''),
                'versements': self._versements_with_print_weight(d.current_available_versements),
            }
            safe      = re.sub(r'[\\/*?:"<>|]', "", cust_name).strip() or "Client_Inconnu"
            client_dir = os.path.join(cfg.get("invoice_path", "./factures"), safe)
            os.makedirs(client_dir, exist_ok=True)
            pdf_path = os.path.abspath(os.path.join(
                client_dir,
                build_free_versement_filename(
                    data_pkg,
                    datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'),
                ),
            ))
            direct_printer_name = self._configured_pdf_printer_name(cfg)
            final = ReceiptGenerator.generate_global_versement_receipt(
                data_pkg,
                pdf_path,
                direct_printer_name=direct_printer_name,
            )
            self._open_generated_pdf(final, direct_printer_name)
        except Exception as e:
            QMessageBox.warning(d, "Erreur", str(e))

    def print_thermal_global(self):
        d = self.dlg
        if not d.current_available_versements:
            return QMessageBox.warning(d, "Attention", "Aucun versement actif à imprimer.")

        cfg = self.get_config()
        thermal_cfg = self._thermal_config(cfg)
        printer_name = self._configured_thermal_printer_name(cfg)
        if not printer_name:
            return QMessageBox.warning(d, "Erreur", "Aucune imprimante thermique configuree.")
        try:
            calculate_and_print(
                {'shopName': cfg.get("shop_name", "Mon Magasin"),
                 'shopAddress': cfg.get("shop_address", ""),
                 'client_name': d.customer['name'],
                 'phone': d.customer.get('phone', ''),
                 'versements': self._versements_with_print_weight(d.current_available_versements),
                 'currency': 'DA'},
                print_thermal_bon_versement,
                f"Bon_Versement_{d.customer['name']}",
                printer_name,
                theme=thermal_cfg.get("print_profile", "default")
            )
        except Exception as e:
            QMessageBox.warning(d, "Erreur", str(e))

    @staticmethod
    def _versements_with_print_weight(versements):
        rows = []
        for v in versements:
            row = dict(v)
            amount = float(row.get('amount') or row.get('total_amount') or row.get('paid_amount') or 0)
            is_top_level = (
                str(row.get('source_kind') or '').upper() == 'CLIENT_VERSEMENT'
                or str(row.get('document_type') or '').upper() == 'VERSEMENT'
            )
            if is_top_level:
                remaining = float(row.get('available_amount') or row.get('remaining_amount') or amount)
            else:
                remaining = float(row.get('remaining_amount') or row.get('available_amount') or amount)
            rate = float(row.get('metal_rate_at_payment') or 0)
            available_weight = float(row.get('available_weight') or 0)
            paid_weight = float(row.get('purchased_weight') or row.get('total_weight') or row.get('weight') or 0)
            if available_weight > 0:
                row['weight'] = available_weight
            elif rate > 0:
                row['weight'] = remaining / rate
            elif paid_weight > 0 and amount > 0:
                row['weight'] = paid_weight * (remaining / amount)
            else:
                row['weight'] = 0.0
            rows.append(row)
        return rows

    def print_all_ongoing_acomptes(self, is_thermal=False):
        d   = self.dlg
        cfg = self.get_config()

        try:
            rows = d.manager.client_payments.get_ongoing_product_acomptes(d.selected_customer_id)
            if not rows:
                return QMessageBox.warning(d, "Attention", "Aucun acompte actif à imprimer.")

            items_to_print = []
            sale_ids       = set()
            total_net = total_weight = total_paid_money = total_paid_weight = 0.0

            for r in rows:
                sid = r.get('sale_id')
                if sid:
                    sale_ids.add(sid)

                amt      = float(r.get('amount') or 0)
                w_paid   = float(r.get('purchased_weight') or 0)
                w_total  = float(r.get('sold_weight') or 0)
                price_b  = float(r.get('sold_price') or 0)

                total_net        += price_b
                total_weight     += w_total
                total_paid_money += amt
                total_paid_weight+= w_paid

                items_to_print.append({
                    'name': r.get('product_name', 'Article'),
                    'item_type': 'WEIGHT' if w_total > 0 else 'QTY',
                    'cart_sold_weight': w_total,
                    'cart_line_total': price_b,
                    'allocated_payment': amt,
                    'item_paid_weight': w_paid
                })

            all_history    = d.manager.client_payments.get_payments_by_client(d.selected_customer_id)
            
            rel_versements = sorted(
                [{'id': abs(int(p.get('id', 0))) if p.get('id') else 'N/A',
                  'operation_number': p.get('operation_number', ''),
                  'versement_operation_id': p.get('versement_operation_id'),
                  'payment_date': p['payment_date'],
                  'amount': p['amount'],
                  'weight': p.get('purchased_weight', 0)}
                 for p in all_history if p.get('sale_id') in sale_ids],
                key=lambda x: x['payment_date']
            )

            primary_sale_id = max(sale_ids) if sale_ids else 0

            data_pkg = {
                'shopName': cfg.get("shop_name", "Mon Magasin"),
                'shopAddress': cfg.get("shop_address", ""),
                'currency': cfg.get("currency", "DA"),
                'client_name': d.customer['name'],
                'customer_name': d.customer['name'],
                'sale_id': primary_sale_id,
                'total_price': total_net,
                'total_weight': total_weight,
                'total_quantity': 0.0,
                'versements': rel_versements,
                'items': items_to_print,
                'exact_paid_weight': total_paid_weight,
                'total_paid': total_paid_money,
                'remaining_amount': max(0.0, total_net - total_paid_money),
                'remaining_weight': max(0.0, total_weight - total_paid_weight),
                'remaining_quantity': 0.0,
                'product_name': "Articles Multiples" if len(items_to_print) > 1 else (items_to_print[0]['name'] if items_to_print else "")
            }

            if is_thermal:
                pname = self._configured_thermal_printer_name(cfg)
                if not pname:
                    return QMessageBox.warning(d, "Erreur Impression", "Aucune imprimante thermique configuree.")
                try:
                    thermal_cfg = self._thermal_config(cfg)
                    calculate_and_print(
                        data_pkg, print_thermal_bon_versement,
                        "Global_Acomptes", pname,
                        theme=thermal_cfg.get("print_profile", "default")
                    )
                except Exception as e:
                    QMessageBox.warning(d, "Erreur Impression", str(e))
            else:
                invoice_dir = cfg.get("invoice_path", "./factures")
                safe        = re.sub(r'[\\/*?:"<>|]', "", d.customer['name']).strip() or "Client"
                client_dir  = os.path.join(invoice_dir, safe)
                os.makedirs(client_dir, exist_ok=True)
                pdf_path = os.path.abspath(os.path.join(
                    client_dir,
                    build_product_versement_filename(
                        data_pkg,
                        datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'),
                    ),
                ))
                direct_printer_name = self._configured_pdf_printer_name(cfg)
                final = ReceiptGenerator.generate_product_versement_receipt(
                    data_pkg,
                    pdf_path,
                    direct_printer_name=direct_printer_name,
                )
                self._open_generated_pdf(final, direct_printer_name)

        except Exception as e:
            print(f"[PrintHandler] print_all_ongoing_acomptes error: {e}")

    # ──────────────────────────────────────────────
    #  Single Sale Print
    # ──────────────────────────────────────────────

    def print_single(self, payment_data, is_thermal=False):
        d       = self.dlg
        sale_id = payment_data.get('sale_id')
        target_product_name = payment_data.get('product_name')
        target_inventory_id = payment_data.get('inventory_id')

        if not sale_id:
            return QMessageBox.information(d, "Info", "Opération non liée à une facture.")

        cust_name = d.customer['name']
        all_p     = d.manager.client_payments.get_payments_by_client(d.selected_customer_id)
        related   = self._get_related_payments(all_p, sale_id, target_product_name, target_inventory_id)
        total_paid = sum(float(p['amount']) for p in related)

        (items, total_brut, net, avg_ppg,
         total_weight, exact_paid_weight, is_fully_paid) = self._fetch_sale_items(
            sale_id, target_product_name, target_inventory_id, net_fallback=total_paid
        )

        history_for_pdf = self._build_payment_history(related, avg_ppg)
        remainder       = 0.0 if is_fully_paid else max(0.0, net - total_paid)
        if is_fully_paid:
            total_paid      = net
            exact_paid_weight = total_weight

        dlg_choice = PrintChoiceDialog(is_fully_paid, d)
        if not dlg_choice.exec():
            return

        is_acompte    = dlg_choice.is_acompte
        show_hist     = dlg_choice.show_history
        user_discount = dlg_choice.show_discount
        final_history = history_for_pdf if show_hist else []

        if not items:
            items = [{'name': target_product_name or f"Produit #{sale_id}",
                      'item_type': 'QTY', 'cart_sold_qty': 1,
                      'cart_line_total': total_paid, 'allocated_payment': total_paid,
                      'custom_note': ''}]

        dlg_items = InvoiceItemsDialog({'id': sale_id, 'items': items}, d.manager, d)
        if dlg_items.exec():
            for i, mi in enumerate(dlg_items.get_modified_items()):
                items[i]['custom_note'] = mi.get('custom_note', '')
        else:
            return

        cfg        = self.get_config()
        shop_name  = cfg.get("shop_name",  "Mon Magasin")
        shop_phone = cfg.get("shop_phone", "")
        th_theme   = cfg.get("thermal_config", {}).get("print_profile", "default")

        try:
            if is_thermal:
                self._print_single_thermal(
                    sale_id, cust_name, is_acompte, is_fully_paid,
                    net, total_weight, exact_paid_weight, total_paid,
                    total_brut, remainder, final_history, items,
                    user_discount, shop_name, shop_phone, th_theme
                )
            else:
                self._print_single_pdf(
                    sale_id, cust_name, is_acompte, net, total_weight,
                    exact_paid_weight, total_paid, total_brut, remainder,
                    final_history, items, user_discount, cfg
                )
        except Exception as e:
            QMessageBox.warning(d, "Erreur", f"Erreur d'impression : {e}")

    # ── helpers ──

    @staticmethod
    def _get_related_payments(all_p, sale_id, target_product_name, target_inventory_id=None):
        if target_inventory_id:
            rel = [p for p in all_p 
                   if p.get('sale_id') == sale_id 
                   and p.get('inventory_id') == target_inventory_id]
        elif target_product_name and target_product_name != f"Facture #{sale_id}":
            rel = [p for p in all_p 
                   if p.get('sale_id') == sale_id 
                   and p.get('product_name') == target_product_name]
        else:
            rel = [p for p in all_p if p.get('sale_id') == sale_id]
        return sorted(rel, key=lambda x: x['payment_date'])

    def _fetch_sale_items(self, sale_id, target_product_name=None, target_inventory_id=None, net_fallback=0.0):
        d = self.dlg
        items = []
        total_brut = net = avg_ppg = total_weight = exact_paid_weight = 0.0
        is_fully_paid = False

        try:
            sd = d.manager.sales.get_sale_details(sale_id)
            if not sd:
                return items, total_brut, net_fallback, 0.0, 0.0, 0.0, False

            ob = float(sd.get('total_amount', 0))
            on = float(sd.get('final_amount', ob))
            raw_items = sd.get('items', [])

            if target_inventory_id:
                target_items = [i for i in raw_items if i.get('inventory_id') == target_inventory_id]
            elif target_product_name and target_product_name != f"Facture #{sale_id}":
                target_items = [
                    i for i in raw_items
                    if (i.get('item_name') or i.get('name') or 'Article') == target_product_name
                ]
            else:
                target_items = raw_items

            if not target_items:
                target_items = raw_items

            is_fully_paid = all(bool(i.get('is_delivered')) for i in target_items)

            for i in target_items:
                w = float(i.get('sold_weight') or 0)
                op = float(i.get('sold_price') or 0)
                total_weight += w
                exact_paid_weight += float(i.get('item_paid_weight') or 0)
                
                ratio = (op / ob) if ob > 0 else 1.0
                item_net = on * ratio
                net += item_net
                total_brut += op

                items.append({
                    'name': i.get('item_name') or i.get('name') or 'Article',
                    'category_invoice_name': i.get('category_invoice_name') or i.get('invoice_display_name') or '',
                    'metal_invoice_name': i.get('metal_invoice_name') or '',
                    'item_type': 'WEIGHT' if w > 0 else 'QTY',
                    'cart_sold_weight': w, 
                    'cart_sold_qty': 1,
                    'cart_line_total': item_net,
                    'allocated_payment': (
                        float(i.get('item_paid_weight', 0)) * (item_net / w)
                        if w > 0 else item_net
                    ),
                    'custom_note': i.get('custom_note', ''),
                    'barcode': i.get('barcode', '')
                })

            if total_weight > 0 and net > 0:
                avg_ppg = net / total_weight

        except Exception as e:
            print(f"[PrintHandler] _fetch_sale_items error: {e}")

        return items, total_brut, net, avg_ppg, total_weight, exact_paid_weight, is_fully_paid

    @staticmethod
    def _build_payment_history(related, avg_ppg):
        gh = []
        for p in related:
            amt = float(p['amount'])
            pg  = float(p.get('purchased_weight') or 0) or (amt / avg_ppg if avg_ppg > 0 else 0)
            
            raw_id = p.get('id')
            pay_id = abs(int(raw_id)) if raw_id else 'N/A'
            
            gh.append({
                'id': pay_id,
                'operation_number': p.get('operation_number', ''),
                'versement_operation_id': p.get('versement_operation_id'),
                'payment_date': p['payment_date'],
                'amount': amt,
                'weight': pg
            })
        return gh

    def _print_single_pdf(self, sale_id, cust_name, is_acompte, net, total_weight,
                          exact_paid_weight, total_paid, total_brut, remainder,
                          final_history, items, user_discount, cfg):
        d = self.dlg
        direct_printer_name = self._configured_pdf_printer_name(cfg)
        if is_acompte:
            data_pkg = {
                'customer_name': cust_name,
                'sale_id': sale_id,
                'total_price': net or 0.0,
                'total_weight': total_weight,
                'total_quantity': sum(float(item.get('cart_sold_qty') or 0) for item in items if item.get('item_type') != 'WEIGHT'),
                'versements': final_history,
                'items': items,
                'total_paid': total_paid,
                'remaining_amount': remainder,
                'remaining_weight': max(0.0, total_weight - exact_paid_weight),
                'remaining_quantity': 0.0,
                'exact_paid_weight': exact_paid_weight,
            }
            invoice_dir = cfg.get("invoice_path", "./factures")
            safe        = re.sub(r'[\\/*?:"<>|]', "", cust_name).strip() or "Client_Inconnu"
            client_dir  = os.path.join(invoice_dir, safe)
            os.makedirs(client_dir, exist_ok=True)
            ds       = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
            pdf_path = os.path.abspath(
                os.path.join(
                    client_dir,
                    build_product_versement_filename(
                        data_pkg,
                        ds,
                    ),
                )
            )
            final = ReceiptGenerator.generate_product_versement_receipt(
                data_pkg,
                pdf_path,
                direct_printer_name=direct_printer_name,
            )
            self._open_generated_pdf(final, direct_printer_name)
        else:
            generate_invoice_pdf(
                sale_id=sale_id, client_name=cust_name, items=items,
                total_brut=total_brut or total_paid,
                discount=total_brut - net if total_brut > net else 0.0,
                net=net or total_paid, paid=total_paid, remainder=remainder,
                show_discount=user_discount and (total_brut > net),
                payments_history=final_history,
                exact_paid_weight=exact_paid_weight,
                printed_at=datetime.datetime.now(),
                direct_printer_name=direct_printer_name,
                open_pdf=not bool(direct_printer_name),
            )

    def _print_single_thermal(self, sale_id, cust_name, is_acompte, is_fully_paid,
                              net, total_weight, exact_paid_weight, total_paid,
                              total_brut, remainder, final_history, items,
                              user_discount, shop_name, shop_phone, th_theme):
        d = self.dlg
        cfg = self.get_config()
        printer_name = self._configured_thermal_printer_name(cfg)
        if not printer_name:
            return QMessageBox.warning(d, "Erreur Impression", "Aucune imprimante thermique configuree.")

        # حزمة البيانات الأساسية المشتركة بين الفاتورة والـ Versement
        data_pkg = {
            'sale_id': sale_id,
            'client_name': cust_name,
            'shopName': shop_name,
            'shopAddress': cfg.get("shop_address", ""),
            'phone': shop_phone,
            'currency': cfg.get("currency", "DA"),
            'date': datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        }

        if is_acompte:
            # تجهيز بيانات العربون (Bon de Versement) لتتوافق مع print_functions.py
            product_name = items[0]['name'] if items else f"Produit #{sale_id}"
            
            data_pkg.update({
                'versements': final_history,
                'product_name': product_name,
                'total_paid': total_paid,
                'total_weight': total_weight
            })
            
            try:
                calculate_and_print(
                    data_pkg, print_thermal_bon_versement,
                    f"Versement_N{sale_id}", printer_name,
                    theme=th_theme
                )
            except Exception as e:
                QMessageBox.warning(d, "Erreur Impression", str(e))
                
        else:
            # تجهيز بيانات الفاتورة الكاملة (Facture) لتتوافق مع print_functions.py
            data_pkg.update({
                'items': items,
                'total_brut': total_brut,
                'discount': total_brut - net if user_discount and total_brut > net else 0.0,
                'net': net,
                'total_weight': total_weight,
                'paid_weight_equiv': exact_paid_weight,
                'remainder_weight': remainder, # الباقي المالي أو الوزني
                'payments_history': final_history
            })
            
            try:
                calculate_and_print(
                    data_pkg, print_thermal_facture,
                    f"Facture_N{sale_id}", printer_name,
                    theme=th_theme
                )
            except Exception as e:
                QMessageBox.warning(d, "Erreur Impression", str(e))
