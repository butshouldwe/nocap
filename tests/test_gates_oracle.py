"""Each oracle check rejects the fixture project that breaks it."""

from __future__ import annotations

from pathlib import Path

import pytest

from ci.gates.oracle import (
    O1_UNKNOWN_RULE,
    O2_RULE_WITHOUT_ROWS,
    O3_MISSING_FIXTURE,
    O4_FIXTURE_DOES_NOT_FAIL,
    check,
    declared_rules,
)

FIXTURES = Path(__file__).parent / "fixtures" / "oracle"

CASES: dict[str, str] = {
    "rule_without_row": O2_RULE_WITHOUT_ROWS,
    "unknown_rule": O1_UNKNOWN_RULE,
    "missing_fixture": O3_MISSING_FIXTURE,
    "fixture_passes": O4_FIXTURE_DOES_NOT_FAIL,
}


@pytest.mark.parametrize(("case", "code"), CASES.items())
def test_gate_rejects_its_fixture(case: str, code: str) -> None:
    root = FIXTURES / case
    findings, _ = check(root / "src" / f"fix_{case}", root / "table.json", root / "fixtures")
    assert code in {finding.code for finding in findings}


def test_empty_package_passes_with_zero_counts() -> None:
    findings, results = check(
        Path("src/nocap"), Path("tests/oracle/table.json"), Path("tests/oracle/fixtures")
    )
    assert findings == []
    assert results == []


def test_declares_only_scorer_rules() -> None:
    assert declared_rules(Path("src/nocap")) == {}
