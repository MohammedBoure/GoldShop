"""Patch-friendly permission helpers for supplier statements."""

from __future__ import annotations

import sys


def require_supplier_permission(*args, **kwargs):
    package = sys.modules["database.supplier_statement_manager"]
    return package.require_supplier_permission(*args, **kwargs)
