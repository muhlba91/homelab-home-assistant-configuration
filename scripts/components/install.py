"""Install the components listed in common/components/components.yaml.

Exit codes: 0 unchanged, 1 changed and applied, 2 error.
"""

import argparse
import base64
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

import yaml

TARGETS = ("www_components", "custom_components")
KINDS = ("file", "archive", "release_assets", "git")
WWW_ROOT = "www/components"
CUSTOM_ROOT = "custom_components"
STAGING = ".components_staging"
TIMEOUT = 60  # seconds per request
CHUNK = 1 << 20
ATTEMPTS = 3  # downloads per URL
RETRY_SECONDS = int(os.environ.get("INSTALL_RETRY_SECONDS", "5"))  # pause, multiplied by the attempt number


class InstallException(Exception):
    """A manifest, download, integrity or install failure."""


@dataclass(frozen=True)
class Entry:
    """One manifest entry; optional fields default to empty."""

    name: str
    target: str
    kind: str
    source: str
    version: str
    destination: str
    license: str
    digest: str = ""
    registry: str = ""
    strip: int = 0
    sub_path: str = ""
    include: tuple = ()
    entry: str = ""
    font_face: dict = field(default_factory=dict)

    def fingerprint(self) -> str:
        """Return a stable hash of all fields of the entry."""
        return _sha256_text(json.dumps(asdict(self), sort_keys=True))


def log(target: str, message: str) -> None:
    """Print a tagged message to stdout.

    target: the component name shown in brackets
    message: the text to print
    """
    print(f"[{target}] {message}", flush=True)


def fail(target: str, message: str) -> None:
    """Print a tagged error message to stderr.

    target: the component name shown in brackets
    message: the error text
    """
    print(f"[{target}] ERROR: {message}", file=sys.stderr, flush=True)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(value: str, what: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise InstallException(f"{what} must be a relative path without '..': {value}")
    return path


def load_entries(manifest: Path) -> list[Entry]:
    """Read and validate the manifest.

    manifest: path to components.yaml
    """
    try:
        data = yaml.safe_load(manifest.read_text())
    except (OSError, yaml.YAMLError) as ex:
        raise InstallException(f"failed to read manifest {manifest}: {ex}") from ex
    if not isinstance(data, dict) or not isinstance(data.get("components"), list):
        raise InstallException("manifest needs a top-level 'components' list")
    entries = []
    for raw in data["components"]:
        try:
            entries.append(Entry(**{**raw, "include": tuple(raw.get("include", ()))}))
        except TypeError as ex:
            raise InstallException(f"invalid entry {raw!r}: {ex}") from ex
    names = set()
    for entry in entries:
        _validate(entry)
        if (entry.target, entry.name) in names:
            raise InstallException(f"duplicate entry {entry.name} for {entry.target}")
        names.add((entry.target, entry.name))
    return entries


def _validate(entry: Entry) -> None:
    where = f"entry {entry.name}"
    if entry.target not in TARGETS:
        raise InstallException(f"{where}: unknown target {entry.target}")
    if entry.kind not in KINDS:
        raise InstallException(f"{where}: unknown kind {entry.kind}")
    if not isinstance(entry.version, str) or not entry.version:
        raise InstallException(f"{where}: version must be a quoted string")
    destination = _safe_relative(entry.destination, f"{where}: destination")
    root = WWW_ROOT if entry.target == "www_components" else CUSTOM_ROOT
    if destination != PurePosixPath(root) and PurePosixPath(root) not in destination.parents:
        raise InstallException(f"{where}: destination must be under {root}")
    if entry.target == "www_components" and destination.parent != PurePosixPath(WWW_ROOT):
        raise InstallException(f"{where}: destination must be {WWW_ROOT}/<name>")
    if entry.kind in ("file", "archive") and not (entry.digest or entry.registry):
        raise InstallException(f"{where}: digest or registry is required for kind {entry.kind}")
    if entry.kind == "git" and len(entry.digest) != 40:
        raise InstallException(f"{where}: git entries need the commit SHA as digest")
    if entry.digest and len(entry.digest) not in (40, 64):
        raise InstallException(f"{where}: digest must be a commit SHA (40) or sha256 (64)")
    if entry.kind == "file" and len(entry.digest) != 64:
        raise InstallException(f"{where}: file entries need a sha256 digest")
    _safe_relative(entry.sub_path, f"{where}: sub_path")
    for pattern in entry.include:
        _safe_relative(pattern, f"{where}: include")


def target_hash(entries: list[Entry], target: str) -> str:
    """Hash the manifest entries of one target.

    entries: all manifest entries
    target: the target to hash
    """
    parts = sorted(e.fingerprint() for e in entries if e.target == target)
    return _sha256_text("\n".join(parts))


def _request(url: str) -> urllib.request.Request:
    request = urllib.request.Request(url, headers={"User-Agent": "ha-components-installer"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and urllib.parse.urlparse(url).hostname == "api.github.com":
        request.add_header("Authorization", f"Bearer {token}")
    return request


def fetch(url: str, dest: Path) -> None:
    """Download a URL into a file.

    url: the source, https or file
    dest: the file to write
    """
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with (
                urllib.request.urlopen(_request(url), timeout=TIMEOUT) as response,
                dest.open("wb") as stream,
            ):
                shutil.copyfileobj(response, stream, CHUNK)
            return
        except urllib.error.HTTPError as ex:
            # a client error other than rate limiting will not heal on a retry
            if ex.code < 500 and ex.code not in (403, 429):
                raise InstallException(f"download failed for {url}: {ex}") from ex
            failure = ex
        except (OSError, ValueError) as ex:
            # an unreachable host stays unreachable for seconds; do not stretch the start by retrying
            raise InstallException(f"download failed for {url}: {ex}") from ex
        if attempt < ATTEMPTS:
            time.sleep(RETRY_SECONDS * attempt)
    raise InstallException(f"download failed for {url}: {failure}") from failure


def fetch_json(url: str, work: Path) -> dict:
    """Download a JSON document.

    url: the source, https or file
    work: a folder for the temporary file
    """
    path = work / "document.json"
    fetch(url, path)
    try:
        return json.loads(path.read_text())
    except ValueError as ex:
        raise InstallException(f"invalid json from {url}: {ex}") from ex


def _check_sha256(path: Path, expected: str, what: str) -> None:
    actual = _sha256_file(path)
    if actual != expected:
        raise InstallException(f"sha256 mismatch for {what}: expected {expected}, got {actual}")


def _check_registry(entry: Entry, path: Path, work: Path) -> None:
    dist = fetch_json(entry.registry.format(version=entry.version), work).get("dist", {})
    integrity = dist.get("integrity", "")
    algorithm, _, expected = integrity.partition("-")
    if algorithm not in ("sha512", "sha256"):
        raise InstallException(f"{entry.name}: registry has no usable integrity: {integrity!r}")
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    if base64.b64encode(digest.digest()).decode() != expected:
        raise InstallException(f"{entry.name}: registry integrity mismatch for {entry.version}")


def _extract(archive: Path, dest: Path, entry: Entry) -> None:
    """Extract an archive and check the commit SHA that GitHub stores in it."""
    commit = ""
    try:
        if entry.source.endswith(".zip"):
            with zipfile.ZipFile(archive) as zf:
                for name in zf.namelist():
                    _safe_relative(name, f"{entry.name}: archive member")
                commit = zf.comment.decode(errors="replace")
                zf.extractall(dest)
        else:
            with tarfile.open(archive) as tf:
                commit = tf.pax_headers.get("comment", "")
                tf.extractall(dest, filter="data")
    except (OSError, zipfile.BadZipFile, tarfile.TarError, InstallException) as ex:
        raise InstallException(f"failed to extract {entry.name}: {ex}") from ex
    if len(entry.digest) == 40 and commit != entry.digest:
        raise InstallException(f"{entry.name}: archive commit {commit!r} is not {entry.digest}")


def _copy_tree(src: Path, dest: Path, include: tuple = ()) -> None:
    for item in sorted(src.rglob("*")):
        relative = item.relative_to(src)
        if ".git" in relative.parts or not item.is_file():
            continue
        if include and not any(fnmatch.fnmatch(relative.as_posix(), p) for p in include):
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)


def _stage_file(entry: Entry, work: Path, content: Path) -> None:
    url = entry.source.format(version=entry.version)
    name = PurePosixPath(urllib.parse.urlparse(url).path).name
    fetch(url, content / name)
    _check_sha256(content / name, entry.digest, name)


def _stage_release_assets(entry: Entry, work: Path, content: Path) -> None:
    release = fetch_json(entry.source.format(version=entry.version), work)
    assets = release.get("assets", [])
    if not assets:
        raise InstallException(f"{entry.name}: release {entry.version} lists no assets")
    for asset in assets:
        name = asset.get("name", "")
        if PurePosixPath(name).name != name or not name:
            raise InstallException(f"{entry.name}: unsafe asset name {name!r}")
        algorithm, _, expected = (asset.get("digest") or "").partition(":")
        if algorithm != "sha256":
            raise InstallException(f"{entry.name}: asset {name} has no sha256 digest in the API")
        fetch(asset["browser_download_url"], content / name)
        _check_sha256(content / name, expected, name)


def _stage_archive(entry: Entry, work: Path, content: Path) -> None:
    archive = work / "archive"
    fetch(entry.source.format(version=entry.version), archive)
    if len(entry.digest) == 64:
        _check_sha256(archive, entry.digest, entry.name)
    if entry.registry:
        _check_registry(entry, archive, work)
    unpacked = work / "unpacked"
    unpacked.mkdir()
    _extract(archive, unpacked, entry)
    root = unpacked
    for _ in range(entry.strip):
        children = list(root.iterdir())
        if len(children) != 1 or not children[0].is_dir():
            raise InstallException(f"{entry.name}: cannot strip a leading folder")
        root = children[0]
    source = root / entry.sub_path
    if not source.is_dir():
        raise InstallException(f"{entry.name}: sub_path {entry.sub_path!r} not found in archive")
    _copy_tree(source, content, entry.include)


def _stage_git(entry: Entry, work: Path, content: Path) -> None:
    clone = work / "clone"
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    url = entry.source.format(version=entry.version)
    try:
        subprocess.run(
            [
                "git",
                "clone",
                "--quiet",
                "--depth",
                "1",
                "--branch",
                entry.version,
                url,
                str(clone),
            ],
            check=True,
            capture_output=True,
            text=True,
            env=env,
            timeout=600,
        )
        head = subprocess.run(
            ["git", "-C", str(clone), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as ex:
        detail = getattr(ex, "stderr", "") or ex
        raise InstallException(f"git clone failed for {url}: {detail}") from ex
    if head != entry.digest:
        raise InstallException(f"{entry.name}: tag {entry.version} is commit {head}, not {entry.digest}")
    source = clone / entry.sub_path
    if not source.is_dir():
        raise InstallException(f"{entry.name}: sub_path {entry.sub_path!r} not found in the repository")
    _copy_tree(source, content, entry.include)


def _write_font_css(entry: Entry, content: Path) -> None:
    face = entry.font_face
    font = content / face["file"]
    if not font.is_file():
        raise InstallException(f"{entry.name}: font file {face['file']} missing")
    local = PurePosixPath("/local") / PurePosixPath(entry.destination).relative_to("www") / entry.version / face["file"]
    css = (
        "@font-face {\n"
        f"  font-family: '{face['family']}';\n"
        "  font-style: normal;\n"
        f"  font-weight: {face['weight']};\n"
        "  font-display: swap;\n"
        f"  src: url('{local}') format('woff2');\n"
        "}\n"
    )
    (content / face["css"]).write_text(css)


def stage_entry(entry: Entry, work: Path) -> Path:
    """Download and verify one entry into a staging folder and return the content folder.

    entry: the manifest entry
    work: an empty staging folder for this entry
    """
    content = work / "content"
    content.mkdir()
    stagers = {
        "file": _stage_file,
        "release_assets": _stage_release_assets,
        "archive": _stage_archive,
        "git": _stage_git,
    }
    stagers[entry.kind](entry, work, content)
    if entry.font_face:
        _write_font_css(entry, content)
    if entry.entry and not (content / entry.entry).is_file():
        raise InstallException(f"{entry.name}: entry file {entry.entry} missing after install")
    return content


def swap_in(staged: Path, final: Path) -> None:
    """Replace a folder with a staged one by renames; restore the old one if the swap fails.

    staged: the new folder, on the same filesystem as final
    final: the folder to replace
    """
    final.parent.mkdir(parents=True, exist_ok=True)
    aside = final.with_name(final.name + ".old")
    shutil.rmtree(aside, ignore_errors=True)
    had_old = final.exists()
    if had_old:
        os.rename(final, aside)
    try:
        os.rename(staged, final)
    except OSError:
        if had_old:
            os.rename(aside, final)
        raise
    shutil.rmtree(aside, ignore_errors=True)


def _tree_hashes(folder: Path) -> dict[str, str]:
    """Map the relative path of each file below a folder to its hash; empty for a missing folder."""
    if not folder.is_dir():
        return {}
    return {
        item.relative_to(folder).as_posix(): _sha256_file(item)
        for item in sorted(folder.rglob("*"))
        if item.is_file() and "__pycache__" not in item.relative_to(folder).parts and item.suffix != ".pyc"
    }


def record_changes(paths: list[str]) -> None:
    """Append changed or removed paths, relative to the data folder, to the file named by CHANGED_FILE.

    paths: the paths to record; ignored if CHANGED_FILE is unset
    """
    target = os.environ.get("CHANGED_FILE")
    if not target or not paths:
        return
    with open(target, "a", encoding="utf-8") as stream:
        stream.writelines(f"{path}\n" for path in sorted(set(paths)))


def _outputs_present(entries: list[Entry], target: str, data: Path) -> bool:
    if target == "custom_components":
        return (data / CUSTOM_ROOT).is_dir()
    return all((data / e.destination / e.version).is_dir() for e in entries)


def _read_versions(done: Path, name: str) -> tuple[str, str]:
    """Return the recorded current and previous version of a component, empty if unknown."""
    path = done / f"{name}.versions"
    if not path.is_file():
        return "", ""
    current, _, previous = path.read_text().partition("\n")
    return current.strip(), previous.strip()


def _newest_other(component: Path, version: str) -> str:
    """Return the folder name of the newest version other than the given one, empty if none."""
    others = [p for p in component.iterdir() if p.is_dir() and p.name != version]
    return max(others, key=lambda p: p.stat().st_mtime).name if others else ""


def _versions_to_keep(done: Path, entry: Entry, data: Path) -> tuple[str, str]:
    """Return the version to keep as current and as previous for an entry.

    Without a record, the newest other folder counts as the previous one.
    """
    current, previous = _read_versions(done, entry.name)
    if current == entry.version:
        return current, previous
    if current:
        return entry.version, current
    component = data / entry.destination
    return entry.version, _newest_other(component, entry.version) if component.is_dir() else ""


def _install_www(entries: list[Entry], data: Path, state: Path, staging: Path, changes: list[str]) -> None:
    done = state / "components"
    done.mkdir(parents=True, exist_ok=True)
    installed = False
    for entry in entries:
        final = data / entry.destination / entry.version
        marker = done / f"{entry.name}.sha256"
        if final.is_dir() and marker.is_file() and marker.read_text() == entry.fingerprint():
            log(entry.target, f"{entry.name} {entry.version} already installed")
            continue
        log(entry.target, f"installing {entry.name} {entry.version}")
        versions = _versions_to_keep(done, entry, data)
        work = Path(tempfile.mkdtemp(dir=staging))
        swap_in(stage_entry(entry, work), final)
        changes.append(f"{entry.destination}/{entry.version}")
        marker.write_text(entry.fingerprint())
        (done / f"{entry.name}.versions").write_text("\n".join(versions) + "\n")
        installed = True
    changes.extend(_prune_www(entries, data, done, installed))


def _prune_www(entries: list[Entry], data: Path, done: Path, installed: bool) -> list[str]:
    """Remove old versions and return the removed paths.

    Per component the current and the previous version stay. Components that the manifest
    dropped stay until a run installs something.

    entries: the manifest entries of the target
    data: the Home Assistant data folder
    done: the state folder with the version records
    installed: whether this run installed anything
    """
    removed = []
    by_name = {PurePosixPath(e.destination).name: e for e in entries}
    root = data / WWW_ROOT
    for component in root.iterdir() if root.is_dir() else ():
        entry = by_name.get(component.name)
        if entry is None:
            if installed:
                shutil.rmtree(component, ignore_errors=True)
                (done / f"{component.name}.versions").unlink(missing_ok=True)
                removed.append(f"{WWW_ROOT}/{component.name}")
            continue
        keep = set(_versions_to_keep(done, entry, data))
        for version in component.iterdir():
            if version.name not in keep:
                shutil.rmtree(version, ignore_errors=True)
                removed.append(f"{WWW_ROOT}/{component.name}/{version.name}")
    return removed


def _install_custom(entries: list[Entry], data: Path, staging: Path, changes: list[str]) -> None:
    tree = staging / "tree"
    tree.mkdir()
    for entry in entries:
        log(entry.target, f"installing {entry.name} {entry.version}")
        content = stage_entry(entry, Path(tempfile.mkdtemp(dir=staging)))
        relative = PurePosixPath(entry.destination).relative_to(CUSTOM_ROOT)
        _copy_tree(content, tree / relative)
    (tree / "__init__.py").unlink(missing_ok=True)
    final = data / CUSTOM_ROOT
    for entry in entries:
        relative = PurePosixPath(entry.destination).relative_to(CUSTOM_ROOT)
        if _tree_hashes(final / relative) != _tree_hashes(tree / relative):
            changes.append(entry.destination)
    old_names = {item.name for item in final.iterdir()} if final.is_dir() else set()
    new_names = {item.name for item in tree.iterdir()}
    changes.extend(f"{CUSTOM_ROOT}/{name}" for name in old_names - new_names)
    swap_in(tree, final)


def install_target(entries: list[Entry], target: str, data: Path, state: Path) -> int:
    """Install one target; return 0 if unchanged, 1 if changed. Raise InstallException on failure.

    entries: the manifest entries of this target
    target: the target name
    data: the Home Assistant data folder
    state: the state folder holding the saved hash
    """
    current = target_hash(entries, target)
    saved = state / f"{target}.sha256"
    if saved.is_file() and saved.read_text().strip() == current and _outputs_present(entries, target, data):
        log(target, "manifest unchanged, skipping")
        return 0
    data.mkdir(parents=True, exist_ok=True)
    staging = data / STAGING
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    changes: list[str] = []
    try:
        try:
            if target == "www_components":
                _install_www(entries, data, state, staging, changes)
            else:
                _install_custom(entries, data, staging, changes)
        finally:
            record_changes(changes)
    except OSError as ex:
        raise InstallException(f"install failed: {ex}") from ex
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    saved.write_text(current + "\n")
    log(target, "done")
    return 1


def run(data: Path, source: Path, state: Path) -> int:
    """Install all targets and return the exit code.

    data: the Home Assistant data folder
    source: the repository root holding common/components/components.yaml
    state: the state folder
    """
    state.mkdir(parents=True, exist_ok=True)
    try:
        entries = load_entries(source / "common/components/components.yaml")
    except InstallException as ex:
        fail("components", str(ex))
        return 2
    code = 0
    for target in TARGETS:
        try:
            code = max(
                code,
                install_target([e for e in entries if e.target == target], target, data, state),
            )
        except InstallException as ex:
            fail(target, f"{ex}; keeping installed assets")
            code = 2
    return code


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run the installer and return the exit code.

    argv: the command line without the program name
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("data_path", type=Path)
    parser.add_argument("source_path", type=Path, nargs="?", default=Path("."))
    parser.add_argument("state_path", type=Path, nargs="?")
    args = parser.parse_args(argv)
    state = args.state_path or Path(tempfile.mkdtemp())
    try:
        code = run(args.data_path, args.source_path, state)
    # task boundary, an unexpected failure is reported as an error exit code
    except Exception as ex:
        fail("components", f"unexpected failure: {ex!r}")
        code = 2
    print(f"[prepare] exit code: {code} (0=unchanged, 1=changed, 2=error)")
    return code


if __name__ == "__main__":
    sys.exit(main())
