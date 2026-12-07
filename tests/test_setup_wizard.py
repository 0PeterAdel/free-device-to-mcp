import contextlib
import io
import json
import unittest
from unittest.mock import Mock, patch

import setup_wizard as wizard


class SetupWizardTests(unittest.TestCase):
    def plan(self, system="Linux", **overrides):
        options = dict(system=system, machine="x86_64", version=(3, 13),
                       is_regular=True, which=lambda name: name,
                       run_probe=lambda argv: True, ngrok_found=True)
        options.update(overrides)
        return wizard.assess(**options)

    def test_linux_ready(self):
        plan = self.plan()
        self.assertTrue(plan.can_continue)
        self.assertEqual(plan.action, "linux")
        self.assertTrue(all(c.status == "ready" for c in plan.checks))

    def test_linux_missing_optional_dependencies(self):
        plan = self.plan(ngrok_found=False, run_probe=lambda argv: "import gi;" not in argv[-1])
        self.assertTrue(plan.can_continue)
        self.assertEqual({c.name for c in plan.checks if c.status == "attention"},
                         {"ngrok", "GTK / WebKitGTK"})

    def test_linux_requires_user_manager(self):
        plan = self.plan(which=lambda name: None)
        self.assertFalse(plan.can_continue)

    def test_unsupported_ngrok_architecture(self):
        self.assertFalse(self.plan(machine="riscv64", ngrok_found=False).can_continue)

    def test_windows_prerequisites_only(self):
        plan = self.plan("Windows")
        self.assertTrue(plan.can_continue)
        self.assertEqual(plan.action, "windows")
        self.assertEqual(next(c.status for c in plan.checks if c.name == "Native installer"),
                         "attention")
        self.assertFalse(self.plan("Windows", which=lambda name: None).can_continue)

    def test_macos_portable_only(self):
        plan = self.plan("Darwin")
        self.assertEqual(plan.action, "instructions")
        self.assertFalse(plan.can_continue)

    def test_elevation_old_python_and_unknown_os_blocked(self):
        for plan in (self.plan(is_regular=False), self.plan(version=(3, 10)),
                     self.plan("FreeBSD")):
            self.assertFalse(plan.can_continue)

    def test_json_never_dispatches(self):
        execute, ask = Mock(), Mock()
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(wizard.main(["--json"], assess_plan=self.plan,
                                         input_fn=ask, execute=execute), 0)
        self.assertTrue(json.loads(output.getvalue())["can_continue"])
        ask.assert_not_called()
        execute.assert_not_called()

    def test_refusal_and_noninteractive_never_dispatch(self):
        execute, ask = Mock(), Mock(return_value="n")
        with patch("sys.stdin.isatty", return_value=True), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(wizard.main([], assess_plan=self.plan,
                                         input_fn=ask, execute=execute), 0)
        execute.assert_not_called()
        ask.reset_mock()
        with patch("sys.stdin.isatty", return_value=False), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(wizard.main([], assess_plan=self.plan,
                                         input_fn=ask, execute=execute), 1)
        ask.assert_not_called()
        execute.assert_not_called()

    def test_dispatch_after_consent(self):
        for system, expected in (("Linux", "setup"), ("Windows", "windows/setup.ps1")):
            execute = Mock(return_value=0)
            with patch("sys.stdin.isatty", return_value=True), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(wizard.main([], assess_plan=lambda: self.plan(system),
                                             input_fn=lambda _: "yes", execute=execute), 0)
            args, kwargs = execute.call_args
            self.assertTrue(args[0][-1].replace("\\", "/").endswith(expected))
            self.assertEqual(kwargs["cwd"], wizard.ROOT)


if __name__ == "__main__":
    unittest.main()
