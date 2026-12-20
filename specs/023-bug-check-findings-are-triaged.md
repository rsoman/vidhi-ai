# 023: Findings from every bug check are triaged

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs)
- **Technical plan:** `docs/plans/023-bug-check-findings-are-triaged.md` (drafted with this spec at
  the owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #92; the independent audit, Pass 1 C4; the 18 Dec progress review, which
  confirmed it by reading and rated it High.

## Goal

On a bug's PR, the lead engineer's check of the failing test (the bug check) can report findings
more than once. Each time, the engineer answers them in triage and the pipeline goes on by itself.
Today the second round of bug-check findings is taken as already triaged, so the pipeline stops at
a gate that only the owner can clear, with nothing for the owner to decide.

## Who it is for

- **The owner**, who runs a bug through the pipeline (spec 002 AC26, spec 011) and should only be
  stopped for a real decision.

## Out of scope

- How many bug-check rounds are allowed. The round cap stays as it is.
- Feature PRs, whose test review already works this way.

## Journeys

1. **Two bug-check rounds.** The bug check reports a finding. The engineer triages it and changes
   the test. The bug check runs again and reports a new finding. The pipeline runs triage again, by
   itself, as it does after a test review.
2. **A clean second round.** The second bug check reports nothing open. The pipeline goes on to the
   fix, as today.
3. **Findings left open after triage.** Triage ran after the latest bug check and findings are
   still open. The pipeline stops at a gate that says the findings are still open, as it does after
   a test review.

## Assumptions

- None.

## Acceptance criteria

- **AC1** When a bug check reports open findings and no triage has run since that bug check, the
  pipeline's next step is triage. (issue #92, audit Pass 1 C4)
- **AC2** AC1 holds for every bug-check round, not only the first. (issue #92, edge case)
- **AC3** When triage has run since the latest bug check and findings are still open, the pipeline
  stops with the same gate message it gives after a test review. (spec 011 AC6, non-regression)
- **AC4** When the latest bug check reports nothing open, the pipeline goes on as today.
  (non-regression)
- **AC5** Feature PRs, with test review, review and QA, choose their next step exactly as today.
  (non-regression)
- **AC6** When the bug-check round cap is reached, the pipeline stops as today, whatever triage
  has done. (non-regression)

## Decisions

- Builds on spec 002 AC26 and spec 011; it replaces none of their criteria.
