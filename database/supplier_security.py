"""Permission enforcement and transactional audit helpers for supplier ledgers."""

from __future__ import annotations

import json
from typing import Any, Dict

from .credit_security import (
    LEGACY_CREDIT_REVERSE,
    SUPPLIER_CREDIT_CREATE,
    SUPPLIER_CREDIT_PUBLISH,
    SUPPLIER_CREDIT_UPDATE,
)


SUPPLIER_OPERATION_CREATE = "supplier_operation_create"
SUPPLIER_PAYMENT_POST = "supplier_payment_post"
SUPPLIER_STATEMENT_VIEW = "supplier_statement_view"
SUPPLIER_STATEMENT_EXPORT = "supplier_statement_export"
SUPPLIER_IMPORT_STAGE = "supplier_import_stage"
SUPPLIER_IMPORT_PUBLISH = "supplier_import_publish"
SUPPLIER_RECONCILIATION_OVERRIDE = "supplier_reconciliation_override"
SUPPLIER_OPERATION_REVERSE = "supplier_operation_reverse"

# Previously issued staging/publication grants remain accepted while users are
# moved to the explicit supplier-ledger permission names.
PERMISSION_ALIASES = {
    SUPPLIER_IMPORT_STAGE: {"act_sup_legacy_import"},
    SUPPLIER_IMPORT_PUBLISH: {"act_sup_legacy_publish"},
    SUPPLIER_RECONCILIATION_OVERRIDE: {"act_sup_legacy_override"},
}


def _row_value(row, key: str, position: int = 0):
    if isinstance(row, dict):
        return row.get(key)
    return row[position] if row else None


def require_supplier_permission(cursor, user_id: int, permission_key: str) -> Dict[str, Any]:
    """Require a real active user with one supplier permission or Admin role."""
    if not user_id:
        raise PermissionError("An authenticated user is required for supplier ledger actions.")
    cursor.execute(
        "SELECT id, role, is_active, permissions FROM Users WHERE id = %s LIMIT 1",
        (user_id,),
    )
    user = cursor.fetchone()
    if not user or not bool(_row_value(user, "is_active", 2)):
        raise PermissionError("The supplier ledger user is not active.")
    role = str(_row_value(user, "role", 1) or "").upper()
    if role == "ADMIN":
        return user if isinstance(user, dict) else {"id": user_id, "role": role}
    permissions = _row_value(user, "permissions", 3) or []
    if isinstance(permissions, str):
        try:
            permissions = json.loads(permissions)
        except (TypeError, ValueError):
            permissions = []
    accepted = {permission_key} | PERMISSION_ALIASES.get(permission_key, set())
    if not accepted.intersection(set(permissions or [])):
        raise PermissionError(f"User lacks required permission: {permission_key}.")
    return user if isinstance(user, dict) else {"id": user_id, "role": role}


def insert_supplier_audit(
    cursor,
    user_id: int,
    action: str,
    details: Dict[str, Any],
) -> None:
    """Write an auditable supplier event inside its owning DB transaction."""
    cursor.execute(
        """
        INSERT INTO SystemLogs (user_id, module, action, details, ip_address)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            user_id,
            "SupplierLedger",
            action,
            json.dumps(details, ensure_ascii=False, default=str, sort_keys=True),
            "127.0.0.1",
        ),
    )
