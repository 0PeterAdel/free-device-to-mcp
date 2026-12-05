"""Stable updater boundaries; no network or actual service restarts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import stable_update as u
from desktop_app import allowed_action, CONTROL_SCRIPT

A="a"*40
B="b"*40

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()

    def test_check_reads_official_main_only(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",return_value=B+" "+u.MAIN) as g:
            self.assertEqual(u.check(self.root)["status"],"available")
            g.assert_called_once_with(self.root,"ls-remote","--exit-code",u.OFFICIAL,u.MAIN)
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",return_value=A+" "+u.MAIN):
            self.assertEqual(u.check(self.root)["status"],"current")

    def test_test_branch_and_local_changes_are_protected(self):
        with patch.object(u,"git",side_effect=[str(self.root),u.OFFICIAL,"feature/demo"]):
            with self.assertRaisesRegex(u.UpdateError,"branch"):u.checkout(self.root)
        with patch.object(u,"git",side_effect=[str(self.root),u.OFFICIAL,"main"," M README.md"]):
            with self.assertRaisesRegex(u.UpdateError,"Local changes"):u.checkout(self.root)
        with patch.object(u,"git",side_effect=[str(self.root),"https://foreign.invalid/repo"]):
            with self.assertRaisesRegex(u.UpdateError,"official"):u.checkout(self.root)

    def test_changed_remote_does_not_stop_or_merge(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["","c"*40]),patch.object(u,"service") as service:
            with self.assertRaisesRegex(u.UpdateError,"changed during download"):u.apply(self.root,A,B)
            service.assert_not_called()

    def test_diverged_checkout_refused_before_stop(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["",B]),patch.object(u,"_run",return_value=type("R",(),{"returncode":1})()),patch.object(u,"service") as service:
            with self.assertRaisesRegex(u.UpdateError,"fast-forward"):u.apply(self.root,A,B)
            service.assert_not_called()

    def test_active_jobs_prevent_update(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["",B]),patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"service_state",return_value=True),patch.object(u,"dashboard_state",return_value={"jobs":[{"status":"running"}]}),patch.object(u,"service") as service:
            with self.assertRaisesRegex(u.UpdateError,"Finish or cancel"):u.apply(self.root,A,B)
            service.assert_not_called()

    def test_success_restarts_only_online_bridge(self):
        for online in (False,True):
            with self.subTest(online=online),patch.object(u,"checkout",side_effect=[A,A,A,B]),patch.object(u,"git",side_effect=["",B,""]),patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"service_state",return_value=online),patch.object(u,"dashboard_state",return_value={"jobs":[]}),patch.object(u,"validate_source"),patch.object(u,"service") as service,patch.object(u,"wait_healthy") as health:
                self.assertEqual(u.apply(self.root,A,B)["status"],"updated")
                self.assertEqual([c.args[1] for c in service.call_args_list],["stop","start"] if online else [])
                self.assertEqual(health.call_count,int(online))

    def test_failed_source_rolls_back_only_own_revision(self):
        with patch.object(u,"checkout",side_effect=[A,A,A,B,B,A]),patch.object(u,"git",side_effect=["",B,"",""]) as g,patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"service_state",return_value=True),patch.object(u,"dashboard_state",return_value={"jobs":[]}),patch.object(u,"validate_source",side_effect=u.UpdateError("bad source")),patch.object(u,"service") as service,patch.object(u,"wait_healthy"):
            with self.assertRaisesRegex(u.UpdateError,"Previous revision"):u.apply(self.root,A,B)
            g.assert_called_with(self.root,"reset","--keep",A)
            self.assertEqual([c.args[1] for c in service.call_args_list],["stop","stop","start"])

    def test_native_actions_are_fixed_and_local(self):
        for verb in ("check-updates","apply-update"):
            self.assertTrue(allowed_action("http://127.0.0.1:8770/",verb,False))
            self.assertTrue(allowed_action("about:blank",verb,True))
            self.assertFalse(allowed_action("https://foreign.invalid",verb,False))
        self.assertFalse(allowed_action("http://127.0.0.1:8770/","update-custom-url",False))
        self.assertIn("e.isTrusted",CONTROL_SCRIPT)
        self.assertIn("Check for Updates",CONTROL_SCRIPT)
