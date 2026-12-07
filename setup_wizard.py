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
           which=shutil.which, run_probe=probe, ngrok_found=None):
    system = platform.system() if system is None else system
    machine = platform.machine() if machine is None else machine
    version = sys.version_info if version is None else version
    regular = regular_user(system) if is_regular is None else is_regular
    if ngrok_found is None:
        from start import ngrok_binary
        ngrok_found = bool(ngrok_binary())
    checks = [
        Check("Python", "ready" if tuple(version[:2]) >= (3, 11) else "blocked",
              "Python 3.11 or newer is required."),
        Check("Regular user", "ready" if regular is True else "blocked",
              "Setup must run without root or Administrator privileges."),
        Check("ngrok", "ready" if ngrok_found else "attention",
              "Agent detected." if ngrok_found else "Agent not found; follow the platform setup instructions."),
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
        launcher = which("py")
        ready = bool(shell and launcher and run_probe(
            [launcher, "-3", "-c", "import sys; assert sys.version_info >= (3,11)"]))
        checks.append(Check("PowerShell / Python launcher", "ready" if ready else "blocked",
                            "The current Windows prerequisite setup requires PowerShell and py -3."))
        checks.append(Check("Native installer", "attention",
                            "Prerequisite setup only; native installation is not implemented by this wizard yet."))
    elif system == "Darwin":
        checks.append(Check("Native installer", "attention",
                            "macOS is currently portable-only; use the documented regular-user launcher."))
    else:
        checks.append(Check("Operating system", "blocked", "Unsupported setup platform."))
    return Plan(system, machine, tuple(checks), action)


def main(argv=None, *, assess_plan=assess, input_fn=input, execute=subprocess.call):
    parser = argparse.ArgumentParser(description="FreeMCP unified setup entry point")
    parser.add_argument("--check", action="store_true", help="Read-only prerequisite assessment")
    parser.add_argument("--json", action="store_true", help="Print read-only assessment as JSON")
    args = parser.parse_args(argv)
    plan = assess_plan()
    if args.json:
        print(json.dumps({**asdict(plan), "can_continue": plan.can_continue}))
    else:
        print("FreeMCP setup |", plan.platform, plan.architecture)
        for check in plan.checks:
            print(f"  [{check.status.upper()}] {check.name}: {check.detail}")
        print("Guide: docs/installation.md")
    if args.check or args.json:
        return int(any(c.status == "blocked" for c in plan.checks))
    if not plan.can_continue:
        return 1
    if not sys.stdin.isatty():
        print("Interactive terminal required. Use --check for read-only automation.")
        return 1
    try:
        if input_fn("Continue to the existing platform setup? [y/N] ").strip().lower() not in ("y", "yes"):
            print("No changes made.")
            return 0
        if plan.action == "linux":
            command = [sys.executable, str(ROOT / "setup")]
        else:
            command = ["powershell.exe", "-NoProfile", "-File", str(ROOT / "windows/setup.ps1")]
        return execute(command, cwd=ROOT)
    except (KeyboardInterrupt, EOFError, OSError):
        print("Setup stopped.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
