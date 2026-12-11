"""Runtime witnesses for the oracle rows whose verdict rests on behaviour.

Standard library only; no movecheck code. Each witness runs the source and the
destination of one pair in a fresh interpreter and prints one observable value:
the dataclass field names, or what a function returns or raises. A row expected
to be unequal (exit 1) must show a different observable. A row expected to be
equal (exit 0) must show the same one.

    python witness.py            # exit 0 when every witness agrees with oracle.toml
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).parent

FIELDS = """
import dataclasses, runpy, sys
ns = runpy.run_path(sys.argv[1])
cls = ns["Row"] if "Row" in ns else ns["Outer"].Row
print([f.name for f in dataclasses.fields(cls)])
"""
CALL = """
import runpy, sys
ns = runpy.run_path(sys.argv[1])
try:
    print(repr(ns[sys.argv[2]]()))
except Exception as exc:
    print(type(exc).__name__)
"""
METHOD = """
import runpy, sys
ns = runpy.run_path(sys.argv[1])
print(repr(ns["Row"]("abc").total()))
"""
MODULE = """
import runpy, sys
ns = runpy.run_path(sys.argv[1])
print(repr({k: v for k, v in ns.items() if k in ("LIMIT", "mode")}))
"""

# row -> (probe, extra argv)
WITNESSES: dict[str, tuple[str, list[str]]] = {
    "C26": (FIELDS, []), "C27": (FIELDS, []), "C28": (FIELDS, []),
    "C50": (FIELDS, []), "C51": (FIELDS, []), "C52": (FIELDS, []), "C55": (FIELDS, []),
    "C54": (FIELDS, []),
    "C29": (CALL, ["read"]), "C35": (CALL, ["read"]),
    "C53": (METHOD, []), "C56": (METHOD, []),
    "C06": (MODULE, []), "C11": (MODULE, []),
}


def observe(probe: str, path: Path, extra: list[str]) -> str:
    out = subprocess.run([sys.executable, "-I", "-c", probe, str(path), *extra],
                         capture_output=True, text=True, check=False)
    return (out.stdout.strip() or out.stderr.strip().split("\n")[-1])


def main() -> int:
    rows = {r["id"]: r for r in tomllib.loads((HERE / "oracle.toml").read_text())["row"]}
    bad = 0
    print(f"python {sys.version.split()[0]}")
    for rid, (probe, extra) in WITNESSES.items():
        d = HERE / "pairs" / rid
        a = observe(probe, d / "source.py", extra)
        b = observe(probe, d / "destination.py", extra)
        expect = rows[rid]["expect"]
        agrees = (a != b) == (expect == 1)
        bad += not agrees
        print(f"{'ok ' if agrees else 'BAD'} {rid} expect={expect} source={a} destination={b}")
    print(f"{len(WITNESSES) - bad}/{len(WITNESSES)} witnesses agree")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
