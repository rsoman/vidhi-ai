# 048: The engineer checks a change before it is reviewed

- **Status:** approved (owner, PR #186); built (issue #185)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #185)
- **Technical plan:** `docs/plans/048-the-engineer-checks-a-change-before-it-is-reviewed.md`
  (written by the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #185 parts 1 and 3; the owner's decisions of 2026-12-23. Extends spec 002 AC17,
  narrows when QA runs (spec 002 AC15, spec 011), amends spec 038 AC1.

## Goal

A fix does not bring the next bug with it, and QA tests only code that has passed review.

## Words this spec adds

- **Self-check:** the engineer's own written check of a change, made before the change is pushed.

## Out of scope

- Closing findings and creating follow-up issues (issue #175).
- Fewer findings by hiding small ones. Every finding is still dealt with.

## Journeys

1. Review finds that one form of a command gets past a check. The engineer fixes it, tries the
   other forms, sees that the fix now also refuses a harmless search, and corrects that before
   pushing.
2. Review comes back clean. Only now does QA start.

## Assumptions

- The self-check is part of the step that makes the change, so it adds no team run.
- A self-check is still Claude checking its own work. Whether it helps shows in the number of
  findings the next issues get in their first reviews.

## Acceptance criteria

- **AC1** Before pushing code or a fix, the engineer posts a self-check that says what else in the
  project uses what it changed, and what it did to make sure that still works. (issue #185 part 1)
- **AC2** For each finding it fixed, the self-check lists the other forms of the reviewer's example
  that the engineer tried, and what happened with each. (issue #185 part 1)
- **AC3** A problem the self-check finds is fixed in the same step, before the push. (issue #185
  part 1)
- **AC4** A step that pushed code or a fix with no self-check, or with one that leaves out a finding
  it fixed, does not count as finished, and its message names what is missing. (issue #185 part 1)
- **AC5** QA starts only when the lead engineer's review of the PR's current code has no open
  finding, blocking or not. (issue #185 part 3)
- **AC6** When the engineer changes code after QA, the lead engineer reviews the change before QA
  looks at it. (issue #185 part 3)
- **AC7** The one who raises a finding names as its root step the earliest step that could have
  prevented it, and points to the line of the spec or plan when it is one of those. (amends spec
  038 AC1; on #164 and #174 all 34 findings named the step under review)
- **AC8** A finding whose root step is spec or plan and that points to no line is recorded with the
  root step unknown, and is not refused. (spec 038 AC2)

## Decisions

- Owner, 2026-12-23: prevent bugs instead of deciding which to leave; severity only sets the order.
- QA after a clean review means a QA finding shows up later than today. It avoids testing code that
  review already sent back, and two reports of one defect.
- Three capability pages (Review, Build, Metrics), kept whole: root steps are how the owner sees
  whether the rest works.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the build step | A self-check comment on the PR that names the callers of the changed parts |
| AC2 | Fix a finding whose example is a piped command | The comment lists the other forms tried, each with its result |
| AC3 | A fix that also refuses a harmless command | The pushed commit has the correction and a test for it |
| AC4 | Fix R1 and R2, and write a self-check for R1 only | "The self-check does not cover R2. Run the step again." The step is not finished |
| AC5 | A review that leaves one small finding open | The next step is triage, not QA; QA runs after a review with none open |
| AC6 | QA finds Q1 and the engineer fixes it | The review runs, then QA |
| AC7 | A code finding caused by a gap in the plan | The findings record shows "plan" and the plan's line |
| AC8 | A finding that says "plan" with no line | The findings record shows "unknown" |
