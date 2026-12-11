"""Oracle failing fixture for compare row C09: it returns fail."""

from __future__ import annotations


def score(_facts: object) -> str:
    return "fail"
