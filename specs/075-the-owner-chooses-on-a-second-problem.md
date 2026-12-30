# 075: On a second problem in one part, the owner chooses

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #291)
- **Technical plan:** `docs/plans/075-the-owner-chooses-on-a-second-problem.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #291 and the owner's answers of 2026-12-29 and 2026-12-30. The second spec of
  that issue; spec 071 is the first.

## Goal

The owner learns that one part of a plan keeps going wrong before more is spent on it, chooses with
the costs in front of them, and never edits a spec by hand after changing their mind.

## Words this spec adds

- **Part of a plan:** one thing the plan designs, such as how a PR description is read.
- **Second problem:** a new plan finding in a part that already has a finding the team agreed was
  right.
- **Part question:** the question the owner gets on a second problem: redesign, drop or accept.
- **Four points:** for one option, what you get, what it adds, what can go wrong, and when the
  recommendation would be wrong.

## Out of scope

- A second problem in built code, in a spec or in tests. Built code bugs are still all fixed.
- A short trial of a risky part with sample inputs, which the issue lists as worth weighing.
- Questions of the other steps, which keep today's form.

## Journeys

1. The lead engineer finds a second problem in how a plan reads PR descriptions. The owner gets one
   question that names both problems and shows redesign, drop and accept, each with its four
   points. They answer "drop". The engineer takes that part out of the plan and the spec, and the
   owner approves the spec and then the plan.
2. The owner wants the other fixes done while they think. They say so, the engineer fixes the other
   findings and leaves that part as it was, and the question stays open.
3. After reading a plan the owner changes an earlier choice with `/revise-plan`. The plan and the
   spec both change, and the owner only reads and approves.

## Assumptions

- The lead engineer judges whether two problems are in the same part. Matching names is not enough.
- The lead engineer writes the options of a part question, so no second reader challenges them.
- After a redesign the part is new: the next problem in it is a first problem again.
- Each challenge of options before a choice costs one extra team run.

## Acceptance criteria

- **AC1** The plan challenge says for each new finding whether it is a second problem, naming the
  part and the earlier finding, and a challenge that does not say does not finish. A finding the
  owner dismissed as wrong does not count as an earlier one. (issue #291; owner, 2026-12-29)
- **AC2** On a second problem, the owner gets one part question before the engineer changes that
  part, also in a run by hand: it names both problems and offers redesign, drop and accept with the
  four points of each and a recommendation. Accept is not offered for a security finding. (issue
  #291, done when 2; spec 071 AC4)
- **AC3** The owner can answer the part question, or ask for the other findings to be fixed first;
  then the engineer answers the others, the second problem stays unanswered and the question stays
  open. While it is open, the plan cannot be approved and the tests do not start. (owner,
  2026-12-30: the owner chooses for each case)
- **AC4** Only an approver's answer counts: an answer from anyone else changes nothing and gets one
  reply that says why, and an answer that names no option gets the question again, under the same
  number. (failure case)
- **AC5** On "redesign", the engineer replaces the design of that part and the revised plan says what
  the new design replaces; on "accept", the second problem becomes an accepted risk. (issue #291)
- **AC6** On "drop", the change no longer does that thing: the plan and the spec both lose it in the
  same PR with no edit by the owner, and the owner is asked to approve the spec and then the plan
  again. (owner, 2026-12-30)
- **AC7** Every choice the plan step puts to the owner shows the four points of each option and a
  recommendation, and a run that asks without them does not finish and names what is missing.
  (issue #291, done when 3)
- **AC8** Before the owner sees such a choice, the lead engineer says for each option whether its
  four points hold and what is missing, and the owner sees that with the choice. (issue #291; owner,
  2026-12-29)
- **AC9** The approaches in a plan show the four points, and the plan challenge says whether they
  hold, with no extra run. (issue #291; owner, 2026-12-29: four points apply to plan choices)
- **AC10** A plan revised for a changed choice says which criteria the change affects, or that it
  affects none, and a plan step that does not say does not finish. (issue #291, done when 4)
- **AC11** When criteria are affected, the spec is changed in the same PR with no edit by the owner,
  and both the spec approval and the plan approval are asked again. (issue #291, done when 4; spec
  068)
- **AC12** When the team cannot change the spec or cannot tell which option the owner chose, it
  changes neither plan nor spec, and says what it needs from the owner. (failure case)

## Decisions

- Owner, 2026-12-29: a second spec for issue #291; the lead engineer judges "same part"; the four
  points and the challenge apply to plan choices only, at one extra run each; a dropped case that
  changes a criterion means the spec is edited and approved again.
- Owner, 2026-12-30: on a second problem the owner chooses, case by case, whether the other findings
  are fixed first; "drop" changes the spec; the trial with sample inputs is left out.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Challenge a plan where a new finding is in the part of an earlier one; then leave the statement out | "P2 is a second problem in <part>, after P1."; without it "The plan challenge does not say whether P2 is a second problem." and the step is not finished |
| AC2 | Let P2 be a second problem; repeat with P2 about security | One numbered question naming P1 and P2 with three options, each with four points; for security, two options |
| AC3 | Answer "fix the others first" with P2 and P3 open | P3 is answered, P2 is not; the question is asked under the same number; `/approve-plan` gets "This approval does not count while the question on P2 is open." |
| AC4 | Someone who is not an approver answers; then an approver answers "maybe" | One reply that says the answer is ignored and why; the same question again |
| AC5 | Answer "redesign"; in another PR answer "accept" | The plan says what was replaced; P2 is listed under "Accepted risks" and needs no further change |
| AC6 | Answer "drop" | The plan and the spec no longer promise it, and the PR asks for `/approve-spec`, then `/approve-plan` |
| AC7 | Have the plan step ask a choice with no "what can go wrong" | "Option b does not say what can go wrong. Run the step again." and the step is not finished |
| AC8 | Have the plan step ask a choice | The lead engineer's view of each option is shown before the owner is asked to answer |
| AC9 | Challenge a plan whose second approach leaves out what it adds | The challenge names the missing point |
| AC10 | `/revise-plan` changing a choice, with a run that says nothing about criteria | "The plan does not say which criteria the changed choice affects. Run the step again." |
| AC11 | `/revise-plan` changing a choice that AC3 of the spec depends on | AC3 is changed in the PR, and the PR asks for `/approve-spec`, then `/approve-plan` |
| AC12 | Answer with two options at once | Nothing changes and the message asks which of the two the owner means |
