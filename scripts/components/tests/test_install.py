"""Tests for the component installer, using file:// fixtures and temporary folders."""

import hashlib
import io
import json
import shutil
import tarfile
import tempfile
import threading
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import install


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestInstall(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.src = root / "src"
        self.data = root / "data"
        self.state = root / "state"
        self.fixtures = root / "fixtures"
        for folder in (self.src / "common/components", self.fixtures):
            folder.mkdir(parents=True)

    def write_manifest(self, *components: str) -> None:
        text = "components:\n" + "\n".join(components)
        (self.src / "common/components/components.yaml").write_text(text)

    def file_entry(self, version: str, digest: str, name: str = "card") -> str:
        url = f"file://{self.fixtures}/{{version}}/card.js"
        return (
            f"  - name: {name}\n    target: www_components\n    kind: file\n    source: {url}\n"
            f"    version: {version}\n    digest: {digest}\n    destination: www/components/{name}\n"
            f"    entry: card.js\n    license: MIT\n"
        )

    def add_card(self, version: str, content: bytes) -> str:
        folder = self.fixtures / version
        folder.mkdir()
        (folder / "card.js").write_bytes(content)
        return sha256(content)

    def run_installer(self) -> int:
        argv = [str(self.data), str(self.src), str(self.state)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return install.main(argv)

    def card_path(self, version: str, name: str = "card") -> Path:
        return self.data / "www/components" / name / version / "card.js"

    def test_tree_hashes_skip_bytecode(self):
        folder = self.data / "tree"
        (folder / "__pycache__").mkdir(parents=True)
        (folder / "mod.py").write_text("x")
        (folder / "__pycache__/mod.cpython-313.pyc").write_bytes(b"x")
        (folder / "other.pyc").write_bytes(b"x")
        self.assertEqual(list(install._tree_hashes(folder)), ["mod.py"])

    def test_installs_into_versioned_folder_and_skips_when_unchanged(self):
        digest = self.add_card("v1", b"one")
        self.write_manifest(self.file_entry("v1", digest))
        self.assertEqual(self.run_installer(), 1)
        self.assertEqual(self.card_path("v1").read_bytes(), b"one")
        (self.fixtures / "v1/card.js").unlink()
        self.assertEqual(self.run_installer(), 0)
        self.assertTrue(self.card_path("v1").is_file())

    def test_reinstalls_when_output_is_missing(self):
        digest = self.add_card("v1", b"one")
        self.write_manifest(self.file_entry("v1", digest))
        self.run_installer()
        shutil.rmtree(self.card_path("v1").parent)
        self.assertEqual(self.run_installer(), 1)
        self.assertTrue(self.card_path("v1").is_file())

    def test_integrity_mismatch_is_rejected(self):
        self.add_card("v1", b"one")
        self.write_manifest(self.file_entry("v1", sha256(b"other")))
        self.assertEqual(self.run_installer(), 2)
        self.assertFalse((self.data / "www/components/card").exists())
        self.assertFalse((self.state / "www_components.sha256").exists())

    def test_failed_download_keeps_installed_assets(self):
        digest = self.add_card("v1", b"one")
        self.write_manifest(self.file_entry("v1", digest))
        self.run_installer()
        self.write_manifest(self.file_entry("v2", digest))
        self.assertEqual(self.run_installer(), 2)
        self.assertEqual(self.card_path("v1").read_bytes(), b"one")
        self.assertFalse((self.data / "www/components/card/v2").exists())
        self.assertFalse((self.data / install.STAGING).exists())

    def test_new_version_swaps_in_and_previous_version_is_kept(self):
        first = self.add_card("v1", b"one")
        second = self.add_card("v2", b"two")
        self.write_manifest(self.file_entry("v1", first))
        self.run_installer()
        self.write_manifest(self.file_entry("v2", second))
        self.assertEqual(self.run_installer(), 1)
        self.assertEqual(self.card_path("v2").read_bytes(), b"two")
        self.assertEqual(self.card_path("v1").read_bytes(), b"one")

    def test_versions_older_than_the_previous_one_are_pruned(self):
        digests = {v: self.add_card(v, v.encode()) for v in ("v1", "v2", "v3")}
        for version in ("v1", "v2", "v3"):
            self.write_manifest(self.file_entry(version, digests[version]))
            self.assertEqual(self.run_installer(), 1)
        folders = sorted(p.name for p in (self.data / "www/components/card").iterdir())
        self.assertEqual(folders, ["v2", "v3"])

    def test_failed_install_keeps_every_version(self):
        digests = {v: self.add_card(v, v.encode()) for v in ("v1", "v2")}
        for version in ("v1", "v2"):
            self.write_manifest(self.file_entry(version, digests[version]))
            self.run_installer()
        self.write_manifest(self.file_entry("v3", digests["v1"]))
        self.assertEqual(self.run_installer(), 2)
        folders = sorted(p.name for p in (self.data / "www/components/card").iterdir())
        self.assertEqual(folders, ["v1", "v2"])

    def test_removed_component_stays_until_the_next_install(self):
        digest = self.add_card("v1", b"one")
        second = self.add_card("v2", b"two")
        self.write_manifest(self.file_entry("v1", digest), self.file_entry("v1", digest, name="other"))
        self.run_installer()
        self.write_manifest(self.file_entry("v1", digest))
        self.run_installer()
        self.assertTrue(self.card_path("v1").is_file())
        self.assertTrue((self.data / "www/components/other/v1").is_dir())
        self.write_manifest(self.file_entry("v2", second))
        self.run_installer()
        self.assertFalse((self.data / "www/components/other").exists())

    def test_archive_checks_commit_and_applies_strip_and_sub_path(self):
        commit = "a" * 40
        archive = self.fixtures / "repo.tar.gz"
        with tarfile.open(archive, "w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": commit}) as tf:
            info = tarfile.TarInfo("repo-1/dist/card.js")
            payload = b"built"
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        entry = (
            f"  - name: card\n    target: www_components\n    kind: archive\n"
            f"    source: file://{self.fixtures}/repo.tar.gz\n    version: v1\n    digest: {commit}\n"
            f"    strip: 1\n    sub_path: dist\n    destination: www/components/card\n"
            f"    entry: card.js\n    license: MIT\n"
        )
        self.write_manifest(entry)
        self.assertEqual(self.run_installer(), 1)
        self.assertEqual(self.card_path("v1").read_bytes(), b"built")
        self.write_manifest(entry.replace(commit, "b" * 40).replace("version: v1", "version: v2"))
        self.assertEqual(self.run_installer(), 2)
        self.assertTrue(self.card_path("v1").is_file())

    def test_release_assets_use_the_api_digest(self):
        payload = b"chunk"
        (self.fixtures / "a.js").write_bytes(payload)
        release = {
            "assets": [
                {
                    "name": "a.js",
                    "digest": f"sha256:{sha256(payload)}",
                    "browser_download_url": f"file://{self.fixtures}/a.js",
                }
            ]
        }
        (self.fixtures / "release.json").write_text(json.dumps(release))
        entry = (
            f"  - name: card\n    target: www_components\n    kind: release_assets\n"
            f"    source: file://{self.fixtures}/release.json\n    version: v1\n"
            f"    destination: www/components/card\n    entry: a.js\n    license: MIT\n"
        )
        self.write_manifest(entry)
        self.assertEqual(self.run_installer(), 1)
        self.assertEqual((self.data / "www/components/card/v1/a.js").read_bytes(), payload)
        release["assets"][0]["digest"] = f"sha256:{sha256(b'other')}"
        (self.fixtures / "release.json").write_text(json.dumps(release))
        self.write_manifest(entry.replace("version: v1", "version: v2"))
        self.assertEqual(self.run_installer(), 2)

    def test_custom_components_zip_is_swapped_in_and_failure_keeps_old_tree(self):
        archive = self.fixtures / "int.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("manifest.json", "{}")
        digest = sha256(archive.read_bytes())
        entry = (
            f"  - name: oidc\n    target: custom_components\n    kind: archive\n"
            f"    source: file://{self.fixtures}/int.zip\n    version: v1\n    digest: {digest}\n"
            f"    destination: custom_components/auth_oidc\n    license: MIT\n"
        )
        self.write_manifest(entry)
        self.assertEqual(self.run_installer(), 1)
        installed = self.data / "custom_components/auth_oidc/manifest.json"
        self.assertTrue(installed.is_file())
        self.write_manifest(entry.replace(digest, sha256(b"other")).replace("version: v1", "version: v2"))
        self.assertEqual(self.run_installer(), 2)
        self.assertTrue(installed.is_file())

    def test_font_css_is_written_next_to_the_font(self):
        archive = self.fixtures / "font.tar.gz"
        with tarfile.open(archive, "w:gz") as tf:
            info = tarfile.TarInfo("package/files/f.woff2")
            info.size = 3
            tf.addfile(info, io.BytesIO(b"abc"))
        entry = (
            f"  - name: font\n    target: www_components\n    kind: archive\n"
            f"    source: file://{self.fixtures}/font.tar.gz\n    version: '1.0'\n"
            f"    digest: {sha256(archive.read_bytes())}\n    strip: 1\n"
            f"    font_face:\n      family: Test\n      weight: 100 900\n      file: files/f.woff2\n"
            f"      css: font.css\n    destination: www/components/font\n    entry: font.css\n"
            f"    license: OFL-1.1\n"
        )
        self.write_manifest(entry)
        self.assertEqual(self.run_installer(), 1)
        css = (self.data / "www/components/font/1.0/font.css").read_text()
        self.assertIn("url('/local/components/font/1.0/files/f.woff2')", css)
        self.assertIn("font-family: 'Test'", css)


class TestFetchRetry(unittest.TestCase):
    def serve(self, codes: list[int]) -> tuple[str, list[int]]:
        """Start a local server that answers with the given status codes in turn, then 200.

        codes: the statuses for the first requests
        """
        seen: list[int] = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                code = codes[len(seen)] if len(seen) < len(codes) else 200
                seen.append(code)
                self.send_response(code)
                self.end_headers()
                if code == 200:
                    self.wfile.write(b"ok")

            def log_message(self, *args):
                return

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/x", seen

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dest = Path(self._tmp.name) / "out"
        old = install.RETRY_SECONDS
        install.RETRY_SECONDS = 0
        self.addCleanup(setattr, install, "RETRY_SECONDS", old)

    def test_rate_limit_is_retried_until_it_succeeds(self):
        url, seen = self.serve([403, 429])
        install.fetch(url, self.dest)
        self.assertEqual(seen, [403, 429, 200])
        self.assertEqual(self.dest.read_bytes(), b"ok")

    def test_a_missing_file_is_not_retried(self):
        url, seen = self.serve([404])
        with self.assertRaises(install.InstallException):
            install.fetch(url, self.dest)
        self.assertEqual(seen, [404])

    def test_gives_up_after_the_attempts(self):
        url, seen = self.serve([403, 403, 403, 403])
        with self.assertRaises(install.InstallException):
            install.fetch(url, self.dest)
        self.assertEqual(len(seen), install.ATTEMPTS)


class TestRepositoryManifest(unittest.TestCase):
    def test_manifest_is_valid(self):
        manifest = Path(__file__).resolve().parents[3] / "common/components/components.yaml"
        entries = install.load_entries(manifest)
        self.assertEqual(sum(e.target == "custom_components" for e in entries), 12)
        self.assertIn("origami-dioramas", {e.name for e in entries})


if __name__ == "__main__":
    unittest.main()
