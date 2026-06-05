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


FREE_VERSEMENT_TYPES = {"VERSEMENT_LIBRE", "LIBRE", "FREE", "WALLET_USE"}
PRODUCT_VERSEMENT_TYPES = {
    "VERSEMENT_PRODUIT",
    "VERSEMENT_POIDS",
    "PRODUIT",
    "PRODUCT",
    "FACTURE",
}
PRODUCT_PAYMENT_TYPES = {"ACOMPTE_PRODUIT", "PAIEMENT_FACTURE", "PAIEMENT_VERSEMENT"}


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


def _row_versement_type(row):
    return _code(_first_row_value(row, "client_document_type", "versement_type"))


def _is_top_level_versement_row(row):
    return (
        _code(row.get("source_kind")) == "CLIENT_VERSEMENT"
        or _code(row.get("document_type")) == "VERSEMENT"
        or bool(row.get("client_versement_id"))
    )


def _row_available_amount(row):
    if _is_free_versement_row(row):
        value = _first_row_value(row, "available_amount", "remaining_amount")
    else:
        value = _first_row_value(row, "remaining_amount", "available_amount")
    if value is not None:
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0
    base_amount = _row_float(row, "paid_amount", "amount", "total_amount")
    return max(0.0, base_amount - _row_float(row, "used_amount"))


def _row_payment_amount(row):
    if _is_top_level_versement_row(row):
        return _row_float(row, "paid_amount", "amount_base", "amount", "total_amount")
    return _row_float(row, "amount", "amount_base", "paid_amount", "total_amount")


def _row_total_amount(row):
    return _row_float(row, "total_amount", "final_amount", "amount")


def _row_paid_weight(row):
    if _is_top_level_versement_row(row):
        return _row_float(row, "paid_weight", "purchased_weight", "weight")
    return _row_float(row, "purchased_weight", "paid_weight", "weight")


def _row_total_weight(row):
    return _row_float(row, "total_weight", "sold_weight", "purchased_weight", "weight")


def _row_available_weight(row, amount_total=None, amount_available=None):
    available_weight = _row_float(row, "available_weight")
    if available_weight > 0:
        return available_weight
    total_weight = _row_total_weight(row)
    total_amount = amount_total if amount_total is not None else _row_float(row, "amount", "total_amount")
    available_amount = amount_available if amount_available is not None else _row_available_amount(row)
    rate = _row_float(row, "metal_rate_at_payment", "metal_rate_reference")
    if rate > 0:
        return available_amount / rate
    if total_weight > 0 and total_amount > 0:
        return total_weight * (available_amount / total_amount)
    return 0.0


def _row_date_value(row):
    return _first_row_value(
        row,
        "payment_date",
        "opened_at",
        "created_at",
        "activity_date",
        "date",
    )


def _row_document_number(row):
    return str(
        _first_row_value(
            row,
            "operation_number",
            "display_number",
            "document_number",
            "versement_number",
            "receipt_number",
            "NO",
            default="",
        )
        or ""
    ).strip()


def _row_product_label(row):
    return str(
        _first_row_value(
            row,
            "product_name",
            "Objets",
            "description",
            "notes",
            "Observation",
            default="",
        )
        or ""
    ).strip()


def _row_notes(row):
    return str(_first_row_value(row, "notes", "Observation", "description", default="") or "").strip()


def _row_status_label(row):
    status = _code(_first_row_value(row, "status", "versement_status", "document_status", "Etat"))
    labels = {
        "OPEN": "Ouvert",
        "PAID": "Payee",
        "PARTIAL": "Partiel",
        "INVOICED": "Facture",
        "CANCELLED": "Annule",
        "ABANDONED": "Abandonne",
    }
    return labels.get(status, status.title() if status else "")


def _is_credit_client_row(row):
    return (
        _code(row.get("document_type")) == "CREDIT_CLIENT"
        or _code(row.get("payment_type")) in {"CREDIT_CLIENT", "LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE"}
    )


def _is_free_versement_row(row):
    if _is_credit_client_row(row):
        return False
    document_type = _code(row.get("document_type"))
    versement_type = _row_versement_type(row)
    payment_type = _code(row.get("payment_type"))
    if (
        document_type in FREE_VERSEMENT_TYPES
        or versement_type in FREE_VERSEMENT_TYPES
        or payment_type in FREE_VERSEMENT_TYPES
    ):
        return True
    return not row.get("sale_id") and not document_type and not payment_type


def _is_product_versement_row(row):
    if _is_credit_client_row(row):
        return False
    document_type = _code(row.get("document_type"))
    versement_type = _row_versement_type(row)
    payment_type = _code(row.get("payment_type"))
    return (
        bool(row.get("sale_id"))
        or document_type in PRODUCT_VERSEMENT_TYPES
        or versement_type in PRODUCT_VERSEMENT_TYPES
        or payment_type in PRODUCT_PAYMENT_TYPES
    )


def _row_source_key(row):
    if _is_top_level_versement_row(row):
        identifier = _first_row_value(row, "client_versement_id", "source_id", "id", "document_number")
        return f"CV:{identifier}"
    if row.get("id") is not None:
        return f"CP:{row.get('id')}"
    number = _row_document_number(row)
    return f"ROW:{number}:{_row_date_value(row)}:{_row_payment_amount(row)}"


def _product_filter_key(row):
    if not _is_product_versement_row(row):
        return None
    if _is_top_level_versement_row(row):
        identifier = _first_row_value(row, "client_versement_id", "source_id", "id", "document_number")
        return f"VP:{identifier}" if identifier is not None else None
    s_id = row.get('sale_id')
    p_name = row.get('product_name')
    inv_id = row.get('inventory_id')
    if not s_id:
        return None
    return f"{s_id}_{inv_id}" if inv_id else (f"{s_id}_{p_name}" if p_name else str(s_id))


class DataLoader:
    """مسؤول عن كل عمليات قراءة البيانات وملء الجداول."""

    def __init__(self, dlg):
        self.dlg = dlg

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

    def _load_available_free_versements(self):
        client_payments = getattr(self.dlg.manager, "client_payments", None)
        getter = getattr(client_payments, "get_available_free_versements", None)
        if not callable(getter):
            return []
        rows = getter(self.dlg.selected_customer_id) or []
        if not isinstance(rows, list):
            return []
        for row in rows:
            if isinstance(row, dict):
                row.setdefault("source_kind", "CLIENT_VERSEMENT")
                row.setdefault("document_type", "VERSEMENT")
                row.setdefault("versement_type", "VERSEMENT_LIBRE")
        return rows

    def _load_client_versements(self, versement_type=None):
        sales_manager = getattr(self.dlg.manager, "sales", None)
        getter = getattr(sales_manager, "get_client_versements", None)
        if not callable(getter):
            return []
        rows = getter(self.dlg.selected_customer_id, versement_type=versement_type) or []
        if not isinstance(rows, list):
            return []
        for row in rows:
            if isinstance(row, dict):
                row.setdefault("source_kind", "CLIENT_VERSEMENT")
                row.setdefault("document_type", "VERSEMENT")
        return rows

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
            d.current_available_versements = list(
                d.manager.client_payments.get_available_deposits(d.selected_customer_id) or []
            )
            self._append_unique_rows(
                d.current_available_versements,
                self._load_available_free_versements(),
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
                operation_number = _row_document_number(v)
                if operation_number:
                    date_str = f"{operation_number}\n{date_str}"

                amt  = _row_float(v, "amount", "total_amount")
                used = _row_float(v, "used_amount")
                rem  = _row_available_amount(v)
                rem_weight = _row_available_weight(v, amount_total=amt, amount_available=rem)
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
                    btn_pdf = QPushButton("A4/A5")
                    btn_pdf.setStyleSheet(
                        "background-color:#8e44ad;color:white;border-radius:5px;"
                        "font-weight:bold;padding:4px 8px;font-size:12px;"
                    )
                    btn_pdf.setCursor(Qt.PointingHandCursor)
                    btn_pdf.clicked.connect(lambda _, p=v: d._print_free_versement(p))
                    action_layout.addWidget(btn_pdf)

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
            rows = list(d.manager.client_payments.get_ongoing_product_acomptes(d.selected_customer_id) or [])
            top_level_rows = [
                row for row in self._load_client_versements("VERSEMENT_PRODUIT")
                if _is_product_versement_row(row)
                and _code(_first_row_value(row, "status", "versement_status", "document_status"))
                not in {"CANCELLED", "ABANDONED", "INVOICED"}
            ]
            self._append_unique_rows(rows, top_level_rows)
            for idx, v in enumerate(rows):
                d.tbl_ongoing.insertRow(idx)

                sale_id      = v.get('sale_id') or v.get('linked_sale_id') or v.get('source_facture_sale_id') or 0
                product_name = _row_product_label(v) or "Versement produit"
                inv_id       = v.get('inventory_id')
                barcode      = v.get('barcode')
                is_top_level = _is_top_level_versement_row(v)

                display_name = f"{product_name} (Code: {barcode})" if barcode else product_name

                date_val = _row_date_value(v)
                date_str = (
                    date_val.strftime("%Y-%m-%d")
                    if hasattr(date_val, 'strftime')
                    else str(date_val or "").split()[0]
                )

                item_date = QTableWidgetItem(date_str)
                item_date.setData(Qt.UserRole, sale_id)
                d.tbl_ongoing.setItem(idx, 0, item_date)
                
                d.tbl_ongoing.setItem(idx, 1, QTableWidgetItem(display_name))

                op_number = _row_document_number(v)
                facture_number = str(v.get("facture_number") or "").strip()
                if facture_number:
                    facture_text = facture_number
                elif sale_id:
                    facture_text = f"#{int(sale_id):05d}"
                else:
                    facture_text = "Sans facture"
                if op_number:
                    facture_text += f"\n{op_number}"
                it_fac = QTableWidgetItem(facture_text)
                it_fac.setTextAlignment(Qt.AlignCenter)
                it_fac.setForeground(QColor("#7f8c8d"))
                d.tbl_ongoing.setItem(idx, 2, it_fac)

                paid_amount = _row_payment_amount(v)
                total_amount = _row_total_amount(v)
                if is_top_level and total_amount > paid_amount + 0.05:
                    amount_text = f"{paid_amount:,.2f} / {total_amount:,.2f} DA"
                else:
                    amount_text = f"{paid_amount:,.2f} DA"
                it_a = QTableWidgetItem(amount_text)
                it_a.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it_a.setFont(QFont("", -1, QFont.Bold))
                it_a.setForeground(QColor("#d35400"))
                d.tbl_ongoing.setItem(idx, 3, it_a)

                paid_weight = _row_paid_weight(v)
                total_weight = _row_total_weight(v)
                if is_top_level and total_weight > paid_weight + 0.005:
                    weight_text = f"{paid_weight:.3f} / {total_weight:.3f} g"
                else:
                    weight_text = f"{paid_weight:.3f} g" if paid_weight > 0 else "-"
                it_w = QTableWidgetItem(weight_text)
                it_w.setTextAlignment(Qt.AlignCenter)
                it_w.setFont(QFont("", -1, QFont.Bold))
                d.tbl_ongoing.setItem(idx, 4, it_w)

                # 🟢 إعداد الحاوية لزر الحذف فقط (بدون أزرار الطباعة)
                action_widget = QWidget()
                action_layout = QHBoxLayout(action_widget)
                action_layout.setContentsMargins(3, 3, 3, 3)
                action_layout.setSpacing(5)
                action_layout.setAlignment(Qt.AlignCenter)

                if is_top_level and not sale_id:
                    btn_del = QPushButton("🗑️")
                    btn_del.setStyleSheet("background-color:#e74c3c;color:white;border-radius:5px;font-weight:bold;padding:4px 8px;font-size:12px;")
                    btn_del.setCursor(Qt.PointingHandCursor)
                    btn_del.clicked.connect(lambda _, p=v: d._delete_payment(p))
                    action_layout.addWidget(btn_del)
                elif sale_id:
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
            payments_history = list(d.manager.client_payments.get_payments_by_client(
                d.selected_customer_id
            ) or [])
            self._append_unique_rows(payments_history, self._load_client_versements())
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
            key = _product_filter_key(t)
            if not key:
                continue
            s_id    = t.get('sale_id')
            p_name  = _row_product_label(t)
            barcode = t.get('barcode')

            if _is_top_level_versement_row(t):
                doc_number = _row_document_number(t) or str(key).replace("VP:", "")
                display_name = p_name or "Versement produit"
                label = f"Versement {doc_number} — {display_name}"
            elif s_id:
                display_name = f"{p_name} (Code: {barcode})" if barcode else (p_name or 'Articles Multiples')
                label = f"Vente #{int(s_id):05d} — {display_name}"
            else:
                continue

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
            key = _product_filter_key(t)
            if key == current_filter:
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
            if _is_product_versement_row(t) and _is_top_level_versement_row(t):
                gk = _product_filter_key(t)
                if not gk:
                    continue
                if gk not in grouped:
                    document_number = _row_document_number(t)
                    product_name = _row_product_label(t) or "Versement produit"
                    grouped[gk] = {
                        'sale_id': sale_id,
                        'inventory_id': t.get('inventory_id'),
                        'product_name': product_name,
                        'raw_product_name': product_name,
                        'document_number': document_number,
                        'is_top_level_versement': True,
                        'total_amount': _row_total_amount(t),
                        'paid_amount': 0.0,
                        'remaining_amount': 0.0,
                        'remaining_weight': 0.0,
                        'status_label': _row_status_label(t),
                        'notes': _row_notes(t),
                        'payments': [],
                    }
                grouped[gk]['payments'].append(t)
                grouped[gk]['paid_amount'] += _row_payment_amount(t)
                grouped[gk]['total_amount'] = max(grouped[gk]['total_amount'], _row_total_amount(t))
                grouped[gk]['remaining_amount'] = max(grouped[gk]['remaining_amount'], _row_float(t, "remaining_amount"))
                grouped[gk]['remaining_weight'] = max(grouped[gk]['remaining_weight'], _row_float(t, "remaining_weight"))
                continue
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
                grouped[gk]['total_amount'] += _row_payment_amount(t)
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
                _row_document_number(p)
                for p in grp['payments']
                if _row_document_number(p)
            })
            op_suffix = f" | VP {op_numbers[0]}" if op_numbers else ""
            sale_label = f"{int(sale_id):05d}" if sale_id else "-----"
            parent.setText(0, f"📁  Vente #{sale_label}{op_suffix} — {grp['product_name']}")
            parent.setFont(0, font_bold)
            parent.setForeground(0, QColor("#2c3e50"))
            for col in range(5):
                parent.setBackground(col, QColor("#eef2f7"))

            if grp.get('is_top_level_versement'):
                doc_number = grp.get('document_number') or f"#{grp.get('sale_id') or '-'}"
                sale_suffix = f" | Facture #{int(sale_id):05d}" if sale_id else ""
                parent.setText(0, f"📁  Versement {doc_number}{sale_suffix} — {grp['product_name']}")
                parent.setText(1, "Versement produit")
                parent.setForeground(1, QColor("#d35400"))
                paid_amount = grp.get('paid_amount', 0.0)
                total_amount = grp.get('total_amount', 0.0)
                if total_amount > paid_amount + 0.05:
                    parent.setText(2, f"{paid_amount:,.2f} / {total_amount:,.2f} DA")
                else:
                    parent.setText(2, f"{paid_amount:,.2f} DA")
                parent.setFont(2, font_bold)
                parent.setForeground(2, QColor("#2c3e50"))
                parent.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)

                details = []
                remaining_amount = grp.get('remaining_amount', 0.0)
                remaining_weight = grp.get('remaining_weight', 0.0)
                status_label = grp.get('status_label')
                if status_label:
                    details.append(status_label)
                if remaining_amount > 0.05:
                    details.append(f"Reste: {remaining_amount:,.2f} DA")
                if remaining_weight > 0.005:
                    details.append(f"{remaining_weight:.3f} g")
                if grp.get('notes'):
                    details.append(str(grp['notes']))
                parent.setText(3, " | ".join(details))
                parent.setForeground(3, QColor("#7f8c8d"))

                if sale_id:
                    aw = QWidget()
                    al = QHBoxLayout(aw)
                    al.setContentsMargins(3, 3, 3, 3)
                    al.setSpacing(5)
                    al.setAlignment(Qt.AlignCenter)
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
                    al.addWidget(btn_pdf)
                    d.tree_history.setItemWidget(parent, 4, aw)
                continue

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

        date_val = _row_date_value(t)
        ds = (
            date_val.strftime("%Y-%m-%d  %H:%M")
            if isinstance(date_val, datetime.datetime)
            else str(date_val or "")
        )
        op_number = _row_document_number(t)
        op_prefix = f"{op_number} | " if op_number else ""
        child.setText(0, f"       ↳  {op_prefix}{ds}")
        child.setForeground(0, QColor("#555"))

        ptype = _code(t.get('payment_type'))
        document_type = _code(t.get('document_type'))
        versement_type = _row_versement_type(t)
        if document_type == 'VERSEMENT_PRODUIT' or versement_type in PRODUCT_VERSEMENT_TYPES or ptype in PRODUCT_PAYMENT_TYPES:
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

        child.setText(2, f"{_row_payment_amount(t):,.2f} DA")
        child.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
        child.setForeground(2, QColor("#2c3e50"))
        child.setText(3, _row_notes(t))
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

            date_val = _row_date_value(t)
            ds = (
                date_val.strftime("%Y-%m-%d  %H:%M")
                if isinstance(date_val, datetime.datetime)
                else str(date_val or "")
            )
            op_number = _row_document_number(t)
            item.setText(0, f"{op_number}\n{ds}" if op_number else ds)

            ptype = _code(t.get('payment_type'))
            document_type = _code(t.get('document_type'))
            versement_type = _row_versement_type(t)
            if ptype == 'WALLET_USE':
                ty, clr = "Retrait / solde libre utilisé", "#c0392b"
            elif document_type == 'VERSEMENT_LIBRE' or versement_type in FREE_VERSEMENT_TYPES or ptype == 'VERSEMENT_LIBRE':
                ty, clr = "Versement libre", "#27ae60"
            else:
                ty, clr = "Solde libre", "#27ae60"

            item.setText(1, ty)
            item.setForeground(1, QColor(clr))
            item.setFont(1, font_bold)
            amount = _row_payment_amount(t)
            if _is_top_level_versement_row(t) and amount <= 0:
                amount = _row_total_amount(t)
            item.setText(2, f"{amount:,.2f} DA")
            item.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            item.setFont(2, font_bold)
            notes = _row_notes(t)
            weight = _row_total_weight(t)
            rate = _row_float(t, "metal_rate_at_payment", "metal_rate_reference")
            if weight > 0:
                weight_txt = f"Poids acquis: {weight:.3f} g"
                if rate > 0:
                    weight_txt += f" @ {rate:,.2f} DA/g"
                notes = f"{notes} | {weight_txt}" if notes and weight_txt not in notes else (notes or weight_txt)
            item.setText(3, notes)
            item.setForeground(3, QColor("#7f8c8d"))

            dw = QWidget()
            dl = QHBoxLayout(dw)
            dl.setContentsMargins(3, 3, 3, 3)
            dl.setAlignment(Qt.AlignCenter)
            if t.get('id') != -999999:
                btn_del = QPushButton("🗑️")
                btn_del.setStyleSheet(
                    "background-color:#e74c3c;color:white;border-radius:5px;"
                    "font-weight:bold;padding:3px 8px;font-size:12px;"
                )
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.clicked.connect(lambda _, p=t: d._delete_payment(p))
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
