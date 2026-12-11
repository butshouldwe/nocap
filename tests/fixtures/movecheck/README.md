# movecheck oracle

The frozen oracle for `nocap.movecheck`: 79 rows, each an input pair, an
expected exit and the finding it closes. Exits: 0 equal, 1 unequal, 2 no
result. Nothing here imports movecheck. The first movecheck release copies the
directory unchanged to `tests/fixtures/movecheck/` and adds one test adapter per
layer.

| File | What it holds |
|---|---|
| `oracle.toml` | the rows: `id`, `layer`, `kind`, `rebind`, `expect`, `finding`, `transcript`, `what` |
| `pairs/<id>/` | `source.*` and `destination.*` for each `compare` row |
| `build.py` | builds the Git repositories and wheels for the `run1`, `run2` and `release` rows |
| `scenarios.lock` | one sha256 per built scenario; `build.py OUT --check scenarios.lock` proves a rebuild |
| `witness.py` | runs the behaviour pairs in CPython and checks that each verdict matches a real change, or no change |
| `check_bundle.py` | the self-check: ids, files, lock, witnesses, a failing row per finding |

## Layers

- `compare`: one source file against one destination file.
- `run1`: a library pull request head against its sources and the move table.
- `run2`: a consumer pin, from the previous wheel (or none) to the new wheel,
  against the consumer's target branch tip.
- `release`: a candidate wheel against the reviewed manifest digest and the
  earlier released wheels.

Each built scenario has `inputs.toml`, with paths relative to the scenario
directory. Repository ids are neutral URLs under `forge.invalid`.

## Requirements

CPython 3.11 or later and `git` 2.28 or later. Checked on CPython 3.11.15,
3.13.5 and 3.14.9 with git 2.47.3.

```text
python check_bundle.py
```
