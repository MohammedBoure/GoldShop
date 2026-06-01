import unittest

from database.versement_operations import (
    CREDIT_CLIENT,
    FACTURE_VENTE,
    PAIEMENT_VERSEMENT,
    VERSEMENT_DOCUMENT,
    VERSEMENT_LIBRE,
    ensure_client_payment_receipt,
    ensure_credit_client_number,
    ensure_facture_number,
    ensure_versement_number,
    format_facture_number,
    format_versement_document_number,
    normalize_document_number,
)
from test.support import ScriptedCursor


class DocumentNumberingSequenceTests(unittest.TestCase):
    def test_facture_number_uses_facture_sequence_only(self):
        cursor = ScriptedCursor(responses=[None, None, {"facture_sequence": 1}])

        self.assertEqual(ensure_facture_number(cursor, sale_id=10), (1, "F-000001"))

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("ClientFactureDocumentSequence", statements)
        self.assertNotIn("ClientVersementDocumentSequence", statements)
        self.assertNotIn("ClientVersementReceiptSequence", statements)
        self.assertEqual(cursor.executed[-1][1], (1, "F-000001", 10))

    def test_existing_facture_number_is_preserved_without_reserving(self):
        cursor = ScriptedCursor(responses=[{"facture_sequence": 7, "facture_number": "F-000007"}])

        self.assertEqual(ensure_facture_number(cursor, sale_id=22), (7, "F-000007"))
        self.assertEqual(len(cursor.executed), 1)

    def test_versement_number_uses_versement_sequence_only(self):
        cursor = ScriptedCursor(responses=[None, None, {"versement_sequence": 1}])

        self.assertEqual(
            ensure_versement_number(cursor, versement_id=5, document_type=VERSEMENT_LIBRE),
            (1, "V-000001"),
        )

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("ClientVersementDocumentSequence", statements)
        self.assertNotIn("ClientFactureDocumentSequence", statements)
        self.assertNotIn("ClientVersementReceiptSequence", statements)
        self.assertEqual(cursor.executed[-1][1], (1, "V-000001", 5))

    def test_legacy_client_payment_versements_share_document_sequence(self):
        cursor = ScriptedCursor(responses=[None, {"receipt_sequence": 2}, None, {"receipt_sequence": 3}])

        self.assertEqual(ensure_client_payment_receipt(cursor, VERSEMENT_LIBRE), (2, "V-000002"))
        self.assertEqual(ensure_client_payment_receipt(cursor, "VERSEMENT_PRODUIT"), (3, "V-000003"))

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("ClientVersementDocumentSequence", statements)
        self.assertNotIn("ClientVersementReceiptSequence", statements)

    def test_existing_versement_number_is_preserved_without_reserving(self):
        cursor = ScriptedCursor(responses=[{"versement_sequence": 12, "versement_number": "V-000012"}])

        self.assertEqual(ensure_versement_number(cursor, versement_id=9), (12, "V-000012"))
        self.assertEqual(len(cursor.executed), 1)

    def test_internal_versement_payment_does_not_consume_document_sequence(self):
        cursor = ScriptedCursor()

        self.assertEqual(
            ensure_versement_number(cursor, versement_id=9, document_type=PAIEMENT_VERSEMENT),
            (None, ""),
        )
        self.assertEqual(ensure_client_payment_receipt(cursor, PAIEMENT_VERSEMENT), (None, ""))
        self.assertEqual(cursor.executed, [])

    def test_facture_and_credit_are_rejected_by_versement_numbering(self):
        cursor = ScriptedCursor()

        self.assertEqual(
            ensure_versement_number(cursor, versement_id=9, document_type=FACTURE_VENTE),
            (None, ""),
        )
        self.assertEqual(
            ensure_versement_number(cursor, versement_id=9, document_type=CREDIT_CLIENT),
            (None, ""),
        )
        self.assertEqual(cursor.executed, [])

    def test_credit_client_uses_credit_sequence_only(self):
        cursor = ScriptedCursor(responses=[None, {"credit_sequence": 3}])

        self.assertEqual(ensure_credit_client_number(cursor), (3, "CC-000003"))

        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertIn("ClientCreditReceiptSequence", statements)
        self.assertNotIn("ClientFactureDocumentSequence", statements)
        self.assertNotIn("ClientVersementDocumentSequence", statements)

    def test_document_number_formatting_keeps_sequences_separate(self):
        self.assertEqual(format_facture_number(1), "F-000001")
        self.assertEqual(format_versement_document_number(1), "V-000001")
        self.assertEqual(normalize_document_number(CREDIT_CLIENT, 1), "CC-000001")
        self.assertEqual(normalize_document_number(PAIEMENT_VERSEMENT, 1), "")
        self.assertEqual(normalize_document_number(VERSEMENT_DOCUMENT, 4), "V-000004")


if __name__ == "__main__":
    unittest.main()
