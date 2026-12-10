# Security

`nocap` is pre-1.0. Only the latest `main` receives fixes.

## Report a vulnerability

Report it privately through GitHub's private vulnerability reporting:
<https://github.com/butshouldwe/nocap/security/advisories/new>.
Do not open a public issue for a vulnerability.

Include the affected function, the input that triggers the problem, and what
it lets a caller conclude.

## Scope

In scope: a scorer that returns `pass` for evidence it did not check, a
predicate that reads the network, the clock or a credential, and an install
path where a replaced wheel with a different hash still installs.
