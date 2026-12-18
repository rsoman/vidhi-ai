# 024: The owner's allow comments re-run the test guard at once

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs)
- **Technical plan:** `docs/plans/024-allow-comments-rerun-the-test-guard.md` (drafted with this
  spec at the owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #93; the independent audit, Pass 6 H1; the 18 Dec progress review, which
  confirmed it and agreed with High.

## Goal

When the owner allows a change to frozen tests (`/allow-test-change`) or to protected paths
(`/allow-protected-change`) with a comment on a PR, the project's test guard check on that PR runs
again by itself and shows the new result. Today the comment does nothing until the next push or
label, so the check stays red and the owner has to find a way to wake it.

## Who it is for

- **The owner and other approvers**, who give these permissions by comment (spec 002 AC12, AC24)
  and expect the PR to reflect them.

## Out of scope

- What the permissions allow. That stays as spec 002 AC12 and AC24 say.
- Other checks on the PR. Only the test guard reads these comments.
- Comments on issues that are not PRs.

## Journeys

1. **Allow, then see green.** The test guard fails because a frozen test changed. The owner reads
   the change and comments `/allow-test-change`. Within the time a check takes to run, the test
   guard on the PR's latest commit runs again and passes.
2. **Someone else comments.** A person who is not an approver comments `/allow-test-change`. The
   guard does not run again, and the check stays as it was.
3. **A plain comment.** Anyone writes an ordinary comment. Nothing runs beyond GitHub's own quick
   start-up of the workflow, which ends at once.
4. **Missing setting.** The project's caller workflow has not been updated for this version. The
   owner's comment changes nothing, and the release notes and the health check say what to add.

## Assumptions

- Running the test guard again for the PR's latest commit is how the new result reaches the PR's
  check, because a check started by a comment would not belong to the PR's commit.

## Acceptance criteria

- **AC1** When an approver comments `/allow-test-change` on an open PR, the test guard on that PR's
  latest commit runs again without a push, and the PR's check shows the new result. (issue #93,
  audit Pass 6 H1)
- **AC2** AC1 holds for `/allow-protected-change` too. (issue #93, same test guard)
- **AC3** The same comment from someone who is not an approver, from the agent App, or written by
  Claude in an approver's session does not run the test guard again. (spec 002 AC24; spec 006 AC5
  sets the same rule for rulings)
- **AC4** A comment that is not one of these two commands, or a comment on an issue that is not a
  PR, or on a closed PR, does not run the test guard. (edge case)
- **AC5** Editing an earlier comment into one of these commands does not run the test guard; only
  a new comment does. (spec 006 AC10 sets the same rule for rulings)
- **AC6** When the test guard cannot be run again, for example because the project's caller lacks
  the permission it needs, the PR gets one comment that names the missing setting and what to add.
  (failure message rule)
- **AC7** The release notes for this version say what a project adds to its caller workflow, and
  the health check names that addition when it is missing. (spec 001 AC18; spec 003 AC4)
- **AC8** On every push, label and opened PR, the test guard runs as today. (non-regression)

## Decisions

- Builds on spec 002 AC12 and AC24 and spec 003 AC4; it replaces none of their criteria.
- Proposed for the owner at the AC gate: projects change their test guard caller in this version
  (a new trigger and one more permission), which the release notes mark as a change projects must
  make (spec 001 AC18).
