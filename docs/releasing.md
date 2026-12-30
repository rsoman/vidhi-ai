# How to release a version

One version covers the plugin, the workflows and the command-line tools. Merging a release PR
publishes it: `release.yml` tags the merged commit and uses that version's section of
[`CHANGELOG.md`](../CHANGELOG.md) as the release notes.

Copy the checklist below into the release PR and tick it there.

## Rules

- The maintainer says when to release and merges the release PR. Nobody else does.
- From the docs PR until the tag exists, merge only what the release needs.
- A tag is never moved or deleted. A bad release is fixed by the next patch version.
- What was not tried for real is written under "Known limits". It is not left out.

## Checklist

### 1. Get the pages ready (its own PR)

- [ ] The milestone has no open issue, or each open one is moved to a later milestone.
- [ ] `CHANGELOG.md` has an entry for every spec and fix since the last tag
      (`git log <last tag>..main`). Each entry says what a project must do to upgrade.
- [ ] The section has a "Known limits" list: what has not run for real, and what is not covered.
- [ ] Spec status lines, product page rows, `README.md` and `docs/system/` say what is built.

### 2. Check the commit you will release

- [ ] CI is green on `main`: `python`, `team-container` and `windows-account`.
- [ ] `uv run python -m vidhi.release check` prints one version.
- [ ] `uv run harness-doctor` passes. On vidhi-ai, `harness-doctor --github` also reports the check
      `test-guard / test-guard` as not required. Leave it so: this repository has no workflow for
      it, and requiring it would block every PR.
- [ ] `harness-init` from `main` works in an empty scratch repository.
- [ ] One small pipeline step runs on GitHub with a real model. If it is skipped, "Known limits"
      says so.

### 3. Open the release PR (label `release`)

- [ ] `uv run python -m vidhi.release bump X.Y.Z`, then `uv lock`.
- [ ] Tests that name the current version name the new one. No check is removed or made weaker.
- [ ] The changelog heading is `## X.Y.Z`, without "not released yet".
- [ ] Version numbers that `bump` does not write are updated: the examples in
      `docs/setup-guide.md`, the status and quick start in `README.md`, and the status paragraphs in
      `docs/product/README.md` and `docs/system/README.md`.
- [ ] CI is green. The maintainer reads the release notes and merges.

### 4. After the merge

- [ ] The tag `vX.Y.Z` and the GitHub release exist, and the notes read well.
- [ ] In a scratch project on the last version, `harness-move` of the new version works and
      `harness-doctor` passes.
- [ ] The milestone is closed, and the "Current release" view of the GitHub Project filters on the
      next one.
