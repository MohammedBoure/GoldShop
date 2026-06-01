# Supplier Statement Manager

This package provides read-only supplier statements, payable summaries, and XLSX exports.

- `__init__.py`: Exposes `SupplierStatementManager` and patch-friendly permission symbols.
- `base.py`: Shared balance, decimal, date, source-label, and transaction delta helpers.
- `exports.py`: XLSX export logic for statements, debt summaries, and reconciliation reports.
- `permissions.py`: Patch-friendly permission wrapper used by statement and export modules.
- `statement.py`: Period statement generation with opening, running, and closing balances.
- `summary.py`: Supplier payable summary generation and 750-purity equivalent calculations.

