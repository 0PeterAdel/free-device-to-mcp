"""Explicit current-user macOS background runtime controls.

Run locally from the FreeMCP checkout. No MCP/web action, privileged daemon,
automatic installation, shell evaluation, or changes to authorization.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile

import start

LABEL="io.github.freemcp.bridge"
LAUNCHCTL="/bin/launchctl"


class LifecycleError(RuntimeError):
    pass


def agent_definition(root,python,home):
    root,python,home=map(Path,(root,python,home))
    if not all(p.is_absolute() and not any(ord(c)<32 or ord(c)==127 for c in str(p))
               for p in (root,python,home)):
        raise LifecycleError("Use absolute local installation paths.")
    # A deterministic PATH works without a shell, including both Homebrew
    # architectures and the documented user-local ngrok location.
    paths=(home/".local/bin",Path("/opt/homebrew/bin"),Path("/usr/local/bin"),
           Path("/usr/bin"),Path("/bin"),Path("/usr/sbin"),Path("/sbin"))
    if any(":" in str(p) for p in paths):
        raise LifecycleError("Unsupported PATH component.")
    return {
        "Label":LABEL,
        "ProgramArguments":[str(python),str(root/"start.py"),"--no-app","--login-agent"],
        "WorkingDirectory":str(root),
        "EnvironmentVariables":{"PATH":":".join(map(str,paths))},
        "RunAtLoad":True,
        "KeepAlive":False,
        "LimitLoadToSessionType":"Aqua",
        "ExitTimeOut":30,
    }


class LoginAgent:
    def __init__(self,root,python,home,uid,run=subprocess.run):
        self.home=Path(home).resolve()
        self.path=self.home/"Library/LaunchAgents"/(LABEL+".plist")
        self.definition=agent_definition(Path(root).resolve(),Path(python).absolute(),self.home)
        self.uid=uid
        self.domain="gui/"+str(uid)
        self.target=self.domain+"/"+LABEL
        self.run=run

    def _call(self,*args):
        try:
            return self.run([LAUNCHCTL,*args],stdin=subprocess.DEVNULL,
                            capture_output=True,text=True,timeout=40,check=False,
                            env={**os.environ,"LC_ALL":"C"})
        except (OSError,subprocess.SubprocessError):
            raise LifecycleError("launchctl unavailable or timed out; inspect status before retrying.") from None

    def _directory(self,create=False):
        for directory in (self.home/"Library",self.path.parent):
            try:
                info=directory.lstat()
            except FileNotFoundError:
                if not create:return False
                directory.mkdir(mode=0o700)
                info=directory.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=self.uid
                    or info.st_mode&0o022):
                raise LifecycleError("Refusing to use an unsafe LaunchAgents directory.")
        return True

    def installed(self):
        if not self._directory():return False
        try:
            info=self.path.lstat()
        except FileNotFoundError:
            return False
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid
                or info.st_nlink!=1 or info.st_mode&0o022 or info.st_size>16384):
            raise LifecycleError("Refusing to modify an unexpected LaunchAgent file.")
        try:
            with self.path.open("rb") as handle:
                current=plistlib.load(handle)
        except (OSError,ValueError,plistlib.InvalidFileException):
            raise LifecycleError("Cannot verify existing LaunchAgent; it was not changed.") from None
        if current!=self.definition:
            raise LifecycleError("Existing LaunchAgent differs from this checkout; it was not changed.")
        return True

    def status(self):
        installed=self.installed()
        if self._call("print",self.domain).returncode:
            raise LifecycleError("No accessible graphical login session. Use a local regular-user Terminal.")
        result=self._call("print",self.target)
        if result.returncode:
            if result.returncode!=113 and "Could not find service" not in result.stderr:
                raise LifecycleError("Cannot verify the LaunchAgent status.")
            return {"configured_for_login":installed,"loaded":False,"running":False,"last_exit_code":None}
        # Never stop another job merely because it uses our label.
        path=re.search(r"(?m)^\s*path = (.+)$",result.stdout)
        if not installed or not path or path.group(1).strip()!=str(self.path):
            raise LifecycleError("LaunchAgent identity could not be verified; no changes made.")
        state=re.search(r"(?m)^\s*state = (.+)$",result.stdout)
        exit_code=re.search(r"(?m)^\s*last exit code = (-?\d+)\s*$",result.stdout)
        return {"configured_for_login":True,"loaded":True,
                "running":bool(state and state.group(1).strip()=="running"),
                "last_exit_code":int(exit_code.group(1)) if exit_code else None}

    def _write_new(self):
        self._directory(create=True)
        fd,temporary=tempfile.mkstemp(prefix=".freemcp-agent-",dir=self.path.parent)
        try:
            with os.fdopen(fd,"wb") as handle:
                plistlib.dump(self.definition,handle)
            # No replacement of an existing file, including concurrent setup.
            os.link(temporary,self.path)
        finally:
            os.unlink(temporary)

    def start(self):
        state=self.status()
        if not state["configured_for_login"]:
            raise LifecycleError("Enable the login agent explicitly before starting it.")
        if not state["running"]:
            if state["loaded"]:
                result=self._call("kickstart",self.target)
            else:
                result=self._call("bootstrap",self.domain,str(self.path))
            if result.returncode:
                raise LifecycleError("LaunchAgent start failed. Check Login Items & Extensions and local setup; no retry was forced.")
        return self.status()

    def enable(self):
        state=self.status()
        if not state["configured_for_login"]:
            self._write_new()
        return self.start()

    def stop(self):
        state=self.status()
        if state["loaded"]:
            result=self._call("bootout",self.target)
            if result.returncode:
                raise LifecycleError("LaunchAgent stop failed; inspect status before retrying.")
        state=self.status()
        if state["loaded"]:
            raise LifecycleError("LaunchAgent is still loaded.")
        return state

    def disable(self):
        self.stop()
        if self.installed():
            self.path.unlink()
        return self.status()


def verify_setup(agent):
    cfg=start.load_config()
    start.ngrok_origin(cfg.get("origin"))
    start.duration_arguments(cfg.get("minutes",60))
    path=agent.definition["EnvironmentVariables"]["PATH"]
    binary=shutil.which("ngrok",path=path)
    if not binary:
        raise LifecycleError("Install ngrok in a documented user-local or Homebrew location first.")
    try:
        result=subprocess.run([binary,"config","check"],stdin=subprocess.DEVNULL,
                              capture_output=True,timeout=8,check=False)
    except (OSError,subprocess.SubprocessError):
        raise LifecycleError("Cannot verify ngrok configuration.") from None
    if result.returncode:
        raise LifecycleError("Configure ngrok interactively first.")


def main(argv=None):
    parser=argparse.ArgumentParser(description="FreeMCP macOS current-user login agent")
    parser.add_argument("action",choices=("status","enable","start","stop","disable"))
    args=parser.parse_args(argv)
    if sys.platform!="darwin" or os.geteuid()==0:
        print("Use this command as a regular user on macOS.",file=sys.stderr)
        return 2
    try:
        agent=LoginAgent(start.ROOT,sys.executable,Path.home(),os.geteuid())
        if args.action in ("enable","start"):
            verify_setup(agent)
        if args.action=="enable":
            if not sys.stdin.isatty():
                raise LifecycleError("Enable requires explicit local terminal consent.")
            if input("Enable FreeMCP at sign-in and start its background bridge now? [y/N] ").strip().lower() not in ("y","yes"):
                print("No changes made.")
                return 0
        state=getattr(agent,args.action)()
        print(json.dumps(state))
        if args.action in ("enable","start") and not state["running"]:
            print("Launch requested, not yet confirmed running. Check status and the local dashboard.")
        return 0
    except (OSError,ValueError,TypeError,RuntimeError,EOFError,KeyboardInterrupt) as exc:
        print(str(exc) if isinstance(exc,LifecycleError) else "FreeMCP lifecycle operation did not complete. Check local setup and status.",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
