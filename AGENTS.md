# nocap: agent guide

## What this repo is

The verification library from ADR-072: one tested home for code that turns
recorded facts into a verdict. Step 0 is the empty package and its founding
gates.

## Rules

1. **A verdict, not an operation.** Code belongs here when its output is
   `pass`, `fail` or `no_result`. Code that performs the operation belongs in
   the caller's tooling.
2. **Each module declares its kind.** `MODULE_KIND = "scorer"` or `"runner"`.
   A scorer is pure: no `os`, `subprocess`, `time`, `socket`, no `open`, no
   network, no env read. The D1 gate checks this on every module.
3. **No runtime dependencies.** `dependencies = []`, standard library only.
4. **Every gate has a failing fixture.** A check with no fixture that fails it
   is decoration; `tests/` runs each fixture and asserts the rejection.
5. **The oracle table is the judge.** Rows map facts to outcomes; each row
   names a fixture that returns something else.
6. **Mutation survivors are listed with a reason, or fixed.**

## Development loop

```sh
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest bench
uv run python -m ci.gates.scope
uv run python -m ci.gates.oracle
uv run python -m ci.gates.mutation --declared
uv run python -m ci.gates.mutation --tool
sh ci/install_proof.sh
```

Lockfile: commit `uv.lock`; installs never rewrite it (`uv sync --locked`).

## Delivery

GitHub `butshouldwe/nocap`. Changes land on `main` through pull requests.
Releases are `workflow_dispatch` runs in the `release` environment, which
requires Steve's approval. Do not tag by hand.
