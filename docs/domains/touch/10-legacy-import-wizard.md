# Touch Legacy Import Wizard

This note documents the TUX-10 pass for the legacy supplier Excel import.

## Wizard Stages

The import dialog now guides the operator through these stages:

1. Choose file.
2. Analyze and stage preview.
3. Review scope.
4. Map supplier/account/metal/type.
5. Resolve `NEEDS_REVIEW`, `NEEDS_MAPPING`, `INVALID`, or `ERROR` rows.
6. Run reconciliation.
7. Publish the reconciled batch.
8. Export the reconciliation report.

Each stage explains what happened, what the user must decide, and what the next action will do.

## Touch Rules

- The content is inside a `QScrollArea`; navigation, keyboard, and close buttons stay in a fixed footer.
- `Retour`, `Suivant`, `Clavier`, and `Fermer` use touch-sized buttons.
- Mapping fields use touch-sized inputs.
- Reference purity uses the virtual numeric pad.
- Notes and override reason can be edited with the virtual keyboard.

## Publication Guards

- Publication is blocked while visible preview rows remain in `NEEDS_REVIEW`, `NEEDS_MAPPING`, `INVALID`, or `ERROR`.
- Override publication requires a written reason before any confirmation dialog appears.
- Override then asks for an extra confirmation before the normal publication confirmation.
- Publishing still delegates to the database manager, preserving permission and transaction checks.

## Tests

Covered by `test.suppliers.test_legacy_import_dialog`.
