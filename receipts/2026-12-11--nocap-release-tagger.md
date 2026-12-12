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

**Workflow shape and tag-step behaviour.** `coverage-base-head.txt` runs two
checks on the base and the head.

The structural check reads the file with PyYAML: exactly one step runs
`tag -a`, exactly one step declares `git push`, exactly one step declares
`gh release create`; the tag step has no `if:`; the push step and the release
step carry `if: ${{ !inputs.dry_run }}`.

The behavioural check runs the head's tag step `run` block in a fresh
repository with no git identity, with a `git` on `PATH` that records the argv of
every invocation. The step must exit 0; exactly one invocation must be `tag -a`,
and that invocation must carry `-c user.name=github-actions[bot]`,
`-c user.email=41898983+github-actions[bot]@users.noreply.github.com` and
`-m nocap 0.0.1`; no invocation may be `config` or `push`. The same step then
runs again with `cat-file -t` forced to print `commit`, and must exit nonzero:
that is the assertion doing its job.

Base fails both checks: the tag step is gated, and it exits 128 with no identity.
Head passes both. Nine mutants of the head are red: `git config` appended,
`git -c ... config` appended, `git push` appended, `git -c ... push` appended,
`|| true` on the assertion, the identity moved onto another command, a
lightweight tag, a second step that also tags, and an extra ungated push step.
A negative control with the push step removed is red too.

Because the tag step is executed rather than matched, comments, folding and
alternate spellings cannot evade that half. The structural half is a static
reading of the declared YAML: it counts steps and reads `if:`; it does not parse
shell (see the accepted risk below).

**Reworked after two review rounds.** The first version of this checker printed
`NOT PROVEN` and still exited 0 when the base was green, and it graded the step
by matching its text: a `git -c ... config`, a `git -c ... push`, an assertion
followed by `|| true`, or the identity moved onto another command all passed.
The control now executes the tag step and reads the argv git was given, and it
injects a failing `cat-file` to prove the assertion is effective. The structural
half no longer claims to parse shell.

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
- The structural half of `coverage-base-head.txt` is a static reading of the
  declared YAML: it counts steps and reads their `if:`. It does not parse
  shell, so an invocation hidden in another step's text in a form the token
  match misses, or one that bypasses `PATH` with an absolute path, would not be
  observed. This diff adds no other step, and the tag step itself is executed.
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
