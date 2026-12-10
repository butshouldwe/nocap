"""The install proof must import from the target, never from the checkout.

At the reviewed head, ``ci/install_proof.sh`` inserted the install target on
``sys.path`` and then imported ``nocap`` in a process that also had the
editable environment on ``sys.path``. Removing ``nocap`` from the wheel still
passed, because the checkout supplied the module. These tests run the checker
the way the script now runs it (``python -I -S``) and prove each half:

- an import that resolves outside the target is rejected, even when it
  succeeded from an ambient path;
- a gutted wheel is rejected;
- a valid target and a valid wheel pass.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

CHECK = Path(__file__).resolve().parent.parent / "ci" / "install_check.py"
WHEELS = Path(__file__).parent / "fixtures" / "install" / "wheels.py"


def _wheels() -> Any:
    spec = importlib.util.spec_from_file_location("nocap_install_wheels", WHEELS)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {WHEELS}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(
    *args: object, isolated: bool = True, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable]
    if isolated:
        command += ["-I", "-S"]
    command += [str(CHECK), *(str(arg) for arg in args)]
    return subprocess.run(command, capture_output=True, text=True, check=False, env=env)


def _package(root: Path, version: str = "0.0.0") -> Path:
    package = root / "nocap"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(f'__version__ = "{version}"\n', encoding="utf-8")
    return package


def test_valid_target_passes(tmp_path: Path) -> None:
    target = tmp_path / "site"
    _package(target)

    result = _run("site", target, "0.0.0")
    assert result.returncode == 0, result.stderr
    assert "site import resolved to nocap/__init__.py" in result.stdout


def test_target_without_the_package_fails(tmp_path: Path) -> None:
    target = tmp_path / "site"
    target.mkdir()

    result = _run("site", target, "0.0.0")
    assert result.returncode == 1
    assert "does not provide nocap" in result.stderr


def test_ambient_module_is_rejected_and_isolated_away(tmp_path: Path) -> None:
    ambient = tmp_path / "ambient"
    _package(ambient)
    target = tmp_path / "site"
    target.mkdir()
    env = dict(os.environ, PYTHONPATH=str(ambient))

    # Without isolation the ambient copy imports; the origin assertion is what
    # rejects it. This is the reviewed head's false pass.
    loose = _run("site", target, "0.0.0", isolated=False, env=env)
    assert loose.returncode == 1
    assert "outside the site target" in loose.stderr

    # With isolation it cannot be imported at all.
    isolated = _run("site", target, "0.0.0", isolated=True, env=env)
    assert isolated.returncode == 1
    assert "does not provide nocap" in isolated.stderr


def test_symlinked_package_outside_the_target_fails(tmp_path: Path) -> None:
    outside = _package(tmp_path / "outside")
    target = tmp_path / "site"
    target.mkdir()
    (target / "nocap").symlink_to(outside, target_is_directory=True)

    result = _run("site", target, "0.0.0")
    assert result.returncode == 1
    assert "outside the site target" in result.stderr


def test_gutted_wheel_fails(tmp_path: Path) -> None:
    wheel = _wheels().write_wheel(tmp_path / "nocap-0.0.0-py3-none-any.whl", with_package=False)

    result = _run("wheel", wheel, "0.0.0")
    assert result.returncode == 1
    assert "does not provide nocap" in result.stderr


def test_valid_wheel_passes(tmp_path: Path) -> None:
    wheel = _wheels().write_wheel(tmp_path / "nocap-0.0.0-py3-none-any.whl", with_package=True)

    result = _run("wheel", wheel, "0.0.0")
    assert result.returncode == 0, result.stderr
    assert "wheel import resolved to nocap/__init__.py" in result.stdout


def test_version_mismatch_fails(tmp_path: Path) -> None:
    target = tmp_path / "site"
    _package(target, version="9.9.9")

    result = _run("site", target, "0.0.0")
    assert result.returncode == 1
    assert "want version" in result.stderr
