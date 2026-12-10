#!/bin/sh
# Reproduce the reviewed head's install-proof false pass on a gutted wheel.
#
# The reviewed `ci/install_proof.sh` inserted the pip --target directory on
# sys.path and imported `nocap` in a process that also had the editable
# environment on sys.path. Removing `nocap/` from the wheel still passed,
# because the checkout supplied the module.
#
# usage: repro-install-gutted.sh REPO PYTHON [CHECKER]
#   REPO    tree to build (the reviewed head, or the fix)
#   PYTHON  interpreter with the project's editable install (uv's .venv)
#   CHECKER ci/install_check.py to probe (defaults to REPO's own copy, which
#           the reviewed head does not have)
set -eu

repo="${1:?usage: repro-install-gutted.sh REPO PYTHON [CHECKER]}"
py="${2:?usage: repro-install-gutted.sh REPO PYTHON [CHECKER]}"
checker="${3:-$repo/ci/install_check.py}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

(cd "$repo" && uv build --out-dir "$work/dist" >/dev/null)
wheel="$(ls "$work"/dist/nocap-*.whl)"
version="$(printf '%s' "$(basename "$wheel")" | sed -E 's/^nocap-([^-]+)-py3-none-any\.whl$/\1/')"
mkdir -p "$work/gutted"
gutted="$work/gutted/nocap-$version-py3-none-any.whl"
"$py" - "$wheel" "$gutted" <<'PY'
import sys
import zipfile

source, destination = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(source) as reader, zipfile.ZipFile(destination, "w") as writer:
    for info in reader.infolist():
        if info.filename.startswith("nocap/"):
            continue
        writer.writestr(info, reader.read(info.filename))
print(f"gutted wheel: {destination} (nocap/ removed)")
PY

uv pip install --python "$py" --quiet --no-deps --target "$work/site" "$gutted"
echo "-- import from the gutted target without isolation (the reviewed check):"
"$py" - "$work/site" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
import nocap

print(f"imported nocap {nocap.__version__} from {nocap.__file__}")
PY
echo "-- the same target through the isolated checker:"
set +e
"$py" -I -S "$checker" site "$work/site" "$version"
echo "checker exit: $?"
