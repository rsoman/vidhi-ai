# 050: Each run record shows time, turns and estimated cost

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #181)
- **Technical plan:** `docs/plans/050-run-record-shows-time-turns-and-cost.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #181.

## Goal

The owner sees how long each run took, how many turns it used and what it is estimated to have
cost, by reading its run record, without opening the comment source.

## Out of scope

- Showing token counts in the visible line. They stay in the hidden part.
- Changing what the hidden part of a run record holds.
- Changing run records that are already posted.
- Posting a run record for a run that posts none today.
- A total per issue or per PR. The weekly metrics file stays the place to compare.

## Journeys

1. The owner opens an issue or a PR after a run. The run record shows, under its first line,
   `42 s, 16 turns, estimated cost $0.26`.
2. A run stops at its turn limit. Its run record shows the figures that were reported.
3. The owner reads the record of a terminal interview whose cost is not known. It shows the time
   only.

## Assumptions

- The example in the issue sets the order and wording: time, turns, then estimated cost.
- A minute or more is written in minutes and seconds, an hour or more in hours, minutes and
  seconds.
- A known cost below one cent is written `estimated cost less than $0.01`, so a real cost never
  reads as zero.
- A figure that is reported as zero is treated as not known, and left out.
- The harness has no new setting, input or access for this.
- Known limit of going back (spec 013 AC8): an earlier version does not read a run record that has
  the figures line. To it those runs did not happen: round numbers and the limit on fix rounds start
  again, and a check that needs an earlier run finds none. The owner merges or closes the open work
  the harness ran on before moving back. The line stays on its own, as issue #181 asks.

## Acceptance criteria

- **AC1** When a run's time, turns and estimated cost are all known, the reader of its run record
  sees them on one line of their own directly under the first line, written as
  `42 s, 16 turns, estimated cost $0.26`. (issue #181)
- **AC2** The reader sees a time under 60 seconds as `42 s`, a time from 60 seconds as
  `20 min 5 s` and a time from one hour as `1 h 2 min 5 s`. (issue #181; edge case)
- **AC3** The reader sees one turn as `1 turn` and more as, for example, `16 turns`. (issue #181;
  boundary)
- **AC4** The reader always sees the cost after the words `estimated cost`, in US dollars with two
  decimals, such as `estimated cost $0.26`. (issue #181)
- **AC5** The reader sees a known cost below one cent as `estimated cost less than $0.01`.
  (issue #181, never show zero; boundary)
- **AC6** The reader sees no entry for a figure that is not known or is zero. The other figures
  stay in the same order, separated by a comma and a space. (issue #181)
- **AC7** When no figure is known, the reader sees no figures line. This covers a run that used no
  Claude, such as the marking of product page rows as built, and a run stopped before the team
  started. (issue #181; edge case)
- **AC8** The reader of the record of a run that did not finish, such as one that reached its turn
  limit, sees every figure that was reported for it. (issue #181)
- **AC9** The reader sees the line written the same way on the record of a run on GitHub and of a
  run on the owner's computer. (issue #181)
- **AC10** The reader of a terminal interview's records sees the cost only on the record that holds
  it. (issue #181; spec 044 AC3)
- **AC11** The hidden part of a run record holds the same fields and values as before this change.
  (issue #181)
- **AC12** The weekly metrics, the export and every check that reads run records give the same
  result for a record with the line as for the same record without it, so records posted before
  this change still count. (issue #181; upgrade case)
- **AC13** An owner who moves a project from the version that adds this line to an earlier one reads,
  in the release notes the move shows, that the earlier version does not read run records that have
  the line, and to merge or close open work first. (spec 013 AC8; edge case)

## Decisions

- Builds on spec 002 AC31 (what a run records), spec 032 AC7 (time and turns cover the whole run)
  and spec 042 AC1 and AC4 (the terminal interview's cost, or unknown). None of them changes.
- **Owner decision, through approval of this spec:** the figures have a line of their own (issue
  #181), with the limit on going back stated under Assumptions and in AC13. The other choice is to
  write the figures on the first line, which earlier versions can still read.
- The spec has 13 criteria and stays whole: AC13 is the upgrade limit of the same one line, not a
  second goal.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A run reports 42 seconds, 16 turns and a cost of 0.2612 | Under the first line: `42 s, 16 turns, estimated cost $0.26` |
| AC2 | Runs that take 59, 60 and 3725 seconds | `59 s`, `1 min 0 s`, `1 h 2 min 5 s` |
| AC3 | Runs that report 1 turn and 16 turns | `1 turn`, `16 turns` |
| AC4 | A run reports a cost of 1.5 | `estimated cost $1.50` |
| AC5 | A run reports a cost of 0.004 | `estimated cost less than $0.01` |
| AC6 | A 42 second run reports 16 turns and no cost; a run reports 0 seconds, 16 turns and a cost of 0.26; a terminal interview of 90 seconds leaves a record that holds no cost | `42 s, 16 turns`; `16 turns, estimated cost $0.26`; `1 min 30 s` |
| AC7 | The harness marks page rows as built; a step stops because the plugin did not load | The record has no figures line |
| AC8 | A run reaches its turn limit after 300 seconds, 60 turns and a cost of 2 | `5 min 0 s, 60 turns, estimated cost $2.00` |
| AC9 | The same figures from a run on GitHub and one on the computer | The same line on both records |
| AC10 | A terminal interview of 90 seconds, costing 0.30, creates issues 41 and 42 | The cost is on 41 only: `1 min 30 s, estimated cost $0.30` |
| AC11 | Compare the hidden part of a record before and after the change for the same run | No difference |
| AC12 | Over the same PRs and issues, once with records that have the line and once without: run the weekly metrics and the export; start a step again; add findings; start the bug reproduction, a fix and QA; ask for the design and plan approvals to be judged; run the pipeline's next step; run the frozen tests check and the criteria coverage check | The same rows, export lines, round numbers and fix limit; each step starts or is refused the same way; approvals count or not the same way; the pipeline picks the same step; both checks give the same result |
| AC13 | After the release, run the command that moves a project from that version to the one before it | The release notes shown say the earlier version does not read run records with the line, and to merge or close open work first |
