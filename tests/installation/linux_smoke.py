"""Disposable Linux smoke: exercise the real installer, not the user's account.

A synthetic ngrok executable never connects to the network. Ubuntu requires
a real user manager; Arch container mode isolates only the systemctl boundary.
"""
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home()
BIN = HOME / ".local/bin"
SOURCE = HOME / ".local/share/FreeMCP/source"


def interactive(argv, prompts, env=None):
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(ROOT)
        os.execvpe(argv[0], argv, env or os.environ)
    output = bytearray()
    pending = list(prompts)
    deadline = time.monotonic() + 180
    try:
        while time.monotonic() < deadline:
            if not select.select([fd], [], [], 0.25)[0]:
                continue
            try:
                chunk = os.read(fd, 8192)
            except OSError:
                break
            if not chunk:
                break
            output.extend(chunk)
            if pending and pending[0][0].encode() in output:
                _, answer = pending.pop(0)
                os.write(fd, answer.encode() + b"\n")
        else:
            raise AssertionError("Installer timed out")
    except BaseException:
        os.kill(pid, 9)
        raise
    finally:
        os.close(fd)
        _, status = os.waitpid(pid, 0)
        # Fixture token is synthetic but must still never be echoed.
        print(output.decode(errors="replace"))
    assert not pending, pending
    assert os.waitstatus_to_exitcode(status) == 0, status
    assert b"synthetic_fixture_token" not in output


def main():
    os.chdir(ROOT)  # A fresh user cannot traverse the runner owner's working directory.
    assert os.geteuid() != 0 and not SOURCE.exists()
    assert not (BIN / "freemcp").exists()
    assert not (HOME / ".config/systemd/user/freemcp.service").exists()
    BIN.mkdir(parents=True, exist_ok=True)
    ngrok = BIN / "ngrok"
    ngrok.write_text("#!/bin/sh\ncase \"$1\" in version|config) exit 0;; *) exit 99;; esac\n")
    ngrok.chmod(0o700)
    # Clone the actual candidate source through a local Git fixture instead
    # of the public main branch. No production URL or remote is changed.
    fixture = HOME / "candidate-repository"
    subprocess.run(["git", "clone", "--no-hardlinks", str(ROOT), str(fixture)], check=True)
    subprocess.run(["git", "-C", str(fixture), "checkout", "-B", "main", "HEAD"], check=True)
    env = dict(os.environ, GIT_CONFIG_COUNT="2",
               GIT_CONFIG_KEY_0=f"url.{fixture.as_uri()}.insteadOf",
               GIT_CONFIG_VALUE_0="https://github.com/0PeterAdel/free-device-to-mcp.git",
               GIT_CONFIG_KEY_1="protocol.file.allow", GIT_CONFIG_VALUE_1="always")
    interactive(["bash", str(ROOT / "install-linux.sh")], [
        ("Download FreeMCP from its official repository", "yes"),
        ("Continue to Linux setup", "yes"),
        ("Paste Authtoken (hidden)", "synthetic_fixture_token"),
        ("Paste your ngrok domain", "fixture.ngrok-free.dev"),
    ], env)
    unit = HOME / ".config/systemd/user/freemcp.service"
    entry = HOME / ".local/share/applications/free-device-to-mcp.desktop"
    icon = HOME / ".local/share/icons/hicolor/scalable/apps/free-device-to-mcp.svg"
    config = HOME / ".config/free-device-to-mcp/launcher.json"
    assert all(p.is_file() for p in (BIN / "freemcp", unit, entry, icon, config))
    assert "fixture.ngrok-free.dev" in config.read_text()
    assert str(SOURCE / "start.py") in unit.read_text()
    subprocess.run(["desktop-file-validate", str(entry)], check=True)
    assert "[Desktop Action BackgroundControls]" in entry.read_text()
    assert 'Exec="' + str(BIN / "freemcp") + '" background' in entry.read_text()
    subprocess.run(["systemd-analyze", "--user", "verify", "--man=no", str(unit)], check=True)
    subprocess.run(["/usr/bin/python3", str(SOURCE / "setup_wizard.py"), "--check"], check=True)
    if os.environ.get("FREEMCP_CONTAINER_SMOKE") != "1":
        subprocess.run(["systemctl", "--user", "cat", "freemcp.service"], check=True)
        state = subprocess.run(["systemctl", "--user", "is-enabled", "freemcp.service"],
                               text=True, capture_output=True)
        assert state.stdout.strip() == "disabled", state.stdout
        state = subprocess.run(["systemctl", "--user", "is-active", "freemcp.service"],
                               text=True, capture_output=True)
        assert state.stdout.strip() == "inactive", state.stdout
    # Validate the actual installed GTK/WebKit bindings and offline document
    # inside a disposable X server without connecting any provider.
    read_fd, write_fd = os.pipe()
    display = subprocess.Popen(["Xvfb", "-displayfd", str(write_fd), "-screen", "0",
                                "1024x768x24", "-nolisten", "tcp"],
                               pass_fds=(write_fd,))
    os.close(write_fd)
    try:
        assert select.select([read_fd], [], [], 15)[0], "Xvfb not ready"
        number = os.read(read_fd, 32).decode().strip()
        assert number.isdigit(), number
        subprocess.run(["/usr/bin/python3", "-c",
                        "import gi; gi.require_version('Gtk','3.0'); gi.require_version('WebKit2','4.1'); from gi.repository import Gtk,WebKit2; assert Gtk.init_check()[0]; assert WebKit2.WebView() is not None; from desktop_app import offline_html; assert 'Bridge offline' in offline_html(); from linux_background import build_window; window, refresh=build_window(Gtk, lambda: {'state':'inactive'}, lambda action: False, lambda: False); refresh(); assert window.get_title()=='FreeMCP Background'; window.destroy()"],
                       cwd=SOURCE, env=dict(os.environ, DISPLAY=":"+number),
                       timeout=30, check=True)
    finally:
        os.close(read_fd)
        display.terminate()
        display.wait(timeout=10)
    interactive([str(BIN / "freemcp"), "uninstall"], [
        ("Remove FreeMCP service, command and desktop entry", "yes"),
    ])
    assert not any(p.exists() for p in (BIN / "freemcp", unit, entry, icon))
    assert config.is_file() and ngrok.is_file() and SOURCE.is_dir()
    print("PASS: clean setup, app-menu registration, GTK/WebKit, uninstall, retained configuration")
    print("Systemd boundary:", "container fixture only" if os.environ.get("FREEMCP_CONTAINER_SMOKE") == "1" else "actual user systemd")


if __name__ == "__main__":
    main()
