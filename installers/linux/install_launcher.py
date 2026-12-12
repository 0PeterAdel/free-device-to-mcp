#!/usr/bin/env python3
"""Register a user-local shortcut to the already-running dashboard."""
import argparse
import os
from pathlib import Path
import sys

APP_ID = "free-device-to-mcp"
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
<rect x="3" y="3" width="122" height="122" rx="28" fill="#4169da"/>
<rect x="23" y="31" width="82" height="57" rx="12" fill="none" stroke="white" stroke-width="5"/>
<path d="M37 48L48 59L37 70M58 70H75M46 99H82" fill="none" stroke="white" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="101" cy="29" r="12" fill="#a8e6cb" stroke="#4169da" stroke-width="4"/>
</svg>"""
ENTRY = """[Desktop Entry]
Version=1.0
Type=Application
Name=Free Device to MCP
Comment=Open the running local MCP dashboard
Exec=xdg-open http://127.0.0.1:8770/
Icon=free-device-to-mcp
Terminal=false
Categories=Development;Utility;
Keywords=MCP;AI;Device;Terminal;
"""

def paths(root):
    return (
        root / "applications" / (APP_ID + ".desktop"),
        root / "icons" / "hicolor" / "scalable" / "apps" / (APP_ID + ".svg"),
    )

def native_entry(command):
    if any(ord(c)<32 or ord(c)==127 for c in command):
        raise ValueError("Invalid desktop executable path")
    quoted = command.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`").replace("%", "%%")
    return ENTRY.replace("Exec=xdg-open http://127.0.0.1:8770/", 'Exec="' + quoted + '" app').replace("Open the running local MCP dashboard","Manage your local MCP bridge")


def write_asset(path, content, accepted):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or (path.exists() and path.read_text(encoding="utf-8") not in accepted):
        raise FileExistsError(f"Refusing to overwrite existing custom file: {path}")
    path.write_text(content, encoding="utf-8")


def install(root, command=None, *, optional_icon=False):
    """Register the launcher; return an icon warning only when explicitly allowed.

    Desktop entry failures remain fatal. Never change ownership or permissions
    of a user's existing icon directories to make installation succeed.
    """
    entry, icon = paths(root)
    content = native_entry(command) if command else ENTRY
    write_asset(entry, content, (content, ENTRY) if command else (content,))
    try:
        write_asset(icon, SVG, (SVG,))
    except OSError as exc:
        if not optional_icon:
            raise
        return f"Application icon was not installed: {exc}"
    return None

def uninstall(root, command=None):
    for path, content in zip(paths(root), (native_entry(command) if command else ENTRY, SVG)):
        if not path.is_symlink() and path.is_file() and path.read_text(encoding="utf-8") == content:
            path.unlink()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        parser.error("Run on Linux as a regular user, without sudo.")
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    if not root.is_absolute():
        parser.error("XDG_DATA_HOME must be absolute")
    (uninstall if args.uninstall else install)(root)
    print("Shortcut removed." if args.uninstall else "Search Free Device to MCP in your application menu. Start the bridge separately.")

if __name__ == "__main__":
    main()
