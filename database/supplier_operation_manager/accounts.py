"""Supplier account lookup and maintenance."""

from __future__ import annotations

import logging
import re
from decimal import ROUND_HALF_UP
from typing import Dict, List

from ..supplier_security import SUPPLIER_OPERATION_CREATE
from .base import _package_module


class SupplierOperationAccountsMixin:
    def _load_account(self, cursor, supplier_id: int, supplier_account_id: int) -> Dict:
        if not supplier_account_id:
            raise ValueError("supplier_account_id is required.")
        cursor.execute(
            """
            SELECT id, supplier_id, code, name, account_type,
                   reference_metal_type_id, reference_purity, is_active
            FROM SupplierAccounts
            WHERE id = %s AND supplier_id = %s
            LIMIT 1
            """,
            (supplier_account_id, supplier_id),
        )
        account = cursor.fetchone()
        if not account:
            raise ValueError("Supplier account was not found.")
        if isinstance(account, dict):
            resolved = account
        else:
            resolved = {
                "id": account[0],
                "supplier_id": account[1],
                "code": account[2],
                "name": account[3],
                "account_type": account[4],
                "reference_metal_type_id": account[5],
                "reference_purity": account[6],
                "is_active": account[7],
            }
        if not resolved.get("is_active", True):
            raise ValueError("Supplier account is inactive.")
        return resolved

    def _resolve_settlement_account(self, cursor, supplier_id: int, data: Dict) -> Dict:
        account_id = data.get("supplier_account_id")
        if account_id:
            return self._load_account(cursor, supplier_id, account_id)

        cursor.execute(
            """
            SELECT id, supplier_id, code, name, account_type,
                   reference_metal_type_id, reference_purity, is_active
            FROM SupplierAccounts
            WHERE supplier_id = %s AND code = 'DEFAULT'
            LIMIT 1
            FOR UPDATE
            """,
            (supplier_id,),
        )
        account = cursor.fetchone()
        if account:
            if isinstance(account, dict):
                if not account.get("is_active", True):
                    raise ValueError("Supplier account is inactive.")
                return account
            return self._load_account(cursor, supplier_id, account[0])

        cursor.execute(
            """
            SELECT s.base_metal_type_id, mt.purity_value
            FROM Suppliers s
            LEFT JOIN MetalTypes mt ON mt.id = s.base_metal_type_id
            WHERE s.id = %s
            LIMIT 1
            FOR UPDATE
            """,
            (supplier_id,),
        )
        supplier = cursor.fetchone()
        if not supplier:
            raise ValueError("Supplier was not found.")
        reference_metal_type_id = self._row_value(supplier, "base_metal_type_id", 0)
        reference_purity = data.get("supplier_purity") or self._row_value(
            supplier, "purity_value", 1
        )
        cursor.execute(
            """
            INSERT INTO SupplierAccounts
            (
                supplier_id, code, name, account_type,
                reference_metal_type_id, reference_purity, is_active
            )
            VALUES (%s, 'DEFAULT', 'Default', 'DEFAULT', %s, %s, TRUE)
            """,
            (supplier_id, reference_metal_type_id, reference_purity),
        )
        return {
            "id": int(cursor.lastrowid),
            "supplier_id": supplier_id,
            "code": "DEFAULT",
            "name": "Default",
            "account_type": "DEFAULT",
            "reference_metal_type_id": reference_metal_type_id,
            "reference_purity": reference_purity,
            "is_active": True,
        }

    def get_supplier_accounts(self, supplier_id: int, include_inactive: bool = True) -> List[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT sa.*, mt.name AS reference_metal_name
                    FROM SupplierAccounts sa
                    LEFT JOIN MetalTypes mt ON mt.id = sa.reference_metal_type_id
                    WHERE sa.supplier_id = %s
                """
                params = [supplier_id]
                if not include_inactive:
                    query += " AND sa.is_active = TRUE"
                query += " ORDER BY sa.is_active DESC, sa.code, sa.id"
                cursor.execute(query, tuple(params))
                return list(cursor.fetchall() or [])
        except Exception as exc:
            logging.error("Unable to get supplier accounts: %s", exc)
            return []

    def save_supplier_account(
        self,
        supplier_id: int,
        code: str,
        name: str,
        account_type: str,
        reference_metal_type_id: int,
        reference_purity,
        user_id: int,
        account_id: Optional[int] = None,
    ) -> OperationResult:
        conn = None
        try:
            self._require_financial_user(user_id)
            code = str(code or "").strip().upper()
            name = str(name or "").strip()
            account_type = str(account_type or "").strip().upper()
            if not re.fullmatch(r"[A-Z0-9_-]{1,30}", code):
                raise ValueError("Account code must contain letters, numbers, '-' or '_'.")
            if not name:
                raise ValueError("Account name is required.")
            if account_type not in self.ACCOUNT_TYPES:
                raise ValueError("Unsupported supplier account type.")
            if not reference_metal_type_id:
                raise ValueError("A reference metal is required.")
            purity = self._decimal(reference_purity, "reference_purity")
            if purity <= self.ZERO:
                raise ValueError("Reference purity must be positive.")
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                if account_id:
                    cursor.execute(
                        """
                        UPDATE SupplierAccounts
                        SET code = %s, name = %s, account_type = %s,
                            reference_metal_type_id = %s, reference_purity = %s
                        WHERE id = %s AND supplier_id = %s
                        """,
                        (
                            code,
                            name,
                            account_type,
                            reference_metal_type_id,
                            purity.quantize(self.PURITY_QUANTUM, rounding=ROUND_HALF_UP),
                            account_id,
                            supplier_id,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise ValueError("Supplier account was not found.")
                    saved_id = int(account_id)
                else:
                    cursor.execute(
                        """
                        INSERT INTO SupplierAccounts
                        (
                            supplier_id, code, name, account_type,
                            reference_metal_type_id, reference_purity, is_active
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                        """,
                        (
                            supplier_id,
                            code,
                            name,
                            account_type,
                            reference_metal_type_id,
                            purity.quantize(self.PURITY_QUANTUM, rounding=ROUND_HALF_UP),
                        ),
                    )
                    saved_id = int(cursor.lastrowid)
                _package_module().insert_supplier_audit(
                    cursor,
                    user_id,
                    "[UPDATE] SUPPLIER_ACCOUNT" if account_id else "[CREATE] SUPPLIER_ACCOUNT",
                    {"supplier_id": supplier_id, "supplier_account_id": saved_id, "code": code},
                )
                conn.commit()
                return True, "Supplier account saved.", saved_id
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to save supplier account: %s", exc)
            return False, str(exc), None

    def set_supplier_account_active(
        self, supplier_id: int, account_id: int, is_active: bool, user_id: int
    ) -> Tuple[bool, str]:
        conn = None
        try:
            self._require_financial_user(user_id)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                _package_module().require_supplier_permission(cursor, user_id, SUPPLIER_OPERATION_CREATE)
                cursor.execute(
                    """
                    UPDATE SupplierAccounts
                    SET is_active = %s
                    WHERE id = %s AND supplier_id = %s
                    """,
                    (bool(is_active), account_id, supplier_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError("Supplier account was not found.")
                _package_module().insert_supplier_audit(
                    cursor,
                    user_id,
                    "[UPDATE] SUPPLIER_ACCOUNT_STATUS",
                    {
                        "supplier_id": supplier_id,
                        "supplier_account_id": account_id,
                        "is_active": bool(is_active),
                    },
                )
                conn.commit()
                return True, "Supplier account status updated."
        except Exception as exc:
            if conn:
                conn.rollback()
            logging.error("Unable to update supplier account status: %s", exc)
            return False, str(exc)
