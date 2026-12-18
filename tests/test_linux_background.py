import subprocess
import unittest
from unittest.mock import Mock

from linux_background import presentation, request_service


class LinuxBackgroundTests(unittest.TestCase):
    def test_status_controls_fail_closed(self):
        for state, expected in [
            ("active", (False, True)), ("activating", (False, True)),
            ("deactivating", (False, False)), ("inactive", (True, False)),
            ("failed", (True, False)), ("unknown", (False, False)),
        ]:
            self.assertEqual(presentation({"state": state})[1:], expected)
        self.assertEqual(presentation(None)[1:], (False, False))
        self.assertNotIn("private", presentation({"state": "private"})[0])

    def test_only_fixed_user_service_actions(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 0))
        for verb in ("start", "stop"):
            self.assertTrue(request_service(verb, run=run))
            self.assertEqual(run.call_args.args[0],
                             ["systemctl", "--user", "--no-block", verb, "freemcp.service"])
        for verb in ("enable", "disable", "restart", "start other.service"):
            run.reset_mock()
            with self.assertRaises(ValueError):
                request_service(verb, run=run)
            run.assert_not_called()

    def test_failure_reported(self):
        self.assertFalse(request_service("start", run=Mock(return_value=subprocess.CompletedProcess([], 1))))
        self.assertFalse(request_service("stop", run=Mock(side_effect=subprocess.TimeoutExpired([], 2))))
