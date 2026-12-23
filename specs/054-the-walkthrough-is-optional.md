# 054: The walkthrough is optional

- **Status:** approved (owner, PR #202); built (issue #183)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #183)
- **Technical plan:** `docs/plans/054-the-walkthrough-is-optional.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #183 and the owner's decision of 2026-12-23. Replaces spec 002 AC23.

## Goal

The owner merges a finished PR without waiting for a walkthrough, and asks for one with a comment when
they want it.

## Words this spec adds

- **Walkthrough:** a comment that explains every changed file of a PR and names the criteria it serves.
- **Finished PR:** one whose review and QA are clean, so only the owner's merge is left.

## Out of scope

- What a walkthrough holds, and the copy in the owner's learning folder.
- Removing a required check from a project's settings for the owner.

## Journeys

1. A PR is finished. The message says it can be merged and that `/walkthrough` gives an explanation.
   The owner merges.
2. The owner wants to understand a change in the middle of the work. They comment `/walkthrough`, read
   the walkthrough, and the work goes on where it was.

## Assumptions

- With the pipeline off, the owner starts the walkthrough step on their computer, as today.

## Acceptance criteria

- **AC1** After a clean review and QA, the pipeline marks the PR ready and starts no walkthrough.
  (issue #183)
- **AC2** The message on a finished PR says that the owner can merge, and that `/walkthrough` asks for an
  explanation first. (issue #183)
- **AC3** An approver's `/walkthrough` on an open PR of the team posts a walkthrough of its latest
  commit, at any point of the work. (issue #183)
- **AC4** After the walkthrough the work is where it was: a waiting gate still waits, a finished PR
  stays finished, and nothing else starts. (issue #183)
- **AC5** When a team step is running, the walkthrough starts after it, and one reply says so.
  (edge case)
- **AC6** `/walkthrough` that cannot start (not an approver's, not a PR of the team, a closed PR, the
  pipeline off) starts nothing and gets one reply that says why. (failure case; spec 045 AC4)
- **AC7** When the walkthrough step does not finish, one comment says so and how to ask again, and the
  PR stays as ready as it was. (failure case; seen on PR 180)
- **AC8** Setup neither adds the walkthrough check to a project nor asks to require it.
  (issue #183)
- **AC9** The health check of a project that still has the walkthrough check says that it is not
  needed any more and names the two places to remove it. (issue #183)

## Decisions

- The owner decided on 2026-12-23 that the walkthrough is independent and optional, not a gate.
- A new commit makes an older walkthrough out of date. Nothing warns about it: the walkthrough names its
  commit, and a warning would be one more comment on every push.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A PR whose QA ends clean | The PR is ready to merge and no walkthrough step ran |
| AC2 | The same PR | "Press **Merge pull request**. To have the change explained first, comment `/walkthrough`." |
| AC3 | `/walkthrough` on a PR that waits for the plan approval | One walkthrough of the latest commit |
| AC4 | The same PR after it; a finished PR after it | It still waits for the plan approval; it is still ready to merge, and no step ran |
| AC5 | `/walkthrough` while the build runs | "The walkthrough starts when the running step has ended.", then the walkthrough |
| AC6 | `/walkthrough` from someone else, on an own PR of the owner, on a closed PR, and with the pipeline off | Each time one reply with the reason, and no step |
| AC7 | A walkthrough step that posts nothing | "The walkthrough did not finish. Comment `/walkthrough` to try again. You can merge without it." |
| AC8 | Set up an empty project | No walkthrough check among its files or required checks |
| AC9 | The health check in a project that has it | A line that names the workflow file to delete and the required check to take out of the branch rules |
