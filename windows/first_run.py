"""Local first-time setup for the installed Windows application."""
import getpass
import os
import warnings
from pathlib import Path
import subprocess
import sys
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import start
import setup_wizard
from prototype import windows_desktop

TOKEN_PAGE = "https://dashboard.ngrok.com/get-started/your-authtoken"
DOMAIN_PAGE = "https://dashboard.ngrok.com/get-started/share-localhost"
DOMAINS_PAGE = "https://dashboard.ngrok.com/domains"


def open_page(url, opener=webbrowser.open):
    print("Open: " + url, flush=True)
    try:
        opener(url)
    except OSError:
        print("Copy the link above into your browser.")


def token_value(value):
    """Accept a token or the exact official add-authtoken command; never eval."""
    import re
    value = value.strip()
    prefix = "ngrok config add-authtoken "
    if value.startswith(prefix):
        value = value[len(prefix):].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", value) or value.startswith("-"):
        raise ValueError("Invalid Authtoken")
    return value


def configure_agent(binary, *, ask=input, hidden=getpass.getpass,
                    open_help=open_page, run=subprocess.run, probe=setup_wizard.probe,
                    saved=False):
    # A syntax check alone does not establish that an account is authenticated.
    # Preserve an existing agent configuration unless the owner chooses to replace it.
    configured = probe([binary, "config", "check"])
    if configured and saved:
        if ask("Keep existing ngrok configuration? [Y/n] ").strip().lower() not in ("n", "no"):
            return True
    print("Sign in or create a free ngrok account, then copy your Authtoken.")
    if configured:
        print("If you already configured your account, enter skip to keep it.")
    open_help(TOKEN_PAGE)
    while True:
        value = hidden("Paste your Authtoken or full setup command (hidden): ")
        if configured and value.strip().lower() == "skip":
            return True
        if value.strip().lower() == "o":
            open_help(TOKEN_PAGE)
            continue
        try:
            token = token_value(value)
        except ValueError:
            print("Invalid token format. Copy it again, or enter o to reopen the page.")
            continue
        finally:
            del value
        try:
            if ask("Save this ngrok token on this computer? [y/N] ").strip().lower() not in ("y", "yes"):
                return False
            result = run([binary, "config", "add-authtoken", token],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, timeout=30, check=False)
        finally:
            del token
        if result.returncode == 0:
            return True
        print("Could not save the token. Check the ngrok page and try again.")


def main():
    if sys.platform != "win32" or not sys.stdin.isatty() or setup_wizard.regular_user("Windows") is not True:
        print("Run Configure FreeMCP as a regular Windows user.")
        return 1
    try:
        # Explorer/Setup can have an old PATH after a new per-user Python install.
        local = os.environ.get("LOCALAPPDATA")
        if local:
            launcher = Path(local) / "Programs" / "Python" / "Launcher"
            if (launcher / "py.exe").is_file():
                os.environ["PATH"] = str(launcher) + os.pathsep + os.environ.get("PATH", "")
        binary = start.ngrok_binary()
        if not binary:
            print("ngrok is missing. Run the FreeMCP installer again to install dependencies.")
            return 1
        if not windows_desktop.runtime_present():
            print("Microsoft WebView2 Runtime is missing.")
            if not windows_desktop.confirm("Download and install the verified Microsoft WebView2 Runtime?"):
                return 1
            if not windows_desktop.install_runtime():
                print("WebView2 installation failed. Retry FreeMCP Setup.")
                return 1
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            if not configure_agent(binary, saved=bool(start.load_config().get("origin"))):
                return 1
        print("Copy your assigned domain from Share Localhost. Do not run the ngrok command.")
        print("Alternative: " + DOMAINS_PAGE)
        open_page(DOMAIN_PAGE)
        def ask(prompt):
            while True:
                value = input(prompt)
                if prompt.startswith("Assigned ngrok") and value.strip().lower() == "o":
                    open_page(DOMAIN_PAGE)
                    continue
                # The share-localhost page includes an example with --url.
                if prompt.startswith("Assigned ngrok") and value.strip().startswith("ngrok http "):
                    from shlex import split
                    try:
                        parts = split(value)
                        for index, part in enumerate(parts):
                            if part.startswith("--url="):
                                return part.split("=", 1)[1]
                            if part == "--url" and index + 1 < len(parts):
                                return parts[index + 1]
                    except ValueError:
                        pass
                return value
        code = setup_wizard.main([], input_fn=ask)
        if code == 0:
            print("Open Free Device to MCP from the Start Menu and press Start.")
        return code
    except (OSError, ValueError, EOFError, KeyboardInterrupt, subprocess.SubprocessError, getpass.GetPassWarning):
        print("Setup stopped. Your token was not printed. Retry Configure FreeMCP when ready.")
        return 1


if __name__ == "__main__":
    result = main()
    if sys.stdin.isatty():
        try:
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(result)
