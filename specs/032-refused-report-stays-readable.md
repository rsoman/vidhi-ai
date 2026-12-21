# 032: A refused architecture report stays readable, and the run record covers the whole run

- **Status:** approved (built, plan 032)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner chose on 2026-12-21 to fix this before the
  release)
- **Technical plan:** `docs/plans/032-refused-report-stays-readable.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #129; the architecture review run on GitHub of 2026-12-21 (report issue 128).
  Changes spec 014 AC9 (a long verdict) and AC17 (what an unfinished review shows).

## Goal

A paid review never ends with nothing to read. When the harness refuses a report, the owner still
sees it, marked plainly as refused, under the reasons. A verdict that runs long is not worth a
whole run: it becomes a note. And the run record says how long the whole run took, helpers and
all, not only its last few seconds.

## Who it is for

- **The owner**, who pays for each review and wants to read what it found, and to see what it
  cost in time.

## Out of scope

- Every other check on the report, which stays as specs 014 and 030 say.
- Reviews that stop before a report is posted: they still have nothing to show.

## Journeys

1. **Refused report.** The reviewer posts a report whose Parts table has a wrong value. The issue
   is closed as not finished, lists the problems, and then shows the report the reviewer wrote,
   under a heading that says it was refused and is not a complete report.
2. **Long verdict.** The reviewer writes a four-sentence verdict. The report is published, with a
   note under it that the verdict is longer than asked.
3. **Helpers in the background.** The lead starts its helpers, waits 20 minutes for them, then
   writes the report. The run record says about 20 minutes and counts every turn.

## Assumptions

- A refused report is still the reviewer's own text, so it is made safe to show in the same way
  a complete report is: no mentions that notify, no images, no harness markers, secrets masked.

## Acceptance criteria

- **AC1** When the harness refuses a posted report, the closed issue lists the problems and then
  shows the report text, under a heading that says it was refused and is not a complete report.
  (issue #129; spec 014 AC17: never shown as if it were complete)
- **AC2** The refused report is made safe to show like a complete report, and is cut short with a
  note when it would not fit in the issue. (spec 001 AC28)
- **AC3** A refused report is never used as the earlier report of a later review, and its findings
  cannot be raised. (spec 014 AC13, AC15)
- **AC4** When a posted report is shown, the team's last message is not shown with it. (issue #129:
  the last message misled)
- **AC5** A verdict longer than one or two sentences no longer refuses the report. The published
  report carries a note saying the verdict is longer than asked. An empty or missing verdict is
  still refused. (changes spec 014 AC9)
- **AC6** The reviewer's instructions give the verdict's size limit. (issue #129)
- **AC7** The run record's time is the whole run, from start to end, and its turns count every
  turn of the run, including turns after background work finished. This holds for every team
  step, not only the review. (spec 002 AC31, spec 014 AC16)
- **AC8** A project changes no file for this beyond the usual version update. (spec 001 AC18)

## Decisions

- Owner, 2026-12-21: keep the refused text and fix the timing in v0.2.0, then run the review again
  (rather than only telling the reviewer the limit, or releasing with the limit noted).
