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
import threading

from prototype.free_device_to_mcp import public_origin

ROOT = Path(__file__).resolve().parent
CONFIG = Path.home() / ".config" / "free-device-to-mcp" / "launcher.json"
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
    except ConnectionRefusedError:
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
    args = parser.parse_args()
    if args.desktop_child and not args.no_app:parser.error('--desktop-child requires --no-app')
    stop=desktop_stop_event(sys.stdin) if args.desktop_child else threading.Event()
    tunnel = bridge = screen = None
    try:
        cfg = load_config()
        minutes = None if args.no_expiration else args.minutes if args.minutes is not None else cfg.get("minutes", 60)
        duration_args = duration_arguments(minutes)
        if os.name=='nt' and not (args.no_app or args.browser or args.desktop_child or args.screen_helper):
            from prototype.windows_desktop import launch_native
            native_origin=args.url or cfg.get('origin')
            if native_origin:native_origin=ngrok_origin(native_origin)
            result=launch_native(ROOT,sys.executable,native_origin,minutes)
            if result is not None:return result
        if stop.is_set():return 0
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
        if stop.is_set():return 0
        if existing is not None:
            if origin not in found:
                raise RuntimeError("Existing ngrok agent does not forward that hostname to 127.0.0.1:8769. Check your existing tunnel; it will not be stopped or changed.")
            print("Reusing existing ngrok tunnel:", origin, flush=True)
        else:
            binary = shutil.which("ngrok") or (str(Path.home()/".local/bin/ngrok") if (Path.home()/".local/bin/ngrok").is_file() else None)
            if not binary:
                raise RuntimeError("Install and authenticate ngrok first using its official setup instructions.")
            tunnel = subprocess.Popen([binary, "http", "http://127.0.0.1:8769", "--url="+origin, "--inspect=false", "--log=stdout"], stdin=subprocess.DEVNULL)
            deadline = time.monotonic()+30
            while time.monotonic()<deadline:
                if stop.is_set():return 0
                if tunnel.poll() is not None:
                    raise RuntimeError("ngrok exited; check its local authentication and hostname.")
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
        bridge = subprocess.Popen(argv, cwd=ROOT)
        helper_argv=screen_helper_arguments(args.screen_helper)
        if helper_argv:
            # Same terminal; no new application window. Do not restart a failed
            # helper or infer a screenshot grant from starting the process.
            try:screen=subprocess.Popen(helper_argv,cwd=ROOT,stdin=subprocess.DEVNULL)
            except OSError:print('Optional screen helper unavailable; bridge remains running.',file=sys.stderr)
        while bridge.poll() is None and not stop.is_set():
            if screen is not None and screen.poll() is not None:
                print('Optional screen helper stopped; screen grants expire. Bridge remains running.',flush=True)
                screen=None
            if tunnel is not None and tunnel.poll() is not None:
                raise RuntimeError("Owned tunnel stopped; shutting down bridge.")
            stop.wait(.5)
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


if __name__ == "__main__":
    raise SystemExit(main())
