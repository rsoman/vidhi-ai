# 057: The owner sees which step runs

- **Status:** approved (owner, PR #202)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #182)
- **Technical plan:** `docs/plans/057-the-owner-sees-which-step-runs.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #182 and the owner's questions of 2026-12-23.

## Goal

The owner sees at a glance, in the list of runs and on the issue or PR, what the team is doing now and
what comes next.

## Words this spec adds

- **Status comment:** the one comment on an issue or PR that always shows the present state.
- **Step name:** the plain name of a step, such as "Write the spec" or "QA".

## Out of scope

- One workflow for each step (decided against in issue #182).
- Time and cost in the status comment: they are on each run record (spec 050).

## Journeys

1. The owner opens the list of runs and sees "#174: Review the code, round 2" running.
2. The owner opens the PR on a phone. The status comment says that QA is running, that the merge comes
   next, and that there is nothing to do.

## Assumptions

- Editing a comment sends no notification, so the status comment stays quiet. The message that asks the
  owner for something is a new comment and does notify.

## Acceptance criteria

- **AC1** Each run of the pipeline that works on a step is named after the issue, the step name and, from
  the second time on, the round. (issue #182)
- **AC2** A run that only reads a comment or a label is named after the issue or PR and says that it reads
  a comment or a label. (issue #182)
- **AC3** A feature has one status comment on its issue, and one on its PR once there is one. Each is
  changed in place and never posted twice. (issue #182)
- **AC4** While a step runs, the status comment names the step, links its run and names the step that
  normally follows. (issue #182)
- **AC5** When the team waits for the owner, the status comment says so and links the message that says
  what to do. (issue #182; spec 053)
- **AC6** While a feature waits behind another one, the status comment names that one. (issue #182)
- **AC7** When a run dies or the pipeline is switched off, the status comment stops saying that a step
  runs. (failure case)
- **AC8** When the status comment cannot be written, the step still runs, and the log of the run says why
  the comment is missing. (failure case)
- **AC9** Every step has a plain name, and the run list, the status comment and the run record use the
  same one. (issue #182)

## Decisions

- One status comment for each place, because the owner looks at the PR while the build runs and at the
  issue before that. Both show the same text.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run a second QA round for issue 174 | "#174: QA, round 2" in the list of runs |
| AC2 | Comment on PR 180 | "#180: reading a comment" |
| AC3 | Run a feature from the spec to the merge | One status comment on the issue and one on the PR |
| AC4 | Start the code review | "Now: Review the code", with a link, and "Next: QA" |
| AC5 | Stop for the plan approval | "Waiting for you", with a link to the message |
| AC6 | Label a second issue ready while the first runs | "Waiting behind #174." |
| AC7 | Cancel a run; switch the pipeline off during one | "Stopped", with no step shown as running |
| AC8 | GitHub refuses the comment | The step finishes, and the log says "The status comment could not be written: <reason>" |
| AC9 | Compare the list of names with the steps that exist | Each step has a name, and no short form such as `bug-repro` is shown |
