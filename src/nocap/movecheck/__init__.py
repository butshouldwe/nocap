"""``nocap.movecheck``: compare a moved file with its source.

The module is the comparison layer of ADR-072 amendment 1 A1 with amendment 2
B1. :func:`compare` takes the content of both files; :func:`score` is the same
verdict expressed as an oracle-table outcome. The Git and wheel reads belong to
a runner and are not part of this layer.
"""

from __future__ import annotations

from nocap.movecheck.scorer import (
    EXIT_CODES,
    FAIL,
    NO_RESULT,
    PASS,
    RULES,
    Comparison,
    compare,
    score,
)

__all__ = [
    "EXIT_CODES",
    "FAIL",
    "NO_RESULT",
    "PASS",
    "RULES",
    "Comparison",
    "compare",
    "score",
]
