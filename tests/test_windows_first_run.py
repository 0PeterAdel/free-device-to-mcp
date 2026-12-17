import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from windows import first_run
from installers.linux import setup_local
import start


class FirstRunTests(unittest.TestCase):
    def test_same_direct_dashboard_links(self):
        self.assertEqual(first_run.TOKEN_PAGE, setup_local.TOKEN_PAGE)
        self.assertEqual(first_run.DOMAIN_PAGE, setup_local.DOMAIN_PAGE)
        self.assertEqual(first_run.DOMAINS_PAGE, setup_local.DOMAINS_FALLBACK)

    def test_hidden_input_and_automatic_open(self):
        opener = Mock()
        run = Mock()
        run.return_value.returncode = 0
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertTrue(first_run.configure_agent(
                "ngrok.exe", ask=Mock(return_value="yes"),
                hidden=Mock(side_effect=["o", "ngrok config add-authtoken fixture_token"]),
                open_help=opener, run=run, probe=lambda _: False))
        self.assertEqual(opener.call_count, 2)
        self.assertTrue(all(c.args == (first_run.TOKEN_PAGE,) for c in opener.call_args_list))
        self.assertEqual(run.call_args.args[0], ["ngrok.exe", "config", "add-authtoken", "fixture_token"])
        self.assertNotIn("fixture_token", output.getvalue())

    def test_refusal_does_not_save_token(self):
        run = Mock()
        self.assertFalse(first_run.configure_agent(
            "ngrok.exe", ask=Mock(return_value="no"), hidden=Mock(return_value="fixture_token"),
            open_help=Mock(), run=run, probe=lambda _: False))
        run.assert_not_called()

    def test_existing_saved_configuration_is_preserved(self):
        opener, hidden, run = Mock(), Mock(), Mock()
        self.assertTrue(first_run.configure_agent(
            "ngrok.exe", ask=Mock(return_value=""), hidden=hidden,
            open_help=opener, run=run, probe=lambda _: True, saved=True))
        opener.assert_not_called()
        hidden.assert_not_called()
        run.assert_not_called()

    def test_fresh_user_can_keep_existing_ngrok(self):
        opener, run = Mock(), Mock()
        self.assertTrue(first_run.configure_agent(
            "ngrok.exe", hidden=Mock(return_value="skip"), open_help=opener,
            run=run, probe=lambda _: True))
        opener.assert_called_once_with(first_run.TOKEN_PAGE)
        run.assert_not_called()

    def test_token_parser_rejects_extra_commands(self):
        for text in ("fixture; whoami", "--help", "ngrok config add-authtoken token --config x"):
            with self.assertRaises(ValueError):
                first_run.token_value(text)

    def test_graphical_save_validates_before_writing_and_does_not_return_token(self):
        api = Mock()
        api.ngrok_binary.return_value = "ngrok.exe"
        api.ngrok_origin.side_effect = start.ngrok_origin
        api.duration_arguments.side_effect = start.duration_arguments
        run = Mock()
        run.return_value.returncode = 0
        data = {"origin": "fixture.ngrok-free.dev", "minutes": 60, "token": "fixture_token"}
        self.assertEqual(first_run.gui_save(data, config_api=api, run=run, run_probe=lambda _: True), {"ok": True})
        api.save_config.assert_called_once_with("https://fixture.ngrok-free.dev", 60)
        run.assert_called_once()
        self.assertNotIn("fixture_token", repr(first_run.gui_save({**data, "token": "", "keep": True}, config_api=api, run=run, run_probe=lambda _: True)))
        run.reset_mock()
        with self.assertRaises(ValueError):
            first_run.gui_save({**data, "origin": "https://invalid.example"}, config_api=api, run=run, run_probe=lambda _: True)
        run.assert_not_called()
        run.reset_mock()
        self.assertEqual(first_run.gui_save({**data, "token": ""}, config_api=api, run=run, run_probe=lambda _: True), {"ok": True})
        run.assert_not_called()
        with self.assertRaises(ValueError):
            first_run.gui_save({**data, "token": ""}, config_api=api, run=run, run_probe=lambda argv: argv[-1] == "version")

    def test_installer_probes_all_dependencies_even_when_silent(self):
        source = (Path(__file__).resolve().parents[1] / "windows/installer/FreeMCP.iss").read_text(encoding="utf-8")
        self.assertNotIn("{userprofile}", source)
        self.assertIn("GetEnv(\'USERPROFILE\')", source)
        block = source.split("function PrepareDependencies(): String;", 1)[1]
        self.assertLess(block.index("NeedsNgrok := not NgrokPresent()"), block.index("Consent := WizardSilent"))
        self.assertIn("--configure", source)

    def test_store_alias_and_portable_package_without_path_refresh(self):
        for relative in ("Microsoft/WindowsApps/ngrok.exe",
                         "Microsoft/WinGet/Packages/Ngrok.Ngrok_fixture/ngrok.exe",
                         "WinGet/Packages/Ngrok.Ngrok_fixture/ngrok.exe"):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.touch()
                self.assertEqual(start.ngrok_binary(platform="nt", environ={"LOCALAPPDATA": str(root), "ProgramW6432": str(root)}, home=root, which=lambda _: None), str(path))

    def test_bad_path_alias_does_not_hide_working_portable_agent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad = root / "ngrok" / "ngrok.exe"
            good = root / "Microsoft" / "WinGet" / "Packages" / "Ngrok.Ngrok_fixture" / "ngrok.exe"
            for path in (bad, good):
                path.parent.mkdir(parents=True)
                path.touch()
            self.assertEqual(start.ngrok_binary(platform="nt", environ={"LOCALAPPDATA": str(root)},
                                                home=root, which=lambda _: str(bad),
                                                probe=lambda candidate: candidate == str(good)), str(good))

    def test_installer_recovery_contract(self):
        source = (Path(__file__).resolve().parents[1] / "windows/installer/FreeMCP.iss").read_text(encoding="utf-8")
        self.assertIn("WizardStyle=modern dynamic", source)
        self.assertIn("WizardSmallImageFile={#StageDir}", source)
        self.assertIn("function SetupPrompt", source)
        self.assertIn("Step 1 of 3", source)
        self.assertIn("DisableDirPage=yes", source)
        self.assertIn("DisableWelcomePage=yes", source)
        self.assertIn("UsePreviousAppDir=yes", source)
        self.assertIn("ignoreversion", source)
        self.assertIn("Repairing existing FreeMCP package in place", source)
        self.assertIn("Repairing recognizable legacy FreeMCP files in place", source)
        self.assertIn("CacheResidueOnly", source)
        self.assertIn("FILE_ATTRIBUTE_REPARSE_POINT", source)
        self.assertIn("repair --id Ngrok.Ngrok", source)
        self.assertIn("upgrade --id Ngrok.Ngrok", source)
        self.assertIn("ParseNgrokVersion", source)
        self.assertIn("TryUpdateOutdatedNgrok", source)
        self.assertIn("ACCEPTDEPENDENCIES|no", source)
        self.assertIn("FreeMCP ngrok self-update verified compatible agent.", source)
        self.assertIn("if WizardSilent then exit;", source)
        self.assertNotIn("FreeMCP-Recovered", source)
        self.assertIn("-1978335189", source)
        self.assertIn("ProbeNgrokPackages", source)
        self.assertIn("WindowsApps", source)
        self.assertNotIn("DelTree(", source)

    def test_windows_branding_uses_multiresolution_icon(self):
        import struct
        root = Path(__file__).resolve().parents[1]
        ico = (root / "windows/FreeMCP.Desktop/FreeMCP.ico").read_bytes()
        self.assertEqual(struct.unpack_from("<HHH", ico), (0, 1, 6))
        self.assertEqual([ico[6 + i * 16] for i in range(6)], [16, 24, 32, 48, 64, 128])
        for i in range(6):
            length, offset = struct.unpack_from("<II", ico, 6 + i * 16 + 8)
            self.assertEqual(ico[offset:offset+8], b"\x89PNG\r\n\x1a\n")
            self.assertLessEqual(offset + length, len(ico))
        project = (root / "windows/FreeMCP.Desktop/FreeMCP.Desktop.csproj").read_text()
        self.assertIn("<ApplicationIcon>FreeMCP.ico</ApplicationIcon>", project)
        installer = (root / "windows/installer/FreeMCP.iss").read_text()
        self.assertIn("SetupIconFile=", installer)
        self.assertEqual(installer.count('IconFilename: "{app}\\FreeMCP-app.ico"'), 2)

    def test_setup_control_source_is_shared_and_manual(self):
        root = Path(__file__).resolve().parents[1]
        host = (root / "windows/FreeMCP.Desktop/Program.cs").read_text(encoding="utf-8")
        dialog = (root / "windows/FreeMCP.Desktop/SetupDialog.cs").read_text(encoding="utf-8")
        self.assertIn("Page.createIsolatedWorld", host)
        self.assertIn("SetNativeControlsVisible(false)", host)
        self.assertIn("IsWebMessageEnabled = false", host)
        self.assertIn("executionContextId", host)
        self.assertIn("CapturePreviewAsync", host)
        self.assertIn("WindowGeometry.AutoZoom", host)
        self.assertIn("view.ZoomFactor=zoom", host)
        self.assertIn("TrySetInterfaceScale", host)
        self.assertIn("desktop-interface-scale", (root / "windows/first_run.py").read_text(encoding="utf-8"))
        self.assertIn("ngrok-outdated", host)
        self.assertIn("ERR_NGROK_121", host)
        self.assertNotIn("Shown+=", dialog)
        self.assertNotIn("Keep my existing ngrok configuration", dialog)
        self.assertIn("SetupLoading", dialog)

    def test_background_controls_are_native_only(self):
        from desktop_app import CONTROL_SCRIPT
        self.assertIn('Closing the Linux window leaves the user service running', CONTROL_SCRIPT)
        self.assertNotIn('background-enable', CONTROL_SCRIPT)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(first_run.gui_command('--control-js'), 0)
        script = output.getvalue()
        self.assertIn("background.id='desktop-background'", script)
        self.assertIn("background.addEventListener('click'", script)
        self.assertIn('if(!e.isTrusted||background.disabled){e.preventDefault();return;}', script)
        self.assertIn("requested?'background-enable':'background-disable'", script)
        self.assertIn('background.disabled=!s.canBackground', script)
        self.assertIn('background.checked=s.keepBackground===true', script)
        self.assertIn('Notification area unavailable', script)
        self.assertNotIn('window.webkit.messageHandlers.freemcpService.postMessage', script)

    def test_winget_ngrok_is_found_without_path_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "Microsoft" / "WinGet" / "Links" / "ngrok.exe"
            path.parent.mkdir(parents=True)
            path.touch()
            self.assertEqual(start.ngrok_binary(platform="nt", environ={"LOCALAPPDATA": str(root)},
                                                home=root, which=lambda _: None), str(path))


if __name__ == "__main__":
    unittest.main()
