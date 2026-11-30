"""Tests for lifecycle/render.sh."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
RENDER = REPO / "lifecycle" / "render.sh"


class TestRender(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.source = root / "source"
        self.data = root / "config"
        self.state = root / "state"
        self.data.mkdir()
        shutil.copytree(
            REPO / "scripts" / "dashboard",
            self.source / "scripts" / "dashboard",
            ignore=shutil.ignore_patterns("tests", "__pycache__"),
        )
        self.config = self.source / "sites" / "vie" / "dashboard" / "config.yaml"
        self.config.parent.mkdir(parents=True)
        shutil.copyfile(REPO / "sites" / "vie" / "dashboard" / "config.yaml", self.config)
        components = self.source / "common" / "components" / "components.yaml"
        components.parent.mkdir(parents=True)
        shutil.copyfile(REPO / "common" / "components" / "components.yaml", components)
        self.output = self.data / "dashboard_generated"

    def tearDown(self):
        self.tmp.cleanup()

    def replace_in_config(self, old: str, new: str) -> None:
        """Replace one line of the copied config, failing when it is not there.

        old: the exact line text
        new: the replacement text
        """
        text = self.config.read_text()
        self.assertIn(old, text, f"the config has no line {old!r}")
        self.config.write_text(text.replace(old, new, 1))

    def run_render(self) -> int:
        result = subprocess.run(
            [str(RENDER), str(self.data), str(self.source)],
            env={**os.environ, "PYTHON": sys.executable},
            capture_output=True,
            text=True,
            check=False,
        )
        self.last_output = result.stdout + result.stderr
        return result.returncode

    def test_a_run_writes_the_root_dashboard(self):
        self.assertEqual(self.run_render(), 0, self.last_output)
        self.assertTrue((self.output / "dashboards" / "home.yaml").is_file())

    def test_broken_config_exits_2_and_names_the_key(self):
        cap = yaml.safe_load(self.config.read_text())["thresholds"]["list_cap"]
        self.replace_in_config(f"list_cap: {cap}", "list_cap: many")
        self.assertEqual(self.run_render(), 2, self.last_output)
        self.assertIn("config.thresholds.list_cap", self.last_output)

    def test_a_second_run_writes_the_files_again(self):
        self.assertEqual(self.run_render(), 0, self.last_output)
        root_file = self.output / "dashboards" / "home.yaml"
        os.utime(root_file, (1_000_000_000, 1_000_000_000))
        self.assertEqual(self.run_render(), 0, self.last_output)
        self.assertGreater(root_file.stat().st_mtime, 1_000_000_000)
