"""Windows lifecycle contracts, with synthetic registry/bridge/update state."""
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
            self.assertIn("--sign-in",w.startup_command(exe,python,root))
            with self.assertRaises(u.UpdateError):w.startup_command(root/"other.exe",python,root)

    def test_prepare_rejects_changed_remote(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["","c"*40]):
            with self.assertRaises(u.UpdateError):w.prepare(".",A,B)

    def test_apply_refuses_running_bridge(self):
        with patch.object(w,"ports_idle",side_effect=u.UpdateError("busy")),patch.object(u,"git") as g:
            with self.assertRaises(u.UpdateError):w.apply(".",A,B)
            g.assert_not_called()

    def test_apply_and_source_validation(self):
        with patch.object(w,"ports_idle"),patch.object(u,"checkout",side_effect=[A,B]),patch.object(u,"git",side_effect=[B,""]) as g,patch.object(u,"_run",return_value=SimpleNamespace(returncode=0)),patch.object(u,"validate_source") as validate:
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
