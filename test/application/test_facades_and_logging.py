import logging
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import database
from database.base import config as base_config
from database import LabDataManager
from database.sales_manager import SalesManager
from database import system_logger


class SystemLoggerTests(unittest.TestCase):
    def test_windows_safe_rotating_file_handler_keeps_logging_when_rollover_is_locked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = f"{tmpdir}/app.log"
            handler = base_config.WindowsSafeRotatingFileHandler(
                log_path,
                maxBytes=1,
                backupCount=1,
                encoding="utf-8",
                delay=True,
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            try:
                with patch.object(base_config.RotatingFileHandler, "doRollover", side_effect=PermissionError("locked")):
                    handler.doRollover()

                self.assertGreater(handler._rollover_blocked_until, time.monotonic())
                record = logging.LogRecord(
                    name="test",
                    level=logging.INFO,
                    pathname=__file__,
                    lineno=1,
                    msg="still written",
                    args=(),
                    exc_info=None,
                )

                handler.emit(record)

                with open(log_path, "r", encoding="utf-8") as fh:
                    self.assertIn("still written", fh.read())
            finally:
                handler.close()

    def test_action_types_only_include_mutating_method_prefixes(self):
        expected = {
            "add_item": "CREATE",
            "create_sale": "CREATE",
            "update_item": "UPDATE",
            "set_rate": "UPDATE",
            "delete_item": "DELETE",
            "clear_cache": "DELETE",
            "get_item": "IGNORE",
            "process_sale": "IGNORE",
        }
        for name, action_type in expected.items():
            with self.subTest(name=name):
                self.assertEqual(system_logger.determine_action_type(name), action_type)

    def test_wrapped_create_logs_arguments_defaults_and_generated_identifier(self):
        def add_item(self, name, quantity=1):
            return 42

        wrapped = system_logger._wrap_method(add_item, "Inventory", "add_item", "CREATE")
        token = system_logger.active_user_id.set(7)
        try:
            with patch.object(system_logger, "_insert_log") as insert_log:
                self.assertEqual(wrapped(object(), "Ring"), 42)
        finally:
            system_logger.active_user_id.reset(token)

        insert_log.assert_called_once_with(
            7,
            "Inventory",
            "[CREATE] add_item()",
            {"name": "Ring", "quantity": 1, "generated_id": 42},
        )

    def test_wrapped_mutation_does_not_log_failure_or_anonymous_operation(self):
        def delete_sale(self):
            return False

        def update_sale(self):
            return True

        failed = system_logger._wrap_method(delete_sale, "Sales", "delete_sale", "DELETE")
        succeeded = system_logger._wrap_method(update_sale, "Sales", "update_sale", "UPDATE")

        with patch.object(system_logger, "_insert_log") as insert_log:
            token = system_logger.active_user_id.set(4)
            try:
                self.assertFalse(failed(object()))
            finally:
                system_logger.active_user_id.reset(token)
            anonymous_token = system_logger.active_user_id.set(None)
            try:
                self.assertTrue(succeeded(object()))
            finally:
                system_logger.active_user_id.reset(anonymous_token)

        insert_log.assert_not_called()


class SalesManagerFacadeTests(unittest.TestCase):
    def setUp(self):
        self.manager = SalesManager(object())
        self.manager._writer = Mock()
        self.manager._payment = Mock()
        self.manager._reader = Mock()

    def test_writer_operations_are_delegated_without_altering_arguments(self):
        self.manager._writer.create_sale_transaction.return_value = 10
        self.manager._writer.delete_sale.return_value = True
        self.manager._writer.force_correct_sale_and_item.return_value = True

        self.assertEqual(self.manager.create_sale_transaction(3, ["item"], 4, 20), 10)
        self.assertTrue(self.manager.delete_sale(10))
        self.assertTrue(self.manager.force_correct_sale_and_item(10, {"paid": 20}))

        self.manager._writer.create_sale_transaction.assert_called_once_with(3, ["item"], 4, 20)
        self.manager._writer.delete_sale.assert_called_once_with(10)
        self.manager._writer.force_correct_sale_and_item.assert_called_once_with(10, {"paid": 20})

    def test_payment_operations_preserve_optional_source_and_purity(self):
        self.manager._payment.process_reserved_item_payment.return_value = True
        self.manager._payment.add_payment.return_value = True

        self.assertTrue(self.manager.add_payment(8, 90, 15000, "finish"))
        self.assertTrue(
            self.manager.process_reserved_item_payment(
                3, 4, 8, 90, 5, 2.5, 15000, 7, "Ring", 12, 750,
            )
        )

        self.manager._payment.add_payment.assert_called_once_with(8, 90, 15000, "finish")
        self.manager._payment.process_reserved_item_payment.assert_called_once_with(
            3, 4, 8, 90, 5, 2.5, 15000, 7, "Ring", 12, 750,
        )

    def test_reader_pagination_forwards_all_document_filters(self):
        self.manager._reader.get_excel_style_transactions_paginated.return_value = [{"NO": "VRS-1"}]

        result = self.manager.get_excel_style_transactions_paginated(
            "Aya", "AVAILABLE", "FREE", "2026-01-01", "2026-01-31", 25, 50,
            source_filter="LEGACY_CLIENT_CREDIT",
        )

        self.assertEqual(result, [{"NO": "VRS-1"}])
        self.manager._reader.get_excel_style_transactions_paginated.assert_called_once_with(
            search_text="Aya",
            debt_status="AVAILABLE",
            payment_type="FREE",
            start_date="2026-01-01",
            end_date="2026-01-31",
            limit=25,
            offset=50,
            source_filter="LEGACY_CLIENT_CREDIT",
        )

    def test_reader_pagination_keeps_source_filter_default_for_existing_callers(self):
        self.manager._reader.get_excel_style_transactions_paginated.return_value = []

        self.assertEqual(self.manager.get_excel_style_transactions_paginated(), [])

        self.manager._reader.get_excel_style_transactions_paginated.assert_called_once_with(
            search_text="",
            debt_status="ALL",
            payment_type="ALL",
            start_date=None,
            end_date=None,
            limit=50,
            offset=0,
            source_filter="ALL",
        )


class LabDataManagerTests(unittest.TestCase):
    def test_manager_is_loaded_lazily_and_cached_after_first_access(self):
        db_instance = object()

        class DummySales:
            def __init__(self, db):
                self.db = db

        manager = LabDataManager(db_instance)
        with patch.object(database, "_load_export", return_value=DummySales) as load_export:
            first = manager.sales
            second = manager.sales

        self.assertIs(first, second)
        self.assertIs(first.db, db_instance)
        load_export.assert_called_once_with("SalesManager")

    def test_unknown_manager_attribute_is_rejected(self):
        with self.assertRaises(AttributeError):
            _value = LabDataManager(object()).not_a_manager

    def test_client_credit_manager_is_available_from_central_facade(self):
        manager = LabDataManager(object())

        self.assertEqual(manager.client_credits.__class__.__name__, "ClientCreditManager")


if __name__ == "__main__":
    unittest.main()
