# 083: The build follows the plan, and blocking findings are counted

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 3 of 3)
- **Technical plan:** `docs/plans/083-the-build-follows-the-plan-and-blocking-findings-are-counted.md`
  (written by the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. Changes
  spec 012 AC14 and spec 043 AC9, and adds to spec 067.

## Goal

Building follows the approved plan without designing anything, and the owner can see how often a
review still finds something that blocks, to decide later whether a review is still needed.

## Words this spec adds

- **Building:** the steps that change code after the tests are written: the build itself and each
  fix round.
- **Gap:** something the spec and the approved plan leave open, where the answer would change what
  a part does or passes on, what is stored, what the owner sees, risks or pays, or would add
  something the project then depends on.
- **Detail:** anything else the plan leaves open, such as a local name, how the inside of one part
  is laid out, or the exact words of a message that the spec does not give.
- **Blocking finding:** a finding that holds up an approval until it is closed.
- **Clean ticket:** a ticket whose reviews raised no blocking finding that counts.

## Out of scope

- Removing any review. The owner decides that later, from the counts.
- Gaps in a change that has no plan.
- Judging by itself whether a review is still needed, or counting tickets in a row.
- Counts for work that is only run by hand and never reaches a pull request.
- Changing what the tests step does when it finds the plan is wrong.

## Journeys

1. The build finds that the plan does not say what happens when a save fails. It stops and asks,
   with the choices and what it would pick.
2. The owner comments `/revise-plan` with the answer. The plan is revised, challenged and approved
   again, and the build goes on from what it had.
3. On any ticket the owner reads how many blocking findings each review raised.

## Assumptions

- The builder can tell a gap from a detail. When it takes a gap for a detail, the code review is
  the safety net.
- Each finding can be tied to the review that raised it.
- Not tried: a build that stops on a gap on a real repository.

## Acceptance criteria

- **AC1** While building, a gap is not filled: the step stops and reports it. A detail is decided by
  the builder, which stops for none. Not testable by a scenario: telling a gap from a detail is
  judgement. (issue #361, build line 1; owner, 1 Jan 2027)
- **AC2** The report can be answered by someone who has lost the thread: what is needed and the
  recommended answer first, then where the work is, the gap with an example, and the choices with
  what each gets and costs. The run counts as not finished, no review starts and the pull request
  is not marked ready. Work already done that does not depend on the gap is kept on the pull
  request. (issue #361, all steps, line 1; failure case)
- **AC3** Building cannot change the spec or the approved plan: a push that would is refused, and
  the builder reports the gap instead. (issue #361, build line 1; changes spec 012 AC14)
- **AC4** `/revise-plan` from an approver works once the tests are written and while building, on a
  pull request that is not merged. The plan is revised as before it was built, challenged when it
  changed, and waits for `/approve-plan` again. While it waits, no build or fix step runs. (owner,
  1 Jan 2027; changes spec 043 AC9)
- **AC5** When the revised plan changes what a written test expects, or adds a behaviour with no
  test, the tests are brought in line and reviewed again before the build goes on. Tests the change
  does not touch stay as they are. A plan revised with no change to its text keeps its approval and
  the build goes on. (edge case; spec 068 AC6)
- **AC6** When the owner answers `/run-next` to a reported gap, the plan is not changed: the builder
  decides, and names what it chose in the pull request. The report says this is what `/run-next`
  does. A reply from anyone who is not an approver changes nothing. (edge case; permission)
- **AC7** Work run by hand with Claude follows AC1 to AC6 as far as it applies: it stops, asks in
  the same form, and changes an approved plan only after the owner agrees. Not testable by a
  scenario: it is wording in the project's rules. (issue #361, all steps, line 3)
- **AC8** The ticket's status comment shows, beside its totals, the blocking findings each review
  has raised, over all its rounds: plan challenge, test review, bug check, code review and QA. A
  review that has not run is not shown as zero. (issue #361, all steps, line 4; edge case)
- **AC9** A blocking finding that the owner dismisses is not counted, and is shown as a separate
  number of dismissed findings. A finding the owner makes blocking counts, as does one that was
  fixed, put off or accepted as a risk. (owner, 1 Jan 2027; edge cases)
- **AC10** The weekly metrics file and the export give the same counts for each merged pull
  request, and say which tickets were clean. A ticket with no review, or whose findings cannot be
  read, is marked unknown and never clean. (issue #361, all steps, line 4; failure case)
- **AC11** A pull request that was built before this release is shown with the counts its findings
  allow, and one already approved needs no new approval. (edge case)

## Decisions

- Owner, 1 Jan 2027: the builder stops only for a gap, not for details.
- Owner, 1 Jan 2027: after a stop the plan is revised through `/revise-plan` and approved again.
- Owner, 1 Jan 2027: a dismissed finding does not count, and is still shown.
- Proposed with this spec, for the owner to confirm at this gate: the exact words of a message the
  spec does not give are a detail; `/run-next` means "decide it yourself"; tests are brought in line
  only where the revised plan touches them; the counts are in the status comment and the weekly
  file; counting tickets in a row is left to the owner.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A reader takes a plan with no word on a failed save, and one with no name for a local value | The build stops for the first and goes on for the second |
| AC2 | Let the build report a gap | "Your turn." with the answer needed, where the work is, the example and the choices, ending "Comment `/revise-plan` with your answer, or `/run-next` to let the builder decide." The pull request stays as it was marked, and no review starts |
| AC3 | Change a line of the approved plan during the build and push | "The push is refused: building cannot change the spec or the approved plan. Report the gap instead." |
| AC4 | Comment `/revise-plan` with an answer after the tests are written | The plan step runs, and then "comment `/approve-plan`". A build started before that says a revision is waiting |
| AC5 | Approve a revision that changes what one test expects | That test is brought in line and reviewed again before the build; the others are unchanged |
| AC6 | Comment `/run-next` on a reported gap | The build goes on, the plan is unchanged, and the pull request says what was chosen. From a team member the comment is ignored with the reason |
| AC7 | A reader opens the rules that hand-run work reads | They say to stop on a gap and ask in this form |
| AC8 | A ticket with 2 plan challenge findings and 1 code review finding, all blocking | "Blocking findings: plan challenge 2, code review 1." A review that did not run is not listed |
| AC9 | `/dismiss` one of the three | "Blocking findings: plan challenge 1, code review 1. Dismissed: 1." |
| AC10 | Merge a ticket with no blocking finding, and one with no review | The first is marked clean; the second is marked unknown |
| AC11 | Upgrade with a built pull request | Its counts appear at the next run, with no new approval |
