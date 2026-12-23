# 055: Every finding is fixed before the merge

- **Status:** approved (owner, PR #202); built (issue #175)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #175)
- **Technical plan:** `docs/plans/055-every-finding-is-fixed-before-the-merge.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #175 and the owner's decision of 2026-12-23. Amends spec 002 AC17: the team no
  longer defers a finding by itself.

## Goal

A finished PR has no finding left for the owner to tidy up, small or blocking, and the owner does
nothing for that except decide what the team disputes.

## Words this spec adds

- **Closed finding:** one that is fixed, that the owner dismissed, or that the owner put off.
- **Put off:** the owner decided that a finding is fixed later, in an issue of its own.

## Out of scope

- How many findings a review may raise.
- Findings of the architecture review, which has its own way to become issues.

## Journeys

1. The review finds one blocking and two small problems. The engineer fixes all three, the next review
   confirms it, and the PR is finished without the owner.
2. A small finding is a large piece of work. The owner comments `/defer R5 after the release`. The
   harness creates the issue, and the PR goes on.

## Assumptions

- The limit of two fix rounds stays, for small findings too.

## Acceptance criteria

- **AC1** A PR is marked ready only when every finding on it is closed, blocking or not. (issue #175)
- **AC2** The engineer fixes accepted findings that do not block in the same fix round as the blocking
  ones. (owner, 2026-12-23)
- **AC3** A finding from the last review or QA round is answered and fixed like any other, also when it
  does not block. (issue #175; R5 on PR 168)
- **AC4** When the team tries to put off a finding, it stays open and the team is told that only the
  owner can. (owner, 2026-12-23)
- **AC5** An approver's `/defer <id>` puts a finding off: the harness creates an issue that says what is
  wrong and where, and one reply links it. (issue #175)
- **AC6** `/defer` that names no open finding, or comes from anyone else, changes nothing and gets one
  reply that says why. (failure case)
- **AC7** Each review and QA round says for every finding that is not closed whether it is fixed now,
  and the harness closes the fixed ones, also when the owner fixed them by hand. (issue #175; R2 on
  PR 168)
- **AC8** When the fix rounds are used up, the message to the owner names each finding that is left, with
  `/fix` to go on and `/defer <id>` to put it off. (failure case; spec 053 AC9)
- **AC9** An approver's comment whose first line is `/fix` counts also when there is text below it, and
  the engineer gets that text. (PR 192, where such a comment was ignored without a word)

## Decisions

- The owner decided on 2026-12-23 that a bug is a bug, small or blocking. Severity only sets the
  order when time is short.
- Risk: more findings to fix means more fix rounds and cost. The two rounds stay the limit, so the cost
  per PR has an upper bound and the owner decides about the rest.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A clean QA with one small finding still open | The PR is not marked ready, and the finding is worked on |
| AC2 | A review with one blocking and one small finding, both accepted | One fix round that closes both |
| AC3 | A last QA round that raises one small finding | The finding is answered, fixed and checked before the PR is finished |
| AC4 | The engineer moves a small finding to put off | "Only the owner can put a finding off, with `/defer R5`. Fix it or dispute it.", and it stays open |
| AC5 | `/defer R5 after the release` | An issue with the text and place of R5 and the reason, and the reply "R5 is put off: #<number>." |
| AC6 | `/defer R9` when there is none; `/defer R5` from someone else | One reply each with the reason, and no issue |
| AC7 | The owner fixes R2 by hand and asks for a review | The review says R2 is fixed, and it is closed |
| AC8 | Two fix rounds with R5 left | "R5: <what is wrong>" in the message, with `/fix` and `/defer R5` |
| AC9 | `/fix` with "R2: the plan change stands" on the next line | One more fix round runs, and its answer to R2 uses that sentence |
