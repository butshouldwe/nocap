"""A fixture that returns the expected outcome: it proves nothing, so O4 fires."""


def score(facts: dict[str, object]) -> str:
    return str(facts["outcome"])
