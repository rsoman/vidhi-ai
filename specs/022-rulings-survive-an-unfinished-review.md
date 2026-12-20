# 022: The owner's rulings survive a review that does not finish

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs)
- **Technical plan:** `docs/plans/022-rulings-survive-an-unfinished-review.md` (drafted with this
  spec at the owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #91; the independent audit, Pass 3 C2; the 18 Dec progress review, which
  confirmed it by reading and rated it High.

## Goal

When the owner has ruled on a disputed finding with `/uphold` or `/dismiss`, or made a finding
blocking with `block`, that decision stays in the findings record even if the next review run does
not finish. Today the review puts the findings record back as it was before the run, which also
undoes the owner's decisions applied at the start of that run, with no word to the owner.

## Who it is for

- **The owner**, who settles disputes by comment (spec 006) and expects a decision, once answered,
  to hold.

## Out of scope

- What counts as an unfinished run (time limit, turn cap, a refused Claude run, no result). That
  stays as spec 004 AC12 has it.
- Findings from the unfinished run itself. They are still left out of the findings record, as
  today.
- Rulings made while the review is running. They wait for the next step, as spec 006 AC6 says.

## Journeys

1. **Ruling, then a cut-short review.** The owner dismisses R3 and asks for another review. The
   review applies the ruling, then hits its time limit. The PR's note says the review did not
   finish. R3 stays dismissed, and the harness's reply to the ruling stays true.
2. **Ruling, then a finished review.** The same, but the review finishes. Nothing changes from
   today: the ruling holds and the new findings are recorded.
3. **No ruling waiting.** The review does not finish and no decision was waiting. The findings
   record is as it was before the run, as today.

## Assumptions

- None.

## Acceptance criteria

- **AC1** When a review run does not finish, every `/uphold`, `/dismiss` and `block` the harness
  applied at the start of that run is still in the findings record afterwards. (issue #91, audit
  Pass 3 C2)
- **AC2** When a review run does not finish, the findings record holds no finding from that run, as
  today. (spec 004 AC12, non-regression)
- **AC3** The harness's reply to each of those decisions, posted when it was applied, still
  matches the findings record after the unfinished run. (spec 006 AC6, AC7)
- **AC4** When a review run does not finish and no decision was waiting, the findings record is
  exactly as it was before the run. (non-regression)
- **AC5** When a waiting decision cannot be applied because the findings record cannot be read or
  saved, the review does not start, nothing is applied or answered, and the message says so, as for
  any other step. (spec 006 AC13, failure case)
- **AC6** Each decision is applied once, even though the review now applies waiting decisions
  before the run starts. (spec 006 AC10)

## Decisions

- Builds on spec 004 and spec 006; it replaces none of their criteria.
