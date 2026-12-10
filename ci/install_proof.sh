#!/bin/sh
# ADR-072 D3.6 install proof.
#
# Build a wheel and an sdist from the lock, install the wheel on the 3.11 floor
# with --require-hashes --no-deps, import it from the installed tree and from
# the wheel zip, then prove a wrong hash is refused.
set -eu

PYTHON="${PYTHON:-}"
DIST="${DIST:-dist-install-proof}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# Resolve the 3.11 floor interpreter. $PYTHON wins when the caller sets it.
# Otherwise ask uv, which installed the interpreter the workflow synced: the
# runner has no python3.11 on PATH, so a hard-coded name exits 127 there.
if [ -z "$PYTHON" ]; then
    PYTHON="$(uv python find 3.11 2>/dev/null || true)"
fi
if [ -z "$PYTHON" ]; then
    echo "install proof FAILED: \$PYTHON is unset and 'uv python find 3.11' found no interpreter." >&2
    echo "Set PYTHON to a Python 3.11+ executable or run 'uv python install 3.11'." >&2
    exit 1
fi
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "install proof FAILED: PYTHON='$PYTHON' is not an executable." >&2
    echo "Set PYTHON to a Python 3.11+ executable or run 'uv python install 3.11'." >&2
    exit 1
fi
if ! "$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
    echo "install proof FAILED: PYTHON='$PYTHON' is $("$PYTHON" -V 2>&1), below the 3.11 floor." >&2
    exit 1
fi
# uv-created virtual environments ship without pip. Seed it from the standard
# library so the hash-checked install below runs a real pip.
if ! "$PYTHON" -m pip --version >/dev/null 2>&1; then
    "$PYTHON" -m ensurepip --default-pip >/dev/null
fi
if ! "$PYTHON" -m pip --version >/dev/null 2>&1; then
    echo "install proof FAILED: PYTHON='$PYTHON' has no pip and ensurepip could not add one." >&2
    exit 1
fi

rm -rf "$DIST"
uv build --out-dir "$DIST" --build-constraint build-constraints.txt --require-hashes >/dev/null

wheel="$(ls "$DIST"/nocap-*.whl)"
sdist="$(ls "$DIST"/nocap-*.tar.gz)"
name="$(basename "$wheel")"
version="$(printf '%s' "$name" | sed -E 's/^nocap-([^-]+)-py3-none-any\.whl$/\1/')"
[ "$version" != "$name" ] || { echo "unexpected wheel name: $name"; exit 1; }
echo "install proof: built nocap $version ($(basename "$wheel"), $(basename "$sdist"))"

wheel_abs="$(cd "$(dirname "$wheel")" && pwd)/$(basename "$wheel")"
hash="$(python3 - "$wheel_abs" <<'PY'
import hashlib
import sys

print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())
PY
)"

printf 'nocap @ file://%s --hash=sha256:%s\n' "$wheel_abs" "$hash" >"$WORK/pins.txt"

"$PYTHON" -m pip install --quiet --disable-pip-version-check --no-deps \
    --only-binary=:all: --require-hashes --no-cache-dir \
    --target "$WORK/site" -r "$WORK/pins.txt"
# -I -S: no PYTHONPATH, no user site, no site-packages. Without it the
# editable environment that `uv sync` installed can supply `nocap` even when
# the wheel does not, and both checks below would pass on a gutted wheel.
"$PYTHON" -I -S ci/install_check.py site "$WORK/site" "$version"
"$PYTHON" -I -S ci/install_check.py wheel "$wheel_abs" "$version"
echo "install proof: installed and zip-imported nocap $version"

bad="$(python3 - "$hash" <<'PY'
import sys

digest = sys.argv[1]
print(("0" if digest[0] != "0" else "1") + digest[1:])
PY
)"
printf 'nocap @ file://%s --hash=sha256:%s\n' "$wheel_abs" "$bad" >"$WORK/bad-pins.txt"

if "$PYTHON" -m pip install --quiet --disable-pip-version-check --no-deps \
    --only-binary=:all: --require-hashes --no-cache-dir \
    --target "$WORK/bad-site" -r "$WORK/bad-pins.txt" >"$WORK/bad.log" 2>&1; then
    echo "install proof FAILED: a wrong hash installed"
    exit 1
fi
if ! grep -qi 'hash' "$WORK/bad.log"; then
    echo "install proof FAILED: the wrong-hash install failed for another reason"
    cat "$WORK/bad.log"
    exit 1
fi
echo "install proof: a wrong hash is refused"
