MODULE_KIND = "scorer"
RULES = ("always_pass", "never_fail")


def score(facts: dict[str, object]) -> str:
    return "pass"


def other(facts: dict[str, object]) -> str:
    return "fail"
