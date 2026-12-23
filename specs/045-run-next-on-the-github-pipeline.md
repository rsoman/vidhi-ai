# 045: Carry on the GitHub pipeline with one comment

- **Status:** approved (owner, PR #178); built (issue #177)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #177)
- **Technical plan:** `docs/plans/045-run-next-on-the-github-pipeline.md` (written by the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #177, the owner's decisions of 2026-12-22. Amends spec 011 AC12 (a second way
  to restart). Adds one command to what spec 043 left out of scope ("Any other step started by a
  comment").

## Goal

The owner answers a question or rules on a finding with a comment, writes `/run-next`, and the
team carries on, from any device, with nothing running on the owner's computer.

## Out of scope

- Ordinary comments starting a run. It was offered and not taken: an owner who answers in two
  comments would pay for two runs.
- Closing fixed findings and creating follow-up issues by itself (issue #175).
- Better wording of the other messages the harness posts (issue #170).
- The issue interview and onboarding on GitHub, which carry on after every comment already.
- Taking over a PR or issue the pipeline did not start.
- Other projects running their pipeline from an unreleased harness.

## Journeys

1. The owner labels an issue ready. The product owner asks questions on the issue and the
   pipeline stops.
2. The owner writes one comment: `/run-next` on the first line and the answers below it. The
   pipeline carries on and writes the spec.
3. Later the owner wants a finding fixed before merging. They comment `block R5`, then
   `/run-next`. The team fixes it.

## Assumptions

- "Pipeline feature" means an issue an approver labelled ready, and its PR.
- A `block` comment is written as it is today.
- No screen changes, so no design step is needed.

## Acceptance criteria

- **AC1** When an approver writes `/run-next` as the first line of a new comment on the PR of a
  stopped pipeline feature, the pipeline runs the feature's next step, and a step that already ran
  may run again. (issue #177 gaps 2 and 3)
- **AC2** The same comment on the feature's issue carries it on too, and the step that runs reads
  the lines written below `/run-next` as the owner's answers. (issue #177 gap 2; owner,
  2026-12-22)
- **AC3** When the pipeline stops to ask the owner questions, its message says to answer in a
  comment that starts with `/run-next`. (issue #177 gap 2)
- **AC4** A finding named in an approver's earlier `block` comment is blocking before `/run-next`
  chooses the next step, and the team deals with it in that run or the ones that follow. (issue
  #177 gap 3)
- **AC5** `/run-next` never passes a gate: with an approval or a ruling still missing, or the PR
  ready to merge, no step runs and one reply says what the owner does next. (spec 011 AC6)
- **AC6** `/run-next` on an issue or PR the pipeline did not start runs nothing, and one reply
  says how to start it. (edge case)
- **AC7** `/run-next` while the feature is running or waiting its turn adds no second run, and one
  reply says which of the two it is. (edge case: repeats)
- **AC8** `/run-next` from anyone who is not an approver, from the agent App, or written by Claude
  in an approver's session starts nothing, and one reply names it as ignored and why. No team role
  can post it. (spec 011 AC4)
- **AC9** With the pipeline off, `/run-next` starts nothing and one reply says it is off. (spec
  011 AC13)
- **AC10** After the pipeline halted because Claude refused the token or the limit was reached,
  `/run-next` restarts it, as adding the ready label again does. (spec 011 AC10, AC12)
- **AC11** The approval, ruling, `/fix` and `/revise-plan` comments start work as they do today,
  without `/run-next`. (owner, 2026-12-22)
- **AC12** vidhi-ai runs its own pipeline with the harness as it is on its default branch,
  without a release, and never with the harness as a PR changes it. (issue #177 gap 1; owner,
  2026-12-22; safety: a PR cannot change the checks that judge it)

## Decisions

- Owner, 2026-12-22: an explicit command restarts the pipeline, named `/run-next`; approvals keep
  working alone; vidhi-ai runs from `main` until the workflow is tested enough to release 0.3.0.
- Spec 011 AC4, AC6, AC10, AC12, AC13; spec 043.
- Twelve criteria and one capability page (Build), so it stays whole.
