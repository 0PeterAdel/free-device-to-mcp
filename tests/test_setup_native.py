import hashlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
import zipfile

from installers.linux import setup_local
from prototype import free_device_to_mcp as runtime
from desktop_app import navigation_target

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
