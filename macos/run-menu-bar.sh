#!/bin/sh
# Build and run the source-only menu bar preview. No install or sign-in change.
set -eu
umask 077
if [ "$(uname -s)" != Darwin ] || [ "$(id -u)" -eq 0 ]; then
    printf '%s\n' 'Run as a regular macOS user.' >&2
    exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
python=$(python3 -c 'import sys; print(sys.executable)')
build=$(mktemp -d "${TMPDIR:-/tmp}/freemcp-menu.XXXXXXXX")
trap 'rm -rf -- "$build"' EXIT
/usr/bin/swiftc -swift-version 5 -framework AppKit "$root/macos/MenuBar.swift" -o "$build/FreeMCPMenuBar"
"$build/FreeMCPMenuBar" "$python" "$root"
