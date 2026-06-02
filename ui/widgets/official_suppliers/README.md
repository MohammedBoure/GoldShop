# Official Suppliers UI

This package keeps the official supplier workflow split into focused widgets:

- `official_suppliers_view.py`: Small container that wires the supplier list to the selected supplier details.
- `supplier_list_view.py`: Header actions and tab container for the first screen.
- `supplier_registry_tab.py`: The suppliers tab with search, active/all filter, and touch-friendly supplier table.
- `global_statistics_tab.py`: Global official statistics, date-range totals, and unlinked outgoing operations.
- `supplier_detail_view.py`: Selected supplier identity, supplier-linked incoming operations, Excel import, and monthly summary.
- `supplier_editor_dialog.py`: Create and edit official supplier records.
- `operation_dialog.py`: Create and edit official incoming/outgoing operations.
- `helpers.py`: Formatting helpers and shared touch action button factory.
