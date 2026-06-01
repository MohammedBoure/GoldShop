from ..system_logger import log_methods
from .base import ClientPaymentBaseMixin
from .deletion import ClientPaymentDeletionMixin
from .operations import (
    attach_source_payment_to_operation,
    classify_payment_document_type,
    ensure_client_payment_receipt,
    ensure_versement_number,
    ensure_versement_operation,
    normalize_client_payment_number,
    normalize_document_number,
    PAIEMENT_VERSEMENT,
    VERSEMENT_LIBRE,
    VERSEMENT_POIDS,
    VERSEMENT_PRODUIT,
)
from .payments import ClientPaymentWriteMixin
from .queries import ClientPaymentReadMixin
from .versements import ClientVersementWorkflowMixin


@log_methods("ClientPaymentManager")
class ClientPaymentManager(
    ClientVersementWorkflowMixin,
    ClientPaymentWriteMixin,
    ClientPaymentReadMixin,
    ClientPaymentDeletionMixin,
    ClientPaymentBaseMixin,
):
    """Manage client payments, free balances, and ClientVersements workflows."""

    def __init__(self, db_instance):
        self.db = db_instance


__all__ = [
    "ClientPaymentManager",
    "attach_source_payment_to_operation",
    "classify_payment_document_type",
    "ensure_client_payment_receipt",
    "ensure_versement_number",
    "ensure_versement_operation",
    "normalize_client_payment_number",
    "normalize_document_number",
    "PAIEMENT_VERSEMENT",
    "VERSEMENT_LIBRE",
    "VERSEMENT_POIDS",
    "VERSEMENT_PRODUIT",
]
