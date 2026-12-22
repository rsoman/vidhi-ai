# 039: The metrics count the questions asked before building

- **Status:** approved (owner); not built yet (issue #135)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #135)
- **Technical plan:** `docs/plans/039-count-the-questions-before-building.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #135, split from #85; the owner's answers of 2026-12-22 in the project thread.

## Goal

The owner sees how much questioning each requirement needed before building, next to the fix
rounds after it, so a rule change that moves work earlier can be seen.

## Words this spec adds

- **Question round:** every question one step asked about one issue, however many times it came
  back to ask. Its size is the number of questions in it.

## Who it is for

- **The owner**, who reads the weekly metrics.

## Out of scope

- Questions asked by steps other than the issue step and the spec step.
- Counting for issues made before this spec.

## Journeys

1. **Asked.** The issue step interviews the owner; later the spec step asks about gaps.
2. **Read.** The weekly metrics show, on the PR of that requirement, how many questions each of
   the two steps asked.

## Assumptions

- Each step has one round for an issue, so the useful number is how many questions the round held.
- For an interview in the terminal, the product owner counts its own questions.
- Builds on spec 034, which gives the terminal interview a run record.

## Acceptance criteria

- **AC1** For each issue, the issue step records how many questions it asked, in the terminal and
  on GitHub. (issue #135)
- **AC2** For each issue, the spec step records how many questions it asked. (issue #135)
- **AC3** All questions a step asked about one issue count as one round, including questions asked
  again later or left unanswered. (owner's answer 2026-12-22)
- **AC4** A step that asked nothing shows 0. (edge case)
- **AC5** A count that was not recorded shows as unknown, never 0. (upgrade and failure case)
- **AC6** When one line is split into several issues, the interview's questions count once, on the
  first issue created. (spec 019 AC1; edge case)
- **AC7** The weekly metrics file shows the two counts on each PR that names the issue, next to its
  fix rounds. (issue #135; spec 002 AC32)
- **AC8** The export gives the counts per issue and per step. (spec 002 AC45)

## Decisions

- Owner, 2026-12-22: all questions that come up during a step are one round.
