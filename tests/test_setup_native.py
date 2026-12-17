import hashlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from installers.linux import install_launcher, setup_local
from prototype import free_device_to_mcp as runtime
from desktop_app import (
    navigation_target,
    allowed_action,
    offline_html,
    CONTROL_SCRIPT,
    service_command,
    startup_state,
    service_state,
    classify_service_failure,
    service_failure_detail,
)

class SetupTests(unittest.TestCase):
    def test_configuration_screen_clears_only_interactive_terminal(self):
        import contextlib
        for terminal, stdin, term, clear in (
            (True, True, "xterm-256color", True),
            (True, True, "dumb", False),
            (False, True, "xterm-256color", False),
            (True, False, "xterm-256color", False),
        ):
            output = io.StringIO()
            with self.subTest(terminal=terminal, stdin=stdin, term=term), \
                 contextlib.redirect_stdout(output), \
                 patch.object(output, "isatty", return_value=terminal), \
                 patch.object(setup_local.sys.stdin, "isatty", return_value=stdin), \
                 patch.dict(os.environ, {"TERM": term, "NO_COLOR": "1"}):
                setup_local.configuration_screen()
            value = output.getvalue()
            self.assertEqual("\033[2J\033[H" in value, clear)
            self.assertNotIn("\033[3J", value)
            self.assertNotIn("\033[92m", value)
            self.assertIn("FreeMCP  |  ngrok configuration", value)
            self.assertIn("Your computer is ready.", value)

    def test_plain_setup_status_is_readable_without_color(self):
        import contextlib
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            setup_local.say("ready", "success")
            setup_local.say("icon unavailable", "warning")
            setup_local.say("failed", "error")
        self.assertEqual(output.getvalue(), "[OK] ready\n[!] icon unavailable\n[ERROR] failed\n")

    def test_ngrok_token_and_full_command(self):
        token = "fixture_123-456"
        for value in (token, "ngrok config add-authtoken " + token,
                      'ngrok config add-authtoken "' + token + '"'):
            self.assertEqual(setup_local.extract_authtoken(value), token)
        for value in ("", "--help", "ngrok config add-authtoken",
                      "ngrok config add-authtoken fixture; whoami",
                      "ngrok config add-authtoken fixture --config other"):
            with self.assertRaises(ValueError):
                setup_local.extract_authtoken(value)

    def test_bare_ngrok_hostname_normalized(self):
        self.assertEqual(setup_local.start.ngrok_origin("fixture.ngrok-free.dev"),
                         "https://fixture.ngrok-free.dev")
        for value in ("http://fixture.ngrok-free.dev", "evil.invalid", "fixture.ngrok-free.dev/mcp"):
            with self.assertRaises(ValueError):
                setup_local.start.ngrok_origin(value)

    def test_setup_opens_fixed_dashboard_urls(self):
        with patch.dict(os.environ, {"DISPLAY": ":1"}), patch.object(setup_local.shutil, "which", return_value=None), patch.object(setup_local.webbrowser, "open") as browser:
            setup_local.open_setup_page(setup_local.TOKEN_PAGE)
            browser.assert_called_once_with("https://dashboard.ngrok.com/get-started/your-authtoken", new=2)
        self.assertEqual(navigation_target("https://gemini.google.com/devmode"), "external")
        self.assertEqual(navigation_target("https://claude.ai/"), "external")
        self.assertEqual(navigation_target("https://claude.ai.evil.invalid/"), "block")
        self.assertEqual(navigation_target("https://gemini.google.com.evil.invalid/devmode"), "block")



    def test_share_localhost_domain_input(self):
        origin = "https://fixture.ngrok-free.dev"
        self.assertEqual(setup_local.DOMAIN_PAGE, "https://dashboard.ngrok.com/get-started/share-localhost")
        for value in (origin, "fixture.ngrok-free.dev", "ngrok http --url=" + origin + " 80",
                      "ngrok http 80 --url " + origin):
            self.assertEqual(setup_local.extract_domain(value), origin)
        for value in ("ngrok http 80", "ngrok http --url=" + origin + " 80 --inspect=true",
                      "ngrok http --url=https://evil.invalid 80",
                      "ngrok http --url=" + origin + " 80; whoami",
                      "http://fixture.ngrok-free.dev", "https://fixture.ngrok-free.dev/mcp"):
            with self.assertRaises(ValueError):
                setup_local.extract_domain(value)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux terminal")
    def test_guided_prompt_idle_manual_and_fast_paste(self):
        import contextlib
        import select
        import termios
        import tty
        from unittest.mock import MagicMock

        for data, ready, count, hidden, expected in (
            (b"fixture_token\n", True, 0, True, "fixture_token"),
            (b"fixture_token\n", False, 1, True, "fixture_token"),
            (b"o\nfixture_token\n", True, 1, True, "fixture_token"),
            (b"\nfixture_token\n", True, 1, True, "fixture_token"),
            (b"\x1b[200~fixture_token\x1b[201~\n", True, 0, True, "fixture_token"),
            (b"fixtureX\x7f\n", True, 0, False, "fixture"),
        ):
            with self.subTest(data=data, ready=ready):
                stream = MagicMock()
                stream.fileno.return_value = 42
                output = io.StringIO()
                settings = [1, 2, 3]
                with patch.object(setup_local.sys, "stdin", stream), \
                     contextlib.redirect_stdout(output), \
                     patch.object(termios, "tcgetattr", return_value=settings), \
                     patch.object(termios, "tcsetattr") as restore, \
                     patch.object(tty, "setcbreak"), \
                     patch.object(select, "select", return_value=([42] if ready else [], [], [])) as wait, \
                     patch.object(setup_local.os, "read", side_effect=[bytes([b]) for b in data]), \
                     patch.object(setup_local, "open_setup_page") as browser:
                    self.assertEqual(setup_local.guided_input("Paste", setup_local.TOKEN_PAGE, hidden=hidden), expected)
                    wait.assert_called_once_with([42], [], [], 5.0)
                    self.assertEqual(browser.call_count, count)
                    restore.assert_called_once_with(42, termios.TCSADRAIN, settings)
                    if hidden:
                        self.assertNotIn(expected, output.getvalue())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux terminal")
    def test_guided_prompt_restores_terminal_on_cancel(self):
        import contextlib
        import select
        import termios
        import tty
        from unittest.mock import MagicMock
        stream = MagicMock()
        stream.fileno.return_value = 42
        settings = [1, 2, 3]
        with patch.object(setup_local.sys, "stdin", stream), \
             contextlib.redirect_stdout(io.StringIO()), \
             patch.object(termios, "tcgetattr", return_value=settings), \
             patch.object(termios, "tcsetattr") as restore, \
             patch.object(tty, "setcbreak"), \
             patch.object(select, "select", return_value=([42], [], [])), \
             patch.object(setup_local.os, "read", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                setup_local.guided_input("Paste", setup_local.TOKEN_PAGE, hidden=True)
            restore.assert_called_once_with(42, termios.TCSADRAIN, settings)

    def test_guided_setup_retries_and_keeps_tokens_private(self):
        import contextlib
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
             patch.object(setup_local, "guided_input", side_effect=["invalid ; command", "fixture_token", "fixture_token2"]), \
             patch.object(setup_local.subprocess, "run", side_effect=[
                 subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0)]) as run:
            setup_local.configure_ngrok("/fixture/ngrok", fresh=True)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0], ["/fixture/ngrok", "config", "add-authtoken", "fixture_token2"])
        self.assertNotIn("fixture_token", output.getvalue())
        with patch.object(setup_local, "guided_input", side_effect=["not-a-domain", "fixture.ngrok-free.dev"]):
            self.assertEqual(setup_local.choose_domain(None), "https://fixture.ngrok-free.dev")


    def test_pinned_archive_validation(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("ngrok",b"fixture")
        raw=buf.getvalue()
        self.assertEqual(setup_local.verified_binary(raw,hashlib.sha256(raw).hexdigest()),b"fixture")
        with self.assertRaises(ValueError):
            setup_local.verified_binary(raw,"0"*64)

    @unittest.skipUnless(os.name == 'posix', 'systemd unit uses POSIX paths')
    def test_user_service_fixed_command(self):
        text=setup_local.service_text(Path("/home/test/project with spaces"),"/usr/bin/python3","/usr/bin/ngrok")
        self.assertIn('ExecStart="/usr/bin/python3" "/home/test/project with spaces/start.py" --no-app',text)
        self.assertNotIn("WorkingDirectory=",text)
        self.assertIn("KillMode=control-group",text)
        self.assertIn("Restart=no",text)
        self.assertNotIn("sudo",text)

    def test_managed_file_protects_user_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"file"
            path.write_text("user data")
            with self.assertRaises(FileExistsError):
                setup_local.write_managed(path,setup_local.MARK+"\n")
            self.assertEqual(path.read_text(),"user data")
            path.unlink()
            setup_local.write_managed(path,setup_local.MARK+"\n")
            setup_local.write_managed(path,setup_local.MARK+"\nupdated")
            self.assertIn("updated",path.read_text())

    def test_uninstall_removes_managed_artifacts_and_keeps_user_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            binary=root/".local/bin/freemcp"
            unit=root/".config/systemd/user/freemcp.service"
            data=root/".local/share"
            setup_local.write_managed(binary,"#!/bin/sh\n"+setup_local.MARK+"\nexit 0\n",0o700)
            setup_local.write_managed(unit,setup_local.MARK+"\n[Unit]\n")
            install_launcher.install(data,str(binary))
            retained=root/".config/free-device-to-mcp/launcher.json"
            retained.parent.mkdir(parents=True)
            retained.write_text('{"synthetic":true}\n',encoding="utf-8")
            with patch.object(setup_local,"BIN",binary), \
                 patch.object(setup_local,"UNIT",unit), \
                 patch.dict(os.environ,{"XDG_DATA_HOME":str(data)}), \
                 patch.object(setup_local,"ask",return_value=True), \
                 patch.object(setup_local,"check") as check, \
                 patch.object(setup_local.subprocess,"run") as run:
                self.assertEqual(setup_local.uninstall(),0)
            run.assert_called_once_with(["systemctl","--user","disable","--now","freemcp.service"],check=False)
            check.assert_called_once_with(["systemctl","--user","daemon-reload"])
            self.assertFalse(binary.exists())
            self.assertFalse(unit.exists())
            entry,icon=install_launcher.paths(data)
            self.assertFalse(entry.exists())
            self.assertFalse(icon.exists())
            self.assertTrue(retained.exists())

    def test_uninstall_refuses_unmanaged_command_or_unit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            binary=root/".local/bin/freemcp"
            unit=root/".config/systemd/user/freemcp.service"
            binary.parent.mkdir(parents=True)
            binary.write_text("user data",encoding="utf-8")
            unit.parent.mkdir(parents=True)
            unit.write_text("[Unit]\n",encoding="utf-8")
            with patch.object(setup_local,"BIN",binary), \
                 patch.object(setup_local,"UNIT",unit), \
                 patch.object(setup_local,"ask",return_value=True), \
                 patch.object(setup_local,"check") as check, \
                 patch.object(setup_local.subprocess,"run") as run:
                self.assertEqual(setup_local.uninstall(),1)
            run.assert_not_called()
            check.assert_not_called()
            self.assertTrue(binary.exists())
            self.assertTrue(unit.exists())

    def test_navigation_boundary(self):
        self.assertEqual(navigation_target("http://127.0.0.1:8770/"),"local")
        self.assertEqual(navigation_target("https://chatgpt.com/plugins"),"external")
        for uri in ("file:///etc/passwd","http://127.0.0.1:8769/","https://evil.invalid","http://127.0.0.1:8770/state"):
            self.assertEqual(navigation_target(uri),"block")

    def test_glass_theme_assets(self):
        self.assertIn("Glass Light",runtime.DASHBOARD_HTML)
        self.assertIn("--ice-surface",runtime.DASHBOARD_CSS)
        self.assertIn("--terminal:#101116",runtime.DASHBOARD_CSS)
        self.assertIn("--terminal:#edf4fb",runtime.DASHBOARD_CSS)

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("systemd-analyze"), "real systemd parser required")
    def test_generated_unit_passes_systemd_parser(self):
        with tempfile.TemporaryDirectory(prefix="freemcp repo with spaces ") as tmp, \
                patch.dict(os.environ, {"XDG_RUNTIME_DIR": tmp}):
            root=Path(tmp)
            (root/"start.py").write_text("# fixture\n",encoding="utf-8")
            unit=setup_local.service_text(root,sys.executable,"/usr/bin/ngrok")
            setup_local.verify_unit(unit)
            # Reproduce the reported broken directive using a real parser.
            invalid=unit.replace("[Service]\n","[Service]\nWorkingDirectory=\""+str(root)+"\"\n")
            with self.assertRaises(subprocess.CalledProcessError):
                setup_local.verify_unit(invalid)

    def test_integrated_controls_boundary(self):
        for verb in ('start','stop','refresh'):
            self.assertTrue(allowed_action('http://127.0.0.1:8770/',verb,False))
            self.assertTrue(allowed_action('about:blank',verb,True))
            self.assertFalse(allowed_action('about:blank',verb,False))
            self.assertFalse(allowed_action('https://foreign.invalid',verb,False))
        for verb in ('restart','sudo','shell','start; whoami',None,{}):
            self.assertFalse(allowed_action('http://127.0.0.1:8770/',verb,False))
        self.assertIn('event.isTrusted',CONTROL_SCRIPT)
        self.assertIn("header.prepend(group)",CONTROL_SCRIPT)
        self.assertIn('.desktop-service-controls',runtime.DASHBOARD_CSS)

    def test_offline_header_matches_dashboard(self):
        page=offline_html()
        self.assertIn('class="header-controls"',page)
        self.assertIn('Bridge offline',page)
        self.assertIn('id="desktop-offline-error"',page)
        self.assertIn('role="alert"',page)
        self.assertIn("default-src 'none'",page)
        self.assertIn('data:image/png;base64,',page)
        self.assertNotIn('<script',page)
        self.assertNotIn('http://127.0.0.1:8770/',page)

    def test_service_state_and_sanitized_failure_classification(self):
        inv="a"*32
        stdout=(
            "ActiveState=failed\n"
            "Result=exit-code\n"
            "ExecMainStatus=1\n"
            f"InvocationID={inv}\n"
        )
        with patch('desktop_app.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout=stdout)) as run:
            self.assertEqual(service_state(),{"state":"failed","result":"exit-code","status":"1","invocation":inv})
            self.assertEqual(
                run.call_args.args[0],
                ["systemctl","--user","show","--no-pager",
                 "--property=ActiveState,Result,ExecMainStatus,InvocationID","freemcp.service"],
            )
        with patch('desktop_app.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout="ActiveState=failed\nInvocationID=not-valid\n")):
            self.assertEqual(service_state()["invocation"],"")
        with patch('desktop_app.subprocess.run',return_value=subprocess.CompletedProcess([],1,stdout="")):
            self.assertIsNone(service_state())

        # Never echo private domains, secrets, or arbitrary log lines.
        raw=(
            "Launch failed: Existing ngrok agent does not forward that hostname to 127.0.0.1:8769. "
            "Check your existing tunnel; it will not be stopped or changed.\n"
            "secret-origin=https://private-fixture.ngrok-free.dev\n"
        )
        summary=classify_service_failure(raw)
        self.assertIn("Another ngrok agent is running",summary)
        self.assertNotIn("private-fixture",summary)
        self.assertIn("ERR_NGROK_121",classify_service_failure("ERR_NGROK_121 agent outdated"))
        self.assertIn("too old",classify_service_failure("ERR_NGROK_121 agent outdated"))
        self.assertIn("freemcp logs",classify_service_failure("unrelated private line https://secret.invalid"))
        self.assertNotIn("secret.invalid",classify_service_failure("unrelated private line https://secret.invalid"))

        with patch('desktop_app.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout=raw)) as run:
            self.assertIn("Another ngrok agent is running",service_failure_detail(inv))
            self.assertEqual(
                run.call_args.args[0],
                ["journalctl","--user","-u","freemcp.service","_SYSTEMD_INVOCATION_ID="+inv,"-n","40","--no-pager","-o","cat"],
            )
        with patch('desktop_app.subprocess.run') as run:
            self.assertIn("freemcp logs",service_failure_detail("bad;id"))
            run.assert_not_called()
        self.assertIn("offlineError.textContent=text",CONTROL_SCRIPT)
        self.assertNotIn("innerHTML",CONTROL_SCRIPT)

    def test_startup_fixed_command_and_opt_in(self):
        self.assertEqual(service_command('enable-startup'),['systemctl','--user','enable','freemcp.service'])
        self.assertEqual(service_command('disable-startup'),['systemctl','--user','disable','freemcp.service'])
        for verb in ('enable-startup','disable-startup'):
            self.assertTrue(allowed_action('about:blank',verb,True))
            self.assertTrue(allowed_action('http://127.0.0.1:8770/',verb,False))
            self.assertFalse(allowed_action('https://foreign.invalid',verb,False))
        for verb in ('enable','enable --now','sudo','refresh'):
            with self.assertRaises(ValueError): service_command(verb)
        for output,want in [('enabled\n',True),('disabled\n',False),('masked\n',None),('',None)]:
            with patch('desktop_app.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout=output)) as run:
                self.assertIs(startup_state(),want)
                self.assertEqual(run.call_args.args[0],['systemctl','--user','is-enabled','freemcp.service'])

    def test_settings_modal_and_single_scroll_surface(self):
        self.assertIn('<dialog id="session-editor"',runtime.DASHBOARD_HTML)
        self.assertIn('id="full-choice"',runtime.DASHBOARD_HTML)
        self.assertIn('id="desktop-startup-slot"',runtime.DASHBOARD_HTML)
        self.assertIn('sessionEditor.showModal()',runtime.DASHBOARD_JS)
        self.assertIn("e.target===sessionEditor",runtime.DASHBOARD_JS)
        self.assertIn('row.dataset.eventKey',runtime.DASHBOARD_JS)
        self.assertIn('.terminal #events pre.terminal-output{max-height:none;height:auto;overflow:visible',runtime.DASHBOARD_CSS)
        self.assertIn('dialog.showModal()',CONTROL_SCRIPT)

    @unittest.skipUnless(shutil.which('node'),'Node.js required for JavaScript syntax check')
    def test_dashboard_and_native_javascript_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name,source in [('dashboard.js',runtime.DASHBOARD_JS),('native.js',CONTROL_SCRIPT)]:
                path=Path(tmp)/name;path.write_text(source,encoding='utf-8')
                subprocess.run([shutil.which('node'),'--check',str(path)],check=True,capture_output=True)

    def test_glass_selects_preserve_native_values_and_change_events(self):
        for name in ('theme','full-choice','session-choice','client','filter'):
            self.assertIn('<select id="'+name+'">',runtime.DASHBOARD_HTML)
        js=runtime.DASHBOARD_JS
        css=runtime.DASHBOARD_CSS
        self.assertIn("select.after(wrap);sync();select.hidden=true",js)
        self.assertIn("select.dispatchEvent(new Event('change',{bubbles:true}))",js)
        self.assertIn("list.setAttribute('role','listbox')",js)
        self.assertIn("row.setAttribute('role','option')",js)
        self.assertIn("aria-activedescendant",js)
        self.assertIn("key==='Escape'",js)
        self.assertIn("key==='ArrowDown'||key==='ArrowUp'",js)
        self.assertIn("if(dialog){new MutationObserver",js)
        self.assertIn(".glass-select-trigger",css)
        self.assertIn(".glass-select-list",css)
        self.assertIn("background:var(--glass-button,var(--inset))",css)
        self.assertIn(".glass-select-option[aria-selected=true]",css)

    def test_home_and_settings_tab_structure(self):
        from html.parser import HTMLParser
        class Layout(HTMLParser):
            def __init__(self):
                super().__init__();self.stack=[];self.nodes={}
            def handle_starttag(self,tag,attrs):
                attrs=dict(attrs)
                if 'id' in attrs:
                    assert attrs['id'] not in self.nodes,attrs['id']
                    self.nodes[attrs['id']]=(attrs,[x[1].get('id') for x in self.stack])
                if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:
                    self.stack.append((tag,attrs))
            def handle_endtag(self,tag):
                for i in range(len(self.stack)-1,-1,-1):
                    if self.stack[i][0]==tag:
                        del self.stack[i:];break
        page=Layout();page.feed(runtime.DASHBOARD_HTML)
        expected={
            'general':('theme','desktop-startup-slot','history-toggle'),
            'access':('full-choice','session-choice'),
            'files':('scope-workspace','scope-title','scope-description','scope-grant','file-duration-pref','file-size-pref','save-device-limits','share-input','scope-list'),
            'screen':('screen-output','screen-region','screen-session','screen-consent-summary','screen-select','screen-decline','screen-grant','screen-revoke','screen-duration-pref','screen-size-pref','save-screen-limits'),
            'workspaces':('workspace-list',)
        }
        self.assertNotIn('scope-root',page.nodes)
        for tab,controls in expected.items():
            button=page.nodes['tab-'+tab][0]
            panel=page.nodes['settings-'+tab][0]
            self.assertEqual(button['aria-controls'],'settings-'+tab)
            self.assertEqual(panel['aria-labelledby'],'tab-'+tab)
            self.assertEqual(button['aria-selected'],str(tab=='general').lower())
            self.assertEqual('hidden' in panel,tab!='general')
            for control in controls:
                self.assertIn('settings-'+tab,page.nodes[control][1])
                self.assertIn('session-editor',page.nodes[control][1])
        for control in ('auth','remaining','calls','review-mode','full-mode','jobs','events','connect-more','home-screen-revoke','home-file-status'):
            self.assertNotIn('session-editor',page.nodes[control][1])
        self.assertIn('hidden',page.nodes['approvals'][0])
        self.assertIn("el('approvals').hidden=pending.length===0",runtime.DASHBOARD_JS)
        self.assertIn("el('home-screen-revoke').onclick=()=>change('/screen-revoke',{})",runtime.DASHBOARD_JS)
        self.assertIn("savePrefs(['fileMinutes','fileMiB']",runtime.DASHBOARD_JS)
        self.assertIn("savePrefs(['screenMinutes','screenMiB']",runtime.DASHBOARD_JS)
        self.assertIn(".settings-tab-body{flex:1;overflow-y:auto",runtime.DASHBOARD_CSS)

    @unittest.skipUnless(shutil.which('node'),'Node.js required for tab interaction test')
    def test_tab_navigation_and_focus_contract(self):
        js=runtime.DASHBOARD_JS
        start=js.index("(()=>{\n const tabs=Array.from(sessionEditor.querySelectorAll")
        end=js.index("\n})();",start)+len("\n})();")
        harness=r"""
const assert=require('node:assert/strict');
const ids=['general','access','files','screen','workspaces'];
let focused='',opened=false;
function element(id){return {id,hidden:false,tabIndex:-1,isConnected:true,attrs:{},listeners:{},
 setAttribute(k,v){this.attrs[k]=v;},getAttribute(k){return this.attrs[k];},
 addEventListener(k,fn){this.listeners[k]=fn;},focus(){focused=id;document.activeElement=this;}};}
const map=Object.fromEntries(ids.flatMap(id=>[['tab-'+id,element('tab-'+id)],['settings-'+id,element('settings-'+id)]]));
const tabs=ids.map(id=>map['tab-'+id]);
tabs.forEach(t=>t.attrs['aria-controls']='settings-'+t.id.slice(4));
const body={scrollTop:99};
const sessionEditor=element('dialog');
sessionEditor.querySelectorAll=()=>tabs;sessionEditor.querySelector=()=>body;
Object.defineProperty(sessionEditor,'open',{get:()=>opened});
const sessionSettings=element('settings-button');
sessionSettings.onclick=()=>{opened=true;};
const quick=element('quick-screen');quick.dataset={settingsTab:'screen'};
const outside=element('outside-input');
const document={querySelectorAll:()=>[quick],body:element('body'),activeElement:null};
sessionEditor.contains=target=>tabs.includes(target);
const el=id=>map[id];
"""
        assertions=r"""
assert.equal(map['settings-general'].hidden,false);
assert.equal(map['settings-files'].hidden,true);
sessionSettings.onclick();
tabs[0].listeners.keydown({key:'End',preventDefault(){}});
assert.equal(focused,'tab-workspaces');
assert.equal(map['settings-workspaces'].hidden,false);
assert.equal(map['settings-general'].hidden,true);
assert.equal(tabs[4].tabIndex,0);
assert.equal(body.scrollTop,0);
tabs[4].listeners.keydown({key:'ArrowRight',preventDefault(){}});
assert.equal(map['settings-general'].hidden,false);
quick.listeners.click();
assert.equal(map['settings-screen'].hidden,false);
assert.equal(focused,'tab-screen');
// Native close is delivered only after the open attribute is removed.
opened=false;
sessionEditor.listeners.close();
assert.equal(focused,'quick-screen');
// A late close event must preserve a newly focused field.
sessionSettings.onclick();
opened=false;
outside.focus();
sessionEditor.listeners.close();
assert.equal(focused,'outside-input');
// A stale close event must also leave a reopened dialog alone.
sessionSettings.onclick();
tabs[0].focus();
sessionEditor.listeners.close();
assert.equal(focused,'tab-general');
opened=false;
sessionEditor.listeners.close();
assert.equal(focused,'settings-button');
"""
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'tab-test.js';path.write_text(harness+js[start:end]+assertions,encoding='utf-8')
            result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
