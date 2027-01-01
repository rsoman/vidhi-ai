# Plan 083: The build follows the plan, and blocking findings are counted

Technical plan for `specs/083-the-build-follows-the-plan-and-blocking-findings-are-counted.md`.

## For the owner

### The problem

Today the build may change the approved plan and carry on. For example, the plan says nothing about
a save that fails, the builder picks an answer, and you find out in review. Once tests are written,
`/revise-plan` is refused, so you cannot send the plan back. Nobody counts how many findings each
review raises.

### How it will work

The builder stops and posts one question about the gap. You answer with `/revise-plan`, approve the
revised plan, and the build goes on. If the revision lists tests to redo, they are written and
reviewed again first. Pushes that change the plan or spec are refused while building. The status
comment and the weekly metrics show blocking findings per review.

### What you see, risk and pay

- You see: a "Your turn" question, a ready pull request going back to draft, and one counts sentence
  on the status comment.
- You risk: the builder judges what is a gap. Too eager means many stops; too lax means it fills
  one, and only code review can catch that.
- You pay: each revision after tests repeats the challenge, build and reviews, so it costs about as
  much again as that part of the ticket (not measured).

### Choices

None is costly beyond what you decided in the spec, so none is asked. A revised plan has a new
section, "Tests to redo", which decides whether the tests are written again. While those tests are
redone, the test guard check on GitHub stays red until the new review passes. This is two builds:
stopping and revising in this pull request, counting in the next.

### Not tried

- Moving a ready pull request back to draft with the agent App. If GitHub refuses, the harness says
  so, and the pipeline still runs no build step until you approve.
- A real gap stop and revision on GitHub.

## Build sheet

## How it works

```mermaid
flowchart TD
    B[build or fix step] --> G{gap?}
    G -- no --> R[reviews]
    G -- yes --> Q[push what is done, post one question, run unfinished]
    Q -- /run-next --> B
    Q -- /revise-plan --> P[plan, challenge, /approve-plan]
    P --> T{Tests to redo?}
    T -- yes --> W[tests, test review] --> B
    T -- None --> B
```

A revision after the tests puts a "cut" in the ticket's history: runs of the build stages before it
no longer count as done. The pipeline then walks the same stages again. Nothing is deleted.

## Approaches

**A. A cut in the run history (chosen).**
- What you get: the same steps, order and gates as the first build.
- What it adds: one small module that finds the cut, and a filter on which runs count as done.
- What can go wrong: a stage that ignores the cut would be skipped after a revision.
- When this recommendation would be wrong: if revisions after tests were so frequent that repeating
  build and review cost too much.

**B. A separate, lighter "apply the revision" step.**
- What you get: fewer runs after a revision.
- What it adds: a step, a skill, its own gates and its own review rules.
- What can go wrong: a second build path that drifts from the first.
- When this recommendation would be wrong: as it is now, with no evidence that revisions are frequent.

For the gap question and for counting there is one sensible way: reuse the question layout and the
findings list that already exist.

## The choice

A. What is given up: a revision that changes one line still repeats the build reviews.

## Design

| Part | Its one job | Must not |
|---|---|---|
| `core/gap.py` | read a gap report, say if it is answered and how | call GitHub |
| `services/gap.py` | post the question, mark the run unfinished | decide the next step |
| `core/replan.py` | find the cut, the tests to redo, the free rounds | read files or GitHub |
| `core/pipeline*.py` | choose the next step from that state | parse comments |
| `services/plan_lock.py` | refuse a push that changes what is locked | know why it is locked |
| `core/review_counts.py` | count blocking and dismissed findings per review | write anywhere |

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| A new build stage is added | it ignores the cut | likely, in time | one list of stages the cut applies to, next to `core/steps.py` |
| A build step rightly edits a spec | its push is refused | none does today | product and system pages stay free |
| The default branch is merged during a build step | its spec changes look like the builder's | low, only the update step merges | the update step is not locked |
| A finding is dismissed with no run after it | the count is stale | certain | the next run recounts, as totals do today |
| `/dismiss` on a finding offered as a risk | it counts as accepted risk | low | stated: a risk once offered counts |

## Reuse

Reused: the question layout (`core/question_layout.section`), the resume pattern of test disputes,
the plan lock, `check_tests` of the test guard for the redo, plan approval records, the ledger, the
totals line and the metrics' list of all pull requests. New: the gap report, because
`plan-problem` takes free text with no choices and belongs to the tests step, which the spec leaves
unchanged; and a draft call, because only "mark ready" exists.

## Walkthrough of one case

The build on pull request 40 reaches a failed save that the plan does not cover. The builder pushes
its finished commits and runs `harness-github plan-gap 40` with the question, an example, two
choices and a recommendation. The comment ends "Comment `/revise-plan` with your answer, or
`/run-next` to let the builder decide." The run is unfinished and no review starts. You comment
`/revise-plan a`. The plan step rewrites the plan, with "Tests to redo: `tests/test_save.py`:
change". It is challenged, you `/approve-plan`, the tests are redone and reviewed, and the build
runs again.

A failure: during that redo the tests step also edits `tests/test_load.py`, which is not listed. The
push is refused: "Frozen tests changed or deleted: tests/test_load.py". It uses
`harness-test-dispute`, and you decide.

## Rules applied

- Python: layers (parsing and counting in `core/`, GitHub writes in `adapters/`, order of work in
  `services/`), docstrings, files within 300 lines (`around_step.py` is at 290, so new work goes in
  new modules), at most five arguments.
- TypeScript with React: not a technology of this project.
- Old breach in code touched: `core/ledger.py` and `services/metrics.py` are over 300 lines and
  listed as allowed. Nothing is added to `ledger.py`.

## Parts

First build:

- `GapReport(question, costly)`, `read_gap(text) -> GapReport | str`,
  `gap_standing(comments, ...) -> Gap(waiting, resume, returned_runs)` (`core/gap.py`). `costly`
  means a new technology or a choice the owner must make: then no `/run-next`.
- `harness-github plan-gap <pr>` (`cli/github.py`, `services/gap.py`, `core/box_commands.py`,
  `core/markers.py`): posts the question with a hidden line `harness-gap`. The
  harness turns a ready pull request back to draft when the run ends. `services/around_step.py` then ends
  the run as not finished, as it does for `plan-problem`.
- `core/replan.py`: `cut(standing, comments) -> Cut(after, count, replanning)`. With a plan review,
  the cut is the approval that counts now, when it is newer than the first `/revise-plan` given
  after the tests. It is read from the approval itself, not from the saved record, so it also holds
  when no step has saved it yet. An unchanged plan keeps the old approval, so there is no cut.
  With no plan review, it is the finished plan run that follows the revision. `replanning` means a
  revision is waiting, or the revised plan is not yet approved.
  `tests_to_redo(plan_text) -> frozenset[str]` reads `## Tests to redo`: one
  `- path: change|remove|add` line each, or "None.".
- `PrState` gets `gap`, `replanning`, `redone_from`, `redo_tests`, `given_back`. `ok_runs` and
  `frozen` ignore runs before `redone_from` for build, reviews and page status, and for tests and
  test review only when `redo_tests` is set.
- Round limits count all runs, also those before the cut, less one shared "given back" set: fix
  rounds stopped by a gap or an allowed dispute, and the first plan challenge, test review, code
  review and fix after each revision. `PrState`, `services/fix_loop.fix_round_refusal` and
  `core/round_limit.fix_unused` all read that set.
- `core/pipeline.py`: new stage `_gap` after `_test_dispute` (stop, or run the step again after
  `/run-next`). While tests are to be redone, the test stages come before `_answer_findings`, so no
  fix runs against old tests. A finished build run after the cut counts as done even when it pushed
  nothing. `core/plan_moves.py` no longer returns early while `replanning`. The exception that keeps
  a plan approval through later edits stays for old pull requests, off after a revision.
- `services/pipeline_run.py`: when a run ends on a gap, the gap question is the only ask; neither
  "Answer the team's questions" nor "`/run-next` to carry on" is added.
- A redo of tests (`services/new_tests.py`, `services/red_check.py`, `harness-new-tests check`,
  the tests skill): the code exists, so only the listed `add` and `change` tests must fail, judged
  against the old freeze, also when the test keeps its name. A `remove` needs none.
- The test guard check on GitHub runs again with the next push. When the build pushes nothing
  after the new review, the owner presses Re-run on that check.
- `core/plan_gate.py`: `/revise-plan` is refused only when the pull request is merged or closed.
  `core/spec_approval.py` names `/revise-plan` at every stage.
- `services/gates.py`: implement, triage, fix, review and QA also wait while a revision is waiting
  or not approved, so a hand run cannot skip it.
- `services/plan_lock.py`: `refusal` compares `docs/plans/` and, while building, `specs/`. The
  variable is set for implement, fix and triage on features. During a redo of tests, the push also
  runs `check_tests` against the old freeze, with the default branch as `base` and with the
  disputes' permissions, as `check_pr` does. The listed files are excused too, only when the owner
  approved the plan. "tests" joins the steps that may raise a test dispute.
- `services/plan_refusal.py`: a plan revised after the tests needs `## Tests to redo`.
- `PipelineGitHub.convert_to_draft(pr)` (`core/github.py`, `adapters/github_rest.py`), a GraphQL
  call like `mark_ready`. A refusal is said on the pull request and stops nothing.
- Skills: implement, fix and triage stop on a gap (what is a gap and a detail, from the spec's
  Words), push first, never edit the plan or spec, and after `/run-next` post
  "### Decided by the builder", which the harness checks. The plan skill writes "Tests to redo".
  The tests skill covers a redo. `rules/hand-run.md` holds the same points.

Second build:

- `core/review_counts.py`: `count(findings, records) -> ReviewCounts(per_review, dismissed)`. A
  review is listed when it has a finished run. A finding counts when `blocking` and not
  (`dismissed` and not an accepted risk). `sentence(counts) -> str`, "not known" on a broken list.
- `services/ticket_totals.py` adds the sentence to the totals line.
- `services/metrics.py` and `services/export.py`: counts per merged pull request, and `clean` as
  `yes`, `no` or `unknown`, judged over every pull request with the same issue; any of them without
  a readable list, or no code review among them, gives `unknown`.

No difference between operating systems.

## Promises

1. A gap stops the build with one question that can be read cold, keeps pushed work and starts no
   review.
2. A push while building that changes the spec or the approved plan is refused.
3. `/revise-plan` works until the pull request is merged, and no build step runs until the revision
   is approved.
4. A revision that changes no plan text keeps the approval.
5. Only the tests a revised and approved plan lists change without `/allow-test-change`.
6. Gap stops and the first rounds after a revision use up no limit.
7. `/run-next` on a gap lets the builder decide, unless the choice is costly.
8. Blocking findings are counted per review, dismissed ones apart, on the status comment and in
   metrics.
9. A ticket is clean only when its code was reviewed and no counted finding exists.
10. Old pull requests need no new approval.

## Changes

Each step starts with its failing tests.

First build, this pull request:

1. `core/gap.py`, the command, `services/gap.py`, the pipeline stage.
2. `core/replan.py`, `PrState`, the revision rules, the draft call, the gates.
3. The plan lock, the redo check, the plan check.
4. Skills, hand-run rules, product and system pages, changelog.

Second build, next pull request:

5. `core/review_counts.py`, totals, metrics, export, pages and changelog.

## Tests

- AC1, Promise 1: not testable as judgement; the skills' wording is pinned.
- AC2, Promise 1: the command posts the question in the stated order; the run is unfinished; the
  pipeline stops with that one ask; a costly report offers no `/run-next`; a malformed report is refused.
- AC3, Promise 2: a push changing the plan or spec from implement, fix and triage is refused; one
  changing code or product pages passes.
- AC4, Promise 3: `/revise-plan` after tests is queued; the plan, challenge and approval follow;
  build gates refuse meanwhile; a ready pull request is turned to draft; merged is refused.
- AC5, Promise 4, Promise 5: listed test changes pass, others are refused; unchanged plan keeps
  approval and the build goes on; "None." skips the tests step; a redo with changed and removed
  tests passes the red check; merged default-branch tests and an allowed dispute pass the push;
  accepted findings wait until the tests are refrozen.
- AC6: a changed criterion asks `/approve-spec` before `/approve-plan`.
- AC7: with no plan review, the cut follows the plan run and a test change raises a dispute.
- AC8, Promise 6: round limits with a gap stop and after a revision, in the pipeline and in the
  fix step's own gate.
- AC9, Promise 7: `/run-next` resumes the step and requires the decided heading; a team member's
  is ignored.
- AC10: the hand-run rules hold the points.
- AC11, AC12, Promise 8: counts per review, zero shown, unrun absent, dismissed and accepted risk.
- AC13, AC14, Promise 8, Promise 9: metrics and export over two pull requests of one issue; no code
  review and a broken list give `unknown`.
- AC15, Promise 10: a pull request with an edited plan after tests and no revision keeps running.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
