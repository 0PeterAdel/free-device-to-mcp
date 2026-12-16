"""Interactive, user-local Linux installation. No unattended sudo."""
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


def visual_terminal():
    return (sys.stdout.isatty() and
            os.environ.get("TERM", "dumb") not in ("", "dumb"))


def say(message, kind="info"):
    symbols = {"info": "▸", "success": "✅", "warning": "⚠️", "error": "❌"}
    plain = {"info": ">", "success": "[OK]", "warning": "[!]", "error": "[ERROR]"}
    colors = {"info": "96", "success": "92", "warning": "93", "error": "91"}
    prefix = plain[kind]
    if visual_terminal():
        symbol = symbols[kind]
        try:
            symbol.encode(sys.stdout.encoding or "ascii")
            prefix = symbol
        except (UnicodeError, LookupError):
            pass
        if "NO_COLOR" not in os.environ:
            prefix = "\033[" + colors[kind] + "m" + prefix + "\033[0m"
    print(prefix, message, flush=True)


def configuration_screen():
    # Clear the visible screen, not the terminal scrollback or stored logs.
    if visual_terminal() and sys.stdin.isatty():
        print("\033[2J\033[H", end="", flush=True)
    print("\n" + "=" * 48, flush=True)
    print("FreeMCP  |  ngrok configuration", flush=True)
    print("=" * 48 + "\n", flush=True)
    say("Your computer is ready.", "success")
    say("Connect your free ngrok account below.")
    print(flush=True)


def ask(question):
    return input(question+" [y/N] ").strip().lower() in ("y","yes")


TOKEN_PAGE = "https://dashboard.ngrok.com/get-started/your-authtoken"
DOMAIN_PAGE = "https://dashboard.ngrok.com/get-started/share-localhost"
DOMAINS_FALLBACK = "https://dashboard.ngrok.com/domains"
HELP_DELAY = 5.0


def open_setup_page(url):
    # Fixed official URLs only. Headless sessions can use the printed link.
    say("Open: " + url)
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    try:
        # A desktop opener must not hold the installer's terminal hostage.
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, url], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        else:
            webbrowser.open(url, new=2)
    except (OSError, webbrowser.Error):
        say("If the browser did not open, use the link above.")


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


def guided_input(label, url, *, hidden=False, default=None, delay=HELP_DELAY):
    """Open official help once if no key is pressed; O + Enter reopens it.

    Linux terminal input is read without echo so tokens are never displayed.
    Stop the timer at the first key, including a pasted character. Restore
    terminal settings even on Ctrl+C, EOF or an exception.
    """
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    settings = termios.tcgetattr(fd)
    opened = False
    say("Help: " + url)
    say("Paste your value and press Enter, or type O and press Enter to open the browser.")
    if default is None:
        say("The page opens automatically after 5 seconds if you have not started typing.")
    prompt = label + (" [" + default + "]" if default else "") + ": "
    try:
        tty.setcbreak(fd)
        while True:
            sys.stdout.write(prompt)
            sys.stdout.flush()
            chars = bytearray()
            escape = 0
            if default is None and not opened:
                if not select.select([fd], [], [], delay)[0]:
                    sys.stdout.write("\n")
                    open_setup_page(url)
                    opened = True
                    sys.stdout.write(prompt)
                    sys.stdout.flush()
            while True:
                key = os.read(fd, 1)
                if not key:
                    raise EOFError("Input closed.")
                value = key[0]
                # Ignore terminal escape sequences (arrows, bracketed paste markers).
                if escape == 1:
                    escape = 2 if value in (ord("["), ord("O")) else 0
                    continue
                if escape == 2:
                    if 0x40 <= value <= 0x7e:
                        escape = 0
                    continue
                if value == 27:
                    escape = 1
                    continue
                if value in (10, 13) or (value == 4 and chars):
                    break
                if value == 4:
                    raise EOFError("Input closed.")
                if value == 3:
                    raise KeyboardInterrupt
                if value in (8, 127, 21):
                    count = len(chars) if value == 21 else min(1, len(chars))
                    if count:
                        del chars[-count:]
                        if not hidden:
                            sys.stdout.write("\b \b" * count)
                            sys.stdout.flush()
                    continue
                if 32 <= value <= 126 and len(chars) < 2048:
                    chars.append(value)
                    if not hidden:
                        sys.stdout.write(chr(value))
                        sys.stdout.flush()
            sys.stdout.write("\n")
            sys.stdout.flush()
            answer = chars.decode("ascii").strip()
            if answer.lower() == "o" or (not answer and default is None):
                open_setup_page(url)
                opened = True
                continue
            return answer or default
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, settings)


def extract_domain(value):
    """Accept an origin or a simple ngrok http example, never execute it."""
    try:
        parts = shlex.split(value.strip())
    except ValueError:
        raise ValueError("Copy your assigned HTTPS URL from ngrok.") from None
    if len(parts) == 1:
        return start.ngrok_origin(parts[0])
    if parts[:2] == ["ngrok", "http"]:
        args = parts[2:]
        origin = None
        port = None
        while args:
            item = args.pop(0)
            if item.startswith("--url=") and origin is None:
                origin = item[len("--url="):]
            elif item == "--url" and origin is None and args:
                origin = args.pop(0)
            elif re.fullmatch(r"[0-9]{1,5}", item) and port is None:
                port = int(item)
            else:
                break
        else:
            if origin and port is not None and 1 <= port <= 65535:
                return start.ngrok_origin(origin)
    raise ValueError("Paste the assigned HTTPS URL or the ngrok http command containing --url.")


def configure_ngrok(ngrok, *, fresh):
    print("\n[1/2]  Authtoken\n", flush=True)
    say("Connect your free ngrok account.")
    say("Sign in or create an account, copy the Authtoken or its full setup command, then return here.")
    if fresh:
        say("Already configured ngrok? Type SKIP and press Enter to keep your existing credentials.")
    while True:
        raw = guided_input("Paste Authtoken (hidden)", TOKEN_PAGE, hidden=True)
        if fresh and raw.lower() == "skip":
            say("Keeping existing ngrok credentials.")
            return
        try:
            token = extract_authtoken(raw)
        except ValueError:
            say("That does not look like an Authtoken. Copy it again from the official page.")
            continue
        finally:
            del raw
        try:
            result = subprocess.run([str(ngrok), "config", "add-authtoken", token],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    check=False)
        finally:
            del token
        if result.returncode == 0:
            say("Authtoken saved locally.", "success")
            return
        say("ngrok could not save the token. Check your token and try again (Ctrl+C cancels setup).")


def choose_domain(origin):
    print("\n[2/2]  Assigned domain\n", flush=True)
    say("Copy your free, assigned ngrok domain.")
    say("On Share Localhost, copy the HTTPS URL shown in the ngrok command.")
    say("You can also paste the entire ngrok http command if it includes --url.")
    say("Cannot find it? Open " + DOMAINS_FALLBACK)
    say("Do not run the ngrok command or click Start an endpoint. FreeMCP handles that.")
    while True:
        value = guided_input("Paste your ngrok domain", DOMAIN_PAGE, default=origin)
        try:
            return extract_domain(value)
        except ValueError:
            say("That is not an assigned ngrok HTTPS domain. Please copy it again.")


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
    say("FreeMCP needs a few system packages to display its desktop window.")
    say("Your system may ask for your password. This is normal for package installation.")
    say("Missing native desktop dependencies: "+shlex.join(command))
    if not ask("Install these OS packages now?"):
        raise RuntimeError("Native desktop prerequisites not installed.")
    if command[1]=="apt-get":
        check(["sudo","apt-get","update"])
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

    The offline user-scope parser does not require an active user bus or start any service.
    ExecStart uses an absolute script path; the launcher sets its child's cwd.
    """
    analyzer=shutil.which("systemd-analyze")
    if not analyzer:
        raise RuntimeError("systemd-analyze is required to validate the service.")
    with tempfile.TemporaryDirectory(prefix="freemcp-unit-") as tmp:
        path=Path(tmp)/"freemcp.service"
        path.write_text(content,encoding="utf-8")
        check([analyzer,"--user","verify","--man=no",str(path)])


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
        say("FreeMCP / Local desktop setup")
        say("Step 1 of 3: Prepare your computer.")
        check([str(PYTHON),"-c","import sys; assert sys.version_info >= (3,11)"])
        check(["systemctl","--user","daemon-reload"])
        ensure_gtk()
        ngrok=ensure_ngrok()
        say("ngrok found: "+str(ngrok))
        configuration_screen()
        existing=start.matching_origins(start.read_tunnels())
        config=start.load_config()
        origin=config.get("origin")
        if len(existing)==1:
            origin=next(iter(existing))
            say("Reusing existing ngrok tunnel: "+origin)
        else:
            if not origin:
                configure_ngrok(ngrok, fresh=True)
            elif ask("Replace your saved ngrok Authtoken?"):
                configure_ngrok(ngrok, fresh=False)
            origin=choose_domain(origin)
        origin=start.ngrok_origin(origin)
        minutes=config.get("minutes",60)
        start.duration_arguments(minutes)
        start.save_config(origin,minutes)
        wrapper="#!/bin/sh\n"+MARK+"\nexec "+shlex.quote(str(PYTHON))+" "+shlex.quote(str(ROOT/"freemcp.py"))+' "$@"\n'
        unit=service_text(ROOT,PYTHON,ngrok)
        print("\n" + "=" * 48 + "\nFinalizing installation\n" + "=" * 48, flush=True)
        say("Register FreeMCP in your application menu.")
        say("Validating systemd service configuration")
        verify_unit(unit)
        write_managed(BIN,wrapper,0o700)
        write_managed(UNIT,unit)
        icon_warning = install_launcher.install(data_root(),str(BIN),optional_icon=True)
        check(["systemctl","--user","daemon-reload"])
        if icon_warning:
            say("Warning: " + icon_warning, "warning")
            say("FreeMCP is installed; its application icon may be missing.")
            say("After resolving the icon-folder permissions, rerun setup as your regular user (not sudo).")
            say("Setup complete with a warning.", "warning")
        else:
            say("Setup complete! Search for Free Device to MCP in your app menu and click Start.", "success")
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
