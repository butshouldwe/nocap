"""The CI version gate (ADR-072 D4 step 1).

A release raises the version in ``src/nocap/__init__.py`` in its own pull
request. This gate holds the two declarations together and refuses a version
that goes backwards:

``V1_VERSION_MISMATCH``
    ``pyproject.toml`` and ``src/nocap/__init__.py`` disagree.
``V2_BAD_FORMAT``
    The version is not ``MAJOR.MINOR.PATCH``.
``V3_VERSION_NOT_FORWARD``
    On a pull request, the version changed but did not go up.
``V4_UNREADABLE_BASE``
    On a pull request, the base ref could not be read.

``tests/test_gates_version.py`` runs each failure with a fixture pair.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

V1_VERSION_MISMATCH = "V1_VERSION_MISMATCH"
V2_BAD_FORMAT = "V2_BAD_FORMAT"
V3_VERSION_NOT_FORWARD = "V3_VERSION_NOT_FORWARD"
V4_UNREADABLE_BASE = "V4_UNREADABLE_BASE"

VERSION_LINE = re.compile(r'^__version__ = "(?P<version>[^"]+)"$', re.MULTILINE)
VERSION_FORMAT = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)$"
)


@dataclass(frozen=True)
class Finding:
    code: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail}


def _version_tuple(version: str) -> tuple[int, int, int] | None:
    match = VERSION_FORMAT.match(version)
    if match is None:
        return None
    return (int(match.group("major")), int(match.group("minor")), int(match.group("patch")))


def read_init_version(path: Path) -> str | None:
    match = VERSION_LINE.search(path.read_text(encoding="utf-8"))
    return match.group("version") if match else None


def read_pyproject_version(path: Path) -> str | None:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version")
    return str(version) if version is not None else None


def check(
    pyproject: Path, init: Path, base_ref: str | None = None, *, cwd: Path | None = None
) -> list[Finding]:
    """Check the two declarations, and the move away from ``base_ref``."""
    findings: list[Finding] = []
    project = read_pyproject_version(pyproject)
    declared = read_init_version(init)

    if project is None:
        findings.append(Finding(V1_VERSION_MISMATCH, f"{pyproject} has no project.version"))
    if declared is None:
        findings.append(Finding(V1_VERSION_MISMATCH, f"{init} has no __version__ line"))
    if project is not None and declared is not None and project != declared:
        findings.append(
            Finding(V1_VERSION_MISMATCH, f"{pyproject} has {project}, {init} has {declared}")
        )

    current = declared or project
    if current is not None:
        parsed = _version_tuple(current)
        if parsed is None:
            findings.append(Finding(V2_BAD_FORMAT, f"{current} is not MAJOR.MINOR.PATCH"))
        elif base_ref is not None:
            findings.extend(_check_forward(base_ref, init, parsed, cwd or Path.cwd()))

    return findings


def _check_forward(
    base_ref: str, init: Path, current: tuple[int, int, int], cwd: Path
) -> list[Finding]:
    try:
        path_arg = init.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        path_arg = init.as_posix()
    try:
        completed = subprocess.run(
            ["git", "show", f"{base_ref}:{path_arg}"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        return [Finding(V4_UNREADABLE_BASE, f"cannot run git: {error}")]
    if completed.returncode != 0:
        return [
            Finding(
                V4_UNREADABLE_BASE, f"{base_ref}:{init} is unreadable: {completed.stderr.strip()}"
            )
        ]
    match = VERSION_LINE.search(completed.stdout)
    if match is None:
        return [Finding(V4_UNREADABLE_BASE, f"{base_ref}:{init} has no __version__ line")]
    previous = _version_tuple(match.group("version"))
    if previous is None:
        return [Finding(V4_UNREADABLE_BASE, f"{base_ref} has an unparsable version")]
    if current != previous and current < previous:
        return [
            Finding(
                V3_VERSION_NOT_FORWARD,
                f"{'.'.join(map(str, current))} is below {'.'.join(map(str, previous))}",
            )
        ]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CI version gate")
    parser.add_argument("--pyproject", default="pyproject.toml")
    parser.add_argument("--init", default="src/nocap/__init__.py")
    parser.add_argument("--base-ref", default=None)
    args = parser.parse_args(argv)

    findings = check(Path(args.pyproject), Path(args.init), args.base_ref)
    for finding in findings:
        print(f"{finding.code}: {finding.detail}")
    print(f"version: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
