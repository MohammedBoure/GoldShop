# Touch Inventory Product Entry

This document records the `TUX-06` inventory entry behavior for touch-screen use.

## Covered Workflows

- Quick add product from POS through `QuickAddProductDialog`.
- Main inventory product entry through `ui/widgets/inventory/inventory_list/inventory_form_tab.py`.
- Batched inventory entry through `ui/widgets/inventory/tabs_batches/`.
- Product name selection used by inventory quick entry.

## Touch Controls

- Numeric fields for weight, quantity, metal cost, labor cost, margin, total cost, and selling price expose a `123` button with the tooltip `Pave numerique`.
- The buttons open `VirtualNumpad` in direct mode, so values are written directly to the target spin box.
- Product name selection keeps a large search field, high result rows, and a `Clavier` button.
- Recent-product tables use larger rows and touch-sized action buttons for print, edit/open, and delete.

## Validation

Before saving, product entry blocks incomplete data with actionable messages:

- Product name is required.
- Category is required in inventory entry.
- Weighted products require a weight greater than `0 g`.
- Quantity must be greater than `0`.
- Supplier credit receipt requires a weighted product, supplier, and active LOCAL/IMPORT account.

## Save Confirmation

All product saves now pass through a shared confirmation summary from
`ui/widgets/inventory/touch_product_entry.py`.

The summary shows:

- Product name and type.
- Weight and quantity.
- Metal cost, labor cost, total cost, and selling price.
- Supplier and supplier account.
- Whether the save is stock-only or creates a supplier credit receipt.

This prevents creating supplier debt accidentally when the operator intended only to add stock.

## After Save

Inventory entry shows a green hint after a successful save. The recent-product row then provides the immediate options:

- Print the label.
- Open/edit the product.
- Add another product by continuing in the form.

Quick add from POS still closes after a successful `Ajouter & Vendre` so the POS workflow can add the new item to the cart without an extra blocking step.

## Tests

Run:

```powershell
python -m unittest -v test.inventory.test_product_dialogs test.inventory.test_tabs_and_listing
python -m unittest -v test.pos.test_views_and_sessions
```
