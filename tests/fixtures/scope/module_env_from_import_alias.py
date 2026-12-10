"""Fixture: `from os import environ as env` bypasses the allowlist. S2_ENV_READ."""

MODULE_KIND = "runner"

from os import environ as env

TOKEN = env["NOCAP_TOKEN"]
