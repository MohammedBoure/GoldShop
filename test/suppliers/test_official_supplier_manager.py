import unittest
from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pandas as pd

from database import LabDataManager
import database.official_supplier_manager as official_module
from database.official_supplier_manager import OfficialSupplierManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


class OfficialSupplierManagerTests(unittest.TestCase):
    def _queries(self, cursor):
        return "\n".join(query for query, _params in cursor.executed)

    def test_lab_data_manager_exposes_official_supplier_manager(self):
        manager = LabDataManager(MagicMock())

        self.assertIsInstance(manager.official_suppliers, official_module.OfficialSupplierManager)

    def test_create_official_supplier_inserts_register_row(self):
        cursor = ScriptedCursor(lastrowid=42)
        conn = FakeConnection(cursor)
        manager = OfficialSupplierManager(FakeDB(conn))

        official_id = manager.create_official_supplier(
            name="Fournisseur officiel",
            supplier_id=7,
            official_code="PS-2026",
            tax_identifier="NIF-001",
            user_id=3,
        )

        query, params = cursor.executed[0]
        self.assertEqual(official_id, 42)
        self.assertIn("INSERT INTO OfficialSuppliers", query)
        self.assertEqual(params[0], 7)
        self.assertEqual(params[1], "PS-2026")
        self.assertEqual(params[2], "Fournisseur officiel")
        self.assertEqual(params[4], "NIF-001")
        self.assertEqual(params[-1], 3)
        self.assertEqual(conn.commits, 1)

    def test_record_signed_weight_stores_positive_weight_with_outgoing_type(self):
        cursor = ScriptedCursor(lastrowid=88)
        conn = FakeConnection(cursor)
        manager = OfficialSupplierManager(FakeDB(conn))

        operation_id = manager.record_operation(
            official_supplier_id=5,
            operation_type=None,
            weight_g="-12.345",
            amount_da="1000",
            operation_date="2026-01-06",
            description="Vente officielle",
            source_kind="import",
            user_id=9,
        )

        query, params = cursor.executed[0]
        self.assertEqual(operation_id, 88)
        self.assertIn("INSERT INTO OfficialSupplierOperations", query)
        self.assertIsNone(params[0])
        self.assertEqual(params[2], "OUTGOING")
        self.assertEqual(params[4], Decimal("12.345"))
        self.assertEqual(params[5], Decimal("1000.00"))
        self.assertEqual(params[9], "IMPORT")
        self.assertEqual(conn.commits, 1)

    def test_outgoing_operation_is_global_without_supplier_link(self):
        cursor = ScriptedCursor(lastrowid=89)
        conn = FakeConnection(cursor)
        manager = OfficialSupplierManager(FakeDB(conn))

        operation_id = manager.record_outgoing(weight_g="3.500", amount_da="2500")

        _query, params = cursor.executed[0]
        self.assertEqual(operation_id, 89)
        self.assertIsNone(params[0])
        self.assertEqual(params[2], "OUTGOING")
        self.assertEqual(params[4], Decimal("3.500"))

    def test_incoming_operation_requires_supplier_link(self):
        manager = OfficialSupplierManager(FakeDB())

        self.assertIsNone(manager.record_incoming(None, weight_g="3.500"))

    def test_monthly_summary_calculates_incoming_outgoing_and_net_columns(self):
        expected = [{
            "official_supplier_id": 5,
            "incoming_weight_g": Decimal("750.000"),
            "outgoing_weight_g": Decimal("302.270"),
            "net_weight_g": Decimal("447.730"),
        }]
        cursor = ScriptedCursor(responses=[expected])
        conn = FakeConnection(cursor)
        manager = OfficialSupplierManager(FakeDB(conn))

        rows = manager.get_monthly_summary(year=2026, month=2, official_supplier_id=5)

        query, params = cursor.executed[0]
        self.assertEqual(rows, expected)
        self.assertIn("YEAR(oso.operation_date) = %s", query)
        self.assertIn("MONTH(oso.operation_date) = %s", query)
        self.assertIn("ELSE -oso.weight_g", query)
        self.assertEqual(params, (5, 2026, 2))

    def test_totals_support_global_date_range_filters(self):
        expected = {
            "incoming_weight_g": Decimal("900.000"),
            "outgoing_weight_g": Decimal("300.000"),
            "net_weight_g": Decimal("600.000"),
        }
        cursor = ScriptedCursor(responses=[expected])
        conn = FakeConnection(cursor)
        manager = OfficialSupplierManager(FakeDB(conn))

        totals = manager.get_totals(start_date="2026-01-01", end_date="2026-01-31")

        query, params = cursor.executed[0]
        self.assertEqual(totals, expected)
        self.assertIn("DATE(operation_date) >= %s", query)
        self.assertIn("DATE(operation_date) <= %s", query)
        self.assertEqual(params, ("2026-01-01", "2026-01-31"))

    def test_parse_ps_dataframe_reads_date_weight_observation_rows(self):
        frame = pd.DataFrame(
            [
                [None, "Date", "Poids", "Observation"],
                [None, datetime(2026, 1, 1), Decimal("2.160"), "Achat bague"],
                [None, datetime(2026, 1, 6), Decimal("-60.750"), "Vente semaine"],
                [None, None, "Achat 2026", None],
            ]
        )

        rows = OfficialSupplierManager.parse_ps_dataframe(frame, source_label="Ps 2026")

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["operation_type"], "INCOMING")
        self.assertEqual(rows[0]["weight_g"], Decimal("2.160"))
        self.assertEqual(rows[0]["description"], "Achat bague")
        self.assertEqual(rows[1]["operation_type"], "OUTGOING")
        self.assertEqual(rows[1]["weight_g"], Decimal("60.750"))
        self.assertIn("raw_weight=-60.750", rows[1]["notes"])

    def test_list_operations_applies_supplier_type_date_and_search_filters(self):
        expected = [{"id": 1, "operation_type": "INCOMING"}]
        cursor = ScriptedCursor(responses=[expected])
        conn = FakeConnection(cursor)
        manager = OfficialSupplierManager(FakeDB(conn))

        rows = manager.list_operations(
            official_supplier_id=5,
            operation_type="achat",
            start_date="2026-01-01",
            end_date="2026-01-31",
            search_text="Afacon",
            limit=25,
            offset=50,
        )

        query, params = cursor.executed[0]
        self.assertEqual(rows, expected)
        self.assertIn("oso.official_supplier_id = %s", query)
        self.assertIn("oso.operation_type = %s", query)
        self.assertIn("oso.description LIKE %s", query)
        self.assertEqual(params, (5, "INCOMING", "2026-01-01", "2026-01-31", "%Afacon%", "%Afacon%", "%Afacon%", "%Afacon%", 25, 50))


if __name__ == "__main__":
    unittest.main()
