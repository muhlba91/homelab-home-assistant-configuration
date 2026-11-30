"""Tests for the notice guard."""

import tempfile
import unittest
from pathlib import Path

import notice_guard

NOTICE = "\n".join([notice_guard.REPO_URL, *notice_guard.ASSET_LICENSES])
HEADER = """---
# Base theme, forked from hazymorning/origami, tag V3.0
# Upstream copyright holder: hazymorning.
# Copied on 2026-11-29.
# Changes: none.
# Upstream is not tracked.
themes: {}
"""


def write(root: Path, name: str, text: str) -> None:
    """Write a file below the root and create its folders."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_repo(root: Path) -> None:
    """Create a repository that passes the guard."""
    write(root, "LICENSE.md", "GNU AFFERO GENERAL PUBLIC LICENSE\n")
    write(root, "NOTICE", NOTICE)
    write(root, notice_guard.THEME_FILE, HEADER)


COMPONENTS = """components:
  - name: card
    source: https://github.com/owner/card/releases/download/{version}/card.js
    license: GPL-3.0-only
  - name: plain
    source: https://github.com/owner/plain.git
    license: MIT
  - name: font
    source: https://registry.npmjs.org/@scope/font/-/font-{version}.tgz
    license: OFL-1.1
"""

COMPONENTS_VERSIONED = COMPONENTS.replace("license: GPL-3.0-only", "version: v1.2.0\n    license: GPL-3.0-only")


CARD = "\nowner/card GPL-3.0"
CASES = {
    "components listed by name pass": (COMPONENTS, NOTICE + CARD + "\n@scope/font", []),
    "mit component needs no entry": (COMPONENTS, NOTICE + CARD + "\nfont", []),
    "unlisted component": (COMPONENTS, NOTICE + CARD, ["component 'font'", "@scope/font"]),
    "listed without license": (
        "components:\n  - name: tool\n    source: https://example.com/x\n    license: Apache-2.0\n",
        NOTICE,
        ["component 'tool'"],
    ),
    "component without license": (
        "components:\n  - name: a\n    license: MIT\n  - name: b\n    license: ''\n",
        NOTICE,
        ["'b'"],
    ),
    "matching version": (COMPONENTS_VERSIONED, NOTICE + "\nowner/card v1.2.0,\n  GPL-3.0\n@scope/font", []),
    "version drift": (
        COMPONENTS_VERSIONED,
        NOTICE + "\nowner/card v1.1.0,\n  GPL-3.0\n@scope/font",
        ["owner/card v1.1.0", "v1.2.0"],
    ),
    "entry without version": (COMPONENTS_VERSIONED, NOTICE + "\nowner/card,\n  GPL-3.0\n@scope/font", []),
}


class TestNoticeGuard(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)
        make_repo(self.root)

    def test_complete_repo_passes(self):
        self.assertEqual(notice_guard.run(self.root), [])
        self.assertEqual(notice_guard.main([str(self.root)]), 0)

    def test_repo_files_fail(self):
        for name, text, expected in (
            ("LICENSE.md", "MIT License\n", "LICENSE.md"),
            ("NOTICE", NOTICE.replace("OFL-1.1", ""), "OFL-1.1"),
            ("NOTICE", "\n".join(notice_guard.ASSET_LICENSES), "NOTICE"),
            (notice_guard.THEME_FILE, HEADER.replace("# Upstream is not tracked.\n", ""), "not tracked"),
            (notice_guard.THEME_FILE, HEADER.replace("# Changes: none.\n", "") + "\n# Changes: late\n", "Changes"),
        ):
            with self.subTest(name=name, expected=expected):
                make_repo(self.root)
                write(self.root, name, text)
                (problem,) = notice_guard.run(self.root)
                self.assertIn(expected, problem)
        write(self.root, "LICENSE.md", "MIT License\n")
        self.assertEqual(notice_guard.main([str(self.root)]), 1)

    def test_components(self):
        for name, (components, notice, expected) in CASES.items():
            with self.subTest(name):
                write(self.root, notice_guard.COMPONENTS_FILE, components)
                write(self.root, "NOTICE", notice)
                problems = notice_guard.run(self.root)
                self.assertEqual(len(problems), len(expected) and 1)
                for part in expected:
                    self.assertIn(part, problems[0])

    def test_release_api_source_names_the_upstream(self):
        entry = {"source": "https://api.github.com/repos/owner/card/releases/tags/{version}"}
        self.assertEqual(notice_guard.upstream_of(entry), "owner/card")

    def test_missing_argument_is_usage_error(self):
        self.assertEqual(notice_guard.main([]), 2)


if __name__ == "__main__":
    unittest.main()
