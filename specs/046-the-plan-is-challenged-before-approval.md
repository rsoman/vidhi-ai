# 046: The plan is challenged before the owner approves it

- **Status:** approved (owner, PR #186); AC1 to AC10 built, AC11 and AC12 next (issue #184)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #184)
- **Technical plan:** `docs/plans/046-the-plan-is-challenged-before-approval.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #184 parts 1 and 2; the owner's decisions of 2026-12-23. Amends spec 012 AC3,
  AC7 and AC9, and spec 041 AC2.

## Goal

A weak approach is found while it is still a page of text, so it does not come back later as
test, code and QA findings.

## Words this spec adds

- **Plan challenge:** the lead engineer's critical reading of a plan, before the owner is asked to
  approve it. The "plan review" stays what it is today: the owner's own reading and approval.
- **Plan promise:** one numbered thing a plan says the build will do, change or answer.

## Out of scope

- A plan document or an owner's gate for bug fixes (spec 012).
- How the product owner checks a spec (spec 047) and how the engineer checks its code (spec 048).

## Journeys

1. **A feature.** The engineer writes the plan. The lead engineer asks how it can fail and whether
   a simpler way removes the whole kind of problem. The engineer answers. Only then is the owner
   asked, with the lead engineer's answers beside the request.
2. **A bug.** The lead engineer's triage says the simplest fix for the whole kind of problem, and
   how that fix can fail, before anyone writes a test.
3. **An accepted risk.** A bug report describes something the owner already accepted. The owner is
   asked before any work is paid for.

## Assumptions

- A plan challenge costs one more team run per feature, about $0.60 judging by the other reviews of
  #164 (estimate).
- The line in a spec that says "Plan review: needed" covers the plan challenge too, not only the
  owner's approval.

## Acceptance criteria

- **AC1** When the engineer finishes or revises a plan for a spec that needs a plan review, the
  lead engineer challenges that plan before the pipeline asks the owner to approve it. (issue #184
  part 1)
- **AC2** Every plan challenge posts one comment that answers two questions, also when it has no
  finding: how the approach can fail, and whether a simpler approach would remove the whole kind of
  problem. (issue #184 part 1)
- **AC3** Each problem the plan challenge sees is a finding that names the plan promise or the
  criterion it is about, and is kept in the PR's findings record like any other finding. (spec 002
  AC19, AC22)
- **AC4** The engineer answers every plan finding, blocking or not, by revising the plan or by
  rejecting the finding with evidence, and a rejected one goes to the owner to rule on. (owner,
  2026-12-23: every finding is dealt with; spec 002 AC18)
- **AC5** After a revision, the next plan challenge looks only at what changed and at the findings
  still open. (spec 002 AC16)
- **AC6** When findings are still open after the third plan challenge on a PR, the pipeline stops and
  its message lists them and says that `/fix` allows one more round. (spec 002 AC21)
- **AC7** An `/approve-plan` posted before the latest plan was challenged, or while a plan finding is
  open, does not count, and one reply says which of the two it is and names the open findings.
  (amends spec 012 AC7 and AC9; edge case: an approval posted too early)
- **AC8** A plan for a spec marked "Plan review: not needed" gets no plan challenge, and the
  tests start as they do today. (spec 012 AC11)
- **AC9** A plan challenge that does not finish records no finding and says so on the PR, and the
  owner is not asked to approve until one finishes. (spec 037 AC11)
- **AC10** Every plan promise is numbered, and the plan's test list names a test for each number or
  says why none is possible; the harness names every promise with neither before the plan is
  challenged. (issue #184 part 2; extends spec 012 AC3)
- **AC11** The triage comment on a bug says the simplest fix for the whole kind of problem and how
  that fix can fail, and without both the triage step does not finish. (issue #184 part 1; extends
  spec 041 AC2)
- **AC12** When an approved spec or plan already accepted the reported behaviour as a risk, triage
  quotes that line and asks the owner whether to fix it, and no test is written until an approver
  answers in a `/run-next` comment. (retrospective of #174)

## Decisions

- Owner, 2026-12-23: prevent bugs instead of deciding which to leave; every finding is dealt with.
- The lead engineer challenges the plan, not a new role. Each challenge is a new run that sees only the
  project and the PR.
- Two capability pages (Build and Bugs), kept whole: it is one habit, asking the same two questions
  before building.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Finish a plan; then revise it with `/revise-plan` | A plan challenge runs after each, and the approval request comes after it |
| AC2 | Challenge a plan with no problem | One comment with both answers and "no findings" |
| AC3 | Challenge a plan that parses commands by text | A finding naming that promise, listed in the findings record |
| AC4 | Two findings, one not blocking; accept one, reject one | The plan changed for one, the other waits for `/uphold` or `/dismiss` |
| AC5 | Revise one line of a challenged plan | The next challenge's comment covers that line and the open findings only |
| AC6 | A finding stays open through three challenges | "Plan challenge round cap reached with P1 still open. Comment `/fix` for one more round, take the PR over, or close it." |
| AC7 | `/approve-plan` before the challenge; again with P1 open | "This approval does not count: the lead engineer has not read this plan yet." and "This approval does not count while plan findings are open (P1)." |
| AC8 | A spec that says "not needed" | No plan challenge; the tests step runs |
| AC9 | The challenge reaches its turn cap | A note that it did not finish and recorded nothing; no approval request |
| AC10 | A plan with promise 3 missing from its test list | "The plan has no planned test for promise 3. Add one, or say why none is possible." |
| AC11 | A triage comment without the second answer | The step ends as failed: "The triage does not say how the fix can fail." |
| AC12 | A bug that repeats a risk in an approved plan | The quoted line, the question and how to answer; no test on any branch |
