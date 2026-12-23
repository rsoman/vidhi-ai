# Plan 046: The plan is challenged before the owner approves it, technical design

Technical plan for `specs/046-the-plan-is-challenged-before-approval.md`. The spec says what and
why; this plan says how. It follows its own rule: numbered promises, each with a test.

## How this can fail, and is there something simpler

**How it can fail**

- The lead engineer writes two polite answers and finds nothing. Code can check that both answers
  are there, not that they are good. We will only know from the count of first-round findings
  later (baseline: 21 for #164, 4 for #174).
- It finds too much. Every plan finding must be answered, so weak ones cost a run each. The cap of
  three challenges limits this.
- The harness gets the order of plan, challenge, ruling and approval wrong and then waits for ever
  or passes too early. This is where I expect bugs, so it is one small function with a table of
  tests, not checks spread over the gate, the pipeline and the replies.

**Simpler ways**

- Tell the engineer to question its own plan, with no new step. It is cheaper, but the writer
  already believes in the approach. In #174, 10 of the 14 plan mistakes came from one approach
  the writer trusted (my own trace).
- One challenge and no rounds. That leaves nobody checking the revision, against the owner's decision that
  every finding is dealt with.
- A separate step for the engineer's answers, as the spec review has. Not needed: the `plan` step
  already revises a plan, so it answers the findings too. This is the simplification I took.

## Promises

1. A new step, `plan-challenge`, is run by the lead engineer and changes no file.
2. One function decides where a plan stands: challenged or not, which findings are not closed,
   which ones the engineer must answer now, and whether an approval counts. The tests gate, the
   pipeline and the replies all use it.
3. A plan counts as challenged when the last finished challenge came after the last finished plan
   run, or read the same commit the PR is on now. So a run that only rejects findings does not pay
   for another challenge.
4. An approval counts only if it comes after the last plan run, the last challenge and the last
   ruling on a plan finding, with no plan finding open.
5. On the pipeline, an approval that does not count is answered at once, not at the next run.
6. Plan findings are `P1`, `P2`... Each must name `promise N` or `ACn`. They cannot be deferred.
   The code review's triage and fix steps never pick them up.
7. After a plan run, the harness fails the step if a plan finding has no answer, or if one was
   accepted and the plan did not change.
8. A challenge that does not finish, or lacks one of its two answers, puts the findings record back
   as it was and says so on the PR.
9. The cap counts challenges but stops only the answering. A clean plan revised a fourth
   time is still challenged.
10. The harness checks that each numbered promise has a line in the plan's test list, and that the
    plan has promises at all.
11. The bug step fails unless its triage comment has both answers.
12. A triage that found an accepted risk leaves a hidden line. Until an approver's `/run-next`
    comes after it, no reproduction starts, by hand or on the pipeline.

## Changes

- `core/plan_standing.py` (new): the function of promise 2, working only on the PR's comments, its
  findings and its commit.
- `core/written_answers.py` (new): which of the headings a comment must have are missing or empty.
  Used for the challenge ("How this can fail", "A simpler approach") and the triage ("Simplest
  fix", "How it can fail").
- `core/steps.py`: the step and its role.
- `core/pipeline.py`: the plan part becomes its own stage, before findings are answered.
- `core/plan_gate.py`: promises without a planned test.
- `core/ledger.py`, `core/commands.py`: `P` ids from one shared pattern, and the rules of promise 6.
- `core/markers.py`: the hidden line for an accepted risk.
- `services/plan.py`, `services/gates.py`, `services/around_step.py`, `services/run_step.py`,
  `services/pipeline.py`, `services/pipeline_plan.py`, `services/owner_commands.py`: use the above.
  A plan finding skips the "repeats a resolved finding" stop, because two problems with the same
  promise would look like a repeat; the cap of three does that job.
- `skills/plan-challenge/SKILL.md` (new); `skills/plan`, `skills/bug`, `skills/bug-repro`,
  `skills/run`, `agents/lead-engineer.md`, `agents/engineer.md`, `templates/plan.md`.
- Project template, setup guide, `docs/system/architecture.md`, `technical-design.md`, and the
  product rows BUILD-31 to 33, BUG-8 and BUG-9.
- No new dependency and no new architecture decision.

**Two PRs, one after the other:** the plan challenge (AC1 to AC10), then the bug triage (AC11,
AC12). They do not depend on each other and together they would be too long to review well.

## Tests

- AC1, Promise 1: after a plan run, and after a `/revise-plan` run, the next step is the challenge,
  and the approval is asked for after it.
- AC2: a challenge with both answers and no finding passes; without either answer it fails and the
  message says which.
- AC3, Promise 6: findings that name neither a promise nor a criterion are refused; a deferral is
  refused; an accepted `P1` starts the plan step, not the fix step.
- AC4, Promise 7: a plan run with one finding accepted and one rejected passes; one left open, or
  one accepted with an unchanged plan, fails.
- AC5: the skill text tells the lead engineer to read only the changes since the last finished
  challenge and the findings not closed. What it then reads cannot be tested by code.
- AC6, Promise 9: the third challenge with `P1` open stops with the exact message; `/fix` allows one
  more; a clean plan revised after three challenges is challenged again.
- AC7, Promise 4, Promise 5: both exact replies, posted once; an approval written before a ruling
  does not start to count after it.
- AC8: a spec that says "not needed" goes from the plan to the tests.
- AC9, Promise 8: a run that hits its turn cap after recording a finding leaves the record as it
  was, posts the note, and no approval is asked for.
- AC10, Promise 10: promise 3 missing from the list gives the exact message; a reason counts; a
  plan with no promises fails.
- AC11, Promise 11: a triage comment without the second answer ends as failed with the exact message.
- AC12, Promise 12: no reproduction starts until an approver's `/run-next`; one from anyone else, or
  from before the question, does not count.
- Promise 2, Promise 3: a table of comment orders (plan, challenge, rejection, ruling, revision,
  approval) with the expected standing for each.

## Tests that change

Some tests of specs 012 and 041 approve a plan with no challenge, or finish a triage with no
answers. Spec 046 changes that behaviour, so they get the missing challenge or answers. What they
check stays the same. The PR will list each one.

## Risks

- A PR whose plan is approved but whose tests are not written when this merges needs one challenge
  and a new approval. None is open today.
- The accepted risk is found by the lead engineer reading specs and plans. Code can hold the bug
  until the owner answers, but it cannot notice a risk the lead engineer missed.
- If a plan check fails, the pipeline stops and the owner writes `/run-next`, as today.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
