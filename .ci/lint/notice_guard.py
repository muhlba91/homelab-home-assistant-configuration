"""Fail when the license, NOTICE or theme header files are incomplete."""

import re
import sys
from pathlib import Path

import yaml

REPO_URL = "https://github.com/muhlba91/homelab-home-assistant-configuration"
LICENSE_TITLE = "GNU AFFERO GENERAL PUBLIC LICENSE"
ASSET_LICENSES = ["AGPL-3.0", "GPL-3.0", "MIT", "OFL-1.1"]
THEME_FILE = "scripts/dashboard/theme/origami.yaml"
THEME_MARKERS = {
    "upstream source": "forked from hazymorning/origami",
    "upstream tag": "tag V",
    "copyright": "copyright holder:",
    "copy date": "Copied on ",
    "changes": "# Changes:",
    "not tracked": "Upstream is not tracked",
}
COMPONENTS_FILE = "common/components/components.yaml"
SPDX_SUFFIX = re.compile(r"-(only|or-later)$")
UPSTREAM = [
    re.compile(r"api\.github\.com/repos/([^/\s]+/[^/\s]+?)(?:/|$)"),
    re.compile(r"github\.com/([^/\s]+/[^/\s]+?)(?:\.git)?(?:/|$)"),
    re.compile(r"registry\.npmjs\.org/((?:@[^/]+/)?[^/]+)/"),
]


def read(root: Path, name: str) -> str | None:
    """Return the text of a file below the root, or None when it is missing.

    root: the repository root
    name: the file path below the root
    """
    path = root / name
    return path.read_text(encoding="utf-8") if path.is_file() else None


def check_license(root: Path) -> list[str]:
    """Check that LICENSE.md holds the AGPL title.

    root: the repository root
    """
    text = read(root, "LICENSE.md")
    if text is None:
        return ["LICENSE.md is missing"]
    if LICENSE_TITLE not in text:
        return [f"LICENSE.md does not contain '{LICENSE_TITLE}'"]
    return []


def check_notice(root: Path) -> list[str]:
    """Check that NOTICE names the source URL and every asset license.

    root: the repository root
    """
    text = read(root, "NOTICE")
    if text is None:
        return ["NOTICE is missing"]
    wanted = [REPO_URL, *ASSET_LICENSES]
    return [f"NOTICE does not contain '{item}'" for item in wanted if item not in text]


def check_theme_header(root: Path) -> list[str]:
    """Check the comment header of the base theme file.

    root: the repository root
    """
    text = read(root, THEME_FILE)
    if text is None:
        return [f"{THEME_FILE} is missing"]
    header = []
    for line in text.splitlines():
        if not line.startswith("#") and line != "---":
            break
        header.append(line)
    block = "\n".join(header)
    return [
        f"{THEME_FILE} header lacks the {name} line ('{marker}')"
        for name, marker in THEME_MARKERS.items()
        if marker not in block
    ]


def component_entries(root: Path) -> list[dict]:
    """Return the entries of the components manifest, empty when the file is absent.

    The manifest is a `components:` list of mappings.

    root: the repository root
    """
    text = read(root, COMPONENTS_FILE)
    if text is None:
        return []
    return yaml.safe_load(text)["components"]


def check_components(root: Path) -> list[str]:
    """Check that every component entry has a non-empty license; skip when the file is absent.

    root: the repository root
    """
    problems = []
    for entry in component_entries(root):
        license_value = entry.get("license")
        if not isinstance(license_value, str) or not license_value.strip():
            problems.append(f"{COMPONENTS_FILE} entry '{entry.get('name')}' has no license")
    return problems


def upstream_of(entry: dict) -> str | None:
    """Return the upstream repository or package of a component from its source URL, or None.

    entry: a component entry
    """
    for pattern in UPSTREAM:
        match = pattern.search(str(entry.get("source", "")))
        if match:
            return match.group(1)
    return None


def check_component_notices(root: Path) -> list[str]:
    """Check that NOTICE lists every component whose license is not MIT, by upstream or name, and names its license.

    root: the repository root
    """
    text = read(root, "NOTICE")
    if text is None:
        return []
    notice = text.lower()
    problems = []
    for entry in component_entries(root):
        license_id = str(entry.get("license", "")).strip()
        if not license_id or license_id == "MIT":
            continue
        name = entry.get("name", "?")
        upstream = upstream_of(entry)
        candidates = [item for item in (upstream, name) if item]
        if not any(item.lower() in notice for item in candidates):
            problems.append(
                f"NOTICE does not list component '{name}' ({license_id}, upstream {upstream or 'unknown'}), "
                f"add its upstream repository or name with the license"
            )
            continue
        spdx = SPDX_SUFFIX.sub("", license_id)
        if license_id != "NOASSERTION" and spdx.lower() not in notice:
            problems.append(f"NOTICE does not name the license {spdx} of component '{name}'")
    return problems


def check_notice_versions(root: Path) -> list[str]:
    """Check that a version NOTICE names after a component's upstream equals the version in the components file.

    Renovate bumps components.yaml and not NOTICE, so the two drift apart without this check. A NOTICE entry without a version after the upstream is not checked.

    root: the repository root
    """
    text = read(root, "NOTICE")
    if text is None:
        return []
    problems = []
    for entry in component_entries(root):
        upstream = upstream_of(entry)
        if not upstream or "version" not in entry:
            continue
        match = re.search(rf"{re.escape(upstream)}\s+([vV]?\d[\w.]*)", text, re.IGNORECASE)
        listed = match.group(1).rstrip(".") if match else None
        if listed is not None and listed != str(entry["version"]):
            problems.append(
                f"NOTICE lists {upstream} {listed} but {COMPONENTS_FILE} pins {entry['version']}, update NOTICE"
            )
    return problems


def run(root: Path) -> list[str]:
    """Return every problem found below the root.

    root: the repository root
    """
    return [
        *check_license(root),
        *check_notice(root),
        *check_theme_header(root),
        *check_components(root),
        *check_component_notices(root),
        *check_notice_versions(root),
    ]


def main(argv: list[str]) -> int:
    """Run the guard for the root given as the only argument.

    argv: the command line arguments without the program name
    """
    if len(argv) != 1:
        print("usage: notice_guard.py <repo-root>", file=sys.stderr)
        return 2
    problems = run(Path(argv[0]))
    for problem in problems:
        print(f"notice guard: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
