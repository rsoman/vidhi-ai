# Plan 055: Every finding is fixed before the merge, technical design

Technical plan for `specs/055-every-finding-is-fixed-before-the-merge.md`.

## How this can fail

**How it can fail**

- A reviewer says that a finding is fixed when it is not. The review names the commit that fixed it, and
  a bug still needs a test that fails before that commit and passes after it.
- The issue for a finding is created and saving the findings list fails. The next try would create a
  second issue. The issue carries a hidden line with the PR and the finding, and the harness looks for
  it first.
- Small findings use up the fix rounds. The engineer gets all accepted findings in one round, and at the
  limit the owner sees each one that is left with both commands.
- `/fix` with text below starts to count for old comments too, so a PR that is open during the upgrade
  can get a round more than before. The owner did ask for that round.

**Simpler ways**

- Only stop the team from putting findings off. Smaller, but a finding that the owner fixed by hand
  would stay open for ever, as R2 on PR 168 did.
- Let the review close a finding by leaving it out. No new command, but a forgotten finding would then
  count as fixed.

## Promises

1. A PR is marked ready only when no finding on it is open, accepted, disputed or upheld, whatever the
   step that raised it and whether it blocks or not.
2. A fix round starts with every accepted and upheld finding, small ones included.
3. A small finding from the last review or QA round goes the same way: answered, fixed, reviewed again.
4. The team cannot put a finding off. The try is refused with the sentence of the proof table, and the
   finding keeps its status.
5. An approver's `/defer R5 <reason>` creates one issue with the text, the place, the reason and a link to
   the PR, and then puts the finding off. A second try after a failure creates no second issue.
6. It also works for a blocking finding, because it is the owner's decision.
7. Each other `/defer` changes nothing and gets one reply with its reason. The team cannot write the
   command.
8. When the last finding that the pipeline waited for is put off, the pipeline goes on by itself.
9. A review or QA round is finished only when it says "fixed" or "not fixed" for each finding that was not
   closed when it started. The harness closes the fixed ones.
10. A bug is closed that way only with the commit and a test that proves it. Without them it stays open,
    and the engineer adds the test.
11. At each limit on rounds, the message lists every finding that is left, with `/fix` and one `/defer`
    line for each.
12. `/fix` as the first line counts with any text below it, in the pipeline and on the computer. The
    engineer gets that text in the fix round it allows.

## Changes

One PR.

- `core/commands.py`: the command `/defer`, and `/fix` takes text.
- `core/ledger.py`: only the owner's command leads to put off, from any status that is not closed, and
  the note holds the issue number. A new move for "fixed, seen by the review". Lists saved before stay
  readable.
- `services/defer_finding.py` (new): the checks, the issue and the reply. `services/owner_commands.py`
  calls it.
- `services/check_findings.py` (new) and `harness-ledger check`: what a round says about each older
  finding.
- `core/step_result.py`: a round with a finding left out is not finished.
- `core/pipeline.py`, `core/pipeline_state.py`, `services/gates.py`: the finish, the messages at a limit
  and how `/fix` is counted. The step `fix` gets the text below `/fix` the way it gets answers today.
- `core/pipeline_trigger.py`, `.github/workflows/step.yml`: `/defer` starts the pipeline.
- Skills `review`, `review-tests`, `bug-check`, `qa`, `triage`, `fix` and
  `spec-answer`, which lets the product owner put small findings off today, and `agents/engineer.md`.
- Product and system pages, the CHANGELOG. No new dependency and no new architecture decision.

## Reading of the spec

- A finding about the plan cannot be put off. The plan is approved only when its findings are closed, so
  the reply names `/revise-plan`. This narrows AC5, which speaks of any finding.
- The review of the tests and the check of a bug's test are reviews too, so AC7 holds for them. The
  review of a spec keeps its own rules (specs 037 and 056).
- A disputed finding that the owner fixed by hand is closed too, because nothing is left to decide.
- Findings that the team put off before this version stay closed.

## Tests

- AC1, Promise 1: each status of a small finding keeps the PR from being ready.
- AC2, Promise 2: one blocking and one small finding, one fix run.
- AC3, Promise 3: a small finding in the last QA round, up to the finish.
- AC4, Promise 4: the exact message, for the engineer and the product owner; the finding stays as it was.
- AC5, Promise 5, Promise 6, Promise 8: the issue's text and the reply; a blocking finding; saving fails after the
  issue was created, then a second try; the pipeline goes on.
- AC6, Promise 7: an unknown id, a closed finding, no id, a plan finding, someone else, the guard.
- AC7, Promise 9, Promise 10: fixed and not fixed; one left out; a bug with a proof, with a test that
  proves nothing and with none; a disputed finding.
- AC8, Promise 11: the fix limit and the limits of the reviews, each with two findings left.
- AC9, Promise 12: `/fix` alone, with text below and with text on the same line; someone else's; the
  engineer's instructions contain the text; the same count on the computer.

## Risks

- More fix rounds and cost for each PR. The first runs after this show how much.
- That a reviewer judges older findings with care shows only on a real run.

## Rejected options

- A separate step that checks old findings. It would cost one more run in every round.
- Keeping the team's own follow-up issues. The owner decided against it.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
