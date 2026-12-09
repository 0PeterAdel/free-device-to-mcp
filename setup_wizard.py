"""Read-only cross-platform setup assessment and consent-gated dispatch.

Native installer availability is deliberately distinct from runtime readiness.
The existing platform installers remain responsible for installation and consent.
"""
import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


@dataclass(frozen=True)
class Plan:
    platform: str
    architecture: str
    checks: tuple
    action: str

    @property
    def can_continue(self):
        return self.action != "instructions" and not any(
            check.status == "blocked" for check in self.checks
        )


def regular_user(system):
    if system == "Windows":
        try:
            import ctypes
            return not bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return None
    if hasattr(os, "geteuid"):
        return os.geteuid() != 0
    return None


def probe(argv):
    """Do not disclose environment values, credentials or command output."""
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=8, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def assess(*, system=None, machine=None, version=None, is_regular=None,
           which=shutil.which, run_probe=probe, ngrok_found=None, ngrok_version=None):
    system = platform.system() if system is None else system
    machine = platform.machine() if machine is None else machine
    version = sys.version_info if version is None else version
    regular = regular_user(system) if is_regular is None else is_regular
    from start import MIN_NGROK_FREE_VERSION, MIN_NGROK_URL_VERSION, ngrok_binary, ngrok_version as detect_ngrok_version
    if ngrok_found is None:
        binary = ngrok_binary()
        ngrok_found = bool(binary)
        if binary and ngrok_version is None:
            ngrok_version = detect_ngrok_version(binary)
    if not ngrok_found:
        ngrok_check = Check("ngrok", "attention",
                            "Agent not found; follow the platform setup instructions.")
    elif ngrok_version is not None and ngrok_version < MIN_NGROK_URL_VERSION:
        ngrok_check = Check("ngrok", "blocked",
                            "Agent " + ".".join(map(str, ngrok_version)) +
                            " is too old; run 'ngrok update' or reinstall from https://ngrok.com/download.")
    elif ngrok_version is not None and ngrok_version < MIN_NGROK_FREE_VERSION:
        ngrok_check = Check("ngrok", "attention",
                            "Agent " + ".".join(map(str, ngrok_version)) +
                            " is outdated for free accounts; run 'ngrok update' or reinstall from https://ngrok.com/download.")
    else:
        ngrok_check = Check("ngrok", "ready", "Agent detected.")
    checks = [
        Check("Python", "ready" if tuple(version[:2]) >= (3, 11) else "blocked",
              "Python 3.11 or newer is required."),
        Check("Regular user", "ready" if regular is True else "blocked",
              "Setup must run without root or Administrator privileges."),
        ngrok_check,
    ]
    action = "instructions"
    if system == "Linux":
        action = "linux"
        manager = which("systemctl")
        manager_ready = bool(manager and run_probe(
            [manager, "--user", "show", "--property=Version"]))
        checks.append(Check("systemd user session", "ready" if manager_ready else "blocked",
                            "An active user systemd manager is required."))
        python = "/usr/bin/python3"
        python_ready = run_probe([python, "-c", "import sys; assert sys.version_info >= (3,11)"])
        checks.append(Check("System Python", "ready" if python_ready else "blocked",
                            "The existing Linux installer uses /usr/bin/python3."))
        gtk = python_ready and run_probe([python, "-c",
            "import gi; gi.require_version('Gtk','3.0'); gi.require_version('WebKit2','4.1'); from gi.repository import Gtk, WebKit2"])
        checks.append(Check("GTK / WebKitGTK", "ready" if gtk else "attention",
                            "Missing desktop dependencies are handled by the existing installer after confirmation."))
        if not ngrok_found and machine not in ("x86_64", "aarch64"):
            checks.append(Check("ngrok architecture", "blocked",
                                "Install a compatible ngrok agent manually before setup."))
    elif system == "Windows":
        action = "windows"
        shell = which("powershell.exe")
        ready = bool(shell and run_probe(
            [sys.executable, "-I", "-c", "import sys; assert sys.version_info >= (3,11)"]))
        checks.append(Check("PowerShell / Python runtime", "ready" if ready else "blocked",
                            "Use the current verified Python interpreter; py is not required."))
        checks.append(Check("Native installer", "attention",
                            "Portable setup; native installer is tracked separately."))
    elif system == "Darwin":
        action = "macos"
        checks.append(Check("Native installer", "attention",
                            "Portable setup; native installer is tracked separately."))
    else:
        checks.append(Check("Operating system", "blocked", "Unsupported setup platform."))
    if action in ("windows", "macos") and not ngrok_found:
        checks.append(Check("Portable prerequisite", "blocked",
                            "Install ngrok from https://ngrok.com/download and rerun setup."))
    return Plan(system, machine, tuple(checks), action)


def portable_configuration(input_fn, load_config, validate_origin, validate_duration):
    """Collect public settings only; leave credentials and existing state alone."""
    config = load_config()
    if config.get("origin"):
        saved = validate_origin(config["origin"])
        print("An existing launcher configuration is available.")
    else:
        saved = None
    while True:
        value = input_fn("Assigned ngrok HTTPS domain" + (" [Enter to keep saved]" if saved else "") + ": ").strip()
        try:
            origin = validate_origin(value or saved)
            break
        except (ValueError, TypeError):
            print("Enter the assigned ngrok HTTPS domain, not a token or /mcp URL.")
    default = config.get("minutes", 60)
    validate_duration(default)
    while True:
        value = input_fn("Session minutes (1–1440), none, or Enter to keep default: ").strip().lower()
        try:
            minutes = default if not value else None if value == "none" else int(value)
            validate_duration(minutes)
            return origin, minutes
        except (ValueError, TypeError):
            print("Choose 1–1440 minutes or none.")


def main(argv=None, *, assess_plan=assess, input_fn=input, execute=subprocess.call,
         config_api=None, run_probe=probe, ngrok_locator=None):
    parser = argparse.ArgumentParser(description="FreeMCP unified setup entry point")
    parser.add_argument("--check", action="store_true", help="Read-only prerequisite assessment")
    parser.add_argument("--json", action="store_true", help="Print read-only assessment as JSON")
    args = parser.parse_args(argv)
    plan = assess_plan()
    if args.json:
        print(json.dumps({**asdict(plan), "can_continue": plan.can_continue}))
    else:
        print("FreeMCP setup |", plan.platform, plan.architecture)
        print("1/3  Check this device")
        for check in plan.checks:
            print(f"  [{check.status.upper()}] {check.name}: {check.detail}")
        print("Guide: docs/installation.md")
    if args.check or args.json:
        return int(any(c.status == "blocked" for c in plan.checks))
    if not plan.can_continue:
        print("Resolve the blocked prerequisites and run setup again.")
        return 1
    if not sys.stdin.isatty():
        print("Interactive terminal required. Use --check for read-only automation.")
        return 1
    try:
        print("2/3  Configure FreeMCP")
        if plan.action == "linux":
            if input_fn("Continue to Linux setup (dependencies, ngrok and app-menu registration)? [y/N] ").strip().lower() not in ("y", "yes"):
                print("No changes made.")
                return 0
            result = execute([sys.executable, str(ROOT / "setup")], cwd=ROOT)
            if result == 0:
                print("3/3  Ready — open Free Device to MCP from your application menu.")
            return result

        if config_api is None:
            import start as config_api
        if ngrok_locator is None:
            ngrok_locator = config_api.ngrok_binary
        binary = ngrok_locator()
        if not binary or not run_probe([binary, "config", "check"]):
            print("ngrok configuration is not ready. Set up your agent locally:")
            print("https://dashboard.ngrok.com/get-started/your-authtoken")
            print("Rerun this wizard afterward. Never paste your token here.")
            return 1
        print("Use your assigned domain from https://dashboard.ngrok.com/domains.")
        print("The wizard does not read credentials or start a tunnel.")
        origin, minutes = portable_configuration(input_fn, config_api.load_config,
                                                config_api.ngrok_origin, config_api.duration_arguments)
        print("Proposed launcher:", origin)
        print("Session:", "No expiration" if minutes is None else str(minutes) + " minutes")
        if input_fn("Apply this configuration" + (" and run Windows prerequisite setup" if plan.action == "windows" else "") + "? [y/N] ").strip().lower() not in ("y", "yes"):
            print("No changes made.")
            return 0
        if plan.action == "windows":
            result = execute(["powershell.exe", "-NoProfile", "-File", str(ROOT / "windows/setup.ps1"),
                              "-PythonExecutable", sys.executable], cwd=ROOT)
            if result != 0:
                return result
        config_api.save_config(origin, minutes)
        print("3/3  Configuration saved. Start FreeMCP when ready:")
        print("  py -3 start.py" if plan.action == "windows" else "  python3 start.py")
        print("No service or tunnel was started. Pairing and access permissions remain separate.")
        return 0
    except (KeyboardInterrupt, EOFError, OSError, ValueError, TypeError):
        print("Setup stopped. Check the local configuration and prerequisites.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
