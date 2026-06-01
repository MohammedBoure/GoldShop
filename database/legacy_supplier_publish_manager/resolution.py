"""Supplier and account resolution for legacy supplier publication."""

from __future__ import annotations

from typing import Any, Dict


class LegacySupplierPublishResolutionMixin:
    def _resolve_supplier(self, cursor, row: Dict[str, Any], supplier_cache: Dict[str, int]) -> int:
        if row.get("proposed_supplier_id"):
            cursor.execute(
                "SELECT id, is_active FROM Suppliers WHERE id = %s LIMIT 1 FOR UPDATE",
                (row["proposed_supplier_id"],),
            )
            stored = cursor.fetchone()
            if not stored or not bool(self._row_value(stored, "is_active", 1)):
                raise ValueError("Mapped supplier is unavailable or inactive.")
            return int(self._row_value(stored, "id", 0))
        supplier_name = str(row.get("proposed_supplier_name") or "").strip()
        key = supplier_name.casefold()
        if key in supplier_cache:
            return supplier_cache[key]
        cursor.execute(
            "SELECT id, is_active FROM Suppliers WHERE name = %s LIMIT 1 FOR UPDATE",
            (supplier_name,),
        )
        stored = cursor.fetchone()
        if stored:
            if not bool(self._row_value(stored, "is_active", 1)):
                raise ValueError("Mapped supplier name resolves to an inactive supplier.")
            supplier_id = int(self._row_value(stored, "id", 0))
        else:
            cursor.execute(
                "INSERT INTO Suppliers (name, base_metal_type_id) VALUES (%s, %s)",
                (supplier_name, row["proposed_reference_metal_type_id"]),
            )
            supplier_id = int(cursor.lastrowid)
        supplier_cache[key] = supplier_id
        return supplier_id

    def _resolve_account(
        self,
        cursor,
        row: Dict[str, Any],
        supplier_id: int,
        account_cache: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        if row.get("proposed_supplier_account_id"):
            account = self.operations._load_account(
                cursor, supplier_id, int(row["proposed_supplier_account_id"])
            )
            if int(account.get("reference_metal_type_id") or 0) != int(
                row.get("proposed_reference_metal_type_id") or 0
            ):
                raise ValueError("Reviewed metal mapping does not match the existing supplier account.")
            account_purity = self._decimal(account.get("reference_purity"), "account reference purity")
            proposed_purity = self._decimal(
                row.get("proposed_reference_purity"), "reviewed reference purity"
            )
            if abs(account_purity - proposed_purity) > self.WEIGHT_TOLERANCE:
                raise ValueError("Reviewed purity does not match the existing supplier account.")
            return account
        code = str(row.get("proposed_account_code") or "").strip().upper()
        key = f"{supplier_id}:{code}"
        if key in account_cache:
            return account_cache[key]
        cursor.execute(
            """
            SELECT id, supplier_id, code, name, account_type,
                   reference_metal_type_id, reference_purity, is_active
            FROM SupplierAccounts
            WHERE supplier_id = %s AND code = %s
            LIMIT 1
            FOR UPDATE
            """,
            (supplier_id, code),
        )
        stored = cursor.fetchone()
        if stored:
            account = stored if isinstance(stored, dict) else {
                "id": stored[0],
                "supplier_id": stored[1],
                "code": stored[2],
                "name": stored[3],
                "account_type": stored[4],
                "reference_metal_type_id": stored[5],
                "reference_purity": stored[6],
                "is_active": stored[7],
            }
        else:
            account_type = code if code in {"LOCAL", "IMPORT"} else "OTHER"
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
                    code.title(),
                    account_type,
                    row["proposed_reference_metal_type_id"],
                    row["proposed_reference_purity"],
                ),
            )
            account = {
                "id": int(cursor.lastrowid),
                "supplier_id": supplier_id,
                "code": code,
                "name": code.title(),
                "account_type": account_type,
                "reference_metal_type_id": row["proposed_reference_metal_type_id"],
                "reference_purity": row["proposed_reference_purity"],
                "is_active": True,
            }
        if not bool(account.get("is_active", True)):
            raise ValueError("Mapped supplier account is inactive.")
        if int(account.get("reference_metal_type_id") or 0) != int(
            row.get("proposed_reference_metal_type_id") or 0
        ):
            raise ValueError("Reviewed metal mapping does not match the stored supplier account.")
        if abs(
            self._decimal(account.get("reference_purity"), "stored account purity")
            - self._decimal(row.get("proposed_reference_purity"), "reviewed account purity")
        ) > self.WEIGHT_TOLERANCE:
            raise ValueError("Reviewed purity does not match the stored supplier account.")
        account_cache[key] = account
        return account
