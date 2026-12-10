"""Probe: an untested mutant is a finding, not a silent pass."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ci.gates.mutation import M8_UNKNOWN_STATUS, MutantResult, judge_results

findings = judge_results([MutantResult("mp.x__mutmut_1", "no tests")], {})
assert [finding.code for finding in findings] == [M8_UNKNOWN_STATUS], findings
