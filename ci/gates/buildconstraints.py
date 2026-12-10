"""The release-build lock gate (ADR-072 D4).

A release build runs with the release token available, so the builder that
produces the release assets must not be resolved from the index at run time.
Two declarations hold it still:

- ``[tool.uv].build-constraint-dependencies`` gives the exact versions that
  ``uv lock``/``uv sync`` record in ``uv.lock`` and resolve the build backend
  from;
- ``build-constraints.txt`` gives the same versions with sha256 hashes, which
  ``uv build --build-constraint build-constraints.txt --require-hashes``
  enforces for the builder and its dependencies.

This gate holds them together:

``B1_UNPINNED``
    A ``build-system.requires`` entry has no exact ``==`` pin, or a declared
    build constraint is not an exact pin.
``B2_MISSING_HASH``
    A pinned build requirement has no sha256 hash.
``B3_PIN_SOURCES_DISAGREE``
    The two declarations do not name the same versions.
``B4_BAD_SCHEMA``
    A declaration cannot be read.

``tests/test_build_constraints.py`` and
``receipts/evidence/step-1/gates.sh`` run it against the repository and against
fixtures that break each check.
"""

from __future__ import annotations

import argparse
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

B1_UNPINNED = "B1_UNPINNED"
B2_MISSING_HASH = "B2_MISSING_HASH"
B3_PIN_SOURCES_DISAGREE = "B3_PIN_SOURCES_DISAGREE"
B4_BAD_SCHEMA = "B4_BAD_SCHEMA"

REQUIREMENT = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)")


@dataclass(frozen=True)
class Finding:
    code: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail}


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _name(value: str) -> str:
    match = REQUIREMENT.match(value.strip())
    if match is None:
        raise ValueError(f"not a requirement: {value!r}")
    return _normalise(match.group("name"))


def _toml(path: Path) -> dict[str, object]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def build_requirements(pyproject: Path) -> set[str]:
    """The names in ``[build-system].requires``."""
    data = _toml(pyproject)
    build_system = data.get("build-system", {})
    requires = build_system.get("requires", []) if isinstance(build_system, dict) else []
    if not isinstance(requires, list):
        raise ValueError("[build-system].requires must be a list")
    return {_name(str(entry)) for entry in requires}


def declared_pins(pyproject: Path) -> dict[str, str]:
    """The exact versions in ``[tool.uv].build-constraint-dependencies``."""
    data = _toml(pyproject)
    tool = data.get("tool", {})
    uv = tool.get("uv", {}) if isinstance(tool, dict) else {}
    declared = uv.get("build-constraint-dependencies", []) if isinstance(uv, dict) else []
    if not isinstance(declared, list):
        raise ValueError("[tool.uv].build-constraint-dependencies must be a list")
    pins: dict[str, str] = {}
    for entry in declared:
        name, separator, version = str(entry).partition("==")
        if not separator or not version.strip():
            raise ValueError(f"build constraint is not an exact pin: {entry!r}")
        pins[_normalise(name)] = version.strip()
    return pins


def pinned_file(constraints: Path) -> tuple[dict[str, tuple[str, set[str]]], list[Finding]]:
    """The exact versions and hashes in ``build-constraints.txt``."""
    if not constraints.exists():
        return {}, [Finding(B4_BAD_SCHEMA, f"{constraints} does not exist")]
    pinned: dict[str, tuple[str, set[str]]] = {}
    findings: list[Finding] = []
    text = constraints.read_text(encoding="utf-8").replace("\\\n", " ")
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = line.split()
        name, separator, version = tokens[0].partition("==")
        if not separator or not version.strip():
            findings.append(Finding(B1_UNPINNED, f"{constraints}: {line!r} is not an exact pin"))
            continue
        hashes = {
            token.removeprefix("--hash=sha256:")
            for token in tokens[1:]
            if token.startswith("--hash=sha256:")
        }
        pinned[_normalise(name)] = (version.strip(), hashes)
    return pinned, findings


def check(pyproject: Path, constraints: Path) -> list[Finding]:
    """Check that the release builder is pinned exactly, by hash, in both places."""
    findings: list[Finding] = []
    pinned, file_findings = pinned_file(constraints)
    findings.extend(file_findings)
    try:
        required = build_requirements(pyproject)
        declared = declared_pins(pyproject)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as error:
        return [*findings, Finding(B4_BAD_SCHEMA, f"{pyproject}: {error}")]

    for name in sorted(required - set(pinned)):
        findings.append(
            Finding(B1_UNPINNED, f"build requirement {name} has no exact pin in {constraints}")
        )
    for name, (_, hashes) in sorted(pinned.items()):
        if not hashes:
            findings.append(Finding(B2_MISSING_HASH, f"{name} has no sha256 hash in {constraints}"))

    if declared != {name: version for name, (version, _) in pinned.items()}:
        findings.append(
            Finding(
                B3_PIN_SOURCES_DISAGREE,
                f"declared pins {declared} disagree with {constraints}",
            )
        )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="release-build lock gate")
    parser.add_argument("--pyproject", default="pyproject.toml")
    parser.add_argument("--constraints", default="build-constraints.txt")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    findings = check(Path(args.pyproject), Path(args.constraints))
    if args.json:
        print(json.dumps({"findings": [finding.as_dict() for finding in findings]}))
    else:
        for finding in findings:
            print(f"{finding.code}: {finding.detail}")
        print(f"build constraints: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
