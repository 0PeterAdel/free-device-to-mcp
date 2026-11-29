#!/usr/bin/env python3
"""Native GTK window with service controls integrated into the glass header."""
import base64
import http.client
import json
import subprocess

LOCAL="http://127.0.0.1:8770/"
OFFLINE="about:blank"
ALLOWED_EXTERNAL="https://chatgpt.com/plugins"
WORLD="freemcp-desktop-controls"
CHANNEL="freemcpService"
ACTIONS={"start","stop","refresh"}

# Runs in an isolated WebKit world, not in the page's ordinary JS context.
CONTROL_SCRIPT=r"""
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
  window.freemcpDesktopState=(online,busy,message,error)=>{
    buttons.start.disabled=busy||online;
    buttons.stop.disabled=busy;
    buttons.refresh.disabled=busy;
    status.textContent=message;
    status.dataset.state=error?'error':online?'online':'offline';
  };
})();
"""


def navigation_target(uri):
    if uri==LOCAL:
        return "local"
    if uri==ALLOWED_EXTERNAL:
        return "external"
    return "block"


def allowed_action(uri,verb,offline):
    """No generic execution or HTTP service-control endpoint."""
    return isinstance(verb,str) and verb in ACTIONS and (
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
<p class="note">Press Start in the header to connect your device. The service remains off until you start it.</p>
<p class="note">Your ngrok configuration and saved OAuth registrations are unchanged.</p></section></main>
</body></html>''')


def main():
    import gi
    gi.require_version("Gtk","3.0")
    gi.require_version("WebKit2","4.1")
    from gi.repository import Gtk, WebKit2, GLib, Gio
    import webbrowser

    class Application(Gtk.Application):
        def __init__(self):
            super().__init__(application_id="io.github.freemcp.desktop",flags=Gio.ApplicationFlags.FLAGS_NONE)
            self.window=None
            self.ready=None
            self.pending=None
            self.pending_verb=None
            self.error=False
            self.poll_id=None

        def do_activate(self):
            if self.window is not None:
                self.window.present()
                return
            self.ready=None
            self.window=Gtk.ApplicationWindow(application=self,title="Free Device to MCP")
            self.window.set_default_size(620,760)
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
            if (target=="local" or local_offline) and kind==WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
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
            busy=self.pending is not None
            label=("Starting…" if self.pending_verb=="start" else "Stopping…") if busy else (
                "Action failed · see logs" if self.error else "Running" if self.ready else "Offline")
            args=json.dumps([bool(self.ready),busy,label,self.error])
            js="if(typeof window.freemcpDesktopState==='function') window.freemcpDesktopState(..."+args+");"
            self.web.run_javascript_in_world(js,WORLD,None,None,None)

        def message(self,manager,result):
            if self.window is None or self.pending is not None:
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
            if verb=="refresh":
                self.error=False
                self.poll(force=True)
                return
            if verb=="start" and self.ready:
                return
            self.error=False
            try:
                self.pending=subprocess.Popen(["systemctl","--user",verb,"freemcp.service"],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                self.pending_verb=verb
            except OSError:
                self.error=True
            self.sync_controls()

        def poll(self,force=False):
            if self.window is None:
                return False
            if self.pending is not None and self.pending.poll() is not None:
                self.error=bool(self.pending.returncode)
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
            if changed or force:
                if online:
                    self.web.load_uri(LOCAL)
                else:
                    self.web.load_html(offline_html(),None)
            else:
                self.sync_controls()
            return True

    return Application().run([])


if __name__=="__main__":
    raise SystemExit(main())
