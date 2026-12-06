"""Pipe shutdown is explicit local ownership, not an HTTP lifecycle endpoint."""
import io
import unittest
import start

class DesktopChildTests(unittest.TestCase):
    def test_owner_stop_and_eof(self):
        for text in ('stop\n','', 'other\nstop\n'):
            with self.subTest(text=text):
                self.assertTrue(start.desktop_stop_event(io.StringIO(text)).wait(1))
