#!/bin/sh
# Probe: a wheel with no nocap package is rejected by the isolated checker.
set -eu
work=.gate-probe
rm -rf "$work"
mkdir -p "$work"
trap 'rm -rf "$work"' EXIT
python3 tests/fixtures/install/wheels.py "$work/gutted.whl"
if python3 -I -S ci/install_check.py wheel "$work/gutted.whl" 0.0.0; then
    echo "expected the gutted wheel to be rejected"
    exit 1
fi
echo "gutted wheel rejected as required"
