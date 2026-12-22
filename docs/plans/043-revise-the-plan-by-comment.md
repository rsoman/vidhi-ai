# Plan 043: A comment on the plan starts its revision

Technical plan for `specs/043-revise-the-plan-by-comment.md`. The spec says what and why; this
plan says how.

## Contract

- `/revise-plan` is an owner command: the whole first line, with the questions on the lines below.
- A request is waiting while no trusted `harness-command` marker names its comment.
- A plan run that finishes ok answers every request that was waiting when it started.

## Changes

- `core/commands.py`: the command, so the guard blocks it for every role.
- `core/plan_gate.py`: `revision_requests`, which splits unanswered requests into waiting ones and
  ones that start nothing, each with its reason.
- `services/plan.py`: replies to the ones that start nothing; marks the waiting ones answered.
- `services/around_step.py`, `services/run_step.py`: reply before the gates, mark after the run.
- `services/gates.py`: the tests step refuses while a request is waiting.
- `services/pipeline.py`, `core/pipeline_trigger.py`, `.github/workflows/step.yml`: the comment
  starts the pipeline.
- `core/pipeline.py`, `services/pipeline_plan.py`: a waiting request makes the next step `plan`.
- `skills/plan/SKILL.md`: answer the questions under the command.

## Tests

- AC1: the comment queues the feature, and the next step is `plan`.
- AC2: the plan skill answers the lines under the command.
- AC3: the tests step refuses and the pipeline does not pass, even with an approval.
- AC4: after the revision a new approval is needed.
- AC5: two waiting requests are answered by one run.
- AC6: a failed run leaves the request waiting.
- AC7: a request from anyone else gets one reply and starts nothing.
- AC8: a request before any plan gets one reply and starts nothing.
- AC9: a request after the tests gets one reply and starts nothing.
- AC10: the guard blocks a role from posting it.
- AC11: `harness-step plan` by hand marks the request answered.

## Risks

A request posted while a plan run is going is not marked by that run, so it gets a run of its own.

## Rejected options

- Counting a request answered by any later plan run: one posted during a run would be lost.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
