"""The version manifest binds every shipped path to its bytes.

Version 0.0.1 moves nothing. The manifest lists every path this release adds or
changes under ``src/`` and ``tests/`` as kind ``own`` and carries the Git blob
id of each destination file. The manifest itself is not an entry.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

from nocap import __version__

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "src" / "nocap" / "_moves" / "0.0.1.toml"


def blob_id(data: bytes) -> str:
    """Return the SHA-1 Git blob id of ``data``."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _entries() -> list[dict[str, object]]:
    data = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["schema"] == 1
    assert data["version"] == __version__ == "0.0.1"
    raw = data["entry"]
    assert isinstance(raw, list)
    entries: list[dict[str, object]] = []
    for entry in raw:
        assert isinstance(entry, dict)
        entries.append(entry)
    return entries


def test_manifest_entries_are_own_and_unique() -> None:
    entries = _entries()
    destinations = [str(entry["destination"]) for entry in entries]
    assert len(set(destinations)) == len(destinations)
    assert MANIFEST.relative_to(ROOT).as_posix() not in destinations
    for entry in entries:
        assert entry["kind"] == "own"
        assert "source_repository" not in entry
        assert "source_commit" not in entry
        assert "source_path" not in entry
        assert "source_blob" not in entry


def test_manifest_covers_the_new_layer_and_the_frozen_oracle() -> None:
    destinations = {str(entry["destination"]) for entry in _entries()}
    assert "src/nocap/movecheck/scorer.py" in destinations
    assert "src/nocap/movecheck/__init__.py" in destinations
    assert "tests/fixtures/movecheck/oracle.toml" in destinations
    assert "tests/oracle/table.json" in destinations


def test_every_manifest_blob_matches_its_file() -> None:
    for entry in _entries():
        path = ROOT / str(entry["destination"])
        assert path.is_file(), entry["destination"]
        assert entry["destination_blob"] == blob_id(path.read_bytes()), entry["destination"]


def _wheel_member_sources(tmp_path: Path) -> set[str]:
    """Return the repository path of every member the built wheel ships."""
    uv = shutil.which("uv")
    assert uv is not None, "uv is required to build the release wheel"
    out = tmp_path / "dist"
    completed = subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    wheels = sorted(out.glob("nocap-*.whl"))
    assert len(wheels) == 1, [path.name for path in wheels]
    with zipfile.ZipFile(wheels[0]) as archive:
        members = [name for name in archive.namelist() if not name.endswith("/")]
    return {f"src/{name}" for name in members if ".dist-info/" not in name}


def test_manifest_covers_every_shipped_wheel_member(tmp_path: Path) -> None:
    # The inventory is judged against the wheel the build actually ships, so a
    # file the build adds without a manifest entry fails here. The manifest
    # itself is the inventory and is not one of its own entries.
    destinations = {str(entry["destination"]) for entry in _entries()}
    shipped = _wheel_member_sources(tmp_path)
    shipped.discard(MANIFEST.relative_to(ROOT).as_posix())
    assert sorted(shipped - destinations) == []
