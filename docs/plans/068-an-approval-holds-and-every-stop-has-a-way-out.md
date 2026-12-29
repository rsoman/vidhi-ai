# Plan 068: An approval holds, and every plan stop has a way out

Plan for spec 068, written against `main` at 0e5c3b4. No code or tests were written or run. The
criteria are those of spec 068; this change alters what specs 002, 006, 012 and 043 promise.

## The problem

Four faults, all seen on PR #286.

1. **An approval is thrown away.** The plan was approved at 04:28. The tests step pushed test
   commits and then failed. On `/run-next` the harness said "the lead engineer has not read this
   plan yet", ran a seventh challenge on the same plan and asked for approval again.

   Cause, from the code: the harness decides "has the lead engineer read this plan?" by asking
   whether any commit was pushed since the challenge, not whether the plan changed
   (`core/plan_standing.py`). It applies the same test when it re-judges your old approval, and its
   reply marks that approval as used up for good.
2. **You cannot close an open plan finding.** `/dismiss P12` was refused because the finding was
   not disputed. It takes a Claude run to have it disputed first.
3. **The stops do not say how to get out.** The round limit stop offers only `/fix`.
4. **`/fix` is confusing.** Text under it reaches only the fix step. A `/fix` posted after your
   `/revise-plan` had used up the extra round started nothing and said nothing new.

## How it works

The one idea: an approval belongs to the plan's text. When an approval is accepted, the harness
records at once which commit it was given for (the "Plan approved" comment, today posted only when
the tests step starts). Spec approvals already work this way. From then on there is one question:
are the plan files the same as at that commit?

```mermaid
flowchart TD
  A["/approve-plan"] --> R{Already recorded<br/>as accepted?}
  R -- yes --> S{Plan files same as<br/>at the recorded commit?}
  R -- no --> C{Plan text now = text the lead<br/>engineer read last before it?}
  C -- no --> X[Refused: not read yet]
  C -- yes --> F{Finding open, revision waiting<br/>or part missing?}
  F -- yes --> Z[Refused: reply names the way out]
  F -- no --> P[Record it with the commit] --> S
  S -- yes --> G{No plan finding open and<br/>no revision waiting?}
  G -- yes --> OK[Approved, whatever ran or was pushed since]
  G -- no --> Z
  S -- no --> Y[Plan changed: challenge and approve again]
```

On PR #286: you approved after challenge 6, the approval is recorded then, the tests step pushes
only tests, the plan is unchanged, so `/run-next` reruns the tests step. No challenge, no second
approval.

The other three:

- **`/dismiss`** works on any plan finding that is not closed, at any time.
- **Stops** list one line per command that moves you on.
- **`/fix`** buys one run that starts after you post it, its text goes to the next team step, and
  when it cannot start anything now it replies with the reason.

## Approaches

### A. What makes a plan approval count

| Approach | What you get | What it costs | How it fails |
|---|---|---|---|
| A1. Patch only the failed run: compare plan text instead of commits in the "has it been read" test | Smallest change | A plan run that changes nothing (a dispute, an answer, a failed run) still voids the approval, because an approval must also come after every plan run | "Stays while that text is unchanged" is not met |
| A2. Keep no record; work it out each time from the order of challenges, runs and approvals, comparing text | No new behaviour at approval time | The order rules stay and each new kind of run has to be fitted into them | An accepted approval can still be judged again and thrown away |
| A3. Every plan and challenge run writes a fingerprint of the plan text | Exact record of what was seen | A new hidden line with two writers; older PRs have none | A run that dies before writing it leaves a wrong "latest text" |
| **A4. Record the approval with its commit when it is accepted; it holds while the plan files are the same** (chosen) | One rule for every cause, and the same pattern as spec approvals | One comment posted at approval time instead of at the tests step; reads plan files at a past commit | If history is rewritten and the commit is gone, the plan is challenged again (safe side) |
| A5. Once approved, it stands whatever the text becomes | Never asks twice | An edited plan is built without you seeing it | Contradicts the issue |

### B. Closing a plan finding

| Approach | Impact |
|---|---|
| **B1. Allow `/dismiss` on any open plan finding** (chosen) | One condition removed. You can close a blocking finding too, with no Claude run. Risk: a real fault is dismissed in a hurry; the record keeps who did it and why |
| B2. Allow it only for non-blocking findings | Safer, but a blocking finding you accept still costs a dispute run, which is the fault reported |
| B3. A new command such as `/accept-risk` | Clearer wording, but one more command to learn. Issue #291 (accepted risks) is the place for it |

### C. `/fix` after the extra round is used

| Approach | Impact |
|---|---|
| C1. Keep the counting, only explain ("your extra round was used by the challenge after `/revise-plan`") | Smallest. You still post a second `/fix` to get anything |
| **C2. At a limit, one more run is allowed if none that started after your latest `/fix` has finished** (chosen, needs your OK) | The case on PR #286 cannot happen, and a `/fix` posted while a step runs is not lost. Two `/fix` comments posted together give one round, not two. Each run record gains one field. It changes all five limits (spec review, plan challenge, test review, code review, fix), because they share one rule |
| C3. Do not count challenges that your own `/revise-plan` started | Fixes the seen case only. The harness must work out who started each run, and other causes stay |

C2 adds no spend you did not ask for: each `/fix` still buys one run of each limited step.

### D. Telling you before an approved plan reopens

| Approach | Impact |
|---|---|
| **D1. Run `/revise-plan` as today, and post one message saying what will be done again** (chosen) | No extra command. You cannot stop the run from the message; you can cancel it in GitHub Actions |
| D2. Ask you to confirm with a second command | Nothing is spent by mistake, but it adds the kind of round trip the issue complains about |

### E. The tests step is told to change the plan

`skills/tests/SKILL.md` says "The plan must change? Update it in the same PR". With an approval
tied to the text, that reopens the plan without your command.

| Approach | Impact |
|---|---|
| **E1. The tests step cannot push a plan change. When the plan must change, it says why, the run is recorded as not finished and the stop offers `/revise-plan` or `/run-next`** (chosen, needs your OK) | Only you reopen a plan. A small wrong detail in the plan costs you one command and a few runs. The tests run is paid for and run again |
| E2. It may change it, and the challenge and approval run again | Fewer stops to read, but the plan reopens by itself, which the issue rules out |
| E3. It may change it and the approval still holds | Cheapest, but tests are written from a plan you never saw |

## The choice

A4, B1, C2, D1, E1. What is given up:

- A plan that was edited and then changed back to the approved words counts as approved again.
- A `/fix` posted well before a limit is reached is not saved for later.
- The tests step can no longer correct the plan by itself.

## Design

Each part has one job.

- **Where a plan stands** (`core/plan_standing.py`): the only place that decides it. It is given a
  small function, "are the plan files at this commit the same as now?", so it stays free of
  GitHub calls; `services/plan.py` supplies it. "The same" covers every file under `docs/plans/`
  that the PR changes, that belongs to a spec on the PR, or that the approval recorded. When there
  is none, the whole `docs/plans/` folder is compared, so a plan that reached the default branch
  earlier can still be approved. An approval also needs no open plan finding and no revision
  waiting, as today. The rule "an approval must follow every plan run" goes.
- **Recording an approval:** one function, called when the pipeline accepts `/approve-plan` and,
  for work on your computer, at the next step's checks. It is judged by what the PR held when the
  approval was posted, so a later comment does not void it. Once recorded, an approval is never
  answered with "does not count". A record written by today's harness, without a commit, is
  ignored and written again.
- **What the lead engineer read:** a challenge refuses to start when the checkout's plan files
  differ from the PR's latest commit, so the commit in its run record is the text it read.
- **The way out of a finding:** one function says which comment closes or moves a finding
  (`/dismiss` for a plan finding, `/defer` for others). The round limit stop, the "still open"
  stop, the open findings stop and the refused approval all use it.
- **Failed challenge:** it puts every finding back as it was before the run, as today, except
  those you ruled on while it ran.
- **Round limits:** one rule in one place, used by the pipeline and by runs on your computer.
  Each run record names the latest `/fix` there was when the run started. At a limit, one more run
  is allowed when no finished run of that step names your latest `/fix`. A run record from before
  this change has no such name, and counts as having used any `/fix` posted before it, so the
  upgrade starts no run you did not ask for. A round given back after
  a test dispute is taken off the count and does not use up a `/fix`. As today, failed runs count
  for fix rounds only.
- **`/fix` comments:** handled by the same path as `/run-next`, which already replies when nothing
  can start now (a dispute waiting, already running or queued). The `/fix` still counts for the
  next run that starts. On a PR the pipeline does not run, the reply says to run `/vidhi:run` on
  your computer.
- **Tests step and the plan:** the push command refuses a change under `docs/plans/` during the
  tests step, compared with the approved commit, and a plain `git push` is refused too. The
  engineer reports what is wrong with a new team command, `harness-github plan-problem`. The run is
  then recorded as not finished, so `/revise-plan` is still allowed, and the stop shows the reason
  with `/revise-plan` and `/run-next`. The command is added to the container's list of allowed commands, and
  the step name is passed on to commands that run outside the container. A spec that needs no plan review has no approval to protect,
  so nothing is refused there.
- **Owner's text under `/fix`:** given to every step that runs Claude, and marked as used only after
  a step that changes the work (plan, tests, code, fix or the spec answer), so a review in between
  cannot take it from the engineer. The walkthrough and the merge-from-main step are left out.

Extending it: a later command that should explain itself joins the `/run-next` path; a later kind
of finding adds one line to the "way out" function.

## What could break it

| Change | What would break | How likely, known from | Answer |
|---|---|---|---|
| One PR, several specs and plans | Comparing one file would miss a change in another | Possible, the code already loops over specs | Every plan file of the PR's specs is compared |
| A plan file is renamed | The old name is not there now, or the new one not there then | Low | Counts as changed, challenged again |
| The build step edits the plan (it is allowed to) | Nothing, the plan gate is over once tests passed | Certain to happen sometimes | Unchanged; the review raises it (spec 012 AC14) |
| You edit the plan by hand and push | The approval no longer counts | Possible | Intended; the stop says the plan changed since you approved it |
| Spec text changes after the plan was approved | The plan stays approved although the criteria moved | Same as today | The "approve again" stop says the plan stays and that `/revise-plan` changes it |
| The owner's `/fix` text reaches a reviewer | It could steer a review | Possible | Accepted: the issue asks for it to reach the next step, and it is on the PR for all to see |
| #291 adds an accepted risk answer | A third way to close a plan finding | Likely, it is planned | It adds to the closed states and the "way out" function; no rewrite |

## Promises

1. A plan approval is recorded when it is accepted and counts while the plan files are unchanged,
   whatever else was pushed and however later runs ended.
2. A recorded approval is never answered with "This approval does not count" afterwards; a changed
   plan is reported as changed.
3. A spec approval is unchanged: it stands while no criterion changes. (No code change. I found no
   path that asks again for an unchanged spec; a test will prove it.)
4. `/dismiss P<n>` closes any plan finding that is not closed, and stays closed when a running
   challenge fails.
5. The plan challenge's round limit stop, the open findings stop, the refused approval, the tests gate refusal and
   the refused `/defer` each name `/dismiss P<n>` for every open plan finding.
6. `/revise-plan` on an approved plan posts one message saying what will be done again.
7. At a limit, one `/fix` allows one more run, one that starts after the `/fix`.
8. Text under `/fix` reaches the next team step, and every following one until a step that changes
   the work has had it.
9. A `/fix` that starts nothing now gets one reply saying why, also with the pipeline off.
10. The "approve again" stop for a changed criterion says what is and is not done again.
11. The tests step cannot push a change to an approved plan, and when the plan must change,
    `/revise-plan` still works.
12. A challenge reads the text of the commit its run record names.

## Contract

No new owner command, setting or workflow file. One new team command,
`harness-github plan-problem <pr>`, with the reason on standard input. Two new hidden lines:
`harness-reopen ... comment=<id>`, so the message in promise 6 is posted once, and
`harness-plan-problem`, written by that command only. The run record gains a `fix=` field and the
"Plan approved" line gains `head=` and the plan paths.

Messages (draft wording):

- Reopening: "Your `/revise-plan` reopens the approved plan. The engineer revises it. If the text
  changes, the lead engineer reads it again, you approve again, and any tests already pushed are
  brought in line with it. If the text stays the same, your approval stands."
- `/fix` with nothing to start: "`/fix` started nothing." followed by the current stop with its
  commands.

## Changes

One PR, after spec 068 is approved.

| Part | Change |
|---|---|
| `core/plan_standing.py`, `core/step_approval.py`, `core/plan_gate.py`, `services/plan.py` | The text rule; the recorded approval (the existing "Plan approved" comment, with `head=` and the plan paths) |
| `services/pipeline.py`, `services/around_step.py`, `services/gates.py` | Record at accept time and at the gates; the challenge's checkout check |
| `core/spec_pr.py` (`given_up`), `services/plan_challenge.py` | Dismiss before the tests; keep it when a challenge fails |
| `core/pipeline_stops.py`, `core/pipeline.py`, `services/defer_finding.py` | One "way out" function and its users |
| `core/run_record.py`, `core/pipeline_state.py`, `services/pipeline_plan.py`, `services/gates.py` | The `/fix` field and limit rule. `gates.py` is at 299 of 300 lines, so the fix limit check moves to `services/fix_loop.py` |
| `services/pipeline.py`, `core/pipeline_trigger.py`, `.github/workflows/step.yml` | `/fix` takes the `/run-next` path and also reaches it with the pipeline off (a workflow change, for you to check) |
| `services/run_step.py` | `/fix` text for the next step. 296 of 300 lines, so no new code there beyond the change |
| `skills/tests/SKILL.md`, `services/team_env.py`, `services/team_github.py`, `services/around_step.py`, `core/team_github.py`, `cli/github.py`, `core/guard.py`, `core/box_commands.py`, `services/box_commands.py`, `services/pipeline_run.py` | The run is told its step; the push refuses plan changes; `plan-problem` leaves the run not finished and its stop names `/revise-plan`. Failing the step after a push would be too late, so the refusal is at the push |
| `core/spec_approval.py` | Words in the "approve again" stop |
| `docs/product/build.md`, `docs/system/technical-design.md` | What is true afterwards |

No open PR needs a migration: an approval with no recorded commit is judged by the same entry rule
at its next step.

Existing tests that state the old rules must change, among them "a stopped plan run closes the gate
again" (`tests/test_plan_review.py`), the approval order table (`tests/test_plan_standing.py`) and
the tests that count `/fix` comments (`tests/test_plan_challenge.py`,
`tests/test_pipeline_moves.py`). On an AI built PR that needs your `/allow-test-change`.

## Tests

- AC1, Promise 1: replay PR #286: challenge, approval, tests pushed, tests run ends as error,
  `/run-next`. The tests step runs, with no challenge and no new approval.
- AC1, AC2, Promise 1: approval, then a plan run that only disputes, or fails, and changes nothing: the
  approval holds. A changed plan, by a run or by hand, does not. A PR with no spec file, and one
  with no changed plan file (no endless challenge). A hand edit, a new open finding, then a revert:
  not approved while the finding is open. On your computer, `/approve-plan` then `/revise-plan`
  before any step: the first approval is recorded.
- AC3, Promise 2: a recorded approval gets no reply after later pushes or edits. An approval
  posted before any challenge still gets "not read".
- Promise 3: a push that changes code but no criterion keeps the spec approval.
- AC4, Promise 4: `/dismiss` on an open, an accepted and a blocking plan finding closes it, also
  when the challenge running at that moment fails, and a finding that the failed challenge closed
  itself is open again; on an open code finding it is still refused.
- AC5, Promise 5: each of the five messages names `/dismiss P<n>` for each open plan finding.
- AC6, Promise 6: `/revise-plan` on an approved plan posts the message once, also when the plan
  step is then run by hand; none on an unapproved plan.
- AC7, Promise 7: replay PR #286 at the limit: `/fix` after the `/revise-plan` round starts a run.
  The same for each other limit. A used `/fix` with old run records gives no new run. Two `/fix` together give one. A `/fix` posted while the last
  allowed run is running still gives one more. Two fix rounds, `/fix`, a test dispute,
  `/allow-test-change`: the fix step runs again.
- AC8, Promise 8: text under `/fix` is in the prompt of the next review and of the fix run
  after it, and of no later run; the walkthrough does not use it up.
- AC9, Promise 9: `/fix` with a dispute waiting, while running or queued (and it still counts),
  from a non-approver and with the pipeline off each get one reply with the reason; a test reads
  the workflow's event filter.
- AC10, Promise 10: the changed criterion stop says what is done again.
- AC11, AC12, Promise 11: a push that changes a plan file during the tests step is refused, also as a
  plain `git push`; after `plan-problem` the run is not ok even when its tests pass their checks,
  the stop names `/revise-plan` and `/run-next`, and `/revise-plan` starts the plan step. The same from inside the
  team container.
- AC1, Promise 12: a challenge on a checkout whose plan differs from the PR's latest commit does
  not start.

## Not in this plan

Design approval (the issue names spec and plan only), accepted risks and options (#291), plainer
messages (#292), catching a broken test inside the tests step (#295).
