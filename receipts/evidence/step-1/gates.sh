#!/bin/sh
# Step-1 gate evidence.
#
# Every gate runs twice: on a valid input (the repository or a passing control;
# must exit 0) and on the fixture that breaks it (must exit 1). A mismatch is a
# failure of this script, so a gate that stops catching its fixture cannot be
# reported as green.
set -u

bad=0
check() {
    name="$1"
    want="$2"
    shift 2
    echo "== $name"
    echo "+ $*"
    "$@" 2>&1
    got=$?
    echo "-- exit $got (want $want)"
    if [ "$got" -ne "$want" ]; then
        echo "-- MISMATCH"
        bad=1
    fi
    echo
}

PY="${PY:-python3}"
tmp="$(mktemp -d .gate-tmp.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT

check "D1 scope: the package passes" 0 $PY -m ci.gates.scope
check "D1 scope: a scorer that imports a clock fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/scorer_io_import.py
check "D1 scope: a scorer that calls open fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/scorer_open_call.py
check "D1 scope: a module that imports the network fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/runner_network_import.py
check "D1 scope: an undeclared environment read fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_env_read.py
check "D1 scope: from os import environ fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_env_from_import.py
check "D1 scope: from os import environ as env fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_env_from_import_alias.py
check "D1 scope: import os as o fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_env_import_alias.py
check "D1 scope: from os import getenv as g fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_env_getenv_alias.py
check "D1 scope: from os import * is rejected" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_env_star_import.py
check "D1 scope: a third-party import fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_third_party.py
check "D1 scope: a module with no kind fails" 1 \
    $PY -m ci.gates.scope --file tests/fixtures/scope/module_no_kind.py

check "oracle: the empty package passes" 0 $PY -m ci.gates.oracle
check "oracle: a rule without rows fails" 1 $PY -m ci.gates.oracle \
    --package tests/fixtures/oracle/rule_without_row/src/fix_rule_without_row \
    --table tests/fixtures/oracle/rule_without_row/table.json \
    --fixtures-root tests/fixtures/oracle/rule_without_row/fixtures
check "oracle: an unknown rule fails" 1 $PY -m ci.gates.oracle \
    --package tests/fixtures/oracle/unknown_rule/src/fix_unknown_rule \
    --table tests/fixtures/oracle/unknown_rule/table.json \
    --fixtures-root tests/fixtures/oracle/unknown_rule/fixtures
check "oracle: a missing fixture fails" 1 $PY -m ci.gates.oracle \
    --package tests/fixtures/oracle/missing_fixture/src/fix_missing_fixture \
    --table tests/fixtures/oracle/missing_fixture/table.json \
    --fixtures-root tests/fixtures/oracle/missing_fixture/fixtures
check "oracle: a fixture that passes fails the gate" 1 $PY -m ci.gates.oracle \
    --package tests/fixtures/oracle/fixture_passes/src/fix_fixture_passes \
    --table tests/fixtures/oracle/fixture_passes/table.json \
    --fixtures-root tests/fixtures/oracle/fixture_passes/fixtures
check "oracle: a row that names another callable fails" 1 $PY -m ci.gates.oracle \
    --package tests/fixtures/oracle/row_target_mismatch/src/fix_row_target_mismatch \
    --table tests/fixtures/oracle/row_target_mismatch/table.json \
    --fixtures-root tests/fixtures/oracle/row_target_mismatch/fixtures

check "mutation: no declared mutants passes" 0 $PY -m ci.gates.mutation --declared
check "mutation: a deleted killing row names a survivor" 1 $PY -m ci.gates.mutation \
    --declared --root tests/fixtures/mutation/survivor \
    --declared-file mutants/declared.toml
check "mutation: the same mutant is killed when its row exists" 0 $PY -m ci.gates.mutation \
    --declared --root tests/fixtures/mutation/killed \
    --declared-file mutants/declared.toml
check "mutation: no scorer modules passes the tool gate" 0 $PY -m ci.gates.mutation --tool
cp -R tests/fixtures/mutation/untested "$tmp/untested"
check "mutation: a function with no tests fails the tool gate" 1 $PY -m ci.gates.mutation \
    --tool --root "$tmp/untested" --pyproject pyproject.toml

check "build constraints: the release build is pinned" 0 $PY -m ci.gates.buildconstraints
check "build constraints: a missing hash fails" 1 $PY -m ci.gates.buildconstraints \
    --pyproject tests/fixtures/buildconstraints/unhashed/pyproject.toml \
    --constraints tests/fixtures/buildconstraints/unhashed/build-constraints.txt
check "build constraints: a version drift fails" 1 $PY -m ci.gates.buildconstraints \
    --pyproject tests/fixtures/buildconstraints/drift/pyproject.toml \
    --constraints tests/fixtures/buildconstraints/drift/build-constraints.txt
check "build constraints: an unpinned build requirement fails" 1 \
    $PY -m ci.gates.buildconstraints \
    --pyproject tests/fixtures/buildconstraints/unpinned/pyproject.toml \
    --constraints tests/fixtures/buildconstraints/unpinned/build-constraints.txt

check "version: the repository declarations agree" 0 $PY -m ci.gates.version
check "version: a mismatch fails" 1 $PY -m ci.gates.version \
    --pyproject tests/fixtures/version/mismatch/pyproject.toml \
    --init tests/fixtures/version/mismatch/nocap/__init__.py

check "lint: the repository is clean" 0 $PY -m ruff check .
check "lint: an unused import fails" 1 $PY -m ruff check --isolated --select F401 \
    tests/fixtures/gates/lint_offence.py

printf '[mypy]\n' >"$tmp/mypy.ini"
check "types: the repository is clean" 0 $PY -m mypy --no-incremental
check "types: a wrong return type fails" 1 $PY -m mypy --config-file "$tmp/mypy.ini" \
    --no-incremental --strict tests/fixtures/gates/type_offence.py

check "install proof: the wheel installs and imports from the target" 0 sh ci/install_proof.sh
$PY tests/fixtures/install/wheels.py "$tmp/gutted-0.0.0-py3-none-any.whl"
check "install proof: a gutted wheel fails" 1 $PY -I -S ci/install_check.py wheel \
    "$tmp/gutted-0.0.0-py3-none-any.whl" 0.0.0

if [ "$bad" -ne 0 ]; then
    echo "EVIDENCE FAILED: at least one gate did not match its expectation"
    exit 1
fi
echo "EVIDENCE OK: every gate passed on a valid input and failed on its fixture"
