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
        self.assertEqual(len(page.videos), 1)
        for attr in ("autoplay", "muted", "loop", "playsinline"):
            self.assertIn(attr, page.videos[0])
        self.assertNotIn("controls", page.videos[0])
        self.assertIn("images/freemcp-promo-hq.webp", html)
        self.assertIn('id="windows-direct" hidden', html)
        self.assertNotIn("/actions/workflows/windows-packages.yml", html)
        js = (ROOT / "docs/site.js").read_text(encoding="utf-8")
        self.assertIn("releases/tags/v0.3.4-preview.1", js)
        self.assertIn("rids.every", js)
        workflow = (ROOT / ".github/workflows/windows-packages.yml").read_text(encoding="utf-8")
        self.assertIn("needs: package", workflow)
        self.assertIn("gh release create v0.3.4-preview.1", workflow)
        self.assertIn("--draft --prerelease", workflow)

    def test_command_matches_docs(self):
        import html
        command = "bash -c 'f=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/0PeterAdel/free-device-to-mcp/main/install-linux.sh -o \"$f\" && bash \"$f\"'"
        self.assertIn(html.escape(command, quote=False), (ROOT / "docs/index.html").read_text(encoding="utf-8"))
        for path in ("README.md", "docs/installation.md"):
            self.assertIn(command, (ROOT / path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
