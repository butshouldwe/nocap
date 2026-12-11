---
slice: "nocap-release-tagger"
pr: 4
created: "2026-12-11"
files:
  - ".github/workflows/release.yml"
  - "receipts/2026-12-11--nocap-release-tagger.md"
  - "receipts/evidence/release-tagger/base-run-48716173569-fatal.txt"
  - "receipts/evidence/release-tagger/base-run-48716173569-steps.txt"
  - "receipts/evidence/release-tagger/branch-policy-48881273521.txt"
  - "receipts/evidence/release-tagger/coverage-base-head.txt"
  - "receipts/evidence/release-tagger/green-tag-identity.txt"
  - "receipts/evidence/release-tagger/red-tag-identity.txt"
---

# Release: a tagger identity scoped to the tag command, and a dry run that writes the tag

## Interpretation

Target repository `butshouldwe/nocap`, base `main` at
`9aec952e65c4367f43603eae36b0d25334de4969`. Release run 48716173569
(`version=0.0.1`, `dry_run=false`) passed steps 1 to 8 and failed at step 9,
"Create the tag", with exit 128. The runner had no git identity, so
`git tag -a` could not form a tagger: the run log records
`fatal: empty ident name (for <runner@...>) not allowed`

(`base-run-48716173569-fatal.txt`, `base-run-48716173569-steps.txt`). Step 10,
"Publish the release", was skipped, and no tag or release exists.

The dry run hid this. At the base revision the tag step is gated
`if: ${{ !inputs.dry_run }}`, so `dry_run=true` never runs `git tag -a` at all.
The one mode that could have caught the missing identity is the mode that
skipped the command.

## Decision

**A scoped tagger identity.** The tag step passes the identity to the one
command with `git -c user.name=... -c user.email=... tag -a`, and writes no git
config. The tag stays annotated with the message `nocap $VERSION`.

**The tag write runs in both modes.** "Create the tag (local, annotated)" has
no `if:`; it runs for a real release and for a dry run. It verifies the object
with `test "$(git cat-file -t "v$VERSION")" = tag`. A new step, "Push the tag",
carries the `if: ${{ !inputs.dry_run }}` gate and runs only `git push origin
"refs/tags/v$VERSION"`. "Publish the release" keeps its existing gate. The
dry-run summary now reports the local tag instead of claiming no tag exists.

Nothing else changes: no permission block, no environment block, no PyPI.

## Invariants

- The tag command carries a tagger identity and writes no git config.
  probe: `receipts/evidence/release-tagger/coverage-base-head.txt`
- The tag object is annotated (`git cat-file -t` = `tag`).
  probe: `receipts/evidence/release-tagger/green-tag-identity.txt`
- Without the identity, the base tag command fails; with it, the head step
  passes. red: `receipts/evidence/release-tagger/red-tag-identity.txt`
- The tag write runs in both modes; only the push and the release are gated.
  probe: `receipts/evidence/release-tagger/coverage-base-head.txt`

## Verification

**The production red.** Release run 48716173569, job 149751337569, step 9 exit
128. Steps 9 and 10 in `base-run-48716173569-steps.txt` show
`Create the tag: failure`, `Publish the release: skipped`.

**The red control, local.** `red-tag-identity.txt` replays the base step's `run`
block, taken from `origin/main:.github/workflows/release.yml` with PyYAML, in a
scratch repository with no git identity (no config, no `GIT_AUTHOR_*` or
`GIT_COMMITTER_*`). Exit 128. This host's GECOS makes the last line
`fatal: unable to auto-detect email address`; the runner's empty GECOS makes it
`fatal: empty ident name ... not allowed` for the same cause and the same exit
code.

**The green control, local.** `green-tag-identity.txt` replays the head step's
`run` block in the same no-identity scratch repository. Exit 0;
`cat-file: tag`; the tag object names
`tagger github-actions[bot] <41898983+github-actions[bot]@users.noreply.github.com>`.

**Workflow shape, red at base and green at head.** `coverage-base-head.txt`
parses both revisions with PyYAML and checks five properties. Base fails four
(the tag step is gated, no `-c` identity, no `cat-file` verification); head
passes all five.

**Workflow dispatch runs.** Pending. See `## Open gate` below.

## Open gate

Two `workflow_dispatch` runs are cited by the card as proof, and both need an
approval or a setting that only Steve holds.

- `48881896835` is a dry run on `main` at the base revision. It is `waiting`:
  the `release` environment requires reviewer `sdalonzo` before the job starts.
- A dry run on the PR branch is refused before the job starts. Run
  `48881273521`, dispatched on this branch, failed with zero steps:
  `Branch "kernel/release-tagger" is not allowed to deploy to release due to
  environment protection rules.` (`branch-policy-48881273521.txt`). The
  environment's custom branch policy lists `main` only.

So the red dry run needs Steve's approval on 48881896835, and the green dry run
at the head needs `kernel/release-tagger` in the environment's branch policy for
the duration of the run, or a decision to change how the workflow attaches the
environment. This receipt does not claim either run.

## Accepted risks

- The local red control reproduces the failure class (no usable identity, exit
  128), not the runner's exact final line. The runner's line is cited from the
  run log.
- The workflow shape check reads YAML with PyYAML from the project's own
  environment. It checks declared structure, not GitHub's evaluation.

## Confidence

High that the tag command now sets a tagger identity and that the tag is
annotated. High that the tag write runs under `dry_run=true`. No claim that a
GitHub-hosted dry run has passed yet.

## Reviewer Guidance

Check the two gated steps: `git push` and `gh release create` still carry
`if: ${{ !inputs.dry_run }}`, and nothing else in the file moved. The tag step's
`-c` flags are the whole fix; a `git config --global` would be a regression.
