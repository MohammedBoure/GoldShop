import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import licensing


class LicensingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.license_path = Path(self.temp_dir.name) / "license.json"
        self.env = patch.dict(
            "os.environ",
            {
                "GOLDSHOP_LICENSE_PATH": str(self.license_path),
                "GOLDSHOP_ACTIVATION_SECRET": "private-jewelry-token",
            },
            clear=False,
        )
        self.env.start()
        self.machine = patch.object(licensing, "machine_fingerprint", return_value="stable-machine")
        self.machine.start()

    def tearDown(self):
        self.machine.stop()
        self.env.stop()
        self.temp_dir.cleanup()

    def test_request_code_matches_keygen_format(self):
        code = licensing.request_code()

        self.assertEqual(len(code), 14)
        self.assertEqual(code[4], "-")
        self.assertEqual(code[9], "-")

    def test_windows_disk_serial_keeps_request_code_stable_when_hostname_changes(self):
        self.machine.stop()
        with (
            patch.object(licensing.platform, "system", return_value="Windows"),
            patch.object(licensing.platform, "machine", return_value="AMD64"),
            patch.object(licensing.platform, "node", side_effect=["old-name", "new-name"]),
            patch.object(licensing.socket, "gethostname", side_effect=["old-host", "new-host"]),
            patch.object(licensing.uuid, "getnode", side_effect=[111, 222]),
            patch.object(licensing, "_windows_system_drive_serial", return_value="A1B2C3D4"),
            patch.object(licensing, "_windows_machine_guid", return_value="GUID-1"),
        ):
            first = licensing.request_code()
            second = licensing.request_code()

        self.machine.start()

        self.assertEqual(first, second)

    def test_trial_starts_and_expires_after_seven_days(self):
        start = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)

        first = licensing.check_license(start)
        last_trial_day = licensing.check_license(start + timedelta(days=6, hours=23))
        expired = licensing.check_license(start + timedelta(days=7, minutes=1))

        self.assertTrue(first.trial_active)
        self.assertTrue(last_trial_day.trial_active)
        self.assertFalse(expired.can_run)
        self.assertEqual(expired.reason, "trial_expired")

    def test_valid_key_activates_permanently_for_current_machine(self):
        now = datetime(2026, 5, 1, tzinfo=timezone.utc)
        code = licensing.request_code()
        key = licensing.expected_activation_key(code, "private-jewelry-token")

        activated = licensing.activate_license(key, now)
        later = licensing.check_license(now + timedelta(days=30))

        self.assertTrue(activated.activated)
        self.assertTrue(later.can_run)
        self.assertTrue(later.activated)

    def test_existing_activation_survives_legacy_fingerprint_change(self):
        self.machine.stop()
        now = datetime(2026, 5, 1, tzinfo=timezone.utc)

        with patch.object(licensing, "machine_fingerprint", return_value="old-machine"):
            old_code = licensing.request_code()
            old_key = licensing.expected_activation_key(old_code, "private-jewelry-token")
            licensing.activate_license(old_key, now)

        with (
            patch.object(licensing, "machine_fingerprint", return_value="new-disk-machine"),
            patch.object(licensing, "_legacy_machine_fingerprints", return_value=["old-machine"]),
        ):
            migrated = licensing.check_license(now + timedelta(days=30))

        with (
            patch.object(licensing, "machine_fingerprint", return_value="new-disk-machine"),
            patch.object(licensing, "_legacy_machine_fingerprints", return_value=[]),
        ):
            later = licensing.check_license(now + timedelta(days=31))

        self.machine.start()

        self.assertTrue(migrated.activated)
        self.assertTrue(later.activated)

    def test_wrong_key_is_rejected(self):
        with self.assertRaises(licensing.LicenseError):
            licensing.activate_license("0000-0000-0000-0000")

    def test_clock_rollback_blocks_trial(self):
        start = datetime(2026, 5, 5, tzinfo=timezone.utc)
        licensing.check_license(start)

        status = licensing.check_license(start - timedelta(days=2))

        self.assertFalse(status.can_run)
        self.assertEqual(status.reason, "clock_rollback")

    def test_modified_license_file_is_not_trusted(self):
        now = datetime(2026, 5, 1, tzinfo=timezone.utc)
        licensing.check_license(now)
        data = json.loads(self.license_path.read_text(encoding="utf-8"))
        data["first_seen"] = "2026-05-28T00:00:00+00:00"
        self.license_path.write_text(json.dumps(data), encoding="utf-8")

        status = licensing.check_license(now)

        self.assertFalse(status.can_run)
        self.assertEqual(status.reason, "license_state_invalid")


if __name__ == "__main__":
    unittest.main()
