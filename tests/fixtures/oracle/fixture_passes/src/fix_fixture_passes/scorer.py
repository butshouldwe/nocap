MODULE_KIND = "scorer"
RULES = ("blank_facts",)


def score(facts: dict[str, object]) -> str:
    return str(facts["outcome"])
