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

from installers.linux import setup_local
from prototype import free_device_to_mcp as runtime
from desktop_app import navigation_target, allowed_action, offline_html, CONTROL_SCRIPT, service_command, startup_state

class SetupTests(unittest.TestCase):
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
        with tempfile.TemporaryDirectory(prefix="freemcp repo with spaces ") as tmp:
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
        self.assertIn("default-src 'none'",page)
        self.assertIn('data:image/png;base64,',page)
        self.assertNotIn('<script',page)
        self.assertNotIn('http://127.0.0.1:8770/',page)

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
