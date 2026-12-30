# 067: The status comment shows a ticket's total runs, time, turns and estimated cost

- **Status:** approved (owner); built (issue #214)
- **Owner:** Claude-generated
- **Phase:** issue #214
- **Technical plan:** `docs/plans/067-a-ticket-shows-its-totals.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed
- **Source:** issue #214 and the owner's answers on it. Changes what spec 050 and spec 057 list as
  out of scope: a total per issue or PR, and time and cost in the status comment.

## Goal

The owner sees on an issue or PR what its ticket has taken so far, without adding up run records,
while there is still time to act on it.

## Words this spec adds

- **Ticket:** an issue together with the PRs that close it. An issue with no PR, and a PR that
  closes no issue, is a ticket on its own.
- **Totals line:** the one line on a status comment that gives a ticket's runs, time, turns and
  estimated cost.

## Out of scope

- A breakdown of the totals by step.
- Stopping a ticket when it gets expensive (#223).
- Going back over finished tickets to add totals.
- A total across several tickets. The weekly metrics file stays the place to compare.
- Changing what a run record shows or holds.

## Journeys

1. The owner opens a PR on a phone. The status comment reads
   `8 runs, 25 min 0 s, 190 turns, estimated cost $2.10` below what the team is doing now.
2. The owner opens the issue of the same ticket and sees the same line.
3. One run's cost is not known. The line ends with `(cost not known for 1 run)`.
4. The PR is merged. The line stays as the final total.

## Assumptions

- A run that leaves no run record is not counted (issue #214, assumption).
- A terminal interview's record holds no turns (spec 050 AC10), so a ticket with one says that
  turns are not known for it.
- A terminal interview that creates several issues puts its cost on one of them (spec 044 AC3). On
  the others the run is counted, and its cost is not reported as missing (AC13).
- A status comment posted only to carry the totals line holds the heading `Team status` and the
  line.
- A status comment that cannot be written is handled as spec 057 AC8 says.
- The feature needs no new setting, input or access, so there is nothing to check before a step
  starts.

## Acceptance criteria

- **AC1** The owner sees on a status comment one totals line giving the number of runs, their time
  added up, their turns added up and their estimated cost added up, as in
  `8 runs, 25 min 0 s, 190 turns, estimated cost $2.10`, with `1 run` for a single run, the other
  figures written as on a run record (spec 050 AC2 to AC5), and no breakdown by step. (issue #214
  decisions 2 and 6; spec answer 6)
- **AC2** The totals count every run that left a run record on the ticket's issue or on a PR that
  closes it, including failed, stopped and repeated runs, the issue interview, runs on the owner's
  computer and runs on a PR closed without merging; a run record quoted in another comment or
  written by an account that is not the harness's adds nothing. (issue #214 decision 1; negative
  case)
- **AC3** The owner sees the same totals line on the ticket's issue and on every PR that closes it.
  (issue #214 decision 1; the exception for a PR that closes several issues is in AC4)
- **AC4** When a PR closes two or more issues, its runs count only in the ticket of the
  lowest-numbered one, and the PR shows that ticket's totals line. As an exception to AC2 and AC3,
  the other issues it closes do not count the PR's runs, so their line can differ from the PR's.
  (spec answer 4; edge case)
- **AC5** Once a run has ended on its ticket since this feature, every issue and PR that has a run
  record shows a totals line, also one that is not part of a feature or bug, such as an
  architecture review report, an onboarding issue or a PR that closes no issue, which counts its
  own runs only. (spec answer 3)
- **AC6** When a run ends, whether it succeeded, failed or was stopped, on GitHub or on the owner's
  computer, the owner sees the totals line counting that run on each issue and PR of the ticket,
  in a newly posted status comment where there was none. A run of the automatic review is counted
  on the ticket's lines from the ticket's next run on. (issue #214 decision 4; owner's answer 1c)
- **AC7** The owner still sees the totals line when the rest of the status comment changes and
  after the merge, and a run that ends after the merge is added to it. (issue #214 decision 4)
- **AC8** The owner sees an estimated cost added from the exact figures the run records hold and
  rounded once at the end, so three runs of $0.004 show `estimated cost $0.01`. (spec answer 1;
  boundary)
- **AC9** When a run's time, turns or cost is not known, the owner sees the run counted, the known
  figures added up and a note at the end of the line naming each gap in the order time, turns,
  cost, as in `(turns not known for 2 runs, cost not known for 1 run)`; a figure known for no run
  is left out of the figures and still named in the note. (issue #214 decision 3; spec answer 6;
  edge case)
- **AC10** The owner sees a run that used no Claude counted as a run and never named in the note
  as missing time, turns or cost. (issue #214 decision 3; spec answer 2)
- **AC11** A ticket whose runs started before this feature gets a totals line that includes all its
  earlier run records the next time one of its runs ends, and a ticket on which no run ends is not
  changed. (issue #214 decision 5)
- **AC12** When a run ends and the ticket's run records cannot all be read, the owner sees the old
  totals line unchanged, or none where there was none, the step ends with the result it would
  otherwise have, and the run's log says `The totals were not updated: <reason>. Nothing to do now:
  the next run that ends on this ticket counts every run again.` (spec answer 5; upstream failure)
- **AC13** As an exception to AC9, the owner sees the run of a terminal interview whose record
  names another issue as the one holding the cost counted and not named in the note as missing a
  cost, also when no record holds that cost because posting it failed; its turns are still named as
  not known. (spec 044 AC3 and AC12; spec 042 AC8; repeat case)

## Decisions

- Issue #214, decisions 1 to 6 and its assumptions.
- Owner's spec answers on issue #214: (1) add the exact costs and round once; (2) a run that used
  no Claude is not reported as missing its time; (3) every issue and PR with a run record gets the
  total; (4) a PR that closes two issues counts only in the lowest-numbered one; (5) when the
  records cannot be read, keep the old line and log why; (6) the line gives the total turns too.
- Builds on spec 050 (the figures on a run record) and spec 057 (the status comment). Spec 057 AC3
  stays: one status comment in each place, changed in place and never posted twice. Spec 057's
  decision that the issue and the PR show the same text does not hold for the totals line of the
  other issues in AC4.
- The spec has 13 criteria and stays whole: it has one goal and one capability page, and AC13 is
  only the exception to AC9 that the spec review asked to see as a criterion.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A ticket with 8 runs adding to 1500 seconds, 190 turns and $2.10; then a ticket with one run of 42 seconds, 16 turns and $0.26 | `8 runs, 25 min 0 s, 190 turns, estimated cost $2.10`; `1 run, 42 s, 16 turns, estimated cost $0.26`; no line per step |
| AC2 | Give a ticket a terminal interview, a failed run, a stopped run, a repeated review and a run on a PR closed unmerged; quote one record in a comment and copy another from an outside account | 5 runs are counted; the quoted and copied records change nothing |
| AC3 | A ticket with runs on its issue, spec PR and code PR | The same line on all three |
| AC4 | PR 12 closes issues 7 and 9 and has 2 runs; each issue has 1 run of its own | Issue 7 and PR 12 show 3 runs; issue 9 shows 1 run |
| AC5 | Run an architecture review, an onboarding step and a review of a PR that closes no issue | Each place shows `1 run` with that run's figures |
| AC6 | On a new issue, end an interview run; then end a failed run and a stopped one, one of them on the owner's computer | A status comment appears with `1 run`; it then shows `2 runs` and `3 runs`, and no second status comment |
| AC7 | Let the status change to "Waiting for you" and to "Stopped"; merge; then run a walkthrough | The line is there each time, and the walkthrough raises the run count by 1 |
| AC8 | Three runs that each cost $0.004 | `estimated cost $0.01` |
| AC9 | Four runs: one with all figures, one with no time, one with no turns, one with no turns and no cost; then one run with no known cost | `(time not known for 1 run, turns not known for 2 runs, cost not known for 1 run)`; the single run shows no cost figure and `(cost not known for 1 run)` |
| AC10 | End a run that marks product page rows as built on a ticket with 2 runs of known figures | 3 runs and no note |
| AC11 | A half built ticket with 6 run records and no line; a merged ticket with no further run | After one more run the first shows `7 runs`; the merged one is unchanged |
| AC12 | GitHub refuses the reading of one PR's comments as a run ends | The old line stays, the step's result is unchanged, and the log holds "The totals were not updated: <reason>. Nothing to do now: the next run that ends on this ticket counts every run again." |
| AC13 | A terminal interview creates issues 41 and 42 and puts its cost on 41; then one where the posting of 41's record fails | Issue 42 shows `1 run` with its time and `(turns not known for 1 run)`, with no cost figure and no cost gap, both times |
