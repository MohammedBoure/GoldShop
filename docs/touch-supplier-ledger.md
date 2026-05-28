# Touch Supplier Ledger

This document records the `TUX-07` supplier ledger touch behavior.

## Covered Workflows

- Supplier account management for LOCAL/IMPORT accounts.
- Structured supplier receipt: weight, purity, afacon, calculated amount, and review difference.
- Supplier settlement: cash, metal, fixing, and automatic cash debt settlement.
- Supplier statement and global payable report.
- Legacy supplier import review, mapping, reconciliation, publication, and export.

## Touch Controls

- Supplier numeric fields expose `Pave numerique` buttons for purity, weights, afacon, amounts, and opening balances.
- Supplier dialogs use touch table defaults with higher rows and touch-sized action buttons.
- Text-heavy supplier dialogs expose a `Clavier` button where manual entry is expected.
- Statement and import tables use larger rows for touch selection.

## Confirmations

- Supplier receipt validation shows a summary before accepting:
  - LOCAL/IMPORT account.
  - Reference purity.
  - Line count.
  - Raw and accounted weight totals.
  - Afacon amount total.
  - Number of lines requiring review.
- Supplier settlement validation now refuses empty settlements and shows a summary before accepting:
  - Purchase vs payment action.
  - Cash/fixing total.
  - Gold and silver equivalents.
  - Detail lines.
- Account activation/deactivation asks for confirmation before changing state.

## Legacy Import Messages

Legacy import rows now show operator-readable status messages:

- `NEEDS_MAPPING`: choose supplier, account, and operation type before publication.
- `NEEDS_REVIEW`: verify weight, afacon, or amount before publication.
- `VALID` / `READY`: ready for reconciliation.
- `ERROR`: correct the row before publication.

## Tests

Run:

```powershell
python -m unittest -v test.suppliers.test_ledger_dialogs test.suppliers.test_dialogs test.suppliers.test_statement_dialog test.suppliers.test_legacy_import_dialog test.suppliers.test_partners_view
```
