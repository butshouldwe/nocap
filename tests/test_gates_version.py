"""The version gate refuses each way two declarations can disagree."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ci.gates.version import (
    V1_VERSION_MISMATCH,
    V2_BAD_FORMAT,
    V3_VERSION_NOT_FORWARD,
    V4_UNREADABLE_BASE,
    check,
)

GOOD_INIT = '__version__ = "{version}"\n__all__ = ["__version__"]\n'


def _project(tmp_path: Path, project: str, init: str) -> tuple[Path, Path]:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f'[project]\nname = "nocap"\nversion = "{project}"\n')
    module = tmp_path / "nocap"
    module.mkdir()
    init_path = module / "__init__.py"
    init_path.write_text(init)
    return pyproject, init_path


def test_matching_versions_pass(tmp_path: Path) -> None:
    pyproject, init = _project(tmp_path, "1.2.3", GOOD_INIT.format(version="1.2.3"))
    assert check(pyproject, init) == []


def test_disagreement_fails(tmp_path: Path) -> None:
    pyproject, init = _project(tmp_path, "1.2.3", GOOD_INIT.format(version="1.2.4"))
    assert [finding.code for finding in check(pyproject, init)] == [V1_VERSION_MISMATCH]


def test_bad_format_fails(tmp_path: Path) -> None:
    pyproject, init = _project(tmp_path, "1.2", GOOD_INIT.format(version="1.2"))
    assert [finding.code for finding in check(pyproject, init)] == [V2_BAD_FORMAT]


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_version_must_move_forward(tmp_path: Path) -> None:
    pyproject, init = _project(tmp_path, "1.2.3", GOOD_INIT.format(version="1.2.3"))
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "test")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    init.write_text(GOOD_INIT.format(version="1.2.2"))
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "nocap"\nversion = "1.2.2"\n')

    findings = check(pyproject, init, "HEAD", cwd=tmp_path)
    assert [finding.code for finding in findings] == [V3_VERSION_NOT_FORWARD]


def test_missing_base_ref_fails_closed(tmp_path: Path) -> None:
    pyproject, init = _project(tmp_path, "1.2.3", GOOD_INIT.format(version="1.2.3"))
    _git(tmp_path, "init", "-q", "-b", "main")
    findings = check(pyproject, init, "origin/main", cwd=tmp_path)
    assert [finding.code for finding in findings] == [V4_UNREADABLE_BASE]


def test_unparsable_init_fails(tmp_path: Path) -> None:
    pyproject, init = _project(tmp_path, "1.2.3", "VERSION = '1.2.3'\n")
    codes = {finding.code for finding in check(pyproject, init)}
    assert codes == {V1_VERSION_MISMATCH}


@pytest.mark.parametrize("version", ["0.0.0", "1.0.0"])
def test_repository_declarations_agree(version: str) -> None:
    assert check(Path("pyproject.toml"), Path("src/nocap/__init__.py"), None) == []
