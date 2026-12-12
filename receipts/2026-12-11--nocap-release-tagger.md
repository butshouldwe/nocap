---
slice: "nocap-release-tagger"
pr: 5
created: "2026-12-11"
depends_on: []
supersedes: []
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
carries the `if: ${{ !inputs.dry_run }}` gate and runs only
`git push origin "refs/tags/v$VERSION"`. "Publish the release" keeps its
existing gate. The dry-run summary now reports the local tag instead of
claiming no tag exists.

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
parses both revisions with PyYAML, checks twelve properties, and exits nonzero
unless the base fails and the head passes. Base fails five (the tag step is
gated, no `-c` identity name, no `-c` identity email, the tag step also pushes,
no `cat-file` verification); head passes all twelve. Five mutants of the head
are each rejected: a repo-scoped `git config` line inside the tag step, a
`git push` inside the tag step, removal of the `cat-file` assertion, a second
step that also tags, and an extra ungated push step. A second run with the head
fed in as the base prints `NOT PROVEN`, so a missing red cannot pass.

**Reworked after review.** The first version of this checker printed
`NOT PROVEN` and still exited 0 when the base was green, and it rejected only
`git config --global` and one push spelling. Both are fixed in the transcript
above: the command exits nonzero unless the base is red, the head is green and
every mutant is red, it rejects any `git config` line or any `git push` inside
the tag step, and it requires exactly one step each for the tag write, the tag
push and the release.

**The dispatched dry runs the card asked for: dropped by the spec owner.** A
`workflow_dispatch` run needs the `release` environment, which is gated to
`main` and to Steve's approval. Base dry run `48881896835` waited on that
required reviewer and was cancelled; the head dry run `48881273521` was refused
before any step ran, with `Branch "kernel/release-tagger" is not allowed to
deploy to release due to environment protection rules.`
(`branch-policy-48881273521.txt`). Chief's ruling of 2026-12-11 21:55Z dropped
both runs and named this record as the replacement proof: the production red,
the local red and green controls, the shape check, and the real `0.0.1` run
after merge as the live proof. This receipt claims no dispatched run.

**PR number.** This PR replaces #4. It carries the same commits; renaming the
head branch to `nocap/release-tagger` for the public repo closed #4, and GitHub
does not reopen a PR whose old head branch no longer exists.

**CI at the head.** Recorded in the PR body and in the review handoff, read from
`gh pr checks` and the run's job list at the pushed head.

## Accepted risks

- The two commits this one sits on carry an agent author identity from the
  first push, and the public-repo convention asks for the maintainer's noreply
  identity. The card forbids rewriting the branch, so they are left as pushed;
  a squash merge replaces that authorship with the merger's. This commit uses
  the maintainer noreply identity.
- The local red control reproduces the failure class (no usable identity, exit
  128), not the runner's exact final line. The runner's line is cited from the
  run log.
- The workflow shape check reads YAML with PyYAML from the project's own
  environment. It checks declared structure, not GitHub's evaluation.
- The dry run now exercises the tag write and the annotated-tag check, but not
  the push. A defect in the push itself stays unexercised until a real release;
  that push is unchanged from the base revision.
- The live proof is the first real `0.0.1` run after merge, which Chief
  re-dispatches and Steve approves. Nothing here claims that run has happened.

## Confidence

High that the tag command sets a tagger identity scoped to that command and
writes no git config. High that the tag write runs under `dry_run=true` and
leaves an annotated object. High that the push and the release stay gated. No
claim that a dispatched dry run has passed, by the spec owner's ruling.

## Reviewer Guidance

Check the two gated steps: `git push` and `gh release create` still carry
`if: ${{ !inputs.dry_run }}`, and nothing else in the file moved. The tag step's
`-c` flags are the whole fix; a `git config --global` would be a regression.
Check that the replacement proof is the one the spec owner named, and that no
sentence claims a dispatched run.
