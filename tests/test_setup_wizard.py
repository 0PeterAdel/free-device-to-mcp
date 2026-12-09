import contextlib
import io
import json
import sys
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
        seen = []
        plan = self.plan("Windows", which=lambda name: name if name == "powershell.exe" else None,
                         run_probe=lambda argv: seen.append(argv) or True)
        self.assertTrue(plan.can_continue)
        self.assertEqual(seen[0][0], sys.executable)

    def test_macos_portable_setup(self):
        plan = self.plan("Darwin")
        self.assertEqual(plan.action, "macos")
        self.assertTrue(plan.can_continue)
        for system in ("Windows", "Darwin"):
            self.assertFalse(self.plan(system, ngrok_found=False).can_continue)

    def test_elevation_old_python_and_unknown_os_blocked(self):
        for plan in (self.plan(is_regular=False), self.plan(version=(3, 10)),
                     self.plan("FreeBSD")):
            self.assertFalse(plan.can_continue)

    def test_outdated_ngrok_flagged_in_assessment(self):
        too_old = self.plan("Windows", ngrok_version=(3, 3, 1))
        self.assertFalse(too_old.can_continue)
        self.assertEqual(next(c.status for c in too_old.checks if c.name == "ngrok"), "blocked")
        free_old = self.plan("Windows", ngrok_version=(3, 20, 0))
        self.assertTrue(free_old.can_continue)
        self.assertEqual(next(c.status for c in free_old.checks if c.name == "ngrok"), "attention")
        current = self.plan("Windows", ngrok_version=(3, 39, 13))
        self.assertTrue(current.can_continue)
        self.assertEqual(next(c.status for c in current.checks if c.name == "ngrok"), "ready")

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

    def test_linux_dispatch_after_consent(self):
        execute = Mock(return_value=0)
        with patch("sys.stdin.isatty", return_value=True), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(wizard.main([], assess_plan=self.plan,
                                         input_fn=lambda _: "yes", execute=execute), 0)
        execute.assert_called_once()
        args, kwargs = execute.call_args
        self.assertTrue(args[0][-1].replace("\\", "/").endswith("/setup"))
        self.assertEqual(kwargs["cwd"], wizard.ROOT)

    def portable(self, system, answers, *, config=None, rc=0, probe=True):
        import start
        api = Mock()
        api.load_config.return_value = {} if config is None else config
        api.ngrok_origin.side_effect = start.ngrok_origin
        api.duration_arguments.side_effect = start.duration_arguments
        execute = Mock(return_value=rc)
        ask = Mock(side_effect=answers)
        with patch("sys.stdin.isatty", return_value=True), contextlib.redirect_stdout(io.StringIO()):
            result = wizard.main([], assess_plan=lambda: self.plan(system),
                                 input_fn=ask, execute=execute, config_api=api,
                                 ngrok_locator=lambda: "ngrok", run_probe=lambda _: probe)
        return result, api, execute, ask

    def test_portable_configuration_retry_and_save(self):
        for system in ("Windows", "Darwin"):
            result, api, execute, _ = self.portable(
                system, ["https://example.com", "demo.ngrok-free.dev", "0", "none", "yes"])
            self.assertEqual(result, 0)
            api.save_config.assert_called_once_with("https://demo.ngrok-free.dev", None)
            if system == "Windows":
                args = execute.call_args.args[0]
                self.assertTrue(args[args.index("-File") + 1].replace("\\", "/").endswith("/windows/setup.ps1"))
                self.assertEqual(args[-2:], ["-PythonExecutable", sys.executable])
            else:
                execute.assert_not_called()

    def test_portable_refusal_and_failed_prerequisite_preserve_state(self):
        config = {"origin": "https://demo.ngrok-free.dev", "minutes": 30}
        for system in ("Windows", "Darwin"):
            result, api, execute, _ = self.portable(system, ["", "", "no"], config=config)
            self.assertEqual(result, 0)
            api.save_config.assert_not_called()
            execute.assert_not_called()
        result, api, execute, _ = self.portable("Windows", ["", "", "yes"], config=config, rc=3)
        self.assertEqual(result, 3)
        api.save_config.assert_not_called()
        execute.assert_called_once()

    def test_portable_ngrok_failure_never_prompts_or_writes(self):
        result, api, execute, ask = self.portable("Darwin", [], probe=False)
        self.assertEqual(result, 1)
        ask.assert_not_called()
        api.save_config.assert_not_called()
        execute.assert_not_called()

    def test_portable_keep_existing_settings(self):
        result, api, execute, _ = self.portable(
            "Darwin", ["", "", "yes"],
            config={"origin": "https://demo.ngrok-free.dev", "minutes": 30})
        self.assertEqual(result, 0)
        api.save_config.assert_called_once_with("https://demo.ngrok-free.dev", 30)
        execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
