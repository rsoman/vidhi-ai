# 068: A plan approval holds, and every plan stop has a way out

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #287)
- **Technical plan:** `docs/plans/068-an-approval-holds-and-every-plan-stop-has-a-way-out.md`
  (written by the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #287 and the owner's answers of 2026-12-29. Amends spec 002 AC21, spec 006 AC8,
  spec 012 AC9 and AC14, and spec 043 AC4.

## Goal

The owner approves a plan once and is asked again only when its text changes, and every stop on the
way to the tests says which comment moves the work on.

## Out of scope

- The spec approval. It already stands while no criterion changes (spec 056 AC1 and AC2), and that
  stays as it is.
- The design approval.
- Recording a harm as an accepted risk, and options with their impacts (#291).
- Plainer wording of the team's messages (#292).
- Catching a broken test inside the tests step (#295).

## Journeys

1. The owner approves a plan. The tests step pushes tests and fails. The owner comments `/run-next`
   and the tests step runs again.
2. A small plan finding is one the owner accepts. They comment `/dismiss P12: a late figure is fine`
   and the plan is ready to approve.
3. The plan is at its round limit. The owner comments `/fix` with a line of advice, and one more
   round runs with that advice.
4. The engineer finds, while writing tests, that the plan is wrong. The team stops and offers
   `/revise-plan` or `/run-next`.

## Assumptions

- The plan's text is changed when any character of a plan file of the PR is different.
- A plan changed and then changed back to the approved text counts as approved again.
- A round already run before this feature does not earn a further run for a `/fix` posted before it.
- `/fix` posted well before any limit is reached is not saved for later.
- The limits on rounds stay as they are.

## Acceptance criteria

- **AC1** A plan approval the owner gave still counts, so the tests step runs with no new plan
  challenge and no new `/approve-plan`, as long as the plan's text is unchanged, whatever else was
  pushed to the PR and however later runs ended. (issue #287; amends spec 012 AC9 and spec 043 AC4)
- **AC2** When the plan's text differs from the text the owner approved, the approval does not
  count, and the message says that the plan changed since the approval and what to do. (issue #287,
  failure case)
- **AC3** An approval the harness has accepted is never later answered as not counting. (issue
  #287)
- **AC4** An approver's `/dismiss <id>`, with or without a reason, closes a plan finding that is not
  closed, and it stays closed when a plan challenge running at that moment does not finish. (issue
  #287; owner, 2026-12-29: the reason is optional; amends spec 006 AC8 for plan findings only)
- **AC5** Each stop and each refusal before the tests names every comment that moves the work on,
  with `/dismiss <id>` for each open plan finding. (issue #287)
- **AC6** When an approver's `/revise-plan` is about an approved plan, one reply says that the
  engineer revises it, and that only a changed text is challenged and approved again. (issue #287)
- **AC7** At a round limit, each `/fix` allows one more run that starts after the comment, so a
  `/fix` posted while a step runs still buys its run, and two posted before that run buy one.
  (issue #287; owner, 2026-12-29; amends spec 002 AC21)
- **AC8** The lines an approver writes below `/fix` reach the next team step that runs, once. (issue
  #287; the walkthrough and bringing the PR up to date do not count as that step)
- **AC9** When a `/fix` starts nothing now, one reply says why and what to do, also when the
  pipeline is off. (issue #287, failure case)
- **AC10** When the stop says that a criterion changed after the spec approval, it also says that
  the approved plan stays and that `/revise-plan` changes it. (issue #287)
- **AC11** While the tests step writes the tests of a plan that needs the owner's approval, a change
  to the plan is refused before it reaches the PR. (issue #287; owner, 2026-12-29: only the owner
  reopens a plan; amends spec 012 AC14 for the tests step)
- **AC12** When the engineer finds during the tests step that the plan is wrong, the step ends as
  not finished and the message gives the reason, `/revise-plan` to change the plan and `/run-next`
  to go on with the approved one. (owner, 2026-12-29, edge case)

## Decisions

- Owner, 2026-12-29: (1) the spec comes first; (2) each `/fix` buys one run that starts after it;
  (3) the tests step stops instead of changing an approved plan; (4) the spec approval stays tied to
  the criteria; (5) the reason for `/dismiss` is optional.
- The spec touches two capability pages, Build and Review and findings, and stays whole: it has one
  goal, the fewer commands to reach the tests, and the second page changes only in who can be
  dismissed and how `/fix` counts.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Approve a plan; the tests step pushes and ends as failed; comment `/run-next` | The tests step runs; no plan challenge and no request for `/approve-plan` |
| AC2 | Approve a plan, then push a change to one line of it | "The plan changed since you approved it." with the next action: the challenge runs, then `/approve-plan` |
| AC3 | Approve a plan, push code, then let any step run | No "This approval does not count" reply |
| AC4 | `/dismiss P1` on an open finding, then on one the engineer accepted, then while a challenge that fails is running | "P1: open, now dismissed." and the same for the accepted one; P1 stays dismissed |
| AC5 | Reach the round limit with P1 open; then comment `/approve-plan` | Both messages hold "Comment `/dismiss P1` to close it." and the round limit one also `/fix` and `/revise-plan` |
| AC6 | `/revise-plan` with a question on an approved plan | "Your `/revise-plan` reopens the approved plan. The engineer revises it. If the text changes, the lead engineer reads it again and you approve again. If the text stays the same, your approval stands." |
| AC7 | At the plan round limit after a `/revise-plan` round, comment `/fix`; then repeat with the `/fix` posted while the round runs; then two `/fix` together | One more run each time, and one only for the two |
| AC8 | `/fix` with "keep the old name" below it at the plan limit | The next plan run uses the line, the run after it does not |
| AC9 | `/fix` while a dispute waits; then with the pipeline off | "`/fix` started nothing." followed by the reason and the comment that moves on |
| AC10 | Change a criterion after the spec and plan approvals | The stop also says "The approved plan stays. Comment `/revise-plan` if it has to change." |
| AC11 | The tests step pushes a change to the approved plan | The push is refused and the plan on the PR is unchanged |
| AC12 | The engineer reports that a promise in the plan cannot be tested as written | The step is not finished; the message holds the reason, `/revise-plan` and `/run-next`; `/revise-plan` then starts the plan step |
