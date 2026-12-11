"""Build the Git and wheel inputs for the run-1, run-2 and release oracle rows.

Standard library plus the `git` binary (2.28 or later). No movecheck code.

    python build.py OUT            # build every scenario under OUT
    python build.py OUT --lock     # also print the lock lines
    python build.py OUT --check scenarios.lock

Every byte is deterministic: fixed author, committer, dates and messages, SHA-1
object format, stored (uncompressed) zip members with a fixed timestamp. The
lock file records, per scenario, a sha256 over its `inputs.toml` and every
wheel, so a frozen copy can prove it rebuilt the same inputs.

`oracle.toml` holds the expected exit of each row. This file holds inputs only.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

FORGE = "https://forge.invalid/org"
TOOLS, APP, DOCS = f"{FORGE}/tools", f"{FORGE}/app", f"{FORGE}/docs"
ZERO_DATE = (1980, 1, 1, 0, 0, 0)


# --------------------------------------------------------------------------- git


def git_env(n: int) -> dict[str, str]:
    stamp = f"{946684800 + n * 60} +0000"
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": "/nonexistent",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_AUTHOR_NAME": "fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": stamp,
        "GIT_COMMITTER_DATE": stamp,
        "GIT_NO_REPLACE_OBJECTS": "1",
    }


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.n = 0
        path.mkdir(parents=True)
        self.git("init", "-q", "--object-format=sha1", "--template=", "-b", "main")

    def git(self, *args: str) -> str:
        out = subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.path, env=git_env(self.n), check=True, capture_output=True, text=True,
        )
        return out.stdout.strip()

    def commit(self, files: dict[str, str | None], message: str) -> str:
        """Write files (None deletes), commit on the current branch, return the id."""
        for rel, text in files.items():
            p = self.path / rel
            if text is None:
                self.git("rm", "-q", "--", rel)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode())
            self.git("add", "--", rel)
        self.n += 1
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def branch(self, name: str, at: str) -> None:
        self.git("branch", "-f", name, at)


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


# ------------------------------------------------------------------- the files

CHECK_PY = '''"""Judge an evidence file."""

import sys
from pathlib import Path

TOOL = Path(__file__).parent / "check.py"


def judge(text):
    return 0 if text.strip() else 1


def main():
    return judge(sys.stdin.read())
'''
# The library copy: same AST apart from imports, annotations and the TOOL rebind.
CHECK_LIB = '''"""Judge an evidence file."""

import sys
from pathlib import Path

TOOL = Path(__file__).parent / "nocap" / "check.py"


def judge(text: str) -> int:
    return 0 if text.strip() else 1


def main() -> int:
    return judge(sys.stdin.read())
'''
CHECK_DRIFT = CHECK_PY.replace("else 1", "else 2")
CHECK_SHIM = '"""Shim: delegates to the pinned library."""\n\nfrom nocap.check import main\n\nraise SystemExit(main())\n'
TEST_CHECK = '''from pathlib import Path

TOOL = Path(__file__).parent.parent / "scripts" / "check.py"


def test_tool_exists():
    assert TOOL.name == "check.py"
'''
TEST_CHECK_LIB = TEST_CHECK.replace('Path(__file__).parent.parent / "scripts" / "check.py"',
                                    'Path(__file__).parent.parent / "src" / "nocap" / "check.py"')
FIXTURE_JSON = '{"items": [{"ok": true}]}\n'
SHARED_PY = '''def preflight(rows):
    """Return the rows that fail."""
    return [row for row in rows if not row.get("ok")]
'''
SHARED_LIB = '''def preflight(rows: list[dict[str, bool]]) -> list[dict[str, bool]]:
    """Return the rows that fail."""
    return [row for row in rows if not row.get("ok")]
'''
# The vendored copy in the docs consumer: a comment and formatting differ, AST equal.
SHARED_VENDORED = '''# vendored copy
def preflight(rows):
    """Return the rows that fail."""
    return [row for row in rows if not row.get('ok')]
'''
SHARED_VENDORED_FIXED = SHARED_VENDORED.replace("not row.get('ok')", "not row.get('ok', False)")
SCORE_PY = '''def score(facts):
    """Count the facts that hold."""
    return sum(1 for fact in facts if fact)
'''
SCORE_LIB = SCORE_PY.replace("def score(facts):", "def score(facts: list[bool]) -> int:")
SCORE_DRIFT = SCORE_PY.replace("if fact)", "if fact is True)")
MOVECHECK_PY = '"""The move check (new code in 0.0.1)."""\n\n\ndef verdict() -> int:\n    return 2\n'
TEST_MOVECHECK = "from nocap.movecheck import verdict\n\n\ndef test_verdict():\n    assert verdict() == 2\n"


def init_py(version: str) -> str:
    return f'__version__ = "{version}"\n'


# --------------------------------------------------------------- source repos


def build_sources(root: Path) -> dict[str, dict[str, str]]:
    """Build the three source/consumer repositories. Return named commit ids."""
    ids: dict[str, dict[str, str]] = {}

    tools = Repo(root / "tools")
    t0 = tools.commit({"scripts/check.py": CHECK_PY, "tests/test_check.py": TEST_CHECK,
                       "scripts/fixture.json": FIXTURE_JSON, "scripts/shared.py": SHARED_PY},
                      "tools: initial")
    tools.git("checkout", "-q", "-b", "side")
    t_side = tools.commit({"scripts/check.py": CHECK_DRIFT}, "tools: side branch edit")
    tools.git("checkout", "-q", "main")
    t_drift = tools.commit({"scripts/check.py": CHECK_DRIFT}, "tools: fix check after the move")
    tools.git("reset", "-q", "--hard", t0)
    tools.git("checkout", "-q", "-b", "shimmed")
    t_shim = tools.commit({"scripts/check.py": CHECK_SHIM}, "tools: pin 0.1.0, shim check")
    tools.git("checkout", "-q", "main")
    tools.branch("drift", t_drift)
    ids["tools"] = {"t0": t0, "side": t_side, "drift": t_drift, "shimmed": t_shim, "main": t0}

    app = Repo(root / "app")
    a0 = app.commit({"core/score.py": SCORE_PY}, "app: initial")
    a1 = app.commit({"core/score.py": SCORE_DRIFT}, "app: fix score after the move")
    app.git("reset", "-q", "--hard", a0)
    app.branch("drift", a1)
    ids["app"] = {"a0": a0, "drift": a1, "main": a0}

    docs = Repo(root / "docs")
    d0 = docs.commit({"vendor/shared.py": SHARED_VENDORED}, "docs: vendored copy")
    d1 = docs.commit({"vendor/shared.py": SHARED_VENDORED_FIXED}, "docs: fix the vendored copy")
    d2 = docs.commit({"vendor/shared.py": None}, "docs: drop the vendored copy")
    docs.git("reset", "-q", "--hard", d1)
    docs.branch("gone", d2)
    ids["docs"] = {"d0": d0, "fixed": d1, "gone": d2, "main": d1}
    return ids


# ------------------------------------------------------------ library releases


def entry(kind: str, dest: str, data: str, *, repo: str = "", commit: str = "",
          path: str = "", src: str = "", rebind: tuple[str, ...] = (),
          retires: list[dict[str, str]] | None = None) -> dict[str, object]:
    e: dict[str, object] = {"kind": kind, "destination": dest,
                            "destination_blob": blob_id(data.encode())}
    if kind != "own":
        e.update(source_repository=repo, source_commit=commit, source_path=path,
                 source_blob=blob_id(src.encode()), rebind=list(rebind))
    if retires:
        e["retires"] = retires
    return e


def toml_value(v: object) -> str:
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, list):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    raise TypeError(v)


def manifest_text(version: str, entries: list[dict[str, object]]) -> str:
    out = ["schema = 1", f'version = "{version}"', ""]
    for e in entries:
        out.append("[[entry]]")
        for k, v in e.items():
            if k != "retires":
                out.append(f"{k} = {toml_value(v)}")
        for r in e.get("retires", []):  # type: ignore[union-attr]
            out.append("[[entry.retires]]")
            out.extend(f"{k} = {toml_value(v)}" for k, v in r.items())  # type: ignore[union-attr]
        out.append("")
    return "\n".join(out)


def releases(ids: dict[str, dict[str, str]]) -> dict[str, dict[str, object]]:
    """The three releases: tree files (repo paths) and manifest entries."""
    t0, a0, d0 = ids["tools"]["t0"], ids["app"]["a0"], ids["docs"]["d0"]
    r001_files = {"src/nocap/__init__.py": init_py("0.0.1"), "src/nocap/movecheck.py": MOVECHECK_PY,
                  "tests/test_movecheck.py": TEST_MOVECHECK}
    r001 = [entry("own", p, t) for p, t in r001_files.items()]
    r010_files = {"src/nocap/__init__.py": init_py("0.1.0"), "src/nocap/check.py": CHECK_LIB,
                  "src/nocap/data/fixture.json": FIXTURE_JSON, "tests/test_check.py": TEST_CHECK_LIB}
    r010 = [
        entry("own", "src/nocap/__init__.py", init_py("0.1.0")),
        entry("module", "src/nocap/check.py", CHECK_LIB, repo=TOOLS, commit=t0,
              path="scripts/check.py", src=CHECK_PY, rebind=("TOOL",)),
        entry("data", "src/nocap/data/fixture.json", FIXTURE_JSON, repo=TOOLS, commit=t0,
              path="scripts/fixture.json", src=FIXTURE_JSON),
        entry("test", "tests/test_check.py", TEST_CHECK_LIB, repo=TOOLS, commit=t0,
              path="tests/test_check.py", src=TEST_CHECK, rebind=("TOOL",)),
    ]
    retire = {"repository": DOCS, "commit": d0, "path": "vendor/shared.py",
              "blob": blob_id(SHARED_VENDORED.encode())}
    r020_files = {"src/nocap/__init__.py": init_py("0.2.0"), "src/nocap/score.py": SCORE_LIB,
                  "src/nocap/shared.py": SHARED_LIB}
    r020 = [
        entry("own", "src/nocap/__init__.py", init_py("0.2.0")),
        entry("module", "src/nocap/score.py", SCORE_LIB, repo=APP, commit=a0,
              path="core/score.py", src=SCORE_PY),
        entry("module", "src/nocap/shared.py", SHARED_LIB, repo=TOOLS, commit=t0,
              path="scripts/shared.py", src=SHARED_PY, retires=[retire]),
    ]
    return {"0.0.1": {"files": r001_files, "entries": r001},
            "0.1.0": {"files": r010_files, "entries": r010},
            "0.2.0": {"files": r020_files, "entries": r020}}


def moves_table(rel: dict[str, dict[str, object]]) -> str:
    """The independent move table: one row per move entry, built from the good releases."""
    out: list[str] = []
    for version, r in rel.items():
        for e in r["entries"]:  # type: ignore[union-attr]
            if e["kind"] == "own":
                continue
            out += ["[[move]]", f'release = "{version}"', f'kind = "{e["kind"]}"',
                    f'source_repository = "{e["source_repository"]}"',
                    f'source_path = "{e["source_path"]}"', f'destination = "{e["destination"]}"']
            for r2 in e.get("retires", []):
                out += ["[[move.retires]]", f'repository = "{r2["repository"]}"', f'path = "{r2["path"]}"']
            out.append("")
    return "\n".join(out)


def record_line(name: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(data)}"


def write_wheel(path: Path, version: str, members: dict[str, bytes]) -> None:
    di = f"nocap-{version}.dist-info"
    meta = {f"{di}/METADATA": f"Metadata-Version: 2.3\nName: nocap\nVersion: {version}\n".encode(),
            f"{di}/WHEEL": b"Wheel-Version: 1.0\nGenerator: fixture\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    allm = {**members, **meta}
    record = "\n".join([record_line(n, d) for n, d in sorted(allm.items())] + [f"{di}/RECORD,,", ""])
    allm[f"{di}/RECORD"] = record.encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(allm):
            info = zipfile.ZipInfo(name, ZERO_DATE)
            info.external_attr = 0o644 << 16
            z.writestr(info, allm[name])


def tree_at(rel: dict[str, dict[str, object]], upto: str) -> dict[str, str]:
    """Repository files of the library after release `upto`, manifests included."""
    files: dict[str, str] = {}
    for version, r in rel.items():
        files.update(r["files"])  # type: ignore[arg-type]
        files[f"src/nocap/_moves/{version}.toml"] = manifest_text(version, r["entries"])  # type: ignore[arg-type]
        if version == upto:
            break
    return files


def wheel_members(files: dict[str, str]) -> dict[str, bytes]:
    return {p[len("src/"):]: t.encode() for p, t in files.items() if p.startswith("src/nocap/")}


def build_wheels(sdir: Path, rel: dict[str, dict[str, object]],
                 override: dict[str, dict[str, bytes | None]] | None = None) -> dict[str, str]:
    """Write one wheel per release. `override[version]` edits members (None deletes)."""
    out: dict[str, str] = {}
    for version in rel:
        members = wheel_members(tree_at(rel, version))
        for k, v in (override or {}).get(version, {}).items():
            if v is None:
                members.pop(k, None)
            else:
                members[k] = v
        name = f"wheels/nocap-{version}-py3-none-any.whl"
        write_wheel(sdir / name, version, members)
        out[version] = name
    return out


def build_library(sdir: Path, rel: dict[str, dict[str, object]]) -> dict[str, str]:
    """A library repository with one commit per release. Return release -> commit."""
    lib = Repo(sdir / "lib")
    commits = {"0.0.0": lib.commit({"src/nocap/__init__.py": init_py("0.0.0")}, "scaffold")}
    for version, r in rel.items():
        files = dict(r["files"])  # type: ignore[arg-type]
        files[f"src/nocap/_moves/{version}.toml"] = manifest_text(version, r["entries"])  # type: ignore[arg-type]
        commits[version] = lib.commit(files, f"release {version}")
    return commits


# --------------------------------------------------------------- scenarios


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_inputs(sdir: Path, sid: str, layer: str, body: list[str]) -> None:
    (sdir / "inputs.toml").write_text("\n".join([f'id = "{sid}"', f'layer = "{layer}"', "", *body, ""]))


def run2_inputs(sdir: Path, consumer: str, clone: str, tip: str, new: str,
                prev: str | None, merge_base: str | None = None) -> list[str]:
    body = ["[run2]", f'consumer_repository = "{consumer}"', f'consumer_clone = "../_repos/{clone}"',
            f'target_tip = "{tip}"', f'new_wheel = "{new}"']
    if prev:
        body.append(f'previous_wheel = "{prev}"')
    if merge_base:
        body.append(f'merge_base = "{merge_base}"')
    return body


def run1_inputs(sdir: Path, commits: dict[str, str], version: str, prev: str) -> list[str]:
    return ["[run1]", 'library_clone = "lib"', f'base = "{commits[prev]}"', f'head = "{commits[version]}"',
            f'release = "{version}"', f'manifest = "src/nocap/_moves/{version}.toml"',
            'moves_table = "moves.toml"',
            "", "[run1.clones]", f'"{TOOLS}" = "../_repos/tools"', f'"{APP}" = "../_repos/app"',
            f'"{DOCS}" = "../_repos/docs"']


def build(out: Path) -> list[str]:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    ids = build_sources(out / "_repos")
    good = releases(ids)
    table = moves_table(good)
    lock: list[str] = []

    def scenario(sid: str) -> Path:
        sdir = out / sid
        sdir.mkdir()
        return sdir

    def done(sdir: Path) -> None:
        h = hashlib.sha256()
        for p in sorted(sdir.rglob("*")):
            if p.is_file() and (p.name == "inputs.toml" or p.suffix in (".whl", ".toml")) and "lib" not in p.parts:
                h.update(str(p.relative_to(sdir)).encode() + b"\0" + sha256_file(p).encode() + b"\n")
        lock.append(f"{sdir.name} {h.hexdigest()}")

    # ---------------- run 1 -------------------------------------------------
    def r1(sid: str, version: str, prev: str, rel: dict[str, dict[str, object]],
           tbl: str | None = None) -> None:
        sdir = scenario(sid)
        commits = build_library(sdir, rel)
        (sdir / "moves.toml").write_text(table if tbl is None else tbl)
        write_inputs(sdir, sid, "run1", run1_inputs(sdir, commits, version, prev))
        done(sdir)

    def edit(version: str, fn) -> dict[str, dict[str, object]]:  # type: ignore[no-untyped-def]
        rel = copy.deepcopy(good)
        fn(rel[version])
        return rel

    def find(r: dict[str, object], dest: str) -> dict[str, object]:
        return next(e for e in r["entries"] if e["destination"] == dest)  # type: ignore[union-attr]

    r1("R1-01", "0.1.0", "0.0.1", good)
    r1("R1-02", "0.2.0", "0.1.0", good)
    r1("R1-03", "0.1.0", "0.0.1", edit("0.1.0", lambda r: find(r, "src/nocap/check.py").update(
        source_commit=ids["tools"]["side"])))
    r1("R1-04", "0.1.0", "0.0.1", edit("0.1.0", lambda r: find(r, "src/nocap/check.py").update(
        source_blob=blob_id(CHECK_DRIFT.encode()))))
    r1("R1-05", "0.1.0", "0.0.1", edit("0.1.0", lambda r: find(r, "src/nocap/check.py").update(
        destination_blob=blob_id(CHECK_PY.encode()))))
    r1("R1-06", "0.1.0", "0.0.1", edit("0.1.0", lambda r: r.update(entries=[])))
    r1("R1-07", "0.1.0", "0.0.1", edit("0.1.0", lambda r: r["entries"].pop(0)))  # __init__ own dropped
    r1("R1-08", "0.1.0", "0.0.1", edit("0.1.0", lambda r: r["entries"].append(
        entry("own", "src/nocap/absent.py", "x = 1\n"))))
    r1("R1-09", "0.1.0", "0.0.1", edit("0.1.0", lambda r: r["entries"].append(
        copy.deepcopy(find(r, "src/nocap/data/fixture.json")))))
    # F2: the moved module listed as own, and its bytes changed.
    def own_moved(r: dict[str, object]) -> None:
        bad = CHECK_LIB.replace("else 1", "else 3")
        r["files"]["src/nocap/check.py"] = bad  # type: ignore[index]
        r["entries"] = [e for e in r["entries"] if e["destination"] != "src/nocap/check.py"]  # type: ignore[union-attr]
        r["entries"].append(entry("own", "src/nocap/check.py", bad))  # type: ignore[union-attr]
    r1("R1-10", "0.1.0", "0.0.1", edit("0.1.0", own_moved))
    # F2 controls: an own path the table does not name passes; a table row with no entry fails.
    def extra_own(r: dict[str, object]) -> None:
        r["files"]["src/nocap/util.py"] = "def one():\n    return 1\n"  # type: ignore[index]
        r["entries"].append(entry("own", "src/nocap/util.py", "def one():\n    return 1\n"))  # type: ignore[union-attr]
    r1("R1-11", "0.1.0", "0.0.1", edit("0.1.0", extra_own))
    table_plus = table + "\n".join(["[[move]]", 'release = "0.1.0"', 'kind = "module"',
                                    f'source_repository = "{TOOLS}"', 'source_path = "scripts/extra.py"',
                                    'destination = "src/nocap/extra.py"', ""])
    r1("R1-12", "0.1.0", "0.0.1", good, tbl=table_plus)
    table_minus = table.replace(
        '[[move]]\nrelease = "0.1.0"\nkind = "data"\n'
        f'source_repository = "{TOOLS}"\nsource_path = "scripts/fixture.json"\n'
        'destination = "src/nocap/data/fixture.json"\n\n', "")
    assert table_minus != table
    r1("R1-13", "0.1.0", "0.0.1", good, tbl=table_minus)
    # F4: retired copy recorded at d0 (AST equal) passes (R1-02); at the fixed commit it differs.
    r1("R1-14", "0.2.0", "0.1.0", edit("0.2.0", lambda r: find(r, "src/nocap/shared.py").update(
        retires=[{"repository": DOCS, "commit": ids["docs"]["fixed"], "path": "vendor/shared.py",
                  "blob": blob_id(SHARED_VENDORED_FIXED.encode())}])))
    r1("R1-15", "0.2.0", "0.1.0", edit("0.2.0", lambda r: find(r, "src/nocap/shared.py").pop("retires")))

    # ---------------- run 2 -------------------------------------------------
    def r2(sid: str, consumer: str, clone: str, tip: str, new: str, prev: str | None,
           rel: dict[str, dict[str, object]] | None = None,
           override: dict[str, dict[str, bytes | None]] | None = None,
           merge_base: str | None = None) -> None:
        sdir = scenario(sid)
        wheels = build_wheels(sdir, rel or good, override)
        write_inputs(sdir, sid, "run2", run2_inputs(sdir, consumer, clone, tip, wheels[new],
                                                     wheels[prev] if prev else None, merge_base))
        done(sdir)

    T, A, Dd = ids["tools"], ids["app"], ids["docs"]
    r2("R2-01", APP, "app", A["a0"], "0.2.0", None)                       # first pin, clean chain
    r2("R2-02", TOOLS, "tools", T["drift"], "0.2.0", "0.0.1")             # F1 skipped release, drift in 0.1.0 source
    r2("R2-03", TOOLS, "tools", T["drift"], "0.2.0", None)                # F1 first pin, drift in 0.1.0 source
    r2("R2-04", TOOLS, "tools", T["shimmed"], "0.2.0", "0.1.0")           # F1 control: 0.1.0 out of range
    r2("R2-05", TOOLS, "tools", T["t0"], "0.2.0", "0.0.1")                # F1 skipped release, clean
    r2("R2-06", APP, "app", A["a0"], "0.2.0", "0.1.0",
       override={"0.2.0": {"nocap/_moves/0.1.0.toml": None}})            # F1 chain broken
    r2("R2-07", DOCS, "docs", Dd["d0"], "0.2.0", "0.1.0")                 # F4 retired copy unchanged
    r2("R2-08", DOCS, "docs", Dd["fixed"], "0.2.0", "0.1.0")              # F4 retired copy fixed at tip
    r2("R2-09", APP, "app", A["a0"], "0.2.0", "0.1.0")                    # F4 control: other consumer's record
    r2("R2-10", DOCS, "docs", Dd["gone"], "0.2.0", "0.1.0")               # F4 retired copy absent at tip
    r2("R2-11", DOCS, "docs", Dd["d0"], "0.2.0", "0.1.0",
       override={"0.2.0": {"nocap/shared.py": SHARED_LIB.replace("not row", "row").encode()}})  # external member differs
    r2("R2-12", APP, "app", A["a0"], "0.2.0", "0.1.0",
       override={"0.2.0": {"nocap/score.py": SCORE_LIB.replace("if fact)", "if fact or 1)").encode()}})  # local member differs
    r2("R2-13", APP, "app", A["drift"], "0.2.0", "0.1.0", merge_base=A["a0"])  # drift at tip, merge base clean
    r2("R2-14", APP, "app", A["a0"], "0.2.0", "0.0.1")                    # F8 test entry and dist-info in range, clean
    r2("R2-15", APP, "app", A["a0"], "0.2.0", "0.1.0",
       override={"0.2.0": {"nocap/extra.py": b"X = 1\n"}})               # F8 shipped member with no entry
    r2("R2-16", APP, "app", A["a0"], "0.2.0", "0.1.0",
       override={"0.2.0": {"nocap/score.py": None}})                     # F8 governing entry, member absent
    # own governs a later change to a file moved earlier in the range.
    later_own = copy.deepcopy(good)
    later_check = CHECK_LIB.replace('"""Judge an evidence file."""', '"""Judge an evidence file (v2)."""')
    later_own["0.2.0"]["files"]["src/nocap/check.py"] = later_check  # type: ignore[index]
    later_own["0.2.0"]["entries"].append(entry("own", "src/nocap/check.py", later_check))  # type: ignore[union-attr]
    r2("R2-17", TOOLS, "tools", T["t0"], "0.2.0", "0.0.1", rel=later_own)     # later own, clean source
    r2("R2-18", TOOLS, "tools", T["drift"], "0.2.0", "0.0.1", rel=later_own)  # later own, earlier move drifted
    r2("R2-19", APP, "app", A["a0"], "0.2.0", "0.1.0",
       override={"0.2.0": {"nocap/_moves/0.2.0.toml": b"schema = 1\nversion = \n"}})  # manifest unparsable
    r2("R2-20", APP, "app", "0" * 40, "0.2.0", "0.1.0")                   # target tip missing

    # ---------------- release run -----------------------------------------
    def rl(sid: str, digest: str | None, rel: dict[str, dict[str, object]] | None = None,
           override: dict[str, dict[str, bytes | None]] | None = None) -> None:
        sdir = scenario(sid)
        wheels = build_wheels(sdir, good, None)          # the published earlier releases
        cand = build_wheels(sdir / "candidate", rel or good, override)
        body = ["[release]", f'version = "0.2.0"', f'wheel = "candidate/{cand["0.2.0"]}"',
                'earlier_wheels = ["' + wheels["0.0.1"] + '", "' + wheels["0.1.0"] + '"]']
        if digest is not None:
            body.append(f'manifest_sha256 = "{digest}"')
        write_inputs(sdir, sid, "release", body)
        done(sdir)

    reviewed = hashlib.sha256(manifest_text("0.2.0", good["0.2.0"]["entries"]).encode()).hexdigest()  # type: ignore[arg-type]
    rl("RL-01", reviewed)
    wrong = edit("0.2.0", lambda r: (r["files"].__setitem__("src/nocap/score.py", SCORE_DRIFT),  # type: ignore[union-attr]
                                      find(r, "src/nocap/score.py").update(destination_blob=blob_id(SCORE_DRIFT.encode()))))
    rl("RL-02", reviewed, rel=wrong)                                       # F5 wrong snapshot, self-consistent
    rl("RL-03", reviewed, override={"0.2.0": {"nocap/_moves/0.1.0.toml":
                                              manifest_text("0.1.0", good["0.1.0"]["entries"][:2]).encode()}})  # type: ignore[index]
    rl("RL-04", reviewed, override={"0.2.0": {"nocap/score.py": SCORE_DRIFT.encode()}})  # member not the reviewed blob
    rl("RL-05", None)
    rl("RL-06", reviewed, override={"0.2.0": {"nocap/_moves/0.0.1.toml": None}})
    # The run-1 digest of R1-02 must equal the release input of RL-01.
    lock.append(f"reviewed-manifest-0.2.0 {reviewed}")
    return lock


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    lock = build(Path(argv[0]))
    if "--lock" in argv:
        print("\n".join(lock))
    if "--check" in argv:
        want = Path(argv[argv.index("--check") + 1]).read_text().split("\n")
        want = [w for w in want if w and not w.startswith("#")]
        if want != lock:
            for a, b in zip(want, lock):
                if a != b:
                    print(f"lock mismatch: want {a} got {b}")
            print(f"lock: {len(want)} wanted, {len(lock)} built")
            return 1
        print(f"lock ok: {len(lock)} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
