"""Each D1 check rejects its fixture, and the real package passes."""

from __future__ import annotations

from pathlib import Path

import pytest

from ci.gates.scope import (
    S1_IO_IMPORT,
    S1_OPEN_CALL,
    S2_ENV_READ,
    S2_NETWORK_IMPORT,
    S3_THIRD_PARTY_IMPORT,
    S4_UNDECLARED_KIND,
    check_source,
    check_tree,
)

FIXTURES = Path(__file__).parent / "fixtures" / "scope"

CASES: dict[str, set[str]] = {
    "scorer_io_import.py": {S1_IO_IMPORT},
    "scorer_open_call.py": {S1_OPEN_CALL},
    "runner_network_import.py": {S2_NETWORK_IMPORT},
    "module_env_read.py": {S2_ENV_READ},
    "module_env_dynamic.py": {S2_ENV_READ},
    "module_third_party.py": {S3_THIRD_PARTY_IMPORT},
    "module_no_kind.py": {S4_UNDECLARED_KIND},
}


@pytest.mark.parametrize(("name", "expected"), CASES.items())
def test_gate_rejects_its_fixture(name: str, expected: set[str]) -> None:
    path = FIXTURES / name
    findings = check_source(path.read_text(encoding="utf-8"), str(path))
    assert {finding.code for finding in findings} == expected


def test_clean_runner_passes() -> None:
    path = FIXTURES / "runner_clean.py"
    assert check_source(path.read_text(encoding="utf-8"), str(path)) == []


def test_clean_scorer_passes() -> None:
    path = FIXTURES / "scorer_clean.py"
    assert check_source(path.read_text(encoding="utf-8"), str(path)) == []


def test_real_package_passes() -> None:
    assert check_tree(Path("src/nocap")) == []


def test_allowlist_admits_a_declared_name() -> None:
    source = 'MODULE_KIND = "runner"\nimport os\nTOKEN = os.environ["DECLARED"]\n'
    assert check_source(source, "runner.py", env_allowlist=frozenset({"DECLARED"})) == []
