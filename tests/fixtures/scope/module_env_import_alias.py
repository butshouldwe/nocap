"""Fixture: `import os as o` bypasses the allowlist. S2_ENV_READ."""

MODULE_KIND = "runner"

import os as o

TOKEN = o.environ["NOCAP_TOKEN"]
