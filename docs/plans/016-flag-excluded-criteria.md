# Plan 016: The coverage list flags criteria excluded since the spec was approved, technical design

Technical plan for `specs/016-flag-excluded-criteria.md` (issue #25 follow-up). The spec says what
and why; this plan says how. Tests are tagged `spec016_ACn`. No new decision record and no new
dependency: it extends the check built for spec 007 (plan 007).

This plan is a change record. The current design lives in `docs/system/`.

## Contract

The "approved" spec is the spec file as it is at the PR's base commit (`git show <base>:<spec>`).
The base commit is the one `harness-step` and CI already pass to the check.

For each criterion that the PR's spec excludes (it has a reason after `Not testable by a scenario:`),
the base spec's criterion with the same number decides the flag:

| In the base spec | Flag on the list row |
|---|---|
| not excluded, or no such criterion | `new in this PR` and the reason |
| excluded with the same reason | none |
| excluded with another reason | `changed in this PR` with the old and the new reason |
| the spec file is not at the base (the PR adds it) | none, for every row |

The same lines are added to a failing result, under "Exclusions new or changed in this PR", so a
PR that fails for another reason still shows them. The flag never changes `passed`.

The comparison parses both specs with `read_criteria`, so a sentence in the reason such as
"approved earlier" changes nothing: only the parsed exclusion and its reason are compared.

## Changes

- `src/vidhi/core/ac_coverage.py`: `compare` takes `approved` (the base spec's criteria, or None);
  `_row` and a new `_flags` use it.
- `src/vidhi/services/ac_coverage.py`: `approved_criteria(repo, base, spec)` reads the spec at base
  (None when the file is not there); `check_spec` takes `approved` and `check_pr_files` passes it.
  The by-hand `--spec` run has no base and shows no flags.
- Docs: product page BUILD-22 and BUILD-23 built, the technical design paragraph, spec status,
  changelog.

## Checks

- C1 (AC1, AC2): the base excludes nothing, then the PR excludes AC3, shows the flag; the base
  excludes AC3 with reason A and the PR with reason B shows both reasons.
- C2 (AC6): a flagged exclusion with an uncovered criterion still fails, naming the criterion.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
