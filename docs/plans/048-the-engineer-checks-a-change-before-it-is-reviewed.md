# Plan 048: The engineer checks a change before it is reviewed, technical design

Technical plan for `specs/048-the-engineer-checks-a-change-before-it-is-reviewed.md`.

## How this can fail

**How it can fail**

- The engineer writes a self-check without doing it. The harness sees only that the text is there.
  The lead engineer's review is still the check that counts.
- The code is pushed, but the self-check is missing. If the harness only reported that, the pipeline
  would see the findings as resolved and go on. So the harness puts those findings back to the status
  they had before the run, and the fix step runs again.
- Review and QA findings are no longer fixed in the same round. With the limit of two fix rounds, one
  goes to the review and one to QA. A second round for either then needs the owner's `/fix`.

**Simpler ways**

- Only tell the engineer to check its work, with no check by the harness. Smaller, but nobody would
  see when it is skipped, and the spec asks for the check (AC4).
- Have a second team member check each fix. That is a review, and we already have one.
- Raise the limit on fix rounds now. That changes an approved rule (spec 002 AC21) without evidence
  that it is needed. The next test run shows it.

## Promises

1. The self-check is a comment on the PR with an answer under "What else uses this", and after a fix
   also one under the id of each finding it fixed.
2. A build or fix step that pushed code without a complete self-check is not finished. Its message
   names everything that is missing, together.
3. When that happens in a fix, each finding the self-check leaves out goes back to the status it had
   before the run. The other findings, and anything the owner ruled meanwhile, stay as they are.
4. This also holds when the first run stopped half way: a second run that pushes nothing still needs
   the self-check for what the first one pushed.
5. A step that pushed nothing needs no self-check, for example when the engineer stops to dispute a
   test.
6. In the pipeline, the findings of a review are triaged and fixed before QA runs, blocking or not.
7. By hand, `harness-step qa` is refused, before Claude starts, when the review has not finished on
   the PR's current code or has a finding that is not closed. The message names the findings.
8. After a bug fix, the commit that only updates the product page still needs no new review.
9. A finding that says spec or plan and has no line is recorded as unknown. Findings already recorded
   keep their root step, and the owner's `/root` needs no line.

## Changes

- `core/self_check.py` (new): which answers a self-check needs, and the messages for missing ones.
- `services/self_check.py` (new): whether the step pushed code since its last finished run, which
  findings it fixed, and putting back those the self-check leaves out.
- `services/around_step.py`: remembers the findings and the latest comment before a build or fix, and
  runs the check after it, also when the run did not finish.
- `core/pipeline.py`: triage of open findings comes before QA.
- `services/gates.py`: the new gate on `qa`. The file is at 291 of 300 lines, so the gate goes in
  a module of its own. It uses the same rule for "reviewed as it is now" as the pipeline.
- `core/ledger.py`: a finding gets `root_line`, the file and line in the spec or plan.
  `services/owner_commands.py`: a new finding without it is recorded as unknown.
- `skills/implement`, `skills/fix` (self-check before the push; a problem it finds is fixed first),
  and every skill that raises findings (`review`, `review-tests`, `bug-check`, `qa`, `spec-review`,
  `plan-challenge`): the root step is the earliest step that could have prevented it, with its line.
- `docs/system/`, the product rows of this spec, CHANGELOG.
- No new dependency and no new architecture decision.

## Tests

- AC1, AC2, AC3: the build and fix skills ask for the self-check before the push, for the other forms
  of the reviewer's example, and for a problem found to be fixed first with a test. How well the
  engineer does this cannot be tested by code.
- AC4, Promise 1, Promise 2: no self-check, one without R2 (the exact message), one with an empty
  answer, and a complete one.
- Promise 3: R1 covered and R2 not: R2 is back to accepted, R1 stays resolved, a ruling made during
  the run is kept, and the pipeline chooses the fix step again.
- Promise 4, Promise 5: a run cut off after its push, then one that pushes nothing; and a build that
  only disputes a test.
- AC5, Promise 6, Promise 7: a review with one small finding open leads to triage, and `qa` by hand is
  refused with that finding's id; with none open QA runs.
- AC6, Promise 8: a fix after QA leads to the review and then QA; a page-only commit leads to neither.
- AC7: each skill that raises findings asks for the earliest step and its line, and the findings
  record keeps both.
- AC8, Promise 9: spec or plan with no line becomes unknown, code with no line stays, and an old
  record reads as before.

## Risks

- The harness cannot prove that the self-check was posted before the push, only that it is there when
  the step ends.
- Test changes made during triage need no self-check. The test review looks at them again.
- QA starts later, so a defect only QA can see is found later.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
