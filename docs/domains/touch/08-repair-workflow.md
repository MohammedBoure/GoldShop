# Touch Repair Workflow

This document records the `TUX-08` repair and artisan touch behavior.

## Covered Workflows

- Create a repair record with client, phone, item, task type, task details, received weight, expected price, expected date, and optional artisan.
- Send a repair to an artisan with a confirmation summary.
- Receive a repair back from an artisan with weight difference, metal/cash handling, labor cost, and optional immediate payment.
- Deliver a repair to the client with expected amount, paid amount, and remaining amount shown before validation.
- Print the repair receipt/ticket from the selected repair row.

## Touch Controls

- The repair list uses touch table defaults with higher rows, single-row selection, and touch scrolling.
- Search supports repair number, client, phone, item, task details, status, and artisan.
- Text entry exposes a visible `Clavier` button.
- Numeric repair fields use `Pave numerique` buttons through the shared repair numpad helper.
- Repair dialogs keep action buttons in a fixed footer and use large touch-sized buttons.

## Status Labels

The UI displays operator-readable French statuses:

- `Received` -> `Reçu`
- `SentToArtisan` -> `Envoyé`
- `Ready` -> `Prêt`
- `Delivered` -> `Livré`

The stored database status values are unchanged, so existing manager logic and reports keep using the same internal states.

## Confirmations

Sensitive repair actions show a summary before validation:

- New repair creation: client, phone, item, task, weight, price, and expected date.
- Send to artisan: current status, target status, item, client, and artisan.
- Return from artisan: input/output weight, metal difference, labor cost, total due, and immediate payment choice.
- Delivery to client: expected amount, paid amount, remaining amount, and cash location.

## Tests

Run:

```powershell
python -m unittest -v test.suppliers.test_services_ui test.suppliers.test_artisans_tab
```
