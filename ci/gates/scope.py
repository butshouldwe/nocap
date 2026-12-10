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
``S5_UNSUPPORTED_IMPORT``
    A module imports ``os`` with a form whose bindings cannot be resolved
    (``from os import *``); the environment allowlist would be bypassed.

The check reads source; it never imports the module. ``tests/test_gates_scope.py``
runs every fixture and asserts the exact finding code, so a check that stops
catching one of them fails the suite.

Imported bindings are resolved before env reads are judged: ``os``, ``os``
aliases, ``from os import environ`` (with or without an alias) and ``from os
import getenv`` (with or without an alias) all resolve to the same read
checks. A form this check cannot resolve is rejected as
``S5_UNSUPPORTED_IMPORT`` rather than passed.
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
S5_UNSUPPORTED_IMPORT = "S5_UNSUPPORTED_IMPORT"

STDLIB = frozenset(sys.stdlib_module_names)

# ``os`` is the one module whose environment bindings the gate resolves. A
# module that imports it under another name, or imports ``environ``/``getenv``
# directly, reads the same environment and gets the same allowlist check.
OS_MODULE = "os"
OS_ENV_ATTRIBUTES = frozenset({"environ", "getenv"})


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


@dataclass(frozen=True)
class _EnvBindings:
    """Local names bound to the os module, ``os.environ`` and ``os.getenv``."""

    os_modules: frozenset[str]
    environ_objects: frozenset[str]
    getenv_callables: frozenset[str]


def _env_bindings(tree: ast.Module) -> tuple[_EnvBindings, list[tuple[int, str]]]:
    """Resolve imported environment bindings.

    Returns the bindings and an explicit finding for each import form the
    resolver cannot follow. ``from os import *`` is rejected: it binds
    ``environ`` without a name the resolver can see, so the allowlist would be
    bypassed.
    """
    os_modules: set[str] = set()
    environ_objects: set[str] = set()
    getenv_callables: set[str] = set()
    unresolved: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == OS_MODULE:
                    os_modules.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == OS_MODULE:
            for alias in node.names:
                local = alias.asname or alias.name
                if alias.name == "*":
                    unresolved.append((node.lineno, "from os import * hides environment bindings"))
                elif alias.name == "environ":
                    environ_objects.add(local)
                elif alias.name == "getenv":
                    getenv_callables.add(local)
    return (
        _EnvBindings(
            os_modules=frozenset(os_modules),
            environ_objects=frozenset(environ_objects),
            getenv_callables=frozenset(getenv_callables),
        ),
        unresolved,
    )


def _is_os_module(node: ast.expr, bindings: _EnvBindings) -> bool:
    return isinstance(node, ast.Name) and node.id in bindings.os_modules


def _is_environ_object(node: ast.expr, bindings: _EnvBindings) -> bool:
    if isinstance(node, ast.Name) and node.id in bindings.environ_objects:
        return True
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "environ"
        and _is_os_module(node.value, bindings)
    )


def _is_getenv_callable(node: ast.expr, bindings: _EnvBindings) -> bool:
    if isinstance(node, ast.Name) and node.id in bindings.getenv_callables:
        return True
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "getenv"
        and _is_os_module(node.value, bindings)
    )


def _env_reads(tree: ast.Module, bindings: _EnvBindings) -> list[tuple[str | None, int]]:
    """Return (variable name or None when dynamic, line) for every env read.

    Every import form that resolves to ``os.environ`` or ``os.getenv`` is
    judged here, so an alias cannot route around the allowlist.
    """
    reads: list[tuple[str | None, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and _is_environ_object(node.value, bindings):
            reads.append((_literal_key(node.slice), node.lineno))
        elif isinstance(node, ast.Call):
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr == "get"
                and _is_environ_object(func.value, bindings)
            ) or _is_getenv_callable(func, bindings):
                reads.append((_literal_key(node.args[0] if node.args else None), node.lineno))
            elif (
                isinstance(func, ast.Name)
                and func.id == "getattr"
                and len(node.args) >= 2
                and _is_os_module(node.args[0], bindings)
            ):
                # getattr(os, "environ") hides the attribute name from the
                # resolver; treat it as a dynamic read, never as no read.
                name = _literal_key(node.args[1])
                if name is None or name in OS_ENV_ATTRIBUTES:
                    reads.append((None, node.lineno))
    return reads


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

    bindings, unresolved = _env_bindings(tree)
    for line, detail in unresolved:
        findings.append(Finding(S5_UNSUPPORTED_IMPORT, path, line, detail))

    for name, line in _env_reads(tree, bindings):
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
