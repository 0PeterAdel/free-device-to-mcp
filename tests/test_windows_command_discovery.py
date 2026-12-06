import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from prototype import free_device_to_mcp as m

@unittest.skipUnless(os.name=='nt','Windows executable discovery')
class WindowsCommandDiscovery(unittest.TestCase):
    def test_installed_executable_and_no_cwd_search(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fixture-tool.exe';p.touch()
            with patch.dict(os.environ,{'PATH':d}):
                self.assertEqual(Path(m.resolve_windows_executable('fixture-tool')),p)
                self.assertEqual(Path(m.resolve_windows_executable(str(p))),p)
                for bad in ('missing-fixture','../fixture-tool','fixture-tool.cmd'):
                    with self.assertRaises(ValueError):m.resolve_windows_executable(bad)
    def test_environment_keeps_profile_not_tokens(self):
        with patch.dict(os.environ,{'USERPROFILE':'C:\\Fixture','FREEMCP_SECRET_FIXTURE':'secret'}):
            self.assertEqual(m.command_environment()['USERPROFILE'],'C:\\Fixture')
            self.assertNotIn('FREEMCP_SECRET_FIXTURE',m.command_environment())

    def test_explicit_shell_and_python_are_resolved(self):
        self.assertTrue(Path(m.resolve_windows_executable('powershell')).is_file())
        self.assertTrue(Path(m.resolve_windows_executable('cmd')).is_file())
        self.assertTrue(Path(m.resolve_windows_executable('python')).is_file())
