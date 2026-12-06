"""Fixed local actions for the Windows native desktop, never an MCP endpoint.

The caller owns the launcher process. A source update must reserve an idle
owned bridge, stop it, apply exactly the reviewed official revision, and
verify health on restart. This module never terminates or launches a service.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import stable_update as u

ROOT=Path(__file__).resolve().parent
RUN_KEY=r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME="FreeMCP.Desktop"

def startup_command(exe,python,root):
    paths=[Path(p) for p in (exe,python,root)]
    if not all(p.is_absolute() and '"' not in str(p) for p in paths):
        raise u.UpdateError("Invalid startup paths.")
    exe,python,root=paths
    if not re.fullmatch(r"FreeMCP\.Desktop(?:-win-(?:x64|x86|arm64))?\.exe",exe.name,re.I) or not exe.is_file() or not python.is_file() or not (root/"start.py").is_file():
        raise u.UpdateError("Native startup executable is unavailable.")
    # Run values are limited to 260 characters. Quote the executable even
    # when its path has no spaces; never invoke cmd or a shell.
    command=subprocess.list2cmdline([str(exe),str(python),str(root),"--sign-in"])
    if len(command)>260:raise u.UpdateError("Install path is too long for Windows sign-in startup.")
    return command

def startup(exe,action):
    import winreg
    command=startup_command(exe,sys.executable,ROOT)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_QUERY_VALUE) as key:
            try:value,kind=winreg.QueryValueEx(key,RUN_NAME)
            except FileNotFoundError:value,kind=None,None
    except FileNotFoundError:value,kind=None,None
    if value is not None and (kind!=winreg.REG_SZ or value!=command):
        raise u.UpdateError("An existing startup entry belongs to another installation; it was not changed.")
    if action=="enable":
        # Only register a configured installation; never infer access consent.
        import start
        if not start.load_config().get("origin"):raise u.UpdateError("Start and configure FreeMCP before enabling sign-in startup.")
        start.ngrok_origin(start.load_config()["origin"])
        if value is None:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key,RUN_NAME,0,winreg.REG_SZ,command)
    elif action=="disable" and value is not None:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key,RUN_NAME)
    return {"enabled":action=="enable" or (action=="status" and value is not None)}

def ports_idle():
    for port in (8769,8770):
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            s.settimeout(2)
            try:s.connect(("127.0.0.1",port))
            except ConnectionRefusedError:continue
            except OSError:raise u.UpdateError("Cannot verify that the local bridge is stopped.") from None
            raise u.UpdateError("A local bridge is still listening; no update was applied.")

def prepare(root,current,target):
    current,target=u.revision(current),u.revision(target)
    if current==target or u.checkout(root)!=current:raise u.UpdateError("Checkout changed; check again.")
    u.git(root,"fetch","--no-tags","--no-recurse-submodules",u.OFFICIAL,u.MAIN,timeout=90)
    if u.git(root,"rev-parse","FETCH_HEAD")!=target:raise u.UpdateError("Main changed; check again.")
    if u._run(["git","merge-base","--is-ancestor",current,target],root).returncode:raise u.UpdateError("Not a fast-forward.")
    if u.checkout(root)!=current:raise u.UpdateError("Local changes detected.")
    return {"status":"prepared"}

def rollback(root,current,target):
    current,target=u.revision(current),u.revision(target)
    ports_idle()
    if u.checkout(root)!=target:raise u.UpdateError("Checkout changed; rollback refused.")
    if u._run(["git","merge-base","--is-ancestor",current,target],root).returncode:raise u.UpdateError("Rollback ancestry invalid.")
    u.git(root,"reset","--keep",current)
    if u.checkout(root)!=current:raise u.UpdateError("Previous revision could not be restored.")
    return {"status":"restored"}

def apply(root,current,target):
    current,target=u.revision(current),u.revision(target)
    ports_idle()
    if current==target or u.checkout(root)!=current or u.git(root,"rev-parse","FETCH_HEAD")!=target:raise u.UpdateError("Prepared update changed; no update applied.")
    if u._run(["git","merge-base","--is-ancestor",current,target],root).returncode:raise u.UpdateError("Not a fast-forward.")
    moved=False
    try:
        u.git(root,"merge","--ff-only","--no-edit",target)
        moved=True
        if u.checkout(root)!=target:raise u.UpdateError("Updated checkout changed.")
        u.validate_source(root)
        return {"status":"updated"}
    except u.UpdateError as exc:
        if moved:rollback(root,current,target)
        raise u.UpdateError("Update failed; verify the previous checkout before restarting.") from exc

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["check","prepare","apply","rollback","verify","reserve","release","startup-status","startup-enable","startup-disable","storage"])
    p.add_argument("values",nargs="*")
    a=p.parse_args()
    try:
        if os.name!="nt":raise u.UpdateError("Windows desktop only.")
        if a.action=="check" and not a.values:r=u.check(ROOT)
        elif a.action in ("prepare","apply","rollback") and len(a.values)==2:r={"prepare":prepare,"apply":apply,"rollback":rollback}[a.action](ROOT,*a.values)
        elif a.action=="verify" and len(a.values)==1:r={"matches":u.checkout(ROOT)==u.revision(a.values[0])}
        elif a.action in ("reserve","release") and len(a.values)==1 and re.fullmatch(r"[0-9a-f]{32}",a.values[0]):
            u.maintenance(a.values[0],a.action=="reserve");r={"status":"ok"}
        elif a.action.startswith("startup-") and len(a.values)==1:r=startup(a.values[0],a.action[8:])
        elif a.action=="storage" and not a.values:
            from prototype.windows_private import available
            r={"available":available()}
        else:raise u.UpdateError("Invalid local desktop action.")
        print(json.dumps(r));return 0
    except (u.UpdateError,OSError,ValueError,KeyError) as exc:
        print(json.dumps({"error":str(exc)[:300]}));return 1

if __name__=="__main__":raise SystemExit(main())
