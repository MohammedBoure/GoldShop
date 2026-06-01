# Legacy Supplier Publish Manager

This package reconciles reviewed legacy supplier import batches and publishes them as supplier operations.

- `__init__.py`: Exposes `LegacySupplierPublishManager` and the publish result type.
- `base.py`: Shared constants, numeric helpers, authorization, batch loading, and JSON reporting.
- `posting.py`: Supplier operation posting helpers used during publication.
- `publish.py`: Public reconciliation and publish workflows.
- `reconciliation.py`: Reconciliation report calculations, row validation, grouping, and tolerance checks.
- `resolution.py`: Supplier and supplier account resolution or creation before posting.

