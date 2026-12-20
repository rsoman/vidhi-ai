# Plan 023: Findings from every bug check are triaged, technical design

Technical plan for `specs/023-bug-check-findings-are-triaged.md` (issue #92). The spec says what
and why; this plan says how. Tests are tagged `spec023_ACn`. No new decision record and no new
dependency.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Cause

`core/pipeline.py`, `_triage` (line 126) decides that the latest findings were already triaged when
the last triage is later than the last run of `review-tests`, `review` or `qa`. `bug-check` is not
in that list, so after one triage, any later bug-check findings look answered and the pipeline
returns the "still open after triage" gate.

## Contract

The steps that produce findings are named once, as a constant `FINDING_STEPS = ("review-tests",
"bug-check", "review", "qa")` in `core/steps.py`, and `_triage` uses it. Nothing else in the
pipeline's order changes.

## Changes

- `src/vidhi/core/steps.py`: add `FINDING_STEPS`, with a comment saying why one list (a step that
  reports findings must also be the step triage is measured against).
- `src/vidhi/core/pipeline.py`, `_triage`: use `state.last_index(*FINDING_STEPS)`.
- `docs/product/bugs.md`: BUG-3 and BUG-4 planned (this PR); marked built with the code.

## Checks

- C1 (AC1, AC2): records bug, bug-repro, bug-check (finding T1), triage, bug-check (finding T2
  open): `next_move` is `triage`. Today it is the gate.
- C2 (AC3): the same, then triage again with T2 still open: the gate message equals the one after
  `review-tests`.
- C3 (AC5): the existing feature-PR cases in `tests/test_pipeline_moves.py` pass unchanged.

Tests go in `tests/test_pipeline_moves.py`, written first and shown failing.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- At the bug-check round cap, a last bug check whose findings were not yet triaged now gets one
  triage before the pipeline stops at the cap; before, it stopped at once with "still open after
  triage". Why: AC1 asks for triage whenever untriaged findings are open, and a feature PR at the
  test-review cap already behaves this way. The stop at the cap itself is unchanged (AC6), and the
  check for AC6 covers the case where triage has run.
- The checks are in `tests/test_pipeline_moves.py` as planned, plus a first-round case (AC1) and a
  clean second round (AC4).
