"""Fixture: a scorer calls open(). D1 says S1_OPEN_CALL."""

MODULE_KIND = "scorer"
RULES = ("facts_file_present",)


def score(facts: dict[str, object]) -> str:
    handle = open("facts.json", encoding="utf-8")
    return "pass" if handle else "fail"
