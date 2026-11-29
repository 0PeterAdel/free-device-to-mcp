import importlib.util
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "installers/linux/install_launcher.py"
SPEC = importlib.util.spec_from_file_location("launcher", SOURCE)
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)

class LauncherTests(unittest.TestCase):
    def test_install_and_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            launcher.install(root)
            entry, icon = launcher.paths(root)
            self.assertIn("Name=Free Device to MCP", entry.read_text(encoding="utf-8"))
            self.assertIn("Exec=xdg-open http://127.0.0.1:8770/", entry.read_text(encoding="utf-8"))
            self.assertIn("<svg", icon.read_text(encoding="utf-8"))
            launcher.install(root)
            launcher.uninstall(root)
            self.assertFalse(entry.exists())
            self.assertFalse(icon.exists())
            launcher.uninstall(root)

    def test_preserve_custom_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, _ = launcher.paths(root)
            entry.parent.mkdir(parents=True)
            entry.write_text("custom", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                launcher.install(root)
            launcher.uninstall(root)
            self.assertEqual(entry.read_text(encoding="utf-8"), "custom")

    def test_native_entry_migrates_original_shortcut(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            launcher.install(root)
            launcher.install(root, "/home/test/.local/bin/freemcp")
            entry, _ = launcher.paths(root)
            self.assertIn('Exec="/home/test/.local/bin/freemcp" app',entry.read_text())
            launcher.uninstall(root,"/home/test/.local/bin/freemcp")
            self.assertFalse(entry.exists())
