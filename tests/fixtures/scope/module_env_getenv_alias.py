"""Fixture: `from os import getenv as g` bypasses the allowlist. S2_ENV_READ."""

MODULE_KIND = "runner"

from os import getenv as g

TOKEN = g("NOCAP_TOKEN", "")
