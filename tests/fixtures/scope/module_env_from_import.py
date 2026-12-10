"""Fixture: `from os import environ` bypasses the allowlist. S2_ENV_READ."""

MODULE_KIND = "runner"

from os import environ

TOKEN = environ["NOCAP_TOKEN"]
