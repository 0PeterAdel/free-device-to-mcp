"""Offline validation of repository-local links in README, CLAUDE.md, and docs Markdown."""

from pathlib import Path
import re
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
INLINE_LINK = re.compile(
    r"!?\[[^\]]*\]\(\s*(?:<([^>\n]+)>|([^\s)]+))"
    r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]+\)))?\s*\)"
)
REFERENCE_DEFINITION = re.compile(
    r"^\s{0,3}\[[^\]]+\]:\s*(?:<([^>\n]+)>|(\S+))", re.MULTILINE
)


def markdown_files_to_audit(repository_root=ROOT):
    """Return README, CLAUDE.md if present, and all docs Markdown files."""
    markdown_files = [repository_root / "README.md"]
    claude_path = repository_root / "CLAUDE.md"
    if claude_path.is_file():
        markdown_files.append(claude_path)
    markdown_files.extend(sorted((repository_root / "docs").rglob("*.md")))
    return markdown_files


def markdown_destinations(markdown):
    """Return inline and reference-definition destinations in Markdown text."""
    for pattern in (INLINE_LINK, REFERENCE_DEFINITION):
        for match in pattern.finditer(markdown):
            yield match.group(1) or match.group(2)


def broken_local_links(markdown_path, repository_root=ROOT):
    """Return (line, destination) pairs for missing local Markdown targets."""
    text = markdown_path.read_text(encoding="utf-8")
    broken = []
    for destination in markdown_destinations(text):
        parsed = urlsplit(destination)
        # Scheme/netloc covers web URLs, mailto:, and protocol-relative URLs.
        # An empty path is a fragment-only (or query-only) reference.
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue

        decoded_path = unquote(parsed.path)
        if decoded_path.startswith("/"):
            target = repository_root / decoded_path.lstrip("/")
        else:
            target = markdown_path.parent / decoded_path
        target = target.resolve()
        try:
            target.relative_to(repository_root.resolve())
        except ValueError:
            broken.append((text.count("\n", 0, text.find(destination)) + 1, destination))
            continue
        if not target.exists():
            line = text.count("\n", 0, text.find(destination)) + 1
            broken.append((line, destination))
    return broken


class MarkdownLinkTests(unittest.TestCase):
    def test_repository_markdown_links_exist(self):
        failures = []
        for markdown_path in markdown_files_to_audit():
            for line, destination in broken_local_links(markdown_path):
                failures.append(f"{markdown_path.relative_to(ROOT)}:{line}: {destination}")
        self.assertEqual([], failures, "Broken repository-local Markdown links:\n" + "\n".join(failures))

    def test_markdown_discovery_with_and_without_claude_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            claude = root / "CLAUDE.md"
            nested = root / "docs" / "nested"
            nested.mkdir(parents=True)
            index = root / "docs" / "index.md"
            guide = nested / "guide.md"
            for path in (readme, index, guide):
                path.touch()

            self.assertEqual([readme, index, guide], markdown_files_to_audit(root))

            claude.touch()
            self.assertEqual([readme, claude, index, guide], markdown_files_to_audit(root))

    def test_encoded_spaces_resolve_to_local_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            document = root / "README.md"
            (root / "guide with spaces.md").touch()
            document.write_text("[guide](guide%20with%20spaces.md)\n", encoding="utf-8")
            self.assertEqual([], broken_local_links(document, root))

    def test_external_and_fragment_only_links_are_ignored(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            document = root / "README.md"
            document.write_text(
                "[web](https://example.invalid/missing) [mail](mailto:a@example.invalid) "
                "[section](#missing) [query](?view=full)\n",
                encoding="utf-8",
            )
            self.assertEqual([], broken_local_links(document, root))

    def test_missing_local_link_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            document = root / "README.md"
            document.write_text("[missing](missing%20file.md)\n", encoding="utf-8")
            self.assertEqual([(1, "missing%20file.md")], broken_local_links(document, root))

    def test_reference_definition_is_checked(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            document = root / "README.md"
            document.write_text("[guide]: absent.md\n[guide]\n", encoding="utf-8")
            self.assertEqual([(1, "absent.md")], broken_local_links(document, root))


if __name__ == "__main__":
    unittest.main()
