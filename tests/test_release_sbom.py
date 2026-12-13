"""Exercise the same SBOM gate command used before the release tag step."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

MATCH = {"name": "nocap", "versionInfo": "1.2.3"}


def _wheel(tmp_path: Path, metadata: str) -> Path:
    # The filename stays correct even when the embedded metadata is wrong.
    wheel = tmp_path / "nocap-1.2.3-py3-none-any.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("nocap-1.2.3.dist-info/METADATA", metadata)
    return wheel


def _spdx(packages: object) -> str:
    return json.dumps({"spdxVersion": "SPDX-2.3", "packages": packages})


def _gate(
    tmp_path: Path,
    document: str | None,
    *,
    version: str = "1.2.3",
    metadata: str = "Metadata-Version: 2.4\nName: nocap\nVersion: 1.2.3\n\n",
) -> subprocess.CompletedProcess[str]:
    wheel = _wheel(tmp_path, metadata)
    sbom = tmp_path / "nocap-1.2.3.spdx.json"
    if document is not None:
        sbom.write_text(document, encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "ci.gates.release_sbom", str(wheel), str(sbom), version],
        capture_output=True,
        check=False,
        text=True,
    )


def test_matching_package_passes(tmp_path: Path) -> None:
    result = _gate(tmp_path, _spdx([MATCH, {"name": "wheel-sbom-input"}]))
    assert result.returncode == 0, result.stderr
    assert "SPDX identifies nocap 1.2.3" in result.stdout


@pytest.mark.parametrize(
    ("document", "diagnostic"),
    [
        pytest.param(_spdx([{"name": "dist"}]), "does not identify nocap", id="dist-only"),
        pytest.param(_spdx([]), "does not identify nocap", id="empty-packages"),
        pytest.param(_spdx([{"name": "nocap"}]), "versionInfo", id="missing-version"),
        pytest.param(
            _spdx([{"name": "nocap", "versionInfo": "1.2.4"}]),
            "versionInfo",
            id="wrong-version",
        ),
        pytest.param(
            _spdx([{"name": "other", "versionInfo": "1.2.3"}]),
            "does not identify nocap",
            id="unrelated-package",
        ),
        pytest.param(
            _spdx([{"name": "nocap"}, {"name": "other", "versionInfo": "1.2.3"}]),
            "versionInfo",
            id="split-name-version",
        ),
        pytest.param(
            _spdx([MATCH, {"name": "nocap", "versionInfo": "1.2.4"}]),
            "versionInfo",
            id="contradictory-version",
        ),
        pytest.param("{broken", "cannot read SPDX JSON", id="invalid-json"),
        pytest.param(
            _spdx([MATCH]).replace(
                '"versionInfo": "1.2.3"', '"versionInfo": "1.2.4", "versionInfo": "1.2.3"'
            ),
            "duplicate key",
            id="duplicate-version-field",
        ),
        pytest.param(
            _spdx([MATCH, {"name": "other", "versionInfo": float("nan")}]),
            "invalid JSON constant",
            id="non-json-constant",
        ),
        pytest.param(None, "cannot read SPDX JSON", id="missing-output"),
        pytest.param('{"spdxVersion":"SPDX-2.3"}', "packages list", id="missing-packages"),
        pytest.param(_spdx([MATCH, None]), "package entry", id="bad-package-entry"),
        pytest.param(json.dumps({"packages": [MATCH]}), "SPDX-2.3", id="not-spdx"),
    ],
)
def test_bad_spdx_refuses_release(tmp_path: Path, document: str | None, diagnostic: str) -> None:
    result = _gate(tmp_path, document)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "release SBOM FAILED:" in result.stderr
    assert diagnostic in result.stderr


def test_requested_version_must_match_wheel_metadata(tmp_path: Path) -> None:
    result = _gate(tmp_path, _spdx([{"name": "nocap", "versionInfo": "1.2.4"}]), version="1.2.4")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "wheel metadata" in result.stderr
    assert "requested nocap 1.2.4" in result.stderr


def test_wheel_metadata_must_name_nocap(tmp_path: Path) -> None:
    result = _gate(tmp_path, _spdx([MATCH]), metadata="Name: other\nVersion: 1.2.3\n")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "wheel metadata" in result.stderr
    assert "requested nocap 1.2.3" in result.stderr
