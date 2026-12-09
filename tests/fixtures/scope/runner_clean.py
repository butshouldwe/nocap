"""Negative control: a runner that breaks none of the rules."""

MODULE_KIND = "runner"

import json


def load(text: str) -> object:
    return json.loads(text)
