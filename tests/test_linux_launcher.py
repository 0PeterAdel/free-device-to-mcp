import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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

    def test_background_action_upgrades_existing_native_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, _ = launcher.paths(root)
            command = "/home/test/.local/bin/freemcp"
            entry.parent.mkdir(parents=True)
            entry.write_text(launcher.native_entry(command, actions=False), encoding="utf-8")
            launcher.install(root, command)
            text = entry.read_text(encoding="utf-8")
            self.assertIn("Actions=BackgroundControls;\n", text)
            self.assertIn('[Desktop Action BackgroundControls]', text)
            self.assertIn('Exec="' + command + '" background', text)
            launcher.uninstall(root, command)
            self.assertFalse(entry.exists())

    def test_optional_icon_permission_failure_preserves_desktop_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, icon = launcher.paths(root)
            real_write = launcher.write_asset

            def restricted(path, content, accepted):
                if path == icon:
                    raise PermissionError(13, "Permission denied", str(icon.parent))
                return real_write(path, content, accepted)

            with patch.object(launcher, "write_asset", side_effect=restricted):
                warning = launcher.install(root, "/home/test/.local/bin/freemcp", optional_icon=True)
                self.assertIn("Permission denied", warning)
                self.assertTrue(entry.is_file())
                self.assertFalse(icon.exists())
                with self.assertRaises(PermissionError):
                    launcher.install(root, "/home/test/.local/bin/freemcp")
            self.assertIsNone(launcher.install(root, "/home/test/.local/bin/freemcp", optional_icon=True))
            self.assertTrue(icon.is_file())

    def test_optional_icon_does_not_hide_desktop_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(launcher, "write_asset", side_effect=PermissionError("entry denied")):
                with self.assertRaises(PermissionError):
                    launcher.install(root, optional_icon=True)

    def test_optional_icon_preserves_custom_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, icon = launcher.paths(root)
            icon.parent.mkdir(parents=True)
            icon.write_text("custom", encoding="utf-8")
            self.assertIn("Refusing to overwrite", launcher.install(root, optional_icon=True))
            self.assertEqual(icon.read_text(encoding="utf-8"), "custom")

    def test_native_icon_is_bundled_and_legacy_entry_can_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, icon = launcher.paths(root)
            command = "/home/test/.local/bin/freemcp"
            entry.parent.mkdir(parents=True)
            entry.write_text(launcher.native_entry(command, legacy=True), encoding="utf-8")
            self.assertTrue(launcher.ICON_PATH.is_file())
            self.assertIn("<svg", launcher.ICON_PATH.read_text(encoding="utf-8"))
            real_write = launcher.write_asset

            def restricted(path, content, accepted):
                if path == icon:
                    raise PermissionError(13, "Permission denied", str(icon.parent))
                return real_write(path, content, accepted)

            with patch.object(launcher, "write_asset", side_effect=restricted):
                self.assertIn("Permission denied", launcher.install(root, command, optional_icon=True))
            self.assertFalse(icon.exists())
            self.assertIn("Icon=" + str(launcher.ICON_PATH).replace("\\", "\\\\") + "\n", entry.read_text(encoding="utf-8"))
            self.assertIn("StartupWMClass=io.github.freemcp.desktop", entry.read_text(encoding="utf-8"))
            launcher.uninstall(root, command)
            self.assertFalse(entry.exists())
            self.assertTrue(launcher.ICON_PATH.is_file())
