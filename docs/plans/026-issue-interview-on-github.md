# Plan 026: The issue interview runs on GitHub, by comments, technical design

Technical plan for `specs/026-issue-interview-on-github.md` (issue #94). The spec says what and
why; this plan says how. Tests are tagged `spec026_ACn`. No new dependency and no new decision
record: the interview reuses the pipeline's workflow, events, approvers and agent App.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change. It builds on plan 025 only
through the issue skill; the two can be built in either order.

This plan is a change record. The current design lives in `docs/system/`.

## Starting point

The project's `vidhi-pipeline.yml` already receives `issues: labeled` and `issue_comment: created`
and already passes the approvers and the agent App, so the project changes nothing (spec
Assumptions). All the work is in vidhi's reusable `step.yml` and the Python behind it. Today the
`accept` job takes only the `ready` label and comments on PRs, so nothing reacts to an interview.

## Names

Kept in one place in the code:

- label `interview` (`core/interview.py`, `INTERVIEW`);
- command `/create`, added to the one command table in `core/commands.py`, so the guard blocks it
  for every team role as it does every other approver command;
- short marker `--short` as the first word of the issue body;
- a hidden marker on the product owner's draft comment, written through `core/markers.py` like the
  run records, so the code can tell that the draft was shown. Only markers from the agent App count
  (`trusted`), as for run records.

## What starts a run

A pure function `next_interview_move(issue, comments, event, approvers)` in `core/interview.py`,
tested on plain data:

| Event | Condition | Move |
|---|---|---|
| `interview` label added | by an approver, issue open | first question (AC1) |
| `interview` label added | by anyone else | nothing (AC3) |
| comment on the issue | approver, label on, issue open, body is `/create`, draft marker present | create (AC4) |
| comment on the issue | approver, label on, issue open, body is `/create`, no draft marker | comment "the draft comes first", no Claude run (AC5) |
| comment on the issue | approver, label on, issue open, anything else | next question or draft (AC2) |
| comment on the issue | not an approver, or the agent App | nothing (AC3) |
| any | label off or issue closed | nothing (AC7) |

## Workflow

In `.github/workflows/step.yml`:

- A new job `interview`, beside `accept`, `run` and `cleanup`. Its `if` takes, while
  `inputs.pipeline == 'on'` (AC9): `issues` with `github.event.label.name == 'interview'`, or
  `issue_comment` on an issue that is not a PR and carries the `interview` label
  (`contains(github.event.issue.labels.*.name, 'interview')`).
- `accept` is unchanged, so the feature queue never sees an interview, and an interview does not
  wait behind a feature run.
- Concurrency group `vidhi-interview-${{ github.repository }}-${{ github.event.issue.number }}`
  with `cancel-in-progress: false` and `queue: max`, so runs on one issue take turns (AC8). Each run
  reads the issue afresh, so it sees every comment that arrived while it waited.
- The job takes the issue number from the event through `env` only, checks out the default branch
  and vidhi at `vidhi_ref`, makes the App token with `permission-issues: write` (already used by
  the pipeline), and runs `harness-pipeline interview <issue>`.

## Python

- `src/vidhi/core/interview.py`: the names above and `next_interview_move`.
- `src/vidhi/cli/pipeline.py`: subcommand `interview <issue>`.
- `src/vidhi/services/interview.py`: reads the issue, its comments and label history through the
  existing GitHub adapter, calls `next_interview_move`, posts the plain comments itself, and for a
  question, a draft or a create runs `run_step("issue", issue, ...)` headless, with the arguments
  telling the skill which of the three it is. `run_step` already posts its run record as a comment
  on the number it is given, which is an issue here (AC10); whether its gates let the `issue` step
  through unchanged is checked in the tests step, and a pass-through is added if not.
- `skills/issue/SKILL.md`: a comment mode. In it the skill reads the issue thread with `gh api`,
  treats the title and body as the rough line, and per run posts exactly one comment: the opening
  (duplicates, what it knows, the count of open decisions, first question), the next question, or
  the decisions and full draft with the draft marker. On a create run it creates the issue from the
  last draft, comments the link on the interview issue and closes it. It never posts `/create`
  itself (the guard blocks it in any case).

## Changes outside the code

- `docs/setup-guide.md` and the issue skill's usage line: the label, the create command and the
  short marker (AC11).
- `docs/system/technical-design.md` and `docs/system/architecture.md`: the interview job, the new
  core and service modules and the new subcommand, in the same PR as the code.
- `docs/product/intake-and-spec.md`: SPEC-51 to SPEC-53 planned (this PR); marked built with the
  code.

## Checks

- C1 (AC1 to AC7): `next_interview_move` against every row of the table above, plus the short
  marker.
- C2 (AC8, AC9): the workflow test reads `step.yml` and checks the interview job's `if`, its
  pipeline switch and its per-issue concurrency group.
- C3 (AC10): the service test with a fake GitHub and a fake Claude run checks that a question run
  goes through `run_step` with the product-owner role and leaves a run record on the issue.
- C4 (AC4, AC11): the command table holds `/create` and the guard blocks it for a team role; the
  setup guide and skill text name the label, the command and the marker.
- C5: one manual interview on a test issue on GitHub, recorded on the PR.

Tests go in `tests/test_interview.py` and the existing workflow and guard tests, written first and
shown failing.

## Risks

- Each approver comment spends one Claude run, each reading the whole issue. A long interview costs
  more than the same interview in the terminal. The owner chose this.
- A run that fails mid-interview leaves the question unasked. The owner comments again to retry;
  the run record shows the failure.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- The draft must be the product owner's latest word, not just shown once: `/create` counts only
  when the team's latest comment, run records and command replies skipped, carries the draft
  marker. After a draft the owner can ask for changes and the product owner can ask again; a create
  then would use a draft that is out of date. Bookkeeping is found by marker kind alone, so an old
  or partial record is never taken for the product owner's words.
- The draft marker counts only from the team (trusted accounts minus the approvers: the agent App
  and GitHub Actions).
- The "draft comes first" reply carries a `harness-command` marker naming the comment, as the other
  command replies do, so it is bookkeeping and a second early `/create` is refused too.
- The label must have last been put on by an approver for any move, comments included, read from
  the issue's label events, not from the workflow.
- `run_step` stays as it is but for one line: `ClaudeRun.arguments` adds words after the number in
  the prompt. The service passes `--comments`, plus `--short` (read by code from the body) or
  `--create`, so the skill is told its mode rather than working it out.
- The issue step passes `run_step`'s gates unchanged (it has none), so no pass-through was needed.
- The job's `if` also skips comments by bots (`github.event.comment.user.type != 'Bot'`), so the
  team's own comments end at the `if` instead of starting a runner; the service checks again.
- `harness-pipeline interview --issue N --comment ID`, with `--comment 0` for the label event. The
  CLI uses the concrete client (`_app_context`), because the shared protocol for the pipeline has
  no "read one comment" method; `InterviewGitHub` in `vidhi.core.github` names what it needs.
- The guard blocks a role from writing `/create`, so the product owner's draft names the command
  without its slash; the setup guide and the skill's help name it in full.
- Step time limit 20 minutes, job limit 30.
- Tests: `tests/test_interview.py`, and the job list in the workflow test helper of
  `tests/test_pipeline_workflow.py`. The CLI wiring test was added after the code; every AC test
  was written first and shown failing.
- C5, a manual interview on a test issue on GitHub, can only run once a release carries the
  `interview` command, because `step.yml` checks out vidhi at its released version.

