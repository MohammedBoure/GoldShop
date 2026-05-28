# Touch Settings And Permissions

This document records the `TUX-12` behavior for administering GoldShop from a touch screen.

## Users

- The users page exposes touch-sized search, form, permission, save, delete, and profile buttons.
- Text entry paths provide `Clavier` buttons for account search, account details, and permission search.
- The password field remains masked by default and can be revealed temporarily with `Afficher/Masquer`.
- Creating or editing a user shows a permission change summary before saving when permissions differ.

## Permissions

- The permission tree supports touch-sized search, large permission view, expand/collapse, allow all, and remove all actions.
- The large permission dialog includes a `Clavier` button for search and touch-sized validation controls.
- Sensitive permission changes require explicit confirmation. Sensitive keys include administration, user-management, permission, import, publish, and override actions.
- The summary lists permissions added and removed, including the technical key, before the save is committed.

## Sensitive Settings

- Web API passwords, DuckDNS tokens, and backup ZIP passwords are masked by default.
- Each sensitive field has a temporary reveal button and a `Clavier` button for touch input.
- Messages and status labels avoid displaying raw secrets.

## Validation Coverage

- `test.interface.test_users_management_view` covers touch controls, permission summaries, and sensitive permission confirmation.
- `test.interface.test_settings` covers web password masking and secret reveal toggles.
