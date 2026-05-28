# Touch Auth Workflow

GoldShop login and account switching are designed to work without a physical keyboard.

## Login Dialog

- The username and password fields use touch-sized inputs.
- The `Clavier` button opens the virtual keyboard for the focused field.
- The password field has an `Afficher/Masquer` button so the user can verify input on a touch screen.
- License details are hidden after activation; during trial or expired states the request code remains copyable.
- Login errors show a clear banner and a dialog explaining the next action:
  - missing username or password,
  - disabled account,
  - account without usable permissions,
  - invalid username or password.

## Saved Accounts

Saved accounts are stored locally in `runtime/saved_accounts.json`. Passwords use Windows DPAPI when available and fall back to compatibility encoding only when DPAPI cannot be used.

The account switcher shows saved accounts in large touch rows. A saved account can be used directly only when:

- the saved password can be read,
- the account is still active,
- authentication succeeds,
- the account is `Admin` or has at least one permission.

Adding an account opens the same touch login dialog, then stores the account for direct switching.

## Manual Touch Check

1. Start GoldShop and open the login dialog.
2. Tap `Clavier`, enter username and password, then hide/show the password.
3. Sign in with `Se connecter`.
4. Open `Compte` from the main window.
5. Select a saved account row and tap `Entrer`.
6. Confirm that the window switches user without restarting the application.
7. Try a disabled or permissionless user and confirm the warning explains what to do.
