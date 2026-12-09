"""Keep the public Pages download in sync with the real installer."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DownloadPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.downloads = []
        self.local = []
        self.videos = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "video":
            self.videos.append(attrs)
        if tag == "a" and "download" in attrs:
            self.downloads.append((attrs.get("href"), attrs["download"]))
        for key in ("src", "href"):
            url = attrs.get(key, "")
            if url and not url.startswith(("https://", "#")):
                self.local.append(urlsplit(url).path)


class DownloadSiteTests(unittest.TestCase):
    def test_download_is_exact_installer(self):
        self.assertEqual((ROOT / "install-linux.sh").read_bytes(),
                         (ROOT / "docs/downloads/install-linux.sh").read_bytes())

    def test_download_link_and_local_assets(self):
        page = DownloadPage()
        page.feed((ROOT / "docs/index.html").read_text(encoding="utf-8"))
        self.assertIn(("downloads/install-linux.sh", "install-linux.sh"), page.downloads)
        for target in page.local:
            self.assertTrue((ROOT / "docs" / target).exists(), target)

    def test_promo_and_windows_download_contract(self):
        page = DownloadPage()
        html = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        page.feed(html)
        self.assertEqual(len(page.videos), 2)
        for attr in ("autoplay", "muted", "loop", "playsinline"):
            self.assertIn(attr, page.videos[0])
        self.assertNotIn("controls", page.videos[0])
        self.assertEqual(page.videos[1].get("id"), "install-video")
        for attr in ("muted", "loop", "playsinline"):
            self.assertIn(attr, page.videos[1])
        self.assertNotIn("autoplay", page.videos[1])
        self.assertNotIn("controls", page.videos[1])
        self.assertIn("images/freemcp-installation.mp4", html)
        self.assertLess(html.index('id="linux-command"'), html.index('id="install-video"'))
        self.assertIn('role="listbox"', html)
        self.assertEqual(html.count('role="option"'), 3)
        self.assertIn('id="arch-picker" hidden', html)
        self.assertIn("images/freemcp-promo-hq.webp", html)
        self.assertEqual(html.count("platform-action"), 3)
        self.assertLess(html.index('<div class="intro">'), html.index('<div class="preview">'))
        self.assertLess(html.index('<div class="steps">'), html.index('<figure class="install-demo">'))
        for rid in ("win-x64", "win-x86", "win-arm64"):
            self.assertIn("releases/download/v0.3.8-preview.1/FreeMCP-Setup-" + rid + ".exe", html)
        self.assertIn('id="windows-download" class="button primary platform-action" href="https://github.com/0PeterAdel/free-device-to-mcp/releases/download/v0.3.8-preview.1/FreeMCP-Setup-win-x64.exe"', html)
        self.assertNotIn("/actions/workflows/windows-packages.yml", html)
        js = (ROOT / "docs/site.js").read_text(encoding="utf-8")
        self.assertIn("releases/download/v0.3.8-preview.1/", js)
        self.assertIn("rids.includes", js)
        self.assertIn("grid-template-rows:subgrid", (ROOT / "docs/site.css").read_text(encoding="utf-8"))
        workflow = (ROOT / ".github/workflows/windows-packages.yml").read_text(encoding="utf-8")
        self.assertIn("needs: package", workflow)
        # Historical automatic publisher remains deliberately frozen.
        self.assertIn("if: false", workflow)
        self.assertIn("gh release create v0.3.4-preview.1", workflow)
        self.assertNotIn("v0.3.4-preview.1", html)
        self.assertNotIn("v0.3.4-preview.1", js)
        self.assertNotIn("v0.3.5-preview.1", html)
        self.assertNotIn("v0.3.5-preview.1", js)
        self.assertNotIn("v0.3.6-preview.1", html)
        self.assertNotIn("v0.3.6-preview.1", js)
        self.assertNotIn("v0.3.7-preview.1", html)
        self.assertNotIn("v0.3.7-preview.1", js)
        self.assertIn("--draft --prerelease", workflow)

    def test_command_matches_docs(self):
        import html
        command = "bash -c 'f=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/0PeterAdel/free-device-to-mcp/main/install-linux.sh -o \"$f\" && bash \"$f\"'"
        self.assertIn(html.escape(command, quote=False), (ROOT / "docs/index.html").read_text(encoding="utf-8"))
        for path in ("README.md", "docs/installation.md"):
            self.assertIn(command, (ROOT / path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
