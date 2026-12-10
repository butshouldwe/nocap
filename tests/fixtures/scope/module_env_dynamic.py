"""Fixture: a dynamic environment read cannot be checked against the list."""

MODULE_KIND = "runner"

import os


def read(name: str) -> str:
    return os.getenv(name, "")
