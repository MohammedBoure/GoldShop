r"""
database\sales_manager\__init__.py
----------------
الواجهة الرئيسية لإدارة المبيعات — Facade يجمع:
  ┌─ SaleWriter           → إنشاء / حذف / تصحيح الفواتير
  ├─ SalePaymentProcessor → معالجة الدفعات والأقساط
  └─ SaleReader           → استعلامات القراءة

جميع الملفات الأخرى تستورد SalesManager بنفس الطريقة القديمة:
    from database.sales_manager import SalesManager   ✅ يعمل
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime

from .sale_writer            import SaleWriter
from .sale_payment_processor import SalePaymentProcessor
from .sale_reader            import SaleReader

logger = logging.getLogger("JEWELLERY_SYS")


class SalesManager:
    """
    Facade — يُفوّض كل عملية إلى الكلاس المتخصص المناسب.
    واجهته العامة مطابقة تماماً للكلاس القديم.
    """

    def __init__(self, db_instance):
        self.db       = db_instance
        self._writer  = SaleWriter(db_instance)
        self._payment = SalePaymentProcessor(db_instance)
        self._reader  = SaleReader(db_instance)

    # ── إنشاء / حذف / تصحيح ──────────────────────────────────────
    def create_sale_transaction(self, client_id, items, discount, paid_amount):
        return self._writer.create_sale_transaction(client_id, items, discount, paid_amount)

    def create_facture_from_versement(self, versement_id: int, user_id: int = None):
        return self._writer.create_facture_from_versement(versement_id, user_id=user_id)

    def delete_sale(self, sale_id: int) -> bool:
        return self._writer.delete_sale(sale_id)

    def force_correct_sale_and_item(self, sale_id: int, new_data: dict) -> bool:
        return self._writer.force_correct_sale_and_item(sale_id, new_data)

    # ── الدفعات ───────────────────────────────────────────────────
    def add_payment(self, sale_id: int, amount: float,
                    current_gold_rate: float = None, notes: str = "",
                    cash_transaction: Optional[Dict] = None,
                    user_id: Optional[int] = None) -> bool:
        if cash_transaction is None and user_id is None:
            return self._payment.add_payment(sale_id, amount, current_gold_rate, notes)
        return self._payment.add_payment(
            sale_id,
            amount,
            current_gold_rate,
            notes,
            cash_transaction=cash_transaction,
            user_id=user_id,
        )

    def process_installment_payment(self, client_id: int, total_paid: float,
                                    allocations: list, session_id: int,
                                    user_id: int = 1, current_gold_rate: float = 0.0) -> bool:
        return self._payment.process_installment_payment(
            client_id, total_paid, allocations, session_id, user_id, current_gold_rate)

    def process_reserved_item_payment(self, client_id: int, inventory_id: int,
                                      old_sale_id: int, amount_paid: float,
                                      applied_discount: float, paid_weight: float,
                                      metal_rate: float, user_id: int,
                                      item_name: str,
                                      source_payment_id: int = None,
                                      metal_purity_at_payment: float = 0.0,
                                      source_amount_to_use: float = None) -> bool:
        if source_amount_to_use is None:
            return self._payment.process_reserved_item_payment(
                client_id, inventory_id, old_sale_id, amount_paid,
                applied_discount, paid_weight, metal_rate, user_id, item_name,
                source_payment_id, metal_purity_at_payment)
        return self._payment.process_reserved_item_payment(
            client_id, inventory_id, old_sale_id, amount_paid,
            applied_discount, paid_weight, metal_rate, user_id, item_name,
            source_payment_id, metal_purity_at_payment, source_amount_to_use)

    def recalculate_sale_status(self, sale_id: int) -> bool:
        return self._payment.recalculate_sale_status(sale_id)

    def add_versement_payment(self, versement_id: int, amount: float,
                              paid_weight: float = 0.0, current_gold_rate: float = None,
                              notes: str = "", cash_transaction: Optional[Dict] = None,
                              user_id: Optional[int] = None,
                              source_free_versement_id: Optional[int] = None):
        return self._payment.add_versement_payment(
            versement_id,
            amount,
            paid_weight=paid_weight,
            current_gold_rate=current_gold_rate,
            notes=notes,
            cash_transaction=cash_transaction,
            user_id=user_id,
            source_free_versement_id=source_free_versement_id,
        )

    # ── القراءة ───────────────────────────────────────────────────
    def get_all_sales(self, start_date=None, end_date=None) -> list:
        return self._reader.get_all_sales(start_date, end_date)

    def get_sales_history(self) -> list:
        return self._reader.get_sales_history()

    def get_sale_details(self, sale_id: int) -> dict:
        return self._reader.get_sale_details(sale_id)

    def get_versement_details(self, versement_id: int) -> dict:
        return self._reader.get_versement_details(versement_id)

    def get_client_versements(self, client_id: int, versement_type: str = None,
                              status: str = None) -> list:
        return self._reader.get_client_versements(client_id, versement_type, status)

    def get_unpaid_items_for_client(self, client_id: int) -> list:
        return self._reader.get_unpaid_items_for_client(client_id)

    def get_excel_style_transactions(self, search_text="") -> list:
        return self._reader.get_excel_style_transactions(search_text)

    def get_excel_style_transactions_paginated(self, search_text="", debt_status="ALL", payment_type="ALL", start_date=None, end_date=None, limit: int = 50, offset: int = 0, source_filter="ALL") -> list:
        """تمرير البيانات والفلاتر إلى SaleReader"""
        return self._reader.get_excel_style_transactions_paginated(
            search_text=search_text,
            debt_status=debt_status,
            payment_type=payment_type,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
            source_filter=source_filter,
        )
