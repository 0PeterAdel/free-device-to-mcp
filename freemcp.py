"""Linux user-service CLI; no privileged operations."""
import argparse
import subprocess
import sys
from pathlib import Path
import os
import shutil

ROOT=Path(__file__).resolve().parent
UNIT="freemcp.service"


def service(*args):
    return subprocess.run(["systemctl","--user",*args,UNIT],check=False).returncode


def main():
    parser=argparse.ArgumentParser(prog="freemcp")
    parser.add_argument("command",choices=["run","status","stop","app","background","logs","uninstall"])
    args=parser.parse_args()
    if not sys.platform.startswith("linux") or os.geteuid()==0:
        parser.error("Linux regular user required")
    if args.command=="run":
        code=service("start")
        if code==0:
            print("FreeMCP service start requested. Use freemcp status or freemcp app.")
        return code
    if args.command=="status":
        return service("status","--no-pager")
    if args.command=="stop":
        return service("stop")
    if args.command=="logs":
        return subprocess.run(["journalctl","--user","-u",UNIT,"-n","80","--no-pager"],check=False).returncode
    if args.command=="app":
        return subprocess.run([sys.executable,str(ROOT/"desktop_app.py")],check=False).returncode
    if args.command=="background":
        from linux_background import main as background_main
        return background_main()
    if args.command=="uninstall":
        from installers.linux.setup_local import uninstall
        return uninstall()
    return 1


if __name__=="__main__":
    raise SystemExit(main())
