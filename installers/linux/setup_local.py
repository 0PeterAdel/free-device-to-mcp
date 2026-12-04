"""Interactive, user-local Linux installation. No unattended sudo."""
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import webbrowser
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from installers.linux import install_launcher
import start

ROOT=Path(__file__).resolve().parents[2]
PYTHON=Path("/usr/bin/python3")
MARK="# FreeMCP managed setup"
BIN=Path.home()/".local/bin/freemcp"
UNIT=Path.home()/".config/systemd/user/freemcp.service"
RELEASES={
    "x86_64":("https://bin.ngrok.com/a/jQMhXh8f1Sf/ngrok-v3-3.39.13-linux-amd64.zip","c3bb99ccd29f6ed4a901cf88100d646256d291d80fc94f53c241f8d544f2a8a5"),
    "aarch64":("https://bin.ngrok.com/a/fHFXnkSsn7G/ngrok-v3-3.39.13-linux-arm64.zip","c99b6ad44ace52d38ae1fc90959ac0bd393cb941655ab404124ce5e5c43ec27d"),
}
MAX_DOWNLOAD=80*1024*1024


def say(message):
    if sys.stdout.isatty():
        print("\033[96m▸\033[0m",message,flush=True)
    else:
        print(">",message,flush=True)


def ask(question):
    return input(question+" [y/N] ").strip().lower() in ("y","yes")


TOKEN_PAGE = "https://dashboard.ngrok.com/get-started/your-authtoken"
DOMAIN_PAGE = "https://dashboard.ngrok.com/domains"


def open_setup_page(url):
    # Fixed official URLs only. Headless sessions can use the printed link.
    say("Open: " + url)
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    try:
        webbrowser.open(url, new=2)
    except (OSError, webbrowser.Error):
        pass


def extract_authtoken(value):
    """Accept a raw token or the official ngrok config add-authtoken command."""
    try:
        parts = shlex.split(value.strip())
    except ValueError:
        raise ValueError("Paste only your ngrok token or its setup command.") from None
    if len(parts) == 1:
        token = parts[0]
    elif len(parts) == 4 and parts[:3] == ["ngrok", "config", "add-authtoken"]:
        token = parts[3]
    else:
        raise ValueError("Paste only your ngrok token or its setup command.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", token) or token.startswith("-"):
        raise ValueError("Invalid ngrok authtoken format.")
    return token


def check(argv):
    subprocess.run(argv,check=True)


def gtk_ready():
    code="import gi; gi.require_version('Gtk','3.0'); gi.require_version('WebKit2','4.1'); from gi.repository import Gtk,WebKit2"
    return subprocess.run([str(PYTHON),"-c",code],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0


def ensure_gtk():
    if gtk_ready():
        return
    if shutil.which("pacman"):
        command=["sudo","pacman","-S","--needed","python-gobject","gtk3","webkit2gtk-4.1"]
    elif shutil.which("apt-get"):
        command=["sudo","apt-get","install","python3-gi","gir1.2-gtk-3.0","gir1.2-webkit2-4.1"]
    else:
        raise RuntimeError("Install GTK3, Python GI and WebKitGTK 4.1 through your distribution.")
    say("Missing native desktop dependencies: "+shlex.join(command))
    if not ask("Install these OS packages now?"):
        raise RuntimeError("Native desktop prerequisites not installed.")
    check(command)
    if not gtk_ready():
        raise RuntimeError("System Python cannot load GTK/WebKitGTK.")


def verified_binary(archive, expected):
    if hashlib.sha256(archive).hexdigest()!=expected:
        raise ValueError("ngrok archive checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(archive)) as package:
        entry=package.getinfo("ngrok")
        if entry.is_dir() or entry.file_size>MAX_DOWNLOAD:
            raise ValueError("Invalid ngrok archive member")
        return package.read(entry)


def ensure_ngrok():
    existing=shutil.which("ngrok")
    local=Path.home()/".local/bin/ngrok"
    if existing:
        return Path(existing).resolve()
    if local.is_file():
        return local.resolve()
    if platform.machine() not in RELEASES:
        raise RuntimeError("Install ngrok manually for this architecture.")
    url,digest=RELEASES[platform.machine()]
    say("ngrok missing. Official pinned 3.39.13 download with SHA-256 verification.")
    if not ask("Download ngrok into ~/.local/bin?"):
        raise RuntimeError("ngrok is required.")
    with urllib.request.urlopen(url,timeout=45) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("Non-HTTPS download rejected")
        archive=response.read(MAX_DOWNLOAD+1)
    if len(archive)>MAX_DOWNLOAD:
        raise ValueError("ngrok archive too large")
    binary=verified_binary(archive,digest)
    local.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".ngrok-",dir=local.parent)
    try:
        with os.fdopen(fd,"wb") as handle:
            handle.write(binary)
        os.chmod(tmp,0o700)
        # Do not overwrite an installation that appeared concurrently.
        os.link(tmp,local)
    finally:
        os.unlink(tmp)
    check([str(local),"version"])
    return local


def quote_unit(value,exec_arg=False):
    value=str(value)
    if any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("Unsupported control character in installation path")
    value=value.replace("\\","\\\\").replace('"','\\"').replace("%","%%")
    if exec_arg:
        value=value.replace("$","$$")
    return '"'+value+'"'


def service_text(root,python,ngrok):
    path=str(Path(ngrok).parent)+":"+str(Path.home()/".local/bin")+":/usr/local/bin:/usr/bin:/bin"
    return "\n".join([MARK,"[Unit]","Description=Free Device to MCP (user service)","After=network.target","",
        "[Service]","Type=simple",
        "Environment="+quote_unit("PATH="+path),"ExecStart="+quote_unit(python,True)+" "+quote_unit(Path(root)/"start.py",True)+" --no-app",
        "KillMode=control-group","KillSignal=SIGINT","TimeoutStopSec=10","Restart=no","",
        "[Install]","WantedBy=default.target",""])


def verify_unit(content):
    """Parse the exact unit with systemd before replacing the installed copy.

    The offline parser does not require an active user bus or start any service.
    ExecStart uses an absolute script path; the launcher sets its child's cwd.
    """
    analyzer=shutil.which("systemd-analyze")
    if not analyzer:
        raise RuntimeError("systemd-analyze is required to validate the service.")
    with tempfile.TemporaryDirectory(prefix="freemcp-unit-") as tmp:
        path=Path(tmp)/"freemcp.service"
        path.write_text(content,encoding="utf-8")
        check([analyzer,"verify","--man=no",str(path)])


def write_managed(path,content,mode=0o600):
    if path.is_symlink():
        raise FileExistsError("Refusing to replace symlink: "+str(path))
    if path.exists() and MARK not in path.read_text(encoding="utf-8").splitlines()[:2]:
        raise FileExistsError("Refusing to overwrite unmanaged file: "+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".freemcp-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(tmp,mode)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def data_root():
    root=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")
    if not root.is_absolute():
        raise ValueError("XDG_DATA_HOME must be absolute")
    return root


def main():
    try:
        if not sys.platform.startswith("linux") or os.geteuid()==0:
            raise RuntimeError("Run ./setup as a regular Linux user, not root.")
        if not sys.stdin.isatty():
            raise RuntimeError("Interactive terminal required.")
        say("FreeMCP  /  Local desktop setup")
        check([str(PYTHON),"-c","import sys; assert sys.version_info >= (3,11)"])
        check(["systemctl","--user","daemon-reload"])
        ensure_gtk()
        ngrok=ensure_ngrok()
        say("ngrok found: "+str(ngrok))
        existing=start.matching_origins(start.read_tunnels())
        config=start.load_config()
        origin=config.get("origin")
        if len(existing)==1:
            origin=next(iter(existing))
            say("Reusing existing ngrok tunnel: "+origin)
        else:
            say("An authenticated ngrok account is required. You can paste the token or the complete setup command.")
            if ask("Configure or replace ngrok authtoken?"):
                open_setup_page(TOKEN_PAGE)
                token=extract_authtoken(getpass.getpass("ngrok authtoken or setup command (hidden): "))
                try:
                    result=subprocess.run([str(ngrok),"config","add-authtoken",token],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
                    if result.returncode:
                        raise RuntimeError("ngrok configuration failed; check locally.")
                finally:
                    del token
            if not origin:
                open_setup_page(DOMAIN_PAGE)
            say("Copy your assigned development domain (hostname or HTTPS URL). Do not start an endpoint manually.")
            origin=input("Assigned HTTPS hostname"+(" ["+origin+"]" if origin else "")+": ").strip() or origin
        origin=start.ngrok_origin(origin)
        minutes=config.get("minutes",60)
        start.duration_arguments(minutes)
        start.save_config(origin,minutes)
        wrapper="#!/bin/sh\n"+MARK+"\nexec "+shlex.quote(str(PYTHON))+" "+shlex.quote(str(ROOT/"freemcp.py"))+' "$@"\n'
        unit=service_text(ROOT,PYTHON,ngrok)
        say("Validating systemd service configuration")
        verify_unit(unit)
        write_managed(BIN,wrapper,0o700)
        write_managed(UNIT,unit)
        install_launcher.install(data_root(),str(BIN))
        check(["systemctl","--user","daemon-reload"])
        say("Setup complete. Open Free Device to MCP from your app menu and click Start.")
        say("Or run freemcp run, then freemcp app. Open Connect and copy the Server URL.")
        say("Search Free Device to MCP in the application menu. No automatic startup enabled.")
        if str(BIN.parent) not in os.environ.get("PATH","").split(os.pathsep):
            say("Add ~/.local/bin to PATH, or use "+str(BIN))
        say("If a previous foreground bridge is running, stop it before freemcp run.")
        return 0
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError,KeyboardInterrupt,EOFError) as exc:
        print("Setup stopped:",exc,file=sys.stderr)
        return 1


def uninstall():
    if not ask("Remove FreeMCP service, command and desktop entry? Saved OAuth/ngrok settings stay."):
        return 0
    for path in (UNIT,BIN):
        if path.is_symlink() or (path.exists() and MARK not in path.read_text(encoding="utf-8").splitlines()[:2]):
            print("Unmanaged path; stopping uninstall:",path,file=sys.stderr)
            return 1
    subprocess.run(["systemctl","--user","disable","--now","freemcp.service"],check=False)
    install_launcher.uninstall(data_root(),str(BIN))
    for path in (UNIT,BIN):
        path.unlink(missing_ok=True)
    check(["systemctl","--user","daemon-reload"])
    return 0
