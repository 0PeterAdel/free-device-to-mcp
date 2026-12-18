#!/usr/bin/env python3
"""Native GTK window with service controls integrated into the glass header."""
import base64
import http.client
import json
import secrets
import subprocess
import threading
import time
import native_screen
import stable_update
from pathlib import Path
import os
import re
import sys
from prototype.free_device_to_mcp import GLASS_DIALOG_JS

LOCAL="http://127.0.0.1:8770/"
OFFLINE="about:blank"
ALLOWED_EXTERNAL="https://chatgpt.com/plugins"
WORLD="freemcp-desktop-controls"
CHANNEL="freemcpService"
ACTIONS={"start","stop","refresh","enable-startup","disable-startup","check-updates"}
UPDATE_ACTION=re.compile(r"apply-update:([0-9a-f]{40}):([0-9a-f]{40})")
INVOCATION_ID=re.compile(r"[0-9a-f]{32}")
NGROK_ERROR_CODE=re.compile(r"\bERR_NGROK_[0-9]{1,8}\b")


UPDATE_INTERVAL_SECONDS=7*24*60*60


class UpdateCheckSchedule:
    """Coalesce lifecycle/manual requests; weekly checks while desktop is open."""
    def __init__(self):
        self.online=None
        self.requested=True
        self.last_attempt=None

    def observe(self,online):
        if self.online is not None and self.online!=online:
            self.requested=True
        self.online=online

    def request(self):
        self.requested=True

    def due(self,now):
        return self.requested or self.last_attempt is None or now-self.last_attempt>=UPDATE_INTERVAL_SECONDS

    def begin(self,now):
        self.requested=False
        self.last_attempt=now


def service_command(verb):
    operation={"start":"start","stop":"stop","enable-startup":"enable","disable-startup":"disable"}.get(verb)
    if operation is None: raise ValueError("Unsupported service action")
    return ["systemctl","--user",operation,"freemcp.service"]


def startup_state():
    try:
        result=subprocess.run(["systemctl","--user","is-enabled","freemcp.service"],capture_output=True,text=True,timeout=1)
        state=result.stdout.strip()
        if state=="enabled": return True
        if state=="disabled": return False
    except (OSError,subprocess.SubprocessError): pass
    return None


def service_state():
    """Return current systemd user-unit state for freemcp.service, or None if unavailable."""
    try:
        result=subprocess.run(
            ["systemctl","--user","show","--no-pager",
             "--property=ActiveState,Result,ExecMainStatus,InvocationID","freemcp.service"],
            stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=1,check=False)
    except (OSError,subprocess.SubprocessError):
        return None
    if result.returncode!=0:
        return None
    fields={}
    for line in result.stdout.splitlines():
        if "=" in line:
            key,value=line.split("=",1)
            fields[key.strip()]=value.strip()
    state=fields.get("ActiveState","")
    if not state:
        return None
    invocation=fields.get("InvocationID","")
    return {
        "state":state,
        "result":fields.get("Result",""),
        "status":fields.get("ExecMainStatus",""),
        "invocation":invocation if INVOCATION_ID.fullmatch(invocation) else "",
    }


def classify_service_failure(text):
    """Map launcher/service output to a fixed sanitized failure summary; never echo raw logs."""
    text=text or ""
    match=NGROK_ERROR_CODE.search(text)
    code=match.group(0) if match else ""
    if ("ERR_NGROK_121" in text
            or "is too old and does not support --url" in text
            or "free accounts require a newer ngrok agent" in text):
        detail="Your ngrok agent is too old. Run 'ngrok update' or rerun FreeMCP Setup, then retry."
    elif ("Existing ngrok agent does not forward that hostname to 127.0.0.1:8769." in text
            or "local ngrok inspection API" in text
            or "Existing local ngrok API returned" in text
            or "Invalid ngrok tunnel list." in text
            or "Unexpectedly large ngrok API response." in text):
        detail="Another ngrok agent is running with a different tunnel or cannot be inspected on port 4040. Stop or reconfigure it, then retry; FreeMCP will not modify it."
    elif "Install and authenticate ngrok first" in text:
        detail="No working ngrok executable was found. Install and authenticate ngrok or rerun FreeMCP Setup."
    elif "ngrok exited; check its local authentication and hostname." in text:
        detail="ngrok could not start. Check your ngrok authentication, assigned domain, and run 'freemcp logs'."
    elif "Could not verify ngrok forwarding on local port 4040." in text:
        detail="ngrok did not confirm forwarding on local port 4040. Check your account, network, and run 'freemcp logs'."
    elif "Owned tunnel stopped; shutting down bridge." in text:
        detail="The ngrok tunnel stopped unexpectedly. Check 'freemcp logs' before retrying."
    elif ("Specify --url on first launch." in text
            or "Enter your assigned ngrok HTTPS origin." in text
            or "Invalid launcher configuration." in text
            or "Choose 1–1440 minutes" in text):
        detail="Check your saved ngrok domain and session settings, or rerun FreeMCP Setup."
    elif ("Cannot load private OAuth registration store; resolve local storage error before starting." in text
            or "Cannot load private OAuth session store; resolve local storage error before starting." in text):
        detail="Saved private account storage could not be opened. Check permissions in ~/.config/free-device-to-mcp; do not delete saved accounts."
    elif "ModuleNotFoundError:" in text:
        detail="A required Python module could not be loaded. Check the installed Python runtime and run 'freemcp logs'."
    else:
        detail="The local service exited with an error. Run 'freemcp logs' to inspect what happened."
    return "Launch failed: "+detail+(" ("+code+")" if code else "")


def service_failure_detail(invocation=""):
    """Read bounded journal lines for one failed invocation and return a fixed sanitized summary."""
    if not invocation or not INVOCATION_ID.fullmatch(invocation):
        return classify_service_failure("")
    try:
        result=subprocess.run(
            ["journalctl","--user","-u","freemcp.service",
             "_SYSTEMD_INVOCATION_ID="+invocation,"-n","40","--no-pager","-o","cat"],
            stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=1,check=False)
    except (OSError,subprocess.SubprocessError):
        return classify_service_failure("")
    if result.returncode!=0:
        return classify_service_failure("")
    return classify_service_failure(result.stdout[:65536])

# Runs in an isolated WebKit world, not in the page's ordinary JS context.
CONTROL_SCRIPT=GLASS_DIALOG_JS+r"""
(() => {
  if (!['http://127.0.0.1:8770/', 'about:blank'].includes(location.href)) return;
  const header=document.querySelector('header .header-controls');
  if (!header || document.getElementById('desktop-service-controls')) return;
  const group=document.createElement('div');
  group.id='desktop-service-controls';
  group.className='desktop-service-controls';
  group.setAttribute('role','group');
  group.setAttribute('aria-label','Local service controls');
  const buttons={};
  for(const [verb,label,title] of [['start','▶ Start','Start local service'],['stop','■ Stop','Stop local service'],['refresh','↻','Refresh dashboard']]){
    const button=document.createElement('button');
    button.type='button';button.className='desktop-'+verb;
    button.textContent=label;button.title=title;button.setAttribute('aria-label',title);
    button.disabled=true;
    button.addEventListener('click',event=>{
      if(!event.isTrusted || button.disabled)return;
      window.webkit.messageHandlers.freemcpService.postMessage(verb);
    });
    buttons[verb]=button;group.append(button);
  }
  const status=document.createElement('span');
  status.className='desktop-service-status';
  status.setAttribute('role','status');
  status.textContent='Checking…';
  group.append(status);
  header.prepend(group);
  // The browser dashboard has no service-control bridge. Only the native
  // isolated script inserts this control, including the offline document.
  let slot=document.getElementById('desktop-startup-slot');
  let dialog=document.getElementById('session-editor');
  if(!dialog){
    dialog=document.createElement('dialog');dialog.id='session-editor';dialog.className='panel session-editor';
    dialog.setAttribute('aria-label','Settings');
    const body=document.createElement('div');body.className='settings-content';
    const heading=document.createElement('div');heading.className='settings-heading';
    const h=document.createElement('h2');h.textContent='Settings';
    const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label','Close settings');
    heading.append(h,close);body.append(heading);
    const section=document.createElement('section');section.className='settings-section';
    const title=document.createElement('h3');title.textContent='Background & startup';section.append(title);
    slot=document.createElement('div');slot.id='desktop-startup-slot';section.append(slot);
    const note=document.createElement('p');note.className='note';note.textContent='Start the bridge when you sign in. Other settings are available while the bridge is online. Full Access is never enabled automatically.';section.append(note);body.append(section);dialog.append(body);document.body.append(dialog);
    const open=document.createElement('button');open.type='button';open.textContent='Settings';open.setAttribute('aria-haspopup','dialog');open.setAttribute('aria-controls','session-editor');header.append(open);
    open.addEventListener('click',e=>{if(e.isTrusted)dialog.showModal();});
    close.addEventListener('click',e=>{if(e.isTrusted)dialog.close();});
    dialog.addEventListener('click',e=>{if(e.isTrusted&&e.target===dialog)dialog.close();});
    dialog.addEventListener('close',()=>open.focus());
  }
  const startupSection=document.getElementById('desktop-startup-section');
  if(startupSection){startupSection.hidden=false;const heading=startupSection.querySelector('h3');if(heading)heading.textContent='Background & startup';}
  let startup=null,startupLabel=null;
  if(slot){
    const row=document.createElement('div');row.className='settings-switch';
    startup=document.createElement('input');startup.type='checkbox';startup.id='desktop-startup';startup.disabled=true;
    const label=document.createElement('label');label.htmlFor=startup.id;label.textContent='Start FreeMCP at sign-in';
    startupLabel=document.createElement('p');startupLabel.className='note';startupLabel.setAttribute('role','status');startupLabel.textContent='Checking startup preference…';
    const backgroundNote=document.createElement('p');backgroundNote.id='desktop-background-note';backgroundNote.className='note';backgroundNote.textContent='Closing the Linux window leaves the user service running. Use Stop to stop the bridge. Sign-in startup is independent of connection permissions.';
    row.append(label,startup);slot.append(row,startupLabel,backgroundNote);
    startup.addEventListener('change',e=>{
      if(!e.isTrusted||startup.disabled)return;
      const requested=startup.checked;startup.disabled=true;
      window.webkit.messageHandlers.freemcpService.postMessage(requested?'enable-startup':'disable-startup');
    });
  }
  const updateSection=document.createElement('section');
  updateSection.id='desktop-software-updates';
  updateSection.className='settings-section';
  const updateTitle=document.createElement('h3');updateTitle.textContent='Software updates';
  const updateInfo=document.createElement('p');updateInfo.className='note';updateInfo.textContent='Stable · main · Checking…';updateInfo.setAttribute('role','status');
  const scheduleInfo=document.createElement('p');scheduleInfo.className='note';scheduleInfo.textContent='Automatic checks: on app launch, bridge start/stop, and weekly while the app is open. Updates require confirmation.';
  const lastChecked=document.createElement('p');lastChecked.className='note';lastChecked.textContent='Last check: not checked yet';
  const check=document.createElement('button');check.id='desktop-check-updates';check.type='button';check.textContent='Check for Updates';
  const install=document.createElement('button');install.type='button';install.textContent='Update & Restart';install.hidden=true;
  updateSection.append(updateTitle,updateInfo,check,install,lastChecked,scheduleInfo);
  const general=document.getElementById('settings-general');
  if(general)general.prepend(updateSection);
  else {
    // Offline and older dashboard layouts: keep the Settings heading first.
    const heading=dialog.querySelector('.settings-heading');
    if(heading)heading.after(updateSection);
    else (dialog.querySelector('.settings-content')||dialog).prepend(updateSection);
  }
  const banner=document.createElement('section');banner.className='panel';banner.hidden=true;banner.setAttribute('role','status');
  const title=document.createElement('strong');title.textContent='Update available';
  const desc=document.createElement('p');desc.className='note';
  const updateNow=document.createElement('button');updateNow.type='button';updateNow.textContent='Update & Restart';
  const later=document.createElement('button');later.type='button';later.textContent='Later';
  banner.append(title,desc,updateNow,later);document.querySelector('main')?.prepend(banner);
  let dismissed='';
  function action(button,verb){button.addEventListener('click',e=>{if(e.isTrusted&&!button.disabled)window.webkit.messageHandlers.freemcpService.postMessage(verb);});}
  action(check,'check-updates');
  const nativeDialogs=createGlassDialogs('desktop-action');
  let offeredUpdate=null;
  async function approveUpdate(e){
    if(!e.isTrusted||e.currentTarget.disabled||nativeDialogs.active()||!offeredUpdate)return;
    const trigger=e.currentTarget,offer=offeredUpdate;
    const ok=await nativeDialogs.show({title:'Update and restart FreeMCP?',
      message:'Install the verified official main revision '+offer.target.slice(0,7)+'.\n\nRunning or pending commands must finish first. Remembered OAuth connections can resume if their credentials remain valid. Temporary device grants reset. Full Access resets unless explicitly saved for the same remembered connections. Your ngrok settings are preserved.',
      accept:'Update & restart',trigger});
    if(ok&&offeredUpdate&&offeredUpdate.current===offer.current&&offeredUpdate.target===offer.target&&!trigger.disabled)
      window.webkit.messageHandlers.freemcpService.postMessage('apply-update:'+offer.current+':'+offer.target);
  }
  install.addEventListener('click',approveUpdate);updateNow.addEventListener('click',approveUpdate);
  later.addEventListener('click',e=>{if(e.isTrusted){dismissed=banner.dataset.target;banner.hidden=true;banner.style.display='none';}});
  window.freemcpDesktopUpdateState=(state,busy)=>{
    updateInfo.textContent='Stable · main · '+state.message+(state.current?' · '+state.current.slice(0,7):'');
    lastChecked.textContent='Last check: '+(state.last_checked||'not checked yet');
    const available=state.status==='available';
    offeredUpdate=available&&!busy&&/^[0-9a-f]{40}$/.test(state.current||'')&&/^[0-9a-f]{40}$/.test(state.target||'')?{current:state.current,target:state.target}:null;
    check.disabled=busy;check.textContent=state.status==='checking'?'Checking…':'Check for Updates';install.hidden=!available;install.disabled=busy;install.textContent=busy&&state.status==='installing'?'Updating…':'Update & Restart';
    banner.dataset.target=state.target||'';
    banner.hidden=!(available&&dismissed!==state.target);banner.style.display=banner.hidden?'none':'';
    desc.textContent='New revision '+(state.target||'').slice(0,7)+' is available. Local configuration is preserved; remembered OAuth can resume after restart; temporary device grants reset; explicit startup command access preferences still apply.';
    updateNow.disabled=busy;
  };
  const offlineError=document.getElementById('desktop-offline-error');
  window.freemcpDesktopState=(online,busy,message,error,autoStart,starting,detail)=>{
    buttons.start.disabled=busy||online||Boolean(starting);
    buttons.stop.disabled=busy;
    buttons.refresh.disabled=busy;
    status.textContent=message;
    status.dataset.state=error?'error':online?'online':'offline';
    if(offlineError){
      const text=!online&&detail?String(detail):'';
      offlineError.textContent=text;
      offlineError.hidden=!text;
      offlineError.style.color=text?'var(--danger)':'';
    }
    if(startup){startup.disabled=busy||autoStart===null;startup.indeterminate=autoStart===null;startup.checked=autoStart===true;startupLabel.textContent=error?'Service action failed · see logs':autoStart===null?'Startup status unavailable':autoStart?'Enabled at sign-in':'Disabled · start manually';}
  };
})();
"""


def navigation_target(uri):
    if uri==LOCAL:
        return "local"
    if re.fullmatch(re.escape(LOCAL)+r"theme-preview\?theme=[a-z0-9-]{1,40}",uri or ""):
        return "preview"
    if uri in (ALLOWED_EXTERNAL,"https://gemini.google.com/devmode","https://claude.ai/"):
        return "external"
    return "block"


def allowed_action(uri,verb,offline):
    """No generic execution or HTTP service-control endpoint."""
    return isinstance(verb,str) and (verb in ACTIONS or UPDATE_ACTION.fullmatch(verb) is not None) and (
        (uri==LOCAL and not offline) or (uri==OFFLINE and offline))


def offline_html():
    """Offline document is generated locally and contains no network requests."""
    from prototype.free_device_to_mcp import DASHBOARD_CSS, ICON_PNG
    icon=base64.b64encode(ICON_PNG).decode("ascii")
    return ('''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>Free Device to MCP</title><style>'''+DASHBOARD_CSS+'''</style></head><body>
<header><div class="brand"><img class="logo" width="32" height="32" alt="" src="data:image/png;base64,'''+icon+'''"><div><strong>Free Device to MCP</strong><small>Local device bridge</small></div></div><div class="header-controls"></div></header>
<main><section class="panel desktop-offline"><h2>Bridge offline</h2>
<p class="note" id="desktop-offline-error" role="alert" hidden></p>
<p class="note">Press Start in the header to connect your device. The service remains off until you start it.</p>
<p class="note">Your ngrok configuration and saved OAuth registrations are unchanged.</p></section></main>
</body></html>''')


def main():
    import gi
    gi.require_version("Gtk","3.0")
    gi.require_version("WebKit2","4.1")
    from gi.repository import Gtk, Gdk, WebKit2, GLib, Gio
    import webbrowser

    class Application(Gtk.Application):
        def __init__(self):
            super().__init__(application_id="io.github.freemcp.desktop",flags=Gio.ApplicationFlags.FLAGS_NONE)
            self.window=None
            self.ready=None
            self.pending=None
            self.pending_verb=None
            self.error=False
            self.service_failed=False
            self.starting=False
            self.service_error=""
            self.failed_invocation=None
            self.poll_id=None
            self.auto_start=None
            self.screen_stop=threading.Event()
            self.screen_worker=None
            self.screen_helper_id=None
            self.update_schedule=UpdateCheckSchedule()
            self.last_checked=None
            self.update_state={'status':'idle','message':'Not checked'}
            self.update_busy=False
            self.update_applying=False
            self.relaunch=False

        def do_activate(self):
            if self.window is not None:
                self.window.present()
                return
            self.ready=None
            self.service_failed=False
            self.starting=False
            self.service_error=""
            self.failed_invocation=None
            self.update_schedule=UpdateCheckSchedule()
            self.screen_stop.set()
            self.screen_stop=threading.Event()
            self.screen_helper_id=secrets.token_hex(16)
            self.auto_start=startup_state()
            self.window=Gtk.ApplicationWindow(application=self,title="Free Device to MCP")
            # Prefer the same comfortable desktop size as Windows; the
            # shared layout still adapts to tiling and narrow windows.
            display=Gdk.Display.get_default()
            monitor=(display.get_primary_monitor() or display.get_monitor(0)) if display and display.get_n_monitors() else None
            work=monitor.get_workarea() if monitor else None
            self.window.set_default_size(min(900,work.width) if work else 900,min(720,work.height) if work else 720)
            # Use the same bundled icon as the desktop entry, independent of the icon theme.
            from installers.linux.install_launcher import ICON_PATH
            try:
                self.window.set_icon_from_file(str(ICON_PATH))
            except GLib.Error:
                self.window.set_icon_name("free-device-to-mcp")
            self.window.connect("destroy",self.destroyed)
            # Leave standard window-manager decorations, no separate GTK toolbar.
            manager=WebKit2.UserContentManager()
            manager.connect("script-message-received::"+CHANNEL,self.message)
            if not manager.register_script_message_handler_in_world(CHANNEL,WORLD):
                raise RuntimeError("Cannot register isolated desktop controls")
            script=WebKit2.UserScript.new_for_world(CONTROL_SCRIPT,
                WebKit2.UserContentInjectedFrames.TOP_FRAME,
                WebKit2.UserScriptInjectionTime.END,WORLD,None,None)
            manager.add_script(script)
            self.web=WebKit2.WebView.new_with_user_content_manager(manager)
            self.web.get_settings().set_enable_developer_extras(False)
            self.web.connect("decide-policy",self.policy)
            self.web.connect("load-changed",self.loaded)
            self.web.connect("permission-request",lambda view,request: (request.deny(),True)[1])
            self.window.add(self.web)
            self.window.show_all()
            self.poll()
            self.poll_id=GLib.timeout_add_seconds(2,self.poll)

        def destroyed(self,*_):
            self.screen_stop.set()
            helper_id=self.screen_helper_id
            if helper_id:
                threading.Thread(target=native_screen.release,args=(helper_id,),daemon=True).start()
            if self.poll_id:
                GLib.source_remove(self.poll_id)
                self.poll_id=None
            self.window=None

        def policy(self,view,decision,kind):
            if kind not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
                return False
            action=decision.get_navigation_action()
            uri=action.get_request().get_uri()
            target=navigation_target(uri)
            local_offline=uri==OFFLINE and self.ready is False
            if (target in ("local","preview") or local_offline) and kind==WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
                decision.use()
            else:
                decision.ignore()
                if target=="external" and action.get_navigation_type()==WebKit2.NavigationType.LINK_CLICKED:
                    webbrowser.open(uri)
            return True

        def loaded(self,view,event):
            if event==WebKit2.LoadEvent.FINISHED:
                self.sync_controls()

        def sync_controls(self):
            if self.window is None or self.web.is_loading():
                return
            if not allowed_action(self.web.get_uri(),"refresh",self.ready is False):
                return
            busy=self.pending is not None or self.update_applying
            starting=bool(self.starting and not self.ready)
            has_error=bool(self.error or (self.service_failed and not self.ready))
            if busy:
                label={"start":"Starting…","stop":"Stopping…","enable-startup":"Saving startup…","disable-startup":"Saving startup…"}.get(self.pending_verb,"Working…")
            elif starting:
                label="Starting…"
            elif has_error:
                label="Action failed · see logs"
            elif self.ready:
                label="Running"
            else:
                label="Offline"
            args=json.dumps([bool(self.ready),busy,label,has_error,self.auto_start,starting,self.service_error if not self.ready else ""])
            js="if(typeof window.freemcpDesktopState==='function') window.freemcpDesktopState(..."+args+");"
            self.web.run_javascript_in_world(js,WORLD,None,None,None)
            args=json.dumps([{**self.update_state,'last_checked':self.last_checked},self.update_busy or busy])
            self.web.run_javascript_in_world("if(typeof window.freemcpDesktopUpdateState==='function') window.freemcpDesktopUpdateState(..."+args+");",WORLD,None,None,None)

        def update_worker(self,operation):
            self.update_busy=True
            self.hold()
            self.sync_controls()
            def worker():
                try: state=operation()
                except stable_update.UpdateError as exc: state={"status":"error","message":str(exc)}
                except Exception: state={"status":"error","message":"Update operation failed unexpectedly. Inspect local status before retrying."}
                GLib.idle_add(self.update_finished,state)
            threading.Thread(target=worker,daemon=False).start()

        def update_finished(self,state):
            if not self.update_applying:
                self.last_checked=time.strftime('%Y-%m-%d %H:%M')
            self.update_state=state
            self.update_busy=False
            self.update_applying=False
            if state["status"]=="updated":
                self.relaunch=True
                self.screen_stop.set()
                self.release()
                self.quit()
            else:
                self.sync_controls()
                self.release()
            return False

        def check_updates(self):
            self.update_schedule.request()
            self.maybe_check_updates()

        def maybe_check_updates(self):
            if self.window is None or self.update_busy or self.pending is not None or self.update_applying:return
            now=time.monotonic()
            if not self.update_schedule.due(now):return
            self.update_schedule.begin(now)
            self.update_state={"status":"checking","message":"Checking for updates…"}
            self.update_worker(lambda: stable_update.check(Path(__file__).resolve().parent))

        def apply_update(self,current,target):
            if self.update_busy or self.pending is not None or self.update_state.get("status")!="available":return
            # The isolated, trusted-click confirmation is pinned to this offer.
            # Reject a stale revision even if a new check completed mid-dialog.
            if (current,target)!=(self.update_state.get("current"),self.update_state.get("target")):return
            self.update_applying=True
            self.update_state={"status":"installing","message":"Downloading and applying update…","current":current,"target":target}
            self.update_worker(lambda: stable_update.apply(Path(__file__).resolve().parent,current,target))

        def message(self,manager,result):
            if self.window is None or self.pending is not None or self.update_applying:
                return
            try:
                value=result.get_js_value()
                if not value.is_string():
                    return
                verb=value.to_string()
            except (AttributeError,TypeError):
                return
            if not allowed_action(self.web.get_uri(),verb,self.ready is False):
                return
            if verb=="check-updates":
                self.check_updates();return
            approved=UPDATE_ACTION.fullmatch(verb)
            if approved:
                self.apply_update(*approved.groups());return
            if verb=="refresh":
                self.auto_start=startup_state()
                self.error=False
                self.failed_invocation=None
                self.poll(force=True)
                return
            if verb=="start" and (self.ready or self.starting):
                return
            self.error=False
            if verb=="start":
                self.service_failed=False
                self.service_error=""
                self.failed_invocation=None
            try:
                self.pending=subprocess.Popen(service_command(verb),
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                self.pending_verb=verb
            except OSError:
                self.error=True
            self.sync_controls()

        def poll_screen(self):
            if self.screen_worker is not None and self.screen_worker.is_alive():return
            if not native_screen.available():return
            stop=self.screen_stop
            helper_id=self.screen_helper_id
            def active():return not stop.is_set()
            def announce():
                done=threading.Event();shown=[]
                def notice():
                    if active() and self.window is not None:
                        try:
                            note=Gio.Notification.new("FreeMCP screen capture")
                            note.set_body("One screenshot requested under your active screen permission.")
                            self.send_notification("freemcp-screen-capture",note)
                            shown.append(True)
                        except Exception:pass
                    done.set()
                    return False
                GLib.idle_add(notice)
                return done.wait(1) and bool(shown) and active()
            def worker():
                try:native_screen.step(active,announce,helper_id=helper_id)
                except (OSError,ValueError,KeyError,http.client.HTTPException):pass
            self.screen_worker=threading.Thread(target=worker,daemon=True)
            self.screen_worker.start()

        def poll(self,force=False):
            if self.window is None:
                return False
            if self.pending is not None and self.pending.poll() is not None:
                self.error=bool(self.pending.returncode)
                if self.pending_verb in ("enable-startup","disable-startup"): self.auto_start=startup_state()
                self.pending=None
                self.pending_verb=None
            conn=http.client.HTTPConnection("127.0.0.1",8770,timeout=.35)
            online=False
            try:
                conn.request("GET","/")
                r=conn.getresponse()
                online=(r.status==200 and "text/html" in r.getheader("Content-Type","")
                    and b"Free Device to MCP" in r.read(4096))
            except (OSError,http.client.HTTPException):
                pass
            finally:
                conn.close()
            changed=self.ready!=online
            self.ready=online
            if online:
                self.starting=False
                self.service_failed=False
                self.service_error=""
                self.failed_invocation=None
            elif self.pending is None:
                unit=service_state()
                unit_state=unit["state"] if unit else ""
                if unit_state in ("active","activating"):
                    self.starting=True
                    self.service_failed=False
                    self.service_error=""
                    self.failed_invocation=None
                elif unit_state=="failed":
                    self.starting=False
                    self.service_failed=True
                    inv=unit.get("invocation","")
                    if inv!=self.failed_invocation or not self.service_error:
                        self.failed_invocation=inv
                        self.service_error=service_failure_detail(inv)
                else:
                    self.starting=False
                    self.service_failed=False
                    self.service_error=""
                    self.failed_invocation=None
            self.update_schedule.observe(online)
            if online:self.poll_screen()
            if changed or force:
                if online:
                    self.web.load_uri(LOCAL)
                else:
                    self.web.load_html(offline_html(),None)
            else:
                self.sync_controls()
            self.maybe_check_updates()
            return True

    app=Application()
    result=app.run([])
    if app.relaunch:
        os.execv(sys.executable,[sys.executable,str(Path(__file__).resolve())])
    return result


if __name__=="__main__":
    raise SystemExit(main())
