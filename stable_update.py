"""User-confirmed stable-channel updates for the installed Linux checkout.

Never changes a development branch, local modifications or ngrok/OAuth config.
Network access is pinned to the official repository and refs/heads/main.
"""
import http.client
import json
from pathlib import Path
import re
import secrets
import subprocess
import time

OFFICIAL="https://github.com/0PeterAdel/free-device-to-mcp.git"
MAIN="refs/heads/main"
UNIT="freemcp.service"
SHA=re.compile(r"[0-9a-f]{40}")
SOURCE_FILES=("desktop_app.py","start.py","stable_update.py","prototype/free_device_to_mcp.py")
MAX_PREFLIGHT_SOURCE=4*1024*1024
OFFICIAL_ORIGINS={OFFICIAL,OFFICIAL[:-4],"git@github.com:0PeterAdel/free-device-to-mcp.git"}


class UpdateError(RuntimeError):
    pass


def _run(argv,root,timeout=20):
    try:
        return subprocess.run(argv,cwd=root,stdin=subprocess.DEVNULL,
                              capture_output=True,text=True,timeout=timeout,check=False)
    except (OSError,subprocess.SubprocessError) as exc:
        raise UpdateError("Update operation unavailable or timed out.") from exc


def git(root,*args,timeout=20):
    result=_run(["git","-c","core.hooksPath=/dev/null","-c","credential.interactive=false",*args],root,timeout)
    if result.returncode:
        raise UpdateError("Git operation failed: "+args[0]+". Your checkout was not force-reset.")
    return result.stdout.strip()


def revision(value):
    if not SHA.fullmatch(value): raise UpdateError("Invalid repository revision.")
    return value


def checkout(root):
    root=Path(root).resolve()
    if Path(git(root,"rev-parse","--show-toplevel")).resolve()!=root:
        raise UpdateError("Not an installed FreeMCP Git checkout.")
    if git(root,"remote","get-url","origin") not in OFFICIAL_ORIGINS:
        raise UpdateError("Updates are available only for the official FreeMCP repository.")
    if git(root,"rev-parse","--abbrev-ref","HEAD")!="main":
        raise UpdateError("Test/development branch detected. Stable updates are disabled.")
    if git(root,"status","--porcelain","--untracked-files=normal"):
        raise UpdateError("Local changes detected. Save them before updating.")
    return revision(git(root,"rev-parse","HEAD"))


def check(root):
    """Read the advertised main revision, without downloading or applying code."""
    current=checkout(root)
    raw=git(root,"ls-remote","--exit-code",OFFICIAL,MAIN)
    fields=raw.split()
    if len(fields)!=2 or fields[1]!=MAIN: raise UpdateError("Invalid stable-channel response.")
    target=revision(fields[0])
    return {"status":"current" if current==target else "available",
            "current":current,"target":target,
            "message":"FreeMCP is up to date." if current==target else "A new stable revision is available."}


def service_state(root):
    result=_run(["systemctl","--user","is-active",UNIT],root,5)
    state=result.stdout.strip()
    if state=="active" and result.returncode==0: return True
    if state in ("inactive","failed") and result.returncode!=0: return False
    raise UpdateError("Cannot determine the local bridge state.")


def service(root,action):
    if action not in ("start","stop"): raise UpdateError("Unsupported service action.")
    if _run(["systemctl","--user",action,UNIT],root,25).returncode:
        raise UpdateError("Could not "+action+" the local bridge.")


def dashboard_state():
    conn=http.client.HTTPConnection("127.0.0.1",8770,timeout=1.5)
    try:
        conn.request("GET","/state")
        res=conn.getresponse()
        raw=res.read(2*1024*1024+1)
        if res.status!=200 or len(raw)>2*1024*1024: raise ValueError()
        state=json.loads(raw)
        if not isinstance(state,dict) or not isinstance(state.get("jobs"),list) or not isinstance(state.get("url"),str):
            raise ValueError()
        return state
    except (OSError,ValueError,http.client.HTTPException) as exc:
        raise UpdateError("Local bridge health could not be verified.") from exc
    finally:
        conn.close()


def maintenance(owner,enable):
    """Reserve an idle bridge before stopping it; never send the nonce remotely."""
    state=dashboard_state()
    nonce=state.get("nonce")
    if not isinstance(nonce,str) or not nonce:raise UpdateError("Local maintenance authorization unavailable.")
    conn=http.client.HTTPConnection("127.0.0.1",8770,timeout=3)
    try:
        conn.request("POST","/update-maintenance",json.dumps({"owner":owner,"enable":enable}),
                     {"Content-Type":"application/json","Origin":"http://127.0.0.1:8770","X-Local-Nonce":nonce})
        res=conn.getresponse();res.read(4096)
        if res.status!=204:raise UpdateError("Bridge is busy or does not support safe updates. Finish outstanding work and retry.")
    except (OSError,http.client.HTTPException) as exc:
        raise UpdateError("Could not reserve the bridge for update.") from exc
    finally:conn.close()


def wait_healthy(seconds=25):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        try:
            dashboard_state()
            return
        except UpdateError:
            time.sleep(.3)
    raise UpdateError("Updated bridge did not become healthy.")


def validate_target(root,target,*,windows=False):
    """Compile fixed regular-file blobs from the confirmed commit before shutdown.

    No worktree changes, imports or execution of candidate code. Read only the
    bounded Git objects identified by the exact revision, not arbitrary paths.
    """
    target=revision(target)
    names=SOURCE_FILES+("windows_lifecycle.py",) if windows else SOURCE_FILES
    for name in names:
        try:
            entry=git(root,"ls-tree",target,"--",name)
            meta,filename=entry.split("\t",1)
            mode,kind,oid=meta.split()
            if filename!=name or mode not in ("100644","100755") or kind!="blob":
                raise ValueError()
            oid=revision(oid)
            size=int(git(root,"cat-file","-s",oid))
            if not 0<=size<=MAX_PREFLIGHT_SOURCE:
                raise ValueError()
            result=subprocess.run(["git","cat-file","blob",oid],cwd=root,
                                  stdin=subprocess.DEVNULL,capture_output=True,
                                  timeout=20,check=False)
            if result.returncode or len(result.stdout)!=size:
                raise ValueError()
            compile(result.stdout,name,"exec")
        except (OSError,ValueError,SyntaxError,subprocess.SubprocessError,UpdateError):
            raise UpdateError("Selected revision failed source preflight: "+name+". No update was applied.") from None


def validate_source(root):
    for name in SOURCE_FILES:
        path=Path(root)/name
        try:
            compile(path.read_bytes(),str(path),"exec")
        except (OSError,SyntaxError) as exc:
            raise UpdateError("Updated source failed preflight validation.") from exc


def apply(root,current,target):
    """Apply the exact confirmed stable revision; keep an offline bridge offline."""
    root=Path(root).resolve()
    current,target=revision(current),revision(target)
    if current==target or checkout(root)!=current: raise UpdateError("Checkout changed; check for updates again.")
    git(root,"fetch","--no-tags","--no-recurse-submodules",OFFICIAL,MAIN,timeout=90)
    if revision(git(root,"rev-parse","FETCH_HEAD"))!=target:
        raise UpdateError("Main changed during download; check for updates again.")
    if _run(["git","merge-base","--is-ancestor",current,target],root).returncode:
        raise UpdateError("Stable update is not a fast-forward. No changes were applied.")
    if checkout(root)!=current: raise UpdateError("Local checkout changed during download.")
    validate_target(root,target)
    if checkout(root)!=current: raise UpdateError("Local checkout changed during preflight.")
    online=service_state(root)
    if online and dashboard_state()["jobs"]:
        raise UpdateError("Finish or cancel pending and running commands before updating.")
    stopped=False
    moved=False
    owner=secrets.token_hex(16)
    reserved=False
    try:
        if online:
            maintenance(owner,True)
            reserved=True
            service(root,"stop")
            stopped=True
        if checkout(root)!=current: raise UpdateError("Checkout changed before update.")
        git(root,"merge","--ff-only","--no-edit",target)
        moved=True
        if checkout(root)!=target: raise UpdateError("Updated checkout did not match the selected revision.")
        validate_source(root)
        if online:
            service(root,"start")
            wait_healthy()
        return {"status":"updated","current":target,"target":target,"message":"Updated. Restarting the desktop app."}
    except UpdateError as exc:
        # Roll back only our own clean, exact fast-forward. Never discard user edits.
        try:
            if moved:
                if checkout(root)!=target: raise UpdateError("Checkout changed; automatic rollback refused.")
                if online: service(root,"stop")
                git(root,"reset","--keep",current)
                if checkout(root)!=current: raise UpdateError("Previous revision could not be restored.")
            if online and reserved:
                if stopped or not service_state(root):
                    service(root,"start")
                    wait_healthy()
                else:
                    maintenance(owner,False)
        except UpdateError as restore:
            raise UpdateError("Update failed and recovery requires manual attention: "+str(restore)) from exc
        raise UpdateError(str(exc)+" Previous revision retained or restored.") from exc
