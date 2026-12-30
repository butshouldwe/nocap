# nocap

[![CodSpeed](https://img.shields.io/endpoint?url=https://codspeed.io/badge.json)](https://app.codspeed.io/butshouldwe/nocap?utm_source=badge)

Verdicts on evidence: a typed, dependency-free Python library that decides
whether a recorded fact set passes, fails or has no result.

`nocap` holds the code that judges evidence, not the code that produces it.
A vacuous check is cap: a check that passes without testing what it claims.
This library exists to make that class of check fail in CI instead of in
review.

## Compare a moved file

`nocap.movecheck` compares file contents, not paths. By default `compare()`
compares Python syntax after normalization. Use `kind="data"` for bytes.

```python
from nocap.movecheck import compare

result = compare("a + b", "a - b")
assert result.outcome == "fail"
print(result.detail)
```

`score({"source": "a + b", "destination": "a - b"})` returns only the
verdict: `pass`, `fail` or `no_result`. The caller supplies the contents;
the scorer does not read Git or wheels.

## Gates that must be green from the first commit

| Gate | What proves it can fail |
| --- | --- |
| `mypy --strict`, `ruff` | the code does not typecheck or lint |
| Pinned `uv` and SHA-pinned actions | a changed pin fails the step |
| CPython 3.11, 3.13, 3.14 | the matrix runs the suite on each |
| Oracle table | `tests/fixtures/oracle/` projects with a missing row, an unknown rule, a missing fixture and a fixture that passes |
| Declared mutants | `tests/fixtures/mutation/survivor` names a survivor when the killing row is deleted |
| `mutmut` | an unlisted survivor fails; a stale `equivalent.toml` entry fails |
| CodSpeed | report-only; the job runs and never blocks a merge |
| Install proof | `ci/install_proof.sh` installs the wheel by hash and refuses a wrong hash |
| D1 scope checks | `tests/fixtures/scope/` modules that import a clock, call `open`, read the network or read an undeclared environment variable |

Every gate above has a failing fixture in the repository. The gate's own test
runs that fixture and asserts the gate rejects it, so a check that stops
catching its fixture fails the suite.

## Install

Release assets only. There is no PyPI release by design.

```text
nocap @ https://github.com/butshouldwe/nocap/releases/download/v0.1.0/nocap-0.1.0-py3-none-any.whl --hash=sha256:<64 hex>
```

```sh
python3 -m pip install --no-deps --only-binary=:all: --require-hashes -r pins.txt
```

The wheel has no runtime dependencies and imports from its own zip, so a
consumer that cannot install anything can still put the wheel on `sys.path`.

## Development loop

```sh
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest bench                 # add --codspeed to measure, as the CI job does
uv run python -m ci.gates.scope
uv run python -m ci.gates.oracle
uv run python -m ci.gates.mutation --declared
uv run python -m ci.gates.mutation --tool
sh ci/install_proof.sh
```

See `AGENTS.md` for the rules and `CONTRIBUTING.md` before opening a pull
request. Report security problems as `SECURITY.md` describes.
