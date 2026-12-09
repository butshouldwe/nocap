# nocap

Step 0 compatibility probe for `butshouldwe/nocap` (ADR-072 D6 order 0).

This commit exists to answer one question on a repository whose object format
is SHA-256: does GitHub Actions check it out, and does `uv sync --locked` run?
The gates, the package and the release workflow land in the pull request that
follows.
