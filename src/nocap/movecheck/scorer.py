"""Compare a moved file with its source.

This is the comparison half of the move check. It is a ``scorer`` (ADR-072 D1):
it takes the recorded content and returns a verdict. It reads no file, spawns
no process and imports no I/O module; a runner reads Git and wheel content and
calls :func:`compare`.

The rule is ADR-072 amendment 1 A1 with amendment 2 B1:

- both Python files are parsed and compared as ``ast.dump`` trees;
- every import is removed and printed;
- free annotations are removed and printed. The kept forms are compared as
  written: an annotated assignment anywhere in class scope, and a bare
  ``x: T`` anywhere in a function body;
- a module-level assignment to a declared rebind name keeps its target and
  loses its value; the old and new value are printed;
- a file that is not Python is compared byte for byte;
- a file that does not parse, or a fact this module cannot judge, is no result.
"""

from __future__ import annotations

import ast
import base64
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

MODULE_KIND = "scorer"
RULES = ("movecheck.compare",)

PASS = "pass"
FAIL = "fail"
NO_RESULT = "no_result"

EXIT_CODES = {PASS: 0, FAIL: 1, NO_RESULT: 2}

PYTHON_KINDS = frozenset({"module", "test"})
DATA_KIND = "data"
TEXT_ENCODING = "text"
BASE64_ENCODING = "base64"

_REBIND_MARKER = "__nocap_rebind__"

# Each switch below is the single line a declared mutant flips.
_STRIP_IMPORTS = True
_REBIND_ANY_NAME = False
_KEEP_DEFAULT_VALUES = True
_CLASS_SCOPE_ANYWHERE = True
_METHOD_SCOPE_IS_CLASS = False

_MODULE = "module"
_CLASS = "class"
_FUNCTION = "function"


@dataclass(frozen=True)
class Comparison:
    """One verdict, its first difference and what the check did not judge."""

    outcome: str
    detail: str
    transcript: tuple[str, ...]

    @property
    def exit_code(self) -> int:
        """The process exit code that follows from this outcome."""
        return EXIT_CODES[self.outcome]


@dataclass
class _Side:
    """What one side stopped judging, collected while it is normalised."""

    imports: list[str] = field(default_factory=list)
    annotations: list[str] = field(default_factory=list)
    rebinds: dict[str, list[str]] = field(default_factory=dict)


def compare(
    source: str | bytes,
    destination: str | bytes,
    *,
    kind: str = "module",
    rebind: Sequence[str] = (),
) -> Comparison:
    """Compare one destination file with its source."""
    if kind == DATA_KIND:
        return _compare_bytes(source, destination)
    if kind not in PYTHON_KINDS:
        return Comparison(NO_RESULT, f"unknown kind {kind!r}", ())
    source_text, source_error = _text(source)
    destination_text, destination_error = _text(destination)
    if source_text is None:
        return Comparison(NO_RESULT, source_error, ())
    if destination_text is None:
        return Comparison(NO_RESULT, destination_error, ())
    source_tree, error = _parse(source_text, "source")
    if source_tree is None:
        return Comparison(NO_RESULT, error, ())
    destination_tree, error = _parse(destination_text, "destination")
    if destination_tree is None:
        return Comparison(NO_RESULT, error, ())

    names = frozenset(rebind)
    source_side = _Side(imports=_import_lines(source_tree))
    destination_side = _Side(imports=_import_lines(destination_tree))
    _normalise(source_tree, names, source_side)
    _normalise(destination_tree, names, destination_side)

    transcript = _transcript(names, source_side, destination_side)
    if ast.dump(source_tree, include_attributes=False) == ast.dump(
        destination_tree, include_attributes=False
    ):
        return Comparison(PASS, "equal after the declared removals", tuple(transcript))

    source_line, destination_line = _first_difference(source_tree, destination_tree)
    detail = f"first difference: source {source_line}, destination {destination_line}"
    return Comparison(FAIL, detail, tuple(transcript))


def score(facts: object) -> str:
    """Return the outcome for one oracle row.

    This is the entry point the oracle-table gate calls. A fact this module
    cannot read is no result, never a pass.
    """
    parsed = _read_facts(facts)
    if parsed is None:
        return NO_RESULT
    source, destination, kind, rebind = parsed
    return compare(source, destination, kind=kind, rebind=rebind).outcome


def _text(value: str | bytes) -> tuple[str | None, str]:
    if isinstance(value, str):
        return value, ""
    try:
        return value.decode("utf-8"), ""
    except UnicodeDecodeError as error:
        return None, f"content is not UTF-8 text: {error}"


def _compare_bytes(source: str | bytes, destination: str | bytes) -> Comparison:
    left = source if isinstance(source, bytes) else source.encode("utf-8")
    right = destination if isinstance(destination, bytes) else destination.encode("utf-8")
    if left == right:
        return Comparison(PASS, "equal bytes", ())
    return Comparison(FAIL, _first_byte_difference(left, right), ())


def _first_byte_difference(left: bytes, right: bytes) -> str:
    for index, (a, b) in enumerate(zip(left, right, strict=False)):
        if a != b:
            return f"first differing byte {index}: {a:#04x} != {b:#04x}"
    return f"one file is shorter: {len(left)} bytes against {len(right)} bytes"


def _parse(text: str, role: str) -> tuple[ast.Module | None, str]:
    try:
        return ast.parse(text), ""
    except SyntaxError as error:
        return None, f"{role} does not parse at line {error.lineno}: {error.msg}"


def _import_lines(tree: ast.Module) -> list[str]:
    lines: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            lines.append(ast.unparse(node))
    return lines


def _normalise(tree: ast.Module, names: frozenset[str], side: _Side) -> None:
    tree.body = _clean_body(tree.body, _MODULE, True, names, side)


def _clean_body(
    body: list[ast.stmt],
    scope: str,
    direct: bool,
    names: frozenset[str],
    side: _Side,
) -> list[ast.stmt]:
    kept: list[ast.stmt] = []
    for statement in body:
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            if _STRIP_IMPORTS:
                continue
            kept.append(statement)
            continue
        if isinstance(statement, ast.AnnAssign):
            replacement = _clean_annotation(statement, scope, direct, side)
            if replacement is None:
                continue
            statement = replacement
        if scope == _MODULE and isinstance(statement, ast.Assign):
            statement = _clean_rebind(statement, names, side)
        _clean_children(statement, scope, names, side)
        kept.append(statement)
    return kept


def _clean_annotation(
    statement: ast.AnnAssign, scope: str, direct: bool, side: _Side
) -> ast.stmt | None:
    kept = False
    if scope == _CLASS:
        kept = direct or _CLASS_SCOPE_ANYWHERE
    elif scope == _FUNCTION:
        kept = statement.value is None
    if kept:
        return statement
    side.annotations.append(f"annotation removed: {ast.unparse(statement.annotation)}")
    if statement.value is None:
        return None
    replacement = ast.Assign(targets=[statement.target], value=statement.value, type_comment=None)
    return ast.copy_location(replacement, statement)


def _clean_rebind(statement: ast.Assign, names: frozenset[str], side: _Side) -> ast.Assign:
    if len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
        return statement
    if not (_REBIND_ANY_NAME or statement.targets[0].id in names):
        return statement
    side.rebinds.setdefault(statement.targets[0].id, []).append(ast.unparse(statement.value))
    marker = ast.Constant(value=_REBIND_MARKER)
    replacement = ast.Assign(
        targets=statement.targets, value=marker, type_comment=statement.type_comment
    )
    return ast.copy_location(replacement, statement)


def _clean_children(statement: ast.stmt, scope: str, names: frozenset[str], side: _Side) -> None:
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
        _clean_function_annotations(statement, side)
        child = _CLASS if scope == _CLASS and _METHOD_SCOPE_IS_CLASS else _FUNCTION
        statement.body = _clean_body(statement.body, child, True, names, side)
        return
    if isinstance(statement, ast.ClassDef):
        statement.body = _clean_body(statement.body, _CLASS, True, names, side)
        return
    for name in ("body", "orelse", "finalbody"):
        value = getattr(statement, name, None)
        if isinstance(value, list):
            setattr(statement, name, _clean_body(value, scope, False, names, side))
    for handler in getattr(statement, "handlers", []):
        if isinstance(handler, ast.ExceptHandler):
            handler.body = _clean_body(handler.body, scope, False, names, side)
    for case in getattr(statement, "cases", []):
        if isinstance(case, ast.match_case):
            case.body = _clean_body(case.body, scope, False, names, side)


def _clean_function_annotations(
    statement: ast.FunctionDef | ast.AsyncFunctionDef, side: _Side
) -> None:
    arguments = statement.args
    for argument in [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]:
        _clean_argument(argument, side)
    for optional in (arguments.vararg, arguments.kwarg):
        if optional is not None:
            _clean_argument(optional, side)
    if statement.returns is not None:
        side.annotations.append(f"annotation removed: {ast.unparse(statement.returns)}")
        statement.returns = None
    if not _KEEP_DEFAULT_VALUES:
        arguments.defaults = []
        arguments.kw_defaults = [None] * len(arguments.kwonlyargs)


def _clean_argument(argument: ast.arg, side: _Side) -> None:
    if argument.annotation is not None:
        side.annotations.append(f"annotation removed: {ast.unparse(argument.annotation)}")
        argument.annotation = None


def _transcript(
    names: frozenset[str],
    source_side: _Side,
    destination_side: _Side,
) -> list[str]:
    lines: list[str] = []
    lines.extend(_import_diff(source_side.imports, destination_side.imports))
    lines.extend(f"source {line}" for line in source_side.annotations)
    lines.extend(f"destination {line}" for line in destination_side.annotations)
    for name in sorted(names):
        source_values = source_side.rebinds.get(name, [])
        destination_values = destination_side.rebinds.get(name, [])
        if not source_values and not destination_values:
            continue
        lines.append(
            f"rebind {name}: source = {_render_values(source_values)}; "
            f"destination = {_render_values(destination_values)}"
        )
    return lines


def _render_values(values: list[str]) -> str:
    """Render the values normalization removed, in assignment order."""
    return " -> ".join(values) if values else "absent"


def _import_diff(source: list[str], destination: list[str]) -> list[str]:
    source_counts = Counter(source)
    destination_counts = Counter(destination)
    lines: list[str] = []
    for statement, count in sorted((destination_counts - source_counts).items()):
        lines.extend(f"import added: {statement}" for _ in range(count))
    for statement, count in sorted((source_counts - destination_counts).items()):
        lines.extend(f"import removed: {statement}" for _ in range(count))
    return lines


def _first_difference(
    source: ast.AST,
    destination: ast.AST,
    enclosing: tuple[str, str] = ("an earlier line", "an earlier line"),
) -> tuple[str, str]:
    # Operators and arguments lack line numbers. Keep each side's nearest parent.
    here = _where(source, enclosing[0]), _where(destination, enclosing[1])
    if type(source) is not type(destination):
        return here
    for name in source._fields:
        left = getattr(source, name)
        right = getattr(destination, name)
        if isinstance(left, list) and isinstance(right, list):
            difference = _first_list_difference(left, right, here)
            if difference is not None:
                return difference
        elif isinstance(left, ast.AST) and isinstance(right, ast.AST):
            if _dump(left) != _dump(right):
                return _first_difference(left, right, here)
        # An optional AST field (``Return.value`` for example) is None on one
        # side and a node on the other; that is a difference, not a crash.
        elif left != right:
            return here
    return here


def _first_list_difference(
    left: list[object], right: list[object], enclosing: tuple[str, str]
) -> tuple[str, str] | None:
    for a, b in zip(left, right, strict=False):
        # A list field such as ``arguments.kw_defaults`` holds None beside a
        # node; compare the items directly instead of dumping them.
        if not isinstance(a, ast.AST) or not isinstance(b, ast.AST):
            if a != b:
                return enclosing
            continue
        if _dump(a) != _dump(b):
            return _first_difference(a, b, enclosing)
    if len(left) > len(right):
        extra = left[len(right)]
        return _where(extra, enclosing[0]), "no destination statement"
    if len(right) > len(left):
        extra = right[len(left)]
        return "no source statement", _where(extra, enclosing[1])
    return None


def _dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def _where(node: object, fallback: str) -> str:
    line = getattr(node, "lineno", None)
    return f"line {line}" if isinstance(line, int) else fallback


def _read_facts(
    facts: object,
) -> tuple[str | bytes, str | bytes, str, tuple[str, ...]] | None:
    if not isinstance(facts, Mapping):
        return None
    source = facts.get("source")
    destination = facts.get("destination")
    kind = facts.get("kind", "module")
    encoding = facts.get("encoding", TEXT_ENCODING)
    rebind = facts.get("rebind", ())
    if not isinstance(source, str) or not isinstance(destination, str):
        return None
    # A non-string kind can be unhashable, so reject it here and never let the
    # comparison test it against the kind set.
    if not isinstance(kind, str) or not isinstance(encoding, str):
        return None
    if not isinstance(rebind, (list, tuple)) or not all(isinstance(name, str) for name in rebind):
        return None
    left = _decode(source, encoding)
    right = _decode(destination, encoding)
    if left is None or right is None:
        return None
    return left, right, kind, tuple(rebind)


def _decode(value: str, encoding: str) -> str | bytes | None:
    if encoding == TEXT_ENCODING:
        return value
    if encoding == BASE64_ENCODING:
        try:
            return base64.b64decode(value, validate=True)
        except ValueError:
            return None
    return None
