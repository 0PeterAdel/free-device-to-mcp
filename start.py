#!/usr/bin/env python3
"""One-command foreground launcher for an existing authenticated ngrok account."""
import argparse
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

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


def ngrok_binary(platform=None, environ=None, home=None, which=None):
    """Find ngrok on PATH plus common Windows install locations."""
    platform = os.name if platform is None else platform
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    which = shutil.which if which is None else which
    found = which("ngrok")
    if found:
        return found
    if platform == "nt":
        roots = [home / "ngrok", home / "scoop" / "shims",
                 home / "AppData" / "Local" / "ngrok"]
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
    else:
        candidates = [home / ".local" / "bin" / "ngrok"]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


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


def read_tunnels():
    """Read the local ngrok v3 inspection API; never follow redirects or proxies."""
    conn = http.client.HTTPConnection("127.0.0.1", 4040, timeout=2)
    try:
        conn.request("GET", "/api/tunnels")
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Existing local ngrok API returned an unexpected status.")
        payload = response.read(1048577)
        if len(payload) > 1048576:
            raise RuntimeError("Unexpectedly large ngrok API response.")
        tunnels = json.loads(payload)["tunnels"]
        if not isinstance(tunnels, list):
            raise RuntimeError("Invalid ngrok tunnel list.")
        return tunnels
    except OSError:
        # No local agent is listening. Windows may report a transient timeout
        # instead of ConnectionRefusedError for an unused loopback port.
        return None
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
    parser.add_argument("--screen-helper", action="store_true", help="Start the optional local display helper with this launcher; does not authorize screenshots")
    args = parser.parse_args()
    tunnel = bridge = screen = None
    try:
        cfg = load_config()
        minutes = None if args.no_expiration else args.minutes if args.minutes is not None else cfg.get("minutes", 60)
        duration_args = duration_arguments(minutes)
        existing = read_tunnels()
        found = matching_origins(existing)
        origin = args.url or cfg.get("origin")
        if not origin and len(found) == 1:
            origin = next(iter(found))
        if not origin:
            if not sys.stdin.isatty():
                raise ValueError("Specify --url on first launch.")
            origin = input("Your assigned ngrok HTTPS URL: ").strip()
        origin = ngrok_origin(origin)
        if existing is not None:
            if origin not in found:
                raise RuntimeError("Existing ngrok agent does not forward that hostname to 127.0.0.1:8769. Check your existing tunnel; it will not be stopped or changed.")
            print("Reusing existing ngrok tunnel:", origin, flush=True)
        else:
            binary = ngrok_binary()
            if not binary:
                raise RuntimeError("Install and authenticate ngrok first using its official setup instructions.")
            tunnel = subprocess.Popen([binary, "http", "http://127.0.0.1:8769", "--url="+origin, "--inspect=false", "--log=stdout"], stdin=subprocess.DEVNULL)
            deadline = time.monotonic()+30
            while time.monotonic()<deadline:
                if tunnel.poll() is not None:
                    raise RuntimeError("ngrok exited; check its local authentication and hostname.")
                if origin in matching_origins(read_tunnels()):
                    break
                time.sleep(.5)
            else:
                raise RuntimeError("Could not verify ngrok forwarding on local port 4040.")
        save_config(origin, minutes)
        argv = [sys.executable, str(ROOT/"prototype/free_device_to_mcp.py"), "--tunnel-mode", "stable", "--public-url", origin, "--port", str(PORT), "--dashboard-port", str(DASHBOARD)] + duration_args
        if not args.no_app:
            argv.append("--app")
        print("Launching bridge:", origin+"/mcp", flush=True)
        bridge = subprocess.Popen(argv, cwd=ROOT)
        helper_argv=screen_helper_arguments(args.screen_helper)
        if helper_argv:
            # Same terminal; no new application window. Do not restart a failed
            # helper or infer a screenshot grant from starting the process.
            try:screen=subprocess.Popen(helper_argv,cwd=ROOT,stdin=subprocess.DEVNULL)
            except OSError:print('Optional screen helper unavailable; bridge remains running.',file=sys.stderr)
        while bridge.poll() is None:
            if screen is not None and screen.poll() is not None:
                print('Optional screen helper stopped; screen grants expire. Bridge remains running.',flush=True)
                screen=None
            if tunnel is not None and tunnel.poll() is not None:
                raise RuntimeError("Owned tunnel stopped; shutting down bridge.")
            time.sleep(.5)
        return bridge.returncode
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print("Launch failed:", exc, file=sys.stderr)
        return 1
    finally:
        stop_owned(screen)
        stop_owned(bridge)
        stop_owned(tunnel)


if __name__ == "__main__":
    raise SystemExit(main())
