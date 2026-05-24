import unittest
from unittest.mock import Mock, patch

import duckdns_updater


class DuckDnsConfigurationTests(unittest.TestCase):
    def test_domain_is_normalized_and_saved_html_errors_are_compacted(self):
        config = duckdns_updater.normalize_duckdns_config(
            {
                "domain": "https://Rtxa.duckdns.org/path",
                "last_message": "<html><body><h2>HTTP ERROR 503 Service Unavailable</h2></body></html>",
            }
        )
        self.assertEqual(config["domain"], "rtxa")
        self.assertEqual(
            config["last_message"],
            "DuckDNS service is temporarily unavailable (HTTP 503). Retry later.",
        )


class DuckDnsUpdateTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "enabled": True,
            "domain": "rtxa",
            "token": "secret-token",
            "last_ip": "1.1.1.1",
        }

    @staticmethod
    def _response(status_code, text, reason=""):
        response = Mock()
        response.status_code = status_code
        response.text = text
        response.reason = reason
        response.ok = 200 <= status_code < 300
        return response

    @patch("duckdns_updater.detect_public_ip", return_value="2.2.2.2")
    @patch("duckdns_updater.requests.get")
    def test_success_updates_detected_ip_using_official_request_parameters(self, request_get, _detect_ip):
        request_get.return_value = self._response(200, "OK")

        result = duckdns_updater.update_duckdns_record(self.config, max_attempts=1)

        self.assertTrue(result["success"])
        self.assertEqual(result["ip"], "2.2.2.2")
        self.assertEqual(
            request_get.call_args.kwargs["params"],
            {"domains": "rtxa", "token": "secret-token", "ip": "2.2.2.2"},
        )

    @patch("duckdns_updater.time.sleep")
    @patch("duckdns_updater.detect_public_ip", return_value="2.2.2.2")
    @patch("duckdns_updater.requests.get")
    def test_http_503_is_retried_and_stored_without_html_or_unconfirmed_ip(
        self, request_get, _detect_ip, sleep
    ):
        response = self._response(503, "<html><body>HTTP ERROR 503 Service Unavailable</body></html>")
        request_get.return_value = response

        result = duckdns_updater.update_duckdns_record(self.config, max_attempts=3)

        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "service_unavailable")
        self.assertEqual(result["ip"], "1.1.1.1")
        self.assertEqual(result["detected_ip"], "2.2.2.2")
        self.assertNotIn("<html", result["message"])
        self.assertEqual(request_get.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("duckdns_updater.detect_public_ip", return_value="2.2.2.2")
    @patch("duckdns_updater.requests.get")
    def test_ko_response_reports_credentials_failure_without_retry(self, request_get, _detect_ip):
        request_get.return_value = self._response(200, "KO")

        result = duckdns_updater.update_duckdns_record(self.config)

        self.assertFalse(result["success"])
        self.assertIn("domain and token", result["message"])
        request_get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
