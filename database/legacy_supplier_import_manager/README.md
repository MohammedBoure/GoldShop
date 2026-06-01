# Legacy Supplier Import Manager

This package stages legacy supplier workbook rows for review before any ledger publication.

- `__init__.py`: Exposes `LegacySupplierImportManager` and the staging result type.
- `base.py`: Shared helpers for workbook analysis, checksums, JSON payloads, and authorization.
- `mapping.py`: Review mapping updates for staged supplier import rows.
- `queries.py`: Read-only preview and listing queries for staged batches and credit rows.
- `rows.py`: Row insertion helpers for legacy import rows and structured supplier/client credit rows.
- `staging.py`: Workbook staging workflow that creates or rebuilds review batches.

