"""Tests for the page theme and the section themes."""

import unittest

from dashboard.themes import (
    SECTIONS,
    merge_theme,
    page_themes,
    section_theme_name,
)


class TestMergeTheme(unittest.TestCase):
    def test_modes_merge_per_mode_and_the_base_stays_untouched(self):
        base = {"a": "1", "modes": {"light": {"x": "1"}, "dark": {"x": "2"}}}
        merged = merge_theme(base, {"a": "9", "b": "3", "modes": {"light": {"y": "4"}}})
        self.assertEqual(
            merged,
            {
                "a": "9",
                "b": "3",
                "modes": {"light": {"x": "1", "y": "4"}, "dark": {"x": "2"}},
            },
        )
        self.assertEqual(base["a"], "1")
        self.assertNotIn("y", base["modes"]["light"])


class TestPageThemes(unittest.TestCase):
    def setUp(self):
        self.themes = page_themes("Test Font")

    def test_every_section_has_a_theme_with_both_text_colors(self):
        for section in SECTIONS:
            theme = self.themes[section_theme_name(section)]
            self.assertEqual(theme["origami-font"], "'Test Font', sans-serif")
            for mode in ("light", "dark"):
                self.assertIn("primary-text-color", theme["modes"][mode])
            self.assertNotEqual(
                theme["modes"]["light"]["primary-text-color"],
                theme["modes"]["dark"]["primary-text-color"],
            )


if __name__ == "__main__":
    unittest.main()
