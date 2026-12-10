"""The D1 scope scan runs on every module on every pull request."""

from __future__ import annotations

from pytest_codspeed import BenchmarkFixture

from bench.fixtures import synthetic_module
from ci.gates.scope import check_source


def test_scan_synthetic_module(benchmark: BenchmarkFixture) -> None:
    # The module is built outside the measured call, so only the scan is timed.
    source = synthetic_module()
    findings = benchmark(check_source, source, "synthetic.py")
    assert findings == []
