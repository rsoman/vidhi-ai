# 083: The build follows the plan, and blocking findings are counted

- **Status:** approved (owner, 1 Jan 2027)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 3 of 3)
- **Technical plan:** `docs/plans/083-the-build-follows-the-plan-and-blocking-findings-are-counted.md`
  (written by the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. Changes
  spec 012 AC14, spec 043 AC9 and its "Out of scope" line on revising after the tests, spec 068
  AC10, and for a revised plan only spec 002 AC12 and AC21. Adds to spec 067.

## Goal

Building follows the approved plan without designing anything, and the owner can see how often a
review still finds something that blocks, to decide later whether a review is still needed.

## Words this spec adds

- **Building:** the steps that change code after the tests are written: the build itself, each fix
  round and the step that answers review findings.
- **Gap:** something the spec and the approved plan leave open, where the answer would change what
  a part does or passes on, what is stored, what the owner sees, risks or pays, or would add
  something the project then depends on.
- **Detail:** anything else the plan leaves open, such as a local name, how the inside of one part
  is laid out, or the exact words of a message that the spec does not give.
- **Blocking finding:** a finding marked blocking, by the review or by the owner.
- **Review:** the spec review, the plan challenge, the test review, the bug check, the code review
  and QA.
- **Clean ticket:** a ticket whose code was reviewed and whose reviews raised no blocking finding
  that counts.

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
3. The answer drops a feature. The spec is changed and approved again, then the plan.
4. On any ticket the owner reads how many blocking findings each review raised.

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
  changed, and waits for `/approve-plan` again. While it waits, no build or fix step runs, and a
  pull request marked ready goes back to draft so it cannot be merged half revised. (owner, 1 Jan
  2027; changes spec 043 AC9)
- **AC5** A revised plan names each written test it changes or removes. Approving the plan allows
  exactly those changes, with no `/allow-test-change`, and they are reviewed again before the build
  goes on. Any other change to a reviewed test still needs the owner. A plan revised with no change
  to its text keeps its approval and the build goes on. (owner, 1 Jan 2027; edge case)
- **AC6** When the answer changes what the spec promises, the spec is changed in the same pull
  request, the owner approves the spec again and then the plan, and tests and code are brought in
  line, removing what was dropped. (owner, 1 Jan 2027; edge case)
- **AC7** A change whose plan the owner never approves stops on a gap in the same way. No plan
  approval is asked after its plan is revised, and its plan and spec are protected as AC3 says. A
  changed spec still needs the owner's approval, and a reviewed test still needs
  `/allow-test-change`, since no approval named it. (owner, 1 Jan 2027; edge case)
- **AC8** A stop for a gap uses up no round. After a revised plan, the first plan challenge, test
  review, build and review that apply it use up none either; later rounds count as before.
  (owner, 1 Jan 2027; edge case)
- **AC9** When the owner answers `/run-next` to a reported gap, the plan is not changed: the builder
  decides, and names what it chose in the pull request. The report says this is what `/run-next`
  does. A gap that needs a new technology or a costly choice the owner must make still stops, and its
  report does not offer `/run-next`. A
  reply from anyone who is not an approver changes nothing. (edge case; permission)
- **AC10** Work run by hand with Claude follows AC1 to AC9 as far as it applies: it stops, asks in
  the same form, and changes an approved plan only after the owner agrees. Not testable by a
  scenario: it is wording in the project's rules. (issue #361, all steps, line 3)
- **AC11** The ticket's status comment shows, beside its totals, the blocking findings each review
  has raised, over all its rounds. A review that ran and raised none shows 0; one that has not run
  is not listed. (issue #361, all steps, line 4; edge case)
- **AC12** A blocking finding that the owner dismisses is not counted, and is shown as a separate
  number of dismissed findings. A finding accepted as a risk counts, however it was accepted, as
  does one that was fixed or put off. (owner, 1 Jan 2027; edge cases)
- **AC13** The weekly metrics file and the export give the same counts for each merged pull
  request, and say whether its ticket, all its pull requests together, was clean. (issue #361, all
  steps, line 4)
- **AC14** A ticket whose code was not reviewed, or whose findings cannot be read, is marked unknown
  and never clean. (failure case)
- **AC15** A pull request built before this release is shown with the counts its findings allow,
  and one already approved needs no new approval. (edge case)

## Decisions

- Owner, 1 Jan 2027: the builder stops only for a gap, not for details.
- Owner, 1 Jan 2027: after a stop the plan is revised through `/revise-plan` and approved again.
- Owner, 1 Jan 2027: a dismissed finding does not count, and is still shown.
- Owner, 1 Jan 2027: approving a revised plan allows the test changes it names.
- Owner, 1 Jan 2027: an answer may change the spec, which is then approved again before the plan.
- Owner, 1 Jan 2027: small changes stop on a gap too, and need no approval.
- Owner, 1 Jan 2027: gap stops and the rounds after a revised plan are outside the round limits.
- Proposed with this spec, for the owner to confirm at this gate: the exact words of a message the
  spec does not give are a detail; `/run-next` means "decide it yourself"; a pull request goes back
  to draft while its plan is revised; the counts are in the status comment and the weekly file; a
  clean ticket needs a code review; counting tickets in a row is left to the owner.
- 15 criteria, more than the usual 12: AC1 to AC10 are one path from a gap back to building, and
  AC11 to AC15 one count.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A reader takes a plan with no word on a failed save, and one with no name for a local value | The build stops for the first and goes on for the second |
| AC2 | Let the build report a gap | "Your turn." with the answer needed, where the work is, the example and the choices, ending "Comment `/revise-plan` with your answer, or `/run-next` to let the builder decide." No review starts |
| AC3 | Change a line of the approved plan during the build and push | "The push is refused: building cannot change the spec or the approved plan. Report the gap instead." |
| AC4 | Comment `/revise-plan` with an answer after the tests are written, on a ready pull request | It goes back to draft, the plan step runs, and then "comment `/approve-plan`". A build started before that says a revision is waiting |
| AC5 | Approve a revision that names one test to change | That test changes with no `/allow-test-change` and is reviewed again; a change to another test fails the test guard |
| AC6 | Answer a gap with "drop the export" | The spec changes, "comment `/approve-spec`" comes first, then `/approve-plan`, and the export and its test are removed |
| AC7 | Report a gap on a change marked "Plan review: not needed" | The same question; after `/revise-plan` the build goes on with no approval asked |
| AC8 | Report a gap on a ticket with one fix round left | The round is still left after the answer |
| AC9 | Comment `/run-next` on a reported gap | The build goes on, the plan is unchanged, and the pull request says what was chosen. From a team member the comment is ignored with the reason |
| AC10 | A reader opens the rules that hand-run work reads | They say to stop on a gap and ask in this form |
| AC11 | A ticket with 2 blocking plan challenge findings, 1 blocking code review finding and a test review with none | "Blocking findings: plan challenge 2, test review 0, code review 1." |
| AC12 | `/dismiss` one plan finding; accept another as a risk | The dismissed one leaves the count and shows as "Dismissed: 1."; the accepted risk still counts |
| AC13 | Merge a ticket with two pull requests, one with a blocking finding | Neither is marked clean |
| AC14 | Merge a ticket with no code review | Marked unknown |
| AC15 | Upgrade with a built pull request | Its counts appear at the next run, with no new approval |
