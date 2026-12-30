"""The two mutation gates (ADR-072 D3.4).

**Declared mutants** revert one scorer rule each. A named oracle row must kill
the mutant: the judge is the frozen oracle table until the first release, and
the last released version after it. A mutant that no named row kills is a
survivor, and a survivor fails the gate.

**The tool gate** runs ``mutmut`` over the scorer and predicate modules. A
survivor fails unless ``mutants/equivalent.toml`` lists it with a reason; that
file is reviewed as code, so an unlisted survivor cannot pass and a stale entry
cannot linger.

On the empty step-0 package there are no scorer modules and no declared
mutants, so both gates pass with counts of zero.
``tests/test_gates_mutation.py`` proves each failure path with a fixture.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

M1_SURVIVOR = "M1_DECLARED_MUTANT_SURVIVED"
M2_UNLISTED_SURVIVOR = "M2_UNLISTED_SURVIVOR"
M3_STALE_EQUIVALENT = "M3_STALE_EQUIVALENT"
M4_EMPTY_REASON = "M4_EMPTY_REASON"
M5_MUTANT_NOT_APPLICABLE = "M5_MUTANT_NOT_APPLICABLE"
M6_BAD_SCHEMA = "M6_BAD_SCHEMA"
M7_TOOL_FAILED = "M7_TOOL_FAILED"
M8_UNKNOWN_STATUS = "M8_UNKNOWN_STATUS"


@dataclass(frozen=True)
class Finding:
    code: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail}


@dataclass(frozen=True)
class DeclaredMutant:
    id: str
    module: str
    find: str
    replace: str
    killed_by: str


def load_declared(path: Path) -> tuple[list[DeclaredMutant], list[Finding]]:
    if not path.exists():
        return [], []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    raw = data.get("mutant", [])
    if not isinstance(raw, list):
        return [], [Finding(M6_BAD_SCHEMA, f"{path}: 'mutant' must be a list of tables")]
    needed = ("id", "module", "find", "replace", "killed_by")
    mutants: list[DeclaredMutant] = []
    findings: list[Finding] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict) or any(key not in entry for key in needed):
            findings.append(Finding(M6_BAD_SCHEMA, f"{path}: mutant {index} needs {needed}"))
            continue
        mutants.append(
            DeclaredMutant(
                id=str(entry["id"]),
                module=str(entry["module"]),
                find=str(entry["find"]),
                replace=str(entry["replace"]),
                killed_by=str(entry["killed_by"]),
            )
        )
    return mutants, findings


def _apply_mutant(root: Path, mutant: DeclaredMutant) -> None:
    target = root / mutant.module
    text = target.read_text(encoding="utf-8")
    occurrences = text.count(mutant.find)
    if occurrences != 1:
        raise ValueError(f"{mutant.module}: find text occurs {occurrences} times, want 1")
    target.write_text(text.replace(mutant.find, mutant.replace, 1), encoding="utf-8")


def check_declared(root: Path, mutants: list[DeclaredMutant]) -> list[Finding]:
    """Run every declared mutant against the frozen oracle table."""
    findings: list[Finding] = []
    for mutant in mutants:
        with tempfile.TemporaryDirectory(prefix="nocap-mutant-") as tmp:
            work = Path(tmp)
            shutil.copytree(root / "src", work / "src")
            shutil.copytree(root / "tests" / "oracle", work / "tests" / "oracle")
            try:
                _apply_mutant(work, mutant)
            except (OSError, ValueError) as error:
                findings.append(Finding(M5_MUTANT_NOT_APPLICABLE, f"{mutant.id}: {error}"))
                continue
            report_path = work / "report.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ci.gates.oracle",
                    "--package",
                    str(work / "src" / "nocap"),
                    "--table",
                    str(work / "tests" / "oracle" / "table.json"),
                    "--fixtures-root",
                    str(work / "tests" / "oracle" / "fixtures"),
                    "--report",
                    str(report_path),
                ],
                cwd=Path.cwd(),
                capture_output=True,
                text=True,
                check=False,
            )
            if not report_path.exists():
                findings.append(
                    Finding(
                        M7_TOOL_FAILED,
                        f"{mutant.id}: oracle run produced no report: {completed.stderr.strip()}",
                    )
                )
                continue
            report = json.loads(report_path.read_text())
            killed = {row["id"] for row in report.get("rows", []) if row.get("ok") is False}
            if mutant.killed_by not in killed:
                findings.append(
                    Finding(
                        M1_SURVIVOR,
                        f"{mutant.id}: row {mutant.killed_by} did not fail; "
                        f"killed rows were {sorted(killed)}",
                    )
                )
    return findings


def _mutmut_source_paths(pyproject: Path) -> list[str]:
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    section = data.get("tool", {}).get("mutmut", {})
    paths = section.get("source_paths") or section.get("paths_to_mutate") or []
    return [str(path) for path in paths]


def scorer_files(pyproject: Path) -> list[Path]:
    """Every module mutmut would mutate, excluding package `__init__` files."""
    base = pyproject.parent
    files: list[Path] = []
    for entry in _mutmut_source_paths(pyproject):
        path = base / entry
        candidates = [path] if path.is_file() else sorted(path.rglob("*.py"))
        files.extend(candidate for candidate in candidates if candidate.name != "__init__.py")
    return files


@dataclass(frozen=True)
class MutantResult:
    """One ``mutmut results`` line: a mutant id and the status mutmut gave it."""

    id: str
    status: str


def parse_results(results: str) -> list[MutantResult]:
    """Read ``mutmut results`` output: one '<id>: <status>' line per mutant.

    mutmut reports every mutant that is not killed, including ``no tests`` for
    a mutant no test exercises. Reading only ``survived`` would drop those
    silently, so every status is returned and judged by the caller.
    """
    parsed: list[MutantResult] = []
    for line in results.splitlines():
        entry, separator, status = line.partition(": ")
        if separator and entry.strip() and status.strip():
            parsed.append(MutantResult(entry.strip(), status.strip()))
    return parsed


def parse_survivors(results: str) -> list[str]:
    """Return only the ids mutmut marked ``survived``."""
    return [entry.id for entry in parse_results(results) if entry.status == "survived"]


def judge_results(results: list[MutantResult], equivalent: dict[str, str]) -> list[Finding]:
    """Judge every reported status.

    ``killed`` passes. ``survived`` passes only when ``equivalent.toml`` lists
    it with a reason. Every other status, ``no tests`` included, is a finding:
    a mutant no test exercises has not been judged by the suite at all, and a
    status this gate does not recognise is a format the gate cannot vouch for.
    """
    survivors = [entry.id for entry in results if entry.status == "survived"]
    findings = [
        Finding(
            M8_UNKNOWN_STATUS,
            f"{entry.id}: mutmut status {entry.status!r} is not killed or survived",
        )
        for entry in results
        if entry.status not in ("killed", "survived")
    ]
    findings.extend(judge_survivors(survivors, equivalent))
    return findings


def load_equivalent(path: Path) -> tuple[dict[str, str], list[Finding]]:
    if not path.exists():
        return {}, []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    raw = data.get("equivalent", [])
    if not isinstance(raw, list):
        return {}, [Finding(M6_BAD_SCHEMA, f"{path}: 'equivalent' must be a list")]
    listed: dict[str, str] = {}
    findings: list[Finding] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict) or "id" not in entry or "reason" not in entry:
            findings.append(Finding(M6_BAD_SCHEMA, f"{path}: entry {index} needs id and reason"))
            continue
        reason = str(entry["reason"]).strip()
        if not reason:
            findings.append(Finding(M4_EMPTY_REASON, f"{entry['id']}: empty reason"))
        listed[str(entry["id"])] = reason
    return listed, findings


def judge_survivors(survivors: list[str], equivalent: dict[str, str]) -> list[Finding]:
    """A survivor passes only when the reviewed file lists it with a reason."""
    findings = [
        Finding(M2_UNLISTED_SURVIVOR, f"{survivor}: not listed in mutants/equivalent.toml")
        for survivor in survivors
        if survivor not in equivalent
    ]
    findings.extend(
        Finding(M3_STALE_EQUIVALENT, f"{mutant}: listed but no longer a survivor")
        for mutant in equivalent
        if mutant not in survivors
    )
    return findings


def check_tool(root: Path, pyproject: Path) -> tuple[list[Finding], dict[str, int]]:
    """Run mutmut, then judge its survivors. A repo with no scorer modules passes."""
    if not pyproject.is_file():
        return (
            [Finding(M7_TOOL_FAILED, f"{pyproject} does not exist")],
            {"files": 0, "survivors": 0, "untested": 0},
        )
    files = scorer_files(pyproject)
    if not files:
        return [], {"files": 0, "survivors": 0, "untested": 0}

    run = subprocess.run(
        [sys.executable, "-m", "mutmut", "run"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    results = subprocess.run(
        [sys.executable, "-m", "mutmut", "results"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if run.returncode != 0 or results.returncode != 0:
        return (
            [
                Finding(
                    M7_TOOL_FAILED,
                    f"mutmut failed: {run.returncode}/{results.returncode}: "
                    f"{run.stderr.strip() or results.stderr.strip()}",
                )
            ],
            {"files": 0, "survivors": 0, "untested": 0},
        )
    survivors = parse_survivors(results.stdout)
    parsed = parse_results(results.stdout)
    untested = sum(1 for entry in parsed if entry.status not in ("killed", "survived"))
    equivalent, findings = load_equivalent(root / "mutants" / "equivalent.toml")
    findings.extend(judge_results(parsed, equivalent))
    return findings, {"files": len(files), "survivors": len(survivors), "untested": untested}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="mutation gates")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--declared", action="store_true")
    mode.add_argument("--tool", action="store_true")
    parser.add_argument("--root", default=".")
    parser.add_argument("--declared-file", default="mutants/declared.toml")
    parser.add_argument("--pyproject", default="pyproject.toml")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root)
    findings: list[Finding] = []
    counts: dict[str, int] = {"mutants": 0, "survivors": 0}
    if args.declared:
        mutants, findings = load_declared(root / args.declared_file)
        counts["mutants"] = len(mutants)
        if not findings:
            findings = check_declared(root, mutants)
            counts["survivors"] = sum(f.code == M1_SURVIVOR for f in findings)
        summary = f"{counts['mutants']} mutant(s), {counts['survivors']} survivor(s)"
    else:
        findings, counts = check_tool(root, root / args.pyproject)
        summary = (
            f"{counts['files']} file(s), {counts['survivors']} survivor(s), "
            f"{counts['untested']} untested or unknown"
        )

    if args.json:
        print(json.dumps({"findings": [f.as_dict() for f in findings], **counts}, sort_keys=True))
    else:
        for finding in findings:
            print(f"{finding.code}: {finding.detail}")
        print(f"mutation: {summary}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
