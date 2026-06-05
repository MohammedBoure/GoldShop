# ui/widgets/finance/_print_handler.py
import os
import re
import json
import datetime

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from ui.tools.print_functions import print_thermal_facture, print_thermal_bon_versement
from ui.tools.invoice_generator import (
    PdfHelper,
    ReceiptGenerator,
    build_free_versement_filename,
    build_product_versement_filename,
    generate_invoice_pdf,
)
from ._data_loader import (
    _code,
    _first_row_value,
    _is_product_versement_row,
    _is_top_level_versement_row,
    _row_date_value,
    _row_document_number,
    _row_paid_weight,
    _row_payment_amount,
    _row_product_label,
    _row_source_key,
    _row_total_amount,
    _row_total_weight,
)
from .dialogs import PrintChoiceDialog, InvoiceItemsDialog


VERSEMENT_PAYMENT_REVERSAL_MARKER = "REVERSAL_OF_CVP:"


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

    @staticmethod
    def _append_unique_rows(rows, extra_rows):
        seen = {_row_source_key(row) for row in rows}
        for row in extra_rows or []:
            if not isinstance(row, dict):
                continue
            key = _row_source_key(row)
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
        return rows

    @staticmethod
    def _positive_int(value):
        try:
            number = int(value or 0)
        except (TypeError, ValueError):
            return 0
        return number if number > 0 else 0

    @staticmethod
    def _history_payment_id(value):
        try:
            return abs(int(value)) if value not in (None, "") else "N/A"
        except (TypeError, ValueError):
            return value or "N/A"

    @staticmethod
    def _payment_amount_value(payment):
        try:
            return float(_first_row_value(payment, "amount_base", "amount", "paid_amount", default=0) or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _payment_weight_value(payment):
        try:
            return float(_first_row_value(payment, "paid_weight", "purchased_weight", "weight", default=0) or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _reversed_versement_payment_ids(payments):
        reversed_ids = set()
        marker = re.compile(rf"{re.escape(VERSEMENT_PAYMENT_REVERSAL_MARKER)}\s*(\d+)")
        for payment in payments or []:
            if not isinstance(payment, dict):
                continue
            notes = str(payment.get("notes") or payment.get("note") or "")
            match = marker.search(notes)
            if match:
                reversed_ids.add(int(match.group(1)))
        return reversed_ids

    @classmethod
    def _visible_versement_payments(cls, payments):
        rows = []
        reversed_ids = cls._reversed_versement_payment_ids(payments)
        for payment in payments or []:
            if not isinstance(payment, dict):
                continue
            pay_id = cls._positive_int(payment.get("id"))
            source_type = str(payment.get("source_type") or "").upper()
            payment_method = str(payment.get("payment_method") or "").upper()
            notes = str(payment.get("notes") or payment.get("note") or "")
            amount = cls._payment_amount_value(payment)
            weight = cls._payment_weight_value(payment)
            if pay_id and pay_id in reversed_ids:
                continue
            if source_type == "CORRECTION" or payment_method == "REVERSAL":
                continue
            if VERSEMENT_PAYMENT_REVERSAL_MARKER in notes:
                continue
            if amount <= 0.001 and weight <= 0.005:
                continue
            rows.append(dict(payment))
        return rows

    @staticmethod
    def _product_label_for_versement_row(row):
        labels = []
        for item in row.get("items") or []:
            if not isinstance(item, dict):
                continue
            label = str(
                _first_row_value(
                    item,
                    "description",
                    "item_name",
                    "name",
                    "product_name",
                    default="",
                )
                or ""
            ).strip()
            if label and label not in labels:
                labels.append(label)
        if labels:
            return " / ".join(labels)
        return _row_product_label(row) or "Versement produit"

    @staticmethod
    def _copy_versement_detail_defaults(target, details):
        for key in (
            "display_number",
            "document_number",
            "versement_number",
            "opened_at",
            "total_amount",
            "paid_amount",
            "remaining_amount",
            "total_weight",
            "paid_weight",
            "remaining_weight",
            "status",
            "facture_number",
            "linked_sale_id",
            "sale_id",
        ):
            if target.get(key) in (None, "") and details.get(key) not in (None, ""):
                target[key] = details.get(key)
        if isinstance(details.get("items"), list):
            target["items"] = list(details.get("items") or [])
        if isinstance(details.get("payments_history"), list):
            target["payments_history"] = list(details.get("payments_history") or [])

    def _load_top_level_product_versements(self):
        d = self.dlg
        sales_manager = getattr(d.manager, "sales", None)
        getter = getattr(sales_manager, "get_client_versements", None)
        if not callable(getter):
            return []
        details_getter = getattr(sales_manager, "get_versement_details", None)
        rows = getter(d.selected_customer_id, versement_type="VERSEMENT_PRODUIT") or []
        if not isinstance(rows, list):
            return []
        result = []
        for row in rows:
            if not isinstance(row, dict) or not _is_product_versement_row(row):
                continue
            status = _code(_first_row_value(row, "status", "versement_status", "document_status"))
            if status in {"CANCELLED", "ABANDONED", "INVOICED"}:
                continue
            item = dict(row)
            item.setdefault("source_kind", "CLIENT_VERSEMENT")
            item.setdefault("document_type", "VERSEMENT")
            versement_id = self._positive_int(
                _first_row_value(item, "client_versement_id", "source_id", "id")
            )
            if versement_id and callable(details_getter):
                try:
                    details = details_getter(versement_id)
                except Exception:
                    details = None
                if isinstance(details, dict):
                    self._copy_versement_detail_defaults(item, details)
            result.append(item)
        return result

    def _load_ongoing_product_rows(self):
        d = self.dlg
        rows = list(d.manager.client_payments.get_ongoing_product_acomptes(d.selected_customer_id) or [])
        return self._append_unique_rows(rows, self._load_top_level_product_versements())

    @classmethod
    def _history_entries_from_versement_payments(cls, row):
        payments = cls._visible_versement_payments(row.get("payments_history") or [])
        if not payments:
            return []
        operation_number = _row_document_number(row)
        product_name = cls._product_label_for_versement_row(row)
        entries = []
        for payment in payments:
            amount = cls._payment_amount_value(payment)
            weight = cls._payment_weight_value(payment)
            if amount <= 0.001 and weight <= 0.005:
                continue
            entry = {
                'id': cls._history_payment_id(payment.get("id")),
                'operation_number': (
                    operation_number
                    or str(_first_row_value(payment, "operation_number", "receipt_number", default="") or "").strip()
                ),
                'versement_operation_id': payment.get('versement_operation_id') or row.get('versement_operation_id'),
                'payment_date': payment.get('payment_date') or _row_date_value(row) or datetime.datetime.now(),
                'amount': amount,
                'weight': weight,
                'product_name': product_name,
            }
            barcode = _first_row_value(row, "barcode", "product_barcode", "item_barcode", default="")
            if barcode:
                entry["barcode"] = barcode
            entries.append(entry)
        return entries

    @classmethod
    def _history_entry_from_product_row(cls, row):
        amount = _row_payment_amount(row)
        weight = _row_paid_weight(row)
        if amount <= 0 and weight <= 0:
            return None
        return {
            'id': cls._history_payment_id(_first_row_value(row, "id", "client_versement_id", "source_id")),
            'operation_number': _row_document_number(row),
            'versement_operation_id': row.get('versement_operation_id'),
            'payment_date': _row_date_value(row) or datetime.datetime.now(),
            'amount': amount,
            'weight': weight,
            'product_name': cls._product_label_for_versement_row(row),
        }

    @staticmethod
    def _history_sort_key(entry):
        value = entry.get('payment_date') if isinstance(entry, dict) else None
        if hasattr(value, "strftime"):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        return str(value or "")

    @classmethod
    def _merge_row_versement_history(cls, current_history, rows):
        history = list(current_history or [])
        seen = {
            (
                str(item.get('id') or ""),
                str(item.get('operation_number') or ""),
                str(item.get('payment_date') or ""),
                float(item.get('amount') or 0),
            )
            for item in history
        }
        has_backend_history = bool(history)
        for row in rows or []:
            if has_backend_history and not _is_top_level_versement_row(row):
                continue
            has_detail_history = isinstance(row.get("payments_history"), list)
            entries = cls._history_entries_from_versement_payments(row)
            if not entries and not has_detail_history:
                entry = cls._history_entry_from_product_row(row)
                entries = [entry] if entry else []
            for entry in entries:
                key = (
                    str(entry.get('id') or ""),
                    str(entry.get('operation_number') or ""),
                    str(entry.get('payment_date') or ""),
                    float(entry.get('amount') or 0),
                )
                if key in seen:
                    continue
                seen.add(key)
                history.append(entry)
        return sorted(history, key=cls._history_sort_key)

    # ──────────────────────────────────────────────
    #  Global Versement (الشريط الأخضر كاملاً)
    # ──────────────────────────────────────────────

    def _print_free_versement_pdf(self, versements):
        d = self.dlg
        rows = [row for row in (versements or []) if isinstance(row, dict)]
        if not rows:
            return QMessageBox.warning(d, "Attention", "Aucun versement actif à imprimer.")

        cfg       = self.get_config()
        cust_name = d.customer['name']
        try:
            data_pkg = {
                'customer_name': cust_name,
                'phone': d.customer.get('phone', ''),
                'versements': self._versements_with_print_weight(rows),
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

    def print_global_versement(self):
        return self._print_free_versement_pdf(self.dlg.current_available_versements)

    def print_free_versement(self, versement):
        return self._print_free_versement_pdf([versement] if isinstance(versement, dict) else [])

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
            print_thermal_bon_versement(
                {
                    'shopName': cfg.get("shop_name", "Mon Magasin"),
                    'shopAddress': cfg.get("shop_address", ""),
                    'client_name': d.customer['name'],
                    'phone': d.customer.get('phone', ''),
                    'versements': self._versements_with_print_weight(d.current_available_versements),
                    'currency': 'DA',
                },
                printer_name=printer_name,
                theme=thermal_cfg.get("print_profile", "default"),
            )
        except Exception as e:
            QMessageBox.warning(d, "Erreur", str(e))

    @staticmethod
    def _versements_with_print_weight(versements):
        rows = []
        for v in versements:
            row = dict(v)
            document_number = _row_document_number(row)
            if document_number:
                row.setdefault('operation_number', document_number)
                row.setdefault('receipt_number', document_number)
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
            rows = self._load_ongoing_product_rows()
            if not rows and is_thermal:
                return QMessageBox.warning(d, "Attention", "Aucun acompte actif à imprimer.")

            items_to_print = []
            sale_ids       = set()
            total_net = total_weight = total_paid_money = total_paid_weight = 0.0

            for r in rows:
                sid = r.get('sale_id')
                if sid:
                    sale_ids.add(sid)

                amt = _row_payment_amount(r)
                w_paid = _row_paid_weight(r)
                w_total = _row_total_weight(r)
                price_b = _row_total_amount(r)
                if not _is_top_level_versement_row(r):
                    price_b = float(r.get('sold_price') or price_b or 0)

                total_net        += price_b
                total_weight     += w_total
                total_paid_money += amt
                total_paid_weight+= w_paid

                product_label = (
                    self._product_label_for_versement_row(r)
                    if _is_top_level_versement_row(r)
                    else (_row_product_label(r) or 'Article')
                )
                items_to_print.append({
                    'name': product_label,
                    'barcode': r.get('barcode') or r.get('product_barcode') or r.get('item_barcode') or '',
                    'item_type': 'WEIGHT' if w_total > 0 else 'QTY',
                    'cart_sold_weight': w_total,
                    'cart_sold_qty': 0.0 if w_total > 0 else 1.0,
                    'cart_line_total': price_b,
                    'allocated_payment': amt,
                    'item_paid_weight': w_paid
                })

            all_history = (
                d.manager.client_payments.get_payments_by_client(d.selected_customer_id)
                if sale_ids else []
            )
            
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
            rel_versements = self._merge_row_versement_history(rel_versements, rows)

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
                'product_name': "Articles Multiples" if len(items_to_print) > 1 else (items_to_print[0]['name'] if items_to_print else "Aucun acompte actif")
            }

            if is_thermal:
                pname = self._configured_thermal_printer_name(cfg)
                if not pname:
                    return QMessageBox.warning(d, "Erreur Impression", "Aucune imprimante thermique configuree.")
                try:
                    thermal_cfg = self._thermal_config(cfg)
                    print_thermal_bon_versement(
                        data_pkg,
                        printer_name=pname,
                        theme=thermal_cfg.get("print_profile", "default"),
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
                final = ReceiptGenerator.generate_product_versement_receipt(
                    data_pkg,
                    pdf_path,
                    direct_printer_name="",
                )
                self._open_generated_pdf(final, "")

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
                print_thermal_bon_versement(
                    data_pkg,
                    printer_name=printer_name,
                    theme=th_theme,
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
                print_thermal_facture(
                    data_pkg,
                    printer_name=printer_name,
                    theme=th_theme,
                )
            except Exception as e:
                QMessageBox.warning(d, "Erreur Impression", str(e))
