"""Table-aligned manager entry point for ClientCommandPayments."""

from .client_commands_manager import ClientCommandsManager


class ClientCommandPaymentsManager(ClientCommandsManager):
    """Expose command-payment operations through the shared command manager API."""

