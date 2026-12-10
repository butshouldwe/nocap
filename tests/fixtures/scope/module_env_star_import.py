"""Fixture: `from os import *` hides its bindings. S5_UNSUPPORTED_IMPORT."""

MODULE_KIND = "runner"

from os import *

TOKEN = environ["NOCAP_TOKEN"]
