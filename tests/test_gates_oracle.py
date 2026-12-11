"""Each oracle check rejects the fixture project that breaks it."""

from __future__ import annotations

from pathlib import Path

import pytest

from ci.gates.oracle import (
    O1_UNKNOWN_RULE,
    O2_RULE_WITHOUT_ROWS,
    O3_MISSING_FIXTURE,
    O4_FIXTURE_DOES_NOT_FAIL,
    O11_ROW_TARGET_MISMATCH,
    check,
    declared_rules,
)

FIXTURES = Path(__file__).parent / "fixtures" / "oracle"
ROOT = Path(__file__).resolve().parents[1]

CASES: dict[str, str] = {
    "rule_without_row": O2_RULE_WITHOUT_ROWS,
    "unknown_rule": O1_UNKNOWN_RULE,
    "missing_fixture": O3_MISSING_FIXTURE,
    "fixture_passes": O4_FIXTURE_DOES_NOT_FAIL,
    "row_target_mismatch": O11_ROW_TARGET_MISMATCH,
}


@pytest.mark.parametrize(("case", "code"), CASES.items())
def test_gate_rejects_its_fixture(case: str, code: str) -> None:
    root = FIXTURES / case
    findings, _ = check(root / "src" / f"fix_{case}", root / "table.json", root / "fixtures")
    assert code in {finding.code for finding in findings}


def test_package_oracle_rows_pass() -> None:
    findings, results = check(
        ROOT / "src" / "nocap",
        ROOT / "tests" / "oracle" / "table.json",
        ROOT / "tests" / "oracle" / "fixtures",
    )
    assert findings == []
    assert len(results) == 38


def test_declares_scorer_rules() -> None:
    assert declared_rules(Path("src/nocap")) == {
        "nocap.movecheck.scorer:movecheck.compare": "nocap.movecheck.scorer:score"
    }


def test_row_target_must_be_the_declared_callable() -> None:
    root = FIXTURES / "row_target_mismatch"
    findings, results = check(
        root / "src" / "fix_row_target_mismatch", root / "table.json", root / "fixtures"
    )
    codes = [finding.code for finding in findings]
    assert codes.count(O11_ROW_TARGET_MISMATCH) == 3
    assert all(row["ok"] is False for row in results)
