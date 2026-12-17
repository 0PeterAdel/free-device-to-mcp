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
import stat
import tempfile
import subprocess
import sys
import stable_update as u

ROOT=Path(__file__).resolve().parent
STARTUP_NAME="FreeMCP Desktop.lnk"

def startup_command(exe,python,root):
    paths=[Path(p) for p in (exe,python,root)]
    if not all(p.is_absolute() and '"' not in str(p) for p in paths):
        raise u.UpdateError("Invalid startup paths.")
    exe,python,root=paths
    if not re.fullmatch(r"FreeMCP\.Desktop(?:-win-(?:x64|x86|arm64))?\.exe",exe.name,re.I) or not exe.is_file() or not python.is_file() or not (root/"start.py").is_file():
        raise u.UpdateError("Native startup executable is unavailable.")
    return str(exe),subprocess.list2cmdline([str(python),str(root),"--sign-in"]),str(root)

def _same_path(a,b):
    if not a or not b or not Path(a).is_absolute() or not Path(b).is_absolute():return False
    try:return os.path.samefile(a,b)
    except OSError:return False

def _windows_arguments(value):
    # Compare the actual Windows argv rather than its equivalent quoting.
    import ctypes
    from ctypes import wintypes
    parse=ctypes.windll.shell32.CommandLineToArgvW
    parse.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
    parse.restype=ctypes.POINTER(wintypes.LPWSTR)
    free=ctypes.windll.kernel32.LocalFree
    free.argtypes=[ctypes.c_void_p];free.restype=ctypes.c_void_p
    n=ctypes.c_int()
    ptr=parse("freemcp.exe "+value,ctypes.byref(n))
    if not ptr:raise u.UpdateError("Cannot parse startup arguments.")
    try:return [ptr[i] for i in range(1,n.value)]
    finally:free(ctypes.cast(ptr,ctypes.c_void_p))

def _check_shortcut(path,shell,expected):
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or getattr(info,"st_file_attributes",0)&0x400:
        raise u.UpdateError("Unexpected startup shortcut object.")
    link=shell.CreateShortcut(str(path))
    actual_args=_windows_arguments(link.Arguments)
    desired_args=_windows_arguments(expected[1])
    if not _same_path(link.TargetPath,expected[0]):raise u.UpdateError("Startup shortcut target differs; it was not changed.")
    if not _same_path(link.WorkingDirectory,expected[2]):raise u.UpdateError("Startup shortcut working directory differs; it was not changed.")
    if not (len(actual_args)==len(desired_args)==3 and all(_same_path(actual_args[i],desired_args[i]) for i in (0,1)) and actual_args[2]==desired_args[2]=="--sign-in"):
        raise u.UpdateError("Startup shortcut arguments differ; it was not changed.")

def startup_shortcut(folder,shell,expected,action):
    """Manage only the exact shortcut created for this installation."""
    folder=Path(folder)
    path=folder/STARTUP_NAME
    present=path.exists() or path.is_symlink()
    if present:_check_shortcut(path,shell,expected)
    if action=="enable" and not present:
        # Stage outside the final name; Windows rename fails if the destination
        # appeared concurrently. The Startup folder is current-user only in scope.
        with tempfile.TemporaryDirectory(prefix="freemcp-startup-",dir=folder.parent) as temp:
            staged=Path(temp)/STARTUP_NAME
            link=shell.CreateShortcut(str(staged))
            link.TargetPath=expected[0]
            link.Arguments=expected[1]
            link.WorkingDirectory=expected[2]
            link.Description="FreeMCP local desktop at Windows sign-in"
            link.Save()
            _check_shortcut(staged,shell,expected)
            os.rename(staged,path)
    elif action=="disable" and present:path.unlink()
    return {"enabled":action=="enable" or (action=="status" and present)}

# Fixed Windows PowerShell / WScript.Shell adapter. User-controlled paths are
# JSON on stdin, never interpolated into the command or evaluated as script.
_SHORTCUT_SCRIPT=r"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$r=[Console]::In.ReadToEnd() | ConvertFrom-Json
if ($r.action -eq 'folder') {
    @{folder=[Environment]::GetFolderPath('Startup')} | ConvertTo-Json -Compress
} else {
    $shell=New-Object -ComObject WScript.Shell
    $link=$shell.CreateShortcut([string]$r.path)
    if ($r.action -eq 'write') {
        $link.TargetPath=[string]$r.target
        $link.Arguments=[string]$r.arguments
        $link.WorkingDirectory=[string]$r.directory
        $link.Description='FreeMCP local desktop at Windows sign-in'
        $link.Save()
    } elseif ($r.action -ne 'read') { throw 'Invalid shortcut action' }
    @{target=$link.TargetPath; arguments=$link.Arguments; directory=$link.WorkingDirectory} | ConvertTo-Json -Compress
}
"""

def shortcut_action(action,**values):
    system=os.environ.get('SystemRoot','')
    exe=Path(system)/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if not exe.is_absolute() or not exe.is_file():raise u.UpdateError('Windows PowerShell is unavailable')
    try:
        result=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-Command',_SHORTCUT_SCRIPT],
            input=json.dumps({'action':action,**values}).encode('ascii'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=False)
    except subprocess.TimeoutExpired:
        raise u.UpdateError('Windows shortcut operation timed out; check startup status before retrying.') from None
    if result.returncode:raise u.UpdateError('Windows shortcut operation failed')
    try:return json.loads(result.stdout.decode('utf-8-sig'))
    except (ValueError,UnicodeError):raise u.UpdateError('Invalid Windows shortcut result') from None

class Shortcut:
    def __init__(self,path):
        self.path=path
        # A newly staged shortcut has no on-disk data to read. Avoid an
        # unnecessary PowerShell/COM round trip; Save and the subsequent
        # independent read-back still verify the actual created shortcut.
        try:
            Path(path).lstat()
        except FileNotFoundError:
            data={'target':'','arguments':'','directory':''}
        else:
            data=shortcut_action('read',path=path)
        self.TargetPath=data['target'];self.Arguments=data['arguments'];self.WorkingDirectory=data['directory']
    def Save(self):
        shortcut_action('write',path=self.path,target=self.TargetPath,arguments=self.Arguments,directory=self.WorkingDirectory)

class ShortcutShell:
    def CreateShortcut(self,path):return Shortcut(path)

def startup(exe,action):
    expected=startup_command(exe,sys.executable,ROOT)
    if action=="enable":
        import start
        origin=start.load_config().get("origin")
        if not origin:raise u.UpdateError("Start and configure FreeMCP before enabling sign-in startup.")
        start.ngrok_origin(origin)
    folder=Path(shortcut_action('folder')['folder'])
    if not folder.is_absolute() or not folder.is_dir():raise u.UpdateError('Windows Startup folder unavailable')
    return startup_shortcut(folder,ShortcutShell(),expected,action)

def install_storage():
    """Compatibility entrypoint for older desktop executables: never install."""
    from prototype.windows_private import available
    if not available():raise u.UpdateError('Native private storage unavailable; no plaintext fallback')
    return {"available":True}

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
    u.validate_target(root,target,windows=True)
    if u.checkout(root)!=current:raise u.UpdateError("Local checkout changed during preflight.")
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
        helper=Path(root)/"windows_lifecycle.py"
        try:compile(helper.read_bytes(),str(helper),"exec")
        except (OSError,SyntaxError) as exc:raise u.UpdateError("Windows lifecycle helper failed validation.") from exc
        return {"status":"updated"}
    except u.UpdateError as exc:
        if moved:rollback(root,current,target)
        raise u.UpdateError("Update failed; verify the previous checkout before restarting.") from exc

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["check","prepare","apply","rollback","verify","reserve","release","startup-status","startup-enable","startup-disable","storage","install-storage"])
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
        elif a.action=="install-storage" and not a.values:r=install_storage()
        else:raise u.UpdateError("Invalid local desktop action.")
        print(json.dumps(r));return 0
    except (u.UpdateError,OSError,ValueError,KeyError,ImportError,subprocess.SubprocessError) as exc:
        print(json.dumps({"error":str(exc)[:300]}));return 1

if __name__=="__main__":raise SystemExit(main())
