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

@unittest.skipUnless(os.name=="posix","POSIX signal lifecycle")
class LoginAgentLauncherTests(unittest.TestCase):
    def test_login_agent_requires_saved_configuration_before_network(self):
        import signal
        import start
        original=signal.getsignal(signal.SIGTERM)
        with patch.object(start.sys,"platform","darwin"), \
             patch.object(start.os,"geteuid",return_value=1000), \
             patch.object(start.sys,"argv",["start.py","--no-app","--login-agent"]), \
             patch.object(start,"load_config",return_value={}), \
             patch.object(start,"read_tunnels") as network:
            self.assertEqual(start.main(),1)
            network.assert_not_called()
        self.assertEqual(signal.getsignal(signal.SIGTERM),original)

    def test_signal_during_login_agent_wait_sets_only_flag(self):
        import signal
        import start
        stop=start.LoginAgentStop()
        old=signal.signal(signal.SIGTERM,lambda *_:stop.set())
        try:
            def interrupted_sleep(seconds):
                self.assertEqual(seconds,0.5)
                signal.raise_signal(signal.SIGTERM)
            with patch.object(start.time,"sleep",side_effect=interrupted_sleep) as sleep:
                self.assertTrue(stop.wait(0.5))
                self.assertTrue(stop.is_set())
                self.assertTrue(stop.wait(0.5))
                sleep.assert_called_once_with(0.5)
        finally:
            signal.signal(signal.SIGTERM,old)

    def test_sigterm_stops_owned_synthetic_child(self):
        import signal
        import sys
        import select
        # Actual POSIX signal and child process, no tunnel, account, config
        # write, user service, dashboard, or persistent permission.
        code=r"""
import os,subprocess,sys
from unittest.mock import patch
import start
origin="https://fixture.ngrok-free.dev"
original_popen=subprocess.Popen
owned=[]
def spawn(*args,**kwargs):
    child=original_popen([sys.executable,"-c","import time; time.sleep(30)"],
                         stdin=subprocess.DEVNULL)
    owned.append(child)
    print("FIXTURE_CHILD_READY",flush=True)
    return child
with patch.object(start.sys,"platform","darwin"), patch.object(start.os,"geteuid",return_value=1000), \
     patch.object(start.sys,"argv",["start.py","--no-app","--login-agent"]), \
     patch.object(start,"load_config",return_value={"origin":origin,"minutes":60}), \
     patch.object(start,"read_tunnels",return_value=[{}]), \
     patch.object(start,"matching_origins",return_value={origin}), \
     patch.object(start,"save_config"), patch.object(start.subprocess,"Popen",side_effect=spawn):
    result=start.main()
assert result==0 and len(owned)==1 and owned[0].poll() is not None
print("FIXTURE_CHILD_STOPPED",flush=True)
"""
        # Use unbuffered byte reads so select reflects the pipe, not a
        # TextIOWrapper's read-ahead buffer.
        with subprocess.Popen([sys.executable,"-u","-c",code],stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,bufsize=0) as proc:
            try:
                import time
                deadline=time.monotonic()+12
                output=b""
                while b"FIXTURE_CHILD_READY" not in output:
                    remaining=deadline-time.monotonic()
                    self.assertGreater(remaining,0,"Synthetic launcher never became ready")
                    readable,_,_=select.select([proc.stdout],[],[],remaining)
                    self.assertTrue(readable,"Synthetic launcher startup timed out")
                    block=os.read(proc.stdout.fileno(),4096)
                    self.assertTrue(block,"Synthetic launcher exited before readiness")
                    output+=block
                proc.send_signal(signal.SIGTERM)
                stdout,stderr=proc.communicate(timeout=12)
                self.assertEqual(proc.returncode,0,(output+stdout,stderr))
                self.assertIn(b"FIXTURE_CHILD_STOPPED",stdout)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        proc.kill();proc.wait()
