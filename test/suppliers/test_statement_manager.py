import datetime
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from database import LabDataManager
from database.supplier_statement_manager import SupplierStatementManager
from test.support import FakeConnection, FakeDB, ScriptedCursor


SUPPLIER = {"id": 2, "name": "Supplier Anonymous", "base_purity": Decimal("750")}
ACCOUNTS = [
    {
        "id": 10, "code": "LOCAL", "name": "Locale", "reference_purity": Decimal("750"),
        "reference_metal_name": "Gold", "metal_category": "GOLD", "is_active": True,
    },
    {
        "id": 11, "code": "IMPORT", "name": "Import", "reference_purity": Decimal("750"),
        "reference_metal_name": "Gold", "metal_category": "GOLD", "is_active": True,
    },
    {
        "id": 12, "code": "DEFAULT", "name": "Default", "reference_purity": Decimal("750"),
        "reference_metal_name": "Gold", "metal_category": "GOLD", "is_active": True,
    },
]

ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}


class AuthorizedStatementMixin:
    def setUp(self):
        permission_patch = patch(
            "database.supplier_statement_manager.require_supplier_permission",
            return_value=ADMIN,
        )
        permission_patch.start()
        self.addCleanup(permission_patch.stop)


def transaction(trans_id, account_id, date, operation_id=None, weight=0, money=0):
    return {
        "id": trans_id,
        "supplier_id": 2,
        "supplier_account_id": account_id,
        "operation_id": operation_id,
        "transaction_date": date,
        "type": "PURCHASE_MONEY" if money else "PURCHASE_METAL",
        "metal_type_id": 1 if weight else None,
        "currency_id": 1 if money else None,
        "accounted_weight_credit": Decimal(str(weight)),
        "accounted_weight_debit": Decimal("0"),
        "amount_credit": Decimal(str(money)),
        "amount_debit": Decimal("0"),
        "resolved_metal_type_id": 1,
        "metal_category": "GOLD",
        "purity_value": Decimal("750"),
        "amount": Decimal(str(weight or money)),
        "description": "source ledger",
    }


def line(operation_id, account_id, code, operation_date, source="MANUAL", status="POSTED"):
    return {
        "operation_id": operation_id,
        "operation_date": operation_date,
        "operation_type": "GOODS_RECEIPT",
        "description": "Daily receipt",
        "status": status,
        "source_kind": source,
        "legacy_batch_id": 31 if source == "LEGACY_IMPORT" else None,
        "reversed_operation_id": None,
        "supplier_account_id": account_id,
        "account_code": code,
        "account_name": code.title(),
        "reference_purity": Decimal("750"),
        "reference_metal_name": "Gold",
        "line_id": operation_id + 1000,
        "line_type": "GOODS_RECEIPT",
        "item_description": "Bracelet",
        "input_purity": Decimal("710"),
        "raw_weight": Decimal("10"),
        "accounted_weight": Decimal("9.467"),
        "labor_price_per_gram": Decimal("8"),
        "labor_amount": Decimal("80"),
        "money_amount": Decimal("80"),
        "amount_difference": Decimal("0"),
        "requires_review": False,
        "source_row_reference": "LegacyImportRows:7" if source == "LEGACY_IMPORT" else None,
    }


class SupplierStatementManagerTests(AuthorizedStatementMixin, unittest.TestCase):
    def make_statement_manager(self, transactions, operation_lines, initial=None):
        cursor = ScriptedCursor(
            responses=[
                SUPPLIER,
                ACCOUNTS,
                initial or [],
                transactions,
                operation_lines,
            ]
        )
        return SupplierStatementManager(FakeDB(FakeConnection(cursor))), cursor

    def test_central_facade_exposes_supplier_statement_service(self):
        managers = LabDataManager(FakeDB())

        self.assertIsInstance(managers.supplier_statements, SupplierStatementManager)

    def test_statement_combines_opening_new_operations_and_legacy_running_balances(self):
        transactions = [
            transaction(1, 10, datetime.date(2026, 1, 5), operation_id=90, weight=2),
            transaction(2, 10, datetime.date(2026, 2, 3), operation_id=101, weight=9.467),
            transaction(3, 10, datetime.date(2026, 2, 3), operation_id=101, money=80),
            transaction(4, None, datetime.date(2026, 2, 4), money=20),
            transaction(5, 11, datetime.date(2026, 2, 5), operation_id=102, weight=3),
        ]
        operations = [
            line(101, 10, "LOCAL", datetime.date(2026, 2, 3), source="LEGACY_IMPORT"),
            line(102, 11, "IMPORT", datetime.date(2026, 2, 5)),
        ]
        initial = [
            {
                "supplier_account_id": 10, "initial_amount": Decimal("1"),
                "metal_type_id": 1, "currency_id": None, "metal_category": "GOLD",
            },
            {
                "supplier_account_id": 10, "initial_amount": Decimal("10"),
                "metal_type_id": None, "currency_id": 1,
            },
        ]
        manager, _cursor = self.make_statement_manager(transactions, operations, initial)

        statement = manager.get_supplier_statement(2, "2026-02-01", "2026-02-28", user_id=9)

        self.assertEqual(statement["opening_balance"]["gold_weight"], Decimal("3.000"))
        self.assertEqual(statement["opening_balance"]["money_dzd"], Decimal("10.00"))
        self.assertEqual(statement["closing_balance"]["gold_weight"], Decimal("15.467"))
        self.assertEqual(statement["closing_balance"]["money_dzd"], Decimal("110.00"))
        self.assertEqual([row["account_code"] for row in statement["documents"]], ["LOCAL", "DEFAULT", "IMPORT"])
        self.assertTrue(statement["documents"][0]["is_imported"])
        self.assertEqual(statement["documents"][0]["source_label"], "Crédit fournisseur")
        self.assertEqual(statement["documents"][2]["source_label"], "Normal")
        self.assertEqual(statement["documents"][1]["source_kind"], "LEGACY_TRANSACTION")
        self.assertEqual(statement["documents"][1]["source_label"], "Crédit fournisseur")
        self.assertEqual(statement["rows"][0]["running_gold_weight"], Decimal("12.467"))
        self.assertTrue(all(query.lstrip().upper().startswith("SELECT") for query, _params in _cursor.executed))

    def test_local_filter_excludes_import_and_default_legacy_rows(self):
        transactions = [
            transaction(2, 10, datetime.date(2026, 2, 3), operation_id=101, weight=2),
            transaction(3, 10, datetime.date(2026, 2, 3), operation_id=101, money=16),
            transaction(4, None, datetime.date(2026, 2, 4), money=20),
            transaction(5, 11, datetime.date(2026, 2, 5), operation_id=102, weight=3),
        ]
        manager, cursor = self.make_statement_manager(
            transactions,
            [line(101, 10, "LOCAL", datetime.date(2026, 2, 3))],
        )

        statement = manager.get_supplier_statement(2, "2026-02-01", "2026-02-28", 10, user_id=9)

        self.assertEqual(len(statement["documents"]), 1)
        self.assertEqual(statement["closing_balance"]["gold_weight"], Decimal("2.000"))
        self.assertEqual(statement["closing_balance"]["money_dzd"], Decimal("16.00"))
        self.assertFalse(statement["includes_legacy"])
        self.assertEqual(cursor.executed[-1][1], (2, datetime.date(2026, 2, 1), datetime.date(2026, 2, 28), 10))

    def test_review_and_reversed_state_remain_visible_without_balance_effect(self):
        draft = line(201, 10, "LOCAL", datetime.date(2026, 2, 2), status="REVERSED")
        draft["requires_review"] = True
        draft["reversed_operation_id"] = 100
        manager, _cursor = self.make_statement_manager([], [draft])

        statement = manager.get_supplier_statement(2, "2026-02-01", "2026-02-28", 10, user_id=9)

        document = statement["documents"][0]
        self.assertTrue(document["requires_review"])
        self.assertTrue(document["is_corrected"])
        self.assertEqual(statement["closing_balance"]["gold_weight"], Decimal("0.000"))


class SupplierPayableSummaryTests(AuthorizedStatementMixin, unittest.TestCase):
    def test_summary_converts_original_gold_by_account_purity_to_750(self):
        suppliers = [{"id": 2, "name": "Supplier A", "base_purity": 750}]
        accounts = [
            {"id": 10, "supplier_id": 2, "code": "LOCAL", "name": "Local", "reference_purity": 875},
            {"id": 11, "supplier_id": 2, "code": "IMPORT", "name": "Import", "reference_purity": 750},
        ]
        transactions = [
            transaction(1, 10, datetime.date(2026, 1, 1), weight=10),
            transaction(2, 11, datetime.date(2026, 1, 1), weight=3),
            transaction(3, 11, datetime.date(2026, 1, 1), money=100),
        ]
        cursor = ScriptedCursor(responses=[suppliers, accounts, [], transactions])
        manager = SupplierStatementManager(FakeDB(FakeConnection(cursor)))

        report = manager.get_supplier_debt_summary(user_id=9)
        rows = {row["account_code"]: row for row in report["rows"]}

        self.assertEqual(rows["LOCAL"]["gold_weight"], Decimal("10.000"))
        self.assertEqual(rows["LOCAL"]["gold_equivalent_750"], Decimal("11.667"))
        self.assertEqual(report["totals"]["gold_equivalent_750"], Decimal("14.667"))
        self.assertEqual(report["totals"]["money_dzd"], Decimal("100.00"))
        self.assertTrue(all(query.lstrip().upper().startswith("SELECT") for query, _params in cursor.executed))


class SupplierStatementExportTests(AuthorizedStatementMixin, unittest.TestCase):
    def setUp(self):
        AuthorizedStatementMixin.setUp(self)
        self.manager = SupplierStatementManager(FakeDB())
        self.manager._require_export_permission = lambda _user_id: None

    def test_statement_export_contains_reviewable_commercial_columns(self):
        statement = {
            "supplier": {"name": "Anonymous Supplier"},
            "account": {"code": "LOCAL", "reference_purity": 750},
            "start_date": datetime.date(2026, 1, 1),
            "end_date": datetime.date(2026, 1, 31),
            "opening_balance": self.manager._empty_balance(),
            "closing_balance": self.manager._empty_balance(),
            "rows": [{
                "operation_date": "2026-01-02", "operation_number": "SUP-000001",
                "status": "POSTED", "source_kind": "LEGACY_IMPORT", "account_code": "LOCAL",
                "operation_type": "GOODS_RECEIPT", "item_description": "Anonymous item",
                "raw_weight": Decimal("2.000"), "input_purity": Decimal("750"),
                "accounted_weight": Decimal("2.000"), "labor_price_per_gram": Decimal("8"),
                "labor_amount": Decimal("16"), "money_amount": Decimal("16"),
                "amount_difference": Decimal("0"), "requires_review": False,
                "weight_delta": Decimal("2"), "money_delta": Decimal("16"),
                "running_gold_weight": Decimal("2"), "running_silver_weight": Decimal("0"),
                "running_money_dzd": Decimal("16"), "source_row_reference": "LegacyImportRows:1",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "statement.xlsx"

            self.manager.export_statement_xlsx(statement, path, user_id=9)

            sheet = load_workbook(path).active
            values = [cell.value for cell in sheet[9]]
            self.assertIn("Raw weight", values)
            self.assertIn("Afacon / g", values)
            self.assertEqual(sheet["B1"].value, "Anonymous Supplier")
            self.assertEqual(sheet["D10"].value, "LEGACY_IMPORT")

    def test_reconciliation_export_carries_pass_or_fail_and_differences(self):
        report = {
            "batch_id": 31, "publication_mode": "HISTORICAL_ROWS",
            "weight_tolerance": "0.001", "money_tolerance": "0.01",
            "accepted_row_count": 1, "rejected_row_count": 0,
            "out_of_scope_row_count": 0, "rejected_rows": [],
            "tolerance_violations": ["Row 1 money difference exceeds tolerance."],
            "groups": [{"account_code": "LOCAL", "raw_weight": "2", "accounted_weight": "2",
                        "source_accounted_weight": "2", "weight_difference": "0",
                        "weight_balance_delta": "-2", "money_amount": "20",
                        "labor_amount": "16", "fixing_amount": "0",
                        "money_difference": "4", "money_balance_delta": "0"}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reconciliation.xlsx"

            self.manager.export_reconciliation_xlsx(report, path, user_id=9)

            sheet = load_workbook(path).active
            self.assertEqual(sheet["B1"].value, "FAIL")
            self.assertEqual(sheet["A11"].value, "LOCAL")
            self.assertIn("Weight ledger delta", [cell.value for cell in sheet[10]])


if __name__ == "__main__":
    unittest.main()
