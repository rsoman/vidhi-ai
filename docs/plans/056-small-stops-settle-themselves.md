# Plan 056: Small stops settle themselves, technical design

Technical plan for `specs/056-small-stops-settle-themselves.md`.

## How this can fail

**How it can fail**

- An approval stands although the owner approved something else. Today a comment does not say which
  text it was about. So the harness notes the commit when the approval arrives, and compares the
  criteria of that commit with those of today, word by word.
- Rounds that do not count never end. QA can find a new small thing each time. So at most three rounds
  in a row are free, and after that each one counts.
- Bringing a PR up to date changes a product page wrongly. The engineer may write only the files that
  conflict, for that one run, and the review reads the merge like any other change.
- The permission to change a test becomes a way around the freeze. It is tied to what the dispute named,
  and a comment without a dispute keeps the meaning of today, because only the owner can write it.
- A reviewer calls an ordinary finding "only the owner can decide" to save work. The owner sees each one
  with its text and can answer `/uphold`, which sends it to the engineer.

**Simpler ways**

- Let an approval always stand. Smaller, but the product owner could then change a criterion after the
  approval, and nobody would see it.
- Let the harness merge `main` alone, and stop at a conflict. Smaller, but the conflict is exactly what
  stopped PR 192.
- Allow the engineer to write product pages always. Smaller, but it gives up the separation of roles for
  every run to solve a rare case.

## Promises

1. The harness notes each spec approval once, with the commit it was given for.
2. An approval given after a finished QA review counts as long as the text of every criterion is the
   same. Only spaces and line breaks may differ. One given before the first finished review keeps the
   rule of spec 047.
3. A changed, added or removed criterion stops the pipeline with the old and the new text and
   `/approve-spec`. This holds in every later step too, on GitHub and on the computer.
4. A QA round after one that left nothing blocking is free, at most three in a row.
5. A missing explanation no longer fails the step that pushed the code. The engineer is sent back once,
   in a triage step, which uses no fix round. If it is still missing, the owner is asked.
6. Only new code and code whose own lines changed need an explanation. A class does not count as
   changed when only one of its methods did.
7. When the code review is next and the PR conflicts, a new step `update` merges the default branch. It
   may write the conflicting files, whatever their folder, and nothing else outside the engineer's area.
8. A conflict in a protected path is not touched. The owner is told which file it is.
9. The `update` step is finished only when the default branch is merged in and no conflict mark is left.
   When Claude does not finish, the merge is undone.
10. A frozen test file that is what git itself makes of the frozen version and the default branch does
    not count as changed. That covers a file taken over as it is.
11. The engineer hands a test dispute to the harness, which posts one comment with each test, its file
    and the change. The stop names them and gives `/allow-test-change`, or `/run-next` with another idea.
12. `/allow-test-change` on a waiting dispute carries on by itself and gives back the fix round that the
    dispute used.
13. After a dispute the permission covers the files of the named tests. Without a dispute it covers all
    frozen tests, as today.
14. In a project without the test guard's workflow file the reply is the sentence of the proof table.
15. A finding can say that only the owner can decide it. It then goes to the owner before triage and
    fixing, with `/dismiss` and `/uphold`, and the last answer carries on. No one on the team can add or
    remove that mark later.

## Changes

First PR (AC1 to AC3, AC12): approvals and decisions.

- `core/spec_approval.py`: which criteria changed since the noted commit. A hidden `spec-pin` line in the
  harness's reply holds the approval and the commit, as for a design and a plan.
- `services/early_spec_approval.py`, `services/gates.py`, `services/pipeline.py`,
  `services/pipeline_plan.py`: note the approval when it arrives or before the next step, and use it.
- `core/pipeline.py`, `core/pipeline_state.py`: the free rounds, the stop for a changed criterion and the
  stop for the owner's decision.
- `core/ledger.py`: the field `owner_decides`; a finding saved before reads as no.
- Skills `review`, `spec-review`, `qa`, `triage` and `fix`: when to set it, and to leave such a finding.

Second PR (AC4, AC5, AC7 to AC11): explanations and frozen tests.

- `core/explanations.py`, `services/explanations.py`: compare with the file on the default branch.
- `core/test_dispute.py`, `services/test_dispute.py`, `cli/test_dispute.py` (new): the command
  `harness-test-dispute`, with a hidden line that holds the files.
- `services/test_guard.py`: the merged version, the named files, the new reply.
- `core/pipeline_trigger.py`, `services/pipeline.py`: `/allow-test-change` carries on.
- Skills `implement` and `fix` and `agents/engineer.md`: use the command.

Third PR (AC6): bringing a PR up to date.

- `core/steps.py`, `skills/update/SKILL.md` (new), `services/update_branch.py` (new): the step.
- `core/github.py`, `adapters/github_rest.py`: whether GitHub reports a conflict. GitHub works this out
  after a push, so an unknown answer is asked again a few times. Still unknown means going on, as today.
- `core/guard.py`: the conflicting files of this run, from the environment harness-step sets.

Each PR updates its product rows, `docs/system/` and the CHANGELOG. No new dependency and no new
architecture decision.

## Reading of the spec

- AC3 says that such a round does not count. The limit of three free rounds in a row is mine, so that a
  run cannot go on for ever.
- AC6 says "before the first review". The check is made before every code review, because `main` can
  move on again.
- AC10 says "only the tests it names". The test guard compares files, in any language, so the permission
  is per file. The message names the file, and the review sees the whole change.

## Tests

- AC1, Promise 1, Promise 2: approval with a small finding open, the goal text changes, the plan step
  runs; an approval before the first review; spaces changed.
- AC2, Promise 3: one word changed, one criterion added, one removed; in a later step; on the computer.
- AC3, Promise 4: the rounds of the proof table; a fourth free round in a row counts.
- AC4, Promise 5: implement, fix and triage leave one out; the engineer runs once with the fix rounds
  used up; the owner is asked after it.
- AC5, Promise 6: an old function, a changed one, a new one, a method, a changed class line.
- AC6, Promise 7, Promise 8, Promise 9: real git repositories with a conflict in code, in a product page
  and in a protected path; a run that stops half way; a mark left in; a write to another product page
  is refused.
- AC7, Promise 10: a file taken over, a file both sides changed without conflict, and one with a change
  on top, which still fails.
- AC8, Promise 11: the exact message for two tests; a dispute with no change named is refused.
- AC9, Promise 12: the comment starts the fix step with no `/run-next`, also when the rounds were used up.
- AC10, Promise 13: the named file passes, another fails by name; two disputes; no dispute.
- AC11, Promise 14: with and without the workflow file.
- AC12, Promise 15: the message, `/dismiss`, `/uphold`, two such findings, someone else's comment, a team
  member who tries to add the mark.

## Risks

- An open PR during the upgrade has an approval without a noted commit. The harness notes the commit of
  that moment, so an earlier change of a criterion is not seen for that one PR.
- An old function that moved to another file counts as new, so it needs an explanation.
- vidhi-ai itself has no test guard workflow, so AC7 and AC10 do nothing here until it gets one.
- That the team follows the changed skill texts shows only on a real run.

## Rejected options

- Saving the approved text in the comment. The commit is enough, and the text would be long.
- Giving the fix step the merge work. It would use a fix round for something that is not a finding.
- Allowing single test functions. It would work for Python only.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
