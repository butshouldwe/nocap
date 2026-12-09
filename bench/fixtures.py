"""A synthetic module sized like a real scorer module (about 5,000 lines)."""

from __future__ import annotations

FUNCTIONS = 500


def synthetic_module() -> str:
    """Return a well-formed module with ``FUNCTIONS`` rules and their bodies."""
    lines = [
        '"""Synthetic module for the scope-scan benchmark."""',
        "",
        'MODULE_KIND = "scorer"',
        "",
    ]
    for index in range(FUNCTIONS):
        lines += [
            f"def rule_{index}(facts: dict[str, object]) -> str:",
            f'    """Rule {index}: return an outcome string."""',
            f'    if facts.get("rule_{index}") is None:',
            '        return "no_result"',
            f'    if facts["rule_{index}"] == {index}:',
            '        return "pass"',
            '    return "fail"',
            "",
        ]
    return "\n".join(lines)
