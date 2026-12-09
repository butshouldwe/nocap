"""D1 scope checks for nocap (ADR-072 D1).

Four checks, each with a fixture under ``tests/fixtures/scope`` that breaks it:

``S1_IO_IMPORT``
    A ``scorer`` module imports ``os``, ``subprocess``, ``time`` or ``socket``.
``S1_OPEN_CALL``
    A ``scorer`` module calls ``open``.
``S2_NETWORK_IMPORT``
    Any module imports ``socket``, ``urllib``, ``http``, ``ssl`` or ``sqlite3``.
``S2_ENV_READ``
    Any module reads an environment variable that is not on the declared
    allowlist in ``scope.toml``.
``S3_THIRD_PARTY_IMPORT``
    Any module imports a package outside the standard library.
``S4_UNDECLARED_KIND``
    A module does not declare ``MODULE_KIND`` as ``scorer`` or ``runner``.

The check reads source; it never imports the module. ``tests/test_gates_scope.py``
runs every fixture and asserts the exact finding code, so a check that stops
catching one of them fails the suite.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

KIND_ASSIGNMENT = "MODULE_KIND"
KIND_SCORER = "scorer"
KINDS = frozenset({KIND_SCORER, "runner"})
ROOT_MODULE_EXEMPT = frozenset({"__init__.py"})

# D1, first bullet: no I/O, clock or process module, and no open() call.
IO_MODULES = frozenset({"os", "subprocess", "time", "socket"})
# D1, second bullet: no network and no database module, in any module.
NETWORK_MODULES = frozenset({"socket", "urllib", "http", "ssl", "sqlite3"})

S1_IO_IMPORT = "S1_IO_IMPORT"
S1_OPEN_CALL = "S1_OPEN_CALL"
S2_NETWORK_IMPORT = "S2_NETWORK_IMPORT"
S2_ENV_READ = "S2_ENV_READ"
S3_THIRD_PARTY_IMPORT = "S3_THIRD_PARTY_IMPORT"
S4_UNDECLARED_KIND = "S4_UNDECLARED_KIND"

STDLIB = frozenset(sys.stdlib_module_names)


@dataclass(frozen=True)
class Finding:
    """One violation, with the check code that names it."""

    code: str
    path: str
    line: int
    detail: str

    def as_dict(self) -> dict[str, object]:
        return {"code": self.code, "path": self.path, "line": self.line, "detail": self.detail}


def _module_kind(tree: ast.Module) -> str | None:
    """Return the module-level kind string, or ``None`` when absent."""
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == KIND_ASSIGNMENT:
                value = node.value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    return value.value
    return None


def _imported_roots(tree: ast.Module) -> list[tuple[str, int]]:
    """Return (top-level module name, line) for every absolute import."""
    roots: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.append((alias.name.split(".")[0], node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None:
            roots.append((node.module.split(".")[0], node.lineno))
    return roots


def _is_open_call(node: ast.Call) -> bool:
    func = node.func
    return isinstance(func, ast.Name) and func.id == "open"


def _env_reads(tree: ast.Module) -> list[tuple[str | None, int]]:
    """Return (variable name or None when dynamic, line) for every env read."""
    reads: list[tuple[str | None, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and _is_os_environ(node.value):
            reads.append((_literal_key(node.slice), node.lineno))
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and _is_os_environ(node.func.value)
        ) or (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "getenv"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
        ):
            key = node.args[0] if node.args else None
            reads.append((_literal_key(key), node.lineno))
    return reads


def _is_os_environ(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "environ"
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    )


def _literal_key(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def check_source(
    source: str, path: str, *, env_allowlist: frozenset[str] = frozenset()
) -> list[Finding]:
    """Check one module's source. ``path`` is only used for the report."""
    tree = ast.parse(source, filename=path)
    findings: list[Finding] = []

    kind = _module_kind(tree)
    if Path(path).name not in ROOT_MODULE_EXEMPT and kind not in KINDS:
        findings.append(
            Finding(S4_UNDECLARED_KIND, path, 0, f"add {KIND_ASSIGNMENT} = 'scorer' or 'runner'")
        )
    is_scorer = kind == KIND_SCORER

    for root, line in _imported_roots(tree):
        if root in NETWORK_MODULES:
            findings.append(Finding(S2_NETWORK_IMPORT, path, line, f"imports {root}"))
        elif is_scorer and root in IO_MODULES:
            findings.append(Finding(S1_IO_IMPORT, path, line, f"scorer imports {root}"))
        if root not in STDLIB and root != "nocap" and not _is_self_import(root, path):
            findings.append(Finding(S3_THIRD_PARTY_IMPORT, path, line, f"imports {root}"))

    if is_scorer:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _is_open_call(node):
                findings.append(Finding(S1_OPEN_CALL, path, node.lineno, "scorer calls open()"))

    for name, line in _env_reads(tree):
        if name is None:
            findings.append(Finding(S2_ENV_READ, path, line, "dynamic environment read"))
        elif name not in env_allowlist:
            findings.append(Finding(S2_ENV_READ, path, line, f"reads {name}"))

    return findings


def _is_self_import(root: str, path: str) -> bool:
    """A fixture project may import its own package; that is not third party."""
    parts = Path(path).parts
    return root in parts


def check_tree(root: Path, *, env_allowlist: frozenset[str] = frozenset()) -> list[Finding]:
    """Check every ``.py`` module under ``root``."""
    findings: list[Finding] = []
    for file in sorted(root.rglob("*.py")):
        findings.extend(
            check_source(file.read_text(encoding="utf-8"), str(file), env_allowlist=env_allowlist)
        )
    return findings


def load_allowlist(config: Path) -> frozenset[str]:
    """Read the declared environment allowlist from ``scope.toml``."""
    if not config.exists():
        return frozenset()
    data = tomllib.loads(config.read_text(encoding="utf-8"))
    return frozenset(str(name) for name in data.get("env_allowlist", []))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="D1 scope checks")
    parser.add_argument("--root", default="src/nocap")
    parser.add_argument("--file", default=None, help="check one file instead of a tree")
    parser.add_argument("--config", default="scope.toml")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    args = parser.parse_args(argv)

    allowlist = load_allowlist(Path(args.config))
    if args.file is not None:
        target = Path(args.file)
        findings = check_source(
            target.read_text(encoding="utf-8"), str(target), env_allowlist=allowlist
        )
    else:
        findings = check_tree(Path(args.root), env_allowlist=allowlist)

    if args.json:
        print(json.dumps({"findings": [f.as_dict() for f in findings]}, sort_keys=True))
    else:
        for finding in findings:
            print(f"{finding.path}:{finding.line}: {finding.code}: {finding.detail}")
        print(f"scope: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
