# Supplier Operation Manager

This package manages structured supplier operations, ledger entries, treasury-backed settlements, and balances.

- `__init__.py`: Exposes `SupplierOperationManager`, result types, and patch-friendly security symbols.
- `accounts.py`: Supplier account lookup, creation, updates, and activation state management.
- `atomic_settlements.py`: Atomic treasury-backed cash, metal, fixing, and receipt settlement helpers.
- `balances.py`: Supplier account balance and summary calculations.
- `base.py`: Shared constants, decimal conversion helpers, row helpers, and validation utilities.
- `ledger.py`: Supplier operation, line, transaction, and cash movement insertion helpers.
- `operations.py`: Draft creation and posting workflows for structured supplier operations.
- `reversals.py`: Reversal draft and posted reversal workflows.
- `settlements.py`: High-level supplier settlement orchestration used by payment workflows.

