"""Fixture: a scorer imports a clock module. D1 says S1_IO_IMPORT."""

MODULE_KIND = "scorer"
RULES = ("when_ready",)

import time


def score(facts: dict[str, object]) -> str:
    return "pass" if time.time() else "fail"
