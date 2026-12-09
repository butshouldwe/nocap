"""A failing fixture: it returns a different outcome than the row expects."""


def score(facts: dict[str, object]) -> str:
    return "fail" if facts["outcome"] == "pass" else "pass"
