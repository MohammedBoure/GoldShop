# ui/widgets/sales/daily_sales_actions.py

import datetime
import os
import json
import logging
import re
from PySide6.QtWidgets import (
    QMessageBox, QTableWidgetItem, QWidget, QHBoxLayout, QPushButton, QDialog
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFont, QColor, QDesktopServices
import qtawesome as qta

from ui.tools.invoice_generator import (
    PdfHelper,
    ReceiptGenerator,
    build_free_versement_filename,
    build_product_versement_filename,
    generate_invoice_pdf,
)
from database.system_logger import active_user_id
from database.versement_operations import normalize_client_payment_number
from ui.dialogs.customer_detail_dialog.dialogs import TransactionDialog
from .sale_details_dialog import SaleDetailsDialog
from .invoice_dialogs import InvoiceItemsDialog
from .payment_history_dialog import (
    PERM_VERSEMENT_PRINT,
    PERM_VERSEMENT_REVERSE_PAYMENT,
    PERM_VERSEMENT_VIEW,
    PERM_VERSEMENT_WITHDRAW_FREE,
    PaymentHistoryDialog,
)


logger = logging.getLogger("JEWELLERY_SYS")

FREE_VERSEMENT_DOCUMENT_TYPE = "VERSEMENT_LIBRE"
PRODUCT_VERSEMENT_DOCUMENT_TYPE = "VERSEMENT_PRODUIT"
VERSEMENT_DOCUMENT_TYPE = "VERSEMENT"
FACTURE_DOCUMENT_TYPE = "FACTURE"
CREDIT_CLIENT_DOCUMENT_TYPE = "CREDIT_CLIENT"
FREE_VERSEMENT_ALIASES = {
    FREE_VERSEMENT_DOCUMENT_TYPE,
    "FREE",
    "LIBRE",
    "POIDS",
    "WEIGHT",
    "VERSEMENT_POIDS",
}
TOP_LEVEL_VERSEMENT_TYPES = {
    PRODUCT_VERSEMENT_DOCUMENT_TYPE,
    FREE_VERSEMENT_DOCUMENT_TYPE,
}
PRODUCT_VERSEMENT_PAYMENT_TYPES = {
    "ACOMPTE_PRODUIT",
    "PAIEMENT_FACTURE",
    "VERSEMENT_PRODUIT",
    "PRODUCT",
    "CORRECTION_ADMIN",
}
CREDIT_DOCUMENT_TYPES = {"CREDIT_CLIENT"}
CREDIT_PAYMENT_TYPES = {
    "CREDIT_CLIENT",
    "LEGACY_CLIENT_CREDIT",
    "LEGACY_CLIENT_CREDIT_PAYMENT",
    "LEGACY_OPENING_BALANCE",
}


class DailySalesActions:
    """
    Mixin — مسؤول عن تحميل البيانات، الحسابات المالية، الطباعة، وحذف المبيعات.
    """
    def _has_ui_permission(self, permission_key: str) -> bool:
        permission_key = str(permission_key or "").strip()
        if not permission_key:
            return True
        widget = self
        while widget is not None:
            checker = getattr(widget, "has_permission", None)
            if callable(checker):
                try:
                    return bool(checker(permission_key))
                except Exception:
                    return False
            parent_getter = getattr(widget, "parentWidget", None)
            widget = parent_getter() if callable(parent_getter) else None
        return True

    @staticmethod
    def _top_level_versement_number(row: dict) -> str:
        raw = str((row or {}).get("document_number") or (row or {}).get("display_number") or "").strip()
        if raw and not raw.isdigit():
            return raw
        candidates = (
            (row or {}).get("document_sequence"),
            (row or {}).get("versement_sequence"),
            raw,
            (row or {}).get("versement_id"),
            (row or {}).get("source_id"),
            (row or {}).get("id"),
        )
        for candidate in candidates:
            try:
                sequence = int(candidate or 0)
            except (TypeError, ValueError):
                continue
            if sequence > 0:
                return f"V-{sequence:06d}"
        return raw

    @staticmethod
    def _positive_id(value) -> int | None:
        try:
            value = int(value or 0)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    @staticmethod
    def _looks_like_facture_number(value) -> bool:
        text = str(value or "").strip().upper()
        return text.startswith("F-")

    @staticmethod
    def _versement_log_context(row: dict | None, **extra) -> dict:
        keys = (
            "id",
            "source_id",
            "payment_id",
            "sale_id",
            "linked_sale_id",
            "versement_id",
            "source_versement_id",
            "client_versement_id",
            "linked_versement_id",
            "client_id",
            "client_name",
            "activity_document_type",
            "document_type",
            "versement_type",
            "payment_type",
            "document_number",
            "display_number",
            "operation_number",
            "receipt_number",
            "amount",
            "total_amount",
            "paid_amount",
            "remaining_amount",
            "available_amount",
            "used_amount",
            "product_versement_count",
            "period_versement_count",
            "is_payment_activity",
            "is_free_versement_activity",
        )
        data = {}
        for key in keys:
            if row and key in row:
                data[key] = row.get(key)
        data.update(extra)
        return data

    @staticmethod
    def _log_versement_event(level: str, message: str, row: dict | None = None, **extra) -> None:
        context = DailySalesActions._versement_log_context(row, **extra)
        try:
            payload = json.dumps(context, default=str, ensure_ascii=True, sort_keys=True)
        except TypeError:
            payload = str(context)
        log_method = getattr(logger, level, logger.info)
        log_method(f"{message} | {payload}")

    @classmethod
    def _printable_versement_id_from_row(cls, row: dict) -> int | None:
        if not row:
            return None

        document_type = str(row.get("activity_document_type") or row.get("document_type") or "").upper()
        versement_type = str(row.get("versement_type") or "").upper()
        if document_type == VERSEMENT_DOCUMENT_TYPE:
            for key in ("versement_id", "source_id"):
                value = cls._positive_id(row.get(key))
                if value:
                    return value
            if versement_type not in FREE_VERSEMENT_ALIASES:
                return cls._positive_id(row.get("id"))

        for key in ("source_versement_id", "client_versement_id", "linked_versement_id"):
            value = cls._positive_id(row.get(key))
            if value:
                return value
        return None

    @classmethod
    def _top_level_free_versement_id_from_row(cls, row: dict) -> int | None:
        if not cls._is_free_versement_activity(row):
            return None

        for key in ("versement_id", "client_versement_id", "linked_versement_id", "source_versement_id"):
            value = cls._positive_id(row.get(key))
            if value:
                return value

        document_type = str(row.get("activity_document_type") or row.get("document_type") or "").upper()
        versement_type = str(row.get("versement_type") or "").upper()
        if document_type == VERSEMENT_DOCUMENT_TYPE and versement_type in FREE_VERSEMENT_ALIASES:
            return cls._positive_id(row.get("source_id")) or cls._positive_id(row.get("id"))

        return None

    @classmethod
    def _merge_facture_reference_from_row(cls, details: dict, row: dict | None, versement_id: int) -> None:
        if not details or not row:
            return
        document_type = str(row.get("activity_document_type") or row.get("document_type") or "").upper()
        if document_type != FACTURE_DOCUMENT_TYPE:
            return
        row_versement_id = cls._positive_id(row.get("source_versement_id"))
        if not row_versement_id or row_versement_id != cls._positive_id(versement_id):
            return

        sale_id = cls._positive_id(row.get("sale_id") or row.get("id") or row.get("source_id"))
        if sale_id and not cls._positive_id(details.get("linked_sale_id") or details.get("sale_id")):
            details["linked_sale_id"] = sale_id
            details["sale_id"] = sale_id

        facture_number = str(row.get("document_number") or row.get("display_number") or "").strip()
        existing_facture_number = str(details.get("facture_number") or "").strip()
        if (
            cls._looks_like_facture_number(facture_number)
            and not cls._looks_like_facture_number(existing_facture_number)
        ):
            details["facture_number"] = facture_number

    def _print_versement_action_receipt(self, sale: dict):
        row = dict(sale or {})
        self.print_versement_document_receipt(row)

    def _has_versement_reversal_action(self) -> bool:
        client_payments = getattr(getattr(self, "manager", None), "client_payments", None)
        return bool(client_payments and hasattr(client_payments, "reverse_versement_payment"))

    def show_versement_reversal_action(self, versement_id: int, row: dict | None = None):
        if not self._has_ui_permission(PERM_VERSEMENT_REVERSE_PAYMENT):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'annuler un paiement de versement.")
            return
        self._log_versement_event(
            "info",
            "Daily sales versement reversal action clicked",
            row,
            requested_versement_id=versement_id,
        )
        versement_id = self._positive_id(versement_id)
        if not versement_id:
            self._log_versement_event(
                "warning",
                "Daily sales versement reversal blocked: invalid versement id",
                row,
                requested_versement_id=versement_id,
            )
            QMessageBox.information(self, "Annulation", "Aucun versement valide n'est lié à cette ligne.")
            return

        dialog = PaymentHistoryDialog(None, self.manager, parent=self, versement_id=versement_id)
        try:
            loaded_details = getattr(dialog, "sale_details", {}) or {}
            raw_payments = getattr(dialog, "raw_payments", []) or []
            reversible_count = 0
            diagnostics = []
            if hasattr(dialog, "_reversible_versement_payments"):
                reversible_count = len(dialog._reversible_versement_payments())
                diagnostics = getattr(dialog, "_last_reversal_diagnostics", [])
            self._log_versement_event(
                "info",
                "Daily sales versement reversal dialog loaded",
                row,
                resolved_versement_id=versement_id,
                loaded_document_number=loaded_details.get("document_number"),
                loaded_versement_type=loaded_details.get("versement_type"),
                loaded_status=loaded_details.get("status") or loaded_details.get("document_status"),
                loaded_linked_sale_id=loaded_details.get("linked_sale_id"),
                loaded_sale_id=loaded_details.get("sale_id"),
                loaded_facture_number=loaded_details.get("facture_number"),
                loaded_payment_count=len(raw_payments),
                loaded_payment_ids=[payment.get("id") for payment in raw_payments],
                loaded_reversible_count=reversible_count,
                loaded_reversal_diagnostics=diagnostics,
            )
            if hasattr(dialog, "_open_reverse_versement_payment_dialog"):
                dialog._open_reverse_versement_payment_dialog()
                if hasattr(self, "load_sales"):
                    self.load_sales(reset=False)
                self._log_versement_event(
                    "info",
                    "Daily sales versement reversal action finished",
                    row,
                    resolved_versement_id=versement_id,
                )
                return
            dialog.exec()
        finally:
            dialog.close()
            if hasattr(dialog, "deleteLater"):
                dialog.deleteLater()

    @staticmethod
    def _set_widget_enabled(widget, enabled: bool) -> None:
        if widget is not None and hasattr(widget, "setEnabled"):
            widget.setEnabled(bool(enabled))

    @staticmethod
    def _set_widget_text(widget, text: str) -> None:
        if widget is not None and hasattr(widget, "setText"):
            widget.setText(text)

    @staticmethod
    def _sync_sales_lazy_controls(view, loading: bool = False) -> None:
        page_sizes = getattr(view, "loaded_sales_page_sizes", []) or []
        loaded_count = int(getattr(view, "loaded_sales_count", 0) or 0)
        has_next = bool(getattr(view, "has_next_sales_page", False))
        page_count = len(page_sizes) if loaded_count > 0 else 0

        DailySalesActions._set_widget_enabled(
            getattr(view, "btn_previous_page", None),
            (not loading) and page_count > 1,
        )
        DailySalesActions._set_widget_enabled(
            getattr(view, "btn_next_page", None),
            (not loading) and has_next,
        )
        DailySalesActions._set_widget_text(
            getattr(view, "btn_previous_page", None),
            " Page précédente",
        )
        next_text = " Chargement..." if loading else (" Page suivante" if has_next else " Fin")
        DailySalesActions._set_widget_text(getattr(view, "btn_next_page", None), next_text)
        DailySalesActions._set_widget_text(
            getattr(view, "lbl_page_status", None),
            f"Page {page_count}",
        )

    def load_sales(self, reset=True):
        if getattr(self, "is_loading_sales", False):
            return
        if reset:
            self.current_page = 0
            self.loaded_sales_count = 0
            self.loaded_sales_page_sizes = []
        elif not hasattr(self, "loaded_sales_page_sizes"):
            self.loaded_sales_page_sizes = []
            self.loaded_sales_count = int(getattr(self, "loaded_sales_count", 0) or 0)

        self.is_loading_sales = True
        DailySalesActions._sync_sales_lazy_controls(self, loading=True)
        self.lbl_results.setText("Chargement...")
        self.table.setUpdatesEnabled(False)

        try:
            start_datetime = self.period_start.toString("yyyy-MM-dd HH:mm:ss")
            end_datetime = self.period_end.toString("yyyy-MM-dd HH:mm:ss")
            client_filter = self.search_client.text().strip()
            page_size = int(getattr(self, "page_size", 50))
            start_row = 0 if reset else int(getattr(self, "loaded_sales_count", 0) or self.table.rowCount())
            offset = start_row
            sales = self._fetch_sales_activity(
                start_datetime=start_datetime,
                end_datetime=end_datetime,
                client_filter=client_filter,
                limit=page_size + 1,
                offset=offset,
            )
            page = sales[:page_size]
            self.has_next_sales_page = len(sales) > page_size
            if reset:
                self.table.setRowCount(0)
                start_row = 0
            self.table.setRowCount(start_row + len(page))

            for index, sale in enumerate(page):
                client_name = sale.get('client_name') or 'Passager'
                row_index = start_row + index
                self.table.setRowHeight(row_index, 80)
                self._fill_row(row_index, sale, client_name)

            self.loaded_sales_count = start_row + len(page)
            if page:
                self.loaded_sales_page_sizes.append(len(page))

            self.lbl_results.setText(
                f"{self.loaded_sales_count} opération(s) affichée(s)"
                + (" - toutes les opérations chargées" if not self.has_next_sales_page else "")
            )
            if reset:
                self.table.scrollToTop()

        finally:
            self.table.setUpdatesEnabled(True)
            self.is_loading_sales = False
            DailySalesActions._sync_sales_lazy_controls(self, loading=False)

    def load_next_sales_page(self):
        if not self.has_next_sales_page:
            return
        self.current_page += 1
        self.load_sales(reset=False)

    def load_previous_sales_page(self):
        page_sizes = getattr(self, "loaded_sales_page_sizes", [])
        if len(page_sizes) <= 1:
            return
        removed_rows = int(page_sizes.pop() or 0)
        current_rows = int(getattr(self, "loaded_sales_count", 0) or self.table.rowCount())
        new_rows = max(0, current_rows - removed_rows)
        self.table.setRowCount(new_rows)
        self.loaded_sales_count = new_rows
        self.current_page = max(0, self.current_page - 1)
        self.has_next_sales_page = True
        self.lbl_results.setText(f"{new_rows} opération(s) affichée(s)")
        DailySalesActions._sync_sales_lazy_controls(self, loading=False)

    def _maybe_load_more_sales(self, value=None):
        if getattr(self, "is_loading_sales", False) or not getattr(self, "has_next_sales_page", False):
            return
        table = getattr(self, "table", None)
        if table is None:
            return
        scrollbar = table.verticalScrollBar()
        threshold = max(24, table.viewport().height() // 4)
        if scrollbar.maximum() > 0 and int(value if value is not None else scrollbar.value()) >= scrollbar.maximum() - threshold:
            self.load_next_sales_page()

    def _fill_row(self, row_idx: int, sale: dict, client_name: str):
        sale_id = sale['id']
        document_type = str(sale.get('activity_document_type') or sale.get('document_type') or FACTURE_DOCUMENT_TYPE).upper()
        versement_type = str(sale.get('versement_type') or '').upper()
        is_versement_document = document_type == VERSEMENT_DOCUMENT_TYPE
        is_payment_activity = bool(sale.get('is_payment_activity')) or is_versement_document
        is_free_versement = self._is_free_versement_activity(sale)

        if is_free_versement:
            row_type = "Versement libre"
            if is_versement_document:
                display_number = self._top_level_versement_number(sale)
            else:
                display_number = str(
                    sale.get("document_number")
                    or sale.get("display_number")
                    or sale.get("operation_number")
                    or sale.get("receipt_number")
                    or ""
                ).strip()
            primary_number = display_number or f"#{sale_id:05d}"
            id_text = f"{primary_number}\n{row_type}"
        elif is_versement_document:
            if versement_type == PRODUCT_VERSEMENT_DOCUMENT_TYPE:
                row_type = "Versement produit"
            else:
                row_type = "Versement"
            display_number = self._top_level_versement_number(sale)
            primary_number = display_number or f"V#{sale_id:05d}"
            id_text = f"{primary_number}\n{row_type}"
        elif document_type == CREDIT_CLIENT_DOCUMENT_TYPE:
            display_number = str(sale.get("document_number") or sale.get("display_number") or "").strip()
            primary_number = display_number or f"CC#{sale_id:05d}"
            id_text = f"{primary_number}\nCrédit client"
        else:
            row_type = "Facture"
            display_number = str(sale.get("document_number") or sale.get("display_number") or "").strip()
            id_text = f"{display_number}\n{row_type}" if display_number else row_type
        it_id = QTableWidgetItem(id_text)
        it_id.setData(Qt.UserRole, sale_id)
        it_id.setData(Qt.UserRole + 1, document_type)
        it_id.setData(Qt.UserRole + 2, sale.get('client_id'))
        it_id.setData(Qt.UserRole + 3, self._printable_versement_id_from_row(sale) or "")
        it_id.setData(Qt.UserRole + 4, versement_type)
        it_id.setTextAlignment(Qt.AlignCenter)
        if is_free_versement:
            it_id.setForeground(QColor("#16a085"))
        elif is_versement_document:
            it_id.setForeground(QColor("#8e44ad"))
        elif document_type == CREDIT_CLIENT_DOCUMENT_TYPE:
            it_id.setForeground(QColor("#c0392b"))
        else:
            it_id.setForeground(QColor("#2c3e50"))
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

        if is_free_versement:
            remaining_amount = self._free_available_amount(sale)
            txt_paid = f"Versement libre:\n{paid:,.2f} DA"
            color_paid = QColor("#16a085") if remaining_amount > 0.05 else QColor("#7f8c8d")
        elif is_versement_document:
            txt_paid = f"Payé versement:\n{paid:,.2f} DA"
            color_paid = QColor("#27ae60") if float(sale.get('remaining_amount') or 0) <= 0.05 else QColor("#d35400")
        elif document_type == CREDIT_CLIENT_DOCUMENT_TYPE:
            txt_paid = f"Crédit:\n{paid:,.2f} DA"
            color_paid = QColor("#c0392b")
        elif paid == 0:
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
            txt_paid, color_paid = f"Acompte: {paid:,.2f} DA", QColor("#d35400")

        it_paid = QTableWidgetItem(txt_paid)
        it_paid.setTextAlignment(Qt.AlignCenter)
        it_paid.setForeground(color_paid)
        it_paid.setFont(QFont("", 10, QFont.Bold)) 
        
        if is_free_versement:
            remaining_amount = self._free_available_amount(sale)
            it_reste = QTableWidgetItem(f"Solde libre:\n{remaining_amount:,.2f} DA")
            it_reste.setForeground(QColor("#16a085") if remaining_amount > 0.05 else QColor("#bdc3c7"))
        elif is_versement_document and float(sale.get('remaining_weight') or 0) <= 0.005:
            remaining_amount = max(0.0, float(sale.get('remaining_amount') or 0))
            it_reste = QTableWidgetItem(f"Reste:\n{remaining_amount:,.2f} DA")
            it_reste.setForeground(QColor("#e74c3c") if remaining_amount > 0.05 else QColor("#bdc3c7"))
        else:
            it_reste = QTableWidgetItem(f"{reste_weight:.3f} g")
            it_reste.setForeground(QColor("#e74c3c") if reste_weight > 0.005 else QColor("#bdc3c7"))
        it_reste.setTextAlignment(Qt.AlignCenter)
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
        document_filter = self._current_document_filter()
        db = getattr(getattr(self.manager, 'sales', None), 'db', None) or getattr(self.manager, 'db', None)
        if db is None:
            rows = self.manager.sales.get_all_sales(
                start_date=start_datetime[:10],
                end_date=end_datetime[:10],
            )
            rows = self._normal_sale_activity_rows(rows)
            if client_filter:
                needle = client_filter.lower()
                search_fields = (
                    "client_name",
                    "document_number",
                    "display_number",
                    "receipt_number",
                    "operation_number",
                    "facture_number",
                    "versement_number",
                )
                rows = [
                    row for row in rows
                    if any(needle in str(row.get(field) or "").lower() for field in search_fields)
                ]
            return rows[offset:offset + limit]

        client_clause = ""
        client_params = []
        if client_filter:
            client_clause = """
              AND (
                  COALESCE(client_name, 'Passager') LIKE %s
                  OR COALESCE(document_number, '') LIKE %s
                  OR COALESCE(receipt_number, '') LIKE %s
                  OR COALESCE(operation_number, '') LIKE %s
              )
            """
            search_value = f"%{client_filter}%"
            client_params.extend([search_value, search_value, search_value, search_value])

        document_clause, document_params = self._document_filter_sql(document_filter)
        query = f"""
            SELECT *
            FROM (
                SELECT
                    s.id,
                    s.id AS source_id,
                    s.id AS sale_id,
                    NULL AS versement_id,
                    s.client_id,
                    c.name AS client_name,
                    c.phone AS phone,
                    s.sale_date,
                    s.sale_date AS activity_date,
                    COALESCE(
                        CASE
                            WHEN NULLIF(s.facture_number, '') LIKE 'F-%'
                                THEN s.facture_number
                        END,
                        CASE
                            WHEN COALESCE(s.facture_sequence, 0) > 0
                                THEN CONCAT('F-', LPAD(s.facture_sequence, 6, '0'))
                        END
                    ) AS document_number,
                    s.facture_sequence AS document_sequence,
                    CASE
                        WHEN COALESCE(s.source_type, 'NORMAL') IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')
                            THEN '{CREDIT_CLIENT_DOCUMENT_TYPE}'
                        ELSE '{FACTURE_DOCUMENT_TYPE}'
                    END AS activity_document_type,
                    NULL AS versement_type,
                    s.total_amount,
                    s.final_amount,
                    s.paid_amount,
                    s.paid_amount AS display_paid_amount,
                    s.remaining_amount,
                    0 AS used_amount,
                    s.total_weight,
                    s.paid_weight,
                    s.remaining_weight,
                    s.payment_status AS document_status,
                    s.source_versement_id,
                    NULL AS linked_sale_id,
                    0 AS product_versement_count,
                    0 AS period_versement_count,
                    0 AS is_payment_activity,
                    0 AS is_free_versement_activity,
                    0 AS activity_sort,
                    NULL AS payment_id,
                    NULL AS payment_type,
                    '{FACTURE_DOCUMENT_TYPE}' AS document_type,
                    NULL AS notes,
                    NULL AS receipt_sequence,
                    NULL AS receipt_number,
                    NULL AS versement_operation_id,
                    NULL AS operation_number
                FROM Sales s
                LEFT JOIN Clients c ON s.client_id = c.id
                WHERE s.sale_date >= %s AND s.sale_date <= %s

                UNION ALL

                SELECT
                    v.id,
                    v.id AS source_id,
                    v.linked_sale_id AS sale_id,
                    v.id AS versement_id,
                    v.client_id,
                    c.name AS client_name,
                    c.phone AS phone,
                    COALESCE(cvp_last.last_payment_date, v.opened_at) AS sale_date,
                    COALESCE(cvp_last.last_payment_date, v.opened_at) AS activity_date,
                    v.versement_number AS document_number,
                    v.versement_sequence AS document_sequence,
                    '{VERSEMENT_DOCUMENT_TYPE}' AS activity_document_type,
                    v.versement_type,
                    v.total_amount,
                    v.total_amount AS final_amount,
                    v.paid_amount,
                    v.paid_amount AS display_paid_amount,
                    CASE
                        WHEN v.versement_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                            THEN GREATEST(
                                0,
                                LEAST(
                                    COALESCE(v.available_amount, v.total_amount),
                                    v.total_amount - COALESCE(v.used_amount, 0)
                                )
                            )
                        ELSE v.remaining_amount
                    END AS remaining_amount,
                    COALESCE(v.used_amount, 0) AS used_amount,
                    v.total_weight,
                    v.paid_weight,
                    v.remaining_weight,
                    v.status AS document_status,
                    v.source_free_versement_id,
                    v.linked_sale_id,
                    CASE WHEN v.versement_type = '{PRODUCT_VERSEMENT_DOCUMENT_TYPE}' THEN 1 ELSE 0 END AS product_versement_count,
                    0 AS period_versement_count,
                    1 AS is_payment_activity,
                    CASE WHEN v.versement_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}' THEN 1 ELSE 0 END AS is_free_versement_activity,
                    1 AS activity_sort,
                    NULL AS payment_id,
                    v.versement_type AS payment_type,
                    '{VERSEMENT_DOCUMENT_TYPE}' AS document_type,
                    v.notes,
                    v.versement_sequence AS receipt_sequence,
                    v.versement_number AS receipt_number,
                    NULL AS versement_operation_id,
                    NULL AS operation_number
                FROM ClientVersements v
                LEFT JOIN Clients c ON v.client_id = c.id
                LEFT JOIN (
                    SELECT
                        cvp_latest.versement_id,
                        MAX(cvp_latest.payment_date) AS last_payment_date
                    FROM ClientVersementPayments cvp_latest
                    WHERE (
                            GREATEST(COALESCE(cvp_latest.amount_base, 0), COALESCE(cvp_latest.amount, 0)) > 0.05
                            OR COALESCE(cvp_latest.paid_weight, 0) > 0.005
                        )
                      AND COALESCE(cvp_latest.source_type, '') <> 'CORRECTION'
                      AND COALESCE(cvp_latest.payment_method, '') <> 'REVERSAL'
                      AND NOT EXISTS (
                          SELECT 1
                          FROM ClientVersementPayments cvp_latest_reversal
                          WHERE cvp_latest_reversal.versement_id = cvp_latest.versement_id
                            AND cvp_latest_reversal.source_type = 'CORRECTION'
                            AND cvp_latest_reversal.payment_method = 'REVERSAL'
                            AND cvp_latest_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_latest.id, '%')
                          LIMIT 1
                      )
                    GROUP BY cvp_latest.versement_id
                ) cvp_last ON cvp_last.versement_id = v.id
                WHERE COALESCE(cvp_last.last_payment_date, v.opened_at) >= %s
                  AND COALESCE(cvp_last.last_payment_date, v.opened_at) <= %s
                  AND (
                      EXISTS (
                          SELECT 1
                          FROM ClientVersementPayments cvp_visible
                          WHERE cvp_visible.versement_id = v.id
                            AND (
                                GREATEST(COALESCE(cvp_visible.amount_base, 0), COALESCE(cvp_visible.amount, 0)) > 0.05
                                OR COALESCE(cvp_visible.paid_weight, 0) > 0.005
                            )
                            AND COALESCE(cvp_visible.source_type, '') <> 'CORRECTION'
                            AND COALESCE(cvp_visible.payment_method, '') <> 'REVERSAL'
                            AND NOT EXISTS (
                                SELECT 1
                                FROM ClientVersementPayments cvp_reversal
                                WHERE cvp_reversal.versement_id = cvp_visible.versement_id
                                  AND cvp_reversal.source_type = 'CORRECTION'
                                  AND cvp_reversal.payment_method = 'REVERSAL'
                                  AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp_visible.id, '%')
                                LIMIT 1
                            )
                          LIMIT 1
                      )
                      OR (
                          v.versement_type = '{PRODUCT_VERSEMENT_DOCUMENT_TYPE}'
                          AND EXISTS (
                              SELECT 1
                              FROM ClientVersementItems cvi_visible
                              WHERE cvi_visible.versement_id = v.id
                                AND COALESCE(cvi_visible.status, 'OPEN') <> 'CANCELLED'
                                AND (
                                    COALESCE(cvi_visible.total_amount, 0) > 0.05
                                    OR COALESCE(cvi_visible.total_weight, 0) > 0.005
                                    OR COALESCE(cvi_visible.remaining_weight, 0) > 0.005
                                )
                              LIMIT 1
                          )
                      )
                  )

                UNION ALL

                SELECT
                    cp.id,
                    cp.id AS source_id,
                    NULL AS sale_id,
                    NULL AS versement_id,
                    cp.client_id,
                    c.name AS client_name,
                    c.phone AS phone,
                    cp.payment_date AS sale_date,
                    cp.payment_date AS activity_date,
                    COALESCE(NULLIF(cp.receipt_number, ''), NULLIF(vo.operation_number, '')) AS document_number,
                    cp.receipt_sequence AS document_sequence,
                    '{FREE_VERSEMENT_DOCUMENT_TYPE}' AS activity_document_type,
                    '{FREE_VERSEMENT_DOCUMENT_TYPE}' AS versement_type,
                    cp.amount AS total_amount,
                    cp.amount AS final_amount,
                    cp.amount AS paid_amount,
                    cp.amount AS display_paid_amount,
                    GREATEST(
                        0,
                        LEAST(
                            COALESCE(cp.remaining_amount, cp.amount),
                            cp.amount - COALESCE(cp.used_amount, 0)
                        )
                    ) AS remaining_amount,
                    COALESCE(cp.used_amount, 0) AS used_amount,
                    0 AS total_weight,
                    COALESCE(cp.purchased_weight, 0) AS paid_weight,
                    0 AS remaining_weight,
                    cp.payment_state AS document_status,
                    NULL AS source_versement_id,
                    NULL AS linked_sale_id,
                    0 AS product_versement_count,
                    0 AS period_versement_count,
                    1 AS is_payment_activity,
                    1 AS is_free_versement_activity,
                    2 AS activity_sort,
                    cp.id AS payment_id,
                    cp.payment_type,
                    cp.document_type,
                    cp.notes,
                    cp.receipt_sequence,
                    cp.receipt_number,
                    cp.versement_operation_id,
                    vo.operation_number
                FROM ClientPayments cp
                LEFT JOIN Clients c ON cp.client_id = c.id
                LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
                WHERE cp.payment_date >= %s AND cp.payment_date <= %s
                  AND cp.client_id IS NOT NULL
                  AND cp.sale_id IS NULL
                  AND cp.inventory_id IS NULL
                  AND cp.payment_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                  AND (
                      cp.document_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                      OR cp.document_type IS NULL
                      OR cp.document_type = ''
                  )
                  AND COALESCE(cp.amount, 0) > 0
            ) activity
            WHERE 1 = 1
              {client_clause}
              {document_clause}
              AND NOT (
                  UPPER(COALESCE(document_status, '')) IN ('CANCELLED', 'CANCELED', 'ABANDONED')
                  OR (
                      (
                          COALESCE(activity_document_type, '') = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                          OR COALESCE(versement_type, '') = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                      )
                      AND COALESCE(remaining_amount, 0) <= 0.05
                  )
                  OR (
                      activity_document_type = '{VERSEMENT_DOCUMENT_TYPE}'
                      AND COALESCE(versement_type, '') <> '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                      AND COALESCE(paid_amount, 0) <= 0.05
                      AND COALESCE(paid_weight, 0) <= 0.005
                  )
              )
            ORDER BY activity_date DESC, id DESC, activity_sort ASC
            LIMIT %s OFFSET %s
        """
        params = (
            [
                start_datetime,
                end_datetime,
                start_datetime,
                end_datetime,
                start_datetime,
                end_datetime,
            ]
            + client_params
            + document_params
            + [limit, offset]
        )

        try:
            with db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, tuple(params))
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
                search_fields = (
                    "client_name",
                    "document_number",
                    "display_number",
                    "receipt_number",
                    "operation_number",
                    "facture_number",
                    "versement_number",
                )
                rows = [
                    row for row in rows
                    if any(needle in str(row.get(field) or "").lower() for field in search_fields)
                ]
            return rows[offset:offset + limit]

        for sale in sales:
            activity_document_type = str(sale.get('activity_document_type') or '').upper()
            versement_type = str(sale.get('versement_type') or '').upper()
            is_versement = activity_document_type == VERSEMENT_DOCUMENT_TYPE
            is_free_versement = (
                activity_document_type == FREE_VERSEMENT_DOCUMENT_TYPE
                or bool(sale.get('is_free_versement_activity'))
                or (is_versement and versement_type == FREE_VERSEMENT_DOCUMENT_TYPE)
            )
            sale['is_payment_activity'] = is_versement or is_free_versement or bool(sale.get('is_payment_activity'))
            sale['activity_document_type'] = activity_document_type
            sale['is_free_versement_activity'] = is_free_versement
            sale['display_sale_date'] = sale.get('activity_date') or sale.get('sale_date')
            sale['display_paid_amount'] = sale.get('paid_amount')
            sale['has_product_versement'] = self._sale_row_has_product_versement(sale)
            if is_free_versement and (activity_document_type == FREE_VERSEMENT_DOCUMENT_TYPE or sale.get('payment_id')):
                normalize_client_payment_number(sale)
                display_number = str(
                    sale.get('receipt_number')
                    or sale.get('operation_number')
                    or sale.get('document_number')
                    or ""
                ).strip()
                if display_number:
                    sale['document_number'] = display_number
                    sale['display_number'] = display_number
            if is_versement:
                display_number = self._top_level_versement_number(sale)
                if display_number:
                    sale['document_number'] = display_number
                    sale['display_number'] = display_number
            elif sale.get('document_number'):
                sale['display_number'] = str(sale.get('document_number'))

        sales.sort(key=self._activity_sort_key, reverse=True)
        return sales

    def _current_document_filter(self) -> str:
        combo = getattr(self, "combo_document_filter", None)
        if combo is None:
            return "ALL"
        try:
            return str(combo.currentData() or "ALL").upper()
        except Exception:
            return "ALL"

    @staticmethod
    def _document_filter_sql(document_filter: str) -> tuple[str, list]:
        document_filter = str(document_filter or "ALL").upper()
        if document_filter == FACTURE_DOCUMENT_TYPE:
            return f"AND activity_document_type = '{FACTURE_DOCUMENT_TYPE}'", []
        if document_filter == CREDIT_CLIENT_DOCUMENT_TYPE:
            return f"AND activity_document_type = '{CREDIT_CLIENT_DOCUMENT_TYPE}'", []
        if document_filter == PRODUCT_VERSEMENT_DOCUMENT_TYPE:
            return (
                f"AND activity_document_type = '{VERSEMENT_DOCUMENT_TYPE}' "
                "AND versement_type = %s",
                [document_filter],
            )
        if document_filter == FREE_VERSEMENT_DOCUMENT_TYPE:
            return (
                f"AND ("
                f"(activity_document_type = '{VERSEMENT_DOCUMENT_TYPE}' AND versement_type = %s) "
                f"OR activity_document_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}'"
                f")",
                [document_filter],
            )
        if document_filter == VERSEMENT_DOCUMENT_TYPE:
            return f"AND activity_document_type = '{VERSEMENT_DOCUMENT_TYPE}'", []
        return f"AND activity_document_type <> '{CREDIT_CLIENT_DOCUMENT_TYPE}'", []

    def _fetch_free_versement_activity_rows(self, db, start_datetime: str, end_datetime: str,
                                            client_filter: str = "", limit: int = 50,
                                            offset: int = 0) -> list[dict]:
        client_clause = ""
        params = [start_datetime, end_datetime]
        if client_filter:
            client_clause = " AND COALESCE(c.name, 'Client') LIKE %s"
            params.append(f"%{client_filter}%")

        query = f"""
            SELECT
                cp.id,
                cp.id AS payment_id,
                cp.client_id,
                c.name AS client_name,
                c.phone AS phone,
                cp.payment_date AS payment_date,
                cp.payment_date AS sale_date,
                cp.payment_date AS activity_date,
                cp.amount AS amount,
                cp.amount AS total_amount,
                cp.amount AS final_amount,
                cp.amount AS paid_amount,
                cp.amount AS display_paid_amount,
                COALESCE(cp.used_amount, 0) AS used_amount,
                GREATEST(
                    0,
                    LEAST(
                        COALESCE(cp.remaining_amount, cp.amount),
                        cp.amount - COALESCE(cp.used_amount, 0)
                    )
                ) AS remaining_amount,
                0 AS remaining_weight,
                0 AS product_versement_count,
                0 AS period_versement_count,
                cp.payment_state,
                cp.payment_type,
                cp.document_type,
                cp.notes,
                cp.receipt_sequence,
                cp.receipt_number,
                cp.versement_operation_id,
                vo.operation_number,
                '{FREE_VERSEMENT_DOCUMENT_TYPE}' AS activity_document_type,
                1 AS is_payment_activity,
                1 AS is_free_versement_activity,
                2 AS activity_sort
            FROM ClientPayments cp
            LEFT JOIN Clients c ON cp.client_id = c.id
            LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
            WHERE cp.payment_date >= %s AND cp.payment_date <= %s
              AND cp.client_id IS NOT NULL
              AND cp.sale_id IS NULL
              AND cp.inventory_id IS NULL
              AND cp.payment_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
              AND (
                  cp.document_type = '{FREE_VERSEMENT_DOCUMENT_TYPE}'
                  OR cp.document_type IS NULL
                  OR cp.document_type = ''
              )
              AND COALESCE(cp.amount, 0) > 0
              AND UPPER(COALESCE(cp.payment_state, '')) NOT IN ('CANCELLED', 'CANCELED', 'ABANDONED')
              AND GREATEST(
                  0,
                  LEAST(
                      COALESCE(cp.remaining_amount, cp.amount),
                      cp.amount - COALESCE(cp.used_amount, 0)
                  )
              ) > 0.05
              {client_clause}
            ORDER BY cp.payment_date DESC, cp.id DESC
            LIMIT %s OFFSET %s
        """
        params.extend([limit, offset])

        try:
            with db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, tuple(params))
                rows = cursor.fetchall()
        except Exception as exc:
            logger.exception("Erreur chargement versements libres du jour: %s", exc)
            return []

        for row in rows:
            normalize_client_payment_number(row)
            row['is_payment_activity'] = True
            row['is_free_versement_activity'] = True
            row['activity_document_type'] = FREE_VERSEMENT_DOCUMENT_TYPE
            row['display_sale_date'] = row.get('activity_date') or row.get('sale_date')
            row['display_paid_amount'] = row.get('amount') or row.get('paid_amount') or 0
            row['has_product_versement'] = False
        return rows

    @staticmethod
    def _product_versement_filter_sql(alias: str = "cp") -> str:
        product_types = "', '".join(sorted(PRODUCT_VERSEMENT_PAYMENT_TYPES))
        credit_types = "', '".join(sorted(CREDIT_PAYMENT_TYPES))
        credit_docs = "', '".join(sorted(CREDIT_DOCUMENT_TYPES))
        return f"""
                  AND COALESCE({alias}.document_type, '') NOT IN ('{credit_docs}')
                  AND COALESCE({alias}.payment_type, '') NOT IN ('{credit_types}')
                  AND (
                      COALESCE({alias}.document_type, '') = '{PRODUCT_VERSEMENT_DOCUMENT_TYPE}'
                      OR COALESCE({alias}.payment_type, '') IN ('{product_types}')
                  )
        """

    @staticmethod
    def _activity_sort_key(row: dict):
        date_value = row.get('activity_date') or row.get('display_sale_date') or row.get('sale_date') or ""
        if hasattr(date_value, "timestamp"):
            timestamp = date_value.timestamp()
        else:
            timestamp = 0.0
            text = str(date_value or "").strip()
            if text:
                try:
                    timestamp = datetime.datetime.fromisoformat(text.replace("T", " ")).timestamp()
                except ValueError:
                    timestamp = 0.0
        try:
            row_id = int(row.get('id') or row.get('payment_id') or 0)
        except (TypeError, ValueError):
            row_id = 0
        try:
            activity_sort = int(row.get('activity_sort') or 0)
        except (TypeError, ValueError):
            activity_sort = 0
        return (timestamp, row_id, -activity_sort)

    @staticmethod
    def _normal_sale_activity_rows(rows):
        excluded_sources = {"LEGACY_CLIENT_CREDIT", "LEGACY_OPENING_BALANCE"}
        return [
            row for row in rows
            if str(row.get('source_type') or 'NORMAL').upper() not in excluded_sources
            and not DailySalesActions._is_removed_activity(row)
        ]

    @staticmethod
    def _is_removed_activity(row: dict) -> bool:
        status = str(
            row.get("document_status")
            or row.get("payment_status")
            or row.get("status")
            or row.get("payment_state")
            or ""
        ).strip().upper()
        if status in {"CANCELLED", "CANCELED", "ABANDONED"}:
            return True
        if DailySalesActions._is_free_versement_activity(row):
            return DailySalesActions._free_available_amount(row) <= 0.05
        document_type = str(row.get("activity_document_type") or row.get("document_type") or "").upper()
        if document_type == VERSEMENT_DOCUMENT_TYPE:
            try:
                paid_amount = float(row.get("paid_amount") or row.get("display_paid_amount") or 0)
            except (TypeError, ValueError):
                paid_amount = 0.0
            try:
                paid_weight = float(row.get("paid_weight") or 0)
            except (TypeError, ValueError):
                paid_weight = 0.0
            return paid_amount <= 0.05 and paid_weight <= 0.005
        return False

    @staticmethod
    def _is_free_versement_activity(row: dict) -> bool:
        if not row:
            return False
        document_type = str(row.get("activity_document_type") or row.get("document_type") or "").upper()
        versement_type = str(row.get("versement_type") or "").upper()
        payment_type = str(row.get("payment_type") or "").upper()
        return (
            bool(row.get("is_free_versement_activity"))
            or (document_type == VERSEMENT_DOCUMENT_TYPE and versement_type in FREE_VERSEMENT_ALIASES)
            or document_type in FREE_VERSEMENT_ALIASES
            or payment_type in FREE_VERSEMENT_ALIASES
        )

    @staticmethod
    def _free_available_amount(row: dict) -> float:
        explicit_balance_seen = False
        for key in ("available_amount", "remaining_amount"):
            if key not in row or row.get(key) in (None, ""):
                continue
            explicit_balance_seen = True
            try:
                value = float(row.get(key) or 0)
            except (TypeError, ValueError):
                value = 0.0
            if value > 0:
                return value
        if explicit_balance_seen and DailySalesActions._is_free_versement_activity(row):
            return 0.0
        try:
            total = float(row.get("amount") or row.get("total_amount") or row.get("paid_amount") or 0)
            used = float(row.get("used_amount") or 0)
            return max(0.0, total - used)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _is_free_versement_payment(payment: dict) -> bool:
        if not payment:
            return False

        def has_positive_id(value) -> bool:
            try:
                return int(value or 0) > 0
            except (TypeError, ValueError):
                return str(value or "").strip() not in {"", "0", "None", "none", "NULL", "null"}

        def positive_amount(value) -> bool:
            try:
                return float(value or 0) > 0.001
            except (TypeError, ValueError):
                return False

        document_type = str(payment.get("document_type") or "").upper()
        activity_document_type = str(payment.get("activity_document_type") or "").upper()
        payment_type = str(payment.get("payment_type") or "").upper()
        versement_type = str(payment.get("versement_type") or "").upper()
        if document_type in CREDIT_DOCUMENT_TYPES or payment_type in CREDIT_PAYMENT_TYPES:
            return False
        if (
            activity_document_type == PRODUCT_VERSEMENT_DOCUMENT_TYPE
            or document_type == PRODUCT_VERSEMENT_DOCUMENT_TYPE
            or payment_type in PRODUCT_VERSEMENT_PAYMENT_TYPES
        ):
            return False
        if has_positive_id(payment.get("sale_id")) or has_positive_id(payment.get("inventory_id")):
            return False
        if bool(payment.get("is_free_versement_activity")):
            return True
        if activity_document_type in FREE_VERSEMENT_ALIASES:
            return True
        if (
            document_type in FREE_VERSEMENT_ALIASES
            or payment_type in FREE_VERSEMENT_ALIASES
            or versement_type in FREE_VERSEMENT_ALIASES
        ):
            return True

        number = str(payment.get("receipt_number") or payment.get("operation_number") or "").upper()
        if number.startswith(("VL-", "VRS-")) and positive_amount(
            payment.get("amount")
            or payment.get("display_paid_amount")
            or payment.get("paid_amount")
            or payment.get("total_amount")
        ):
            return True
        if has_positive_id(payment.get("client_id")) and positive_amount(
            payment.get("amount")
            or payment.get("display_paid_amount")
            or payment.get("paid_amount")
            or payment.get("total_amount")
        ) and not document_type and not payment_type:
            return True
        return False

    @staticmethod
    def _is_product_versement_payment(payment: dict) -> bool:
        if not payment:
            return False
        document_type = str(payment.get("document_type") or "").upper()
        client_document_type = str(payment.get("client_document_type") or "").upper()
        payment_type = str(payment.get("payment_type") or "").upper()
        if document_type in CREDIT_DOCUMENT_TYPES or client_document_type in CREDIT_DOCUMENT_TYPES:
            return False
        if payment_type in CREDIT_PAYMENT_TYPES:
            return False
        if float(payment.get("amount") or 0) <= 0.001:
            return False
        if document_type == PRODUCT_VERSEMENT_DOCUMENT_TYPE:
            return True
        if client_document_type == PRODUCT_VERSEMENT_DOCUMENT_TYPE:
            return True
        if payment_type in PRODUCT_VERSEMENT_PAYMENT_TYPES:
            return True
        has_legacy_receipt = any(
            payment.get(key)
            for key in ("versement_operation_id", "operation_number", "receipt_number")
        )
        return has_legacy_receipt and not document_type and not payment_type

    @staticmethod
    def _product_versement_history(payments: list[dict]) -> list[dict]:
        return [
            dict(payment)
            for payment in (payments or [])
            if DailySalesActions._is_product_versement_payment(payment)
        ]

    @staticmethod
    def _sale_row_has_product_versement(sale: dict) -> bool:
        document_type = str(sale.get("activity_document_type") or sale.get("document_type") or "").upper()
        versement_type = str(sale.get("versement_type") or "").upper()
        if DailySalesActions._positive_id(sale.get("source_versement_id")):
            return True
        if document_type == VERSEMENT_DOCUMENT_TYPE and versement_type in {
            PRODUCT_VERSEMENT_DOCUMENT_TYPE,
        }:
            return True
        if bool(sale.get("is_payment_activity")) and versement_type in {
            PRODUCT_VERSEMENT_DOCUMENT_TYPE,
        }:
            return True
        for key in ("product_versement_count", "period_versement_count"):
            try:
                if int(sale.get(key) or 0) > 0:
                    return True
            except (TypeError, ValueError):
                continue
        return False

    def _build_action_buttons(self, sale: dict) -> QWidget:
        sale_id = sale['id']
        document_type = str(sale.get("activity_document_type") or sale.get("document_type") or FACTURE_DOCUMENT_TYPE).upper()
        versement_type = str(sale.get("versement_type") or "").upper()
        versement_id = self._printable_versement_id_from_row(sale)
        is_versement_document = document_type == VERSEMENT_DOCUMENT_TYPE
        is_credit_document = document_type == CREDIT_CLIENT_DOCUMENT_TYPE
        is_payment_activity = bool(sale.get("is_payment_activity")) or is_versement_document
        is_free_versement = self._is_free_versement_activity(sale)
        has_printable_versement = is_versement_document or bool(sale.get("source_versement_id"))
        has_product_versement = False if is_free_versement else self._sale_row_has_product_versement(sale)

        btn_widget = QWidget()
        bl = QHBoxLayout(btn_widget)
        bl.setContentsMargins(5, 5, 5, 5)
        bl.setSpacing(8)

        def make_btn(icon_name, color, tooltip, callback, enabled=True, permission_key=None):
            btn = QPushButton()
            if permission_key:
                btn.setProperty("permission_key", permission_key)
                btn.setProperty("permission_label", tooltip)
            allowed = self._has_ui_permission(permission_key)
            enabled = bool(enabled and allowed)
            btn.setIcon(qta.icon(icon_name, color="white"))
            btn.setFixedSize(38, 38)
            btn.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)
            if enabled:
                btn.setStyleSheet(f"background-color: {color}; border-radius: 8px;")
            else:
                btn.setStyleSheet("background-color: #bdc3c7; border-radius: 8px;")
            btn.setToolTip(tooltip)
            if permission_key and not allowed:
                btn.setToolTip(f"{tooltip}\nAcces refuse par les permissions.")
            btn.setEnabled(enabled)
            if enabled:
                btn.clicked.connect(lambda _checked=False, cb=callback: cb())
            return btn

        if is_versement_document:
            bl.addWidget(make_btn(
                "fa5s.list-ul",
                "#f39c12",
                "Details du versement et de ses paiements",
                lambda vid=versement_id: self.show_versement_history(vid),
                enabled=bool(versement_id),
                permission_key=PERM_VERSEMENT_VIEW,
            ))
            tooltip = "Imprimer Bon de Versement libre" if versement_type == FREE_VERSEMENT_DOCUMENT_TYPE else "Imprimer Bon de Versement"
            bl.addWidget(make_btn(
                "fa5s.file-invoice-dollar",
                "#16a085" if versement_type == FREE_VERSEMENT_DOCUMENT_TYPE else "#8e44ad",
                tooltip,
                lambda row=dict(sale): self._print_versement_action_receipt(row),
                enabled=has_printable_versement,
                permission_key=PERM_VERSEMENT_PRINT,
            ))
            bl.addWidget(make_btn(
                "fa5s.undo-alt",
                "#c0392b",
                "Annuler / corriger un paiement du versement",
                lambda vid=versement_id, row=dict(sale): self.show_versement_reversal_action(vid, row=row),
                enabled=bool(versement_id) and self._has_versement_reversal_action(),
                permission_key=PERM_VERSEMENT_REVERSE_PAYMENT,
            ))
            if versement_type == FREE_VERSEMENT_DOCUMENT_TYPE:
                bl.addWidget(make_btn(
                    "fa5s.undo",
                    "#e74c3c",
                    "Retirer / restituer ce versement libre",
                    lambda row=dict(sale): self.withdraw_free_versement(row),
                    enabled=self._free_available_amount(sale) > 0.05,
                    permission_key=PERM_VERSEMENT_WITHDRAW_FREE,
                ))
            return btn_widget

        bl.addWidget(make_btn(
            "fa5s.file-pdf",
            "#3498db",
            "Imprimer Facture (A4/A5)" if document_type == FACTURE_DOCUMENT_TYPE else "PDF facture disponible uniquement sur une facture",
            lambda: self.print_sale(sale_id, False),
            enabled=document_type == FACTURE_DOCUMENT_TYPE,
        ))
        bl.addWidget(make_btn(
            "fa5s.receipt",
            "#2c3e50",
            "Imprimer Facture (Thermique)" if document_type == FACTURE_DOCUMENT_TYPE else "Facture thermique disponible uniquement sur une facture",
            lambda: self.print_sale(sale_id, True),
            enabled=document_type == FACTURE_DOCUMENT_TYPE,
        ))
        if is_credit_document:
            bl.addWidget(make_btn(
                "fa5s.list-ul",
                "#f39c12",
                "Details du credit client",
                lambda: self.show_payment_history(sale_id),
                enabled=bool(sale_id),
            ))
            return btn_widget
        if is_free_versement:
            client_id = sale.get("client_id")
            bl.addWidget(make_btn(
                "fa5s.list-ul",
                "#f39c12",
                "Details des versements libres du client",
                lambda cid=client_id: self.show_free_versement_history(cid),
                enabled=bool(client_id),
                permission_key=PERM_VERSEMENT_VIEW,
            ))
            bl.addWidget(make_btn(
                "fa5s.file-invoice-dollar",
                "#16a085",
                "Imprimer Bon de Versement libre",
                lambda row=dict(sale): self.print_free_versement_receipt(row),
                permission_key=PERM_VERSEMENT_PRINT,
            ))
            bl.addWidget(make_btn(
                "fa5s.undo",
                "#e74c3c",
                "Retirer / restituer ce versement libre",
                lambda row=dict(sale): self.withdraw_free_versement(row),
                enabled=self._free_available_amount(sale) > 0.05,
                permission_key=PERM_VERSEMENT_WITHDRAW_FREE,
            ))
            return btn_widget
        product_versement_callback = (
            (lambda row=dict(sale): self._print_versement_action_receipt(row))
            if versement_id
            else (lambda sid=sale_id: self.print_versement_receipt(sid))
        )
        bl.addWidget(make_btn(
            "fa5s.list-ul",
            "#f39c12",
            "Détails des Versements",
            lambda: self.show_payment_history(sale_id),
            permission_key=PERM_VERSEMENT_VIEW,
        ))
        bl.addWidget(make_btn(
            "fa5s.file-invoice-dollar",
            "#8e44ad",
            "Imprimer Bon de Versement produit" if has_product_versement else "Aucun versement produit a imprimer",
            product_versement_callback,
            enabled=has_product_versement,
            permission_key=PERM_VERSEMENT_PRINT,
        ))
        bl.addWidget(make_btn("fa5s.undo", "#e74c3c", "Annuler la vente", lambda: self.retour_sale(sale_id)))
        
        return btn_widget

    def _on_row_double_clicked(self, row: int, col: int):
        if col == 9: return
        item = self.table.item(row, 0)
        if item:
            document_type = str(item.data(Qt.UserRole + 1) or "").upper()
            if document_type == VERSEMENT_DOCUMENT_TYPE:
                versement_id = item.data(Qt.UserRole + 3)
                if versement_id:
                    self.show_versement_history(versement_id)
                return
            if document_type == FREE_VERSEMENT_DOCUMENT_TYPE:
                client_id = item.data(Qt.UserRole + 2)
                if client_id:
                    self.show_free_versement_history(client_id)
                return
            sale_id = item.data(Qt.UserRole)
            if sale_id:
                self._show_sale_details(sale_id)

    def _show_sale_details(self, sale_id: int):
        details = self.manager.sales.get_sale_details(sale_id)
        if details:
            SaleDetailsDialog(self.manager, details, self).exec()

    def show_payment_history(self, sale_id: int):
        if not self._has_ui_permission(PERM_VERSEMENT_VIEW):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de consulter les details des versements.")
            return
        PaymentHistoryDialog(sale_id, self.manager, parent=self).exec()

    def show_versement_history(self, versement_id: int):
        if not self._has_ui_permission(PERM_VERSEMENT_VIEW):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de consulter les details des versements.")
            return
        PaymentHistoryDialog(None, self.manager, parent=self, versement_id=versement_id).exec()

    def show_free_versement_history(self, client_id: int | None):
        if not self._has_ui_permission(PERM_VERSEMENT_VIEW):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de consulter les details des versements.")
            return
        if not client_id:
            QMessageBox.information(self, "Versement libre", "Aucun client lie a ce versement libre.")
            return
        PaymentHistoryDialog(None, self.manager, parent=self, client_id=client_id).exec()

    def _configured_pdf_printer_name(self) -> str:
        try:
            _, pdf_cfg = PdfHelper.load_pdf_config()
        except Exception:
            return ""
        return str((pdf_cfg or {}).get("printer_name") or "").strip()

    def _direct_pdf_print_enabled(self) -> bool:
        button = getattr(self, "btn_direct_pdf_print", None)
        return bool(button and button.isChecked())

    def toggle_pdf_direct_print(self, checked: bool):
        if not checked:
            return
        printer_name = self._configured_pdf_printer_name()
        if printer_name:
            self.btn_direct_pdf_print.setToolTip(f"Les documents PDF seront envoyes vers: {printer_name}")
            return
        QMessageBox.warning(
            self,
            "Imprimante PDF",
            "Aucune imprimante PDF n'est configuree. Choisissez une imprimante dans Reglages > PDF.",
        )
        self.btn_direct_pdf_print.setChecked(False)

    def _direct_pdf_printer_name_for_print(self) -> str:
        if not self._direct_pdf_print_enabled():
            return ""
        printer_name = self._configured_pdf_printer_name()
        if printer_name:
            return printer_name
        QMessageBox.warning(
            self,
            "Imprimante PDF",
            "Aucune imprimante PDF n'est configuree. Le document sera extrait en PDF normal.",
        )
        button = getattr(self, "btn_direct_pdf_print", None)
        if button is not None:
            button.setChecked(False)
        return ""

    @staticmethod
    def _open_pdf_after_generation(pdf_path: str, direct_printer_name: str = "") -> None:
        if pdf_path and os.path.exists(pdf_path) and not str(direct_printer_name or "").strip():
            QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))

    def print_sale(self, sale_id: int, is_thermal: bool = False):
        details = self.manager.sales.get_sale_details(sale_id)
        if not details: return

        dialog = InvoiceItemsDialog(details, self.manager, self)
        if dialog.exec() != QDialog.Accepted: return

        modified_items = dialog.get_modified_items()
        show_history = dialog.should_show_history()
        printable_history = dialog.get_printable_payment_history() if show_history else []

        # 🔴 التصحيح الجذري هنا: سحب البيانات والمجاميع مباشرة بدلاً من إعادة الحساب المعرض للخطأ
        global_brut = float(details.get('total_amount', details.get('total_brut', 0)))
        global_net = float(details.get('final_amount', details.get('net_to_pay', global_brut)))
        paid = float(details.get('paid_amount', details.get('paid', 0)))
        client_name = details.get('client_name') or 'Passager'
        facture_number = str(details.get('facture_number') or details.get('document_number') or '').strip()
        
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
        printed_at = datetime.datetime.now()

        if not is_thermal:
            direct_printer_name = self._direct_pdf_printer_name_for_print()
            generate_invoice_pdf(
                sale_id, client_name, items,
                total_brut=global_brut, discount=global_brut - global_net, net=global_net,
                paid=paid, remainder=remainder, show_discount=show_disc and (global_brut > global_net),
                payments_history=printable_history,
                exact_paid_weight=total_paid_weight,
                facture_number=facture_number,
                printed_at=printed_at,
                direct_printer_name=direct_printer_name,
                open_pdf=not bool(direct_printer_name),
            )
        else:
            from ui.tools.print_functions import print_thermal_facture
            
            amount_in_words = str(details.get('amount_in_words', ''))
            if not amount_in_words:
                amount_in_words = "..........................................................."
                
            thermal_data = {
                'sale_id': sale_id,
                'facture_number': facture_number,
                'date': details.get('sale_date', ''),
                'printed_at': printed_at,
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
                'payments_history': printable_history,
                'show_discount': show_disc and (global_brut > global_net),
                'currency': 'DA',
                'amount_in_words': amount_in_words
            }

            try:
                print_thermal_facture(thermal_data)
            except Exception as e:
                QMessageBox.critical(self, "Erreur d'impression", str(e))

    def print_versement_document_receipt(self, versement_id: int):
        if not self._has_ui_permission(PERM_VERSEMENT_PRINT):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'imprimer un Bon de Versement.")
            return
        row = dict(versement_id) if isinstance(versement_id, dict) else None
        if row is not None:
            versement_id = self._printable_versement_id_from_row(row)
        else:
            row = None
        try:
            versement_id = int(versement_id or 0)
        except (TypeError, ValueError):
            versement_id = 0
        if versement_id <= 0:
            if row:
                if self._is_free_versement_payment(row):
                    self.print_free_versement_receipt(row)
                    return
                sale_id = self._positive_id(row.get("sale_id") or row.get("linked_sale_id"))
                if not sale_id and str(row.get("activity_document_type") or "").upper() == PRODUCT_VERSEMENT_DOCUMENT_TYPE:
                    sale_id = self._positive_id(row.get("id") or row.get("source_id"))
                if sale_id:
                    self.print_versement_receipt(sale_id)
                    return
            self._log_versement_event(
                "warning",
                "Daily sales Bon de Versement blocked: no printable versement id",
                row,
                resolved_versement_id=versement_id,
            )
            QMessageBox.information(self, "Bon de Versement", "Aucun versement imprimable n'est lie a cette ligne.")
            return

        details = self.manager.sales.get_versement_details(versement_id)
        if not details:
            if row and self._is_free_versement_payment(row):
                self._log_versement_event(
                    "warning",
                    "Daily sales versement id not found; using free row PDF fallback",
                    row,
                    resolved_versement_id=versement_id,
                )
                self.print_free_versement_receipt(row)
                return
            if row:
                sale_id = self._positive_id(row.get("sale_id") or row.get("linked_sale_id"))
                if sale_id:
                    self._log_versement_event(
                        "warning",
                        "Daily sales versement id not found; using sale PDF fallback",
                        row,
                        resolved_versement_id=versement_id,
                        fallback_sale_id=sale_id,
                    )
                    self.print_versement_receipt(sale_id)
                    return
            self._log_versement_event(
                "warning",
                "Daily sales Bon de Versement blocked: versement details not found",
                row,
                resolved_versement_id=versement_id,
            )
            QMessageBox.information(self, "Bon de Versement", "Versement introuvable.")
            return

        self._merge_facture_reference_from_row(details, row, versement_id)
        versement_type = str(details.get("versement_type") or "").upper()
        if versement_type == FREE_VERSEMENT_DOCUMENT_TYPE:
            self._print_top_level_free_versement(details)
        else:
            self._print_top_level_product_versement(details)

    def _versement_payments_for_pdf(self, details: dict) -> list[dict]:
        versement_number = self._top_level_versement_number(details)
        versement_type = str(details.get("versement_type") or PRODUCT_VERSEMENT_DOCUMENT_TYPE).upper()
        payments = []
        for payment in details.get("payments_history", []) or []:
            row = dict(payment)
            row["operation_number"] = versement_number
            row["receipt_number"] = versement_number
            row["document_type"] = versement_type
            row["payment_type"] = versement_type
            row["amount"] = float(row.get("amount_base") or row.get("amount") or 0)
            row["purchased_weight"] = float(row.get("paid_weight") or row.get("purchased_weight") or 0)
            payments.append(row)
        if not payments:
            payments.append({
                "id": details.get("id"),
                "operation_number": versement_number,
                "receipt_number": versement_number,
                "document_type": versement_type,
                "payment_type": versement_type,
                "amount": float(details.get("paid_amount") or 0),
                "purchased_weight": float(details.get("paid_weight") or 0),
                "payment_date": details.get("opened_at"),
                "notes": details.get("notes") or "",
            })
        return payments

    @staticmethod
    def _versement_item_pdf_amounts(item: dict) -> tuple[float, float, float]:
        total_amount = float(item.get("total_amount") or item.get("cart_line_total") or 0)
        total_weight = float(item.get("total_weight") or item.get("cart_sold_weight") or 0)
        paid_weight = float(item.get("paid_weight") or item.get("item_paid_weight") or 0)

        paid_amount_value = (
            item.get("item_paid_amount")
            if item.get("item_paid_amount") is not None
            else item.get("allocated_payment")
        )
        if paid_amount_value is None and total_weight > 0:
            paid_amount = total_amount * min(max(paid_weight, 0.0), total_weight) / total_weight
        else:
            paid_amount = float(paid_amount_value or 0)
        paid_amount = min(max(paid_amount, 0.0), total_amount) if total_amount > 0 else max(paid_amount, 0.0)

        remaining_amount_value = (
            item.get("item_remaining_amount")
            if item.get("item_remaining_amount") is not None
            else item.get("remaining_amount")
        )
        if remaining_amount_value is None:
            remaining_amount = max(0.0, total_amount - paid_amount)
        else:
            remaining_amount = max(0.0, float(remaining_amount_value or 0))

        remaining_weight_value = (
            item.get("item_remaining_weight")
            if item.get("item_remaining_weight") is not None
            else item.get("remaining_weight")
        )
        if remaining_weight_value is None:
            remaining_weight = max(0.0, total_weight - paid_weight)
        else:
            remaining_weight = max(0.0, float(remaining_weight_value or 0))

        return paid_amount, remaining_amount, remaining_weight

    def _print_top_level_product_versement(self, details: dict):
        client_name = details.get("client_name") or "Passager"
        items_for_pdf = []
        total_quantity = 0.0
        for item in details.get("items", []) or []:
            total_weight = float(item.get("total_weight") or 0)
            paid_weight = float(item.get("paid_weight") or 0)
            total_amount = float(item.get("total_amount") or 0)
            paid_amount, remaining_amount, remaining_weight = self._versement_item_pdf_amounts(item)
            item_kind = str(item.get("item_kind") or "").upper()
            is_weight = total_weight > 0 or item_kind == "WEIGHT"
            items_for_pdf.append({
                "name": item.get("description") or item.get("item_name") or "Article",
                "barcode": item.get("item_barcode") or item.get("barcode"),
                "inventory_id": item.get("inventory_id"),
                "item_type": "WEIGHT" if is_weight else "QTY",
                "cart_sold_weight": total_weight,
                "cart_sold_qty": 1,
                "cart_line_total": total_amount,
                "allocated_payment": paid_amount,
                "item_paid_amount": paid_amount,
                "item_paid_weight": paid_weight,
                "item_remaining_amount": remaining_amount,
                "item_remaining_weight": remaining_weight,
                "status": item.get("status"),
            })
            if not is_weight:
                total_quantity += 1

        data = {
            "customer_name": client_name,
            "sale_id": self._positive_id(details.get("linked_sale_id") or details.get("sale_id")),
            "facture_number": str(details.get("facture_number") or "").strip(),
            "items": items_for_pdf,
            "total_price": float(details.get("total_amount") or 0),
            "total_weight": float(details.get("total_weight") or 0),
            "total_quantity": total_quantity,
            "total_paid": float(details.get("paid_amount") or 0),
            "remaining_amount": float(details.get("remaining_amount") or 0),
            "remaining_weight": float(details.get("remaining_weight") or 0),
            "remaining_quantity": 0,
            "versements": self._versement_payments_for_pdf(details),
            "exact_paid_weight": float(details.get("paid_weight") or 0),
        }

        global_cfg, _ = PdfHelper.load_pdf_config()
        invoice_dir = global_cfg.get("invoice_path", "./factures")
        safe_client = re.sub(r'[\\/*?:"<>|]', "", str(client_name or "")).strip() or "Client"
        client_dir = os.path.join(invoice_dir, safe_client)
        os.makedirs(client_dir, exist_ok=True)
        out_path = os.path.abspath(os.path.join(client_dir, build_product_versement_filename(data)))
        try:
            direct_printer_name = self._direct_pdf_printer_name_for_print()
            pdf_path = ReceiptGenerator.generate_product_versement_receipt(
                data,
                out_path,
                direct_printer_name=direct_printer_name,
            )
            self._open_pdf_after_generation(pdf_path, direct_printer_name)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la génération du reçu :\n{e}")

    def _print_top_level_free_versement(self, details: dict):
        client_name = details.get("client_name") or "Client"
        amount = float(details.get("total_amount") or details.get("paid_amount") or 0)
        used_amount = float(details.get("used_amount") or 0)
        available_amount = float(details.get("available_amount") or max(0.0, amount - used_amount))
        payment = {
            "id": details.get("id"),
            "operation_number": self._top_level_versement_number(details),
            "receipt_number": self._top_level_versement_number(details),
            "document_type": FREE_VERSEMENT_DOCUMENT_TYPE,
            "payment_type": FREE_VERSEMENT_DOCUMENT_TYPE,
            "amount": amount,
            "used_amount": used_amount,
            "remaining_amount": available_amount,
            "payment_date": details.get("opened_at") or datetime.datetime.now(),
            "notes": details.get("notes") or "",
        }
        data = {
            "customer_name": client_name,
            "phone": details.get("client_phone") or details.get("phone") or "",
            "versements": [payment],
        }

        global_cfg, _ = PdfHelper.load_pdf_config()
        invoice_dir = global_cfg.get("invoice_path", "./factures")
        safe_client = re.sub(r'[\\/*?:"<>|]', "", str(client_name or "")).strip() or "Client"
        client_dir = os.path.join(invoice_dir, safe_client)
        os.makedirs(client_dir, exist_ok=True)
        out_path = os.path.abspath(os.path.join(
            client_dir,
            build_free_versement_filename(data, datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')),
        ))
        try:
            direct_printer_name = self._direct_pdf_printer_name_for_print()
            pdf_path = ReceiptGenerator.generate_global_versement_receipt(
                data,
                out_path,
                direct_printer_name=direct_printer_name,
            )
            self._open_pdf_after_generation(pdf_path, direct_printer_name)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la génération du reçu :\n{e}")

    def print_versement_receipt(self, sale_id: int):
        if not self._has_ui_permission(PERM_VERSEMENT_PRINT):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'imprimer un Bon de Versement.")
            return
        details = self.manager.sales.get_sale_details(sale_id)
        if not details: return
        source_versement_id = self._positive_id(details.get("source_versement_id"))
        if source_versement_id:
            self.print_versement_document_receipt(source_versement_id)
            return

        product_versements = self._product_versement_history(details.get('payments_history', []))
        if not product_versements:
            QMessageBox.information(
                self,
                "Bon de Versement",
                "Aucun versement produit reel n'est lie a cette facture.",
            )
            return

        total_paid_weight = sum(float(item.get('item_paid_weight') or 0) for item in details.get('items', []))
        real_total_weight = sum(float(item.get('sold_weight') or item.get('weight') or 0) for item in details.get('items', []))

        items_for_pdf = []
        total_quantity = 0.0
        for item in details.get('items', []):
            new_item = dict(item)
            sold_weight = float(item.get('sold_weight') or item.get('weight') or 0)
            sold_qty = float(item.get('sold_qty') or item.get('sold_quantity') or item.get('quantity') or 1)
            new_item['item_type'] = 'WEIGHT' if sold_weight > 0 else 'QTY'
            new_item['cart_sold_weight'] = sold_weight
            new_item['cart_sold_qty'] = sold_qty
            new_item['cart_line_total'] = float(item.get('sold_price') or item.get('cart_line_total') or 0)
            new_item['allocated_payment'] = float(item.get('allocated_payment') or 0)
            new_item['item_paid_weight'] = float(item.get('item_paid_weight') or 0)
            items_for_pdf.append(new_item)
            if sold_weight <= 0:
                total_quantity += sold_qty

        client_name = details.get('client_name') or 'Passager'
        paid_amount = float(details.get('paid_amount') or 0)
        total_price = float(details.get('final_amount') or details.get('total_amount') or 0)
        remaining_amount = float(details.get('remaining_amount') or max(0.0, total_price - paid_amount))
        remaining_weight = float(details.get('remaining_weight') or max(0.0, real_total_weight - total_paid_weight))
        data = {
            'customer_name': client_name, 'sale_id': sale_id, 'items': items_for_pdf,
            'facture_number': details.get('facture_number') or '',
            'total_price': total_price, 'total_weight': real_total_weight,
            'total_quantity': total_quantity,
            'total_paid': paid_amount,
            'remaining_amount': remaining_amount,
            'remaining_weight': remaining_weight,
            'remaining_quantity': details.get('remaining_quantity') or 0,
            'versements': product_versements,
            'exact_paid_weight': total_paid_weight,
        }

        global_cfg, _ = PdfHelper.load_pdf_config()
        invoice_dir = global_cfg.get("invoice_path", "./factures")
        safe_client = client_name.replace('/', '_').replace('\\', '_')
        client_dir = os.path.join(invoice_dir, safe_client)
        os.makedirs(client_dir, exist_ok=True)
        out_path = os.path.abspath(
            os.path.join(client_dir, build_product_versement_filename(data))
        )

        try:
            direct_printer_name = self._direct_pdf_printer_name_for_print()
            pdf_path = ReceiptGenerator.generate_product_versement_receipt(
                data,
                out_path,
                direct_printer_name=direct_printer_name,
            )
            self._open_pdf_after_generation(pdf_path, direct_printer_name)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la génération du reçu :\n{e}")

    def print_free_versement_receipt(self, payment_row: dict):
        if not self._has_ui_permission(PERM_VERSEMENT_PRINT):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission d'imprimer un Bon de Versement.")
            return
        payment = dict(payment_row or {})
        if not self._is_free_versement_payment(payment):
            versement_type = str(payment.get("versement_type") or "").upper()
            versement_id = self._printable_versement_id_from_row(payment)
            if versement_id and versement_type in FREE_VERSEMENT_ALIASES:
                self.print_versement_document_receipt(versement_id)
                return
            sale_id = None
            for candidate in (
                payment.get('sale_id'),
                payment.get('id') if str(payment.get('activity_document_type') or '').upper() == PRODUCT_VERSEMENT_DOCUMENT_TYPE else None,
            ):
                try:
                    candidate_id = int(candidate or 0)
                except (TypeError, ValueError):
                    candidate_id = 0
                if candidate_id > 0:
                    sale_id = candidate_id
                    break
            if sale_id:
                self.print_versement_receipt(sale_id)
                return

            self._log_versement_event(
                "warning",
                "Daily sales free versement print blocked: row is not recognized as printable",
                payment,
            )
            QMessageBox.information(
                self,
                "Bon de Versement",
                "Aucun Bon de Versement libre imprimable n'est lie a cette ligne.",
            )
            return

        amount = float(
            payment.get('amount')
            or payment.get('display_paid_amount')
            or payment.get('paid_amount')
            or payment.get('total_amount')
            or 0
        )
        used_amount = float(payment.get('used_amount') or 0)
        remaining_amount = payment.get('remaining_amount')
        if remaining_amount in (None, ""):
            remaining_amount = max(0.0, amount - used_amount)
        payment['amount'] = amount
        payment['used_amount'] = used_amount
        payment['remaining_amount'] = max(0.0, float(remaining_amount or 0))
        payment.setdefault('document_type', FREE_VERSEMENT_DOCUMENT_TYPE)
        payment.setdefault('payment_type', FREE_VERSEMENT_DOCUMENT_TYPE)
        payment['payment_date'] = (
            payment.get('payment_date')
            or payment.get('activity_date')
            or payment.get('sale_date')
            or datetime.datetime.now()
        )

        client_name = payment.get('client_name') or 'Client'
        data = {
            'customer_name': client_name,
            'phone': payment.get('phone') or '',
            'versements': [payment],
        }

        global_cfg, _ = PdfHelper.load_pdf_config()
        invoice_dir = global_cfg.get("invoice_path", "./factures")
        safe_client = re.sub(r'[\\/*?:"<>|]', "", str(client_name or "")).strip() or "Client"
        client_dir = os.path.join(invoice_dir, safe_client)
        os.makedirs(client_dir, exist_ok=True)
        out_path = os.path.abspath(os.path.join(
            client_dir,
            build_free_versement_filename(
                data,
                datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S'),
            ),
        ))

        try:
            direct_printer_name = self._direct_pdf_printer_name_for_print()
            pdf_path = ReceiptGenerator.generate_global_versement_receipt(
                data,
                out_path,
                direct_printer_name=direct_printer_name,
            )
            self._open_pdf_after_generation(pdf_path, direct_printer_name)
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la génération du reçu :\n{e}")

    def withdraw_free_versement(self, payment_row: dict):
        if not self._has_ui_permission(PERM_VERSEMENT_WITHDRAW_FREE):
            QMessageBox.warning(self, "Permissions", "Vous n'avez pas la permission de retirer un versement libre.")
            return
        payment = dict(payment_row or {})
        client_id = payment.get('client_id')
        top_level_free_versement_id = self._top_level_free_versement_id_from_row(payment)
        remaining_amount = self._free_available_amount(payment)
        self._log_versement_event(
            "info",
            "Daily sales free versement withdrawal requested",
            payment,
            top_level_free_versement_id=top_level_free_versement_id,
            remaining_amount=remaining_amount,
            has_client_id=bool(client_id),
        )
        if not client_id or remaining_amount <= 0.05:
            QMessageBox.information(self, "Retrait", "Aucun solde libre disponible pour ce versement.")
            return

        if top_level_free_versement_id:
            reply = QMessageBox.question(
                self,
                "Retrait versement libre",
                f"Retirer le solde disponible de ce versement libre ({remaining_amount:,.2f} DA) ?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
            withdrawal_id = self.manager.client_payments.withdraw_deposits(
                client_id=client_id,
                selected_deposits=[{
                    "id": top_level_free_versement_id,
                    "client_versement_id": top_level_free_versement_id,
                    "source_kind": "CLIENT_VERSEMENT",
                    "document_type": VERSEMENT_DOCUMENT_TYPE,
                    "versement_type": FREE_VERSEMENT_DOCUMENT_TYPE,
                    "remaining_amount": remaining_amount,
                }],
                amount=remaining_amount,
                user_id=active_user_id.get(),
                notes="Retrait / abandon depuis le registre des ventes",
            )
            if not withdrawal_id:
                self._log_versement_event(
                    "warning",
                    "Daily sales top-level free versement withdrawal rejected",
                    payment,
                    top_level_free_versement_id=top_level_free_versement_id,
                    remaining_amount=remaining_amount,
                )
                QMessageBox.warning(self, "Retrait", "Impossible de retirer ce versement libre.")
                return
            QMessageBox.information(self, "Retrait", "Versement libre retire avec succes.")
            self.load_sales(reset=False)
            return

        locations, currencies = [], []
        try:
            if hasattr(self.manager, 'treasury'):
                locations = self.manager.treasury.get_all_locations(only_active=True) or []
            if hasattr(self.manager, 'currencies'):
                currencies = self.manager.currencies.get_all_currencies() or []
        except Exception:
            locations, currencies = [], []
        if not currencies:
            currencies = [{'id': 1, 'code': 'DZD'}]
        currencies = sorted(
            currencies,
            key=lambda curr: 0 if str(curr.get('code') or '').upper() == 'DZD' else 1,
        )

        selected_deposit = dict(payment)
        selected_deposit['remaining_amount'] = remaining_amount
        selected_deposit['payment_type'] = FREE_VERSEMENT_DOCUMENT_TYPE
        selected_deposit['document_type'] = FREE_VERSEMENT_DOCUMENT_TYPE

        dialog = TransactionDialog(
            'WITHDRAWAL',
            locations,
            currencies,
            available_deposits=[selected_deposit],
            parent=self,
        )
        if dialog.exec() != QDialog.Accepted:
            return

        data = dialog.get_data()
        if data.get('amount', 0) <= 0 or not data.get('selected_deposits'):
            QMessageBox.warning(self, "Retrait", "Montant invalide ou aucun versement selectionne.")
            return

        cash_transaction = None
        if data.get('apply_caisse') and data.get('location_id'):
            cash_transaction = {
                'location_id': data.get('location_id'),
                'currency_id': data.get('currency_id') or 1,
                'description': f"Restitution Versement libre | {data.get('notes') or ''}".strip(" |"),
            }

        withdrawal_id = self.manager.client_payments.withdraw_deposits(
            client_id=client_id,
            selected_deposits=data['selected_deposits'],
            amount=data['amount'],
            user_id=active_user_id.get(),
            notes=data.get('notes') or '',
            cash_transaction=cash_transaction,
        )
        if not withdrawal_id:
            self._log_versement_event(
                "warning",
                "Daily sales legacy free versement withdrawal rejected",
                payment,
                selected_count=len(data.get('selected_deposits') or []),
                requested_amount=data.get('amount'),
                cash_transaction=cash_transaction,
            )
            QMessageBox.warning(self, "Retrait", "Impossible d'enregistrer le retrait du versement libre.")
            return

        QMessageBox.information(self, "Retrait", "Versement libre retire avec succes.")
        self.load_sales(reset=False)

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
