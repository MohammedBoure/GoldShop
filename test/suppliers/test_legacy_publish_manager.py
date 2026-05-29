import json
import unittest

from database import LabDataManager
from database.legacy_supplier_publish_manager import LegacySupplierPublishManager
from test.support import FakeConnection, FakeDB


ADMIN = {"id": 9, "role": "Admin", "is_active": True, "permissions": "[]"}
BATCH = {"id": 31, "status": "STAGED", "publication_mode": None, "cutoff_date": None, "published_at": None}


def ready_row(
    row_id,
    section,
    account_code,
    raw_weight=10,
    labor=8,
    money=80,
    operation_type="GOODS_RECEIPT",
    input_purity=None,
    fixing_price=None,
):
    normalized = {
        "operation_date": "2026-01-02",
        "raw_weight": str(raw_weight),
        "labor_price_per_gram": str(labor),
        "money_amount": str(money),
    }
    if input_purity is not None:
        normalized["input_purity"] = str(input_purity)
    if fixing_price is not None:
        normalized["fixing_price_per_gram"] = str(fixing_price)
    return {
        "id": row_id,
        "batch_id": 31,
        "sheet_name": "Supplier Anonymous",
        "sheet_classification": "SUPPLIER_CANDIDATE",
        "section_hint": section,
        "row_number": row_id + 1,
        "normalized_values_json": json.dumps(normalized),
        "proposed_operation_type": operation_type,
        "proposed_supplier_id": None,
        "proposed_supplier_name": "Supplier Anonymous",
        "proposed_supplier_account_id": None,
        "proposed_account_code": account_code,
        "proposed_reference_metal_type_id": 1,
        "proposed_reference_purity": 750,
        "validation_status": "READY",
        "validation_message": "Reviewed",
        "published_operation_id": None,
        "published_sale_id": None,
        "published_payment_id": None,
    }


class PublishCursor:
    def __init__(
        self, rows, batch=None, fail_fragment=None, fail_occurrence=1,
        existing_supplier=None, existing_account=None, user=None
    ):
        self.rows = list(rows)
        self.batch = dict(batch or BATCH)
        self.fail_fragment = fail_fragment
        self.fail_occurrence = fail_occurrence
        self.existing_supplier = existing_supplier
        self.existing_account = existing_account
        self.user = user or ADMIN
        self.failure_seen = 0
        self.executed = []
        self._active = []
        self.lastrowid = 1
        self.rowcount = 1
        self._next_supplier_id = 50
        self._next_account_id = 60
        self._next_operation_id = 100

    def execute(self, query, params=None):
        self.executed.append((query, params))
        normalized = " ".join(query.split())
        if self.fail_fragment and self.fail_fragment in normalized:
            self.failure_seen += 1
            if self.failure_seen == self.fail_occurrence:
                raise RuntimeError("forced publication failure")
        self._active = []
        self.rowcount = 1
        if "FROM Users" in normalized:
            self._active = self.user
        elif "FROM LegacyImportBatches" in normalized:
            self._active = self.batch
        elif "FROM LegacyImportRows" in normalized:
            self._active = self.rows
        elif "SELECT id, is_active FROM Suppliers" in normalized:
            self._active = self.existing_supplier
        elif normalized.startswith("INSERT INTO Suppliers"):
            self.lastrowid = self._next_supplier_id
            self._next_supplier_id += 1
        elif "FROM SupplierAccounts" in normalized:
            self._active = self.existing_account
        elif normalized.startswith("INSERT INTO SupplierAccounts"):
            self.lastrowid = self._next_account_id
            self._next_account_id += 1
        elif normalized.startswith("INSERT INTO SupplierOperations"):
            self.lastrowid = self._next_operation_id
            self._next_operation_id += 1
        elif normalized.startswith("UPDATE LegacyImportBatches"):
            self.batch["status"] = "PUBLISHED"

    def fetchone(self):
        return self._active if not isinstance(self._active, list) else (
            self._active[0] if self._active else None
        )

    def fetchall(self):
        return list(self._active) if isinstance(self._active, list) else []


class LegacySupplierPublishManagerTests(unittest.TestCase):
    def make_manager(
        self, rows, batch=None, fail_fragment=None, fail_occurrence=1,
        existing_supplier=None, existing_account=None, user=None
    ):
        cursor = PublishCursor(
            rows, batch, fail_fragment, fail_occurrence, existing_supplier, existing_account, user
        )
        connection = FakeConnection(cursor)
        return LegacySupplierPublishManager(FakeDB(connection)), cursor, connection

    def test_central_manager_exposes_publish_service(self):
        managers = LabDataManager(FakeDB())

        self.assertIsInstance(managers.legacy_supplier_publish, LegacySupplierPublishManager)

    def test_reconciliation_reports_two_accounts_and_visible_totals(self):
        manager, _cursor, _connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL"), ready_row(2, "IMPORT", "IMPORT", raw_weight=2, money=16)]
        )

        success, message, report = manager.get_reconciliation_report(
            31, 9, "HISTORICAL_ROWS"
        )

        self.assertTrue(success, message)
        self.assertEqual(report["accepted_row_count"], 2)
        self.assertEqual(len(report["groups"]), 2)
        self.assertEqual(report["summary"]["raw_weight"], manager._weight(12))
        self.assertEqual(report["summary"]["money_amount"], manager._money(96))
        self.assertTrue(report["can_publish_without_override"])

    def test_successful_publish_posts_multiple_rows_under_local_and_import(self):
        rows = [
            ready_row(1, "LOCAL", "LOCAL"),
            ready_row(2, "LOCAL", "LOCAL", raw_weight=2, money=16),
            ready_row(3, "IMPORT", "IMPORT", raw_weight=3, money=24),
            {
                "id": 4,
                "sheet_classification": "OUT_OF_SCOPE",
                "validation_status": "OUT_OF_SCOPE",
                "row_number": 0,
            },
        ]
        manager, cursor, connection = self.make_manager(rows)

        success, message, report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertTrue(success, message)
        self.assertEqual(report["accepted_row_count"], 3)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertEqual(sql.count("INSERT INTO Suppliers"), 1)
        self.assertEqual(sql.count("INSERT INTO SupplierAccounts"), 2)
        self.assertEqual(sql.count("INSERT INTO SupplierOperations"), 3)
        self.assertEqual(sql.count("INSERT INTO SupplierTransactions"), 6)
        self.assertEqual(sql.count("UPDATE LegacySupplierCreditRows"), 3)
        self.assertIn("INSERT INTO SystemLogs", sql)
        self.assertNotIn("TPE", sql)
        self.assertEqual(connection.commits, 1)

    def test_historical_settlements_publish_net_balances_without_current_treasury_effects(self):
        rows = [
            ready_row(1, "LOCAL", "LOCAL", raw_weight=20, money=160),
            ready_row(2, "LOCAL", "LOCAL", raw_weight=0, labor=0, money=20, operation_type="CASH_PAYMENT"),
            ready_row(
                3, "LOCAL", "LOCAL", raw_weight=10, labor=0, money=0,
                operation_type="METAL_PAYMENT", input_purity=710,
            ),
            ready_row(
                4, "LOCAL", "LOCAL", raw_weight=2, labor=0, money=300,
                operation_type="METAL_FIXING_PAYMENT", input_purity=750, fixing_price=150,
            ),
            ready_row(
                5, "LOCAL", "LOCAL", raw_weight=1, labor=0, money=0,
                operation_type="RETURN_TO_SUPPLIER", input_purity=750,
            ),
        ]
        manager, cursor, connection = self.make_manager(rows)

        success, message, report = manager.get_reconciliation_report(31, 9, "HISTORICAL_ROWS")

        self.assertTrue(success, message)
        self.assertEqual(report["summary"]["weight_balance_delta"], manager._weight("7.533"))
        self.assertEqual(report["summary"]["money_balance_delta"], manager._money("140"))
        self.assertEqual(report["summary"]["fixing_amount"], manager._money("300"))
        self.assertFalse(report["tolerance_violations"])

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertTrue(success, message)
        statements = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("MoneyTransactions", statements)
        self.assertNotIn("TreasuryMetals", statements)
        self.assertEqual(statements.count("INSERT INTO SupplierOperations"), 5)
        self.assertEqual(statements.count("INSERT INTO SupplierTransactions"), 6)
        line_params = [
            params for query, params in cursor.executed
            if "INSERT INTO SupplierOperationLines" in query
        ]
        fixing = next(params for params in line_params if params[1] == "METAL_FIXING_PAYMENT")
        self.assertEqual(fixing[8], manager.ZERO.quantize(manager.MONEY_TOLERANCE))
        self.assertEqual(fixing[9], manager._money(150))
        self.assertTrue(any(params[1] == "ASSAY_ADJUSTMENT" for params in line_params))
        self.assertEqual(connection.commits, 1)

    def test_unmapped_or_needs_review_batch_rejects_before_operational_writes(self):
        row = ready_row(1, "LOCAL", "LOCAL")
        row["validation_status"] = "NEEDS_REVIEW"
        row["proposed_supplier_name"] = ""
        manager, cursor, connection = self.make_manager([row])

        success, message, report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("not mapped and READY", message)
        self.assertIsNone(report)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("INSERT INTO SupplierOperations", sql)
        self.assertNotIn("INSERT INTO Suppliers", sql)
        self.assertEqual(connection.rollbacks, 1)

    def test_client_credit_rows_are_not_published_as_supplier_operations(self):
        row = ready_row(1, "CLIENTS", "LOCAL")
        row["proposed_client_id"] = 27
        row["proposed_client_name"] = "Client Credit"
        manager, cursor, connection = self.make_manager([row])

        success, message, report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("not mapped and READY", message)
        self.assertIsNone(report)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("INSERT INTO SupplierOperations", sql)
        self.assertEqual(connection.rollbacks, 1)

    def test_inactive_mapped_supplier_is_refused_before_ledger_writes(self):
        row = ready_row(1, "LOCAL", "LOCAL")
        row["proposed_supplier_id"] = 55
        row["proposed_supplier_name"] = None
        manager, cursor, connection = self.make_manager(
            [row], existing_supplier={"id": 55, "is_active": False}
        )

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("unavailable or inactive", message)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("INSERT INTO SupplierOperations", sql)
        self.assertEqual(connection.rollbacks, 1)

    def test_inactive_supplier_with_proposed_name_is_not_duplicated(self):
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL")],
            existing_supplier={"id": 55, "is_active": False},
        )

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("inactive supplier", message)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertNotIn("INSERT INTO Suppliers", sql)
        self.assertNotIn("INSERT INTO SupplierOperations", sql)
        self.assertEqual(connection.rollbacks, 1)

    def test_inactive_existing_account_code_is_not_reused_for_publication(self):
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL")],
            existing_account={
                "id": 60,
                "supplier_id": 50,
                "code": "LOCAL",
                "reference_metal_type_id": 1,
                "reference_purity": 750,
                "is_active": False,
            },
        )

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("account is inactive", message)
        self.assertNotIn(
            "INSERT INTO SupplierOperations", "\n".join(query for query, _params in cursor.executed)
        )
        self.assertEqual(connection.rollbacks, 1)

    def test_second_publish_is_refused_without_duplicates(self):
        published = dict(BATCH, status="PUBLISHED", published_at="2026-05-26")
        manager, cursor, connection = self.make_manager([ready_row(1, "LOCAL", "LOCAL")], published)

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("already published", message)
        self.assertNotIn(
            "INSERT INTO SupplierOperations", "\n".join(query for query, _params in cursor.executed)
        )
        self.assertEqual(connection.rollbacks, 1)

    def test_mid_publish_failure_rolls_back_entire_batch(self):
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL"), ready_row(2, "LOCAL", "LOCAL", raw_weight=2, money=16)],
            fail_fragment="INSERT INTO SupplierOperations",
            fail_occurrence=2,
        )

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("forced publication failure", message)
        self.assertEqual(connection.commits, 0)
        self.assertEqual(connection.rollbacks, 1)
        self.assertNotIn(
            "UPDATE LegacyImportBatches", "\n".join(query for query, _params in cursor.executed)
        )

    def test_historical_payment_ledger_failure_rolls_back_without_publishing_batch(self):
        manager, cursor, connection = self.make_manager(
            [
                ready_row(
                    1, "LOCAL", "LOCAL", raw_weight=0, labor=0, money=20,
                    operation_type="CASH_PAYMENT",
                )
            ],
            fail_fragment="INSERT INTO SupplierTransactions",
        )

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("forced publication failure", message)
        self.assertEqual(connection.rollbacks, 1)
        self.assertEqual(connection.commits, 0)
        self.assertNotIn(
            "UPDATE LegacyImportBatches", "\n".join(query for query, _params in cursor.executed)
        )

    def test_money_difference_over_tolerance_requires_authorized_override(self):
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL", money=90)]
        )

        success, message, report = manager.get_reconciliation_report(31, 9, "HISTORICAL_ROWS")
        self.assertTrue(success, message)
        self.assertTrue(report["requires_override"])

        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")

        self.assertFalse(success)
        self.assertIn("override reason", message)
        self.assertNotIn(
            "INSERT INTO SupplierOperations", "\n".join(query for query, _params in cursor.executed)
        )
        self.assertEqual(connection.rollbacks, 1)

    def test_weight_difference_over_tolerance_blocks_publication(self):
        row = ready_row(1, "LOCAL", "LOCAL")
        row["normalized_values_json"] = (
            '{"operation_date": "2026-01-02", "raw_weight": "10", '
            '"labor_price_per_gram": "8", "money_amount": "80", '
            '"reviewed_accounted_weight": "9.990"}'
        )
        manager, cursor, connection = self.make_manager([row])

        success, message, report = manager.get_reconciliation_report(31, 9, "HISTORICAL_ROWS")

        self.assertTrue(success, message)
        self.assertIn("weight difference", report["tolerance_violations"][0])
        success, message, _report = manager.publish_batch(31, 9, "HISTORICAL_ROWS")
        self.assertFalse(success)
        self.assertIn("override reason", message)
        self.assertNotIn(
            "INSERT INTO SupplierOperations", "\n".join(query for query, _params in cursor.executed)
        )
        self.assertEqual(connection.rollbacks, 1)

    def test_authorized_documented_override_is_recorded_with_publication(self):
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL", money=90)]
        )

        success, message, report = manager.publish_batch(
            31, 9, "HISTORICAL_ROWS", override_reason="Montant confirme sur piece source"
        )

        self.assertTrue(success, message)
        self.assertTrue(report["requires_override"])
        update_params = next(
            params for query, params in cursor.executed if "UPDATE LegacyImportBatches" in query
        )
        self.assertEqual(update_params[4], "Montant confirme sur piece source")
        self.assertEqual(update_params[5], 9)
        audit_actions = [
            params[2] for query, params in cursor.executed if "INSERT INTO SystemLogs" in query
        ]
        self.assertIn("[PUBLISH] SUPPLIER_IMPORT", audit_actions)
        self.assertIn("[OVERRIDE] SUPPLIER_RECONCILIATION", audit_actions)
        self.assertEqual(connection.commits, 1)

    def test_publish_and_override_require_separate_permissions_for_non_admin(self):
        publisher = {
            "id": 12,
            "role": "Sales",
            "is_active": True,
            "permissions": '["supplier_import_publish"]',
        }
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL", money=90)], user=publisher
        )

        success, message, _report = manager.publish_batch(
            31, 12, "HISTORICAL_ROWS", override_reason="checked"
        )

        self.assertFalse(success)
        self.assertIn("supplier_reconciliation_override", message)
        self.assertNotIn(
            "INSERT INTO SupplierOperations", "\n".join(query for query, _params in cursor.executed)
        )
        self.assertEqual(connection.rollbacks, 1)

    def test_conflicting_purity_in_one_account_is_rejected_by_reconciliation(self):
        first = ready_row(1, "LOCAL", "LOCAL")
        second = ready_row(2, "LOCAL", "LOCAL")
        second["proposed_reference_purity"] = 875
        manager, _cursor, _connection = self.make_manager([first, second])

        success, message, report = manager.get_reconciliation_report(31, 9, "HISTORICAL_ROWS")

        self.assertTrue(success, message)
        self.assertEqual(report["accepted_row_count"], 1)
        self.assertIn("conflicting metal/purity", report["rejected_rows"][0]["reason"])

    def test_opening_balance_mode_aggregates_rows_into_one_operation_per_account(self):
        manager, cursor, connection = self.make_manager(
            [
                ready_row(1, "LOCAL", "LOCAL", operation_type="OPENING_BALANCE"),
                ready_row(2, "LOCAL", "LOCAL", raw_weight=2, money=16, operation_type="OPENING_BALANCE"),
            ]
        )

        success, message, report = manager.publish_batch(
            31, 9, "OPENING_BALANCE", cutoff_date="2026-01-01"
        )

        self.assertTrue(success, message)
        sql = "\n".join(query for query, _params in cursor.executed)
        self.assertEqual(sql.count("INSERT INTO SupplierOperations"), 1)
        self.assertEqual(report["publication_mode"], "OPENING_BALANCE")
        self.assertEqual(connection.commits, 1)

    def test_opening_balance_mode_refuses_unreviewed_detailed_movement_rows(self):
        manager, cursor, connection = self.make_manager(
            [ready_row(1, "LOCAL", "LOCAL", operation_type="GOODS_RECEIPT")]
        )

        success, message, report = manager.get_reconciliation_report(
            31, 9, "OPENING_BALANCE", cutoff_date="2026-01-01"
        )

        self.assertTrue(success, message)
        self.assertIn("explicitly reviewed OPENING_BALANCE", report["rejected_rows"][0]["reason"])
        success, message, _report = manager.publish_batch(
            31, 9, "OPENING_BALANCE", cutoff_date="2026-01-01"
        )
        self.assertFalse(success)
        self.assertIn("not mapped and READY", message)
        self.assertNotIn(
            "INSERT INTO SupplierOperations",
            "\n".join(query for query, _params in cursor.executed),
        )
        self.assertEqual(connection.rollbacks, 1)


if __name__ == "__main__":
    unittest.main()
