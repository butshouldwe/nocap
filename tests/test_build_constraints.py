"""Each build-lock check rejects the fixture that breaks it.

The gate itself lives in ``ci/gates/buildconstraints.py``; the repository must
pass it, and a fixture must fail on the check it targets.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ci.gates.buildconstraints import (
    B1_UNPINNED,
    B2_MISSING_HASH,
    B3_PIN_SOURCES_DISAGREE,
    build_requirements,
    check,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "buildconstraints"

CASES: dict[str, str] = {
    "unhashed": B2_MISSING_HASH,
    "drift": B3_PIN_SOURCES_DISAGREE,
    "unpinned": B1_UNPINNED,
}


def test_repository_release_build_is_locked() -> None:
    assert check(ROOT / "pyproject.toml", ROOT / "build-constraints.txt") == []


def test_hatchling_is_a_build_requirement() -> None:
    assert "hatchling" in build_requirements(ROOT / "pyproject.toml")


@pytest.mark.parametrize(("case", "code"), CASES.items())
def test_gate_rejects_its_fixture(case: str, code: str) -> None:
    root = FIXTURES / case
    findings = check(root / "pyproject.toml", root / "build-constraints.txt")
    assert code in {finding.code for finding in findings}
