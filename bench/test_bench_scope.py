"""The D1 scope scan runs on every module on every pull request."""

from __future__ import annotations

import pytest

from bench.fixtures import synthetic_module
from ci.gates.scope import check_source


@pytest.mark.benchmark
def test_scan_synthetic_module() -> None:
    source = synthetic_module()
    findings = check_source(source, "synthetic.py")
    assert findings == []
