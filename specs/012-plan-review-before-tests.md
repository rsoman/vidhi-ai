# 012: The owner reviews the implementation plan before tests are written

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari adopts the harness)
- **Technical plan:** `docs/plans/012-plan-review-before-tests.md` (written after the ACs are approved)
- **Source:** issue #38, spec 002 AC8, AC9 and AC14, the owner's request of 2026-12-15.

## Goal

Before any test or code is written, the owner reads how the feature will be built, asks questions,
and approves the plan. Changing direction is cheapest at that point. Once the plan is approved, the
review checks that the code follows it, so the approval means something.

## Who it is for

- **The owner**, who wants to understand and steer the implementation, and to learn from it, before
  it happens.
- **The engineer**, who gets a clear, approved target, and **the lead engineer**, who reviews the
  code against it.

## Out of scope

- A new team role. The engineer already writes the technical plan today, as the first part of the
  test step (spec 002 AC9). This spec gives the plan its own step and gate; it does not add an
  architect (see Decisions).
- Architecture decisions. A plan that needs a new decision record still stops for the owner, as
  today (spec 002 AC9).
- Plans for bug fixes. A bug is reproduced by a failing test first (spec 002 AC26).

## Journeys

1. **Plan.** After the ACs are approved, and the design for a screen change, the engineer writes the
   plan and stops. The plan says what the spec does not: the parts of the system it changes, new
   types and functions, the tests it will write for each AC, the risks, and the options it rejected
   and why.
2. **Ask and revise.** The owner comments on the plan with questions or changes. The engineer
   answers each one and revises the plan, as many rounds as the owner wants.
3. **Approve.** The owner comments `/approve-plan`. Only then does the test step start.
4. **Skip when small.** For a spec the owner marked as not needing a plan review, the engineer still
   writes the plan, and the test step goes on without stopping.
5. **Stay on plan.** When the code goes a different way from the approved plan, the review raises it
   as a finding, so the owner decides whether the change stands.

## Assumptions

- The plan stays short and in the engineer's voice. It is the plan the engineer already writes
  today, moved earlier and made reviewable, not a second document.
- Every gate costs owner time (ADR 0002). With spec, design and plan, a screen change has three
  approvals before code. The skip in AC11 is the release valve.

## Acceptance criteria

Sources: issue #38, spec 002 AC8, AC9 and AC14, the owner's request of 2026-12-15. Questions for the
owner are marked **Owner decision** with the recommended answer written into the AC.

### The plan step

- **AC1** **Owner decision.** Planning is its own step, done by the engineer who will build it. It
  starts only after an approver has approved the ACs and, for a spec that changes screens, the
  design. Before that it refuses and says what is missing. (issue #38, spec 002 AC8)
- **AC2** The plan covers what the spec leaves open: the parts of the system that change and why,
  new or changed types, functions and data, the tests planned for each AC, the risks, and the
  options rejected with the reason for each. It does not restate the spec. (issue #38)
- **AC3** Every AC appears in the plan's test list with at least one planned test. An AC with none is
  named as missing before the plan is shown to the owner. (issue #38, spec 002 AC9)
- **AC4** The plan step writes no tests and no code. (issue #38: review before it happens)
- **AC5** A plan that needs a new architecture decision stops and asks the owner, as today. (spec
  002 AC9)

### Questions and approval

- **AC6** The owner can comment on the plan as many times as they want. The engineer answers every
  question in a reply and revises the plan where the answer changes it, saying what changed. (issue
  #38: "ask question before it happens")
- **AC7** For a spec that needs a plan review, the test step refuses until an approver has commented
  `/approve-plan`, and the refusal says so. (issue #38)
- **AC8** `/approve-plan` from anyone who is not an approver, from the team's identity, or written by
  Claude in an approver's session does not count, and the refusal names it as ignored. (spec 001
  AC13, spec 002 AC24)
- **AC9** An approval counts for the latest plan before it. A plan revised after an approval needs a
  new approval before the tests start. (edge case: the engineer must not build a plan the owner
  never saw)
- **AC10** `/approve-plan` posted before any plan exists counts for nothing and gets a reply saying
  why. (edge case)

### Skipping the review

- **AC11** **Owner decision.** Every spec states whether it needs a plan review. The product owner
  fills it in, "needed" unless the change is small, and the owner approves it with the ACs. For a
  spec marked "not needed", the plan is still written, and the tests start without waiting for
  `/approve-plan`. (issue #38: small changes can skip)
- **AC12** A spec that does not state it is treated as needing a plan review. (edge case: when in
  doubt, the owner sees the plan)

### After approval

- **AC13** The review compares the code with the approved plan. A difference the PR does not explain
  is a finding that cites the plan, and it goes through the findings loop like any other. (issue
  #38: drift; spec 002 AC14)
- **AC14** When the engineer finds during the build that the plan must change, it updates the plan in
  the same PR and says why in the PR. The review then checks the code against the updated plan and
  raises the change for the owner. (edge case)
- **AC15** The plan's approval is recorded on the PR, and the walkthrough points to the approved
  plan, so later readers can see what was agreed. (spec 002 AC23)

## Decisions

- **Owner decision needed on AC1: who writes the plan.** Options: (a) the engineer, as today, moved
  into its own step (recommended, written in); (b) a new architect role; (c) the lead engineer. (a):
  the engineer already writes plans and is the one who must follow them, so nothing is handed over
  and no new role, rules or guard areas are needed. (b) adds a role with its own rules, and a
  handoff where the builder may not agree with the plan. (c) would make the lead engineer review
  code against their own plan, which weakens the independent review.
- **Owner decision needed on AC11: how a spec skips the plan review.** Options: (a) a line in the
  spec, approved with the ACs, "needed" unless small (recommended, written in, same pattern as the
  "changes screens" line in spec 009); (b) a project setting that turns plan review on or off for
  every spec; (c) no skip. (a) lets you choose per feature at the moment you already decide.
- Order of gates with spec 009: ACs, then design (screen changes only), then plan, then tests. The
  pipeline on GitHub (spec 011, draft) stops at each of them.
