"""Fixture: a module imports a third-party package. S3_THIRD_PARTY_IMPORT."""

MODULE_KIND = "runner"

import yaml


def load(text: str) -> object:
    return yaml.safe_load(text)
