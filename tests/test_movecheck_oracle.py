"""The frozen movecheck oracle drives the compare layer.

The oracle bundle under ``tests/fixtures/movecheck`` is frozen: its
``oracle.toml`` digest is pinned here, and the bundle's own self-check runs
unchanged. The CI oracle table at ``tests/oracle/table.json`` is generated from
the bundle's ``compare`` rows only; the rows for the later run-1, run-2 and
release layers stay in the bundle and are not adapted here.

Run this file with ``--write`` after a deliberate oracle change to regenerate
the table and the failing fixtures.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import TypedDict

import pytest

from nocap.movecheck import EXIT_CODES, Comparison, compare, score

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "tests" / "fixtures" / "movecheck"
TABLE = ROOT / "tests" / "oracle" / "table.json"
FIXTURES = ROOT / "tests" / "oracle" / "fixtures" / "movecheck"

# The freeze point named in ADR-072 amendment 2.
ORACLE_SHA256 = "c01adcc5ad3ea158d84bc08ef11d9a6481b3a055e5aa5203edbc91b7bbd34090"
LOCK_SHA256 = "3e318dd7cbc8c5cf9d004f0164892e72be64c25069eb4d05abe52f463b426c8d"

RULE = "nocap.movecheck.scorer:movecheck.compare"
SCORER = "nocap.movecheck.scorer:score"
OUTCOMES = {0: "pass", 1: "fail", 2: "no_result"}


class TableRow(TypedDict):
    """One row of the CI oracle table."""

    id: str
    rule: str
    scorer: str
    facts: dict[str, object]
    expected: str
    fixture: str
    fixture_expected: str


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"expected a table, got {type(value).__name__}")
    return value


def _text(mapping: dict[str, object], key: str, default: str | None = None) -> str:
    value = mapping.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value


def _oracle_rows() -> list[dict[str, object]]:
    data = _mapping(tomllib.loads((BUNDLE / "oracle.toml").read_text(encoding="utf-8")))
    raw = data.get("row")
    if not isinstance(raw, list):
        raise ValueError("oracle.toml has no [[row]] tables")
    return [_mapping(row) for row in raw]


def compare_rows() -> list[dict[str, object]]:
    """Return only the compare-layer oracle rows, in table order."""
    return [row for row in _oracle_rows() if row.get("layer") == "compare"]


def _pair_file(row_id: str, prefix: str) -> Path:
    matches = sorted((BUNDLE / "pairs" / row_id).glob(f"{prefix}.*"))
    if len(matches) != 1:
        raise ValueError(f"pairs/{row_id}: want one {prefix}.* file, found {len(matches)}")
    return matches[0]


def _facts(row_id: str, kind: str, rebind: list[str]) -> dict[str, object]:
    source = _pair_file(row_id, "source")
    destination = _pair_file(row_id, "destination")
    if kind == "data":
        encoding = "base64"
        left = base64.b64encode(source.read_bytes()).decode("ascii")
        right = base64.b64encode(destination.read_bytes()).decode("ascii")
    else:
        encoding = "text"
        left = source.read_text(encoding="utf-8")
        right = destination.read_text(encoding="utf-8")
    return {
        "source": left,
        "destination": right,
        "kind": kind,
        "rebind": rebind,
        "encoding": encoding,
    }


def _table_rows() -> list[TableRow]:
    rows: list[TableRow] = []
    for row in compare_rows():
        row_id = _text(row, "id")
        kind = _text(row, "kind", "module")
        rebind = row.get("rebind", [])
        if not isinstance(rebind, list) or not all(isinstance(name, str) for name in rebind):
            raise ValueError(f"{row_id}: rebind must be a list of strings")
        expect = row.get("expect")
        if not isinstance(expect, int) or expect not in OUTCOMES:
            raise ValueError(f"{row_id}: expect must be 0, 1 or 2")
        expected = OUTCOMES[expect]
        wrong = _wrong_outcome(expected)
        rows.append(
            {
                "id": row_id,
                "rule": RULE,
                "scorer": SCORER,
                "facts": _facts(row_id, kind, rebind),
                "expected": expected,
                "fixture": f"movecheck/{row_id}.py",
                "fixture_expected": wrong,
            }
        )
    return rows


def _wrong_outcome(expected: str) -> str:
    return "fail" if expected == "pass" else "pass"


def render_table(rows: list[TableRow]) -> str:
    """Render the CI table exactly as it is committed."""
    return json.dumps({"schema": 1, "rows": rows}, indent=2, sort_keys=True) + "\n"


def fixture_text(row: TableRow) -> str:
    """A fixture that returns an outcome other than the row's."""
    wrong = row["fixture_expected"]
    return (
        f'"""Oracle failing fixture for compare row {row["id"]}: it returns {wrong}."""\n'
        "\n"
        "from __future__ import annotations\n"
        "\n"
        "\n"
        "def score(_facts: object) -> str:\n"
        f'    return "{wrong}"\n'
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_bundle_is_the_frozen_oracle() -> None:
    assert _sha256(BUNDLE / "oracle.toml") == ORACLE_SHA256
    assert _sha256(BUNDLE / "scenarios.lock") == LOCK_SHA256


@pytest.mark.parametrize("row", compare_rows(), ids=[str(row["id"]) for row in compare_rows()])
def test_compare_matches_the_frozen_oracle(row: dict[str, object]) -> None:
    row_id = _text(row, "id")
    kind = _text(row, "kind", "module")
    rebind = row.get("rebind", [])
    if not isinstance(rebind, list):
        raise AssertionError(f"{row_id}: rebind must be a list")
    expect = row["expect"]
    if not isinstance(expect, int) or expect not in EXIT_CODES.values():
        raise AssertionError(f"{row_id}: expect must be 0, 1 or 2")
    source = _pair_file(row_id, "source").read_text(encoding="utf-8")
    destination = _pair_file(row_id, "destination").read_text(encoding="utf-8")
    result = compare(source, destination, kind=kind, rebind=[str(name) for name in rebind])
    assert result.exit_code == expect, result.detail
    token = row.get("transcript")
    if isinstance(token, str):
        assert any(token in line for line in result.transcript), result.transcript


def test_table_matches_the_frozen_oracle() -> None:
    assert TABLE.read_text(encoding="utf-8") == render_table(_table_rows())


def test_table_rows_are_the_declared_outcomes() -> None:
    data = _mapping(json.loads(TABLE.read_text(encoding="utf-8")))
    rows = data.get("rows")
    assert isinstance(rows, list)
    for raw in rows:
        row = _mapping(raw)
        assert score(row["facts"]) == row["expected"], row["id"]


def test_fixtures_are_the_expected_wrong_verdicts() -> None:
    rows = _table_rows()
    expected = {FIXTURES / f"{row['id']}.py" for row in rows}
    assert set(FIXTURES.glob("*.py")) == expected
    for row in rows:
        assert (FIXTURES / f"{row['id']}.py").read_text(encoding="utf-8") == fixture_text(row)


def test_gate_accepts_the_adapted_table() -> None:
    from ci.gates.oracle import check

    findings, results = check(ROOT / "src" / "nocap", TABLE, ROOT / "tests" / "oracle" / "fixtures")
    assert findings == []
    assert len(results) == len(compare_rows())
    assert all(row["ok"] is True for row in results)


@pytest.mark.slow
def test_bundle_self_check_passes_unchanged() -> None:
    completed = subprocess.run(
        [sys.executable, str(BUNDLE / "check_bundle.py")],
        cwd=BUNDLE,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "79 rows, 0 errors" in completed.stdout


def test_data_is_compared_as_bytes() -> None:
    equal = compare(b"\xff\x00", b"\xff\x00", kind="data")
    different = compare(b"\xff\x00", b"\xff\x01", kind="data")
    assert equal.outcome == "pass"
    assert equal.exit_code == 0
    assert different.outcome == "fail"
    assert different.exit_code == 1


def test_unreadable_input_is_no_result() -> None:
    assert compare(b"\xff", b"\xfe", kind="module").outcome == "no_result"
    assert compare("x = 1\n", "x = 1\n", kind="not-a-kind").outcome == "no_result"
    assert score({"source": 1, "destination": 2}) == "no_result"
    assert score("not facts") == "no_result"


def test_default_kind_is_module() -> None:
    result = compare("x = 1\n", "x = 1\n")
    assert result.outcome == "pass"
    assert result.detail == "equal after the declared removals"


def test_unknown_kind_is_named() -> None:
    result = compare("x = 1\n", "x = 1\n", kind="other")
    assert result.outcome == "no_result"
    assert "unknown kind 'other'" in result.detail


def test_non_utf8_and_parse_failures_name_their_side() -> None:
    source_text = compare(b"\xff", b"x = 1\n")
    assert source_text.outcome == "no_result"
    assert "not UTF-8 text" in source_text.detail
    destination_text = compare(b"x = 1\n", b"\xff")
    assert destination_text.outcome == "no_result"
    assert "not UTF-8 text" in destination_text.detail
    source_parse = compare("def (:\n", "x = 1\n")
    assert source_parse.outcome == "no_result"
    assert source_parse.detail.startswith("source does not parse")
    destination_parse = compare("x = 1\n", "def (:\n")
    assert destination_parse.outcome == "no_result"
    assert destination_parse.detail.startswith("destination does not parse")


def test_fail_detail_names_the_first_differing_lines() -> None:
    for row_id in ("C20", "C22", "C23", "C24"):
        source = _pair_file(row_id, "source").read_text(encoding="utf-8")
        destination = _pair_file(row_id, "destination").read_text(encoding="utf-8")
        result = compare(source, destination)
        assert result.outcome == "fail"
        assert re.fullmatch(
            r"first difference: source line \d+, destination line \d+", result.detail
        ), result.detail
    added_tail = compare("x = 1\n", "x = 1\ny = 2\n")
    assert added_tail.detail == "first difference: source no source statement, destination line 2"
    removed_tail = compare("x = 1\ny = 2\n", "x = 1\n")
    assert (
        removed_tail.detail
        == "first difference: source line 2, destination no destination statement"
    )
    assert _compare_pair("C20").detail == ("first difference: source line 16, destination line 16")


def test_operator_difference_uses_the_enclosing_expression() -> None:
    result = compare("x = (\n    a + b\n)", "\nx = (\n    a - b\n)")
    assert result.detail == "first difference: source line 2, destination line 3"


def test_first_difference_helpers_report_the_first_item() -> None:
    from nocap.movecheck.scorer import _first_list_difference, _where

    enclosing = ("line 2", "line 3")
    assert _first_list_difference([1], [1], enclosing) is None
    assert _first_list_difference([1, 2], [1, 3], enclosing) == enclosing
    assert _first_list_difference([ast.Lt()], [], enclosing) == (
        "line 2",
        "no destination statement",
    )
    assert _first_list_difference([], [ast.Lt()], enclosing) == ("no source statement", "line 3")
    assert _where(ast.Load(), "line 2") == "line 2"


def test_optional_ast_field_none_on_one_side_is_a_difference() -> None:
    # ``Return.value`` is None on the bare return and a node on the other side.
    # The comparison must report the difference, never raise on the None side.
    result = compare("def f():\n    return\n", "def f():\n    return 1\n")
    assert result.outcome == "fail"
    assert result.detail == "first difference: source line 2, destination line 2"


def test_optional_ast_list_item_none_on_one_side_is_a_difference() -> None:
    # ``arguments.kw_defaults`` holds None beside a node when only one side
    # supplies a keyword-only default. That is a difference, not a crash.
    result = compare("def f(*, x):\n    pass\n", "def f(*, x=1):\n    pass\n")
    assert result.outcome == "fail"
    assert result.detail == "first difference: source line 1, destination line 1"


def test_a_kind_that_cannot_be_hashed_is_no_result() -> None:
    # Facts may carry an invalid kind. A list is unhashable, so it must be
    # rejected as no result before the comparison ever inspects it.
    facts = {"source": "x = 1\n", "destination": "x = 1\n", "kind": []}
    assert score(facts) == "no_result"


def test_data_detail_names_the_byte_or_the_shorter_file() -> None:
    differing = compare(b"\xff\x00", b"\xff\x01", kind="data")
    assert differing.outcome == "fail"
    assert "first differing byte 1" in differing.detail
    shorter = compare(b"\xff", b"\xff\x00", kind="data")
    assert shorter.outcome == "fail"
    assert "one file is shorter: 1 bytes against 2 bytes" in shorter.detail
    text = compare("abc", "abc", kind="data")
    assert text.outcome == "pass"
    assert text.detail == "equal bytes"


def test_transcript_names_both_sides_of_an_import_change() -> None:
    result = _compare_pair("C03")
    assert result.outcome == "pass"
    assert "import added: import os" in result.transcript
    assert "import removed: from pathlib import Path" in result.transcript
    assert "import added: import json" not in result.transcript
    assert "import removed: import json" not in result.transcript


def test_transcript_names_both_rebind_values() -> None:
    result = _compare_pair("C09", rebind=["TOOL"])
    assert result.outcome == "pass"
    assert any(
        line.startswith("rebind TOOL:") and "tool.py" in line and "nocap" in line
        for line in result.transcript
    ), result.transcript
    annotated = compare("TOOL: str = 'a'\n", "TOOL: str = 'b'\n", rebind=["TOOL"])
    assert annotated.outcome == "pass"
    assert any(
        line.startswith("rebind TOOL:") and "'a'" in line and "'b'" in line
        for line in annotated.transcript
    ), annotated.transcript


def test_transcript_names_a_one_sided_rebind_and_skips_absent_names() -> None:
    result = compare("TOOL = 1\nOTHER = 2\n", "OTHER = 3\n", rebind=["ABSENT", "TOOL"])
    assert result.outcome == "fail"
    assert any(
        line.startswith("rebind TOOL:") and "source = 1" in line and "destination = absent" in line
        for line in result.transcript
    ), result.transcript
    assert not any(line.startswith("rebind ABSENT:") for line in result.transcript)


def test_transcript_names_a_rebind_under_a_module_level_if() -> None:
    source = "ready = True\nif ready:\n    TOOL = 1\n"
    destination = "ready = True\nif ready:\n    TOOL = 2\n"
    result = compare(source, destination, rebind=["TOOL"])
    assert result.outcome == "pass"
    assert "rebind TOOL: source = 1; destination = 2" in result.transcript


def test_transcript_names_every_repeated_rebind_value() -> None:
    source = "TOOL = 1\nTOOL = 2\n"
    destination = "TOOL = 3\nTOOL = 4\n"
    result = compare(source, destination, rebind=["TOOL"])
    assert result.outcome == "pass"
    assert "rebind TOOL: source = 1 -> 2; destination = 3 -> 4" in result.transcript


def test_only_a_single_name_assignment_is_a_declared_rebind() -> None:
    result = compare("TOOL = OTHER = 1\n", "TOOL = OTHER = 2\n", rebind=["TOOL"])
    assert result.outcome == "fail"
    assert not any(line.startswith("rebind TOOL:") for line in result.transcript)


def test_function_scope_traversal_cleans_every_nested_body() -> None:
    source = (
        "def f(v):\n"
        "    if v:\n"
        "        pass\n"
        "    else:\n"
        "        x: int = 0\n"
        "    try:\n"
        "        pass\n"
        "    except Exception:\n"
        "        y: int = 1\n"
        "    finally:\n"
        "        z: int = 2\n"
        "    match v:\n"
        "        case 1:\n"
        "            w: int = 3\n"
        "    return 0\n"
    )
    destination = (
        "def f(v):\n"
        "    if v:\n"
        "        pass\n"
        "    else:\n"
        "        x = 0\n"
        "    try:\n"
        "        pass\n"
        "    except Exception:\n"
        "        y = 1\n"
        "    finally:\n"
        "        z = 2\n"
        "    match v:\n"
        "        case 1:\n"
        "            w = 3\n"
        "    return 0\n"
    )
    assert compare(source, destination).outcome == "pass"


def test_a_changed_handler_body_is_not_equal() -> None:
    source = (
        "def f():\n    try:\n        pass\n    except Exception:\n        y = 1\n    return 0\n"
    )
    destination = (
        "def f():\n    try:\n        pass\n    except Exception:\n        y = 2\n    return 0\n"
    )
    assert compare(source, destination).outcome == "fail"


def test_a_changed_case_body_is_not_equal() -> None:
    source = "def f(v):\n    match v:\n        case 1:\n            z = 2\n    return 0\n"
    destination = "def f(v):\n    match v:\n        case 1:\n            z = 3\n    return 0\n"
    assert compare(source, destination).outcome == "fail"


def test_malformed_facts_are_no_result() -> None:
    assert score({"source": "x = 1\n", "destination": 1}) == "no_result"
    assert score({"source": "x = 1\n", "destination": "x = 1\n", "rebind": "TOOL"}) == "no_result"
    assert (
        score(
            {
                "source": "!!!!",
                "destination": "YWJj",
                "kind": "data",
                "encoding": "base64",
            }
        )
        == "no_result"
    )


def _compare_pair(row_id: str, rebind: list[str] | None = None) -> Comparison:
    source = _pair_file(row_id, "source").read_text(encoding="utf-8")
    destination = _pair_file(row_id, "destination").read_text(encoding="utf-8")
    return compare(source, destination, rebind=rebind or [])


def main(argv: list[str]) -> int:
    if argv != ["--write"]:
        print("usage: python tests/test_movecheck_oracle.py --write")
        return 2
    rows = _table_rows()
    TABLE.write_text(render_table(rows), encoding="utf-8")
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for row in rows:
        (FIXTURES / f"{row['id']}.py").write_text(fixture_text(row), encoding="utf-8")
    print(f"wrote {len(rows)} rows to {TABLE.relative_to(ROOT)} and {FIXTURES.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
