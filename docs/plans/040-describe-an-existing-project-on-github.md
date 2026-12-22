# Plan 040: An existing project is described from GitHub, technical design

Technical plan for `specs/040-describe-an-existing-project-on-github.md` (issue #96). Tests are
tagged `spec040_ACn`. It follows plan 026 (the issue interview on GitHub) and reuses the pipeline's
workflow, events, approvers and agent App; the project changes nothing.

This plan is a change record. The current design lives in `docs/system/`.

## What starts a run

A pure function `next_onboarding_move(issue, comment, label_events, approvers)` in
`core/onboarding.py`, tested on plain data:

| Event | Condition | Move |
|---|---|---|
| `onboarding` label added | last put on by an approver, issue open | run (AC1) |
| comment on the issue | approver's own, label on (last put on by an approver), issue open | run (AC6) |
| any, from anyone else or the team | | nothing (AC2) |
| any | label off or issue closed | nothing (AC8) |

The label name lives in one place, `ONBOARDING`. `labeled_by` moves from `core/interview.py` to
`core/owner.py`, so both rules share it.

## Workflow

- `.github/workflows/step.yml`: a job `onboarding` beside `interview`. Its `if` takes
  `inputs.pipeline == 'on'` (AC9), an issue that is not a PR, and the label event or a non-bot
  comment on an issue with the label. Concurrency group per issue, `queue: max`, no cancel
  (AC10). The job holds the agent App token, the Claude token and nothing else (AC3), and runs
  `harness-pipeline onboard --issue N --comment ID`.
- `cli/pipeline.py`: subcommand `onboard`. `services/onboarding.py`: reads the issue and label
  events, asks the rule, and runs the `onboard` step through `run_step` on the issue with the
  argument `--comments`, so the run record lands on the issue (AC11).

## Skill

`skills/onboard/SKILL.md` gets a comment mode (`<issue> --comments`): read the issue and its
comments, post exactly one comment per run, and in the same order as the terminal run: first run
posts the areas (when none is named) or runs the two reports and posts the gap report with the
first question; each later run records the answer and asks the next question or, when none is left
or the approver says that is enough, opens the PR. Commands are not asked about: the runner is
thrown away. A behaviour that needs a database, a service or a secret is reported as only read,
naming what was missing (AC4).

## Changes outside the code

`docs/setup-guide.md` names the label and what the GitHub run cannot run (AC12);
`docs/system/technical-design.md` and `architecture.md` name the job and modules;
`docs/product/adoption.md` marks the rows built.

## Checks

- C1 (AC1, AC2, AC6, AC8): `next_onboarding_move` on every row above.
- C2 (AC9, AC10, AC3): the workflow test reads the job.
- C3 (AC11): the service with a fake GitHub and a fake step runner.
- C4 (AC12): setup guide text.
- C5: one real run on a test issue, only after a release carries the `onboard` command.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
