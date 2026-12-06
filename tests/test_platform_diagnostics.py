"""Platform discovery unit tests and native fixed-command smoke checks."""
import os
import subprocess
import sys
import tempfile
import unittest

from prototype.platform_diagnostics import build_commands


class DiagnosticTests(unittest.TestCase):
    def test_linux_discovery(self):
        commands = build_commands('linux', '/python', lambda path: path != '/usr/bin/nvidia-smi')
        self.assertEqual(set(commands), {'kernel', 'disk', 'python', 'uptime', 'memory'})
        self.assertEqual(commands['memory'], ['/usr/bin/free', '-m'])
        self.assertEqual(commands['uptime'], ['/usr/bin/uptime', '-p'])

    def test_linux_nvidia_discovery(self):
        expected_gpu = [
            '/usr/bin/nvidia-smi',
            '--query-gpu=name,temperature.gpu,memory.total,memory.used,utilization.gpu,driver_version',
            '--format=csv,noheader',
        ]
        checked = []

        def only_supported_nvidia(path):
            checked.append(path)
            return path == '/usr/bin/nvidia-smi'

        only_gpu = build_commands('linux', '/python', only_supported_nvidia)
        self.assertIn('/usr/bin/nvidia-smi', checked)
        self.assertEqual(set(only_gpu), {'kernel', 'disk', 'python', 'gpu'})
        self.assertEqual(only_gpu['gpu'], expected_gpu)

        all_linux = build_commands('linux', '/python', lambda path: True)
        self.assertEqual(set(all_linux), {'kernel', 'disk', 'python', 'uptime', 'memory', 'gpu'})
        self.assertEqual(all_linux['gpu'], expected_gpu)

        unsupported_path = build_commands('linux', '/python', lambda path: path == '/usr/local/bin/nvidia-smi')
        self.assertEqual(set(unsupported_path), {'kernel', 'disk', 'python'})
        self.assertNotIn('gpu', unsupported_path)

    def test_mac_discovery(self):
        commands = build_commands('darwin', '/python', lambda path: True)
        self.assertEqual(commands['memory'], ['/usr/sbin/sysctl', 'hw.memsize'])
        self.assertEqual(commands['uptime'], ['/usr/bin/uptime'])
        self.assertNotIn('gpu', commands)

    def test_windows_discovery(self):
        commands = build_commands('win32', 'C:/Python/python.exe', lambda path: False)
        self.assertEqual(set(commands), {'kernel', 'disk', 'python', 'uptime', 'memory'})
        self.assertIn('GlobalMemoryStatusEx', commands['memory'][-1])
        self.assertIn('GetTickCount64', commands['uptime'][-1])
        self.assertEqual(commands['memory'][:3], ['C:/Python/python.exe', '-I', '-c'])
        self.assertNotIn('gpu', build_commands('win32', 'C:/Python/python.exe', lambda path: True))

    def test_unknown_platform_and_fresh_map(self):
        first = build_commands('unknown', '/python', lambda path: True)
        first['kernel'].append('changed')
        second = build_commands('unknown', '/python', lambda path: True)
        self.assertEqual(set(second), {'kernel', 'disk', 'python'})
        self.assertNotIn('changed', second['kernel'])

    def test_native_fixed_diagnostics(self):
        commands = build_commands()
        if sys.platform in ('win32', 'darwin') or sys.platform.startswith('linux'):
            self.assertIn('memory', commands)
            self.assertIn('uptime', commands)
        env = {k: v for k, v in os.environ.items() if k in ('SYSTEMROOT', 'WINDIR', 'PATH', 'LANG', 'LC_ALL')}
        with tempfile.TemporaryDirectory() as tmp:
            for name, argv in commands.items():
                if name == 'gpu':
                    continue  # optional hardware; presence does not establish a functioning driver
                with self.subTest(command=name):
                    result = subprocess.run(argv, cwd=tmp, env=env, shell=False, capture_output=True, text=True, errors='replace', timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(result.stdout.strip())
                    if sys.platform == 'win32' and name == 'memory':
                        self.assertIn('total_bytes=', result.stdout)
                        self.assertIn('available_bytes=', result.stdout)
                    if sys.platform == 'win32' and name == 'uptime':
                        self.assertIn('uptime_seconds=', result.stdout)
