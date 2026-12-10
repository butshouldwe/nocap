"""Fixture: a module reads an undeclared environment variable. S2_ENV_READ."""

MODULE_KIND = "runner"

import os

TOKEN = os.environ["NOCAP_TOKEN"]
