# 017: A check finds spec problems before approval

- **Status:** approved (built, plan 017)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 candidate (the owner decides the milestone)
- **Technical plan:** `docs/plans/017-spec-check.md` (written by the engineer after the ACs are
  approved)
- **Plan review:** needed
- **Source:** issue #83 decision 1, the owner's decisions of 2026-12-17 in the project thread.
  Issue #83 is split into specs 017, 018 and 019 because one behaviour per criterion takes it past
  12 criteria (issue #83 decision 5).

## Goal

In every project that uses the harness, format problems in a spec show up before the owner
approves it, not at the test or review step. The owner then reads a spec only for its content.

## Who it is for

- **The owner of each project that uses the harness**, who approves specs.
- **The product owner** (team role), who writes them.

## Out of scope

- Judging whether a criterion is good enough. The check finds format problems; the owner judges
  the content at the gate. How criteria are written is spec 018.
- Specs approved before this one. The check does not reopen them.

## Journeys

1. **A spec with problems.** The product owner writes a spec and runs the spec check. It gets every
   problem at once, each with its line and what to change, fixes them, and opens the spec PR only
   when the check passes.
2. **On GitHub.** The same check runs on the spec PR. A spec changed by hand afterwards is checked
   again.

## Assumptions

- "Open decision" means a question in the spec still waiting for the owner's answer. A decision
  already answered and labelled as the owner's decision is not open.

## Acceptance criteria

- **AC1** The product owner runs the spec check before it opens a spec PR, and opens the PR only
  when the check passes. (issue #83 decision 1)
- **AC2** In every project that uses the harness, the spec check runs on GitHub on every PR that
  adds or changes a spec, and fails the PR when a spec has a problem. The project gets the check
  with the harness and does not write it. (issue #83 decision 1)
- **AC3** The check reports each required section the spec is missing, by name. (issue #83
  decision 1)
- **AC4** The check reports criteria that are not numbered from 1 upward without gaps or repeats.
  (issue #83 decision 1)
- **AC5** The check reports a criterion that is not written in the standard criterion form, so
  the coverage check could not read it. (issue #83 decision 1, spec 007)
- **AC6** The check reports a criterion that names no source. (issue #83 decision 1, spec 002 AC3)
- **AC7** The check reports a spec that does not state whether it needs a plan review. (issue #83
  decision 1, spec 012 AC11)
- **AC8** The check reports a decision still left open in the spec. (issue #83 decision 1, spec 002
  AC4)
- **AC9** The check reports each em dash in the spec. (issue #83 decision 1, the writing rule)
- **AC10** The check reads the whole spec before it reports, and reports all problems together
  instead of stopping at the first. (the architecture rule on failing early)
- **AC11** Each reported problem names its line and what to change. (the architecture rule on
  failing early)
- **AC12** Only specs the PR adds or changes are checked; an older spec that the PR leaves alone
  never fails it. (edge case: specs approved before this one)

## Decisions

- Owner, 2026-12-17, project thread: the six rule changes of issue #83 agreed.
- Builds on spec 002 AC3 and AC4, spec 007 and spec 012 AC11. Spec 012 AC12 (a spec that does not
  say needs a plan review) still covers specs older than this one. Replaces no criterion.
