# Plan 037: QA reviews each spec, technical design

Technical plan for `specs/037-qa-reviews-each-spec.md` (issue #97). Tests are tagged
`spec037_ACn`. No new dependency and no new decision record: the spec review is the code review's
path (plan 004) with another step and another role.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

Two new steps, run like any other with `harness-step <step> <pr>`:

- `spec-review` (role qa, skill `skills/spec-review/SKILL.md`): reads the spec PR and every other
  spec and product page, and reports findings `Q1`... through `harness-ledger add`, each with
  `"step": "spec-review"` (AC4 to AC7, AC10).
- `spec-answer` (role product-owner, skill `skills/spec-answer/SKILL.md`): for each finding that is
  open or upheld, changes the spec and moves the finding to accepted and resolved, or moves it to
  disputed with its evidence. A disputed finding waits for `/uphold` or `/dismiss` (AC8).

A spec PR is a PR that adds or changes `specs/NNN-*.md` and changes nothing outside `specs/` and
`docs/product/`.

## Changes

- `core/spec_pr.py` (new): `is_spec_pr(files)`, `review_step(files)` and
  `open_blocking_findings(findings)`, the spec review's blocking findings not yet closed.
- `core/steps.py`: `spec-review` (qa) and `spec-answer` (product-owner) in `STEP_ROLES`.
  `core/markers.py`: the `spec-review` marker. They are not in `FINDING_STEPS`: the product owner
  answers these findings, not the engineer's triage.
- `core/github.py`, `adapters/github_rest.py`: `changed_files` moves into the base `GitHub`
  protocol and client (it was only on the pipeline's client).
- `services/review.py`: `decide` takes the PR's files; a draft spec PR is not skipped (AC1).
  `review_on_github` runs `spec-review` for a spec PR, `review` for any other (AC2, AC11 through
  the existing unfinished-run clean-up). `cli/review.py` passes the files.
- `services/gates.py`: a gate on `review` refuses a spec PR (AC2); `_spec_approved` refuses while
  `open_blocking_findings` is not empty, naming the ids (AC9).
- `core/pipeline.py`, `services/pipeline_plan.py`: `PrState.spec_pr`; `_spec_review` runs
  `spec-review` on each new commit (AC3, AC10), then `spec-answer` while findings are open (AC8),
  at most the review round cap; `_approvals` names the blocking findings in place of asking for
  the approval (AC9).
- `core/spec_check.py`, `services/spec_check.py`: `find_warnings` and the warnings printed after
  the verdict, only the new ones for a spec that existed at the base (AC12).
- `agents/qa.md`, `agents/product-owner.md`, `skills/run/SKILL.md`: the new steps are named.
- Docs: `docs/product/` rows built, `docs/system/` pages, changelog.

## Checks

- C1 (AC4, AC5, AC6, AC7, AC10): the skill text names each rule. A real run is the owner's, on a
  spec PR on GitHub, recorded on the PR; no real run has been made yet.
- C2 (AC1): a spec PR opened as a draft starts a review; a draft that changes code does not; the
  off switch and the fork note still apply.
- C3 (AC2, AC11): the review on GitHub starts `/vidhi:spec-review` as qa for a spec PR and
  `/vidhi:review` otherwise; a spec review stopped at its time limit leaves the ledger as it was.
- C4 (AC3, AC8, AC9, AC10): the pipeline's next move for each state of a spec PR.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
