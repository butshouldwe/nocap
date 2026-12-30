"""Declared-mutant and tool-gate failure paths, each from a fixture."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ci.gates.mutation import (
    M1_SURVIVOR,
    M2_UNLISTED_SURVIVOR,
    M3_STALE_EQUIVALENT,
    M4_EMPTY_REASON,
    M8_UNKNOWN_STATUS,
    MutantResult,
    check_declared,
    check_tool,
    judge_results,
    judge_survivors,
    load_declared,
    main,
    parse_results,
    parse_survivors,
    scorer_files,
)

FIXTURES = Path(__file__).parent / "fixtures" / "mutation"


@pytest.mark.parametrize(("case", "killed"), [("killed", True), ("survivor", False)])
def test_declared_gate(case: str, killed: bool) -> None:
    root = FIXTURES / case
    mutants, schema_findings = load_declared(root / "mutants" / "declared.toml")
    assert schema_findings == []
    assert len(mutants) == 1
    findings = check_declared(root, mutants)
    survivor_findings = [finding for finding in findings if finding.code == M1_SURVIVOR]
    assert bool(survivor_findings) is not killed
    if not killed:
        assert "revert-never-fail" in survivor_findings[0].detail


def test_declared_summary_counts_survivors(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--declared", "--root", str(FIXTURES / "survivor")]
    assert main(args) == 1
    assert "1 mutant(s), 1 survivor(s)" in capsys.readouterr().out
    assert main([*args, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["survivors"] == 1


def test_tool_gate_rejects_an_unlisted_survivor() -> None:
    survivors = parse_survivors(
        "nocap.scorer.x_score__mutmut_3: survived\nnocap.scorer.x_score__mutmut_1: killed\n"
    )
    assert survivors == ["nocap.scorer.x_score__mutmut_3"]
    findings = judge_survivors(survivors, {})
    assert [finding.code for finding in findings] == [M2_UNLISTED_SURVIVOR]


def test_tool_gate_accepts_a_listed_survivor() -> None:
    survivors = ["nocap.scorer.x_score__mutmut_3"]
    assert judge_survivors(survivors, {"nocap.scorer.x_score__mutmut_3": "same string"}) == []


def test_tool_gate_rejects_a_stale_entry() -> None:
    findings = judge_survivors([], {"nocap.scorer.gone__mutmut_9": "was equivalent"})
    assert [finding.code for finding in findings] == [M3_STALE_EQUIVALENT]


def test_equivalent_entry_needs_a_reason(tmp_path: Path) -> None:
    equivalent = tmp_path / "equivalent.toml"
    equivalent.write_text(
        'schema = 1\n\n[[equivalent]]\nid = "nocap.scorer.x__mutmut_1"\nreason = "  "\n'
    )
    from ci.gates.mutation import load_equivalent

    listed, findings = load_equivalent(equivalent)
    assert listed == {"nocap.scorer.x__mutmut_1": ""}
    assert [finding.code for finding in findings] == [M4_EMPTY_REASON]


def test_real_package_scorer_modules() -> None:
    assert scorer_files(Path("pyproject.toml")) == [Path("src/nocap/movecheck/scorer.py")]


MUTMUT_PROJECT = """\
[project]
name = "mp"
version = "0.0.0"
requires-python = ">=3.11"
dependencies = []

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.mutmut]
source_paths = ["mp.py"]
pytest_add_cli_args_test_selection = ["test_mp.py"]
mutants_dir = ".mutmut"
"""


@pytest.mark.slow
def test_tool_gate_runs_mutmut_and_names_survivors(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(MUTMUT_PROJECT)
    (tmp_path / "mp.py").write_text("def verdict(x: int) -> bool:\n    return x > 0\n")
    (tmp_path / "test_mp.py").write_text(
        "from mp import verdict\n\n\ndef test_positive() -> None:\n    assert verdict(5)\n"
    )

    findings, counts = check_tool(tmp_path, tmp_path / "pyproject.toml")
    survivors = [
        finding.detail.split(":")[0] for finding in findings if finding.code == M2_UNLISTED_SURVIVOR
    ]
    assert counts["files"] == 1
    assert survivors, findings

    equivalent = tmp_path / "mutants" / "equivalent.toml"
    equivalent.parent.mkdir()
    equivalent.write_text(
        "schema = 1\n\n"
        + "\n\n".join(
            f'[[equivalent]]\nid = "{survivor}"\n'
            'reason = "boundary mutation the tests do not distinguish"'
            for survivor in survivors
        )
        + "\n"
    )
    assert check_tool(tmp_path, tmp_path / "pyproject.toml")[0] == []


def test_parse_results_keeps_untested_mutants() -> None:
    parsed = parse_results(
        "mp.x__mutmut_1: survived\nmp.y__mutmut_2: no tests\nmp.z__mutmut_3: killed\n"
    )
    assert [entry.id for entry in parsed] == [
        "mp.x__mutmut_1",
        "mp.y__mutmut_2",
        "mp.z__mutmut_3",
    ]
    assert [entry.status for entry in parsed] == ["survived", "no tests", "killed"]


def test_tool_gate_rejects_an_untested_mutant() -> None:
    findings = judge_results([MutantResult("mp.y__mutmut_2", "no tests")], {})
    assert [finding.code for finding in findings] == [M8_UNKNOWN_STATUS]
    assert "no tests" in findings[0].detail


def test_tool_gate_rejects_an_unrecognised_status() -> None:
    findings = judge_results([MutantResult("mp.y__mutmut_2", "timed out")], {})
    assert [finding.code for finding in findings] == [M8_UNKNOWN_STATUS]


@pytest.mark.slow
def test_tool_gate_fails_when_a_function_has_no_tests(tmp_path: Path) -> None:
    root = tmp_path / "untested"
    shutil.copytree(FIXTURES / "untested", root)

    findings, counts = check_tool(root, root / "pyproject.toml")
    assert M8_UNKNOWN_STATUS in {finding.code for finding in findings}, findings
    assert counts["untested"] >= 1
