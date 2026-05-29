"""Permission helpers for manually managed legacy credit rows."""

from __future__ import annotations

import json
from typing import Any, Dict


CLIENT_CREDIT_CREATE = "client_credit_create"
CLIENT_CREDIT_UPDATE = "client_credit_update"
CLIENT_CREDIT_PUBLISH = "client_credit_publish"
SUPPLIER_CREDIT_CREATE = "supplier_credit_create"
SUPPLIER_CREDIT_UPDATE = "supplier_credit_update"
SUPPLIER_CREDIT_PUBLISH = "supplier_credit_publish"
LEGACY_CREDIT_REVERSE = "legacy_credit_reverse"


def _row_value(row, key: str, position: int = 0):
    if isinstance(row, dict):
        return row.get(key)
    return row[position] if row else None


def require_credit_permission(cursor, user_id: int, permission_key: str) -> Dict[str, Any]:
    if not user_id:
        raise PermissionError("An authenticated user is required for credit actions.")
    cursor.execute(
        "SELECT id, role, is_active, permissions FROM Users WHERE id = %s LIMIT 1",
        (user_id,),
    )
    user = cursor.fetchone()
    if not user or not bool(_row_value(user, "is_active", 2)):
        raise PermissionError("The credit action user is not active.")
    role = str(_row_value(user, "role", 1) or "").upper()
    if role == "ADMIN":
        return user if isinstance(user, dict) else {"id": user_id, "role": role}
    permissions = _row_value(user, "permissions", 3) or []
    if isinstance(permissions, str):
        try:
            permissions = json.loads(permissions)
        except (TypeError, ValueError):
            permissions = []
    if permission_key not in set(permissions or []):
        raise PermissionError(f"User lacks required permission: {permission_key}.")
    return user if isinstance(user, dict) else {"id": user_id, "role": role}
