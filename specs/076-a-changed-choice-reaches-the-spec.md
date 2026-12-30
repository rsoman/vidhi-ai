# 076: Choices show what they cost, and a changed choice reaches the spec

- **Status:** approved (owner); built (issue #291)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #291)
- **Technical plan:** `docs/plans/076-a-changed-choice-reaches-the-spec.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #291 and the owner's answers of 2026-12-29 and 2026-12-30. The third of three
  specs of that issue. Amends spec 043 and spec 068 AC10.

## Goal

The owner chooses knowing what each option gives and costs, and after changing their mind never
edits a spec by hand.

## Words this spec adds

- **Choice:** a question of the plan step that asks the owner to pick between two or more designs.
  A yes or no question and a question of fact are not choices.
- **Four points:** as in spec 075.

## Out of scope

- Questions of the other steps, and yes or no questions, which keep today's form.
- Changing a plan after the tests are written, which stays refused as today.
- A new QA review of a spec changed this way. The owner reads it when they approve it.

## Journeys

1. The plan step needs the owner to pick how results are stored. The owner sees two options, each
   with its four points, and the lead engineer's view of them, and answers.
2. After reading a plan the owner changes an earlier choice with `/revise-plan`. The plan and the
   spec both change, and the owner reads and approves the spec and then the plan.

## Assumptions

- Each challenge of a choice costs one extra team run.
- A choice is challenged also when the spec needs no plan review.

## Acceptance criteria

- **AC1** Every choice shows the four points of each option and a recommendation, and a plan step
  that asks one without them does not finish and names what is missing. (issue #291, done when 3)
- **AC2** Before the owner is asked, the lead engineer says for each option whether its four points
  hold and what is missing, and the owner sees that with the choice. (issue #291; owner, 2026-12-29)
- **AC3** When that challenge does not finish, the choice is not yet put to the owner, and the PR
  says so and how to run it again. (failure case)
- **AC4** The approaches in a plan show the four points, and the plan challenge says whether they
  hold, with no extra run. Whether they hold is a judgement of the AI, not testable by a scenario.
  (issue #291; owner, 2026-12-29)
- **AC5** A plan revised after `/revise-plan`, or after an approver's answer, says which criteria
  the change affects, or "none", and a plan step that does not say does not finish. (issue #291,
  done when 4)
- **AC6** When criteria are affected, the same plan step also changes the spec, its proof table and
  its product page, with no edit by the owner, and a step that names a criterion it did not change
  does not finish. (issue #291, done when 4)
- **AC7** A spec changed this way asks for the spec approval and then the plan approval again, and
  the earlier plan approval no longer counts. (spec 068 AC10)
- **AC8** A plan step changes the spec only for what an approver asked or answered, or for a
  dropped part, and names each criterion it changes; one that changes it for any other reason does
  not finish. (failure case)
- **AC9** When the plan step cannot change the spec as the choice needs, it changes neither plan nor
  spec and says what it needs from the owner. (failure case)

## Decisions

- Owner, 2026-12-29: the four points and the challenge apply to plan choices only, at one extra run
  each.
- Owner, 2026-12-30: the trial with sample inputs is left out.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Have the plan step ask a choice with no "what can go wrong" for option b | "Option b does not say what can go wrong. Run the step again." and the step is not finished |
| AC2 | Have the plan step ask a choice | The lead engineer's view of each option is shown with the question |
| AC3 | Let that challenge run out of turns | "The options were not challenged. Comment `/run-next` to try again." and no question |
| AC4 | Challenge a plan whose second approach leaves out what it adds | The challenge names the missing point |
| AC5 | `/revise-plan` and a run that says nothing about criteria | "The plan does not say which criteria the change affects. Run the step again." |
| AC6 | `/revise-plan` changing a choice that AC3 of the spec depends on | AC3 and its proof row are changed in the PR |
| AC7 | The same | The PR asks for `/approve-spec`, then `/approve-plan` |
| AC8 | Have a plan step edit a criterion that no approver asked about | "The plan step may only change plans, but it changed specs/NNN.md." |
| AC9 | `/revise-plan` asking for something the spec rules out of scope | "This needs the spec's scope changed, so nothing was changed." and what to do |
