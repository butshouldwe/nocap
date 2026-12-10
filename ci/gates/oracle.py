"""The frozen oracle-table gate (ADR-072 D3.3).

A row maps recorded facts to the outcome a scorer must return, and names a
failing fixture: a module whose ``score`` returns something else. Both halves
run, so a row proves the scorer's rule and the fixture proves the row can
fail.

A scorer module declares its kind and its rule names::

    MODULE_KIND = "scorer"
    RULES = ("blank_facts",)

The gate holds four things together:

- every declared rule has a row for every outcome class (``pass``, ``fail``,
  ``no_result``);
- every row names a rule that exists, and the file it names exists;
- the row's scorer is the callable that declares the rule, so a row cannot
  name a rule and then exercise some other function;
- the scorer returns the row's expected outcome, and the fixture does not;
- row ids are unique.

On the empty step-0 package there are no rules and no rows, so the gate passes
with counts of zero. ``tests/test_gates_oracle.py`` runs the gate against
fixture projects that break each check.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from ci.gates.scope import KIND_SCORER, _module_kind

OUTCOMES = ("pass", "fail", "no_result")
RULES_ASSIGNMENT = "RULES"

O1_UNKNOWN_RULE = "O1_UNKNOWN_RULE"
O2_RULE_WITHOUT_ROWS = "O2_RULE_WITHOUT_ROWS"
O3_MISSING_FIXTURE = "O3_MISSING_FIXTURE"
O4_FIXTURE_DOES_NOT_FAIL = "O4_FIXTURE_DOES_NOT_FAIL"
O5_MISSING_OUTCOME = "O5_MISSING_OUTCOME"
O6_BAD_SCHEMA = "O6_BAD_SCHEMA"
O7_FIXTURE_ERROR = "O7_FIXTURE_ERROR"
O8_DUPLICATE_ROW = "O8_DUPLICATE_ROW"
O9_SCORER_FAILED = "O9_SCORER_FAILED"
O10_SCORER_WRONG = "O10_SCORER_WRONG"
O11_ROW_TARGET_MISMATCH = "O11_ROW_TARGET_MISMATCH"

_REPORT_VERSION = 1


@dataclass(frozen=True)
class Finding:
    code: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail}


@dataclass(frozen=True)
class Row:
    id: str
    rule: str
    scorer: str
    facts: object
    expected: str
    fixture: str
    fixture_expected: str


def declared_rules(package: Path) -> dict[str, str]:
    """Return {rule id: callable path} for every scorer module in ``package``.

    A rule id is ``<module>.<name>``; the callable path is ``<module>:score``.
    """
    import ast

    package_dir = package.name
    found: dict[str, str] = {}
    for file in sorted(package.rglob("*.py")):
        if file.name == "__init__.py":
            continue
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        if _module_kind(tree) != KIND_SCORER:
            continue
        dotted = f"{package_dir}." + ".".join(file.relative_to(package).with_suffix("").parts)
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == RULES_ASSIGNMENT
                and isinstance(node.value, (ast.Tuple, ast.List))
            ):
                for element in node.value.elts:
                    if isinstance(element, ast.Constant) and isinstance(element.value, str):
                        found[f"{dotted}:{element.value}"] = f"{dotted}:score"
    return found


def _load_rows(table: Path) -> tuple[list[Row], list[Finding]]:
    findings: list[Finding] = []
    try:
        data = json.loads(table.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [Finding(O6_BAD_SCHEMA, f"{table} does not exist")]
    except json.JSONDecodeError as error:
        return [], [Finding(O6_BAD_SCHEMA, f"{table} is not JSON: {error}")]
    if not isinstance(data, dict) or data.get("schema") != 1:
        return [], [Finding(O6_BAD_SCHEMA, "expected {'schema': 1, 'rows': [...]}")]

    raw_rows = data.get("rows")
    if not isinstance(raw_rows, list):
        return [], [Finding(O6_BAD_SCHEMA, "'rows' must be a list")]

    rows: list[Row] = []
    required = ("id", "rule", "scorer", "facts", "expected", "fixture", "fixture_expected")
    for index, raw in enumerate(raw_rows):
        if not isinstance(raw, dict) or any(key not in raw for key in required):
            findings.append(Finding(O6_BAD_SCHEMA, f"row {index} needs {', '.join(required)}"))
            continue
        if raw["expected"] not in OUTCOMES or raw["fixture_expected"] not in OUTCOMES:
            findings.append(Finding(O6_BAD_SCHEMA, f"row {index} has an unknown outcome"))
            continue
        rows.append(
            Row(
                id=str(raw["id"]),
                rule=str(raw["rule"]),
                scorer=str(raw["scorer"]),
                facts=raw["facts"],
                expected=str(raw["expected"]),
                fixture=str(raw["fixture"]),
                fixture_expected=str(raw["fixture_expected"]),
            )
        )
    return rows, findings


def _import_callable(spec: str, package_parent: Path) -> Callable[[object], object]:
    module_name, _, attribute = spec.partition(":")
    if str(package_parent) not in sys.path:
        sys.path.insert(0, str(package_parent))
    module = importlib.import_module(module_name)
    return cast(Callable[[object], object], getattr(module, attribute))


_FIXTURE_NAME = re.compile(r"[^A-Za-z0-9_]")


def _run_fixture(path: Path, facts: object) -> str:
    name = "_nocap_fixture_" + _FIXTURE_NAME.sub("_", path.stem)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.score(facts)
    if not isinstance(result, str):
        raise TypeError(f"{path} returned {type(result).__name__}, not an outcome string")
    return result


def check(
    package: Path, table: Path, fixtures_root: Path
) -> tuple[list[Finding], list[dict[str, object]]]:
    """Run the gate. Returns (findings, row results)."""
    rules = declared_rules(package)
    rows, findings = _load_rows(table)
    package_parent = package.parent

    seen_ids: set[str] = set()
    covered: dict[str, set[str]] = {rule: set() for rule in rules}
    for row in rows:
        if row.id in seen_ids:
            findings.append(Finding(O8_DUPLICATE_ROW, f"row id {row.id} appears twice"))
        seen_ids.add(row.id)
        if row.rule not in rules:
            findings.append(Finding(O1_UNKNOWN_RULE, f"row {row.id} names {row.rule}"))
        else:
            covered[row.rule].add(row.expected)

    for rule, outcomes in covered.items():
        for outcome in OUTCOMES:
            if outcome not in outcomes:
                findings.append(
                    Finding(O5_MISSING_OUTCOME, f"rule {rule} has no row for outcome {outcome}")
                )
    for rule in rules:
        if not covered[rule]:
            findings.append(Finding(O2_RULE_WITHOUT_ROWS, f"rule {rule} has no rows"))

    results: list[dict[str, object]] = []
    for row in rows:
        ok = True
        actual: str | None = None
        if row.rule in rules:
            target = rules[row.rule]
            if row.scorer != target:
                findings.append(
                    Finding(
                        O11_ROW_TARGET_MISMATCH,
                        f"row {row.id} names {row.scorer}, but rule {row.rule} "
                        f"is declared by {target}",
                    )
                )
                ok = False
            else:
                try:
                    scorer = _import_callable(row.scorer, package_parent)
                    actual = str(scorer(row.facts))
                except Exception as error:
                    findings.append(Finding(O9_SCORER_FAILED, f"row {row.id}: {error}"))
                    ok = False
                else:
                    if actual != row.expected:
                        findings.append(
                            Finding(
                                O10_SCORER_WRONG,
                                f"row {row.id}: got {actual}, want {row.expected}",
                            )
                        )
                        ok = False

        fixture = (
            fixtures_root / row.fixture
            if not Path(row.fixture).is_absolute()
            else Path(row.fixture)
        )
        if not fixture.is_file():
            findings.append(Finding(O3_MISSING_FIXTURE, f"row {row.id}: {fixture} is missing"))
            ok = False
        else:
            try:
                fixture_actual = _run_fixture(fixture, row.facts)
            except Exception as error:
                findings.append(Finding(O7_FIXTURE_ERROR, f"row {row.id}: {error}"))
                ok = False
            else:
                if fixture_actual == row.expected:
                    findings.append(
                        Finding(
                            O4_FIXTURE_DOES_NOT_FAIL,
                            f"row {row.id}: fixture returns the expected outcome {row.expected}",
                        )
                    )
                    ok = False
                elif fixture_actual != row.fixture_expected:
                    findings.append(
                        Finding(
                            O7_FIXTURE_ERROR,
                            f"row {row.id}: fixture returned {fixture_actual}, "
                            f"declared {row.fixture_expected}",
                        )
                    )
                    ok = False

        results.append({"id": row.id, "actual": actual, "expected": row.expected, "ok": ok})

    return findings, results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="oracle-table gate")
    parser.add_argument("--package", default="src/nocap")
    parser.add_argument("--table", default="tests/oracle/table.json")
    parser.add_argument("--fixtures-root", default="tests/oracle/fixtures")
    parser.add_argument("--report", default="")
    args = parser.parse_args(argv)

    findings, results = check(Path(args.package), Path(args.table), Path(args.fixtures_root))
    failed_rows = [row["id"] for row in results if not row["ok"]]
    report = {
        "schema": _REPORT_VERSION,
        "rows": results,
        "findings": [finding.as_dict() for finding in findings],
    }
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for finding in findings:
        print(f"{finding.code}: {finding.detail}")
    print(f"oracle: {len(results)} row(s), {len(failed_rows)} not ok, {len(findings)} finding(s)")
    return 1 if findings or failed_rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
