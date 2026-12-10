#!/bin/sh
# Re-run the D3 gate matrix on 3.11, 3.13 and 3.14 and write matrix.txt.
# Usage: run-matrix.sh <repo-root> <output-file>
set -u
root="$1"
out="$2"
cd "$root" || exit 1
: > "$out"
fail=0

gate() {
    # gate <label> <command...>
    label="$1"; shift
    text="$("$@" 2>&1)"; rc=$?
    printf '%s\n' "$text" | tail -n 1
    if [ "$rc" -ne 0 ]; then
        echo "FAILED ($rc): $*"
        printf '%s\n' "$text"
        fail=1
    fi
}

for v in 3.11 3.13 3.14; do
    echo "########## python $v" >> "$out"
    if ! uv sync --locked --python "$v" >/dev/null 2>&1; then
        echo "sync failed for $v" >> "$out"
        fail=1
        continue
    fi
    uv run --python "$v" python -c 'import sys;print("Python %d.%d.%d"%sys.version_info[:3])' >> "$out" 2>&1

    if uv run --python "$v" ruff check . >/dev/null 2>&1; then echo "ruff: ok" >> "$out"; else echo "ruff: FAIL" >> "$out"; fail=1; fi
    if uv run --python "$v" ruff format --check . >/dev/null 2>&1; then echo "format: ok" >> "$out"; else echo "format: FAIL" >> "$out"; fail=1; fi

    text="$(uv run --python "$v" mypy 2>&1)"; rc=$?
    printf '%s\n' "$text" | tail -n 1 >> "$out"
    [ "$rc" -eq 0 ] || { echo "mypy FAILED" >> "$out"; fail=1; }

    text="$(uv run --python "$v" pytest -q -p no:cacheprovider 2>&1)"; rc=$?
    printf '%s\n' "$text" | tail -n 1 >> "$out"
    [ "$rc" -eq 0 ] || { echo "pytest FAILED" >> "$out"; fail=1; }

    for mod in "ci.gates.scope" "ci.gates.oracle" "ci.gates.mutation --declared" "ci.gates.mutation --tool" "ci.gates.buildconstraints" "ci.gates.version"; do
        # shellcheck disable=SC2086
        text="$(uv run --python "$v" python -m $mod 2>&1)"; rc=$?
        printf '%s\n' "$text" | tail -n 1 >> "$out"
        [ "$rc" -eq 0 ] || { echo "gate FAILED: $mod" >> "$out"; fail=1; }
    done

    text="$(uv run --python "$v" pytest -q -p no:cacheprovider bench 2>&1)"; rc=$?
    printf '%s\n' "$text" | tail -n 1 >> "$out"
    [ "$rc" -eq 0 ] || { echo "bench FAILED" >> "$out"; fail=1; }

    echo >> "$out"
done

exit "$fail"