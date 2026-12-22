# 038: Each finding names the step that caused it

- **Status:** approved (owner); not built yet (issue #134)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #134)
- **Technical plan:** `docs/plans/038-each-finding-names-its-root-step.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #134, split from #85; the owner's answers of 2026-12-22 in the project thread.

## Goal

The owner sees which step's mistakes cause the findings, so they know which step's rules to fix
next.

## Words this spec adds

- **Root step:** the step where the mistake behind a finding was made: spec, design, plan, tests,
  code or unknown.

## Who it is for

- **The owner**, who reads the metrics and changes the rules.

## Out of scope

- Changing any rule on its own from these counts.
- Working out a root step for findings recorded before this spec.

## Journeys

1. **Raised.** A reviewer raises a finding and names its root step.
2. **Corrected.** The owner disagrees and comments `/root R3 plan` on the PR.
3. **Counted.** The weekly metrics show findings per root step.

## Assumptions

- A dismissed finding was not a mistake, so it is left out of the counts.

## Acceptance criteria

- **AC1** The team member who raises a finding, in any review, test review, bug check or QA run,
  names its root step, and the findings record shows it. (issue #134; owner's answer 2026-12-22)
- **AC2** A finding raised with no root step, or one not in the list, is recorded as unknown and is
  not refused. (negative case)
- **AC3** An approver changes a finding's root step with `/root <id> <step>` on the PR, whatever
  the finding's status, and nothing else about the finding changes. (owner's answer 2026-12-22)
- **AC4** The same command from anyone else, from the agent App, or written by Claude in an
  approver's session changes nothing and gets a reply. (spec 006 AC5)
- **AC5** A command with an unknown id or step changes nothing, and the reply lists the valid ids
  and steps. (failure message rule)
- **AC6** Each command takes effect once, before the next step on the PR or when the owner applies
  waiting commands, and of several on one finding the latest wins. (spec 006 AC6, AC10, AC11)
- **AC7** A finding recorded before this spec reads as unknown and stops nothing. (upgrade edge
  case; issue #134)
- **AC8** The weekly metrics file counts, for each PR, the findings per root step, leaving out
  dismissed ones. (issue #134)
- **AC9** The export gives each finding's root step and whether the reviewer or an approver set it.
  (issue #134; spec 002 AC45)

## Decisions

- Owner, 2026-12-22: the reviewer names the root step and an approver can correct it.
