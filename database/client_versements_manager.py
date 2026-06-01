"""Table-aligned manager for ClientVersements workflows.

The legacy ClientPaymentManager still owns the implementation because it also
contains compatibility paths for older ClientPayments rows. This class gives
new code a name that matches the top-level ClientVersements table without
breaking existing imports.
"""

from .client_payment_manager import ClientPaymentManager


class ClientVersementsManager(ClientPaymentManager):
    """Manage ClientVersements documents and their related payment workflows."""

