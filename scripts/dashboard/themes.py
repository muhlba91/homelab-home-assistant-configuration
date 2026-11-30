"""The page theme and the section themes, derived from the Origami base theme."""

import copy
from pathlib import Path

import yaml

THEME_DIR = Path(__file__).resolve().parent / "theme"
BASE_FILE = THEME_DIR / "origami.yaml"
PAGE_FILE = THEME_DIR / "page.yaml"
BASE_NAME = "Origami"
PAGE_NAME = "origami_page"
SECONDARY_TEXT = {
    "light": "color-mix(in srgb, var(--primary-text-color) 78.87%, transparent)",
    "dark": "color-mix(in srgb, var(--primary-text-color) 64%, transparent)",
}
# the rules every section theme shares; a section theme sets what differs per section
SECTION_COMMON = {
    "origami-fs-title": "16px",
    "origami-w-title": "600",
    "origami-fs-body": "13px",
    "origami-fs-note": "14px",
    "origami-w-body": "400",
    "origami-fs-row": "16px",
    "origami-w-row": "500",
    "origami-w-val": "600",
    "ha-card-background": "var(--card-item-background)",
    "card-background-color": "var(--card-item-background)",
    "ha-card-box-shadow": "none",
    "ha-card-border-radius": "24px",
    "ha-heading-card-title-font-size": "18px",
    "ha-heading-card-title-font-weight": "700",
    "divider-color": "color-mix(in srgb, var(--primary-text-color) 12%, transparent)",
}
SECTIONS = {
    "tiles": {
        "ha-section-grid-row-height": "72px",
        "ha-section-grid-row-gap": "12px",
        "ha-tile-info-primary-font-size": "16px",
    },
    "group": {"ha-section-grid-row-gap": "12px"},
    "greet": {
        "ha-section-grid-row-height": "52px",
        "ha-section-grid-row-gap": "8px",
    },
    "rooms": {
        "ha-section-grid-row-gap": "28px",
        "ha-section-grid-column-gap": "24px",
        # the Energy source cards sit in a grid card, which spaces them like the section
        "grid-card-gap": "24px",
    },
}


def section_theme_name(section: str) -> str:
    """Return the theme name of a section theme.

    section: a key of SECTIONS
    """
    return f"origami_{section}"


def font_stack(family: str) -> str:
    """Return the CSS font stack for the installed font family.

    family: the font-face family name
    """
    return f"'{family}', sans-serif"


def text_colors(overrides: dict, mode: str) -> dict:
    """Return the text colors of a section theme in one mode, the primary color from the page overrides.

    overrides: the page overrides with the modes key
    mode: light or dark
    """
    return {
        "primary-text-color": overrides["modes"][mode]["primary-text-color"],
        "secondary-text-color": SECONDARY_TEXT[mode],
    }


def merge_theme(base: dict, overrides: dict) -> dict:
    """Return a copy of base with the overrides applied, modes merged per mode.

    base: a theme mapping with an optional modes key
    overrides: a theme mapping with an optional modes key
    """
    merged = copy.deepcopy(base)
    for key, value in overrides.items():
        if key == "modes":
            modes = merged.setdefault("modes", {})
            for mode, items in value.items():
                modes.setdefault(mode, {}).update(items)
        else:
            merged[key] = value
    return merged


def page_themes(font_family: str, base_file: Path = BASE_FILE) -> dict:
    """Return the page theme and every section theme.

    font_family: the family of the installed font
    base_file: the base theme file with the themes key
    """
    base = yaml.safe_load(base_file.read_text(encoding="utf-8"))["themes"][BASE_NAME]
    overrides = yaml.safe_load(PAGE_FILE.read_text(encoding="utf-8"))
    stack = font_stack(font_family)
    themes = {
        PAGE_NAME: merge_theme(base, {**overrides, "primary-font-family": stack}),
    }
    for section, rules in SECTIONS.items():
        themes[section_theme_name(section)] = {
            "origami-font": stack,
            "primary-font-family": stack,
            "ha-font-family-body": stack,
            **SECTION_COMMON,
            **rules,
            "modes": {mode: text_colors(overrides, mode) for mode in SECONDARY_TEXT},
        }
    return themes
