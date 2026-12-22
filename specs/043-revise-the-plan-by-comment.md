# 043: A comment on the plan starts its revision

- **Status:** approved (owner); built
- **Owner:** Claude-generated
- **Phase:** v0.3.0
- **Technical plan:** `docs/plans/043-revise-the-plan-by-comment.md` (written by the engineer after the ACs are approved)
- **Plan review:** not needed (one new command that follows the pattern of the others)
- **Source:** issue #38, spec 012 AC6, the owner's requests of 2026-12-22.

## Goal

With the pipeline on, the owner asks a question or requests a change to a plan in one comment, and
gets the answer without running anything on their computer.

## Out of scope

- Ordinary comments starting a run. It was offered and not taken: notes on a PR would use the
  owner's Claude allowance, and a late run could cancel an approval already given.
- Revising the plan by comment once the tests are written.
- Edited comments. Only a new comment starts anything.
- Any other step started by a comment.

## Journeys

1. The owner reads the plan on the PR.
2. They write a comment with `/revise-plan` on the first line and their questions or changes below.
3. The pipeline runs the plan step. The engineer answers, revises the plan and says what changed.
4. The pipeline stops again. The owner asks more the same way, or approves with `/approve-plan`.

## Assumptions

- Comments without the command are still read by the engineer at the next plan run, as today.
- The command works with the pipeline on. Without it the owner runs the plan step by hand, as
  today.

## Acceptance criteria

- **AC1** When an approver writes a new comment whose first line is exactly `/revise-plan`, on a PR
  the pipeline is running that has a finished plan and no tests yet, the pipeline runs the plan
  step. (owner, 2026-12-22)
- **AC2** The engineer replies to each question and change written below the command, revises the
  plan where the answer changes it, and says what changed. (spec 012 AC6)
- **AC3** While a `/revise-plan` request is unanswered, no `/approve-plan` counts and the tests do
  not start, and the refusal says that a revision is waiting. (spec 012 AC9)
- **AC4** After the revision, a spec that needs a plan review waits for a new `/approve-plan`.
  (spec 012 AC9)
- **AC5** Several `/revise-plan` comments waiting together are answered by one plan run. (owner's
  Claude allowance)
- **AC6** A plan run that does not finish leaves the request unanswered, so it is answered by the
  next plan run. (edge case)
- **AC7** `/revise-plan` from anyone who is not an approver, from the agent App, or written by
  Claude in an approver's session starts nothing, and one reply names it as ignored and why. (spec
  012 AC8)
- **AC8** `/revise-plan` before any plan is finished starts no extra run, and one reply says there
  is no plan to revise yet. (spec 012 AC10)
- **AC9** `/revise-plan` after the tests have run starts nothing, and one reply says the plan can
  no longer be revised this way. (spec 012 AC14)
- **AC10** No team role can post `/revise-plan`. (spec 012 AC8)
- **AC11** A plan run started by hand answers a waiting request the same way as one the pipeline
  started. (spec 011: a step run by hand counts the same)

## Decisions

- Owner, 2026-12-22: a command starts the revision (option A), not every comment.
- Projects get this with the next release, because the pipeline they run is the released one.
