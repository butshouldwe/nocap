MODULE_KIND = "scorer"
RULES = ("always_declared",)


def score(facts: dict[str, object]) -> str:
    raise RuntimeError("the declared scorer must not be reached")
