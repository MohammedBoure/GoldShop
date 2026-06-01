"""Supplier operation draft and posting workflows."""

from __future__ import annotations

import logging
from typing import Dict, Iterable, List, Optional, Tuple

from ..inventory_manager import InventoryManager
from ..supplier_security import SUPPLIER_OPERATION_CREATE, SUPPLIER_PAYMENT_POST
from .base import _package_module


class SupplierOperationWorkflowMixin:
    def create_draft_operation(
        self,
        supplier_id: int,
        supplier_account_id: int,
        operation_type: str,
        lines: Iterable[Dict],
        user_id: int,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
    ) -> OperationResult:
        conn = None
        try:
            source_lines = self._validate_request(operation_type, user_id, lines)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                account = self._load_account(cursor, supplier_id, supplier_account_id)
                prepared = [self._prepare_line(line, account, operation_type) for line in source_lines]
                operation_id = self._insert_operation(
                    cursor, supplier_id, supplier_account_id, operation_type, "DRAFT",
                    user_id, operation_date, description, source_kind, legacy_batch_id,
                )
                for line in prepared:
                    self._insert_line(cursor, operation_id, line)
                _package_module().insert_supplier_audit(
                    cursor,
                    user_id,
                    "[CREATE] SUPPLIER_OPERATION_DRAFT",
                    {
                        "supplier_id": supplier_id,
                        "supplier_account_id": supplier_account_id,
                        "operation_id": operation_id,
                        "operation_type": operation_type,
                    },
                )
                conn.commit()
                return True, "Supplier draft created.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to create supplier draft: %s", exc)
            return False, str(exc), None

    def _post_operation(
        self,
        operation_type: str,
        supplier_id: int,
        supplier_account_id: Optional[int],
        lines: Optional[Iterable[Dict]],
        user_id: int,
        description: str,
        operation_date,
        source_kind: str,
        legacy_batch_id,
        operation_id: Optional[int],
    ) -> OperationResult:
        conn = None
        try:
            if not user_id:
                raise ValueError("A real creating user is required.")
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                if operation_id:
                    cursor.execute(
                        """
                        SELECT o.*, sa.reference_metal_type_id, sa.reference_purity,
                               sa.is_active, sa.code, sa.name, sa.account_type
                        FROM SupplierOperations o
                        JOIN SupplierAccounts sa ON sa.id = o.supplier_account_id
                        WHERE o.id = %s AND o.supplier_id = %s
                        FOR UPDATE
                        """,
                        (operation_id, supplier_id),
                    )
                    stored_operation = cursor.fetchone()
                    if not stored_operation:
                        raise ValueError("Supplier draft was not found.")
                    if stored_operation.get("operation_type") != operation_type:
                        raise ValueError("Supplier draft operation type does not match.")
                    if stored_operation.get("status") != "DRAFT":
                        raise ValueError("Only a DRAFT supplier operation can be posted.")
                    if not stored_operation.get("is_active", True):
                        raise ValueError("Supplier account is inactive.")
                    account = stored_operation
                    cursor.execute(
                        "SELECT * FROM SupplierOperationLines WHERE operation_id = %s ORDER BY id",
                        (operation_id,),
                    )
                    prepared = [self._stored_line(row) for row in cursor.fetchall()]
                    if not prepared:
                        raise ValueError("Supplier draft has no lines.")
                    operation = dict(stored_operation)
                    cursor.execute(
                        """
                        UPDATE SupplierOperations
                        SET status = 'POSTED', posted_by_user_id = %s,
                            posted_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                        WHERE id = %s AND status = 'DRAFT'
                        """,
                        (user_id, operation_id),
                    )
                    if cursor.rowcount != 1:
                        raise ValueError("Supplier operation was already posted.")
                else:
                    source_lines = self._validate_request(operation_type, user_id, lines)
                    account = self._load_account(cursor, supplier_id, supplier_account_id)
                    prepared = [self._prepare_line(line, account, operation_type) for line in source_lines]
                    operation_id = self._insert_operation(
                        cursor, supplier_id, supplier_account_id, operation_type, "POSTED",
                        user_id, operation_date, description, source_kind, legacy_batch_id,
                    )
                    operation = {
                        "id": operation_id,
                        "supplier_id": supplier_id,
                        "supplier_account_id": supplier_account_id,
                        "operation_type": operation_type,
                        "operation_date": operation_date,
                        "description": description,
                    }
                    for line in prepared:
                        self._insert_line(cursor, operation_id, line)
                self._post_lines(cursor, operation, account, prepared)
                _package_module().insert_supplier_audit(
                    cursor,
                    user_id,
                    "[POST] SUPPLIER_OPERATION",
                    {
                        "supplier_id": supplier_id,
                        "supplier_account_id": operation["supplier_account_id"],
                        "operation_id": operation_id,
                        "operation_type": operation_type,
                        "source_kind": source_kind,
                    },
                )
                conn.commit()
                return True, "Supplier operation posted.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to post supplier operation: %s", exc)
            return False, str(exc), None

    def post_goods_receipt(
        self,
        supplier_id: int,
        supplier_account_id: Optional[int] = None,
        lines: Optional[Iterable[Dict]] = None,
        user_id: int = None,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
        operation_id: Optional[int] = None,
    ) -> OperationResult:
        return self._post_operation(
            "GOODS_RECEIPT", supplier_id, supplier_account_id, lines, user_id,
            description, operation_date, source_kind, legacy_batch_id, operation_id,
        )

    def post_structured_receipt(
        self,
        supplier_id: int,
        supplier_account_id: int,
        lines: Iterable[Dict],
        treasury_location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
        operation_date=None,
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_received_metals_in_transaction(
                cursor,
                supplier_id,
                account,
                lines,
                treasury_location_id,
                currency_id,
                user_id,
                description,
                operation_date,
                "UI_STRUCTURED",
            )
            _package_module().insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_GOODS_RECEIPT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_stocked_goods_receipt(
        self,
        supplier_id: int,
        supplier_account_id: int,
        item_data: Dict,
        user_id: int,
        description: str = "",
        operation_date=None,
    ) -> StockedReceiptResult:
        """Post one stocked weighted item and its supplier debt in one transaction."""
        conn = None
        try:
            self._require_financial_user(user_id)
            if not supplier_id or not supplier_account_id:
                raise ValueError("A supplier and supplier account are required for receipt posting.")
            if str(item_data.get("item_type") or "").upper() != "WEIGHT":
                raise ValueError("Supplier receipt posting currently requires a weighted inventory item.")
            if not item_data.get("metal_type_id"):
                raise ValueError("A source metal is required for supplier receipt posting.")
            if item_data.get("supplier_id") != supplier_id:
                raise ValueError("Inventory supplier must match the posted supplier receipt.")

            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            cursor.execute(
                "SELECT purity_value FROM MetalTypes WHERE id = %s LIMIT 1",
                (item_data["metal_type_id"],),
            )
            metal = cursor.fetchone()
            input_purity = self._row_value(metal, "purity_value", 0)
            if input_purity is None:
                raise ValueError("Inventory metal purity was not found.")

            inventory_id = InventoryManager(self.db)._insert_item_in_transaction(
                cursor, **item_data
            )
            operation = self._new_posted_operation(
                cursor,
                supplier_id,
                account,
                "GOODS_RECEIPT",
                user_id,
                description or item_data.get("name", ""),
                operation_date,
                "INVENTORY_RECEIPT",
            )
            line = self._prepare_line(
                {
                    "item_description": item_data.get("name"),
                    "input_metal_type_id": item_data.get("metal_type_id"),
                    "input_purity": input_purity,
                    "raw_weight": item_data.get("weight"),
                    "labor_price_per_gram": item_data.get("labor_cost_per_gram", 0),
                    "notes": description,
                    "source_row_reference": f"Inventory:{inventory_id}",
                },
                account,
                "GOODS_RECEIPT",
            )
            line["inventory_id"] = inventory_id
            self._insert_line(cursor, operation["id"], line)
            self._insert_metal_credit(
                cursor, operation, account, line, "PURCHASE_GOODS_RECEIPT_METAL"
            )
            if line["money_amount"] > self.ZERO:
                self._insert_money_credit(
                    cursor, operation, line, "PURCHASE_GOODS_RECEIPT_MONEY"
                )
            _package_module().insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_INVENTORY_RECEIPT",
                {
                    "supplier_id": supplier_id,
                    "supplier_account_id": supplier_account_id,
                    "operation_id": operation["id"],
                    "inventory_id": inventory_id,
                },
            )
            conn.commit()
            return True, "Stocked supplier receipt posted.", operation["id"], inventory_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to post stocked supplier receipt: %s", exc)
            return False, str(exc), None, None
        finally:
            if conn:
                conn.close()

    def post_labor_charge(
        self,
        supplier_id: int,
        supplier_account_id: Optional[int] = None,
        lines: Optional[Iterable[Dict]] = None,
        user_id: int = None,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
        operation_id: Optional[int] = None,
    ) -> OperationResult:
        return self._post_operation(
            "LABOR_CHARGE", supplier_id, supplier_account_id, lines, user_id,
            description, operation_date, source_kind, legacy_batch_id, operation_id,
        )

    def post_opening_balance(
        self,
        supplier_id: int,
        supplier_account_id: Optional[int] = None,
        lines: Optional[Iterable[Dict]] = None,
        user_id: int = None,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
        legacy_batch_id=None,
        operation_id: Optional[int] = None,
    ) -> OperationResult:
        return self._post_operation(
            "OPENING_BALANCE", supplier_id, supplier_account_id, lines, user_id,
            description, operation_date, source_kind, legacy_batch_id, operation_id,
        )

    def post_cash_payment(
        self,
        supplier_id: int,
        supplier_account_id: int,
        amount,
        treasury_location_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_cash_payment_in_transaction(
                cursor, supplier_id, account, amount, treasury_location_id, user_id, description
            )
            _package_module().insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_CASH_PAYMENT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_metal_fixing_payment(
        self,
        supplier_id: int,
        supplier_account_id: int,
        accounted_weight,
        fixing_price_per_gram,
        treasury_location_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_fixing_payment_in_transaction(
                cursor,
                supplier_id,
                account,
                accounted_weight,
                fixing_price_per_gram,
                treasury_location_id,
                user_id,
                description,
            )
            _package_module().insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_FIXING_PAYMENT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_metal_payment(
        self,
        supplier_id: int,
        supplier_account_id: int,
        metal_ids: Iterable[int],
        treasury_location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_metal_payment_in_transaction(
                cursor,
                supplier_id,
                account,
                metal_ids,
                treasury_location_id,
                currency_id,
                user_id,
                description,
            )
            _package_module().insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_METAL_PAYMENT",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)

    def post_return_to_supplier(
        self,
        supplier_id: int,
        supplier_account_id: int,
        metal_ids: Iterable[int],
        treasury_location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
    ) -> OperationResult:
        try:
            self._require_financial_user(user_id)
        except ValueError as exc:
            return False, str(exc), None

        def action(cursor):
            _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_PAYMENT_POST)
            account = self._load_account(cursor, supplier_id, supplier_account_id)
            operation_id = self._post_metal_payment_in_transaction(
                cursor,
                supplier_id,
                account,
                metal_ids,
                treasury_location_id,
                currency_id,
                user_id,
                description,
                operation_type="RETURN_TO_SUPPLIER",
            )
            _package_module().insert_supplier_audit(
                cursor,
                user_id,
                "[POST] SUPPLIER_RETURN",
                {"supplier_id": supplier_id, "supplier_account_id": supplier_account_id, "operation_id": operation_id},
            )
            return operation_id

        return self._run_atomic_settlement(action)
