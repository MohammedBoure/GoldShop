# ui/widgets/finance/_data_loader.py
import datetime

from PySide6.QtWidgets import (
    QTableWidgetItem, QTreeWidgetItem, QWidget,
    QHBoxLayout, QPushButton, QSizePolicy
)
from PySide6.QtGui import QFont, QColor
from PySide6.QtCore import Qt, QSize


def _code(value):
    return str(value or "").strip().upper()


def _first_row_value(row, *keys, default=None):
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return default


def _row_float(row, *keys, default=0.0):
    value = _first_row_value(row, *keys)
    if value is None:
        return default
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return default


def _row_available_amount(row):
    value = _first_row_value(row, "remaining_amount", "available_amount")
    if value is not None:
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0
    return max(0.0, _row_float(row, "amount", "total_amount") - _row_float(row, "used_amount"))


def _row_date_value(row):
    return _first_row_value(
        row,
        "payment_date",
        "opened_at",
        "created_at",
        "activity_date",
        "date",
    )


def _is_credit_client_row(row):
    return (
        _code(row.get("document_type")) == "CREDIT_CLIENT"
        or _code(row.get("payment_type")) in {"CREDIT_CLIENT", "LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE"}
    )


def _is_free_versement_row(row):
    if _is_credit_client_row(row):
        return False
    document_type = _code(row.get("document_type"))
    payment_type = _code(row.get("payment_type"))
    if document_type in {"VERSEMENT_LIBRE", "WALLET_USE"} or payment_type in {"VERSEMENT_LIBRE", "WALLET_USE"}:
        return True
    return not row.get("sale_id") and not document_type and not payment_type


def _is_product_versement_row(row):
    if _is_credit_client_row(row):
        return False
    document_type = _code(row.get("document_type"))
    payment_type = _code(row.get("payment_type"))
    return bool(row.get("sale_id")) or document_type == "VERSEMENT_PRODUIT" or payment_type in {
        "ACOMPTE_PRODUIT",
        "PAIEMENT_FACTURE",
    }


class DataLoader:
    """مسؤول عن كل عمليات قراءة البيانات وملء الجداول."""

    def __init__(self, dlg):
        self.dlg = dlg

    # ──────────────────────────────────────────────
    #  نقطة الدخول
    # ──────────────────────────────────────────────

    def load_all(self):
        self.load_active_versements()
        self.load_ongoing_acomptes()
        self.load_history()

    # ──────────────────────────────────────────────
    #  Versements Libres
    # ──────────────────────────────────────────────

    def load_active_versements(self):
        d = self.dlg
        d.tbl_active.setRowCount(0)
        total_available = 0.0
        total_available_weight = 0.0

        try:
            d.current_available_versements = (
                d.manager.client_payments.get_available_deposits(d.selected_customer_id)
            )
            for idx, v in enumerate(d.current_available_versements):
                d.tbl_active.insertRow(idx)

                date_val = _row_date_value(v)
                date_str = (
                    date_val.strftime("%Y-%m-%d %H:%M")
                    if isinstance(date_val, datetime.datetime)
                    else str(date_val or f"Versement #{v.get('id') or '-'}")
                )
                p_name = v.get('product_name')
                if p_name:
                    date_str += f"\n({p_name})"
                operation_number = str(
                    _first_row_value(v, "operation_number", "display_number", "document_number", default="")
                    or ""
                ).strip()
                if operation_number:
                    date_str = f"{operation_number}\n{date_str}"

                amt  = _row_float(v, "amount", "total_amount")
                used = _row_float(v, "used_amount")
                rem  = _row_available_amount(v)
                rate = float(v.get('metal_rate_at_payment') or 0)
                total_weight = _row_float(v, "purchased_weight", "total_weight", "weight")
                rem_weight = 0.0
                if rate > 0:
                    rem_weight = rem / rate
                elif total_weight > 0 and amt > 0:
                    rem_weight = total_weight * (rem / amt)
                total_available += rem
                total_available_weight += rem_weight

                d.tbl_active.setItem(idx, 0, QTableWidgetItem(date_str))

                i_amt = QTableWidgetItem(f"{amt:,.2f} DA")
                i_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                d.tbl_active.setItem(idx, 1, i_amt)

                i_used = QTableWidgetItem(f"{used:,.2f} DA")
                i_used.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                i_used.setForeground(QColor("#e74c3c") if used > 0 else QColor("#bdc3c7"))
                d.tbl_active.setItem(idx, 2, i_used)

                i_rem = QTableWidgetItem(f"{rem:,.2f} DA")
                i_rem.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                i_rem.setFont(QFont("", -1, QFont.Bold))
                i_rem.setForeground(QColor("#27ae60"))
                d.tbl_active.setItem(idx, 3, i_rem)

                i_weight = QTableWidgetItem(f"{rem_weight:.3f} g" if rem_weight > 0 else "-")
                i_weight.setTextAlignment(Qt.AlignCenter)
                if rem_weight > 0:
                    i_weight.setFont(QFont("", -1, QFont.Bold))
                    i_weight.setForeground(QColor("#2980b9"))
                else:
                    i_weight.setForeground(QColor("#bdc3c7"))
                d.tbl_active.setItem(idx, 4, i_weight)

                # 🟢 إضافة زر الحذف للرصيد الحر
                action_widget = QWidget()
                action_layout = QHBoxLayout(action_widget)
                action_layout.setContentsMargins(3, 3, 3, 3)
                action_layout.setAlignment(Qt.AlignCenter)
                
                # لا نظهر زر الحذف للرصيد التراكمي الخاص بمحفظة (Amanat)
                if v.get('id') and v.get('id') != -999999:
                    btn_del = QPushButton("🗑️")
                    btn_del.setStyleSheet("background-color:#e74c3c;color:white;border-radius:5px;font-weight:bold;padding:4px 8px;font-size:12px;")
                    btn_del.setCursor(Qt.PointingHandCursor)
                    btn_del.clicked.connect(lambda _, p=v: d._delete_payment(p))
                    action_layout.addWidget(btn_del)
                
                d.tbl_active.setCellWidget(idx, 5, action_widget)

        except Exception as e:
            print(f"[DataLoader] Error active versements: {e}")

        # تحديث شارة الرصيد في الـ header
        if total_available > 0:
            weight_html = (
                f"<br><span style='color:#2980b9;font-size:13px;font-weight:700;'>"
                f"{total_available_weight:.3f} g disponibles</span>"
                if total_available_weight > 0.0005 else ""
            )
            d.lbl_balance.setText(
                f"<div style='text-align:right;'>"
                f"<span style='font-size:11px;color:#7f8c8d;'>💰 SOLDE LIBRE DISPONIBLE</span><br>"
                f"<span style='color:#27ae60;font-size:21px;font-weight:900;'>"
                f"{total_available:,.2f} DA</span>{weight_html}</div>"
            )
            d.btn_print_a4.setEnabled(True)
            d.btn_print_ticket.setEnabled(True)
        else:
            d.lbl_balance.setText(
                "<div style='text-align:right;font-size:13px;color:#bdc3c7;'>"
                "<i>Aucun solde disponible</i></div>"
            )
            d.btn_print_a4.setEnabled(False)
            d.btn_print_ticket.setEnabled(False)

    def load_ongoing_acomptes(self):
        d = self.dlg
        d.tbl_ongoing.setRowCount(0)

        try:
            rows = d.manager.client_payments.get_ongoing_product_acomptes(d.selected_customer_id)
            for idx, v in enumerate(rows):
                d.tbl_ongoing.insertRow(idx)

                sale_id      = v.get('sale_id') or 0
                product_name = v.get('product_name') or "Article inconnu"
                inv_id       = v.get('inventory_id')
                barcode      = v.get('barcode')

                display_name = f"{product_name} (Code: {barcode})" if barcode else product_name

                date_val = v['payment_date']
                date_str = (
                    date_val.strftime("%Y-%m-%d")
                    if hasattr(date_val, 'strftime')
                    else str(date_val).split()[0]
                )

                item_date = QTableWidgetItem(date_str)
                item_date.setData(Qt.UserRole, sale_id)
                d.tbl_ongoing.setItem(idx, 0, item_date)
                
                d.tbl_ongoing.setItem(idx, 1, QTableWidgetItem(display_name))

                op_number = str(v.get('operation_number') or '').strip()
                facture_text = f"#{sale_id:05d}"
                if op_number:
                    facture_text += f"\n{op_number}"
                it_fac = QTableWidgetItem(facture_text)
                it_fac.setTextAlignment(Qt.AlignCenter)
                it_fac.setForeground(QColor("#7f8c8d"))
                d.tbl_ongoing.setItem(idx, 2, it_fac)

                amt  = float(v.get('amount') or 0)
                it_a = QTableWidgetItem(f"{amt:,.2f} DA")
                it_a.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it_a.setFont(QFont("", -1, QFont.Bold))
                it_a.setForeground(QColor("#d35400"))
                d.tbl_ongoing.setItem(idx, 3, it_a)

                w    = float(v.get('purchased_weight') or 0)
                it_w = QTableWidgetItem(f"{w:.3f} g" if w > 0 else "—")
                it_w.setTextAlignment(Qt.AlignCenter)
                it_w.setFont(QFont("", -1, QFont.Bold))
                d.tbl_ongoing.setItem(idx, 4, it_w)

                # 🟢 إعداد الحاوية لزر الحذف فقط (بدون أزرار الطباعة)
                action_widget = QWidget()
                action_layout = QHBoxLayout(action_widget)
                action_layout.setContentsMargins(3, 3, 3, 3)
                action_layout.setSpacing(5)
                action_layout.setAlignment(Qt.AlignCenter)

                # إضافة زر الحذف لإلغاء العربون (المنتج المحجوز)
                btn_del = QPushButton("🗑️")
                btn_del.setStyleSheet("background-color:#e74c3c;color:white;border-radius:5px;font-weight:bold;padding:4px 8px;font-size:12px;")
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.clicked.connect(lambda _, s=sale_id: d._actions.cancel_sale_acompte(s))
                
                action_layout.addWidget(btn_del)
                d.tbl_ongoing.setCellWidget(idx, 5, action_widget)

        except Exception as e:
            print(f"[DataLoader] Error ongoing acomptes: {e}")

    # ──────────────────────────────────────────────
    #  History Tree
    # ──────────────────────────────────────────────

    def load_history(self):
        d = self.dlg
        d.tree_history.clear()

        try:
            payments_history = d.manager.client_payments.get_payments_by_client(
                d.selected_customer_id
            )
            current_filter = self._refresh_filter_combo(payments_history)
            filtered        = self._filter_payments(payments_history, current_filter)
            grouped, free, credit = self._group_payments(filtered)

            font_bold = QFont("", -1, QFont.Bold)
            self._populate_groups(grouped, font_bold)
            self._populate_free_payments(free, font_bold)
            self._populate_credit_payments(credit, font_bold)

        except Exception as e:
            print(f"[DataLoader] Error loading history: {e}")

    def _refresh_filter_combo(self, payments_history):
        d = self.dlg
        current_filter = d.combo_filter_history.currentData()
        d.combo_filter_history.blockSignals(True)
        d.combo_filter_history.clear()
        d.combo_filter_history.addItem("🔍  Toutes les opérations", "ALL")
        d.combo_filter_history.addItem("📦  Versements sur produit", "PRODUCT")
        d.combo_filter_history.addItem("🟢  Versements libres", "FREE")
        d.combo_filter_history.addItem("🟣  Crédit client", "CREDIT_CLIENT")

        seen = {}
        for t in payments_history:
            if _is_credit_client_row(t) or _is_free_versement_row(t):
                continue
            s_id    = t.get('sale_id')
            p_name  = t.get('product_name')
            inv_id  = t.get('inventory_id')
            barcode = t.get('barcode')

            if s_id:
                key = f"{s_id}_{inv_id}" if inv_id else (f"{s_id}_{p_name}" if p_name else str(s_id))
                display_name = f"{p_name} (Code: {barcode})" if barcode else (p_name or 'Articles Multiples')
                label = f"Vente #{s_id:05d} — {display_name}"
                
                if key not in seen:
                    seen[key] = label
                    
        for key, label in seen.items():
            d.combo_filter_history.addItem(label, key)

        idx = d.combo_filter_history.findData(current_filter)
        d.combo_filter_history.setCurrentIndex(idx if idx >= 0 else 0)
        if idx < 0:
            current_filter = "ALL"
        d.combo_filter_history.blockSignals(False)
        return current_filter

    @staticmethod
    def _filter_payments(payments, current_filter):
        if current_filter == "ALL":
            return payments
        if current_filter == "PRODUCT":
            return [t for t in payments if _is_product_versement_row(t)]
        if current_filter == "FREE":
            return [t for t in payments if _is_free_versement_row(t)]
        if current_filter == "CREDIT_CLIENT":
            return [t for t in payments if _is_credit_client_row(t)]
        filtered = []
        for t in payments:
            if _is_credit_client_row(t) or _is_free_versement_row(t):
                continue
            s_id   = t.get('sale_id')
            p_name = t.get('product_name')
            inv_id = t.get('inventory_id')
            
            if s_id:
                key = f"{s_id}_{inv_id}" if inv_id else (f"{s_id}_{p_name}" if p_name else str(s_id))
                if key != current_filter:
                    continue
                filtered.append(t)
        return filtered

    @staticmethod
    def _group_payments(filtered):
        grouped    = {}
        free_payments = []
        credit_payments = []
        for t in filtered:
            if _is_credit_client_row(t):
                credit_payments.append(t)
                continue
            if _is_free_versement_row(t):
                free_payments.append(t)
                continue
            sale_id = t.get('sale_id')
            if sale_id:
                p_name  = t.get('product_name')
                inv_id  = t.get('inventory_id')
                barcode = t.get('barcode')
                
                gk = f"{sale_id}_{inv_id}" if inv_id else (f"{sale_id}_{p_name}" if p_name else str(sale_id))
                
                if gk not in grouped:
                    display_name = f"{p_name} ({barcode})" if barcode else (p_name or f"Facture #{sale_id}")
                    grouped[gk] = {
                        'sale_id': sale_id,
                        'inventory_id': inv_id,
                        'product_name': display_name,
                        'raw_product_name': p_name,
                        'total_amount': 0.0,
                        'payments': []
                    }
                grouped[gk]['payments'].append(t)
                grouped[gk]['total_amount'] += float(t['amount'])
        return grouped, free_payments, credit_payments

    def _populate_groups(self, grouped, font_bold):
        d = self.dlg
        for grp in grouped.values():
            sale_id = grp['sale_id']
            inv_id  = grp.get('inventory_id')
            raw_name = grp.get('raw_product_name')

            parent  = QTreeWidgetItem(d.tree_history)
            parent.setData(0, Qt.UserRole, sale_id)
            parent.setSizeHint(0, QSize(0, 46))
            op_numbers = sorted({
                str(p.get('operation_number') or '').strip()
                for p in grp['payments']
                if str(p.get('operation_number') or '').strip()
            })
            op_suffix = f" | VP {op_numbers[0]}" if op_numbers else ""
            parent.setText(0, f"📁  Vente #{sale_id:05d}{op_suffix} — {grp['product_name']}")
            parent.setFont(0, font_bold)
            parent.setForeground(0, QColor("#2c3e50"))
            for col in range(5):
                parent.setBackground(col, QColor("#eef2f7"))

            parent.setText(1, "Versements produit")
            parent.setForeground(1, QColor("#95a5a6"))
            parent.setText(2, f"{grp['total_amount']:,.2f} DA")
            parent.setFont(2, font_bold)
            parent.setForeground(2, QColor("#2c3e50"))
            parent.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            parent.setText(3, f"{len(grp['payments'])} opération(s)")
            parent.setForeground(3, QColor("#95a5a6"))

            btn_pdf = QPushButton("📄 A4/A5")
            btn_pdf.setStyleSheet(
                "background-color:#3498db;color:white;border-radius:5px;"
                "font-weight:bold;padding:4px 10px;font-size:12px;"
            )
            btn_pdf.setCursor(Qt.PointingHandCursor)
            btn_pdf.clicked.connect(
                lambda _, s=sale_id, n=raw_name, i=inv_id:
                    d._print_single({'sale_id': s, 'product_name': n, 'inventory_id': i}, is_thermal=False)
            )

            btn_th = QPushButton("🧾 Ticket")
            btn_th.setStyleSheet(
                "background-color:#2c3e50;color:white;border-radius:5px;"
                "font-weight:bold;padding:4px 10px;font-size:12px;"
            )
            btn_th.setCursor(Qt.PointingHandCursor)
            btn_th.clicked.connect(
                lambda _, s=sale_id, n=raw_name, i=inv_id:
                    d._print_single({'sale_id': s, 'product_name': n, 'inventory_id': i}, is_thermal=True)
            )

            aw = QWidget()
            al = QHBoxLayout(aw)
            al.setContentsMargins(3, 3, 3, 3)
            al.setSpacing(5)
            al.setAlignment(Qt.AlignCenter)
            al.addWidget(btn_pdf)
            al.addWidget(btn_th)
            d.tree_history.setItemWidget(parent, 4, aw)

            for t in grp['payments']:
                self._add_payment_child(parent, t, sale_id, font_bold)

    def _add_payment_child(self, parent, t, sale_id, font_bold):
        d = self.dlg
        child = QTreeWidgetItem(parent)
        child.setData(0, Qt.UserRole, sale_id)
        child.setSizeHint(0, QSize(0, 40))

        date_val = t['payment_date']
        ds = (
            date_val.strftime("%Y-%m-%d  %H:%M")
            if isinstance(date_val, datetime.datetime)
            else str(date_val)
        )
        op_number = str(t.get('operation_number') or '').strip()
        op_prefix = f"{op_number} | " if op_number else ""
        child.setText(0, f"       ↳  {op_prefix}{ds}")
        child.setForeground(0, QColor("#555"))

        ptype = _code(t.get('payment_type'))
        document_type = _code(t.get('document_type'))
        if document_type == 'VERSEMENT_PRODUIT' or ptype in {'ACOMPTE_PRODUIT', 'PAIEMENT_FACTURE'}:
            ty, clr = "Versement sur produit", "#d35400"
            try:
                source_payment_id = int(float(t.get('source_payment_id') or 0))
            except (TypeError, ValueError):
                source_payment_id = 0
            if source_payment_id > 0:
                ty += "\nSolde libre consommé"
        elif ptype == 'WALLET_USE':
            ty, clr = "Solde libre utilisé", "#8e44ad"
        elif ptype == 'LEGACY_OPENING_BALANCE':
            ty, clr = "Balance initiale", "#b9770e"
        elif ptype == 'LEGACY_CLIENT_CREDIT':
            ty, clr = "Crédit client", "#8e44ad"
        else:
            ty, clr = "Paiement", "#2980b9"

        child.setText(1, ty)
        child.setForeground(1, QColor(clr))
        if ptype == 'WALLET_USE':
            child.setFont(1, font_bold)

        child.setText(2, f"{float(t['amount']):,.2f} DA")
        child.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
        child.setForeground(2, QColor("#2c3e50"))
        child.setText(3, t.get('notes', ''))
        child.setForeground(3, QColor("#7f8c8d"))

        dw = QWidget()
        dl = QHBoxLayout(dw)
        dl.setContentsMargins(3, 3, 3, 3)
        dl.setAlignment(Qt.AlignCenter)
        if ptype not in {'LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE'}:
            btn_del = QPushButton("🗑️")
            btn_del.setToolTip("Supprimer ce paiement")
            btn_del.setStyleSheet(
                "background-color:#e74c3c;color:white;border-radius:5px;"
                "font-weight:bold;padding:3px 8px;font-size:12px;"
            )
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.clicked.connect(lambda _, p=t: d._delete_payment(p))
            dl.addWidget(btn_del)
        d.tree_history.setItemWidget(child, 4, dw)

    def _populate_free_payments(self, free_payments, font_bold):
        d = self.dlg
        for t in free_payments:
            item = QTreeWidgetItem(d.tree_history)
            item.setSizeHint(0, QSize(0, 40))

            date_val = t['payment_date']
            ds = (
                date_val.strftime("%Y-%m-%d  %H:%M")
                if isinstance(date_val, datetime.datetime)
                else str(date_val)
            )
            op_number = str(t.get('operation_number') or '').strip()
            item.setText(0, f"{op_number}\n{ds}" if op_number else ds)

            ptype = _code(t.get('payment_type'))
            document_type = _code(t.get('document_type'))
            if ptype == 'WALLET_USE':
                ty, clr = "Retrait / solde libre utilisé", "#c0392b"
            elif document_type == 'VERSEMENT_LIBRE' or ptype == 'VERSEMENT_LIBRE':
                ty, clr = "Versement libre", "#27ae60"
            else:
                ty, clr = "Solde libre", "#27ae60"

            item.setText(1, ty)
            item.setForeground(1, QColor(clr))
            item.setFont(1, font_bold)
            item.setText(2, f"{float(t['amount']):,.2f} DA")
            item.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            item.setFont(2, font_bold)
            notes = t.get('notes', '') or ''
            weight = float(t.get('purchased_weight') or 0)
            rate = float(t.get('metal_rate_at_payment') or 0)
            if weight > 0:
                weight_txt = f"Poids acquis: {weight:.3f} g"
                if rate > 0:
                    weight_txt += f" @ {rate:,.2f} DA/g"
                notes = f"{notes} | {weight_txt}" if notes and weight_txt not in notes else (notes or weight_txt)
            item.setText(3, notes)
            item.setForeground(3, QColor("#7f8c8d"))

            btn_del = QPushButton("🗑️")
            btn_del.setStyleSheet(
                "background-color:#e74c3c;color:white;border-radius:5px;"
                "font-weight:bold;padding:3px 8px;font-size:12px;"
            )
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.clicked.connect(lambda _, p=t: d._delete_payment(p))

            dw = QWidget()
            dl = QHBoxLayout(dw)
            dl.setContentsMargins(3, 3, 3, 3)
            dl.setAlignment(Qt.AlignCenter)
            dl.addWidget(btn_del)
            d.tree_history.setItemWidget(item, 4, dw)

    def _populate_credit_payments(self, credit_payments, font_bold):
        d = self.dlg
        for t in credit_payments:
            item = QTreeWidgetItem(d.tree_history)
            item.setSizeHint(0, QSize(0, 42))

            date_val = t['payment_date']
            ds = (
                date_val.strftime("%Y-%m-%d  %H:%M")
                if isinstance(date_val, datetime.datetime)
                else str(date_val)
            )
            credit_number = (
                str(t.get('receipt_number') or '').strip()
                or str(t.get('operation_number') or '').strip()
                or (f"#{int(t.get('sale_id')):05d}" if t.get('sale_id') else "")
            )
            item.setText(0, f"{credit_number}\n{ds}" if credit_number else ds)

            ptype = _code(t.get('payment_type'))
            ty = "Balance initiale" if ptype == "LEGACY_OPENING_BALANCE" else "Crédit client"
            item.setText(1, ty)
            item.setForeground(1, QColor("#8e44ad" if ty == "Crédit client" else "#b9770e"))
            item.setFont(1, font_bold)
            item.setText(2, f"{float(t.get('amount') or 0):,.2f} DA")
            item.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            item.setFont(2, font_bold)

            notes = str(t.get('notes') or '').strip()
            remaining = float(t.get('remaining_amount') or 0)
            if remaining > 0.05:
                suffix = f"Reste crédit: {remaining:,.2f} DA"
                notes = f"{notes} | {suffix}" if notes else suffix
            item.setText(3, notes)
            item.setForeground(3, QColor("#7f8c8d"))

            dw = QWidget()
            dl = QHBoxLayout(dw)
            dl.setContentsMargins(3, 3, 3, 3)
            dl.setAlignment(Qt.AlignCenter)
            d.tree_history.setItemWidget(item, 4, dw)
