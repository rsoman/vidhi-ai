# 071: A harmless plan problem can be accepted as a risk

- **Status:** approved (owner); built (issue #291)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #291)
- **Technical plan:** `docs/plans/071-a-harmless-problem-can-be-accepted-as-a-risk.md` (written by
  the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #291 and the owner's answers of 2026-12-29. Amends spec 046 AC4 and AC7, spec
  055 AC1 and spec 068 AC4.

## Goal

The owner stops paying for plan changes about cases that do not matter, and no fix of the plan
brings an avoidable new problem with it.

## Words this spec adds

- **Proposed risk:** a plan finding that the engineer says is real but not worth handling, waiting
  for an approver.
- **Accepted risk:** a proposed risk that an approver accepted. The team does nothing about it. A
  finding that the engineer only agreed to fix is something else, though the findings record calls
  it "accepted" today.
- **Harm line:** one line that says what goes wrong for whom if the case is not handled.
- **Risk list:** the harness's comment that shows every proposed risk with its harm line.

## Out of scope

- Stopping for the owner on a second problem in the same part, options that show what each choice
  gives and costs, and the spec following a changed choice. These are the second spec of issue #291.
- Accepted risks for findings on specs, tests and built code. Built code bugs are still all fixed.
- Taking back an accepted risk. As for any settled finding, the owner opens a new issue.
- The plan challenge's limit on rounds. A finding still waiting for the engineer at the limit stops
  the work as today.

## Journeys

1. The lead engineer finds a rare case in a plan. The engineer says it is real but not worth
   handling, with the harm in one line. The owner reads it with the request to approve the plan and
   comments `/approve-plan`. The plan is approved with one accepted risk.
2. The owner reads a proposed risk and wants it handled. They comment `/uphold P8`, and the engineer
   revises the plan.
3. The engineer revises a plan after two findings. Before pushing, it tries other forms of each
   finding's example on the revised plan, finds one that still fails, and corrects the plan first.

## Assumptions

- A harm line is at most 150 characters.
- A case is the same as an accepted one when it is the input or order of events in that finding.
  A wider or different case is a new problem.
- A proposed risk costs no extra team run.

## Acceptance criteria

- **AC1** The engineer can answer a plan finding that is open, or that it agreed to fix, as a
  proposed risk with a harm line; the answer is refused, with the reason, for a harm line that is
  empty, longer than 150 characters or more than one line, and for a finding that is not about the
  plan, is marked as about security or was upheld. (issue #291; owner, 2026-12-29: a security
  finding is never accepted as a risk)
- **AC2** The plan lists every proposed and accepted risk under "Accepted risks" with its finding
  and its harm line, and a plan step that leaves one out or words the harm line differently does
  not finish and names it. (issue #291)
- **AC3** The next plan challenge says for each proposed risk whether it agrees with the harm line,
  and when it does not, what the worse harm is. (owner, 2026-12-29: the reviewer challenges before
  the owner chooses)
- **AC4** The plan challenge marks every plan finding about security, also one already proposed as
  a risk, and a marked finding is no longer proposed and has to be handled. (owner, 2026-12-29,
  failure case)
- **AC5** A proposed risk does not hold back the request to approve the plan and is not a finding
  the engineer still has to answer; before that request, also in a run by hand, the harness posts
  the risk list, with the lead engineer's view of each and the comments `/approve-plan` to accept
  them all and `/uphold <id>` to have one handled. (issue #291; owner, 2026-12-29)
- **AC6** An approver's `/approve-plan` accepts every proposed risk in the latest risk list posted
  before it, one reply names them, and while a proposed risk is not in that list the approval does
  not count and the reply says so, in place of any other reason why it does not count. (owner,
  2026-12-29; amends spec 046 AC7)
- **AC7** On a proposed risk, an approver's `/dismiss <id>` accepts it, and `/uphold <id>` has the
  plan revised to handle it, after which it cannot be proposed again and the changed plan needs a
  new approval. (issue #291; amends spec 068 AC4)
- **AC8** A proposed risk ends as an accepted risk only by an approver's comment: the team cannot
  close it, except that the lead engineer marks it fixed when the revised plan can no longer meet
  the case, and `/approve-plan`, `/dismiss` or `/uphold` from anyone else changes nothing and gets
  one reply that says why. (issue #291, done when 1; failure case)
- **AC9** An accepted risk counts as a closed finding, so the PR can be marked ready, and it stays
  accepted through later plan changes and approvals. (amends spec 055 AC1; edge case)
- **AC10** The plan challenge, test review, code review and QA are given the accepted risks and
  raise no finding for the same case, and still raise a wider case or a security problem. Not
  testable by a scenario: it is a judgement of the AI. (owner, 2026-12-29)
- **AC11** Before pushing a plan it changed to handle a finding, the engineer posts a self-check
  that says what else in the plan uses what changed and lists, for each such finding, the other
  forms of the example it tried and what happened, and fixes what fails first. (issue #291, what
  should happen 3; extends spec 048 AC1 to AC3)
- **AC12** A plan step that changed the plan to handle a finding with no self-check, or with one
  that leaves such a finding out, does not finish, and its message names what is missing. (spec 048
  AC4; failure case)

## Decisions

- Owner's answers of 2026-12-29: (1) issue #291 is split in two specs and this one comes first;
  (2) `/approve-plan` accepts the listed risks and `/uphold <id>` rejects one; (3) later reviews do
  not raise an accepted case again. A blocking finding can be accepted, a security finding never.
- An owner who approves without reading the list accepts the risks on it. The owner chose fewer
  comments knowing this.
- The self-check stays in this spec: both halves cut the same cost, the rounds a plan takes.
- Two capability pages (Build, and Review and findings), kept whole: the second changes only in how
  a plan finding can end.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Answer P1 with a harm line; then with none, with 151 characters, with two lines, for a review finding, for a security finding and for an upheld one | P1 is a proposed risk; each of the others is refused with "P1 cannot be proposed as a risk: " and the reason, such as "the harm line is longer than 150 characters", and P1 is unchanged |
| AC2 | Propose P1 and push a plan without it under "Accepted risks"; then with other words | "The plan does not list the risk P1 with its harm line. Add it under \"Accepted risks\"." and the step is not finished |
| AC3 | Challenge a plan with one honest and one understated harm line | The comment agrees with the first and gives the worse harm for the second |
| AC4 | Challenge a plan whose proposed risk P1 lets another user's data be read | P1 is marked as security and is open again; proposing it is refused |
| AC5 | Propose P1; the next challenge raises nothing new | A risk list with "P1: <harm line>", the lead engineer's view, `/approve-plan` and `/uphold P1`, then the request to approve the plan |
| AC6 | `/approve-plan` after the list; then propose P2 after the list was posted and comment `/approve-plan` before any new list | "Accepted as risks: P1." In the second case "This approval does not count: the risk P2 was not in the list you were shown. Read the new list and comment `/approve-plan`." and a new list with both |
| AC7 | `/dismiss P1` on one proposed risk; `/uphold P2` on another, then propose P2 again | "P1: proposed risk, now dismissed." and P1 is accepted; "P2: proposed risk, now upheld.", the plan step runs, the new proposal is refused and a new `/approve-plan` is asked for |
| AC8 | The team tries to close P1; someone who is not an approver comments `/uphold P1`; a revision removes the case of P2 | "Only an approver accepts a risk, with `/approve-plan` or `/dismiss P1`."; one reply saying the command is ignored and why; P2 is marked fixed |
| AC9 | Accept P1, finish a clean review and QA, then change another part of the plan and approve it | The PR is marked ready, and P1 is still accepted |
| AC10 | Read the instructions of the plan challenge, test review, code review and QA | They say to read the accepted risks, not to raise the same case, and to raise a wider or security one |
| AC11 | Revise a plan after a finding whose example is a quoted line | A comment listing the other forms tried, each with its result |
| AC12 | Revise for P1 and P2 and write a self-check for P1 only | "The self-check does not cover P2. Run the step again." and the step is not finished |
