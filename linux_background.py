"""Small local GTK control window for the existing Linux user service.

No new daemon, public endpoint, tray dependency, or permission change.
"""
import os
from pathlib import Path
import subprocess
import sys

from desktop_app import service_state
from installers.linux.install_launcher import ICON_PATH

ROOT = Path(__file__).resolve().parent


def presentation(state):
    value = state.get("state") if state else None
    return {
        "active": ("Bridge process active", False, True),
        "activating": ("Starting…", False, True),
        "deactivating": ("Stopping…", False, False),
        "inactive": ("Bridge stopped", True, False),
        "failed": ("Service failed — open FreeMCP for details", True, False),
    }.get(value, ("Service status unavailable", False, False))


def request_service(action, run=subprocess.run):
    if action not in ("start", "stop"):
        raise ValueError("Unsupported background action")
    try:
        result = run(["systemctl", "--user", "--no-block", action, "freemcp.service"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, timeout=2, check=False)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def open_app():
    try:
        subprocess.Popen([sys.executable, str(ROOT / "desktop_app.py")],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def build_window(Gtk, read_state=service_state, request=request_service, open_main=open_app):
    window = Gtk.Window(title="FreeMCP Background")
    window.set_default_size(380, 210)
    try:
        window.set_icon_from_file(str(ICON_PATH))
    except Exception:
        window.set_icon_name("free-device-to-mcp")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.set_border_width(18)
    window.add(box)
    heading = Gtk.Label(label="Background & startup")
    heading.set_xalign(0)
    box.pack_start(heading, False, False, 0)
    status = Gtk.Label(label="Checking service…")
    status.set_xalign(0)
    status.set_line_wrap(True)
    box.pack_start(status, False, False, 0)
    notice = Gtk.Label(label="Process status is not provider connectivity.")
    notice.set_xalign(0)
    notice.set_line_wrap(True)
    box.pack_start(notice, False, False, 0)
    buttons = Gtk.Box(spacing=8)
    start_button = Gtk.Button(label="Start bridge")
    stop_button = Gtk.Button(label="Stop bridge")
    open_button = Gtk.Button(label="Open FreeMCP")
    for button in (start_button, stop_button, open_button):
        buttons.pack_start(button, True, True, 0)
    box.pack_start(buttons, False, False, 0)
    note = Gtk.Label(label="Closing this window leaves the bridge unchanged. Sign-in settings are in the main app.")
    note.set_xalign(0)
    note.set_line_wrap(True)
    box.pack_start(note, False, False, 0)

    def refresh():
        label, can_start, can_stop = presentation(read_state())
        status.set_text(label)
        start_button.set_sensitive(can_start)
        stop_button.set_sensitive(can_stop)
        return True

    def act(button, action):
        _, can_start, can_stop = presentation(read_state())
        if not (can_start if action == "start" else can_stop):
            refresh()
            return
        ok = request(action)
        notice.set_text("Request accepted — check service status." if ok else
                        "Request failed — open FreeMCP for diagnostics.")
        refresh()

    start_button.connect("clicked", act, "start")
    stop_button.connect("clicked", act, "stop")
    open_button.connect("clicked", lambda *_: notice.set_text(
        "Opening FreeMCP…" if open_main() else "Could not open FreeMCP."))
    refresh()
    return window, refresh


def main():
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        print("Linux regular user required.", file=sys.stderr)
        return 2
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib, Gio
    app = Gtk.Application(application_id="io.github.freemcp.background",
                          flags=Gio.ApplicationFlags.FLAGS_NONE)

    def activate(application):
        existing = application.get_active_window()
        if existing:
            existing.present()
            return
        window, refresh = build_window(Gtk)
        application.add_window(window)
        timer = GLib.timeout_add_seconds(3, refresh)
        window.connect("destroy", lambda *_: GLib.source_remove(timer))
        window.show_all()

    app.connect("activate", activate)
    return app.run([])
