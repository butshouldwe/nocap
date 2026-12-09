#!/bin/sh
# ADR-072 D3.6 install proof.
#
# Build a wheel and an sdist from the lock, install the wheel on the 3.11 floor
# with --require-hashes --no-deps, import it from the installed tree and from
# the wheel zip, then prove a wrong hash is refused.
set -eu

PYTHON="${PYTHON:-python3.11}"
DIST="${DIST:-dist-install-proof}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

rm -rf "$DIST"
uv build --out-dir "$DIST" >/dev/null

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
"$PYTHON" - "$WORK/site" "$version" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
import nocap

assert nocap.__version__ == sys.argv[2], (nocap.__version__, sys.argv[2])
PY

PYTHONPATH="$wheel_abs" "$PYTHON" - "$version" <<'PY'
import sys

import nocap

assert nocap.__version__ == sys.argv[1], (nocap.__version__, sys.argv[1])
PY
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
