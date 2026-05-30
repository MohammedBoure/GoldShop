import json
import os
import tempfile
import types
import unittest
from unittest.mock import patch

from services import runtime_control


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._row = None

    def execute(self, query, params=None):
        self.db.statements.append((query, params))
        if "INSERT INTO AppMetadata" in query:
            key, value = params
            self.db.rows[key] = value
        elif "SELECT meta_value FROM AppMetadata" in query:
            value = self.db.rows.get(params[0])
            self._row = (value,) if value is not None else None

    def fetchone(self):
        return self._row


class FakeConnection:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return FakeCursor(self.db)


class FakeConnectionContext:
    def __init__(self, db):
        self.connection = FakeConnection(db)

    def __enter__(self):
        return self.connection

    def __exit__(self, exc_type, exc, traceback):
        return False


class FakeDatabase:
    def __init__(self):
        self.rows = {}
        self.statements = []

    def get_db_connection(self):
        return FakeConnectionContext(self)


class RuntimeControlTests(unittest.TestCase):
    def setUp(self):
        runtime_control._EXECUTED_COMMAND_IDS.clear()

    def test_force_logout_command_is_written_to_and_loaded_from_metadata(self):
        db = FakeDatabase()
        with (
            patch.object(runtime_control.uuid, "uuid4", return_value=types.SimpleNamespace(hex="cmd-42")),
            patch.object(runtime_control.socket, "gethostname", return_value="POS-1"),
            patch.object(runtime_control, "_utc_now", return_value="2026-05-30T18:00:00+00:00"),
        ):
            command = runtime_control.create_force_logout_command(db, url="https://ignored.example", issued_by="10.0.0.5")

        self.assertEqual(command["id"], "cmd-42")
        self.assertEqual(command["url"], runtime_control.DEFAULT_FORCE_LOGOUT_URL)
        self.assertEqual(command["requested_url"], "https://ignored.example")
        self.assertEqual(json.loads(db.rows[runtime_control.FORCE_LOGOUT_METADATA_KEY])["issued_from_device"], "POS-1")
        self.assertEqual(runtime_control.load_latest_force_logout_command(db)["id"], "cmd-42")

    def test_execute_force_logout_clears_local_sessions_opens_browser_and_schedules_exit(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_dir = os.path.join(temp_dir, "runtime")
            os.makedirs(runtime_dir)
            for path in (
                os.path.join(runtime_dir, "session.json"),
                os.path.join(runtime_dir, "saved_accounts.json"),
                os.path.join(temp_dir, "session.json"),
            ):
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("{}")

            state_file = os.path.join(runtime_dir, "runtime_control_state.json")

            def external_path(name):
                return os.path.join(temp_dir, name)

            command = {"id": "cmd-1", "url": "https://example.test/chart"}
            with (
                patch.object(runtime_control, "_RUNTIME_STATE_FILE", state_file),
                patch.object(runtime_control, "get_external_path", side_effect=external_path),
                patch.object(runtime_control.webbrowser, "open", return_value=True) as open_browser,
                patch.object(runtime_control, "_request_process_exit") as request_exit,
            ):
                handled = runtime_control.execute_force_logout_command(command, exit_delay_seconds=1.25)

            self.assertTrue(handled)
            self.assertFalse(os.path.exists(os.path.join(runtime_dir, "session.json")))
            self.assertFalse(os.path.exists(os.path.join(runtime_dir, "saved_accounts.json")))
            self.assertFalse(os.path.exists(os.path.join(temp_dir, "session.json")))
            with open(state_file, "r", encoding="utf-8") as handle:
                state = json.load(handle)
            self.assertEqual(state["last_force_logout_command_id"], "cmd-1")
            open_browser.assert_called_once_with("https://example.test/chart", new=2, autoraise=True)
            request_exit.assert_called_once_with(1.25)


if __name__ == "__main__":
    unittest.main()
