#!/usr/bin/env python3
"""Verify that an import of ``nocap`` comes from the artifact under test.

``ci/install_proof.sh`` runs this module in an isolated interpreter
(``python -I -S``): no ambient site-packages and no editable-install path can
supply ``nocap``. The check therefore proves two things at once:

- the wheel installed into the target contains the package;
- the module Python imported is the one inside the target, or inside the wheel
  zip, not a copy that happened to be importable from the checkout.

``site`` checks an installed ``--target`` directory; ``wheel`` checks a wheel
zip imported directly. A missing package, an origin outside the target, or a
version mismatch exits 1 with a message naming the path it saw.

``tests/test_install_proof.py`` builds a valid target, a gutted wheel and an
ambient module, and asserts each is judged correctly.
"""

from __future__ import annotations

import argparse
import importlib
import os
import sys
from pathlib import Path
from typing import NoReturn


def _fail(message: str) -> NoReturn:
    raise SystemExit(f"install proof FAILED: {message}")


def _origin(module: object, describe: str, *, resolve: bool) -> Path:
    origin = getattr(module, "__file__", None)
    if not isinstance(origin, str):
        _fail(f"{describe} imported a module without a file origin")
    path = Path(os.path.abspath(origin))
    # A wheel import reports a path inside the zip; resolving it would fail.
    return path.resolve() if resolve else path


def _display(path: Path) -> str:
    """Render a path relative to the working directory when it is inside it."""
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def _root(mode: str, entry: Path) -> Path:
    if mode == "site":
        return entry.resolve()
    return Path(os.path.abspath(str(entry)))


def check(mode: str, entry: Path, version: str) -> None:
    """Import ``nocap`` from ``entry`` and require its origin inside it."""
    if not entry.exists():
        _fail(f"{mode} target {_display(entry)} does not exist")
    root = _root(mode, entry)
    sys.path.insert(0, str(root))
    try:
        module = importlib.import_module("nocap")
    except ModuleNotFoundError as error:
        _fail(f"{mode} target {_display(entry)} does not provide nocap: {error}")
    origin = _origin(module, f"{mode} target {_display(entry)}", resolve=mode == "site")
    if root not in origin.parents and origin != root:
        _fail(f"imported {_display(origin)}, which is outside the {mode} target {_display(root)}")
    found = getattr(module, "__version__", None)
    if found != version:
        _fail(f"imported nocap {found!r} from {_display(origin)}, want version {version!r}")
    relative = origin.relative_to(root) if root in origin.parents else origin
    print(f"install proof: {mode} import resolved to {relative} (inside the target)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="verify an installed nocap import")
    parser.add_argument("mode", choices=("site", "wheel"))
    parser.add_argument("entry", type=Path)
    parser.add_argument("version")
    args = parser.parse_args(argv)
    check(args.mode, args.entry, args.version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
