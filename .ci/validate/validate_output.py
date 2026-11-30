"""Validate the generated dashboard output folder against the static rules of the render gate."""

import argparse
import re
import sys
from pathlib import Path

import yaml

# a hex literal counts only in the value of a color-like property or custom property,
# so user text such as the ticket number #101 never matches
HEX_COLOR = re.compile(
    r"(?:color|background|fill|stroke|border|shadow|outline|gradient|--[\w-]+)[\w-]*['\"]?\s*[:=(]\s*['\"]?[^;'\"]*?"
    r"(?<![\w&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b",
    re.IGNORECASE,
)
CARD_MOD = re.compile(r"card[-_]mod", re.IGNORECASE)
# the names the test hooks define (scripts/dashboard/js/fixtures/hooks.js);
# user text such as a room called OV never matches
TEST_HOOK = re.compile(r"\b(?:createTestHooks|forceSafety)\b|['\"]__(?:now|bat)['\"]")
TEXT_SUFFIXES = {".yaml", ".yml", ".js", ".css", ".json"}
BOOT_TEMPLATE = "origami_boot"
REQUIRED_FILES = [
    "modules/extra_module_url/modules.yaml",
    "modules/resources/resources.yaml",
]


def text_files(root: Path) -> list[Path]:
    """Return the text files below root, sorted.

    root: the generated folder
    """
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES)


def check_patterns(root: Path, path: Path) -> list[str]:
    """Return violations of the color, card-mod and test hook rules for one file.

    root: the generated folder
    path: the file to scan
    """
    relative = path.relative_to(root)
    in_theme = relative.parts[0] == "themes"
    problems = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not in_theme and HEX_COLOR.search(line):
            problems.append(f"{relative}:{number}: hex color outside the theme files: {line.strip()[:80]}")
        if CARD_MOD.search(line):
            problems.append(f"{relative}:{number}: card-mod is not allowed")
        if TEST_HOOK.search(line):
            problems.append(f"{relative}:{number}: test hook in production output: {line.strip()[:80]}")
    return problems


def check_boot(document: object, location: str) -> list[str]:
    """Return a problem for each JS field that reads window.Origami outside a card that boots it.

    A card boots when it uses the origami_boot template, alone or in a template list, whose boot variable has
    force_eval and so runs before the fields of the card and of the cards nested in it.

    document: a parsed dashboard
    location: the file name, for messages
    """
    if not isinstance(document, dict):
        return []
    problems = []
    boot = document.get("button_card_templates", {}).get(BOOT_TEMPLATE, {}).get("variables", {}).get("boot")
    if not (isinstance(boot, dict) and boot.get("force_eval") is True):
        problems.append(f"{location}: template {BOOT_TEMPLATE!r} has no boot variable with force_eval: true")

    def visit(value: object, path: str, booted: bool) -> None:
        if isinstance(value, dict):
            templates = value.get("template")
            if value.get("type") == "custom:button-card" and BOOT_TEMPLATE in (
                templates if isinstance(templates, list) else [templates]
            ):
                booted = True
            for name, entry in value.items():
                visit(entry, f"{path}.{name}", booted)
        elif isinstance(value, list):
            for index, entry in enumerate(value):
                visit(entry, f"{path}[{index}]", booted)
        elif isinstance(value, str) and value.lstrip().startswith("[[[") and "window.Origami" in value and not booted:
            problems.append(f"{path}: JS field reads window.Origami outside a card with template {BOOT_TEMPLATE!r}")

    visit({k: v for k, v in document.items() if k != "button_card_templates"}, location, False)
    return problems


def theme_references(value: object) -> set[str]:
    """Return every theme name a parsed dashboard node refers to with a theme key.

    value: a parsed YAML node
    """
    found = set()
    if isinstance(value, dict):
        for name, entry in value.items():
            if name == "theme" and isinstance(entry, str):
                found.add(entry)
            else:
                found |= theme_references(entry)
    elif isinstance(value, list):
        for entry in value:
            found |= theme_references(entry)
    return found


def check_theme_references(root: Path) -> list[str]:
    """Return a problem for each theme a dashboard names that no theme file defines.

    root: the generated folder
    """
    defined: set[str] = set()
    for path in sorted(root.glob("themes/*.yaml")):
        defined |= set(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    problems = []
    for path in sorted(root.glob("dashboards/*.yaml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name in sorted(theme_references(document) - defined):
            problems.append(f"{path.relative_to(root)}: theme {name!r} is not defined in themes/")
    return problems


def validate(root: Path, max_size_kb: int) -> list[str]:
    """Return every violation found in the generated folder.

    root: the generated folder
    max_size_kb: size budget for all files together, in KiB
    """
    if not root.is_dir():
        return [f"{root}: output folder not found"]
    problems = []
    files = [p for p in root.rglob("*") if p.is_file()]
    if not list(root.glob("dashboards/*.yaml")):
        problems.append("dashboards/: no dashboard file")
    for required in REQUIRED_FILES:
        if not (root / required).is_file():
            problems.append(f"{required}: missing")
    total = sum(p.stat().st_size for p in files)
    if total > max_size_kb * 1024:
        problems.append(f"size {total // 1024} KiB exceeds the budget of {max_size_kb} KiB")

    for path in text_files(root):
        problems.extend(check_patterns(root, path))
        if path.suffix in {".yaml", ".yml"}:
            try:
                document = yaml.safe_load(path.read_text(encoding="utf-8"))
            except yaml.YAMLError as ex:
                problems.append(f"{path.relative_to(root)}: invalid YAML: {ex}")
                continue
            if path.relative_to(root).parts[0] == "dashboards":
                problems.extend(check_boot(document, str(path.relative_to(root))))
    if not problems:
        problems.extend(check_theme_references(root))
    return problems


def main(argv: list[str] | None = None) -> int:
    """Run the validator and return the exit code (0 valid, 1 violations).

    argv: arguments, defaults to sys.argv
    """
    parser = argparse.ArgumentParser(prog="validate_output")
    parser.add_argument("folder", type=Path, help="the generated folder")
    parser.add_argument("--max-size-kb", type=int, default=4096, help="size budget in KiB")
    args = parser.parse_args(argv)
    problems = validate(args.folder, args.max_size_kb)
    for problem in problems:
        print(f"[validate] {problem}", file=sys.stderr)
    if problems:
        print(f"[validate] {len(problems)} violation(s)", file=sys.stderr)
        return 1
    print(f"[validate] {args.folder} is valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
