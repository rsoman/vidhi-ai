# 056: Small stops settle themselves

- **Status:** approved (owner, PR #202); partly built (issue #200)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #200)
- **Technical plan:** `docs/plans/056-small-stops-settle-themselves.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #200; the stops seen on PR 192 on 2026-12-23. Amends spec 047 AC9, spec 049 AC2
  and, for AC12, spec 006 AC8.

## Goal

The pipeline stops for the owner only when there is something to decide, not when the team can put it
right by itself.

## Words this spec adds

- **Small spec finding:** a finding of QA on a spec that does not block.
- **Frozen test:** a test that was reviewed and that the team may no longer change.
- **Test dispute:** the engineer's reasoned request to change a frozen test.

## Out of scope

- Findings on the code (spec 055) and how the owner is told (spec 053).
- Changing the limits on rounds.

## Journeys

1. The owner approves the spec while one small finding is open. The product owner answers it without
   touching a criterion, and the work goes on to the plan without asking again.
2. `main` moves on during the build. The engineer brings the PR up to date and the review reads a
   PR that can be merged.

## Assumptions

- A criterion is changed when any word of its text is different.

## Acceptance criteria

- **AC1** An `/approve-spec` posted after QA's review counts while only small spec findings are open. They
  are answered first, and then the work goes on. (PR 192; amends spec 047 AC9)
- **AC2** When a criterion's text changes after the approval, the approval no longer counts, and the
  message shows the old and the new text of each changed criterion. (spec 047 AC9)
- **AC3** A QA round that only checks answers to small spec findings does not count towards the limit on
  rounds. (PR 192)
- **AC4** Code that needs an explanation and has none sends the engineer back once, without the owner,
  and only then is the owner asked. (PR 192; amends spec 049 AC2)
- **AC5** Only code that the PR added or changed needs an explanation, not older code in the same
  file. (PR 192)
- **AC6** Before the first review of the code, the engineer brings a PR that conflicts with the default
  branch up to date, also when the conflict is in a file that the engineer may not write otherwise,
  such as a product page. (R1 on PR 192)
- **AC7** A test file that is the same as on the default branch does not count as a changed frozen
  test. (PR 192)
- **AC8** A test dispute stops the pipeline with a message that names each test and the change, and
  gives `/allow-test-change` to allow it. (PR 192)
- **AC9** After an approver's `/allow-test-change` on a stopped test dispute the work goes on by itself.
  (PR 192)
- **AC10** Allowing a test dispute allows changes only to the tests it names. An approver's
  `/allow-test-change all` allows every frozen test of the PR. (safety; the second sentence added by
  the owner, 2026-12-23)
- **AC11** In a project whose PRs have no test guard check, the reply to an allow comment says that the
  permission is recorded, and does not ask to run that check again. (PR 192)
- **AC12** A finding that only the owner can decide uses no fix round: the message to the owner gives
  `/dismiss <id>` to let the change stand and `/uphold <id>` to have it undone, and the work goes on
  after that comment. (R2 on PR 192)

## Decisions

- AC1 trusts the text of the criteria, because that is what the owner approves. Wording around them can
  change without a new approval.
- AC10 narrows what the comment allows today, which is every frozen test for the rest of the PR.
- AC12 opens `/dismiss` and `/uphold` for a finding that nobody disputed, but only when the finding asks
  for the owner's decision. On PR 192 such a finding kept
  the pipeline in the fix step until the limit of rounds, although there was nothing to fix.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | `/approve-spec` with small S5 open; the answer changes only the goal section | S5 is closed and the plan step runs, with no second approval |
| AC2 | The same, but the answer changes a word in AC3 | A stop: "AC3 changed after your approval.", the old and new text, and `/approve-spec` |
| AC3 | Three QA rounds, the last for a small finding, then a blocking one | A fourth QA round runs without `/fix` |
| AC4 | Push a function with no explanation; the engineer leaves it out again | One run of the engineer, then a stop that names the function |
| AC5 | Change one function in a file with an old one that has no explanation | Only the changed one is named |
| AC6 | Merge a conflicting change to `main` during the build | The first review reads a PR that has it and does not conflict; the same with a conflict in a product page, where both sides are kept |
| AC7 | `main` changes a frozen test file and the PR takes it over | The test guard passes |
| AC8 | A frozen test that the merge with `main` breaks | "1. Comment `/allow-test-change` to let the team change <test>: <the change>." |
| AC9 | That comment | The fix step runs, with no `/run-next` |
| AC10 | After it, the engineer changes another frozen test | The test guard fails and names that test |
| AC11 | `/allow-test-change` in a project without the test guard's workflow file | "Recorded. This project does not run the test guard, so there is no check to repeat." |
| AC12 | The engineer corrects a file name in the approved plan and the review asks the owner whether that stands | No fix step runs for it. "Comment `/dismiss R2` to let it stand or `/uphold R2` to have it undone (R2: <what changed>)."; after `/dismiss R2` it is closed and the next step runs |
