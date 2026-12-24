"""Tests for dashboard action policy and bounded operational telemetry."""
import json
import logging
import unittest
from unittest.mock import Mock, patch

import pulse_db_metrics
import pulse_logging
import pulse_permissions
from fastapi import HTTPException


class RuntimePolicyTests(unittest.TestCase):
    def test_unknown_action_is_rejected_before_authentication(self):
        auth = Mock()
        with self.assertRaises(HTTPException) as raised:
            pulse_permissions.authorize_dashboard_action("unknown", None, None, auth)
        self.assertEqual(raised.exception.status_code, 400)
        auth.assert_not_called()

    def test_admin_and_regular_actions_use_the_expected_gate(self):
        auth = Mock(return_value=object())
        self.assertIs(pulse_permissions.authorize_dashboard_action("save_team_roles", 1, 2, auth), auth.return_value)
        auth.assert_called_once_with(1, 2, perm=None, admin=True)
        auth.reset_mock()
        pulse_permissions.authorize_dashboard_action("promote", 1, 2, auth)
        auth.assert_called_once_with(1, 2, perm="can_promote", admin=False)

    def test_database_metrics_are_aggregate_only(self):
        before = pulse_db_metrics.write_wait_snapshot()
        pulse_db_metrics.record_write_wait(125)
        after = pulse_db_metrics.write_wait_snapshot()
        self.assertEqual(after["count"], before["count"] + 1)
        self.assertEqual(after["slow_count"], before["slow_count"] + 1)
        self.assertGreaterEqual(after["max_ms"], 125)

    def test_slow_request_logs_do_not_include_query_values(self):
        with patch.object(logging.getLogger(pulse_logging.LOGGER_NAME), "warning") as log:
            pulse_logging.log_slow_request("GET", "/route?token=secret", 200, 2001.25)
        payload = json.loads(log.call_args.args[0])
        self.assertEqual(payload["route"], "/route")
        self.assertNotIn("secret", str(payload))
        self.assertEqual(payload["event"], "slow_dashboard_request")


if __name__ == "__main__":
    unittest.main()
