# Touch Finance Workflows

This note documents the TUX-09 finance touch pass.

## Scope

- Expense entry now exposes a dedicated numeric pad button for amount/weight and a keyboard button for beneficiary and reason fields.
- Expense save shows a confirmation summary before any cash or metal outflow is recorded.
- Treasury transfer entry has a numeric pad for transfer amount, a keyboard for notes, touch-sized queue actions, and a summary confirmation before execution.
- Manual cashbox movement uses touch-sized numeric pad buttons and validates with a movement summary before acceptance.
- Cash session closing has a dedicated `Pavé numérique` button for the selected counted value, touch-sized action buttons, color-coded gaps, and a final counted-values summary.

## Confirmation Contents

Financial summaries must show:

- Source and destination.
- Currency or metal.
- Amount or weight.
- Reason or note.
- Linked client/beneficiary when available.

The user can cancel from the summary without writing data.

## Touch Acceptance

- Amount, weight, loss, and purity fields can be edited with the virtual numpad.
- Beneficiary, note, and description fields can be edited with the virtual keyboard.
- Table row actions use 48px touch targets.
- Closing the cash session no longer depends on tiny spinbox arrows.
- Large cashbox gaps stay visible through the existing red/blue color cue and require an explicit warning before the final summary.

## Tests

Covered by:

- `test.finance.test_views`
- `test.finance.test_dialogs`
- `test.customers.test_session_dialogs`
