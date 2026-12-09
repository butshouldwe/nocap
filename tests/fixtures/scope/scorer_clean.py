"""Negative control: a pure scorer that breaks none of the rules."""

MODULE_KIND = "scorer"
RULES = ("all_present",)


def score(facts: dict[str, object]) -> str:
    if not facts:
        return "no_result"
    if all(facts.values()):
        return "pass"
    return "fail"
