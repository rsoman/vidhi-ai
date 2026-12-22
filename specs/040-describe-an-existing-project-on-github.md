# 040: An existing project is described from GitHub

- **Status:** approved (owner); not built yet (issue #96)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #96)
- **Technical plan:** `docs/plans/040-describe-an-existing-project-on-github.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #96; the owner's answers of 2026-12-22 in the project thread. Its partner is
  spec 036, the same step on the owner's computer.

## Goal

The owner can have an existing project's behaviour checked against what is written without being at
their computer, answering the gaps in comments.

## Who it is for

- **The owner** of a project whose code and documents are on GitHub.

## Out of scope

- What the two reports and the gap report hold. That is spec 036.
- Giving the run the project's databases, outside services or secrets.
- Running while the pipeline is off.

## Journeys

1. **Start.** The owner opens an issue that names an area and puts the onboarding label on it.
2. **Report.** The engineer runs and reads the code, the product owner reads what is written, and
   the gap report appears as a comment with the first question.
3. **Settle.** The owner answers in comments, one question at a time.
4. **Approve.** The product pages arrive as one PR.

## Assumptions

- The GitHub runner is thrown away after each run, so no command approval is needed (owner,
  2026-12-22).
- While the project's code runs, the runner holds the team's own access, as it does for the
  engineer's other steps.
- In a public repository the gap report is public, including any weakness it describes.

## Acceptance criteria

- **AC1** When an approver puts the onboarding label on an issue, the step starts for the area the
  issue names; with no area named, the engineer proposes areas in a comment and an approver picks
  one. (owner's answer 2026-12-22; spec 036 AC1)
- **AC2** The label put on, or a comment made, by anyone who is not an approver, the team included,
  starts nothing. (spec 026 AC3)
- **AC3** The engineer runs the project's code without asking for approval of the commands, and the
  run gets none of the project's secrets. (owner's answer 2026-12-22; replaces spec 036 AC2 on
  GitHub)
- **AC4** A behaviour that needs something the run does not have is reported as only read, naming
  what was missing. (spec 036 AC3)
- **AC5** The gap report is posted on the issue, with the two reports it was made from. (spec 036
  AC4, AC5)
- **AC6** Each later approver comment starts one run, which records the answer and asks the next
  question or, when none is left or the approver says that is enough, opens the PR. (spec 026 AC2;
  spec 036 AC6, AC9)
- **AC7** The owner's answers change the product pages exactly as in the owner's terminal. (spec
  036 AC7 to AC11)
- **AC8** Closing the issue or taking the label off before the PR stops the step, and no PR is
  opened. (spec 026 AC7)
- **AC9** While the pipeline is off, the label and comments start nothing. (spec 026 AC9)
- **AC10** Comments that arrive during a run wait for it, and the next run reads all of them. (spec
  026 AC8)
- **AC11** Each run has the team's rules, the guard, the turn cap and a run record on the issue.
  (spec 026 AC10)
- **AC12** The setup guide names the onboarding label and says what the GitHub run cannot run.
  (spec 026 AC11)

## Decisions

- Owner, 2026-12-22: it can run on GitHub, with no command approval there.
- Two specs, 036 and 040, because together they pass the limit of 12 criteria in spec 019 AC6.
