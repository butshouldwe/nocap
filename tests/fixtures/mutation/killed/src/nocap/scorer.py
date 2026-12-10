MODULE_KIND = "scorer"
RULES = ("always_pass",)


def score(facts: dict[str, object]) -> str:
    return "pass"
