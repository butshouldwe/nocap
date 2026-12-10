"""The benchmark inventory in ``bench/hot-paths.json`` matches the files."""

from __future__ import annotations

import ast
import json
from pathlib import Path

BENCH = Path("bench")
MANIFEST = BENCH / "hot-paths.json"


def _declared() -> list[dict[str, str]]:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["schema"] == 1
    return list(data["hot_paths"])


def test_every_declared_benchmark_exists() -> None:
    for entry in _declared():
        file_part, _, function = entry["benchmark"].partition("::")
        path = Path(file_part)
        assert path.is_file(), entry["benchmark"]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        assert function in names, entry["benchmark"]


def test_every_benchmark_file_is_declared() -> None:
    declared = {entry["benchmark"].split("::")[0] for entry in _declared()}
    files = {str(path) for path in BENCH.glob("test_bench_*.py")}
    assert files == declared


def test_every_entry_has_provenance() -> None:
    for entry in _declared():
        assert entry["provenance"].strip()
        assert entry["contract"].strip()
