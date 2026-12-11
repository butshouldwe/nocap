"""Tool that judges a report."""

import json
import sys
from pathlib import Path

TOOL = Path(__file__).parent / "tool.py"
LIMIT = 3


def judge(report, strict=False):
    """Return 0 when the report passes."""
    data = json.loads(report)

    def count(items):
        return sum(1 for item in items if item.get("ok"))

    # count the passing items
    passed = count(data["items"])
    if strict and passed < LIMIT:
        return 1
    return 0


def main():
    return judge(sys.stdin.read())
