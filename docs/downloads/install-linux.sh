#!/usr/bin/env bash
# Download from the official FreeMCP repository, review, and run as your user.
set -euo pipefail

official=https://github.com/0PeterAdel/free-device-to-mcp.git
target="$HOME/.local/share/FreeMCP/source"

fail() { printf '\nSetup stopped: %s\n' "$*" >&2; exit 1; }
confirm() {
    local reply
    read -r -p "$1 [y/N] " reply || return 1
    [[ "$reply" == [yY] || "$reply" == [yY][eE][sS] ]]
}

[[ "$(uname -s)" == Linux ]] || fail "This installer is for Linux. See the FreeMCP installation guide."
[[ "$EUID" != 0 ]] || fail "Open Terminal as your regular user, without sudo."
[[ -t 0 ]] || fail "Open a terminal and run this downloaded file with bash."
[[ "$HOME" == /* && -d "$HOME" ]] || fail "A valid home directory is required."

printf '\nFreeMCP — Linux installation\n'
printf '1. Check your computer\n2. Install FreeMCP\n3. Connect your free ngrok account\n\n'
command -v systemctl >/dev/null && systemctl --user show --property=Version >/dev/null 2>&1 ||
    fail "A systemd desktop session is required. Sign in to your Linux desktop and try again."
command -v systemd-analyze >/dev/null || fail "Install the systemd tools for your distribution."

# Never silently migrate or overwrite another existing checkout or installation.
if [[ -L "$target" ]]; then fail "The installation location is a symbolic link."; fi
if [[ ! -e "$target" ]] && [[ -e "$HOME/.local/bin/freemcp" || -L "$HOME/.local/bin/freemcp" || -e "$HOME/.config/systemd/user/freemcp.service" || -L "$HOME/.config/systemd/user/freemcp.service" ]]; then
    fail "FreeMCP is already installed elsewhere. Open the existing app or rerun setup from its original folder."
fi

missing=()
command -v git >/dev/null || missing+=(git)
if ! /usr/bin/python3 -c 'import sys; assert sys.version_info >= (3,11)' >/dev/null 2>&1; then
    # An old distro Python cannot safely be replaced by this installer.
    [[ ! -x /usr/bin/python3 ]] || fail "Python 3.11+ is required. Ubuntu 24.04 or newer, or current Arch, is recommended."
    if command -v pacman >/dev/null; then missing+=(python)
    else missing+=(python3); fi
fi
if (( ${#missing[@]} )); then
    command -v sudo >/dev/null || fail "Install Git and Python 3.11+ with your distribution's package manager."
    printf 'Required packages: %s\n' "${missing[*]}"
    confirm "Install these packages using your system package manager?" || fail "No packages installed."
    if command -v pacman >/dev/null; then
        sudo pacman -S --needed "${missing[@]}"
    elif command -v apt-get >/dev/null; then
        sudo apt-get update
        sudo apt-get install "${missing[@]}"
    else
        fail "Install the listed packages using your distribution's package manager."
    fi
fi
command -v git >/dev/null || fail "Git is not available."
/usr/bin/python3 -c 'import sys; assert sys.version_info >= (3,11)' || fail "Python 3.11+ is required."

if [[ -e "$target" ]]; then
    [[ -d "$target/.git" && ! -L "$target/.git" ]] || fail "The destination is not a FreeMCP checkout."
    [[ "$(git -C "$target" remote get-url origin)" == "$official" &&
       "$(git -C "$target" branch --show-current)" == main &&
       -z "$(git -C "$target" status --porcelain)" ]] || fail "The existing checkout is modified or is not official main. No changes made."
    printf 'Using the existing official installation. Updates are managed inside FreeMCP.\n'
    confirm "Continue to setup or repair?" || exit 0
else
    printf 'Install location: %s\n' "$target"
    confirm "Download FreeMCP from its official repository and continue?" || exit 0
    mkdir -p "$(dirname "$target")"
    stage="$(mktemp -d "$(dirname "$target")/.install-XXXXXXXX")"
    # Remove only this script's own temporary checkout, never a destination.
    trap 'rm -rf -- "$stage"' EXIT
    git clone --branch main --single-branch "$official" "$stage/source"
    [[ ! -e "$target" && ! -L "$target" ]] || fail "The destination appeared during download."
    mv -T --no-clobber "$stage/source" "$target"
    [[ ! -e "$stage/source" ]] || fail "The destination appeared during download."
fi
cd "$target"
/usr/bin/python3 setup_wizard.py
