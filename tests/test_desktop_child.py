"""Pipe shutdown is explicit local ownership, not an HTTP lifecycle endpoint."""
import io
import unittest
import start

class DesktopChildTests(unittest.TestCase):
    def test_owner_stop_and_eof(self):
        for text in ('stop\n','', 'other\nstop\n'):
            with self.subTest(text=text):
                self.assertTrue(start.desktop_stop_event(io.StringIO(text)).wait(1))

    def test_pipe_waits_until_stop_or_eof(self):
        import subprocess,sys
        for signal in ('stop\n',None):
            with self.subTest(signal=signal):
                with subprocess.Popen([sys.executable,'-c',
                    "import start,sys; e=start.desktop_stop_event(sys.stdin); print('ready',flush=True); sys.exit(0 if e.wait(8) else 1)"],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
                    self.assertEqual(child.stdout.readline().strip(),'ready')
                    self.assertIsNone(child.poll())
                    if signal:child.stdin.write(signal);child.stdin.flush()
                    child.stdin.close()
                    self.assertEqual(child.wait(timeout=10),0)
