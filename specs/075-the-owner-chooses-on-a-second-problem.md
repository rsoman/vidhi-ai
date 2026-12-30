# 075: On a second problem in one part, the owner chooses

- **Status:** approved (owner); built (issue #291)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #291)
- **Technical plan:** `docs/plans/075-the-owner-chooses-on-a-second-problem.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #291 and the owner's answers of 2026-12-29 and 2026-12-30. The second of three
  specs of that issue; spec 071 is the first, spec 076 the third. Amends spec 046 AC4 and AC5 and
  spec 071 AC6 and AC8, and lets the plan step change a spec for a drop.

## Goal

The owner learns that one part of a plan keeps going wrong before more is spent on it, and chooses
what happens to that part with the costs in front of them.

## Words this spec adds

- **Part of a plan:** one thing the plan designs, such as how a PR description is read.
- **Second problem:** a new plan finding in a part that already has a finding that was not rejected
  as wrong: one still to fix, fixed, upheld or accepted as a risk.
- **Part question:** the question the owner gets on a second problem: redesign, drop or accept.
- **Four points:** for one option, what you get, what it adds, what can go wrong, and when the
  recommendation would be wrong.

## Out of scope

- A second problem in built code, in a spec or in tests. Built code bugs are still all fixed.
- A plan the lead engineer does not challenge, which is one whose spec needs no plan review.
- A short trial of a risky part with sample inputs, which the issue lists as worth weighing.
- Four points on other choices, and a changed choice reaching the spec. Spec 076 has both.

## Journeys

1. The lead engineer finds a second problem in how a plan reads PR descriptions. The owner gets one
   question that names both problems and shows redesign, drop and accept. They comment
   `/run-next 1 drop`. The engineer takes that part out of the plan and the spec, and the owner
   approves the spec and then the plan.
2. The owner wants the other fixes done while they think. They comment `/run-next 1 others first`.
   The engineer fixes the other findings, leaves that part as it was, and the question stays open.

## Assumptions

- The lead engineer judges whether two problems are in the same part. Matching names is not enough.
- Two new findings in the same part in one challenge are a second problem.
- After a redesign or a drop, the next problem there is a first problem again. After an accept, a
  further problem there is again a second problem.
- The lead engineer writes the options of a part question, so no second reader challenges them.
  This costs no extra run.

## Acceptance criteria

- **AC1** The plan challenge says for each new finding whether it is a second problem, naming the
  part and the earlier finding, and a challenge that does not say does not finish. Whether two
  problems share a part is a judgement of the AI, not testable by a scenario. (issue #291; owner,
  2026-12-29)
- **AC2** On a second problem the owner gets one part question after the challenge and before the
  engineer changes that part, also in a run by hand and also at the limit on rounds: it names both
  problems and offers redesign, drop and accept with the four points of each, the harm line for
  accept, and a recommendation. A challenge whose question lacks any of these does not finish.
  (issue #291, done when 2)
- **AC3** An approver's `/run-next` or `/revise-plan` that answers a part question always runs the
  plan step that applies it, and at the limit on rounds it allows one more challenge. (issue #291;
  failure case)
- **AC4** While its question is open the second problem needs no answer from the engineer, who
  cannot dispute it or propose it as a risk; no plan approval counts and the tests do not start. An
  approver can answer "others first", and the engineer then answers the other findings. (owner, 2026-12-30; amends spec 046 AC4 and AC5)
- **AC5** An answer from anyone else changes nothing and gets one reply that says why, and an
  approver's answer that names no option or two options changes nothing and gets the same question
  again. (failure case)
- **AC6** On "redesign" the engineer replaces the design of that part, and the revised plan says
  what the new design replaces. (issue #291)
- **AC7** On "accept" the second problem is an accepted risk from that answer alone, listed with its
  harm line like any other, and the first one is fixed as agreed. (issue #291; amends spec 071 AC6
  and AC8)
- **AC8** Accept is not offered for a problem marked as about security, and when it is marked after
  the question was asked, "accept" is refused and the question is asked again without it. (spec 071
  AC4)
- **AC9** On "drop" the change no longer does that thing: the plan step also changes the spec, its
  proof table and its product page, with no edit by the owner, and the spec approval no longer
  counts even when no criterion changed. The owner is asked to approve the spec, then the plan.
  (owner, 2026-12-30)
- **AC10** An approver's `/dismiss <id>` on the second problem, or the lead engineer marking it
  fixed, withdraws the question, and no other command closes the problem while the question is
  open. (spec 071 AC7; edge case)
- **AC11** When the plan step cannot make the change the answer asks for, it changes neither plan
  nor spec, keeps the question open and says what it needs from the owner. (failure case)

## Decisions

- Owner, 2026-12-29: the lead engineer judges "same part"; the four points apply to plan choices; a
  dropped case means the spec is edited and approved again.
- Owner, 2026-12-30: on a second problem the owner chooses, case by case, whether the other findings
  are fixed first; "drop" changes the spec; the trial with sample inputs is left out.
- Issue #291 is now three specs, to keep each at 12 criteria or fewer.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Challenge a plan where a new finding is in the part of an earlier one; then leave the statement out | "P2 is a second problem in <part>, after P1."; without it "The plan challenge does not say whether P2 is a second problem." and the step is not finished |
| AC2 | Let P2 be a second problem in the third challenge | Question 1 names P1 and P2 and shows three options, each with four points, before any stop for the limit |
| AC3 | Comment `/run-next 1 redesign` after a plan run already answered the challenge | The plan step runs |
| AC4 | Answer "others first" with P2 and P3 open, then comment `/approve-plan` | P3 is answered, P2 is not; "This approval does not count while the question on P2 is open." |
| AC5 | Someone who is not an approver answers; then an approver answers "maybe" | One reply that says the answer is ignored and why; the same question under the same number |
| AC6 | Answer "redesign" | The revised plan says what the new design replaces |
| AC7 | Answer "accept" | P2 is listed under "Accepted risks" and is not asked about again at approval |
| AC8 | Mark P2 as about security after the question, then answer "accept" | "P2 is about security and cannot be accepted." and the question with two options |
| AC9 | Answer "drop" for a part no criterion names | The plan and spec lose it, and the PR asks for `/approve-spec`, then `/approve-plan` |
| AC10 | Comment `/dismiss P2` while the question is open | P2 is dismissed and the question is struck out |
| AC11 | Answer "drop" for the only thing the spec does | "Dropping this leaves nothing to build. Close the PR, or answer redesign or accept." |
