from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class FoundationTests(unittest.TestCase):
    def test_required_files(self):
        for name in ("README.md", "LICENSE", "CONTRIBUTING.md", "SECURITY.md", "GOVERNANCE.md", "CODE_OF_CONDUCT.md", "ROADMAP.md", "CHANGELOG.md", "docs/installation.md", "docs/clients.md", "docs/validation.md"):
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file())

    def test_compatibility_claims(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("ChatGPT Free and Claude Free are not verified", text)
        self.assertIn("Windows, macOS", text)

if __name__ == "__main__":
    unittest.main()
