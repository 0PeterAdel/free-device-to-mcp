"""Windows lifecycle contracts, with disposable shortcuts and update fixtures."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import windows_lifecycle as w
import stable_update as u

A="a"*40
B="b"*40

class WindowsLifecycleTests(unittest.TestCase):
    def test_startup_command_uses_absolute_fixed_app(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            exe=root/"FreeMCP.Desktop.exe";exe.touch()
            python=root/"python.exe";python.touch()
            (root/"start.py").touch()
            self.assertIn("--sign-in",w.startup_command(exe,python,root)[1])
            with self.assertRaises(u.UpdateError):w.startup_command(root/"other.exe",python,root)

    def test_prepare_rejects_changed_remote(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["","c"*40]):
            with self.assertRaises(u.UpdateError):w.prepare(".",A,B)

    def test_apply_refuses_running_bridge(self):
        with patch.object(w,"ports_idle",side_effect=u.UpdateError("busy")),patch.object(u,"git") as g:
            with self.assertRaises(u.UpdateError):w.apply(".",A,B)
            g.assert_not_called()

    def test_apply_and_source_validation(self):
        with patch.object(w,"ports_idle"),patch.object(u,"checkout",side_effect=[A,B]),patch.object(u,"git",side_effect=[B,""]) as g,patch.object(u,"_run",return_value=SimpleNamespace(returncode=0)),patch.object(u,"validate_source") as validate,patch.object(Path,"read_bytes",return_value=b"pass"):
            self.assertEqual(w.apply(".",A,B)["status"],"updated")
            g.assert_called_with(".","merge","--ff-only","--no-edit",B)
            validate.assert_called_once_with(".")

    def test_failed_validation_restores_only_exact_revision(self):
        with patch.object(w,"ports_idle"),patch.object(u,"checkout",side_effect=[A,B,B,A]),patch.object(u,"git",side_effect=[B,"",""]) as g,patch.object(u,"_run",return_value=SimpleNamespace(returncode=0)),patch.object(u,"validate_source",side_effect=u.UpdateError("fixture")):
            with self.assertRaises(u.UpdateError):w.apply(".",A,B)
            g.assert_called_with(".","reset","--keep",A)

    def test_rollback_refuses_unexpected_checkout(self):
        with patch.object(w,"ports_idle"),patch.object(u,"checkout",return_value="c"*40),patch.object(u,"git") as g:
            with self.assertRaises(u.UpdateError):w.rollback(".",A,B)
            g.assert_not_called()

    def test_new_staged_shortcut_skips_read_but_existing_is_loaded(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"fixture.lnk"
            expected={"target":"app.exe","arguments":"--sign-in","directory":d}
            with patch.object(w,"shortcut_action",return_value=expected) as action:
                link=w.Shortcut(str(path))
                action.assert_not_called()
                self.assertEqual((link.TargetPath,link.Arguments,link.WorkingDirectory),("","",""))
                link.TargetPath=expected["target"]
                link.Arguments=expected["arguments"]
                link.WorkingDirectory=expected["directory"]
                link.Save()
                action.assert_called_once_with("write",path=str(path),**expected)
                path.touch()
                action.reset_mock()
                loaded=w.Shortcut(str(path))
                action.assert_called_once_with("read",path=str(path))
                self.assertEqual(loaded.TargetPath,expected["target"])
                self.assertEqual(loaded.Arguments,expected["arguments"])
                self.assertEqual(loaded.WorkingDirectory,expected["directory"])

    def test_shortcut_timeout_is_bounded_and_not_retried(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/"System32/WindowsPowerShell/v1.0/powershell.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            with patch.dict(w.os.environ,{"SystemRoot":d}), \
                 patch.object(w.subprocess,"run",side_effect=subprocess.TimeoutExpired("powershell",20)) as run:
                with self.assertRaisesRegex(u.UpdateError,"timed out"):
                    w.shortcut_action("write",path="fixture.lnk")
                run.assert_called_once()
                self.assertEqual(run.call_args.kwargs["timeout"],20)

    @unittest.skipUnless(__import__("os").name=="nt","Native Windows shortcut test")
    def test_native_shortcut_round_trip_in_disposable_folder(self):
        import shutil,sys
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();folder=root/"Startup";folder.mkdir()
            exe=root/"FreeMCP.Desktop.exe";shutil.copyfile(sys.executable,exe)
            python=Path(sys.executable).resolve()
            (root/"start.py").touch()
            expected=w.startup_command(exe,python,root)
            shell=w.ShortcutShell()
            self.assertFalse(w.startup_shortcut(folder,shell,expected,"status")["enabled"])
            self.assertTrue(w.startup_shortcut(folder,shell,expected,"enable")["enabled"])
            self.assertTrue(w.startup_shortcut(folder,shell,expected,"status")["enabled"])
            with self.assertRaises(u.UpdateError):
                w.startup_shortcut(folder,shell,(expected[0],"--different",expected[2]),"disable")
            self.assertTrue((folder/w.STARTUP_NAME).exists())
            self.assertFalse(w.startup_shortcut(folder,shell,expected,"disable")["enabled"])
            self.assertFalse((folder/w.STARTUP_NAME).exists())

    def test_storage_existing_dependency_needs_no_install(self):
        with patch("prototype.windows_private.available",return_value=True),patch.object(u,"_run") as run:
            self.assertTrue(w.install_storage()["available"])
            run.assert_not_called()

    def test_unavailable_native_storage_never_installs(self):
        with patch("prototype.windows_private.available",return_value=False),patch.object(u,"_run") as run:
            with self.assertRaises(u.UpdateError):w.install_storage()
            run.assert_not_called()

@unittest.skipUnless(__import__("shutil").which("git"),"Git fixture")
class WindowsSourceUpdateIntegration(unittest.TestCase):
    def test_real_fast_forward_and_failed_helper_rollback(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();remote=root/"remote.git";publisher=root/"publisher";installed=root/"installed"
            def git(cwd,*args):
                return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True,timeout=20).stdout.strip()
            git(root,"init","--bare","--initial-branch=main",str(remote))
            git(root,"clone",str(remote),str(publisher))
            git(publisher,"config","user.name","Fixture")
            git(publisher,"config","user.email","fixture@example.invalid")
            for name in ("desktop_app.py","start.py","stable_update.py","windows_lifecycle.py","prototype/free_device_to_mcp.py"):
                path=publisher/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text("version = 1\n")
            git(publisher,"add",".");git(publisher,"commit","-m","Initial fixture");git(publisher,"push","origin","main")
            git(root,"clone",str(remote),str(installed))
            current=git(installed,"rev-parse","HEAD")
            def publish(code):
                (publisher/"windows_lifecycle.py").write_text(code)
                git(publisher,"commit","-am","Update fixture");git(publisher,"push","origin","main")
                return git(publisher,"rev-parse","HEAD")
            with patch.object(u,"OFFICIAL",str(remote)),patch.object(u,"OFFICIAL_ORIGINS",{str(remote)}),patch.object(w,"ports_idle"):
                target=publish("version = 2\n")
                self.assertEqual(w.prepare(installed,current,target)["status"],"prepared")
                self.assertEqual(w.apply(installed,current,target)["status"],"updated")
                self.assertEqual(git(installed,"rev-parse","HEAD"),target)
                bad=publish("invalid syntax =\n")
                with self.assertRaisesRegex(u.UpdateError,"source preflight"):
                    w.prepare(installed,target,bad)
                good=publish("version = 3\n")
                self.assertEqual(w.prepare(installed,target,good)["status"],"prepared")
                with patch.object(u,"validate_source",side_effect=u.UpdateError("fixture post-merge validation failure")):
                    with self.assertRaises(u.UpdateError):w.apply(installed,target,good)
                self.assertEqual(git(installed,"rev-parse","HEAD"),target)
                self.assertEqual(git(installed,"status","--porcelain"),"")
