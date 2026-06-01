# Client Payment Manager

This package manages client payments, versements, payment queries, and deletion/correction flows.

- `__init__.py`: Exposes `ClientPaymentManager` by composing the package mixins.
- `base.py`: Shared helpers and low-level utilities used by payment workflows.
- `constants.py`: Shared constants for client payment and versement handling.
- `deletion.py`: Deletion and correction logic for payment-related records.
- `operations.py`: Core payment operation orchestration.
- `payments.py`: Client payment creation and posting behavior.
- `queries.py`: Read/query helpers for payment and versement data.
- `versements.py`: Versement-specific creation, numbering, and accounting behavior.

