# Contributing

Pull requests go to `main` on GitHub. A maintainer reviews and merges them;
authorship is kept.

## Before you open a pull request

Run the same checks as CI:

```sh
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest bench
uv run python -m ci.gates.scope
uv run python -m ci.gates.oracle
uv run python -m ci.gates.mutation --declared
sh ci/install_proof.sh
```

## Rules for evidence

- A new scorer rule comes with one oracle row per outcome class and one
  failing fixture per row. A row without a failing fixture proves nothing.
- A declared mutant names the oracle row that kills it. If you delete the
  assertion that kills it, the gate must name the mutant as a survivor.
- A `mutmut` survivor is fixed, or listed in `mutants/equivalent.toml` with a
  reason. That file is reviewed as code.
- A scorer module declares `MODULE_KIND = "scorer"` and imports no I/O, clock,
  process or network module, and calls no `open`. A runner module declares
  `MODULE_KIND = "runner"`.
- Keep the library free of runtime dependencies. The wheel must install with
  `--no-deps` and import from its zip.
- A number in a docstring or the README names its source.
