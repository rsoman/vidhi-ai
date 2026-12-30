# Plan 074: every team message says what was found and what to do, technical design

Technical plan for `specs/074-every-team-message-says-what-was-found-and-what-to-do.md` (issue #292).
Not yet on a PR. Code read on `main` at `d9481d0`. No code or tests written. It goes to the
implementation PR as `docs/plans/074-...md` once Ravi approves it.

## The problem

Three separate things make a stop hard to read today.

1. **No first line says whose turn it is.** A stop starts with "What you do now". A queued note says
   "Queued; it starts next." The status comment says "Waiting for you" and keeps saying it after the
   merge, because nothing runs on a merge.
2. **A problem is shown as one cut line.** `one_line` cuts a finding's evidence at 150 characters
   and ends it with "...". The finding's plain words (title, what happens, why it matters, what
   should happen) exist and are used only when a finding is put off.
3. **The reason is the team's whole last answer.** `team_asks` and `Move.with_last` paste it.

Example: at the bug-check round limit the owner saw `B3: when the totals line is missing the status
text is wr...` three times and had to ask another chat what it meant.

## How it works

One message is built in three layers, each with one job.

```mermaid
flowchart TD
  F[Findings with plain words] --> E[explain: one problem as text]
  S[Stop: actions, problems, reason] --> R[render: state line, actions, problems]
  E --> R
  R --> P[post_team: the one way a team message is written]
  W[Run, gate or merge] --> T[status: state line and phase list]
  T --> P
```

1. **A Stop says what is true, not how it looks.** Today a `Stop` holds action strings, and the
   per-finding commands are glued into those strings (`way_out(finding)`). A `Stop` now holds
   `actions` (comments that are not about one problem), `problems` (findings with the commands that
   may rule on each) and `why`. A `Stop` is by definition a turn of the owner, so its state line is
   always `Your turn.`
2. **`explain(finding, commands)`** (new, `core/problem_text.py`) turns one problem into text: the id
   and title, "What happens", "Why it matters", "The team proposes", then one line for each command
   (`/uphold R3` "and the team fixes it", `/dismiss R3` "and it stays as it is"). The line for a
   command is chosen by the finding's kind (plan finding, finding only the owner can decide, disputed
   finding), which `ruling` and `way_out` already know today. A finding with no plain words gets its
   evidence in whole sentences and "The team wrote no plain explanation."
3. **`in_sentences(text, limit)`** cuts only after a full stop within the limit (400 for a problem,
   same helper for the team's last message), and says where the whole text is. This one function
   replaces `one_line`'s cut and covers AC5 everywhere.
4. **`render(stop)`** puts it together: state line, the numbered actions, the problems one after the
   other while the total stays under 60,000 characters, and then the id and title of each problem that
   did not fit, with the link to the findings list.
5. **The other two states** come from two small builders next to it: `working(text)` for "The team is
   working. Do nothing." (queue note, status while a step runs) and `done(text)`.
6. **The status comment** gets the state line from the same builders and the phase list from the
   PR's `PrState` (read-only; the data `_state` already reads for choosing a step). A new
   `phases(state, now)` in core turns it into four words per phase.
7. **The merge.** The pipeline workflow also starts on a push to the default branch. A new small job
   `merged` finds the PRs of that commit that are merged, and writes `Done.` and the finished phase list on
   the status comment of each PR and of each issue it closed.

### How a phase gets its word

| Phase | not started | working | needs your approval | approved / done |
|---|---|---|---|---|
| Spec (design gate counts here) | no spec PR | spec, spec-review, spec-answer, design runs | the team waits at the spec or design gate | `spec_approved` |
| Plan | spec not approved | plan, plan-challenge runs | waits at the plan gate | `plan_approved`; "not needed" when `plan_review` is false |
| Tests | plan not approved | tests, review-tests runs | none | `frozen()`: the tests were reviewed |
| Code | tests not done | implement, fix, triage, review, qa, update runs | none | the PR carries the ready-to-merge label |

A bug has no spec or plan row. The step that runs now comes from the status text being written (it
already knows `running_text(step)` or `waiting_text`), so no second source can disagree with it.

## Approaches

### A. Where the state line comes from

- **A1. Every site writes its own first line.** About 60 places call `create_comment`; a missed one
  breaks AC1 silently. Rejected.
- **A2. Wrap `create_comment` and add a line to any body that has none.** One place, but it guesses
  which comments are team messages from their text and could not tell a run record from a message.
  Rejected.
- **A3. A single `post_team` that needs a state, plus a test that no other site posts a team
  message.** Chosen. The test lists every `create_comment` call in `services/` with the reason it is
  not a team message (run record, report, findings list, interview question); a new site fails until
  someone classifies it.

### B. How the harness learns of a merge

- **B1. `push` to the default branch.** Runs only the default branch's copy of the workflow, needs
  no policy, and `GET /commits/{sha}/pulls` gives the merged PR for merge, squash and rebase alike.
  Costs one short run per push.
- **B2. `pull_request_target` closed.** Cleaner event, but GitHub blocks it in public repositories
  without an Actions policy (ADR 0008), so a project would need one more setting.
- **B3. `pull_request` closed.** Runs the PR's own copy of the workflow with the App's key: the
  rule that a PR must never change the harness that judges it forbids this.
- **B4. `issues` closed.** The issue closes by the merge, but a PR that closes nothing is missed and
  the PR's own comment would not change.

B1 is chosen. Its limit: a push that is not a merge (a direct commit) finds no PR and does nothing.

### C. Where the phase list is read

- **C1. Carry the `PrState` out of `pr_move` in `Plan`.** No extra reads, but `Plan` and `look_ahead`
  change shape and every `show` caller needs a plan it does not have (queue notes, closed features).
- **C2. Read it inside `show`** with the same code that `_state` uses. About six extra reads of
  comments and the findings list per status write, two or three writes per run.

C2 is chosen: `show` already has the place number and is the one door to the comment, and an
unreadable record (AC12) is one `try` there. The cost is acceptable for runs that take minutes.

## The choice and what it costs

A3, B1 and C2. What is given up:

- A new `push` run after every merge to the default branch, in each project.
- The status write costs more API calls. Rate limits are far away at this size; the plan says so
  because a project with hundreds of runs a day would see it.
- One more thing to learn when adding a message: choose a state, or list the site as not a team
  message.
- The `Stop` changes shape, so every stop builder (`pipeline_stops`, `pipeline`, `around_step`,
  `tell_owner`, `issue_prs`) is touched once.

## Design

- `core/problem_text.py` (new): `in_sentences`, `explain`. One job: text of a problem.
- `core/team_message.py` (new): the three state lines, `working`, `done`, `render(stop)` and the size
  rule. `core/next_step.py` keeps `Stop` and the commands it names and calls `render`; it stops
  cutting text.
- `core/phases.py` (new): `phases(state, now)` and `done_phases(state)`; pure, no GitHub.
- `services/status_comment.py`: `show` reads the state and passes the phase lines to `status_body`.
- `services/team_post.py` (new): `post_team(context, place, message)`, the one writer, and the
  list the test reads.
- `services/pipeline_merged.py` (new) and `harness-pipeline merged` in `cli/pipeline.py`; a `merged`
  job in `step.yml` and the `push` trigger in `vidhi-pipeline.yml`, the project template and
  `docs/setup-guide.md`.
- Six reviewer skills: the plain words are also what the owner reads, with one example.

Each part has one job, nothing is repeated (one cutting function, one state-line source), and a
fourth state or a fifth phase is one line in a table.

## What could break it

- **A fourth state is asked for.** One constant and one builder; the test that lists first lines
  names the three, so it is also a one-line change. Likely: low.
- **A new step with no phase.** `phases` raises in tests when a step in `STEP_ROLES` has no phase, so
  it cannot ship unnoticed. Known from the table above.
- **The owner's `/dismiss` means different things** (plan finding closes, disputed finding ends the
  dispute). Today `ruling` and `way_out` choose the sentence; `explain` takes the same choice
  and tests pin each wording. If a fourth kind appears, it is one more branch there.
- **Spec 071's risk list and #293's batched questions post team messages.** They must call
  `post_team`; the listing test makes that a failure, not a review comment. Merge main before each PR.
- **Too many findings.** AC8's 60,000 characters is under GitHub's 65,536 with room for the marker
  and the actions; if findings grow beyond, the findings list link still holds.
- **The push trigger fires while a run writes the same comment.** Writes are replace-in-place;
  the last one wins, and the merged write is later by nature. Accepted.

## Promises

1. A `Stop` always renders with `Your turn.` first; `working` and `done` messages never contain a
   command line.
2. Every `create_comment` in `services/` is either `post_team` or on a named list of other comments, and
   a test fails for any call on neither.
3. `in_sentences` never returns text ending in "..." or in the middle of a sentence, and returns the
   whole text when it fits.
4. `explain` gives the five parts in order, or the fallback with "The team wrote no plain explanation.".
5. `render` stays under 60,000 characters whatever the number of problems and names the others.
6. The team's last answer is shown only through `in_sentences` and only for a stop that no question
   or reason explains; a stop with none says "The team stopped and gave no reason.".
7. `phases` gives each phase one of its words for every state the pipeline can reach, and `done_phases`
   only finished ones.
8. `show` writes the state line and phase list, and says "Not known: <phase>, because <reason>." for
   a phase it cannot read.
9. The `merged` job writes `Done.` on the PR and its issues within the run, and writes nothing for a
   push with no merged PR.
10. A run that dies or a switched-off pipeline writes `Your turn.` with "Comment `/run-next` to start it
    again." and no "Now:" line.

## Changes

- New: `core/problem_text.py`, `core/team_message.py`, `core/phases.py`, `services/team_post.py`,
  `services/pipeline_merged.py`.
- Changed: `core/next_step.py` (`Stop.problems`, no cutting), `core/pipeline_stops.py`,
  `core/pipeline.py`, `core/status_comment.py` (state lines, phase lines), `services/status_comment.py`,
  `services/pipeline.py` (queue note), `services/pipeline_run.py` (stops, dead run, `run_url` for the
  no-reason message), `services/tell_owner.py`, `services/around_step.py`, `services/issue_prs.py`,
  the owner-facing sites that call `create_comment` today, `cli/pipeline.py`.
- Workflows: `step.yml`, `vidhi-pipeline.yml`, `project-template/.github/workflows/vidhi-pipeline.yml`.
- Six reviewer skills; `docs/product/build.md` rows BUILD-70 to BUILD-73 become built after QA;
  `docs/system/architecture.md` and `technical-design.md` for the new modules and the push trigger
  (CLAUDE.md rule 10); `docs/setup-guide.md`; `CHANGELOG.md`.
- No new dependency and no new architecture decision. The new modules sit in `core/` and `services/`
  as ADR 0006 says. `core/next_step.py` and `services/pipeline_run.py` are near the 300-line limit, so
  the render code goes to the new module instead of growing them.

## Tests

- AC1, Promise 1: each of the five messages of the proof table starts with its line.
- AC1, Promise 2: the listing test over `services/`.
- AC2, Promise 1: `Your turn.` messages hold a "Comment" or button line; the other two none.
- AC3, Promise 4: a finding with plain words and an owner-only finding, exact text.
- AC4, Promise 4: the six skills contain the instruction (a test reads the files).
- AC5, Promise 3: 900 characters in four sentences; one sentence of 500 characters.
- AC6, Promise 4: no plain words.
- AC7, Promise 6: round limit with a long last answer; no question and no reason.
- AC8, Promise 5: 40 findings of 2,000 characters.
- AC9, Promise 7: each phase table cell, a bug, a plan that needs no approval.
- AC10, Promise 9: a push with a merged PR closing two issues; a push with no PR.
- AC11, Promise 10: dead run, pipeline off.
- AC12, Promise 8: unreadable records for one phase.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
- [ ] The `merged` run is unverified on a real merge until the next release (the push trigger runs the
      default branch's copy); the PR says so.
