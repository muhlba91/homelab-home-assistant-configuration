"""Tests for validate_output."""

import tempfile
import unittest
from pathlib import Path

from validate.validate_output import main, validate

GOOD_DASHBOARD = """---
# generated
views:
  - cards:
      - type: custom:button-card
        template: origami_boot
        name: "[[[ const {S} = window.Origami.view(states, hass); return S('sun.sun'); ]]]"
        custom_fields:
          chip:
            card:
              type: custom:button-card
              name: "[[[ return window.Origami.config.empty; ]]]"
      - type: custom:button-card
        name: "[[[ return entity.state; ]]]"
button_card_templates:
  origami_boot:
    variables:
      boot:
        force_eval: true
        value: "[[[ window.Origami = {}; return 1; ]]]"
"""


class TestValidateOutput(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD)
        self.write("modules/extra_module_url/modules.yaml", "[]\n")
        self.write("modules/resources/resources.yaml", "[]\n")
        self.write("themes/origami.yaml", "Origami:\n  primary-color: '#aabbcc'\n")

    def write(self, relative: str, text: str):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, *needles: str):
        problems = validate(self.root, 4096)
        for needle in needles:
            self.assertTrue(any(needle in p for p in problems), f"{needle!r} not in {problems}")
        return problems

    def test_valid_output(self):
        self.assertEqual(validate(self.root, 4096), [])

    def test_hex_color_outside_theme(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "color: '#ff0000'\n")
        self.check("hex color")

    def test_css_color_declaration_is_rejected(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "style: 'color: #ff0000; margin: 0'\n")
        self.check("hex color")

    def test_ticket_number_in_text_is_allowed(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "name: 'Ticket #101'\nlabel: '#101'\n")
        self.assertEqual(validate(self.root, 4096), [])

    def test_a_theme_that_no_file_defines(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "theme: origami_missing\n")
        self.check("origami_missing")

    def test_a_theme_that_a_file_defines(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "theme: Origami\n")
        self.assertEqual(validate(self.root, 4096), [])

    def test_theme_keys_nested_in_sections_are_checked(self):
        self.write(
            "dashboards/overview.yaml",
            GOOD_DASHBOARD + "sections:\n  - theme: origami_nope\n",
        )
        self.check("origami_nope")

    def test_hex_color_in_theme_is_allowed(self):
        self.assertEqual(validate(self.root, 4096), [])

    def test_card_mod(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "card_mod: {}\n")
        self.check("card-mod")

    def test_a_js_field_that_reads_window_origami_outside_a_booted_card(self):
        self.write(
            "dashboards/overview.yaml",
            GOOD_DASHBOARD + "label: '[[[ return window.Origami.config.empty; ]]]'\n",
        )
        self.check("outside a card with template 'origami_boot'")

    def test_a_card_that_lists_the_boot_template_boots(self):
        self.write(
            "dashboards/overview.yaml",
            GOOD_DASHBOARD.replace("template: origami_boot", "template: [origami_boot, origami_style_x]"),
        )
        self.assertEqual(validate(self.root, 4096), [])

    def test_a_boot_variable_without_force_eval(self):
        self.write(
            "dashboards/overview.yaml",
            GOOD_DASHBOARD.replace("force_eval: true", "force_eval: false"),
        )
        self.check("force_eval")

    def test_test_hooks(self):
        for code in (
            "createTestHooks(OV, OVA)",
            "forceSafety(config, ov, ova)",
            "'__now' in OV",
            '"__bat"',
        ):
            self.write(
                "dashboards/overview.yaml",
                GOOD_DASHBOARD + f"x: '[[[ return {code}; ]]]'\n",
            )
            self.check("test hook")

    def test_a_name_like_a_hook_variable_is_not_a_test_hook(self):
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "name: OV\nroom: OVA\n")
        self.assertEqual(validate(self.root, 4096), [])

    def test_size_budget(self):
        self.write("dashboards/big.yaml", "a: " + "x" * 3000 + "\n")
        problems = validate(self.root, 2)
        self.assertTrue(any("budget" in p for p in problems))

    def test_missing_files(self):
        (self.root / "modules/resources/resources.yaml").unlink()
        self.check("modules/resources/resources.yaml")

    def test_missing_folder(self):
        self.assertEqual(len(validate(self.root / "nope", 4096)), 1)

    def test_invalid_yaml(self):
        self.write("dashboards/bad.yaml", "a: [\n")
        self.check("invalid YAML")

    def test_main_exit_codes(self):
        self.assertEqual(main([str(self.root)]), 0)
        self.write("dashboards/overview.yaml", GOOD_DASHBOARD + "card_mod: {}\n")
        self.assertEqual(main([str(self.root)]), 1)


if __name__ == "__main__":
    unittest.main()
