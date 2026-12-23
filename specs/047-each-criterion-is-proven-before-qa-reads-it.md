# 047: Each criterion is proven before QA reads the spec

- **Status:** approved (owner, PR #186); built (issue #184)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #184)
- **Technical plan:** `docs/plans/047-each-criterion-is-proven-before-qa-reads-it.md` (written by
  the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #184 part 3; the owner's decisions of 2026-12-23. Extends spec 017 AC3 and spec
  018 AC1 to AC5; amends spec 037 AC9.

## Goal

The product owner finds the unclear criterion while writing it, so the owner approves a spec that
nobody has to guess about.

## Words this spec adds

- **Proof table:** the last section of a spec. For each criterion it says how a tester causes the
  case and what is then seen, with the exact text of any message.

## Out of scope

- Adding a proof table to specs that already exist.
- Judging by machine whether a proof is a good one. QA does that.

## Journeys

1. The product owner writes a criterion, then its row in the proof table. It cannot say what causes
   the case, so it rewrites the criterion.
2. A criterion relies on a term nobody has defined. The product owner asks the owner what it means,
   with a recommended answer.
3. The owner approves a little too early, while QA is still reading. The approval waits for the
   result instead of hiding it.

## Assumptions

- The owner may skip the proof table when reading a spec. The criteria stay the agreement; the
  table explains them.

## Acceptance criteria

- **AC1** Every new spec ends with a proof table that has one row per criterion: how a tester causes
  the case, and what is then seen. (issue #184 part 3)
- **AC2** When a criterion has the harness say something to the owner, its row gives the exact text,
  and that text says what failed and what the owner does next. (issue #184 part 3; spec 018 AC5)
- **AC3** The product owner defines each term a criterion relies on, in the spec or in the glossary,
  and a term it cannot define from the issue or the project's documents becomes a numbered question
  to the owner with a recommended answer. (issue #184 part 3; "clear refusal" in spec 044)
- **AC4** The spec check names every criterion with no row or an empty cell, and every row for a
  criterion the spec does not have, together with its other problems. (spec 017 AC10)
- **AC5** The spec check asks for no proof table in a spec that is already on the default branch,
  also when a PR edits it. (spec 017 AC12)
- **AC6** A criterion marked "Not testable by a scenario" has a row that says how a reader checks
  it. (spec 018 AC3)
- **AC7** QA raises a finding for a row that would not show its criterion, and for a term that is
  used and not defined. (extends spec 037 AC6)
- **AC8** The test review raises a finding for a row that no scenario covers. (extends spec 002
  AC11)
- **AC9** An `/approve-spec` posted before QA's review of the latest spec has finished counts only
  when that review leaves no finding open; otherwise one reply names each open finding and asks the
  owner to approve again. (amends spec 037 AC9; spec 044 was approved two minutes too early)

## Decisions

- Owner, 2026-12-23: prevent bugs instead of deciding which to leave.
- The table lives in the spec, not in the PR description, so the engineer writes the scenarios from
  it and it stays with the criteria.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the spec step on a ready issue | The new spec ends with a row for each criterion |
| AC2 | A criterion about a refusal | Its row holds the full sentence, with the next step |
| AC3 | An issue that says "a clear refusal" and nothing more | A question on the issue: what counts as one, with a recommended answer |
| AC4 | Leave AC2 out, leave a cell of AC3 empty, add a row for AC9 of 8 | Three lines: "AC2 has no row in the proof table.", "The row for AC3 has an empty cell.", "The proof table has a row for AC9, which is not in the spec.", each with its line and fix |
| AC5 | A PR that edits spec 012 | The check says nothing about a proof table |
| AC6 | A criterion about the wording of a guide | A row such as "Read the setup guide, step 3" |
| AC7 | A row that only repeats its criterion | A QA finding naming the row |
| AC8 | Tests with no scenario for the row of AC4 | A test review finding naming the row |
| AC9 | `/approve-spec` while QA is running; QA then finds Q1 | "Your approval came before QA's review finished, and Q1 is open. Approve again with `/approve-spec` once it is answered." With no finding, the plan starts |
