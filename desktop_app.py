#!/usr/bin/env python3
"""Native GTK3 window hosting the local dashboard; no external browser shell."""
import http.client
import subprocess
import sys

LOCAL="http://127.0.0.1:8770/"
ALLOWED_EXTERNAL="https://chatgpt.com/plugins"


def navigation_target(uri):
    if uri==LOCAL:
        return "local"
    if uri==ALLOWED_EXTERNAL:
        return "external"
    return "block"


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
            self.ready=False
            self.pending=None
            self.poll_id=None

        def do_activate(self):
            if self.window is not None:
                self.window.present()
                return
            self.window=Gtk.ApplicationWindow(application=self,title="Free Device to MCP")
            self.window.set_default_size(620,760)
            self.window.set_icon_name("free-device-to-mcp")
            self.window.connect("destroy",self.destroyed)
            header=Gtk.HeaderBar(show_close_button=True,title="Free Device to MCP")
            self.window.set_titlebar(header)
            self.start=Gtk.Button(label="Start")
            self.stop=Gtk.Button(label="Stop")
            self.refresh=Gtk.Button(label="Refresh")
            header.pack_start(self.start);header.pack_start(self.stop);header.pack_end(self.refresh)
            self.start.connect("clicked",lambda *_:self.action("start"))
            self.stop.connect("clicked",lambda *_:self.action("stop"))
            self.refresh.connect("clicked",lambda *_:self.poll(force=True))
            self.stack=Gtk.Stack()
            offline=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
            offline.set_valign(Gtk.Align.CENTER);offline.set_halign(Gtk.Align.CENTER)
            self.message=Gtk.Label(label="Bridge offline. Press Start to connect.")
            self.message.set_line_wrap(True);self.message.set_max_width_chars(44)
            offline.pack_start(self.message,False,False,0)
            self.stack.add_named(offline,"offline")
            self.web=WebKit2.WebView()
            settings=self.web.get_settings()
            settings.set_enable_developer_extras(False)
            self.web.connect("decide-policy",self.policy)
            self.web.connect("permission-request",lambda view,request: (request.deny(),True)[1])
            self.stack.add_named(self.web,"dashboard")
            self.window.add(self.stack)
            self.window.show_all()
            self.stack.set_visible_child_name("offline")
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
            if target=="local" and kind==WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
                decision.use()
            else:
                decision.ignore()
                if target=="external" and action.get_navigation_type()==WebKit2.NavigationType.LINK_CLICKED:
                    webbrowser.open(uri)
            return True

        def action(self,verb):
            if self.pending is None:
                self.pending=subprocess.Popen(["systemctl","--user",verb,"freemcp.service"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                self.message.set_text("Service "+verb+" requested…")
                self.start.set_sensitive(False);self.stop.set_sensitive(False)

        def poll(self,force=False):
            if self.window is None:
                return False
            if self.pending is not None and self.pending.poll() is not None:
                if self.pending.returncode:
                    self.message.set_text("Service action failed. Check freemcp logs.")
                self.pending=None
            conn=http.client.HTTPConnection("127.0.0.1",8770,timeout=.35)
            online=False
            try:
                conn.request("GET","/")
                r=conn.getresponse()
                online=r.status==200 and "text/html" in r.getheader("Content-Type","")
            except (OSError,http.client.HTTPException):
                pass
            finally:
                conn.close()
            if online:
                if not self.ready or force:
                    self.web.load_uri(LOCAL)
                self.stack.set_visible_child_name("dashboard")
            else:
                if self.ready:
                    self.web.stop_loading()
                    self.message.set_text("Bridge offline. Press Start to connect.")
                self.stack.set_visible_child_name("offline")
            self.ready=online
            self.start.set_sensitive(self.pending is None and not online)
            self.stop.set_sensitive(self.pending is None)
            return True

    return Application().run([])


if __name__=="__main__":
    raise SystemExit(main())
