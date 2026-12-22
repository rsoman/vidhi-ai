# Plan 012: The owner reviews the implementation plan before tests are written

Technical plan for `specs/012-plan-review-before-tests.md`. The spec says what and why; this plan
says how.

## Contract

- `harness-step plan <pr>` runs the engineer (`/vidhi:plan <pr>`), after an approver's
  `/approve-spec` and, on a screen change, `/approve-design`.
- `/approve-plan` is an owner command: the whole first line of a comment. It counts when written
  after the latest plan run. No role may post it (the guard builds its pattern from the table).
- `harness-step tests <pr>` needs a finished plan run, and `/approve-plan` unless every spec the PR
  changes says `- **Plan review:** not needed`. A spec that cannot be read, or says nothing,
  needs the review.
- `<!-- harness-plan-pin v1 project=<id> plan=<comment> approval=<comment> -->` records on the PR
  which plan was approved.

## Changes

- `core/step_approval.py` (new): "is the latest run of a step approved", moved out of
  `core/design_gate.py` so the design gate and the plan gate share it.
- `core/plan_gate.py` (new): the plan's state, whether a spec needs the review, the criteria with
  no planned test, the pin's text.
- `services/plan.py` (new): reads the specs on the PR, checks the plan after the step (files
  changed, test list), answers an early `/approve-plan`, posts the pin.
- `services/gates.py`: gates for `plan`, and the plan approval for `tests`.
- `services/run_step.py`: runs the checks and posts around the gate.
- `core/pipeline.py`, `services/pipeline_plan.py`: the pipeline runs `plan` before `tests` and
  stops for the approval.
- `core/github.py`, `adapters/github_rest.py`: `file_text`, one file at one commit.
- Skills: `plan` (new), `tests`, `implement`, `review`, `walkthrough`, `run`. `templates/plan.md`
  gets a `## Tests` section.

## Tests

- AC1: the plan step refuses without the spec approval, and without the design approval.
- AC2: the plan skill and template name every part a plan covers.
- AC3: a criterion missing from the test list fails the step and is named on the PR.
- AC4: a plan run that changes anything outside `docs/plans/` fails.
- AC5: the plan skill stops for a new architecture decision.
- AC6: the plan skill answers each comment and says what changed.
- AC7: tests refuse until `/approve-plan`, and run after it.
- AC8: an approval that does not count is named in the refusal.
- AC9: a plan run after the approval closes the gate again.
- AC10: an approval before any plan gets one reply.
- AC11: a spec marked "not needed" starts tests with a plan and no approval.
- AC12: a spec that says nothing needs the approval.
- AC13: the review skill compares the code with the approved plan.
- AC14: the implement skill updates the plan and says why; the review raises it.
- AC15: the pin links the plan and the approval; the walkthrough points to it.

## Checks

- C1 (AC3): a criterion marked "Not testable by a scenario" needs no planned test.
- C2 (AC4): the check compares the checkout with its commit before the step.
- C3 (AC11): a spec marked "not needed" still needs a finished plan run.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
