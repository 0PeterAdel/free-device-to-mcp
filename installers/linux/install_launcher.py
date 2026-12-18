#!/usr/bin/env python3
"""Register a user-local shortcut to the already-running dashboard."""
import argparse
import os
from pathlib import Path
import sys

APP_ID = "free-device-to-mcp"
ICON_PATH = Path(__file__).resolve().with_name("freemcp.svg")
SVG = ICON_PATH.read_text(encoding="utf-8")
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

def native_entry(command, *, legacy=False, actions=True):
    if any(ord(c)<32 or ord(c)==127 for c in command):
        raise ValueError("Invalid desktop executable path")
    quoted = command.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`").replace("%", "%%")
    content = ENTRY.replace("Exec=xdg-open http://127.0.0.1:8770/", 'Exec="' + quoted + '" app').replace("Open the running local MCP dashboard","Manage your local MCP bridge")
    if legacy:
        return content
    icon = str(ICON_PATH).replace("\\", "\\\\")
    if any(ord(c) < 32 or ord(c) == 127 for c in icon):
        raise ValueError("Invalid desktop icon path")
    content = content.replace("Icon=free-device-to-mcp\n", "Icon=" + icon + "\nStartupWMClass=io.github.freemcp.desktop\n")
    if not actions:
        return content
    return content + ('Actions=BackgroundControls;\n\n'
                      '[Desktop Action BackgroundControls]\n'
                      'Name=Background controls\n'
                      'Exec="' + quoted + '" background\n')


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
    write_asset(entry, content, (content, ENTRY, native_entry(command, legacy=True), native_entry(command, actions=False)) if command else (content,))
    try:
        write_asset(icon, SVG, (SVG,))
    except OSError as exc:
        if not optional_icon:
            raise
        return f"Application icon was not installed: {exc}"
    return None

def uninstall(root, command=None):
    for path, content in zip(paths(root), (native_entry(command) if command else ENTRY, SVG)):
        if not path.is_symlink() and path.is_file() and path.read_text(encoding="utf-8") in ((content, native_entry(command, legacy=True), native_entry(command, actions=False)) if path.suffix == ".desktop" and command else (content,)):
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
