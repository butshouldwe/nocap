---
slice: nocap-release-sbom
pr: 0
created: "2026-12-13"
files:
  - .github/workflows/release.yml
  - ci/gates/release_sbom.py
  - receipts/2026-12-13--nocap-release-sbom.md
  - receipts/evidence/release-sbom/probe-sbom.txt
  - tests/test_release_sbom.py
depends_on: []
supersedes: []
gate_config:
  - .github/workflows/release.yml
risk_surface:
  tier: full
  full_paths:
    - .github/workflows/release.yml
probes:
  - name: release-sbom
    run: uv run --offline --locked pytest -q tests/test_release_sbom.py
    transcript: receipts/evidence/release-sbom/probe-sbom.txt
---

## Interpretation

Local PR candidate for `butshouldwe/nocap`, based on
`081c3b97eb098ed6bc6c471d5279d8087aaaf121`. The release SBOM must describe
what the workflow built and match the requested release version before any
tag write. This change does not replace any published asset.

## Decision

Keep the pinned Anchore action and SPDX asset name. Unpack the exact wheel
into a fresh directory and scan only that directory. A direct `file:` scan
of the wheel with the pinned Syft reported the archive, not the package.

Read `Name` and `Version` from the original wheel's `METADATA`, not from its
filename. Read the SPDX JSON from disk. At least one package entry must name
`nocap`, and every such entry must carry the wheel version. Both must agree
with the release input. The gate runs before the local tag in either mode.

Only the explicit workflow publish step can upload the SBOM. Disable the
action's release asset upload as well as its workflow artifact upload.
The tagger, push and release steps and their conditions are unchanged.

## Invariants

- The production gate accepts a matching entry and refuses absent, wrong or
  contradictory identity and version, malformed or missing output, and wheel
  metadata that disagrees with the requested name or version.
  probe: `uv run --offline --locked pytest -q tests/test_release_sbom.py`
  red: `python3 -m ci.gates.release_sbom published/nocap-0.0.1-py3-none-any.whl published/nocap-0.0.1.spdx.json 0.0.1` expect: "SPDX does not identify nocap"

## Verification

- `ci/gates/release_sbom.py`: Against the published wheel and SBOM from
  [v0.0.1](https://github.com/butshouldwe/nocap/releases/tag/v0.0.1),
  the original inventory showed `('dist', None)` and zero matching package
  entries. The same bytes return exit 1 from the new gate. To repeat the red
  command above, save those two assets under `published/` in the repo root.
  The SBOM SHA-256 is
  `94d08127fcf7e3fb62c0745f8a81d54138861a568eafda411eeb9dc025cc64f1`;
  the wheel SHA-256 is
  `f3a78142658576c78d2336700006d8577ed55d728f9e9f71b249c3541e6b6c6c`.
- `python3`: Local replay ran the workflow's build, checksum, unpack and verify
  commands and the pinned action bundle using a checksum-verified Syft
  v1.57.2. The action ran `syft scan dir:wheel-sbom-input -o spdx-json` and
  wrote `nocap-0.0.1.spdx.json`. Its SPDX 2.3 package rows included
  `('nocap', '0.0.1')`. The production gate returned exit 0. The built wheel
  matched the published wheel's SHA-256.
- `python3`: Both local mode replays used the real verification step. Nine
  blocked cases per mode returned exit 1 before any tag or release marker.
  The base had no gate and reached the tag marker with the published bytes.
  Tag, push, release and summary steps were markers, not real operations.
- `receipts/evidence/release-sbom/probe-sbom.txt`: 17 focused tests passed,
  exit 0. In disposable copies, 11 changes that disabled guard behavior each
  turned a named test red by allowing an input the gate should refuse.
- `uv run pytest -q`: 140 tests passed at the base on 3.11; 157 passed on
  each of 3.11, 3.13 and 3.14 for the candidate. No skips. Ruff lint and format,
  mypy, benchmark smoke, version, scope, oracle and declared mutation also
  passed at the base and on all three candidate interpreters.
- `sh ci/install_proof.sh`: On 3.11, install and zip import passed and pip
  refused the wrong hash at the base and on the candidate. The build constraint
  and mutation tool gates passed on both. The latter reported 16 survivors
  and zero untested or unknown on each tree.

## Accepted risks

- This checks the release identity in SPDX 2.3, not the full SPDX schema or
  license data. A future SPDX format change needs a corresponding gate update.
- GitHub's hosted execution, environment approval and branch rules were not
  exercised. No Actions dispatch, tag, push or release was performed.

## Confidence

The pinned generator and the production gate recognized the rebuilt wheel
locally. The exact published dist-only inventory failed. The mode replays
show ordering and local failure propagation, not a hosted-run verdict.

## Reviewer Guidance

Check that the unpack, scan and verify steps refer to the single built wheel
and that no publish step can run after a failed verification step. Compare the
existing environment, tag and publish steps to the pinned base. Re-run the
focused offline probe before applying the candidate to a public branch.
