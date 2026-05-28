# Touch POS Workflow

The POS screen is optimized for fast counter use on a touch screen.

## Main POS Screen

- Header actions, client actions, barcode/manual entry, cart clearing, discount actions, and checkout actions use touch-sized buttons.
- The barcode field is touch-sized and still receives focus after cart actions.
- The cart table uses tall rows, kinetic scrolling, and large edit/delete buttons.
- Discount actions open the existing numeric pad:
  - `Remise`,
  - `Prix/g`,
  - `Final`.
- Clearing the cart shows a summary before removing items from the current cart.

## Payment Dialogs

- The product versement distribution dialog provides a `123` numeric pad button beside each allocation field.
- The historical advanced payment dialog provides numeric pad buttons for gold price, discount, final price, and paid amount.
- Sensitive payment validation shows a summary of amount, discount, and paid weight before writing.

## Manual Touch Check

1. Add a product by barcode or manual code.
2. Change sold weight or quantity from the cart row.
3. Apply a discount through `Remise`, `Prix/g`, or `Final`.
4. Open multi-currency payment and validate either a full payment or a partial payment.
5. For partial payment, verify the distribution dialog can be completed with the on-screen numeric pad.
6. Cancel cart clearing once, then confirm it and verify the cart returns to barcode focus.
