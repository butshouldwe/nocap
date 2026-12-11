"""Self-check of the oracle bundle. Standard library plus `git`; no movecheck code.

    python check_bundle.py

Checks, each with its own failure line:
  - row ids are unique; every layer, kind, expect and finding value is known;
  - every compare row has exactly one source.* and one destination.* file,
    and no pair directory lacks a row;
  - every finding F1 to F8 except F6 and F7 has at least one row expecting 1 or 2
    and, where it guards a pass, one row expecting 0 (F6 and F7 are not movecheck
    behaviour: see README);
  - `build.py` rebuilds the scenario inputs byte for byte (scenarios.lock),
    and every non-compare row has a built scenario;
  - witness.py agrees with every row it witnesses.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
LAYERS = {"compare", "run1", "run2", "release"}
FINDINGS = {"A1", "A3", "F1", "F2", "F3", "F4", "F5", "F8"}


def main() -> int:
    rows = tomllib.loads((HERE / "oracle.toml").read_text())["row"]
    errors: list[str] = []
    ids = Counter(r["id"] for r in rows)
    errors += [f"duplicate id {i}" for i, n in ids.items() if n > 1]
    for r in rows:
        if r["layer"] not in LAYERS:
            errors.append(f"{r['id']}: unknown layer {r['layer']}")
        if r["expect"] not in (0, 1, 2):
            errors.append(f"{r['id']}: expect must be 0, 1 or 2")
        if r["finding"] not in FINDINGS:
            errors.append(f"{r['id']}: unknown finding {r['finding']}")
        if r.get("kind", "module") not in ("module", "test", "data"):
            errors.append(f"{r['id']}: unknown kind")
        if r["layer"] == "compare":
            d = HERE / "pairs" / r["id"]
            if len(list(d.glob("source.*"))) != 1 or len(list(d.glob("destination.*"))) != 1:
                errors.append(f"{r['id']}: pair files missing")
    compare_ids = {r["id"] for r in rows if r["layer"] == "compare"}
    for d in (HERE / "pairs").iterdir():
        if d.name not in compare_ids:
            errors.append(f"pairs/{d.name}: no row")
    for f in sorted(FINDINGS - {"A1", "A3"}):
        exits = {r["expect"] for r in rows if r["finding"] == f}
        if not exits & {1, 2}:
            errors.append(f"{f}: no failing row")
        if f in ("F1", "F2", "F3", "F4", "F8") and 0 not in exits:
            errors.append(f"{f}: no passing control row")

    with tempfile.TemporaryDirectory() as tmp:
        built = Path(tmp) / "built"
        r = subprocess.run([sys.executable, str(HERE / "build.py"), str(built), "--check",
                            str(HERE / "scenarios.lock")], capture_output=True, text=True, check=False)
        if r.returncode != 0:
            errors.append("build.py: " + (r.stdout + r.stderr).strip().replace("\n", " | ")[:400])
        else:
            for row in rows:
                if row["layer"] != "compare" and not (built / row["id"] / "inputs.toml").is_file():
                    errors.append(f"{row['id']}: no built scenario")
    w = subprocess.run([sys.executable, str(HERE / "witness.py")], capture_output=True, text=True, check=False)
    if w.returncode != 0:
        errors.append("witness.py: " + w.stdout.strip().split("\n")[-1])

    for e in errors:
        print(f"FAIL {e}")
    print(f"{len(rows)} rows, {len(errors)} errors")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
