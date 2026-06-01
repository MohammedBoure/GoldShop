"""Atomic treasury-backed settlement posting helpers."""

from __future__ import annotations

import logging
from decimal import ROUND_HALF_UP
from typing import Dict, Iterable, List


class SupplierOperationAtomicSettlementMixin:
    def _run_atomic_settlement(self, action) -> OperationResult:
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)
            operation_id = action(cursor)
            conn.commit()
            return True, "Supplier settlement posted.", operation_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to post atomic supplier settlement: %s", exc)
            return False, str(exc), None
        finally:
            if conn:
                conn.close()

    def _post_cash_payment_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        amount,
        location_id: int,
        user_id: int,
        description: str = "",
    ) -> int:
        if not location_id:
            raise ValueError("A treasury location is required for a cash payment.")
        money = self._money(amount, "amount")
        if money <= self.ZERO:
            raise ValueError("Cash payment amount must be positive.")
        operation = self._new_posted_operation(
            cursor, supplier_id, account, "CASH_PAYMENT", user_id, description
        )
        line = self._payment_line(
            "CASH_PAYMENT",
            item_description="Cash settlement of supplier DZD debt",
            money_amount=money,
            currency_id=self.BASE_CURRENCY_ID,
            notes=description,
        )
        self._insert_line(cursor, operation["id"], line)
        transaction_id = self._insert_money_debit(
            cursor, operation, line, "PAYMENT_CASH"
        )
        self._insert_cash_movement(
            cursor, operation, location_id, money, "SUPPLIER_PAYMENT", user_id, transaction_id
        )
        return operation["id"]

    def _post_fixing_payment_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        accounted_weight,
        fixing_price,
        location_id: int,
        user_id: int,
        description: str = "",
    ) -> int:
        if not location_id:
            raise ValueError("A treasury location is required for a fixing payment.")
        weight = self._weight(accounted_weight, "accounted_weight")
        price = self._money(fixing_price, "fixing_price_per_gram")
        if weight <= self.ZERO or price <= self.ZERO:
            raise ValueError("Fixing weight and fixing price must be positive.")
        cash_amount = (weight * price).quantize(self.MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        operation = self._new_posted_operation(
            cursor, supplier_id, account, "METAL_FIXING_PAYMENT", user_id, description
        )
        line = self._payment_line(
            "METAL_FIXING_PAYMENT",
            item_description="Cash settlement of metal debt at fixing price",
            raw_weight=weight,
            accounted_weight=weight,
            input_purity=account.get("reference_purity") or 0,
            fixing_price=price,
            money_amount=cash_amount,
            currency_id=self.BASE_CURRENCY_ID,
            notes=description,
        )
        self._insert_line(cursor, operation["id"], line)
        transaction_id = self._insert_metal_debit(
            cursor, operation, account, line, "PAYMENT_FIXING"
        )
        self._insert_cash_movement(
            cursor,
            operation,
            location_id,
            cash_amount,
            "SUPPLIER_FIXING",
            user_id,
            transaction_id,
        )
        return operation["id"]

    def _lock_metal_pieces(self, cursor, metal_ids: Iterable[int]) -> List[Dict]:
        ids = [int(metal_id) for metal_id in metal_ids or []]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("At least one unique treasury metal piece is required.")
        placeholders = ", ".join(["%s"] * len(ids))
        cursor.execute(
            f"""
            SELECT id, location_id, currency_id, gross_weight, loss_weight,
                   net_weight, purity, status
            FROM TreasuryMetals
            WHERE id IN ({placeholders})
            FOR UPDATE
            """,
            tuple(ids),
        )
        pieces = list(cursor.fetchall() or [])
        if len(pieces) != len(ids):
            raise ValueError("A selected treasury metal piece was not found.")
        return pieces

    def _post_metal_payment_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        metal_ids: Iterable[int],
        location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
        operation_type: str = "METAL_PAYMENT",
    ) -> int:
        if not location_id or not currency_id:
            raise ValueError("Treasury location and metal currency are required.")
        if not account.get("reference_metal_type_id") or not account.get("reference_purity"):
            raise ValueError("A metal payment requires a metal-referenced supplier account.")
        operation = self._new_posted_operation(
            cursor, supplier_id, account, operation_type, user_id, description
        )
        pieces = self._lock_metal_pieces(cursor, metal_ids)
        reference_purity = self._decimal(
            account.get("reference_purity"), "account_reference_purity"
        )
        for piece in pieces:
            piece_id = int(self._piece_value(piece, "id"))
            if self._piece_value(piece, "status") != "AVAILABLE":
                raise ValueError(f"Treasury metal piece {piece_id} is not available.")
            if int(self._piece_value(piece, "location_id")) != int(location_id):
                raise ValueError(f"Treasury metal piece {piece_id} is in another location.")
            if int(self._piece_value(piece, "currency_id")) != int(currency_id):
                raise ValueError(f"Treasury metal piece {piece_id} has another currency.")
            raw_weight = self._piece_value(piece, "net_weight")
            input_purity = self._piece_value(piece, "purity")
            line = self._prepare_line(
                {
                    "line_type": operation_type,
                    "raw_weight": raw_weight,
                    "input_purity": input_purity,
                    "item_description": f"Treasury metal piece {piece_id}",
                    "notes": description,
                    "source_row_reference": f"TreasuryMetals:{piece_id}",
                },
                account,
                operation_type,
            )
            self._insert_line(cursor, operation["id"], line)
            ledger_type = (
                "RETURN_TO_SUPPLIER"
                if operation_type == "RETURN_TO_SUPPLIER"
                else "PAYMENT_METAL"
            )
            self._insert_metal_debit(cursor, operation, account, line, ledger_type)
            assay_difference = (line["accounted_weight"] - line["raw_weight"]).quantize(
                self.WEIGHT_QUANTUM, rounding=ROUND_HALF_UP
            )
            if assay_difference != self.ZERO:
                adjustment = self._payment_line(
                    "ASSAY_ADJUSTMENT",
                    item_description="Purity conversion adjustment for physical payment",
                    raw_weight=line["raw_weight"],
                    input_purity=input_purity,
                    notes=(
                        f"Piece {piece_id}: {line['raw_weight']} g at {input_purity} "
                        f"converted to {line['accounted_weight']} g at {reference_purity}."
                    ),
                    source_reference=f"TreasuryMetals:{piece_id}",
                )
                adjustment["accounted_weight"] = assay_difference
                self._insert_line(cursor, operation["id"], adjustment)
            cursor.execute(
                """
                UPDATE TreasuryMetals
                SET status = 'CONSUMED', consumed_at = CURRENT_TIMESTAMP,
                    consumed_by_supplier_operation_id = %s
                WHERE id = %s AND status = 'AVAILABLE'
                  AND location_id = %s AND currency_id = %s
                """,
                (operation["id"], piece_id, location_id, currency_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Treasury metal piece {piece_id} could not be consumed.")
        return operation["id"]

    def _post_received_metals_in_transaction(
        self,
        cursor,
        supplier_id: int,
        account: Dict,
        lines: Iterable[Dict],
        location_id: int,
        currency_id: int,
        user_id: int,
        description: str = "",
        operation_date=None,
        source_kind: str = "MANUAL",
    ) -> int:
        if not location_id or not currency_id:
            raise ValueError("Received supplier metal requires a treasury location and currency.")
        source_lines = list(lines or [])
        if not source_lines:
            raise ValueError("At least one received metal line is required.")
        operation = self._new_posted_operation(
            cursor,
            supplier_id,
            account,
            "GOODS_RECEIPT",
            user_id,
            description,
            operation_date,
            source_kind,
        )
        for source_line in source_lines:
            prepared = self._prepare_line(source_line, account, "GOODS_RECEIPT")
            if prepared["raw_weight"] <= self.ZERO:
                raise ValueError("Received metal weight must be positive.")
            self._insert_line(cursor, operation["id"], prepared)
            self._insert_metal_credit(cursor, operation, account, prepared, "PURCHASE_GOODS_RECEIPT_METAL")
            if prepared["money_amount"] > self.ZERO:
                self._insert_money_credit(
                    cursor, operation, prepared, "PURCHASE_GOODS_RECEIPT_MONEY"
                )
            cursor.execute(
                """
                INSERT INTO TreasuryMetals
                (
                    location_id, currency_id, gross_weight, loss_weight,
                    purity, is_assayed, description, status, added_by_user_id,
                    received_supplier_operation_id
                )
                VALUES (%s, %s, %s, 0, %s, %s, %s, 'AVAILABLE', %s, %s)
                """,
                (
                    location_id,
                    currency_id,
                    prepared["raw_weight"],
                    prepared["input_purity"],
                    bool(source_line.get("is_assayed", False)),
                    description,
                    user_id,
                    operation["id"],
                ),
            )
        return operation["id"]
