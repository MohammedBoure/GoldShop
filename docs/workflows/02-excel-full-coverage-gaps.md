# Excel Full Coverage Gaps

This document records what is still missing before GoldShop can be considered a complete replacement for the legacy Excel files in `exel/`.

It intentionally does not include raw Excel rows, customer names, phone numbers, or supplier names. The goal is to describe database and workflow gaps only.

Current review date: 2026-06-02.

## Coverage Rule

A workbook is fully covered only when all of these are true:

- Every financial, stock, gold, repair, or client movement has a target table or is formally marked `ARCHIVED_ONLY`.
- Historical import is staged before publication, with checksum, row status, mapping, validation, and reconciliation.
- Published rows are linked to live records or preserved as reviewed historical records.
- Reports can reproduce the useful Excel totals from database data only.
- The owner can stop editing the Excel file and keep it as a read-only archive.

## Executive Status

| Excel file | Current status | Main reason it is not complete yet |
| --- | --- | --- |
| `Credit Client 2026.xls` | Partial | Staging schema exists, but full importer, mapping, reconciliation, publish, and UI cutover are not complete. |
| `Credit Fournisseurs 2026.xls` | Partial strong | Supplier ledger coverage exists, but special sheets and signed cutover are not fully covered. |
| `HLM 2026.xlsx` | Not complete | It is a monthly management dashboard, not just sales; no complete HLM reporting model exists. |
| `inventaire 2026.xlsx` | Partial | Inventory and count sessions exist, but Excel baseline groups/locations need a dedicated opening-stock reconciliation path. |
| `PA Facture 2026.xlsx` | Not complete | No explicit purchase invoice model or PA monthly reconciliation path exists. |
| `Ps 2026.xls` | Partial | Official supplier operations exist, but PA/PS purchase-sale monthly reconciliation is not complete. |
| `Rèparation 2026.xlsx` | Partial | `Repairs` exists, but legacy repair import, old repair numbers, artisan sheet mapping, and reconciliation are missing. |
| `Vérssement 2026.xls` | Partial strong | Modern `ClientVersements` exists, but legacy VRS import and old document reconciliation are missing. |

## Cross-Cutting Missing Tables And Fields

These gaps affect several workbooks.

### `LegacyImportBatches`

Current coverage:

- Stores file name, checksum, domain, workbook year, status, publication mode, cutoff date, and reconciliation JSON.

Missing for full coverage:

- Add a richer domain set or a separate source registry for `CLIENT_VERSEMENT`, `REPAIR_LEGACY`, `INVENTORY_BASELINE`, `PA_FACTURE`, `PS_RECONCILIATION`, `HLM_MONTHLY`, `TPE_LEDGER`, `SCRAP_GOLD`, and `ARCHIVE_ONLY`.
- Add explicit `source_version_label` or `frozen_at` to distinguish the exact frozen workbook copy used for cutover.
- Add `approved_by_user_id`, `approved_at`, and `approval_note` before publish.
- Add a standard `archived_only_reason` for sheets that will not be imported.
- Add service-level permission checks for analyze, stage, map, publish, override, and export.

### `LegacyImportRows`

Current coverage:

- Stores raw/normalized JSON, sheet, row identity, proposed partner mapping, status, and publication links for some domains.

Missing for full coverage:

- Add a domain-neutral row classifier and mapping payload for all Excel families, not just supplier/client credit.
- Add a formal `owner_decision` field: `IMPORT`, `OPENING_BALANCE`, `ARCHIVED_ONLY`, `IGNORE_TOTAL`, `NEEDS_REVIEW`.
- Add `reviewed_by_user_id`, `reviewed_at`, `review_note`, and `override_reason`.
- Add report/export support that hides PII but proves row counts and totals.
- Add reconciliation rows per metric: money, gold weight, silver weight, TPE amount, purchase weight, sale weight, repair profit.

### `SystemLogs`

Current coverage:

- Generic module/action/detail logging exists.

Missing for full coverage:

- Log every legacy import action with batch id, file checksum, user id, action type, and result.
- Require an explicit reason for overrides and failed reconciliation acceptance.
- Add tests that direct service calls cannot publish without permission.

### `MoneyTransactions`

Current coverage:

- Links money movements to sales, expenses, supplier operations, client payments, versements, and commands.

Missing for full coverage:

- Add or standardize payment-method metadata for TPE card settlement: card/network/reference/settlement date.
- Add links to PA purchase invoices if PA is represented as a real financial source.
- Add links to HLM monthly/manual adjustment rows if HLM remains a data-entry ledger rather than a report only.

## Workbook Gaps

## `Credit Client 2026.xls`

Current target tables:

- `LegacyImportBatches`
- `LegacyImportRows`
- `LegacyClientCreditRows`
- `Clients`
- `Sales`
- `ClientPayments`
- `MoneyTransactions`

Existing coverage:

- `LegacyClientCreditRows` can store client name, date, object description, weight, amount, paid amount, remaining amount, observation, raw JSON, normalized JSON, status, and publication links.
- `Sales` has legacy source fields such as `source_type`, `legacy_import_batch_id`, `legacy_import_row_id`, `legacy_source_ref`, and `legacy_description`.
- `ClientPayments` can represent historical payments and later payments against a historical sale.

Missing schema or table work:

- Ensure `LegacyClientCreditRows` stores separate original totals for both money and weight when Excel mixes `Montant`, `Vers`, and `Reste`.
- Add a row-level classification for continuation payment lines where the client name is blank but the row belongs to the previous client debt.
- Add a durable mapping table or fields for reviewed client matching decisions, not just proposed ids.
- Add a final cutover report table or JSON payload containing Excel totals, published totals, differences, tolerance, and signature.

Missing managers/services:

- Implement a read-only analyzer for the workbook layout.
- Implement staging that classifies debt rows, payment rows, continuation rows, totals, notes, and invalid rows.
- Implement client matching with `READY`, `NEEDS_MAPPING`, `INVALID`, and `IGNORED_TOTAL`.
- Implement publish inside one transaction for both modes: `HISTORICAL_ROWS` and `OPENING_BALANCE`.
- Implement reconciliation before and after publish.
- Prevent duplicate publish of the same batch.

Missing UI/reporting:

- Add an import wizard for `Credit Client`.
- Add mapping UI to bind old client names to `Clients`.
- Add a filter in client/debt screens for `Credit client legacy`.
- Add a client statement section that separates normal sales, legacy client debts, free versements, and payments after cutover.
- Add exportable reconciliation and unresolved-row reports.

Completion criteria:

- Every meaningful row is imported, ignored with a documented reason, or marked unresolved.
- The total remaining debt in GoldShop matches Excel within a documented tolerance.
- New payments can be made from GoldShop without reopening Excel.

## `Credit Fournisseurs 2026.xls`

Current target tables:

- `LegacyImportBatches`
- `LegacyImportRows`
- `LegacySupplierCreditRows`
- `Suppliers`
- `SupplierAccounts`
- `SupplierOperations`
- `SupplierOperationLines`
- `SupplierTransactions`
- `TreasuryMetals`
- `MoneyTransactions`

Existing coverage:

- Supplier ledger tables can represent supplier accounts, goods receipts, labor charges, cash payments, metal payments, fixing, returns, and supplier statements.
- `LegacySupplierCreditRows` stores many historical supplier workbook metrics: raw weight, input purity, accounted weight, labor price, labor amount, money amount, TPE amount, purchase/sale price, loss weight, visible totals, differences, observation, and publication links.

Missing schema or table work:

- Add a formal decision table for each sheet: supplier ledger, TPE ledger, scrap/OR casse, BONO/special ledger, asset/expense ledger, or archive-only.
- Add explicit archive-only tracking for special sheets excluded from supplier debt.
- Add a dedicated TPE settlement table if TPE is not treated only as a payment method.
- Add a scrap-gold ledger if `OR Casse` is operational stock/metal and not archive-only.
- Add a special-ledger decision for `BONO` if it represents merchandise outside normal inventory.

Missing managers/services:

- Complete staged mapping for all supplier-like sheets, including multi-section sheets.
- Confirm every sheet is mapped, marked `NEEDS_MAPPING`, or marked `ARCHIVED_ONLY`.
- Publish only reviewed rows and preserve excluded rows in the reconciliation report.
- Add final cutover verification for every mapped supplier account.

Missing UI/reporting:

- Import UI must display sheet-level classification and owner decision.
- Supplier statements must export legacy and post-cutover balances.
- Add reports for excluded special sheets so they are not forgotten.
- Add TPE/scrap/special ledger UI if those sheets are kept operational.

Completion criteria:

- No sheet remains unclassified.
- Supplier balances match Excel for reviewed supplier sheets.
- Excluded sheets have signed archive-only reasons.

## `Vérssement 2026.xls`

Current target tables:

- `ClientVersements`
- `ClientVersementItems`
- `ClientVersementPayments`
- `ClientPayments`
- `VersementOperations`
- `Sales`
- `MoneyTransactions`

Existing coverage:

- Modern versement documents have independent numbering through `ClientVersements`.
- Product and free versements can be represented with items and payments.
- Free versements can be used as payment sources.

Missing schema or table work:

- Add a dedicated legacy versement staging table or extend `LegacyImportRows` for `CLIENT_VERSEMENT`.
- Preserve old VRS numbers separately from new document numbers, for example `legacy_versement_number`.
- Store continuation rows that carry only additional payment or remaining values.
- Store old object description, old price, old weight, old paid amount, old remaining amount, and old observation in normalized fields.
- Add fields or JSON for ambiguous payments that include gold/weight text inside the payment cell.

Missing managers/services:

- Implement a legacy VRS analyzer and staging manager.
- Classify rows as product versement, free versement, payment continuation, total, note, or invalid.
- Map old clients and old objects to `Clients`, `Inventory`, or historical-only items.
- Publish reviewed rows to `ClientVersements`, `ClientVersementItems`, and `ClientVersementPayments`.
- Reconcile old VRS totals against open and paid versement balances.

Missing UI/reporting:

- Add import wizard and mapping UI for old VRS.
- Add a search by old VRS number.
- Add a report comparing legacy VRS open balances, paid balances, and transferred balances.
- Add a filter to show old imported versements separately from normal new versements.

Completion criteria:

- Every old versement number is searchable or formally ignored.
- Open balances match Excel.
- Payments after cutover are added to the imported versement, not to a duplicate document.

## `Rèparation 2026.xlsx`

Current target tables:

- `Repairs`
- `Suppliers` for artisans
- `Clients` when repair customers are promoted to real clients
- `MoneyTransactions` when repair payment is tracked

Existing coverage:

- `Repairs` stores client name/phone, item description, task type, task description, input/output weights, labor cost, client price, status, current location, artisan, received date, and delivery date.

Missing schema or table work:

- Add legacy repair source fields: workbook name, sheet name, row number, old repair number, old status, and source checksum.
- Add separate fields for Excel's multiple dates where needed: date given to artisan, date received back, and date delivered to client.
- Add explicit `artisan_cost`, `client_sale_price`, and `profit_difference` if current `labor_cost`/`client_price` are not enough for legacy reporting.
- Add a reviewed link between repair rows and artisan supplier records.
- Add raw/normalized staging table for repair import or use a domain-specific `LegacyRepairRows`.

Missing managers/services:

- Implement repair workbook analyzer and staging.
- Map sheets to artisans.
- Validate non-numeric values such as `x`, warranty/free repairs, and ambiguous price cells.
- Publish reviewed rows to `Repairs` without duplicating clients/artisans.
- Reconcile total repair cost, sale price, and difference by artisan and month.

Missing UI/reporting:

- Add repair import wizard.
- Add artisan mapping UI.
- Add legacy repair number search.
- Add repair profit/difference report by artisan and date range.

Completion criteria:

- Every old repair row is searchable or archived with a reason.
- Totals by artisan and month match Excel.
- Repair status and delivery state can be managed without Excel.

## `inventaire 2026.xlsx`

Current target tables:

- `Inventory`
- `InventoryCountSessions`
- `InventoryCountItems`
- `InventoryCountExtraItems`
- `InventoryCountAdjustments`
- `StorageLocations`
- `Categories`
- `MetalTypes`

Existing coverage:

- `Inventory` stores live product records, weights, quantities, costs, price, status, supplier, location, category, and barcode.
- Inventory count sessions can scan items, record missing/extra items, and create adjustments.

Missing schema or table work:

- Add an opening-stock/baseline import model if Excel represents grouped weights rather than individual products.
- Add `InventoryOpeningBatches` and `InventoryOpeningLines`, or formally use `InventoryCountSessions` with a `BASELINE` session type.
- Store Excel group/category/location labels before mapping them to `Categories` and `StorageLocations`.
- Store owner-approved mapping from Excel columns to product categories/locations.
- Store reconciliation totals by category, location, metal type, and total weight.

Missing managers/services:

- Implement inventory baseline analyzer.
- Classify Excel columns as location/category/group, not product rows.
- Publish either individual products, grouped stock baselines, or count adjustments based on owner decision.
- Prevent using a grouped Excel baseline as if it were scanned item-level inventory without review.

Missing UI/reporting:

- Add opening inventory import/reconciliation UI.
- Add mapping screen for Excel category/location names.
- Add report showing Excel baseline, database inventory, difference, and accepted adjustment.
- Add export for count result by supplier, metal type, category, location, and total.

Completion criteria:

- Every Excel stock group is mapped or archived.
- Database stock totals match the accepted Excel baseline.
- Future inventory counts compare against GoldShop data only.

## `HLM 2026.xlsx`

Current target tables that cover parts of the file:

- `Sales`
- `SaleItems`
- `ClientPayments`
- `MoneyTransactions`
- `Expenses`
- `RegisterSessions`
- `TreasuryLocations`
- `SupplierOperations`
- `OfficialSupplierOperations`

Existing coverage:

- Daily sales, client payments, cash movements, expenses, supplier movements, and sessions are stored in separate operational tables.

Missing schema or table work:

- Decide whether HLM is a report-only dashboard or an operational ledger.
- If report-only, add reporting views/materialized summaries for daily and monthly HLM metrics.
- If operational ledger, add `MonthlyManagementPeriods`, `DailyManagementRows`, and `ManagementAdjustments`.
- Add explicit fields for HLM-specific metrics such as PS/PA weight, revenue, OC/scrap weight, TPE, foreign currency, personal/company boxes, house/shop/location columns, taxes, zakat/sadaka, and manual observations.
- Add links from HLM rows back to source tables where possible.

Missing managers/services:

- Implement HLM summary manager that computes values from source tables first.
- Implement manual adjustment service for values that are not produced by source tables.
- Add reconciliation that compares generated HLM totals to historical Excel for the cutover period.
- Add validation that prevents double-counting sales/payment/expense movements.

Missing UI/reporting:

- Add monthly HLM dashboard.
- Add date/month filters.
- Add drill-down from each number to source transactions.
- Add export matching the HLM monthly recap.
- Add owner-adjustment UI with reason and audit.

Completion criteria:

- The owner can answer monthly revenue, gold movement, TPE, expenses, cashbox, and adjustment questions without opening Excel.
- Every HLM number is either computed from source data or comes from an audited manual adjustment.

## `PA Facture 2026.xlsx`

Current target tables that cover parts of the file:

- `SupplierOperations`
- `SupplierOperationLines`
- `Inventory`
- `OfficialSupplierOperations`
- `MoneyTransactions`

Existing coverage:

- Supplier and official supplier operations can store weights, amounts, document numbers, and descriptions.

Missing schema or table work:

- Decide whether PA invoices are supplier operations, official supplier operations, or a separate purchase invoice ledger.
- If separate, add `PurchaseInvoices` and `PurchaseInvoiceLines`.
- Required purchase invoice fields: invoice number, invoice date, supplier/official supplier, weight, unit price, amount HT, tax/fees if applicable, observation, source workbook/batch.
- Add monthly PA summary table or report view for weight and amount.
- Add links from purchase invoice lines to inventory items or supplier operation lines.

Missing managers/services:

- Implement PA invoice analyzer and staging.
- Implement publish to the chosen model.
- Implement monthly PA totals and reconciliation against Excel.
- Prevent PA amounts from being counted twice if the same purchase is already represented in supplier debt.

Missing UI/reporting:

- Add purchase invoice UI or official purchase invoice tab.
- Add monthly PA report by date range.
- Add export showing invoice number, weight, unit price, amount HT, and observation.

Completion criteria:

- PA monthly weight and amount can be reproduced from GoldShop.
- Each PA invoice is traceable to a source document or reviewed opening entry.

## `Ps 2026.xls`

Current target tables:

- `OfficialSuppliers`
- `OfficialSupplierOperations`
- `Sales`
- `SaleItems`
- `SupplierOperations`
- `Inventory`

Existing coverage:

- Official supplier operations can record incoming and outgoing official movements with weight, amount, unit price, metal type, document number, description, and monthly summaries.

Missing schema or table work:

- Add explicit PS/PA reconciliation source or report view if `OfficialSupplierOperations` is not enough.
- Link official outgoing operations to sales or sale-item aggregates when possible.
- Store monthly purchase weight, sale weight, and difference as a report result or reconciliation snapshot.
- Preserve source workbook references for imported historical PS rows.

Missing managers/services:

- Implement PS workbook analyzer and staging.
- Publish reviewed official incoming/outgoing rows.
- Compute monthly purchase/sale difference from source tables.
- Reconcile historical Excel monthly totals with GoldShop computed totals.

Missing UI/reporting:

- Add PA/PS reconciliation report.
- Add month filter and export.
- Add drill-down from monthly totals to official operations and sales.
- Add unresolved rows report.

Completion criteria:

- Monthly achat, vente, and diff totals match the accepted Excel totals.
- The report can be produced from database data only.

## Special Sheets In Supplier Workbook

Some sheets inside `Credit Fournisseurs 2026.xls` are not normal supplier debt sheets.

### TPE sheets

Missing:

- Decide if TPE is only a payment method or a separate settlement ledger.
- Add card/payment reference fields if settlement tracking is required.
- Add report for TPE amounts by date, card/reference, and settlement status.
- Link TPE movements to `Sales`, `ClientPayments`, or `MoneyTransactions`.

### OR Casse / scrap gold sheets

Missing:

- Decide if scrap gold is represented by `TreasuryMetals`, `Inventory` with `Scrap` status, or a new `ScrapGoldLedger`.
- Track purity, incoming weight, outgoing weight, loss, sale/consumption, and conversion.
- Add reconciliation by purity and date.

### BONO / special merchandise sheets

Missing:

- Decide if it is inventory, a supplier account, an official ledger, or archive-only.
- Add a target ledger only after the business meaning is confirmed.
- Keep sheet classified and excluded from supplier debt until mapped.

### Asset/private expense sheets

Missing:

- Decide if they belong in `Expenses`, `MoneyTransactions`, a private ledger, or archive-only.
- Avoid mixing non-shop assets with operational supplier debt.

## Final Acceptance Checklist

- [ ] Every workbook has a checksum and frozen source copy.
- [ ] Every sheet is classified.
- [ ] Every row is imported, ignored as total/note, invalid, or archive-only with reason.
- [ ] Every imported row has a mapping decision.
- [ ] Every publish is transactional and idempotent.
- [ ] Every workbook has a reconciliation report.
- [ ] Every report needed by the owner exists inside GoldShop.
- [ ] Excel files are read-only after signed cutover.
