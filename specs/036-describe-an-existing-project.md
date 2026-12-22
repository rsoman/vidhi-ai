# 036: An existing project's behaviour is checked against what is written

- **Status:** approved (owner); not built yet (issue #96)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #96)
- **Technical plan:** `docs/plans/036-describe-an-existing-project.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #96; the owner's answers of 2026-12-22 in the project thread.

## Goal

A project built by hand gets product pages that match what its code really does, with every gap
between the two decided by the owner. Later specs then have something true to be checked against.

## Words this spec adds

- **Gap report:** the list of differences between what a project's code does and what its specs
  and product pages say.

## Who it is for

- **The owner** of a project that already has code.
- **The product owner** and **the engineer** (team roles), who each report one side.

## Out of scope

- Baseline specs with numbered criteria for code that already exists. The result is product pages.
- Running this from GitHub. That is spec 040.
- Fixing the gaps. A bug found here becomes an issue.

## Journeys

1. **Pick an area.** The owner starts the step in the project folder and names one area, or picks
   one from those the engineer proposes.
2. **Two reports.** The engineer reads and runs the code and reports what it does. The product
   owner reads the specs and product pages and reports what they say. Neither sees the other's
   report first.
3. **Reconcile.** The two reports are compared into a gap report.
4. **Settle.** The product owner takes the owner through the gaps, one question at a time.
5. **Approve.** The product pages are updated in one PR, which the owner reviews and merges.

## Assumptions

- One run covers one area, so its size and cost stay bounded.
- Running a project's code on the owner's computer can change real data or call real services.
  The harness cannot tell which command does, so the owner approves the commands first.
- A project with empty product pages gets a gap report in which everything is unwritten. The owner
  can accept such items as a group.

## Acceptance criteria

- **AC1** The owner starts the step in the project folder for one area of the project; with no area
  named, the engineer proposes areas and the owner picks one. (issue #96, question 3 in the issue)
- **AC2** Before running anything, the engineer shows the commands it wants to run and runs only
  those the owner agrees to. (owner's answer 2026-12-22: the code is run; safety)
- **AC3** The engineer's report says for each behaviour whether it was seen by running the code or
  only by reading it, with the reason when it could not be run. (owner's answer 2026-12-22)
- **AC4** The product owner reports what the specs and product pages say about the area without
  seeing the engineer's report. (owner's answer 2026-12-22: two reports)
- **AC5** The gap report lists each difference as one of: done by the code but not written,
  written but not done, or done differently from what is written. (owner's answer 2026-12-22)
- **AC6** The product owner asks the owner about one gap, or one group of like gaps, at a time,
  each with a recommended answer. (owner's answer 2026-12-22: resolve by interview)
- **AC7** For each gap the owner answers that the code is right, or that it is a bug, or leaves it
  open. (owner's answer 2026-12-22)
- **AC8** For a gap the owner calls a bug, the product page states the intended behaviour as not
  yet working and links a bug issue created on the owner's yes. (edge case: a bug must not be
  written down as intended)
- **AC9** A gap left open, or not reached when the owner stops, is listed as open in the PR and is
  stated in no product page. (negative case)
- **AC10** The team writes only product pages, in one PR that holds the gap report, and changes no
  code. (issue #96)
- **AC11** A later run on the same area asks only about gaps that are new or were left open.
  (repeat case)
- **AC12** When the setup command finds existing code, it names this step and does not run it.
  (issue #96, question 4 in the issue)

## Decisions

- Owner, 2026-12-22: the code is run as well as read; the product owner and the engineer report
  separately; the owner settles the gaps, by interview.
- Issue #96 also proposed baseline specs. This spec leaves them out, on Claude's recommendation;
  the owner confirms at this gate.
- Spec 015 (from a requirements document to issues) is separate. It replaces none of it.
