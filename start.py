#!/usr/bin/env python3
"""One-command foreground launcher for an existing authenticated ngrok account."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import threading

from prototype.free_device_to_mcp import public_origin

ROOT = Path(__file__).resolve().parent


def config_path(platform=None, environ=None, home=None):
    """Keep Linux/macOS state under ~/.config and use %APPDATA% on Windows.

    A previous Windows preview stored launcher.json under ~/.config. Keep using
    that legacy file when it is the only one present; otherwise use the native
    per-user application data directory.
    """
    platform = os.name if platform is None else platform
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    legacy = home / ".config" / "free-device-to-mcp" / "launcher.json"
    if platform != "nt":
        return legacy
    appdata = environ.get("APPDATA")
    if not appdata:
        return legacy
    native = Path(appdata) / "free-device-to-mcp" / "launcher.json"
    return legacy if legacy.exists() and not native.exists() else native


MIN_NGROK_URL_VERSION = (3, 16, 0)
MIN_NGROK_FREE_VERSION = (3, 30, 0)


def parse_ngrok_version(text):
    """Parse an ngrok agent version tuple from `ngrok version` output."""
    if not isinstance(text, str):
        return None
    match = re.search(r"\bngrok\s+version\s+(\d+)\.(\d+)(?:\.(\d+))?\b", text)
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())


def ngrok_version(binary, *, run=subprocess.run):
    """Return the parsed ngrok agent version tuple, or None when unavailable."""
    if not binary:
        return None
    kwargs = {"stdin": subprocess.DEVNULL, "capture_output": True, "text": True,
              "timeout": 8, "check": False}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        result = run([str(binary), "version"], **kwargs)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return parse_ngrok_version((result.stdout or "") + "\n" + (result.stderr or ""))


def ngrok_binary(platform=None, environ=None, home=None, which=None, probe=None):
    """Find ngrok; native Windows calls reject broken aliases before returning.

    Explicit platform overrides support offline location fixtures; tests may
    inject a probe to exercise broken-executable recovery without executing it.
    """
    native_windows = platform is None and os.name == "nt"
    platform = os.name if platform is None else platform
    versions = {}
    if probe is None and native_windows:
        def probe(path):
            try:
                result = subprocess.run([str(path), "version"], stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, timeout=8, check=False,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
            except (OSError, subprocess.SubprocessError):
                return False
            if result.returncode != 0:
                return False
            versions[str(path)] = parse_ngrok_version((result.stdout or "") + "\n" + (result.stderr or ""))
            return True
    def usable(path):
        return bool(path) and (probe is None or probe(path))
    def supported(path):
        version = versions.get(str(path))
        return version is None or version >= MIN_NGROK_FREE_VERSION
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    which = shutil.which if which is None else which
    fallback = None
    found = which("ngrok")
    if usable(found):
        if supported(found):
            return found
        fallback = found
    if platform == "nt":
        roots = [home / "ngrok", home / "scoop" / "shims",
                 home / "AppData" / "Local" / "ngrok",
                 home / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links",
                 home / "AppData" / "Local" / "Microsoft" / "WindowsApps"]
        packages = [home / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"]
        if environ.get("LOCALAPPDATA"):
            local = Path(environ["LOCALAPPDATA"]) / "Microsoft"
            roots.extend([local / "WinGet" / "Links", local / "WindowsApps"])
            packages.append(local / "WinGet" / "Packages")
        for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "ProgramW6432"):
            if environ.get(key):
                pf = Path(environ[key])
                roots.extend([pf / "WinGet" / "Links", pf / "ngrok"])
                packages.append(pf / "WinGet" / "Packages")
        for key in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"):
            value = environ.get(key)
            if value:
                roots.append(Path(value) / "ngrok")
        chocolatey = environ.get("ChocolateyInstall")
        if chocolatey:
            roots.append(Path(chocolatey) / "bin")
        system_drive = environ.get("SystemDrive")
        if system_drive:
            roots.append(Path(system_drive + "\\") / "ngrok")
        candidates = [root / "ngrok.exe" for root in roots]
        for folder in dict.fromkeys(packages):
            try:
                candidates.extend(p / "ngrok.exe" for p in sorted(folder.glob("Ngrok.Ngrok_*")))
            except OSError:
                continue
    else:
        candidates = [home / ".local" / "bin" / "ngrok"]
    for candidate in candidates:
        if candidate.is_file() and usable(str(candidate)):
            if supported(candidate):
                return str(candidate)
            if fallback is None:
                fallback = str(candidate)
    return fallback


CONFIG = config_path()
PORT = 8769
DASHBOARD = 8770


def ngrok_origin(value):
    if isinstance(value, str):
        value = value.strip()
        if value and '://' not in value:
            value = 'https://' + value
    origin = public_origin(value, "stable")
    if not origin.endswith((".ngrok-free.dev", ".ngrok-free.app", ".ngrok.app", ".ngrok.dev")):
        raise ValueError("Enter your assigned ngrok HTTPS origin.")
    return origin


NGROK_API_HOST = "127.0.0.1"
NGROK_API_PORT = 4040
NGROK_API_TIMEOUT = 2
NGROK_CONNECT_ATTEMPTS = 2


def windows_initial_connect_timeout(exc):
    """True for the Windows initial connect failure seen on an unused port."""
    return isinstance(exc, TimeoutError) or getattr(exc, "winerror", None) in (10060, 10061)


def connect_tunnels_api(platform=None, connection_factory=None):
    """Connect to an existing ngrok agent, or return None when none is listening.

    Only a refused connection (or a persistent Windows initial-connect timeout,
    where no TCP handshake completes) proves that no local agent accepted the
    connection. Once connected, an inspection failure belongs to that agent and
    must never make the launcher start a second tunnel.
    """
    platform = os.name if platform is None else platform
    factory = http.client.HTTPConnection if connection_factory is None else connection_factory
    for attempt in range(NGROK_CONNECT_ATTEMPTS):
        conn = factory(NGROK_API_HOST, NGROK_API_PORT, timeout=NGROK_API_TIMEOUT)
        try:
            conn.connect()
            return conn
        except ConnectionRefusedError:
            conn.close()
            return None
        except OSError as exc:
            conn.close()
            # Windows can report an initial connect timeout instead of a refusal
            # for an unused loopback port. Retry once; a running agent completes
            # the TCP handshake, so a persistent connect timeout means no agent.
            if platform == "nt" and windows_initial_connect_timeout(exc):
                if attempt + 1 < NGROK_CONNECT_ATTEMPTS:
                    continue
                return None
            raise RuntimeError(
                "The local ngrok inspection API is unreachable. Stop or check the "
                "existing agent, then retry; it was not started or changed by this launcher."
            ) from exc
        except http.client.HTTPException as exc:
            conn.close()
            raise RuntimeError(
                "The local ngrok inspection API is unreachable. Stop or check the "
                "existing agent, then retry; it was not started or changed by this launcher."
            ) from exc
    return None


def read_tunnels(platform=None, connection_factory=None):
    """Read the local ngrok v3 inspection API; never follow redirects or proxies."""
    conn = connect_tunnels_api(platform, connection_factory)
    if conn is None:
        return None
    try:
        conn.request("GET", "/api/tunnels")
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Existing local ngrok API returned an unexpected status.")
        payload = response.read(1048577)
        if len(payload) > 1048576:
            raise RuntimeError("Unexpectedly large ngrok API response.")
        try:
            tunnels = json.loads(payload)["tunnels"]
        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeError("Existing local ngrok API returned invalid tunnel data.") from exc
        if not isinstance(tunnels, list):
            raise RuntimeError("Invalid ngrok tunnel list.")
        return tunnels
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError(
            "The local ngrok inspection API accepted a connection but did not return "
            "tunnel data. Stop or restart the existing agent, then retry; this launcher "
            "will not start a second tunnel."
        ) from exc
    finally:
        conn.close()


def matching_origins(tunnels):
    valid = set()
    for tunnel in tunnels or []:
        if not isinstance(tunnel, dict):
            continue
        config = tunnel.get("config")
        if not isinstance(config, dict):
            continue
        if config.get("addr") not in ("http://127.0.0.1:8769", "127.0.0.1:8769"):
            continue
        try:
            valid.add(ngrok_origin(tunnel.get("public_url")))
        except (ValueError, TypeError):
            continue
    return valid


def load_config():
    if not CONFIG.exists():
        return {}
    obj = json.loads(CONFIG.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("Invalid launcher configuration.")
    return obj


def save_config(origin, minutes):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    # Configuration contains only a public hostname and duration, no credentials.
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps({"origin": origin, "minutes": minutes}) + "\n", encoding="utf-8")
    tmp.replace(CONFIG)


def stop_owned(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def duration_arguments(minutes):
    if minutes is None:
        return ["--no-expiration"]
    if type(minutes) is not int or not 1 <= minutes <= 1440:
        raise ValueError("Choose 1–1440 minutes or --no-expiration.")
    return ["--minutes", str(minutes)]


def screen_helper_arguments(enabled):
    """Explicit owner opt-in; fixed helper, never a remote command."""
    return [sys.executable,str(ROOT/'portable_screen.py')] if enabled else None


def default_windows_screen_helper(platform, no_app, desktop_child):
    # An owner-started interactive Windows app may make the helper available.
    # The bridge still requires an explicit, volatile screen grant.
    return platform=='nt' and not no_app and not desktop_child


def desktop_stop_event(stream):
    """An explicitly started native parent owns the pipe. EOF stops its child.

    This is not an HTTP/MCP endpoint; no remote message is accepted.
    """
    event=threading.Event()
    def watch():
        try:
            for line in stream:
                if line.strip()=='stop':break
        finally:event.set()
    threading.Thread(target=watch,daemon=True).start()
    return event


class LoginAgentStop:
    """Signal handler only sets a flag; never lock inside a Python signal handler.

    Only the launcher main thread uses this object. The normal launcher wait
    intervals are bounded to 0.5 seconds, so cleanup remains prompt.
    """
    def __init__(self):
        self.requested=False

    def set(self):
        self.requested=True

    def is_set(self):
        return self.requested

    def wait(self,seconds):
        if not self.requested:
            time.sleep(seconds)
        return self.requested


def main():
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise SystemExit("Run as a regular user, not root.")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.shell32.IsUserAnAdmin():
            raise SystemExit("Run as a regular user, not administrator.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Assigned ngrok HTTPS origin (saved locally)")
    duration = parser.add_mutually_exclusive_group()
    duration.add_argument("--minutes", type=int, help="Initial session duration, 1–1440 minutes")
    duration.add_argument("--no-expiration", action="store_true", help="Keep bridge running until stopped; save preference")
    parser.add_argument("--no-app", action="store_true", help="Do not open dashboard window")
    parser.add_argument("--browser", action="store_true", help="Use the existing browser dashboard instead of the optional native Windows shell")
    parser.add_argument("--screen-helper", action="store_true", help="Start the optional local display helper with this launcher; does not authorize screenshots")
    parser.add_argument('--desktop-child',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--login-agent',action='store_true',help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.desktop_child and not args.no_app:parser.error('--desktop-child requires --no-app')
    if args.login_agent and (sys.platform!='darwin' or not args.no_app or args.desktop_child
            or args.screen_helper or args.browser or args.url is not None
            or args.minutes is not None or args.no_expiration):
        parser.error('The macOS login agent requires saved configuration and --no-app.')
    stop=LoginAgentStop() if args.login_agent else desktop_stop_event(sys.stdin) if args.desktop_child else threading.Event()
    previous_term=None
    if args.login_agent:
        # launchd uses SIGTERM to stop a user agent. Use the same owned
        # child cleanup as explicit foreground stop, without starting a UI.
        previous_term=signal.signal(signal.SIGTERM,lambda *_:stop.set())
    tunnel = bridge = screen = None
    phase = "configuration"
    def stage(value):
        nonlocal phase
        phase = value
        if args.desktop_child: print("FREEMCP_STARTUP:" + value, file=sys.stderr, flush=True)
    try:
        stage("configuration")
        cfg = load_config()
        if args.login_agent and not cfg.get("origin"):
            raise ValueError("Configure FreeMCP interactively before starting the login agent.")
        minutes = None if args.no_expiration else args.minutes if args.minutes is not None else cfg.get("minutes", 60)
        duration_args = duration_arguments(minutes)
        if os.name=='nt' and not (args.no_app or args.browser or args.desktop_child or args.screen_helper):
            from prototype.windows_desktop import launch_native
            native_origin=args.url or cfg.get('origin')
            if native_origin:native_origin=ngrok_origin(native_origin)
            result=launch_native(ROOT,sys.executable,native_origin,minutes)
            if result is not None:return result
        if stop.is_set():return 0
        stage("existing-agent")
        existing = read_tunnels()
        found = matching_origins(existing)
        origin = args.url or cfg.get("origin")
        if not origin and len(found) == 1:
            origin = next(iter(found))
        if not origin:
            if not sys.stdin.isatty():
                raise ValueError("Specify --url on first launch.")
            origin = input("Your assigned ngrok HTTPS URL: ").strip()
        stage("configuration")
        origin = ngrok_origin(origin)
        if stop.is_set():return 0
        stage("existing-agent")
        if existing is not None:
            if origin not in found:
                raise RuntimeError("Existing ngrok agent does not forward that hostname to 127.0.0.1:8769. Check your existing tunnel; it will not be stopped or changed.")
            print("Reusing existing ngrok tunnel:", origin, flush=True)
        else:
            stage("ngrok-executable")
            binary = ngrok_binary()
            if not binary:
                raise RuntimeError("Install and authenticate ngrok first using its official setup instructions.")
            version = ngrok_version(binary)
            if version is not None and version < MIN_NGROK_URL_VERSION:
                stage("ngrok-outdated")
                raise RuntimeError(
                    "Installed ngrok agent (" + ".".join(map(str, version)) +
                    ") is too old and does not support --url. Run 'ngrok update' or rerun FreeMCP Setup, then retry."
                )
            stage("ngrok-start")
            tunnel = subprocess.Popen([binary, "http", "http://127.0.0.1:8769", "--url="+origin, "--inspect=false", "--log=stdout"], stdin=subprocess.DEVNULL)
            deadline = time.monotonic()+30
            while time.monotonic()<deadline:
                if stop.is_set():return 0
                if tunnel.poll() is not None:
                    if version is not None and version < MIN_NGROK_FREE_VERSION:
                        stage("ngrok-outdated")
                        raise RuntimeError(
                            "ngrok " + ".".join(map(str, version)) +
                            " exited; free accounts require a newer ngrok agent. Run 'ngrok update' or rerun FreeMCP Setup, then retry."
                        )
                    stage("ngrok-start")
                    raise RuntimeError("ngrok exited; check its local authentication and hostname.")
                stage("ngrok-forwarding")
                if origin in matching_origins(read_tunnels()):
                    break
                if stop.wait(.5):return 0
            else:
                raise RuntimeError("Could not verify ngrok forwarding on local port 4040.")
        if stop.is_set():return 0
        save_config(origin, minutes)
        argv = [sys.executable, str(ROOT/"prototype/free_device_to_mcp.py"), "--tunnel-mode", "stable", "--public-url", origin, "--port", str(PORT), "--dashboard-port", str(DASHBOARD)] + duration_args
        if not args.no_app:
            argv.append("--app")
        print("Launching bridge:", origin+"/mcp", flush=True)
        stage("bridge-start")
        bridge = subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.DEVNULL)
        helper_argv=screen_helper_arguments(args.screen_helper or default_windows_screen_helper(os.name,args.no_app,args.desktop_child))
        if helper_argv:
            # Same terminal; no new application window. Do not restart a failed
            # helper or infer a screenshot grant from starting the process.
            try:screen=subprocess.Popen(helper_argv,cwd=ROOT,stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0)
            except OSError:print('Optional screen helper unavailable; bridge remains running.',file=sys.stderr)
        while bridge.poll() is None and not stop.is_set():
            if screen is not None and screen.poll() is not None:
                print('Optional screen helper stopped; screen grants expire. Bridge remains running.',flush=True)
                screen=None
            if tunnel is not None and tunnel.poll() is not None:
                stage("tunnel-exited")
                raise RuntimeError("Owned tunnel stopped; shutting down bridge.")
            stop.wait(.5)
        if not stop.is_set(): stage("bridge-exited")
        return 0 if stop.is_set() else bridge.returncode
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print("Launch failed:", exc, file=sys.stderr)
        return 1
    finally:
        stop_owned(screen)
        stop_owned(bridge)
        stop_owned(tunnel)
        if previous_term is not None:
            signal.signal(signal.SIGTERM,previous_term)


if __name__ == "__main__":
    raise SystemExit(main())
