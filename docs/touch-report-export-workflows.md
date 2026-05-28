# Touch Report And Export Workflows

This note documents the TUX-11 pass for reports, printing, and export.

## Reports View

- The financial report screen now exposes a touch catalog card for the periodic financial report.
- Date filters are touch-sized and remain visible beside the report actions.
- Actions are touch-sized: `Générer le Rapport`, `Imprimer`, `Exporter XLSX`, and `Exporter PDF`.
- The expense table uses touch row heights and shows a clear empty state when no expenses match the period.

## Export And Print

- XLSX export writes the current report summary and expense breakdown.
- PDF export renders the same report through Qt's PDF printer.
- Print sends the current report to Qt printing.
- Failures show a user-facing message that explains what failed and what the user can retry.

## Tests

Covered by:

- `test.reports.test_reports_view`
- existing supplier statement export tests
