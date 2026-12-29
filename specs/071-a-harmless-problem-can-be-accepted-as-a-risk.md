# 071: A harmless plan problem can be accepted as a risk

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #291)
- **Technical plan:** `docs/plans/071-a-harmless-problem-can-be-accepted-as-a-risk.md` (written by
  the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #291 and the owner's answers of 2026-12-29. Amends spec 046 AC4, spec 055 AC1
  and spec 068 AC4 and AC5.

## Goal

The owner stops paying for plan changes about cases that do not matter, and no fix of the plan
brings an avoidable new problem with it.

## Words this spec adds

- **Proposed risk:** a plan finding that the engineer says is real but not worth handling, waiting
  for an approver.
- **Accepted risk:** a proposed risk that an approver accepted. The team does nothing about it.
- **Harm line:** one line that says what goes wrong for whom if the case is not handled.

## Out of scope

- Stopping for the owner on a second problem in the same part, options that show what each choice
  gives and costs, and the spec following a changed choice. These are the second spec of issue #291.
- Accepted risks for findings on specs, tests and built code. Built code bugs are still all fixed.
- The plan challenge's limit on rounds.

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

- **AC1** The engineer can answer an open or accepted plan finding as a proposed risk with a harm
  line; an empty, longer than 150 characters or more than one line harm line is refused, as is this
  answer for a finding that is not a plan finding, is about security or was upheld. (issue #291;
  owner, 2026-12-29: a security finding is never accepted as a risk)
- **AC2** The plan lists every proposed and accepted risk with its finding and harm line under
  "Accepted risks", and a plan step that leaves one out does not finish and names it. (issue #291)
- **AC3** The next plan challenge says for each proposed risk whether it agrees with the harm line,
  and when it does not, what the worse harm is. (owner, 2026-12-29: the reviewer challenges before
  the owner chooses)
- **AC4** A proposed risk does not hold back the request to approve the plan and does not count
  towards the plan challenge's round limit, and the request shows each one with its harm line, the
  lead engineer's view, and that `/approve-plan` accepts it and `/uphold <id>` has it handled.
  (issue #291; owner, 2026-12-29)
- **AC5** An approver's `/approve-plan` accepts every proposed risk the request showed, and one reply
  names them; a proposed risk the request did not show keeps the approval from counting. (owner,
  2026-12-29)
- **AC6** An approver's `/uphold <id>` on a proposed risk has the plan revised to handle it, it
  cannot be proposed as a risk again, and the changed plan needs a new approval. (issue #291)
- **AC7** A plan finding ends as an accepted risk only by an approver's comment: the team cannot
  close a proposed risk, and the same comments from anyone else change nothing and get one reply
  that says why. (issue #291, done when 1; failure case)
- **AC8** An accepted risk stays accepted through later plan changes while its harm line is the
  same; a changed or removed harm line makes it a proposed risk again. (owner, 2026-12-29, edge
  case)
- **AC9** The test review, code review and QA are given the accepted risks and raise no finding for
  the same case, and still raise a wider case or a security problem. Not testable by a scenario: it
  is a judgement of the AI. (owner, 2026-12-29)
- **AC10** Before pushing a revised plan, the engineer posts a self-check that lists, for each
  finding it fixed, the other forms of the example it tried on the revised plan and what happened,
  and fixes what fails first. (issue #291, what should happen 3; extends spec 048 AC1 to AC3)
- **AC11** A plan step that revised the plan with no self-check, or with one that leaves out a
  finding it fixed, does not finish, and its message names what is missing. (spec 048 AC4; failure
  case)

## Decisions

- Owner's answers of 2026-12-29: (1) issue #291 is split in two specs and this one comes first;
  (2) `/approve-plan` accepts the listed risks and `/uphold <id>` rejects one; (3) later reviews do
  not raise an accepted case again. A blocking finding can be accepted, a security finding never.
- An owner who approves without reading the list accepts the risks on it. The owner chose fewer
  comments knowing this.
- Two capability pages (Build, and Review and findings), kept whole: the second changes only in how
  a plan finding can end.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Answer P1 with a harm line; then with none, with 151 characters, with two lines, for a review finding, for a security finding and for an upheld one | P1 is a proposed risk; each of the others is refused with the reason and P1 is unchanged |
| AC2 | Propose P1 and push a plan without it in "Accepted risks" | "The plan does not list the risk P1. Add it under \"Accepted risks\" with its harm line." and the step is not finished |
| AC3 | Challenge a plan with one honest and one understated harm line | The comment agrees with the first and gives the worse harm for the second |
| AC4 | Propose P1 at the round limit with no other finding open | The request to approve, with "P1: <harm line>", the lead engineer's view, `/approve-plan` and `/uphold P1`; no round limit stop |
| AC5 | `/approve-plan`; then a risk proposed after the request was posted | "Accepted as risks: P1."; in the second case the approval does not count and a new request lists both |
| AC6 | `/uphold P1`, then propose P1 again | The plan step runs; the proposal is refused; after the revision a new `/approve-plan` is asked for |
| AC7 | The team closes a proposed P1; someone who is not an approver comments `/uphold P1` | Both are refused, the second with one reply, and P1 is still proposed |
| AC8 | Change another part of an approved plan; then change P1's harm line | P1 stays accepted; then it is listed again in the request to approve |
| AC9 | Read the instructions of the test review, code review and QA | They say to read the accepted risks, not to raise the same case, and to raise a wider or security one |
| AC10 | Revise a plan after a finding whose example is a quoted line | A comment listing the other forms tried, each with its result |
| AC11 | Revise for P1 and P2 and write a self-check for P1 only | "The self-check does not cover P2. Run the step again." and the step is not finished |
