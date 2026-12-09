MODULE_KIND = "scorer"
RULES = ()


def score(facts: dict[str, object]) -> str:
    return str(facts["outcome"])
