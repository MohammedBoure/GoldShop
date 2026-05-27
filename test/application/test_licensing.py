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
