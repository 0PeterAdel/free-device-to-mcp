"""LaunchAgent contracts using disposable files and a launchctl fixture."""
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import macos_lifecycle as m


@unittest.skipUnless(os.name=="posix","POSIX file ownership and paths")
class LoginAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name).resolve()
        self.loaded=False
        self.running=False
        self.calls=[]
        self.fail_bootstrap=False
        self.agent=m.LoginAgent(self.home/"source tree",Path("/usr/bin/python3"),
                                self.home,os.geteuid(),run=self.launchctl)

    def launchctl(self,argv,**kwargs):
        self.calls.append(argv[1:])
        self.assertEqual(argv[0],"/bin/launchctl")
        self.assertEqual(kwargs["stdin"],subprocess.DEVNULL)
        verb=argv[1]
        if verb=="print":
            if argv[2]==self.agent.domain:
                return subprocess.CompletedProcess(argv,0,"domain","")
            if not self.loaded:
                return subprocess.CompletedProcess(argv,113,"","Could not find service")
            return subprocess.CompletedProcess(argv,0,
                f"path = {self.agent.path}\nstate = {'running' if self.running else 'not running'}\nlast exit code = 0\n","")
        if verb=="bootstrap":
            if self.fail_bootstrap:return subprocess.CompletedProcess(argv,1,"","denied")
            self.loaded=self.running=True
        elif verb=="kickstart":
            self.running=True
        elif verb=="bootout":
            self.loaded=self.running=False
        else:self.fail("Unexpected lifecycle operation: "+verb)
        return subprocess.CompletedProcess(argv,0,"","")

    def test_enable_stop_start_disable(self):
        self.assertFalse(self.agent.status()["configured_for_login"])
        self.assertTrue(self.agent.enable()["running"])
        with self.agent.path.open("rb") as f: config=plistlib.load(f)
        self.assertEqual(config["ProgramArguments"],
            ["/usr/bin/python3",str(self.home/"source tree/start.py"),"--no-app","--login-agent"])
        self.assertTrue(config["RunAtLoad"])
        self.assertFalse(config["KeepAlive"])
        self.assertEqual(config["LimitLoadToSessionType"],"Aqua")
        self.assertEqual(self.agent.path.stat().st_mode&0o777,0o600)
        self.assertTrue(self.agent.stop()["configured_for_login"])
        self.assertFalse(self.loaded)
        self.assertTrue(self.agent.start()["running"])
        self.running=False
        self.assertTrue(self.agent.start()["running"])
        self.assertIn(["kickstart",self.agent.target],self.calls)
        self.assertFalse(self.agent.disable()["configured_for_login"])
        self.assertFalse(self.agent.path.exists())

    def test_unmanaged_plist_is_never_overwritten_or_removed(self):
        self.agent.path.parent.mkdir(parents=True)
        original=plistlib.dumps({"Label":m.LABEL,"ProgramArguments":["/other"]})
        self.agent.path.write_bytes(original)
        for action in ("enable","disable","stop","start"):
            with self.assertRaises(m.LifecycleError):getattr(self.agent,action)()
        self.assertEqual(self.agent.path.read_bytes(),original)
        self.assertEqual(self.calls,[])

    def test_unknown_loaded_job_is_never_stopped(self):
        self.loaded=True
        with self.assertRaises(m.LifecycleError):self.agent.stop()
        self.assertNotIn(["bootout",self.agent.target],self.calls)

    def test_symlink_launchagent_directory_is_rejected(self):
        library=self.home/"Library"
        library.mkdir()
        other=self.home/"other"
        other.mkdir()
        (library/"LaunchAgents").symlink_to(other,target_is_directory=True)
        with self.assertRaises(m.LifecycleError):self.agent.enable()
        self.assertEqual(list(other.iterdir()),[])

    def test_failed_bootstrap_is_not_retried(self):
        self.fail_bootstrap=True
        with self.assertRaises(m.LifecycleError):self.agent.enable()
        self.assertEqual(sum(x[0]=="bootstrap" for x in self.calls),1)
        self.assertTrue(self.agent.status()["configured_for_login"])
        self.assertFalse(self.loaded)
        self.assertFalse(self.agent.disable()["configured_for_login"])

    def test_stop_before_enable_does_not_create_file(self):
        with self.assertRaises(m.LifecycleError):self.agent.start()
        self.assertFalse(self.agent.stop()["configured_for_login"])
        self.assertFalse(self.agent.path.exists())


class LoginAgentPlatformTests(unittest.TestCase):
    def test_non_macos_cli_cannot_register(self):
        with patch.object(m.sys,"platform","linux"),patch.object(m,"LoginAgent") as agent:
            self.assertEqual(m.main(["enable"]),2)
            agent.assert_not_called()
