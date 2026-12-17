"""Local first-time setup for the installed Windows application."""
import getpass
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


def gui_status(*, config_api=start, run_probe=setup_wizard.probe, runtime=windows_desktop.runtime_present):
    """Return only public configuration and prerequisite state, never credentials."""
    try:
        cfg = config_api.load_config()
        origin = config_api.ngrok_origin(cfg.get("origin"))
        minutes = cfg.get("minutes", 60)
        config_api.duration_arguments(minutes)
    except (OSError, ValueError, TypeError):
        origin, minutes = "", 60
    binary = config_api.ngrok_binary()
    agent = bool(binary and run_probe([binary, "version"]))
    configured = bool(agent and run_probe([binary, "config", "check"]))
    import importlib.util
    return {"origin": origin, "minutes": minutes, "agent": agent,
            "configured": configured, "webview": bool(runtime()),
            "screen_capture": importlib.util.find_spec("PIL") is not None}


def gui_save(data, *, config_api=start, run=subprocess.run, run_probe=setup_wizard.probe):
    """Fixed local action. Read token via stdin; never return/log it."""
    if not isinstance(data, dict):
        raise ValueError("Invalid configuration.")
    origin = config_api.ngrok_origin(data.get("origin"))
    minutes = data.get("minutes", 60)
    config_api.duration_arguments(minutes)
    binary = config_api.ngrok_binary()
    if not binary or not run_probe([binary, "version"]):
        raise ValueError("ngrok is missing or cannot run. Retry FreeMCP Setup.")
    raw = data.get("token", "")
    if not isinstance(raw, str):
        raise ValueError("Invalid Authtoken.")
    # Validate token syntax before optional network/package changes.
    token = token_value(raw) if raw.strip() else None
    if token is None and not run_probe([binary, "config", "check"]):
        raise ValueError("Enter your Authtoken to configure ngrok.")
    if data.get("screen_capture") is True:
        import importlib.util
        if importlib.util.find_spec("PIL") is None:
            args = [sys.executable, "-m", "pip", "--isolated", "install", "--only-binary=:all:", "--index-url", "https://pypi.org/simple", "Pillow"]
            if sys.prefix == sys.base_prefix:
                args.append("--user")
            result = run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=False)
            if result.returncode != 0 or not run_probe([sys.executable, "-c", "import PIL"]):
                raise ValueError("Optional screen capture setup failed. Retry or uncheck it.")
    if token is not None:
        result = run([binary, "config", "add-authtoken", token],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, timeout=30, check=False)
        if result.returncode != 0:
            raise ValueError("Could not save the ngrok Authtoken.")
    if not run_probe([binary, "config", "check"]):
        raise ValueError("ngrok configuration could not be verified locally.")
    config_api.save_config(origin, minutes)
    return {"ok": True}


def gui_command(action):
    import json
    try:
        if action == "--offline-html":
            from desktop_app import offline_html
            print(offline_html())
            return 0
        if action == "--control-js":
            from desktop_app import CONTROL_SCRIPT
            script = CONTROL_SCRIPT.replace("window.webkit.messageHandlers.freemcpService.postMessage", "globalThis.freemcpNativeAction")
            script = script.replace("\'about:blank\'", "\'https://freemcp-offline.invalid/\'")
            script = script.replace("header.prepend(group);", """header.prepend(group);
  const configure=document.createElement(\'button\');configure.type=\'button\';configure.textContent=\'Configure ngrok\';configure.addEventListener(\'click\',e=>{if(e.isTrusted&&!configure.disabled)globalThis.freemcpNativeAction(\'configure-ngrok\');});group.append(configure);
  window.freemcpWindowsState=s=>{buttons.start.disabled=!s.canStart;buttons.stop.disabled=!s.canStop;configure.disabled=!s.canConfigure;document.querySelectorAll('#desktop-interface-scale button').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.scale)===s.scale)));if(background){background.disabled=!s.canBackground;background.checked=s.keepBackground===true;background.indeterminate=!s.backgroundAvailable;backgroundStatus.textContent=!s.backgroundAvailable?'Notification area unavailable — closing stops the bridge.':s.backgroundSessionOnly?'Preference saved for this session only.':s.keepBackground?'Closing hides FreeMCP in the notification area.':'Closing stops the owned bridge.';}};
""")
            script = script.replace("  const updateSection=document.createElement", """  let background=null,backgroundStatus=null;
  if(slot){
    const note=slot.querySelector('#desktop-background-note');if(note)note.textContent='Sign-in startup and closing behavior are separate local preferences. Neither authorizes a new connection or permission.';
    const row=document.createElement('div');row.className='settings-switch';
    background=document.createElement('input');background.type='checkbox';background.id='desktop-background';background.disabled=true;
    const label=document.createElement('label');label.htmlFor=background.id;label.textContent='Keep running when window closes';
    backgroundStatus=document.createElement('p');backgroundStatus.className='note';backgroundStatus.setAttribute('role','status');backgroundStatus.textContent='Checking background preference…';
    row.append(label,background);slot.append(row,backgroundStatus);
    background.addEventListener('click',e=>{if(!e.isTrusted||background.disabled){e.preventDefault();return;}const requested=background.checked;background.disabled=true;globalThis.freemcpNativeAction(requested?'background-enable':'background-disable');});
    const help=document.createElement('p');help.className='note';help.textContent='Use Stop to stop the owned bridge, or Quit FreeMCP in the notification area to stop and exit.';slot.append(help);
  }
  const updateSection=document.createElement""",1)
            script = script.replace("  const banner=document.createElement", """  const scaleSection=document.createElement('section');
  scaleSection.id='desktop-interface-scale';scaleSection.className='settings-section';
  const scaleTitle=document.createElement('h3');scaleTitle.textContent='Interface scale';
  const scaleNote=document.createElement('p');scaleNote.className='note';scaleNote.textContent='Auto fits smaller displays. Choose 100% for the standard shared layout, or a different size for comfort.';
  const scaleRow=document.createElement('div');scaleRow.className='workspace-actions';
  for(const value of [0,80,90,100,110,125,150]){
    const b=document.createElement('button');b.type='button';b.dataset.scale=String(value);
    b.textContent=value===0?'Auto':value+'%';b.setAttribute('aria-pressed',String(value===0));
    b.addEventListener('click',e=>{if(e.isTrusted)globalThis.freemcpNativeAction('ui-scale:'+value);});
    scaleRow.append(b);
  }
  scaleSection.append(scaleTitle,scaleNote,scaleRow);updateSection.after(scaleSection);
  const banner=document.createElement""", 1)
            print(script)
            return 0
        if sys.platform != "win32" or setup_wizard.regular_user("Windows") is not True:
            raise ValueError("Run FreeMCP as a regular Windows user.")
        if action == "--gui-status":
            result = gui_status()
        elif action == "--gui-save":
            result = gui_save(json.loads(sys.stdin.read(8192)))
        else:
            raise ValueError("Unsupported setup action.")
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        # Do not print exception details: a subprocess exception can contain a token.
        print(json.dumps({"ok": False, "error": "Configuration could not be saved or verified. Check the token, assigned domain and ngrok installation."}))
        return 1



if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("--gui-status", "--gui-save", "--offline-html", "--control-js"):
        raise SystemExit(gui_command(sys.argv[1]))
    result = main()
    if sys.stdin.isatty():
        try:
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(result)
