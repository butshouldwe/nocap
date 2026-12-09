"""The package itself: an empty step-0 released by the gates, not by hope."""

from __future__ import annotations

import tomllib
from pathlib import Path

import nocap


def test_version_is_a_string() -> None:
    assert isinstance(nocap.__version__, str)


def test_declares_no_runtime_dependencies() -> None:
    data = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["dependencies"] == []


def test_python_floor_is_311() -> None:
    data = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["requires-python"] == ">=3.11"
