"""Stable updater boundaries; no network or actual service restarts."""
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import stable_update as u
from desktop_app import allowed_action, CONTROL_SCRIPT, UpdateCheckSchedule, UPDATE_INTERVAL_SECONDS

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

    def test_preflight_failure_never_stops_or_reserves_bridge(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["",B]),patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"validate_target",side_effect=u.UpdateError("source preflight")) as validate,patch.object(u,"service_state") as state,patch.object(u,"service") as service,patch.object(u,"maintenance") as maintenance:
            with self.assertRaisesRegex(u.UpdateError,"preflight"):u.apply(self.root,A,B)
            validate.assert_called_once_with(self.root,B)
            state.assert_not_called()
            service.assert_not_called()
            maintenance.assert_not_called()

    def test_active_jobs_prevent_update(self):
        with patch.object(u,"checkout",return_value=A),patch.object(u,"git",side_effect=["",B]),patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"validate_target"),patch.object(u,"service_state",return_value=True),patch.object(u,"dashboard_state",return_value={"jobs":[{"status":"running"}]}),patch.object(u,"service") as service:
            with self.assertRaisesRegex(u.UpdateError,"Finish or cancel"):u.apply(self.root,A,B)
            service.assert_not_called()

    def test_success_restarts_only_online_bridge(self):
        for online in (False,True):
            with self.subTest(online=online),patch.object(u,"checkout",side_effect=[A,A,A,A,B]),patch.object(u,"validate_target"),patch.object(u,"git",side_effect=["",B,""]),patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"service_state",return_value=online),patch.object(u,"dashboard_state",return_value={"jobs":[]}),patch.object(u,"validate_source"),patch.object(u,"maintenance"),patch.object(u,"service") as service,patch.object(u,"wait_healthy") as health:
                self.assertEqual(u.apply(self.root,A,B)["status"],"updated")
                self.assertEqual([c.args[1] for c in service.call_args_list],["stop","start"] if online else [])
                self.assertEqual(health.call_count,int(online))

    def test_failed_source_rolls_back_only_own_revision(self):
        with patch.object(u,"checkout",side_effect=[A,A,A,A,B,B,A]),patch.object(u,"validate_target"),patch.object(u,"git",side_effect=["",B,"",""]) as g,patch.object(u,"_run",return_value=type("R",(),{"returncode":0})()),patch.object(u,"service_state",return_value=True),patch.object(u,"dashboard_state",return_value={"jobs":[]}),patch.object(u,"validate_source",side_effect=u.UpdateError("bad source")),patch.object(u,"maintenance"),patch.object(u,"service") as service,patch.object(u,"wait_healthy"):
            with self.assertRaisesRegex(u.UpdateError,"Previous revision"):u.apply(self.root,A,B)
            g.assert_called_with(self.root,"reset","--keep",A)
            self.assertEqual([c.args[1] for c in service.call_args_list],["stop","stop","start"])

    def test_native_actions_are_fixed_and_local(self):
        for verb in ("check-updates","apply-update:"+A+":"+B):
            self.assertTrue(allowed_action("http://127.0.0.1:8770/",verb,False))
            self.assertTrue(allowed_action("about:blank",verb,True))
            self.assertFalse(allowed_action("https://foreign.invalid",verb,False))
        for invalid in ("update-custom-url","apply-update","apply-update:"+A+":wrong","apply-update:"+A+":"+B+":extra"):
            self.assertFalse(allowed_action("http://127.0.0.1:8770/",invalid,False))
        self.assertIn("e.isTrusted",CONTROL_SCRIPT)
        self.assertIn("Check for Updates",CONTROL_SCRIPT)


@unittest.skipUnless(shutil.which("git") and __import__("sys").platform.startswith("linux"),"Linux Git integration fixture")
class GitUpdateIntegration(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.remote=self.root/"remote.git"
        self.publisher=self.root/"publisher"
        self.installed=self.root/"installed"
        self.run_git(self.root,"init","--bare","--initial-branch=main",str(self.remote))
        self.run_git(self.root,"clone",str(self.remote),str(self.publisher))
        self.run_git(self.publisher,"config","user.name","Fixture")
        self.run_git(self.publisher,"config","user.email","fixture@example.invalid")
        for name in ("desktop_app.py","start.py","stable_update.py","prototype/free_device_to_mcp.py"):
            path=self.publisher/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text("version = 1\n")
        self.run_git(self.publisher,"add",".")
        self.run_git(self.publisher,"commit","-m","Initial fixture")
        self.run_git(self.publisher,"push","origin","main")
        self.run_git(self.root,"clone",str(self.remote),str(self.installed))
        self.current=self.run_git(self.installed,"rev-parse","HEAD")
        self.addCleanup(patch.stopall)
        patch.object(u,"OFFICIAL",str(self.remote)).start()
        patch.object(u,"OFFICIAL_ORIGINS",{str(self.remote)}).start()

    @staticmethod
    def run_git(cwd,*args):
        return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True,timeout=15).stdout.strip()

    def publish(self,valid=True):
        (self.publisher/"desktop_app.py").write_text("version = 2\n" if valid else "invalid syntax =\n")
        self.run_git(self.publisher,"commit","-am","Update fixture")
        self.run_git(self.publisher,"push","origin","main")
        return self.run_git(self.publisher,"rev-parse","HEAD")

    def test_real_fast_forward_and_clean_rollback(self):
        target=self.publish()
        self.assertEqual(u.check(self.installed)["target"],target)
        with patch.object(u,"service_state",return_value=False),patch.object(u,"service") as service:
            self.assertEqual(u.apply(self.installed,self.current,target)["status"],"updated")
            self.assertEqual(self.run_git(self.installed,"rev-parse","HEAD"),target)
            service.assert_not_called()
            bad=self.publish(False)
            with self.assertRaisesRegex(u.UpdateError,"source preflight"):
                u.apply(self.installed,target,bad)
            service.assert_not_called()
            good=self.publish()
            with patch.object(u,"validate_source",side_effect=u.UpdateError("fixture post-merge validation failure")):
                with self.assertRaisesRegex(u.UpdateError,"Previous revision"):
                    u.apply(self.installed,target,good)
        self.assertEqual(self.run_git(self.installed,"rev-parse","HEAD"),target)
        self.assertEqual((self.installed/"desktop_app.py").read_text(),"version = 2\n")
        self.assertEqual(self.run_git(self.installed,"status","--porcelain"),"")

    def test_preflight_rejects_symlink_and_oversized_source(self):
        path=self.publisher/"desktop_app.py"
        path.unlink()
        path.symlink_to("start.py")
        self.run_git(self.publisher,"add","desktop_app.py")
        self.run_git(self.publisher,"commit","-m","Symlink fixture")
        self.run_git(self.publisher,"push","origin","main")
        target=self.run_git(self.publisher,"rev-parse","HEAD")
        with patch.object(u,"service_state") as state:
            with self.assertRaisesRegex(u.UpdateError,"source preflight"):
                u.apply(self.installed,self.current,target)
            state.assert_not_called()
        path.unlink()
        path.write_text("x = 1")
        self.run_git(self.publisher,"add","desktop_app.py")
        self.run_git(self.publisher,"commit","-m","Regular file fixture")
        self.run_git(self.publisher,"push","origin","main")
        target=self.run_git(self.publisher,"rev-parse","HEAD")
        with patch.object(u,"MAX_PREFLIGHT_SOURCE",2),patch.object(u,"service_state") as state:
            with self.assertRaisesRegex(u.UpdateError,"source preflight"):
                u.apply(self.installed,self.current,target)
            state.assert_not_called()

    def test_real_dirty_and_feature_branch_refused(self):
        (self.installed/"notes.txt").write_text("Do not delete")
        with self.assertRaisesRegex(u.UpdateError,"Local changes"):u.check(self.installed)
        (self.installed/"notes.txt").unlink()
        self.run_git(self.installed,"switch","-c","test-feature")
        with self.assertRaisesRegex(u.UpdateError,"branch"):u.check(self.installed)

class UpdateScheduleTests(unittest.TestCase):
    def test_startup_once_and_weekly_interval(self):
        schedule=UpdateCheckSchedule()
        schedule.observe(False)
        self.assertTrue(schedule.due(0))
        schedule.begin(0)
        for now in (1,60,UPDATE_INTERVAL_SECONDS-1):
            schedule.observe(False)
            self.assertFalse(schedule.due(now))
        self.assertTrue(schedule.due(UPDATE_INTERVAL_SECONDS))
        schedule.begin(UPDATE_INTERVAL_SECONDS)
        self.assertFalse(schedule.due(UPDATE_INTERVAL_SECONDS+1))

    def test_start_stop_and_manual_request(self):
        schedule=UpdateCheckSchedule()
        schedule.observe(False);schedule.begin(0)
        schedule.observe(True)
        self.assertTrue(schedule.due(1));schedule.begin(1)
        schedule.observe(True)
        self.assertFalse(schedule.due(2))
        schedule.observe(False)
        self.assertTrue(schedule.due(3));schedule.begin(3)
        schedule.request()
        self.assertTrue(schedule.due(4));schedule.begin(4)
        self.assertFalse(schedule.due(5))

    def test_busy_lifecycle_changes_coalesce_until_worker_available(self):
        schedule=UpdateCheckSchedule()
        schedule.observe(True);schedule.begin(10)
        schedule.observe(False);schedule.observe(True);schedule.request()
        self.assertTrue(schedule.due(20))
        schedule.begin(20)
        self.assertFalse(schedule.due(21))

    def test_update_controls_first_in_general_and_available_offline(self):
        self.assertIn("general.prepend(updateSection)",CONTROL_SCRIPT)
        self.assertIn("heading.after(updateSection)",CONTROL_SCRIPT)
        self.assertIn("desktop-check-updates",CONTROL_SCRIPT)
        self.assertIn("Last check:",CONTROL_SCRIPT)
        self.assertIn("weekly while the app is open",CONTROL_SCRIPT)
