# 053: The owner is told what to do next

- **Status:** approved (owner, PR #195); built (issue #170)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #170)
- **Technical plan:** `docs/plans/053-the-owner-is-told-what-to-do-next.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #170. Changes the ids that QA's findings get (spec 037) and extends which
  findings `/dismiss` can close (spec 006).

## Goal

When the team stops, the owner reads one short comment, does what it says with one comment of their
own, and the team carries on. A question can never be mistaken for a finding.

## Words this spec adds

- **Next-step message:** the comment that says what the owner does now.
- **Question:** something only the owner can answer. It has a plain number: 1, 2, 3.
- **Finding:** something the team has to fix or argue against. It has a letter and a number: R2.

## Out of scope

- A comment that shows which step is running and what follows it (issue #182). While the team works
  by itself there is no next-step message, because each one sends the owner a notification.
- When a finding counts as closed, and follow-up issues (issue #175).
- A draft PR while questions are open (issue #167).

## Journeys

1. The product owner asks three questions. The owner replies `/run-next` with "1 yes, 3 b". The
   product owner strikes out questions 1 and 3, and only question 2 is asked again.
2. QA's spec review finds a gap, and the product owner agrees but cannot close it. The owner writes
   `/run-next` and the product owner tries again. It still cannot, so the owner is told what the
   finding says and that `/dismiss S2` lets the PR go on without it.

## Assumptions

- The owner reads GitHub on a phone, so the message has to work without opening a run or a list.

## Acceptance criteria

- **AC1** When the pipeline stops for the owner, one next-step message on the PR, or on the issue
  while there is no PR, starts with the line "What you do now". (issue #170)
- **AC2** Under that line each action is one sentence with the exact comment to write or the button to
  press. When there are several they are numbered in the order to do them. (issue #170)
- **AC3** The message never asks the owner to run a harness command, to edit a description or to
  change a label. (issue #170)
- **AC4** When a step the owner started on their computer ends and the owner has to act, the same
  message is posted and shown in the terminal, with the command that carries on in place of
  `/run-next`. (issue #170; spec 045 AC1)
- **AC5** The team's questions have plain numbers and a recommended answer each, and end with an
  example of the comment that answers them. (issue #170)
- **AC6** When some questions are answered, the team strikes those out where they were asked, and asks
  only the others again. (issue #170)
- **AC7** A new finding of QA's spec review has an id that starts with `S`, and a new finding of QA's
  check of the code one that starts with `D` (defect). No new finding gets a `Q`. (issue #170)
- **AC8** `Q` findings that exist already keep their ids, and the owner's comments about them still
  work. (edge case: open PRs)
- **AC9** The next-step message names a finding by its id and one line that says what is wrong, never
  by the id alone. (issue #170)
- **AC10** A spec finding that the product owner accepted and did not close goes back to the product
  owner when the owner carries on. (issue #170; PR #168)
- **AC11** When the team tried again and the finding is still not closed, the next-step message says
  what it needs, and `/dismiss <id>` closes it although nobody disputed it. (issue #170; failure
  case; amends spec 006 AC8 for this case only)

## Decisions

- Spec 006 AC8 refuses a ruling on a finding nobody disputed, so that a PR never loops on decisions
  the team already took. AC11 opens it only for a spec finding the team accepted, tried again and
  could not close. There the alternative is a PR that nobody can move.
- Eleven criteria and one goal: messages and ids are read together, so the spec stays whole.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Stop the pipeline once at each place where it can stop | Each time exactly one new comment that starts "What you do now" |
| AC2 | A stop for the spec approval; a stop with two disputed findings | "Comment `/approve-spec` to approve the acceptance criteria."; two numbered sentences, then "Comment `/run-next`" only where a ruling does not carry on by itself |
| AC3 | Collect every message the pipeline can post | None names a `harness-` or `uv` command, a description or a label |
| AC4 | Run the spec step on a computer, with questions | The comment and the terminal show the same text, ending with `/vidhi:run <number>` |
| AC5 | A spec step with two questions | "1." and "2.", each with "Recommended:", then "Example: `/run-next` 1 yes, 2 b" |
| AC6 | Answer one of two questions and carry on | The answered one is struck out in the first comment; the new comment has only the other |
| AC7 | One spec review and one QA run with a finding each | `S1` and `D1` |
| AC8 | A PR with an open `Q1`; comment `block Q1` | It is blocking, as today |
| AC9 | A stop with finding R2 still to fix | "R2: <what is wrong>" in the message |
| AC10 | An accepted spec finding, then `/run-next` | The step that answers spec findings runs |
| AC11 | The same finding after that run; then `/dismiss S2 not needed` | The message says what S2 needs; after the comment S2 is dismissed and the pipeline goes on |
